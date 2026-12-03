"""Deal chat (version 1.5): one conversation per deal for everyone taking part in it.

Who can write: the seller, the buyer, and the driver or carrier assigned to the deal.
Who can read:  the same people, plus staff with the 'deals.view' permission (for example when a dispute is
               reviewed). Cooperative managers see the deal itself but not its private conversation.
Messages cannot be edited or deleted (database triggers): they are part of the deal record, like evidence.
Writing closes when the deal ends without agreement (EXPIRED, DECLINED, CANCELLED) and 30 days after it is
COMPLETED; the conversation stays readable.
"""
from datetime import timedelta

from ..common import ApiError, iso, now, parse_iso
from .notifier import notify

MAX_LEN = 1000
RATE_LIMIT = 20            # messages ...
RATE_WINDOW_SECONDS = 60   # ... per person per deal per minute
OPEN_AFTER_COMPLETE_DAYS = 30
CLOSED_STATES = ("EXPIRED", "DECLINED", "CANCELLED")


def chat_role(rel):
    """The role a person writes with, or None if they are not taking part in the deal."""
    for k in ("seller", "buyer", "driver", "carrier"):
        if rel.get(k):
            return k
    return None


def can_read(rel):
    return chat_role(rel) is not None or rel.get("admin")


def writing_state(tx, rel):
    """(can_post, reason_if_not)."""
    if chat_role(rel) is None:
        return False, "Only the people taking part in this deal can write here."
    if tx["status"] in CLOSED_STATES:
        return False, "This deal ended without agreement. The conversation is kept but closed."
    if tx["status"] == "COMPLETED" and parse_iso(tx["updated_at"]) < now() - timedelta(days=OPEN_AFTER_COMPLETE_DAYS):
        return False, f"This deal was completed more than {OPEN_AFTER_COMPLETE_DAYS} days ago. The conversation is closed."
    return True, None


def participants(db, tx):
    """Everyone who may write in this deal's chat: [(user_id, role)]."""
    out = [(tx["seller_id"], "seller"), (tx["buyer_id"], "buyer")]
    job = db.execute("SELECT assigned_driver_id FROM delivery_jobs WHERE transaction_id=? AND status IN "
                     "('ASSIGNED','ACCEPTED','COMPLETED') ORDER BY id DESC LIMIT 1", (tx["id"],)).fetchone()
    if job and job["assigned_driver_id"]:
        out.append((job["assigned_driver_id"], "driver"))
    if tx["carrier_id"] and tx["carrier_id"] not in [u for u, _ in out]:
        out.append((tx["carrier_id"], "carrier"))
    return out


def _message(row, me_id):
    return {"id": row["id"], "body": row["body"], "created_at": row["created_at"], "sender_role": row["sender_role"],
            "sender_name": row["business_name"] or row["full_name"], "sender_public_id": row["public_id"],
            "mine": row["sender_id"] == me_id}


def messages(db, tx, user, rel, after=0, limit=200):
    if not can_read(rel):
        raise ApiError("Transaction not found", 404)
    rows = db.execute(
        "SELECT m.*, u.full_name, u.business_name, u.public_id FROM deal_messages m JOIN users u ON u.id=m.sender_id "
        "WHERE m.transaction_id=? AND m.id>? ORDER BY m.id LIMIT ?", (tx["id"], after, limit)).fetchall()
    out = [_message(r, user["id"]) for r in rows]
    if chat_role(rel) is not None:
        mark_read(db, tx["id"], user["id"])
    can_post, reason = writing_state(tx, rel)
    people = []
    for uid, role in participants(db, tx):
        u = db.execute("SELECT full_name, business_name, public_id FROM users WHERE id=?", (uid,)).fetchone()
        people.append({"role": role, "name": u["business_name"] or u["full_name"], "public_id": u["public_id"], "me": uid == user["id"]})
    return {"messages": out, "can_post": can_post, "closed_reason": reason, "participants": people,
            "read_only_staff": chat_role(rel) is None}


