"""Automatic email: password-reset codes, email confirmation, staff sign-in codes and notifications.

No person has to press anything: every email is written to the email_outbox table inside the same database
transaction as the change that caused it, then a background sender in each server process delivers it and retries
failures (after 1, 5, 15 and 60 minutes; 5 tries in all). If the request fails, the email is never sent.

Providers, chosen automatically (or force one with EMAIL_PROVIDER=brevo|resend|smtp):
  brevo   BREVO_API_KEY   HTTPS API, free 300 emails/day. Works on Render's FREE plan.
  resend  RESEND_API_KEY  HTTPS API (needs your own domain).
  smtp    SMTP_HOST ...   e.g. Gmail with an app password. Render's free plan BLOCKS SMTP ports 25/465/587,
                          so SMTP only works locally or on a paid Render instance.
MAIL_FROM must be a sender address the provider has verified. MAIL_FROM_NAME is the name shown (default AmataShield).
Security: the text of an email is erased from the outbox as soon as it is sent; an email with a one-time code is
also erased if it finally fails. Address, subject and status are kept for 30 days, then deleted.
In tests (TESTING=1) nothing leaves the machine: committed emails are copied to app.config["OUTBOX"].
"""
import html as _html
import logging
import smtplib
import ssl
import threading
import time
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage

import requests
from flask import current_app, g

RETRY_MINUTES = (1, 5, 15, 60)
MAX_ATTEMPTS = len(RETRY_MINUTES) + 1
_wake = threading.Event()
_worker = {"pid": None}
_worker_lock = threading.Lock()


def _now():
    return datetime.now(timezone.utc)


def _iso(dt):
    return dt.replace(microsecond=0).isoformat()


# ----------------------------------------------------------------- configuration
def provider(cfg):
    forced = (cfg.get("EMAIL_PROVIDER") or "").lower()
    if forced in ("brevo", "resend", "smtp"):
        return forced
    if cfg.get("BREVO_API_KEY"):
        return "brevo"
    if cfg.get("RESEND_API_KEY"):
        return "resend"
    if cfg.get("SMTP_HOST"):
        return "smtp"
    return None


def ready(cfg):
    return bool(cfg.get("TESTING") or (provider(cfg) and cfg.get("MAIL_FROM")))


def enabled():
    return ready(current_app.config)


def public_url(cfg):
    return (cfg.get("PUBLIC_URL") or "").rstrip("/")


# ----------------------------------------------------------------- queueing (inside the request)
def queue(to, subject, body, link=None, sensitive=False):
    """Add an email to the outbox. It is saved with the rest of the request and sent automatically afterwards."""
    if not to or not enabled():
        return False
    from ..database import get_db
    db = get_db()
    db.execute("INSERT INTO email_outbox (to_addr, subject, body, link, sensitive, status, attempts, next_try_at, created_at) "
               "VALUES (?,?,?,?,?, 'PENDING', 0, ?, ?)", (to.strip(), subject[:200], body, link, 1 if sensitive else 0,
                                                       _iso(_now()), _iso(_now())))
    g.mail_pending = True
    return True


def flush(committed):
    """Called after the response. In tests: copy committed emails to OUTBOX. On servers: wake the sender."""
    if not g.pop("mail_pending", False) or not committed:
        return
    cfg = current_app.config
    if cfg.get("TESTING"):
        db = g.get("db")
        if db is None:
            return
        for r in db.execute("SELECT id, to_addr, subject, body FROM email_outbox WHERE status='PENDING' ORDER BY id").fetchall():
            cfg.setdefault("OUTBOX", []).append({"to": r["to_addr"], "subject": r["subject"], "body": r["body"]})
            db.execute("UPDATE email_outbox SET status='SENT', body='', provider='test', attempts=1, sent_at=? WHERE id=?",
                       (_iso(_now()), r["id"]))
        return
    ensure_worker(cfg)
    _wake.set()


