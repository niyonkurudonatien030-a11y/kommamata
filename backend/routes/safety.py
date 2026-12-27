"""1.7, from Ingazi's specifications: my devices, "Protect my account", phone alerts, blocking and "Download my data"."""
import json
from datetime import timedelta

from flask import Blueprint, Response, current_app, g, jsonify, request

from .. import audit
from ..common import ApiError, check_password_strength, field, iso, json_body, now
from ..database import get_db
from ..security import hash_password, login_required, throttle_check, throttle_clear, throttle_fail, verify_password
from ..services import devices, push
from ..services.notifier import notify, notify_staff

bp = Blueprint("safety", __name__, url_prefix="/api")


# ---------------- devices ----------------
@bp.get("/users/me/devices")
@login_required()
def my_devices():
    """Logins used in the last 8 days and not signed out (a login ends by itself after 7 days without use)."""
    since = iso(now() - timedelta(days=8))
    until = g.user["protected_until"]
    return jsonify({"protected_until": until if until and until > iso() else None, "devices": [
        {"id": r["id"], "device": r["device"], "made_at": r["made_at"], "seen_at": r["seen_at"], "this_one": r["id"] == g.login_id}
        for r in get_db().execute("SELECT * FROM logins WHERE user_id=? AND revoked_at IS NULL AND seen_at>? ORDER BY seen_at DESC, id DESC",
                                  (g.user["id"], since))]})


@bp.post("/users/me/devices/sign-out")
@login_required()
def sign_out_devices():
    """Sign out one device (id), or every device except this one."""
    db, d = get_db(), json_body()
    if d.get("id") is not None:
        n = devices.sign_out(db, g.user["id"], only=field(d, "id", "int"))
        if not n:
            raise ApiError("Device not found", 404)
    else:
        n = devices.keep_this_one(db, g.user["id"])
    audit.log(db, "DEVICES_SIGNED_OUT", g.user["id"], None, {"count": n})
    return jsonify({"signed_out": n})


@bp.post("/users/me/protect")
@login_required()
def protect():
    """For an account that somebody else used. See services/devices.py for what it does."""
    db, d, u = get_db(), json_body(), g.user
    if u["role"] == "admin":
        raise ApiError("Staff: ask the owner or IT admin to reset your account", 409)
    key = ("protect", u["id"])
    throttle_check(current_app.config, key)
    if not verify_password(u["password_hash"], str(d.get("password") or "")):
        throttle_fail(key)
        raise ApiError("Password is wrong. If somebody changed it, log out and use 'Forgot password?': that also signs every device out.", 403)
    throttle_clear(key)
    check_password_strength(d.get("new_password"))
    if verify_password(u["password_hash"], d["new_password"]):
        raise ApiError("Choose a new password that is different from the old one", 422)
    hours = field(d, "hours", "int", required=False, default=0, choices=(0, 24, 72, 168))
    out = {"signed_out": devices.keep_this_one(db, u["id"]), "payment_methods_removed": 0, "listings_cancelled": 0}
    db.execute("UPDATE users SET password_hash=?, protected_until=?, updated_at=? WHERE id=?",
               (hash_password(d["new_password"]), iso(now() + timedelta(hours=devices.PROTECT_HOURS)), iso(), u["id"]))
    db.execute("UPDATE phone_change_requests SET status='CLOSED' WHERE user_id=? AND status IN ('PENDING','CODE_SENT')", (u["id"],))
    if hours:
        since = iso(now() - timedelta(hours=hours))
        out["payment_methods_removed"] = db.execute("UPDATE payment_methods SET is_active=0 WHERE user_id=? AND is_active=1 AND created_at>=?", (u["id"], since)).rowcount
        out["listings_cancelled"] = db.execute("UPDATE listings SET status='CANCELLED' WHERE owner_id=? AND status='OPEN' AND created_at>=?", (u["id"], since)).rowcount
    audit.log(db, "ACCOUNT_PROTECTED", u["id"], None, {**out, "hours": hours})
    notify(db, u["id"], "Your account is protected for 24 hours. Payment methods, phone number and email cannot change. Check your open deals.", "#/deals")
    notify_staff(db, "reports.view", f"{u['full_name']} protected their account after a possible attack. Check recent deals.", f"#/staff/user/{u['public_id']}")
    return jsonify(out)


# ---------------- phone alerts when AmataShield is closed ----------------
@bp.post("/push/key")
@login_required()
def push_key():
    """The server's public key, which the phone needs to accept its alerts (made at the first call)."""
    return jsonify({"key": push.public_key_text(get_db())})


@bp.post("/push/on")
@login_required()
def push_on():
    db, d, u = get_db(), json_body(), g.user
    endpoint, p256dh, auth = (field(d, k, maxlen=m) for k, m in (("endpoint", 800), ("p256dh", 100), ("auth", 40)))
    if not push.good_endpoint(endpoint):
        raise ApiError("This browser's alert service is not supported", 422)
    try:
        push.encrypt(b"test", p256dh, auth)
    except Exception:  # noqa: BLE001 - any broken key
        raise ApiError("The phone sent keys that do not work. Try again.", 422)
    db.execute("DELETE FROM push_subs WHERE endpoint=?", (endpoint,))      # the phone may have belonged to another login
    db.execute("INSERT INTO push_subs (user_id, login_id, endpoint, p256dh, auth, created_at) VALUES (?,?,?,?,?,?)",
               (u["id"], g.login_id, endpoint, p256dh, auth, iso()))
    db.execute("DELETE FROM push_subs WHERE user_id=? AND id NOT IN (SELECT id FROM push_subs WHERE user_id=? ORDER BY id DESC LIMIT 5)", (u["id"], u["id"]))
    return jsonify({"ok": True})


