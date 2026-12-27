"""Account self-service: password reset (email or WhatsApp-assisted), email verification, settings
(language, theme, notifications), deactivate or delete the account, identity documents, profile photo."""
import hashlib
import secrets
from pathlib import Path

from flask import Blueprint, current_app, g, jsonify, request, send_file, session

from .. import audit
from ..common import (ApiError, check_email, check_password_strength, field, iso, json_body, new_public_id,
                      normalise_phone)
from ..database import get_db
from ..security import hash_password, login_required, throttle_check, throttle_fail, verify_password
from ..services import devices, mailer, moderation, otp
from ..services.notifier import notify_staff
from ..services.storage import sniff_mime

bp = Blueprint("account", __name__, url_prefix="/api")

GENERIC_RESET = ("If this phone number has an AmataShield account, we have started the reset. "
                 "Enter the 6-digit code you receive.")


# ---------------- password reset ----------------
@bp.post("/auth/reset/request")
def reset_request():
    db, d = get_db(), json_body()
    phone = normalise_phone(d.get("phone"))
    channel = field(d, "channel", choices=("email", "whatsapp"))
    key = ("reset", phone, request.remote_addr)
    throttle_check(current_app.config, key)
    throttle_fail(key)  # every request counts, so codes cannot be requested endlessly
    u = db.execute("SELECT * FROM users WHERE phone=? AND role!='admin' AND account_status!='closed'", (phone,)).fetchone()
    if channel == "email":
        if not mailer.enabled():
            raise ApiError("Email is not set up on this server yet. Choose WhatsApp instead.", 503, "EMAIL_OFF")
        if u and u["email"]:
            code = otp.issue(db, u["id"], "reset", "email", u["email"])
            mailer.queue(u["email"], "Your AmataShield password reset code",
                         f"Your code is {code}. It works for {otp.CODE_MINUTES} minutes. "
                         "If you did not ask for this, ignore this email; your password stays the same.", sensitive=True)
            audit.log(db, "PASSWORD_RESET_REQUESTED", u["id"], None, {"channel": "email"})
        return jsonify({"ok": True, "message": GENERIC_RESET + " Check your email (and the spam folder)."})
    if u and not db.execute("SELECT 1 FROM reset_requests WHERE user_id=? AND status IN ('PENDING','CODE_SENT')",
                            (u["id"],)).fetchone():
        pid = new_public_id("R")
        db.execute("INSERT INTO reset_requests (public_id, user_id, created_at) VALUES (?,?,?)", (pid, u["id"], iso()))
        audit.log(db, "PASSWORD_RESET_REQUESTED", u["id"], None, {"channel": "whatsapp"})
        notify_staff(db, "resets.handle", f"Password reset by WhatsApp requested ({pid}).", "#/staff/resets")
    msg = (GENERIC_RESET + " Our support team will send the code to your WhatsApp from the official AmataShield "
           "number" + (f" ({current_app.config['SUPPORT_WHATSAPP']})" if current_app.config["SUPPORT_WHATSAPP"] else "") +
           ". Never share the code with anyone else.")
    return jsonify({"ok": True, "message": msg})


@bp.post("/auth/reset/confirm")
def reset_confirm():
    db, d = get_db(), json_body()
    phone = normalise_phone(d.get("phone"))
    pw = d.get("new_password")
    check_password_strength(pw)
    u = db.execute("SELECT * FROM users WHERE phone=? AND role!='admin' AND account_status!='closed'", (phone,)).fetchone()
    if not u:
        raise ApiError("This code has expired or was never sent. Ask for a new code.", 400, "CODE_EXPIRED")
    otp.check(db, u["id"], "reset", d.get("code"))
    db.execute("UPDATE users SET password_hash=?, updated_at=? WHERE id=?", (hash_password(pw), iso(), u["id"]))
    devices.sign_out(db, u["id"])                 # 1.7: whoever was logged in with the old password is signed out
    db.execute("UPDATE reset_requests SET status='DONE' WHERE user_id=? AND status IN ('PENDING','CODE_SENT')", (u["id"],))
    audit.log(db, "PASSWORD_RESET_DONE", u["id"], None, {})
    return jsonify({"ok": True, "message": "Password changed. You can log in now."})