# ----------------------------------------------------------------- building the message
def _absolute(cfg, link):
    if not link:
        return None
    if link.startswith("http"):
        return link
    base = public_url(cfg)
    if not base:
        return None
    return base + ("/app.html" + link if link.startswith("#") else link)


def render_html(cfg, subject, body, link=None):
    url = _absolute(cfg, link)
    paras = "".join(f"<p style='margin:0 0 12px'>{_html.escape(p)}</p>" for p in body.split("\n") if p.strip())
    button = (f"<p style='margin:18px 0'><a href='{_html.escape(url)}' style='background:#1E8E4E;color:#fff;padding:11px 18px;"
              "border-radius:8px;text-decoration:none;font-weight:bold'>Open in AmataShield</a></p>") if url else ""
    return ("<!doctype html><html><body style='margin:0;background:#F2F5F8;font-family:Arial,Helvetica,sans-serif;color:#1A2430'>"
            "<table role='presentation' width='100%' cellpadding='0' cellspacing='0'><tr><td align='center' style='padding:18px'>"
            "<table role='presentation' width='100%' style='max-width:560px;background:#fff;border-radius:10px;overflow:hidden'>"
            "<tr><td style='background:#0B1F3A;color:#fff;padding:14px 20px;font-size:18px;font-weight:bold'>AmataShield</td></tr>"
            f"<tr><td style='padding:20px'><h2 style='font-size:17px;margin:0 0 12px'>{_html.escape(subject)}</h2>{paras}{button}"
            "<p style='font-size:12px;color:#5B6B78;margin-top:22px'>Automatic message. AmataShield staff will never ask for your "
            "password, PIN or a code. You can switch off email notifications in Me &gt; Settings.</p></td></tr></table>"
            "</td></tr></table></body></html>")


def _text(body, url):
    return body + (f"\n\nOpen: {url}" if url else "") + \
        "\n\n-- AmataShield (automatic message; never share your password, PIN or codes)"


# ----------------------------------------------------------------- providers
def deliver(cfg, to, subject, body, link=None):
    """Send one email now. Returns the provider name; raises on failure."""
    p = provider(cfg)
    url = _absolute(cfg, link)
    text, htm = _text(body, url), render_html(cfg, subject, body, link)
    name, sender = cfg.get("MAIL_FROM_NAME") or "AmataShield", cfg.get("MAIL_FROM")
    if not p or not sender:
        raise RuntimeError("Email is not configured (set BREVO_API_KEY or SMTP settings, and MAIL_FROM)")
    if p == "brevo":
        r = requests.post("https://api.brevo.com/v3/smtp/email", timeout=20,
                          headers={"api-key": cfg["BREVO_API_KEY"], "accept": "application/json", "content-type": "application/json"},
                          json={"sender": {"name": name, "email": sender}, "to": [{"email": to}], "subject": subject,
                                "textContent": text, "htmlContent": htm})
        if r.status_code >= 300:
            raise RuntimeError(f"Brevo {r.status_code}: {r.text[:300]}")
    elif p == "resend":
        r = requests.post("https://api.resend.com/emails", timeout=20,
                          headers={"Authorization": "Bearer " + cfg["RESEND_API_KEY"], "content-type": "application/json"},
                          json={"from": f"{name} <{sender}>", "to": [to], "subject": subject, "text": text, "html": htm})
        if r.status_code >= 300:
            raise RuntimeError(f"Resend {r.status_code}: {r.text[:300]}")
    else:
        msg = EmailMessage()
        msg["From"], msg["To"], msg["Subject"] = f"{name} <{sender}>", to, subject
        msg.set_content(text)
        msg.add_alternative(htm, subtype="html")
        port = int(cfg.get("SMTP_PORT") or 587)
        ctx = ssl.create_default_context()
        if port == 465:
            server = smtplib.SMTP_SSL(cfg["SMTP_HOST"], port, timeout=20, context=ctx)
        else:
            server = smtplib.SMTP(cfg["SMTP_HOST"], port, timeout=20)
            server.starttls(context=ctx)
        with server as s:
            if cfg.get("SMTP_USER"):
                s.login(cfg["SMTP_USER"], cfg.get("SMTP_PASSWORD") or "")
            s.send_message(msg)
    return p


