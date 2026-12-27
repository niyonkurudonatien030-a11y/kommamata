"""Logins on devices (1.7): every login is one row, so a person can see their devices and sign them out.

"Protect my account" is for somebody whose password or phone was used by another person: it signs every other
device out, sets a new password, takes back payment methods and listings added since the attack, and for 24 hours
nobody can change where the money goes, the phone number or the email, or delete the account."""
import hashlib
import secrets
import sqlite3
from datetime import timedelta

from flask import g, request, session

from ..common import ApiError, iso, now, parse_iso

PROTECT_HOURS = 24


def _mark(token):
    return hashlib.sha256(token.encode()).hexdigest()


def device_name():
    ua = request.headers.get("User-Agent", "")
    system = next((n for k, n in (("Android", "Android"), ("iPhone", "iPhone"), ("iPad", "iPad"), ("Windows", "Windows"),
                                  ("Mac OS", "Mac"), ("Linux", "Linux")) if k in ua), "unknown device")
    browser = next((n for k, n in (("Edg", "Edge"), ("OPR", "Opera"), ("SamsungBrowser", "Samsung Internet"), ("Firefox", "Firefox"),
                                   ("Chrome", "Chrome"), ("Safari", "Safari")) if k in ua), "Browser")
    return f"{browser} on {system}"


def start(db, user_id):
    """Begin a new login. Tells the person when it is a kind of device they have not used before."""
    from .notifier import notify
    token, ts, name = secrets.token_urlsafe(24), iso(), device_name()
    others = db.execute("SELECT COUNT(*) n, SUM(device=?) same FROM logins WHERE user_id=?", (name, user_id)).fetchone()
    session.clear()
    session["uid"], session["sid"] = user_id, token
    db.execute("INSERT INTO logins (user_id, mark, device, made_at, seen_at) VALUES (?,?,?,?,?)", (user_id, _mark(token), name, ts, ts))
    if others["n"] and not others["same"]:
        notify(db, user_id, f"New login to your account: {name}. If this was not you, protect your account now.", "#/security")


def check(db, user):
    """True if this browser's login is still good. Logins made before 1.7 have no mark; they stay good until the
    person signs other devices out or changes the password."""
    g.login_id = None
    token = session.get("sid")
    if not token:
        return not user["old_logins_off"]
    row = db.execute("SELECT * FROM logins WHERE mark=? AND user_id=? AND revoked_at IS NULL", (_mark(token), user["id"])).fetchone()
    if not row:
        return False
    g.login_id = row["id"]
    if parse_iso(row["seen_at"]) < now() - timedelta(hours=1):
        try:
            db.execute("UPDATE logins SET seen_at=? WHERE id=?", (iso(), row["id"]))
        except sqlite3.OperationalError:      # another request is writing: the time is written next time
            pass
    return True


def sign_out(db, user_id, keep=None, only=None):
    """Sign devices out: all of them, all except `keep`, or `only` one. Their phone alerts stop too."""
    q, args = "user_id=? AND revoked_at IS NULL", [user_id]
    if only is not None:
        q, args = q + " AND id=?", args + [only]
    elif keep is not None:
        q, args = q + " AND id!=?", args + [keep]
    db.execute(f"DELETE FROM push_subs WHERE login_id IN (SELECT id FROM logins WHERE {q})", args)
    n = db.execute(f"UPDATE logins SET revoked_at=? WHERE {q}", [iso()] + args).rowcount
    if only is None:
        db.execute("UPDATE users SET old_logins_off=1 WHERE id=?", (user_id,))
    return n


def keep_this_one(db, user_id):
    """After a password change: every other device is signed out, this one continues (with a new mark if it had none)."""
    if g.get("login_id") is None:
        was_staff, was_permanent = session.get("staff"), session.permanent
        start(db, user_id)
        if was_staff:
            session["staff"] = True
        session.permanent = was_permanent
        g.login_id = db.execute("SELECT MAX(id) FROM logins WHERE user_id=?", (user_id,)).fetchone()[0]
    return sign_out(db, user_id, keep=g.login_id)


def require_unprotected(user):
    until = user["protected_until"]
    if until and parse_iso(until) > now():
        raise ApiError("Your account is protected after a possible attack. Payment methods, phone number, email and "
                       f"account closing stay locked until {until[:16].replace('T', ' ')} UTC. This is not a punishment.", 403, "PROTECTED")