# ---------------- email verification ----------------
@bp.post("/users/me/email/send-code")
@login_required()
def email_send_code():
    db, d = get_db(), json_body()
    devices.require_unprotected(g.user)
    email = check_email(field(d, "email", required=False, default=g.user["email"], maxlen=120) or "")
    if not mailer.enabled():
        raise ApiError("Email is not set up on this server yet.", 503, "EMAIL_OFF")
    key = ("email", g.user["id"])
    throttle_check(current_app.config, key)
    throttle_fail(key)
    code = otp.issue(db, g.user["id"], "email_verify", "email", email)
    mailer.queue(email, "Confirm your email for AmataShield",
                 f"Your code is {code}. Enter it in AmataShield within {otp.CODE_MINUTES} minutes to confirm this email.", sensitive=True)
    return jsonify({"ok": True})


@bp.post("/users/me/email/verify")
@login_required()
def email_verify():
    db, d = get_db(), json_body()
    devices.require_unprotected(g.user)
    row = otp.check(db, g.user["id"], "email_verify", d.get("code"))
    if db.execute("SELECT 1 FROM users WHERE lower(email)=lower(?) AND email_verified=1 AND id!=?", (row["target"], g.user["id"])).fetchone():
        raise ApiError("Another account already uses this email for login. Use a different email.", 409)
    db.execute("UPDATE users SET email=?, email_verified=1, updated_at=? WHERE id=?", (row["target"], iso(), g.user["id"]))
    audit.log(db, "EMAIL_VERIFIED", g.user["id"], None, {})
    return jsonify({"ok": True, "email": row["target"]})


# ---------------- settings ----------------
@bp.patch("/users/me/settings")
@login_required()
def settings():
    db, d, u = get_db(), json_body(), g.user
    lang = field(d, "language", required=False, default=u["language"], choices=("en", "rw"))
    theme = field(d, "theme", required=False, default=u["theme"], choices=("light", "night"))
    ne = field(d, "notify_email", "bool", required=False, default=bool(u["notify_email"]))
    dt = field(d, "daily_tips", "bool", required=False, default=bool(u["daily_tips"]))
    db.execute("UPDATE users SET language=?, theme=?, notify_email=?, daily_tips=?, updated_at=? WHERE id=?",
               (lang, theme, 1 if ne else 0, 1 if dt else 0, iso(), u["id"]))
    return jsonify({"ok": True, "language": lang, "theme": theme, "notify_email": ne, "daily_tips": dt})


OPEN_STATES = ("REQUESTED", "AGREED", "IN_TRANSIT", "DELIVERED", "ACCEPTED", "DISPUTED")


def _require_password(d):
    if not verify_password(g.user["password_hash"], str(d.get("password") or "")):
        raise ApiError("Password is wrong", 403)


@bp.post("/users/me/deactivate")
@login_required()
def deactivate_me():
    db, d = get_db(), json_body()
    _require_password(d)
    if g.user["role"] == "admin":
        raise ApiError("Staff accounts are closed by the owner", 409)
    moderation.set_status(db, g.user["id"], "self_deactivated")
    devices.sign_out(db, g.user["id"])
    audit.log(db, "ACCOUNT_DEACTIVATED_BY_USER", g.user["id"], None, {})
    session.clear()
    return jsonify({"ok": True, "message": "Your account is deactivated. Log in again any time to reactivate it."})


@bp.post("/users/me/delete")
@login_required()
def delete_me():
    db, d, u = get_db(), json_body(), g.user
    _require_password(d)
    devices.require_unprotected(u)
    if u["role"] == "admin":
        raise ApiError("Staff accounts are closed by the owner", 409)
    if field(d, "confirm") != "DELETE":
        raise ApiError("Type DELETE to confirm", 422)
    marks = ",".join("?" * len(OPEN_STATES))
    if db.execute(f"SELECT 1 FROM transactions WHERE (seller_id=? OR buyer_id=?) AND status IN ({marks})",
                  (u["id"], u["id"], *OPEN_STATES)).fetchone():
        raise ApiError("Finish or cancel your open deals first, then delete the account.", 409)
    db.execute("UPDATE listings SET status='CANCELLED' WHERE owner_id=? AND status='OPEN'", (u["id"],))
    db.execute("DELETE FROM follows WHERE follower_id=? OR followee_id=?", (u["id"], u["id"]))
    for table in ("milk_alerts", "saved_listings", "blocks"):
        db.execute(f"DELETE FROM {table} WHERE user_id=?", (u["id"],))
    devices.sign_out(db, u["id"])
    db.execute("UPDATE users SET account_status='closed', is_active=0, closed_at=?, updated_at=? WHERE id=?", (iso(), iso(), u["id"]))
    audit.log(db, "ACCOUNT_CLOSED_BY_USER", u["id"], None, {})
    session.clear()
    return jsonify({"ok": True, "message": "Your account is closed. Account details are deleted 3 months after closing; "
                    "deal records and evidence are kept for 1 year because the other people in your deals may need them."})