# ----------------------------------------------------------------- background sender
def process_due(cfg, limit=20, send=None):
    """Send every email that is due. Safe with several server processes: each row is claimed atomically."""
    from ..database import connect
    send = send or deliver
    con = connect(cfg["DATABASE_PATH"])
    sent = failed = 0
    try:
        now = _now()
        con.execute("UPDATE email_outbox SET status='PENDING' WHERE status='SENDING' AND claimed_at < ?",
                    (_iso(now - timedelta(minutes=5)),))
        con.execute("DELETE FROM email_outbox WHERE status IN ('SENT','FAILED') AND created_at < ?",
                    (_iso(now - timedelta(days=30)),))
        due = con.execute("SELECT id FROM email_outbox WHERE status='PENDING' AND next_try_at <= ? ORDER BY id LIMIT ?",
                          (_iso(now), limit)).fetchall()
        for (oid,) in due:
            claimed = con.execute("UPDATE email_outbox SET status='SENDING', claimed_at=? WHERE id=? AND status='PENDING'",
                                  (_iso(_now()), oid)).rowcount
            if claimed != 1:
                continue
            r = con.execute("SELECT * FROM email_outbox WHERE id=?", (oid,)).fetchone()
            attempts = r["attempts"] + 1
            try:
                used = send(cfg, r["to_addr"], r["subject"], r["body"], r["link"])
                con.execute("UPDATE email_outbox SET status='SENT', body='', provider=?, attempts=?, sent_at=?, last_error=NULL "
                            "WHERE id=?", (used, attempts, _iso(_now()), oid))
                sent += 1
            except Exception as exc:  # noqa: BLE001 - any failure is retried later
                err = str(exc)[:400]
                if attempts >= MAX_ATTEMPTS:
                    con.execute("UPDATE email_outbox SET status='FAILED', body=CASE WHEN sensitive=1 THEN '' ELSE body END, "
                                "attempts=?, last_error=? WHERE id=?",
                                (attempts, err, oid))
                    logging.error("Email %s to %s failed for good: %s", oid, r["to_addr"], err)
                else:
                    nxt = _now() + timedelta(minutes=RETRY_MINUTES[attempts - 1])
                    con.execute("UPDATE email_outbox SET status='PENDING', attempts=?, last_error=?, next_try_at=? WHERE id=?",
                                (attempts, err, _iso(nxt), oid))
                    logging.warning("Email %s to %s failed (try %s), retry at %s: %s", oid, r["to_addr"], attempts, nxt, err)
                failed += 1
    finally:
        con.close()
    return {"sent": sent, "failed": failed}


def _loop(cfg):
    while True:
        try:
            if ready(cfg) and not cfg.get("TESTING"):
                process_due(cfg)
        except Exception:  # never let the sender die
            logging.exception("Email sender error")
        _wake.wait(30)
        _wake.clear()


def ensure_worker(cfg):
    """Start the sender once per server process (gunicorn forks workers after loading the app, so it starts lazily)."""
    import os
    if cfg.get("TESTING") or not ready(cfg):
        return
    with _worker_lock:
        if _worker["pid"] == os.getpid():
            return
        _worker["pid"] = os.getpid()
        threading.Thread(target=_loop, args=(dict(cfg),), name="email-sender", daemon=True).start()
        time.sleep(0)


def stats(db):
    out = {s: 0 for s in ("PENDING", "SENDING", "SENT", "FAILED")}
    for r in db.execute("SELECT status, COUNT(*) n FROM email_outbox GROUP BY status"):
        out[r["status"]] = r["n"]
    return out
