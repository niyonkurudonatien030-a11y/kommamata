"""Notifications: always in the app (bell, sound and phone alert while the site is open); also by automatic email
when the user has a confirmed email and email is set up (see services/mailer.py). SMS is not used in the pilot."""
from ..common import iso
from . import mailer, push


def _subject(message):
    first = message.split(". ")[0].strip().rstrip(".")
    return "AmataShield: " + (first[:70] + "..." if len(first) > 70 else first)


def notify(db, user_id, message, link=None, email=True, ttl=None):
    if not user_id:
        return
    cur = db.execute("INSERT INTO notifications (user_id, message, link, created_at) VALUES (?,?,?,?)",
                     (user_id, message, link, iso()))
    push.queue(user_id, cur.lastrowid, message, link, ttl)      # 1.7: also on phones where AmataShield is closed
    if email:
        u = db.execute("SELECT email, email_verified, notify_email, account_status, role FROM users WHERE id=?", (user_id,)).fetchone()
        staff_ok = u is not None and u["role"] == "admin" and u["email"]          # staff emails are set by the owner
        if u and u["email"] and (u["email_verified"] or staff_ok) and u["notify_email"] and u["account_status"] == "active":
            mailer.queue(u["email"], _subject(message), message, link)


def notify_staff(db, perm, message, link=None):
    """Tell every active staff member whose role has `perm`: in the app and, if they have an email, by email."""
    from ..staff import can
    for u in db.execute("SELECT * FROM users WHERE role='admin' AND is_active=1"):
        if can(u, perm):
            notify(db, u["id"], message, link, email=True)