# ---------------- identity / legal documents ----------------
PERSONAL_DOCS = ("national_id", "passport", "driving_licence", "other_id")
ORG_DOCS = ("company_registration", "cooperative_certificate", "other_legal")


def _save_private(file, prefix):
    data = file.read()
    if not data:
        raise ApiError("The file is empty", 422)
    mime = sniff_mime(data)
    if mime not in ("image/jpeg", "image/png", "image/webp", "application/pdf"):
        raise ApiError("Upload a photo (JPG, PNG, WebP) or a PDF", 415)
    name = f"{prefix}-{secrets.token_hex(12)}"
    path = Path(current_app.config["DOCS_DIR"]) / name
    path.write_bytes(data)
    return name, mime, hashlib.sha256(data).hexdigest()


def doc_json(r, full_number=False):
    num = r["doc_number"] or ""
    shown = num if full_number else (("*" * max(0, len(num) - 4)) + num[-4:] if num else "")
    return {"id": r["public_id"], "doc_type": r["doc_type"], "doc_number": shown, "status": r["status"],
            "review_note": r["review_note"], "created_at": r["created_at"], "reviewed_at": r["reviewed_at"]}


@bp.get("/users/me/documents")
@login_required()
def my_docs():
    return jsonify([doc_json(r) for r in get_db().execute(
        "SELECT * FROM verification_docs WHERE user_id=? ORDER BY id DESC", (g.user["id"],))])


@bp.post("/users/me/documents")
@login_required()
def upload_doc():
    db, u = get_db(), g.user
    if u["role"] == "admin":
        raise ApiError("Staff do not upload verification documents here", 409)
    allowed = ORG_DOCS + PERSONAL_DOCS if u["account_kind"] in ("company", "cooperative") else PERSONAL_DOCS
    doc_type = field(request.form, "doc_type", choices=allowed)
    from ..services import readiness
    number = field(request.form, "doc_number", required=doc_type in readiness.NUMBER_REQUIRED, maxlen=40)
    f = request.files.get("file")
    if not f:
        raise ApiError("Attach a photo or PDF of the document", 422)
    readiness.check_document_free(db, number, u["id"])     # the number may not belong to another account
    name, mime, sha = _save_private(f, "doc")
    readiness.check_file_free(db, sha, u["id"])
    pid = new_public_id("V")
    db.execute("INSERT INTO verification_docs (public_id, user_id, doc_type, doc_number, doc_key, stored_filename, mime_type, sha256, "
               "created_at) VALUES (?,?,?,?,?,?,?,?,?)", (pid, u["id"], doc_type, number, readiness.doc_key(number), name, mime, sha, iso()))
    audit.log(db, "VERIFICATION_DOC_UPLOADED", u["id"], None, {"doc": pid, "type": doc_type})
    notify_staff(db, "docs.review", f"New verification document from {u['full_name']} ({doc_type.replace('_', ' ')}).",
                 "#/staff/docs")
    return jsonify({"id": pid, "status": "PENDING"}), 201


# ---------------- profile photo (switched off until real users come) ----------------
def _photos_on():
    if not current_app.config["PROFILE_PHOTOS_ENABLED"]:
        raise ApiError("Profile photos are not enabled yet", 404)


@bp.post("/users/me/photo")
@login_required()
def upload_photo():
    _photos_on()
    f = request.files.get("file")
    if not f:
        raise ApiError("Choose a photo", 422)
    name, mime, _ = _save_private(f, "photo")
    if mime == "application/pdf":
        raise ApiError("Use a JPG or PNG photo", 415)
    get_db().execute("UPDATE users SET photo_filename=?, updated_at=? WHERE id=?", (name, iso(), g.user["id"]))
    return jsonify({"ok": True})


