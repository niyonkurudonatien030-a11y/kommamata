"""Alerts on a phone when AmataShield is closed (Web Push, RFC 8030, 8291 and 8292). The method comes from Ingazi.

The browser's own push service (Google, Mozilla, Apple or Microsoft) carries a message that only that phone can open:
it sees an encrypted message, its size and the time, never the words. No account or paid service is needed.
The server's signing key (VAPID) is made once and kept in the database, or comes from VAPID_PRIVATE_KEY."""
import base64
import json
import logging
import os
import struct
import threading
import time
from urllib.parse import urlsplit

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from flask import current_app, g, has_request_context

def b64(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def unb64(text):
    text = text.strip()
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def raw_public(key):
    return key.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)


def _hkdf(salt, ikm, info, length):
    return HKDF(algorithm=hashes.SHA256(), length=length, salt=salt, info=info).derive(ikm)


# ---------- keys ----------
def private_key(db):
    text = os.getenv("VAPID_PRIVATE_KEY", "").strip()
    if not text:
        row = db.execute("SELECT value FROM server_keys WHERE key='vapid_private'").fetchone()
        if not row:
            key = ec.generate_private_key(ec.SECP256R1())
            db.execute("INSERT OR IGNORE INTO server_keys (key, value) VALUES ('vapid_private', ?)",
                       (b64(key.private_numbers().private_value.to_bytes(32, "big")),))
            row = db.execute("SELECT value FROM server_keys WHERE key='vapid_private'").fetchone()
        text = row["value"]
    return ec.derive_private_key(int.from_bytes(unb64(text), "big"), ec.SECP256R1())


def public_key_text(db):
    return b64(raw_public(private_key(db)))


def vapid_header(endpoint, key, contact):
    """Authorization: a signed note (ES256 JWT) that says this server sent the message."""
    origin = "{0.scheme}://{0.netloc}".format(urlsplit(endpoint))
    head = b64(json.dumps({"typ": "JWT", "alg": "ES256"}, separators=(",", ":")).encode())
    body = b64(json.dumps({"aud": origin, "exp": int(time.time()) + 12 * 3600, "sub": contact}, separators=(",", ":")).encode())
    r, s = decode_dss_signature(key.sign(f"{head}.{body}".encode(), ec.ECDSA(hashes.SHA256())))
    token = f"{head}.{body}.{b64(r.to_bytes(32, 'big') + s.to_bytes(32, 'big'))}"
    return f"vapid t={token}, k={b64(raw_public(key))}"


# ---------- encryption (aes128gcm, RFC 8291) ----------
def encrypt(message, p256dh, auth, salt=None, server_key=None):
    """Seal `message` (bytes) so that only the phone holding the private half of p256dh can open it."""
    phone = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), unb64(p256dh))
    secret = unb64(auth)
    mine = server_key or ec.generate_private_key(ec.SECP256R1())
    shared = mine.exchange(ec.ECDH(), phone)
    phone_raw, mine_raw = phone.public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint), raw_public(mine)
    ikm = _hkdf(secret, shared, b"WebPush: info\x00" + phone_raw + mine_raw, 32)
    salt = salt or os.urandom(16)
    cek = _hkdf(salt, ikm, b"Content-Encoding: aes128gcm\x00", 16)
    nonce = _hkdf(salt, ikm, b"Content-Encoding: nonce\x00", 12)
    sealed = AESGCM(cek).encrypt(nonce, message + b"\x02", None)  # \x02: this is the last record
    return salt + struct.pack("!IB", 4096, len(mine_raw)) + mine_raw + sealed


def decrypt(body, phone_key, auth):
    """The phone's side, used by the tests to prove that encrypt() is right."""
    salt, rs, n = body[:16], *struct.unpack("!IB", body[16:21])
    server_raw, sealed = body[21:21 + n], body[21 + n:]
    server = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), server_raw)
    shared = phone_key.exchange(ec.ECDH(), server)
    ikm = _hkdf(unb64(auth), shared, b"WebPush: info\x00" + raw_public(phone_key) + server_raw, 32)
    cek = _hkdf(salt, ikm, b"Content-Encoding: aes128gcm\x00", 16)
    nonce = _hkdf(salt, ikm, b"Content-Encoding: nonce\x00", 12)
    return AESGCM(cek).decrypt(nonce, sealed, None).rstrip(b"\x00")[:-1]


# ---------- sending ----------
def queue(user_id, notification_id, message, link, ttl=None):
    """Called by notify(). The alert leaves only after the request was saved (see flush)."""
    if has_request_context():
        g.setdefault("push_queue", []).append((user_id, notification_id, message, link, ttl or 86400))


def flush(db, committed):
    """Called at the end of each request. Sends in the background, so the page never waits."""
    waiting = g.pop("push_queue", [])
    if not committed or not waiting:
        return
    out = []
    for uid, nid, message, link, ttl in waiting:
        for s in db.execute("SELECT endpoint, p256dh, auth FROM push_subs WHERE user_id=?", (uid,)):
            body = json.dumps({"id": nid, "body": message[:300], "url": "/app.html" + (link if (link or "").startswith("#") else "#/notifications")}).encode()
            out.append((dict(s), body, ttl))
    if not out:
        return
    if current_app.config.get("PUSH_SEND"):          # tests catch the messages here
        current_app.config["PUSH_SEND"](out)
        return
    c = current_app.config                            # Apple wants a real address here: set CONTACT_EMAIL or PUBLIC_URL
    contact = "mailto:" + c["CONTACT_EMAIL"] if c["CONTACT_EMAIL"] else c["PUBLIC_URL"] if c["PUBLIC_URL"].startswith("https://") else "mailto:support@amatashield.rw"
    threading.Thread(target=_deliver, args=(current_app.config["DATABASE_PATH"], out, private_key(db), contact), daemon=True).start()


def _deliver(db_path, out, key, contact):
    import requests
    gone = []
    for s, body, ttl in out:
        try:
            r = requests.post(s["endpoint"], data=encrypt(body, s["p256dh"], s["auth"]), timeout=8, allow_redirects=False, headers={
                "Content-Encoding": "aes128gcm", "Content-Type": "application/octet-stream", "TTL": str(ttl), "Urgency": "high",
                "Authorization": vapid_header(s["endpoint"], key, contact)})
            if r.status_code in (404, 410):            # the phone left: forget it
                gone.append((s["endpoint"],))
            elif r.status_code >= 400:
                logging.warning("Phone alert refused by the push service: %s", r.status_code)
        except Exception as exc:  # noqa: BLE001 - a phone that cannot be reached must never break the app
            logging.warning("Phone alert not sent: %s", type(exc).__name__)
    if gone:
        from ..database import connect
        con = connect(db_path)
        try:
            con.executemany("DELETE FROM push_subs WHERE endpoint=?", gone)
        finally:
            con.close()


def good_endpoint(endpoint):
    """Only the push services of real browsers, over https. Stops anyone from making the server call other addresses."""
    host = urlsplit(endpoint).hostname or ""
    allowed = ("fcm.googleapis.com", "updates.push.services.mozilla.com", "push.services.mozilla.com", "web.push.apple.com", "notify.windows.com", "push.api.chrome.google.com")
    return endpoint.startswith("https://") and any(host == h or host.endswith("." + h) for h in allowed)