def post(db, tx, user, rel, body):
    role = chat_role(rel)
    can_post, reason = writing_state(tx, rel)
    if not can_post:
        raise ApiError(reason, 403 if role is None else 409)
    text = clean_text(body)
    if not text:
        raise ApiError("Write a message first", 422)
    if len(text) > MAX_LEN:
        raise ApiError(f"Messages can be at most {MAX_LEN} characters", 422)
    since = iso(now() - timedelta(seconds=RATE_WINDOW_SECONDS))
    n = db.execute("SELECT COUNT(*) FROM deal_messages WHERE transaction_id=? AND sender_id=? AND created_at>=?",
                   (tx["id"], user["id"], since)).fetchone()[0]
    if n >= RATE_LIMIT:
        raise ApiError("You are sending messages too fast. Wait a minute.", 429)
    cur = db.execute("INSERT INTO deal_messages (transaction_id, sender_id, sender_role, body, created_at) VALUES (?,?,?,?,?)",
                     (tx["id"], user["id"], role, text, iso()))
    mark_read(db, tx["id"], user["id"], cur.lastrowid)
    link = f"#/transaction/{tx['public_id']}/chat"
    sender = user["business_name"] or user["full_name"]
    for uid, _ in participants(db, tx):
        if uid == user["id"]:
            continue
        # one alert per unread conversation, not one per message
        waiting = db.execute("SELECT 1 FROM notifications WHERE user_id=? AND link=? AND is_read=0", (uid, link)).fetchone()
        if not waiting:
            notify(db, uid, f"New message from {sender} in deal {tx['public_id']}.", link)
    row = db.execute("SELECT m.*, u.full_name, u.business_name, u.public_id FROM deal_messages m JOIN users u ON u.id=m.sender_id "
                     "WHERE m.id=?", (cur.lastrowid,)).fetchone()
    return _message(row, user["id"])


def clean_text(body):
    """Keep line breaks (at most one empty line in a row), squeeze spaces, trim."""
    lines = [" ".join(line.split()) for line in str(body or "").replace("\r", "").split("\n")]
    out = []
    for line in lines:
        if line or (out and out[-1]):
            out.append(line)
    return "\n".join(out).strip()


def mark_read(db, tx_id, user_id, upto=None):
    if upto is None:
        upto = db.execute("SELECT COALESCE(MAX(id),0) FROM deal_messages WHERE transaction_id=?", (tx_id,)).fetchone()[0]
    db.execute("INSERT INTO deal_chat_reads (user_id, transaction_id, last_read_id) VALUES (?,?,?) "
               "ON CONFLICT(user_id, transaction_id) DO UPDATE SET last_read_id=MAX(last_read_id, excluded.last_read_id)",
               (user_id, tx_id, upto))
    db.execute("UPDATE notifications SET is_read=1 WHERE user_id=? AND is_read=0 AND link=?",
               (user_id, f"#/transaction/{_pid(db, tx_id)}/chat"))


def _pid(db, tx_id):
    return db.execute("SELECT public_id FROM transactions WHERE id=?", (tx_id,)).fetchone()[0]


def unread(db, tx_id, user_id):
    return db.execute(
        "SELECT COUNT(*) FROM deal_messages WHERE transaction_id=? AND sender_id!=? AND id > COALESCE("
        "(SELECT last_read_id FROM deal_chat_reads WHERE user_id=? AND transaction_id=?), 0)",
        (tx_id, user_id, user_id, tx_id)).fetchone()[0]


def unread_by_deal(db, user_id):
    """{transaction_id: unread_count} for every deal with unread messages for this person."""
    return {r[0]: r[1] for r in db.execute(
        "SELECT m.transaction_id, COUNT(*) FROM deal_messages m LEFT JOIN deal_chat_reads r "
        "ON r.transaction_id=m.transaction_id AND r.user_id=? WHERE m.sender_id!=? AND m.id > COALESCE(r.last_read_id, 0) "
        "AND m.transaction_id IN (SELECT id FROM transactions WHERE seller_id=? OR buyer_id=? OR carrier_id=? "
        "UNION SELECT transaction_id FROM delivery_jobs WHERE assigned_driver_id=? AND status IN ('ASSIGNED','ACCEPTED','COMPLETED')) "
        "GROUP BY m.transaction_id", (user_id, user_id, user_id, user_id, user_id, user_id))}