@bp.get("/users/<pid>/photo")
@login_required()
def get_photo(pid):
    _photos_on()
    u = get_db().execute("SELECT photo_filename FROM users WHERE public_id=? AND is_active=1", (pid,)).fetchone()
    if not u or not u["photo_filename"]:
        raise ApiError("No photo", 404)
    path = Path(current_app.config["DOCS_DIR"]) / u["photo_filename"]
    return send_file(path, mimetype=sniff_mime(path.read_bytes()[:16]), max_age=300)


# ---------------- change phone number (1.4) ----------------
# The account (its id, deals, ratings, strikes and documents) stays the same. The password proves the account;
# a code that support sends by WhatsApp to the NEW number proves the person owns that number.
@bp.post("/users/me/phone/request")
@login_required()
def phone_change_request():
    from ..common import normalise_phone
    db, d, u = get_db(), json_body(), g.user
    if u["role"] == "admin":
        raise ApiError("Staff accounts do not use a phone number", 409)
    devices.require_unprotected(u)
    key = ("phone-change", u["id"])
    throttle_check(current_app.config, key)
    if not verify_password(u["password_hash"], str(d.get("password") or "")):
        throttle_fail(key)
        raise ApiError("Password is wrong. (No password yet because you use Google? Set one with 'Forgot password?' first.)", 403)
    new = normalise_phone(d.get("new_phone"))
    if new == u["phone"]:
        raise ApiError("This is already your phone number", 422)
    if db.execute("SELECT 1 FROM users WHERE phone=?", (new,)).fetchone():
        raise ApiError("This phone number is already used by another account", 409, "PHONE_IN_USE")
    db.execute("UPDATE phone_change_requests SET status='CLOSED' WHERE user_id=? AND status IN ('PENDING','CODE_SENT')", (u["id"],))
    pid = new_public_id("PC")
    db.execute("INSERT INTO phone_change_requests (public_id, user_id, old_phone, new_phone, created_at) VALUES (?,?,?,?,?)",
               (pid, u["id"], u["phone"], new, iso()))
    audit.log(db, "PHONE_CHANGE_REQUESTED", u["id"], None, {"request": pid})
    notify_staff(db, "resets.handle", f"Phone number change requested by {u['full_name']} ({pid}).", "#/staff/resets")
    return jsonify({"ok": True, "id": pid, "message": "Request sent. AmataShield support will send a 6-digit code by WhatsApp to "
                    "your NEW number. Enter it here to finish. Your account, deals and ratings stay the same."})


@bp.get("/users/me/phone/request")
@login_required()
def phone_change_status():
    r = get_db().execute("SELECT public_id, new_phone, status, created_at FROM phone_change_requests WHERE user_id=? "
                         "AND status IN ('PENDING','CODE_SENT') ORDER BY id DESC LIMIT 1", (g.user["id"],)).fetchone()
    return jsonify(dict(r) if r else None)


@bp.post("/users/me/phone/confirm")
@login_required()
def phone_change_confirm():
    from ..services.notifier import notify
    db, d, u = get_db(), json_body(), g.user
    devices.require_unprotected(u)
    r = db.execute("SELECT * FROM phone_change_requests WHERE user_id=? AND status='CODE_SENT' ORDER BY id DESC LIMIT 1",
                   (u["id"],)).fetchone()
    if not r:
        raise ApiError("No code has been sent yet. Wait for the WhatsApp message from support.", 409)
    row = otp.check(db, u["id"], "phone_change", d.get("code"))
    if row["target"] != r["new_phone"]:
        raise ApiError("This code was made for another number. Ask for a new code.", 400)
    if db.execute("SELECT 1 FROM users WHERE phone=? AND id!=?", (r["new_phone"], u["id"])).fetchone():
        raise ApiError("This phone number is now used by another account", 409, "PHONE_IN_USE")
    db.execute("UPDATE users SET phone=?, updated_at=? WHERE id=?", (r["new_phone"], iso(), u["id"]))
    db.execute("UPDATE phone_change_requests SET status='DONE' WHERE id=?", (r["id"],))
    audit.log(db, "PHONE_CHANGED", u["id"], None, {"request": r["public_id"]})
    notify(db, u["id"], "Your AmataShield phone number was changed. If you did not do this, contact support at once.",
           "#/settings")
    return jsonify({"ok": True, "phone": r["new_phone"]})