@bp.post("/push/off")
@login_required()
def push_off():
    get_db().execute("DELETE FROM push_subs WHERE endpoint=? AND user_id=?", (field(json_body(), "endpoint", maxlen=800), g.user["id"]))
    return jsonify({"ok": True})


# ---------------- block ----------------
@bp.get("/users/me/blocked")
@login_required()
def blocked():
    return jsonify([{"id": r["public_id"], "full_name": r["full_name"], "role": r["role"]} for r in get_db().execute(
        "SELECT u.* FROM blocks b JOIN users u ON u.id=b.blocked_id WHERE b.user_id=? ORDER BY u.full_name", (g.user["id"],))])


def _other(db, pid):
    u = db.execute("SELECT * FROM users WHERE public_id=? AND role!='admin'", (pid,)).fetchone()
    if not u:
        raise ApiError("User not found", 404)
    if u["id"] == g.user["id"]:
        raise ApiError("You cannot block yourself", 409)
    return u


@bp.post("/users/<pid>/block")
@login_required()
def block(pid):
    db, me = get_db(), g.user["id"]
    if g.user["role"] == "admin":
        raise ApiError("Staff use reports and warnings, not blocking", 409)
    u = _other(db, pid)
    db.execute("INSERT OR IGNORE INTO blocks (user_id, blocked_id, created_at) VALUES (?,?,?)", (me, u["id"], iso()))
    db.execute("DELETE FROM follows WHERE (follower_id=? AND followee_id=?) OR (follower_id=? AND followee_id=?)", (me, u["id"], u["id"], me))
    return jsonify({"blocked": True})


@bp.delete("/users/<pid>/block")
@login_required()
def unblock(pid):
    db = get_db()
    db.execute("DELETE FROM blocks WHERE user_id=? AND blocked_id=?", (g.user["id"], _other(db, pid)["id"]))
    return jsonify({"blocked": False})


# ---------------- download my data ----------------
@bp.get("/users/me/export.json")
@login_required()
def export_me():
    """Everything the person gave to AmataShield, in one file. Other people's names, phones and words are left out."""
    db, u = get_db(), g.user
    if u["role"] == "admin":
        raise ApiError("Staff accounts hold no personal records to download", 409)
    me = u["id"]

    def rows(sql, *args):
        return [dict(r) for r in db.execute(sql, args or (me,))]

    profile = {k: u[k] for k in ("public_id", "full_name", "phone", "email", "email_verified", "role", "account_kind", "business_name", "district", "sector",
                                 "latitude", "longitude", "vehicle_type", "is_verified", "language", "theme", "strikes", "policy_version", "consent_at", "created_at")}
    data = {
        "made_at": iso(), "note": "Your data in AmataShield. Names, phone numbers and words of other people are not included.",
        "profile": profile,
        "payment_methods": rows("SELECT method_type, label, account_value, is_active, created_at FROM payment_methods WHERE user_id=?"),
        "documents": rows("SELECT doc_type, doc_number, status, created_at FROM verification_docs WHERE user_id=?"),
        "listings": rows("SELECT public_id, listing_type, litres_total, litres_remaining, price_per_litre, location_name, district, terms, status, created_at FROM listings WHERE owner_id=?"),
        "deals": rows("SELECT public_id, CASE WHEN seller_id=? THEN 'seller' WHEN buyer_id=? THEN 'buyer' ELSE 'carrier' END my_role, litres, accepted_litres, "
                      "price_per_litre, total_value, district, status, payment_status, created_at, updated_at FROM transactions WHERE ? IN (seller_id, buyer_id, carrier_id)", me, me, me),
        "deal_messages_i_wrote": rows("SELECT t.public_id deal, m.body, m.created_at FROM deal_messages m JOIN transactions t ON t.id=m.transaction_id WHERE m.sender_id=?"),
        "ratings_i_gave": rows("SELECT stars, comment, created_at FROM deal_feedback WHERE from_user_id=?"),
        "ratings_i_received": rows("SELECT stars, created_at FROM deal_feedback WHERE to_user_id=?"),
        "posts": rows("SELECT public_id, kind, title, body, status, created_at FROM posts WHERE author_id=? AND status!='DELETED'"),
        "comments": rows("SELECT body, status, created_at FROM post_comments WHERE author_id=? AND status!='DELETED'"),
        "milk_alerts": rows("SELECT listing_type, district, price_limit, min_litres, created_at FROM milk_alerts WHERE user_id=?"),
        "messages_to_the_team": rows("SELECT kind, stars, message, status, staff_note, created_at FROM site_feedback WHERE user_id=?"),
        "reports_i_made": rows("SELECT public_id, category, description, status, created_at FROM reports WHERE reporter_id=?"),
        "decisions_about_my_account": rows("SELECT action, category, strike, until, created_at FROM moderation_actions WHERE user_id=?"),
        "logins": rows("SELECT device, made_at, seen_at, revoked_at FROM logins WHERE user_id=?"),
    }
    return Response(json.dumps(data, ensure_ascii=False, indent=2), mimetype="application/json",
                    headers={"Content-Disposition": f'attachment; filename="AmataShield-my-data-{iso()[:10]}.json"'})
