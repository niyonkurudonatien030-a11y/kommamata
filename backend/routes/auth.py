"""Registration, login, logout, current user, and account management."""
from flask import Blueprint, g, jsonify, request, session

from .. import audit
from ..common import (REGISTERABLE_ROLES, ApiError, check_password_strength, field, iso, json_body, new_public_id,
                      normalise_phone)
from ..database import get_db
from ..security import (hash_password, login_required, throttle_check, throttle_clear, throttle_fail, verify_password)
from ..services import devices, moderation, readiness
from ..staff import permissions, staff_role
from flask import current_app

bp = Blueprint("auth", __name__, url_prefix="/api")


def user_json(db, u):
    coop = None
    if u["cooperative_id"]:
        c = db.execute("SELECT id, name FROM cooperatives WHERE id=?", (u["cooperative_id"],)).fetchone()
        coop = dict(c) if c else None
    return {"id": u["public_id"], "full_name": u["full_name"], "phone": u["phone"], "email": u["email"], "role": u["role"],
            "business_name": u["business_name"], "district": u["district"], "sector": u["sector"],
            "latitude": u["latitude"], "longitude": u["longitude"], "vehicle_type": u["vehicle_type"],
            "cooperative": coop, "is_verified": bool(u["is_verified"]), "created_at": u["created_at"],
            "account_kind": u["account_kind"], "email_verified": bool(u["email_verified"]), "language": u["language"],
            "theme": u["theme"], "notify_email": bool(u["notify_email"]), "daily_tips": bool(u["daily_tips"]), "has_photo": bool(u["photo_filename"]),
            "staff_role": staff_role(u), "permissions": permissions(u), "username": u["username"],
            "must_change_password": bool(u["must_change_password"]) if u["role"] == "admin" else False,
            "totp_enabled": bool(u["totp_secret"]) if u["role"] == "admin" else None,
            "google_linked": bool(u["google_sub"]),
            "setup_missing": readiness.missing(db, u)}


@bp.get("/cooperatives")
def cooperatives():
    return jsonify([dict(r) for r in get_db().execute("SELECT id, name, district FROM cooperatives ORDER BY name")])


def _form():
    """Registration comes as a form with the document file (multipart) from the website, or JSON from scripts."""
    if request.files or (request.content_type or "").startswith("multipart/form-data"):
        d = request.form.to_dict()
        for k in ("consent", "use_google"):
            if k in d:
                d[k] = str(d[k]).lower() in ("1", "true", "on", "yes")
        return d
    return json_body()


@bp.post("/auth/register")
def register():
    """Create an account. Required: role, name, phone, password (not needed when signing up with Google), consent,
    and an identity document (farmers and personal accounts) or legal documents (companies and cooperatives)."""
    db, d = get_db(), _form()
    cfg = current_app.config
    role = field(d, "role", choices=sorted(REGISTERABLE_ROLES))
    name = field(d, "full_name", maxlen=100)
    if len(name) < 2:
        raise ApiError("Enter your full name", 422)
    phone = normalise_phone(d.get("phone"))
    google = None
    if d.get("use_google"):
        google = session.get("google_pending")
        if not google or google.get("exp", 0) < iso_ts():
            raise ApiError("Your Google sign-in expired. Press 'Continue with Google' again.", 409, "GOOGLE_EXPIRED")
    pw = d.get("password")
    if google and not pw:
        pw = None                                   # no password yet: log in with Google, or set one with 'Forgot password'
    else:
        check_password_strength(pw)
    if field(d, "consent", "bool", required=False, default=False) is not True:
        raise ApiError("You must be 18 or older and accept the Terms, Code of Conduct and Privacy Policy", 422)
    kind = "cooperative" if role == "coop_admin" else field(d, "account_kind", required=False, default="personal",
                                                            choices=("personal", "company"))
    email = google["email"] if google else field(d, "email", required=False, maxlen=120)
    if email:
        from ..common import check_email
        email = check_email(email)
    if db.execute("SELECT 1 FROM users WHERE phone=?", (phone,)).fetchone():
        raise ApiError("An account with this phone number already exists", 409)
    if google and db.execute("SELECT 1 FROM users WHERE google_sub=? OR (lower(email)=lower(?) AND email_verified=1)",
                             (google["sub"], email)).fetchone():
        raise ApiError("An account already uses this Google email. Log in with Google instead.", 409)
    # identity / legal document (required so that the rules can be enforced)
    doc_file = request.files.get("doc_file")
    doc_type = doc_number = None
    if cfg.get("REGISTRATION_DOC_REQUIRED", True) or doc_file:
        allowed = readiness.docs_for(kind)
        what = "legal documents of the company or cooperative" if kind in ("company", "cooperative") else \
            "a photo of your ID, passport, driving licence or another identity document"
        if not doc_file:
            raise ApiError(f"Attach {what}.", 422, "DOC_REQUIRED")
        doc_type = field(d, "doc_type", choices=allowed)
        doc_number = field(d, "doc_number", required=doc_type in readiness.NUMBER_REQUIRED, maxlen=40)
        readiness.check_document_free(db, doc_number)        # one person / company, one account (banned people cannot return)
    coop_id = None
    if role == "coop_admin":
        cname = field(d, "cooperative_name", maxlen=120)
        row = db.execute("SELECT id FROM cooperatives WHERE name=?", (cname,)).fetchone()
        coop_id = row["id"] if row else db.execute("INSERT INTO cooperatives (name, district, created_at) VALUES (?,?,?)",
                                                    (cname, field(d, "district", required=False), iso())).lastrowid
    elif d.get("cooperative_id") not in (None, ""):
        cid = field(d, "cooperative_id", "int")
        if not db.execute("SELECT 1 FROM cooperatives WHERE id=?", (cid,)).fetchone():
            raise ApiError("Cooperative not found", 404)
        coop_id = cid
    ts = iso()
    pid = new_public_id("U")
    import secrets
    pw_hash = hash_password(pw) if pw else "!google-only:" + secrets.token_hex(16)   # cannot match any password
    cur = db.execute(
        "INSERT INTO users (public_id, full_name, phone, email, password_hash, role, business_name, district, sector, "
        "latitude, longitude, cooperative_id, vehicle_type, consent_at, created_at, updated_at, account_kind, policy_version, "
        "last_seen_at, language) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (pid, name, phone, email, pw_hash, role,
         field(d, "business_name", required=False, maxlen=120), field(d, "district", required=False, maxlen=60),
         field(d, "sector", required=False, maxlen=60), field(d, "latitude", "float", required=False, min=-90, max=90),
         field(d, "longitude", "float", required=False, min=-180, max=180), coop_id,
         field(d, "vehicle_type", required=False, maxlen=40) if role == "driver" else None, ts, ts, ts, kind,
         cfg["POLICY_VERSION"], ts, field(d, "language", required=False, default="en", choices=("en", "rw"))))
    uid = cur.lastrowid
    if google:
        db.execute("UPDATE users SET google_sub=?, email_verified=1 WHERE id=?", (google["sub"], uid))
    audit.log(db, "USER_REGISTERED", uid, None, {"role": role, "policy_version": cfg["POLICY_VERSION"],
                                                  "with_google": bool(google)})
    if doc_file:
        from .account import _save_private
        from ..services.notifier import notify_staff
        fname, mime, sha = _save_private(doc_file, "doc")
        readiness.check_file_free(db, sha, uid)
        vid = new_public_id("V")
        db.execute("INSERT INTO verification_docs (public_id, user_id, doc_type, doc_number, doc_key, stored_filename, mime_type, sha256, "
                   "created_at) VALUES (?,?,?,?,?,?,?,?,?)",
                   (vid, uid, doc_type, doc_number, readiness.doc_key(doc_number), fname, mime, sha, ts))
        audit.log(db, "VERIFICATION_DOC_UPLOADED", uid, None, {"doc": vid, "type": doc_type, "at": "registration"})
        notify_staff(db, "docs.review", f"New account {name}: {doc_type.replace('_', ' ')} to review.", "#/staff/docs")
    devices.start(db, uid)
    session.permanent = True
    u = db.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
    return jsonify({"user": user_json(db, u)}), 201


def iso_ts():
    import time
    return int(time.time())


def _finish_login(db, u):
    """Shared by phone/email login and Google sign-in."""
    if u["role"] == "admin":
        raise ApiError("Staff accounts sign in on the staff page.", 403, "STAFF_LOGIN")
    note = None
    if u["account_status"] == "self_deactivated":
        moderation.set_status(db, u["id"], "active")
        audit.log(db, "ACCOUNT_REACTIVATED", u["id"], None, {})
        note = "Welcome back. Your account is active again."
    elif u["account_status"] in ("suspended", "banned") and not moderation.lift_if_expired(db, u):
        has_open = db.execute("SELECT 1 FROM appeals WHERE user_id=? AND status='OPEN'", (u["id"],)).fetchone()
        return jsonify({"error": moderation.status_message(u), "code": "ACCOUNT_" + u["account_status"].upper(),
                        "status": u["account_status"], "until": u["suspended_until"], "category": u["status_category"],
                        "document": moderation.CATEGORY_LINK.get(u["status_category"] or "conduct"),
                        "appeal_open": bool(has_open)}), 403
    u = db.execute("SELECT * FROM users WHERE id=?", (u["id"],)).fetchone()
    db.execute("UPDATE users SET last_seen_at=? WHERE id=?", (iso(), u["id"]))
    devices.start(db, u["id"])
    session.permanent = True
    return jsonify({"user": user_json(db, u), "note": note})


def find_by_login(db, ident):
    """Phone number or confirmed email address."""
    ident = str(ident or "").strip()
    if "@" in ident:
        found = db.execute("SELECT * FROM users WHERE lower(email)=lower(?) AND email_verified=1 AND role!='admin'", (ident,)).fetchall()
        if len(found) == 1:
            return found[0]
        if not found and db.execute("SELECT 1 FROM users WHERE lower(email)=lower(?) AND role!='admin'", (ident,)).fetchone():
            raise ApiError("This email is not confirmed yet. Log in with your phone number, then confirm your email in "
                           "Me > Settings.", 401, "EMAIL_NOT_CONFIRMED")
        return None
    try:
        phone = normalise_phone(ident)
    except ApiError:
        return None
    return db.execute("SELECT * FROM users WHERE phone=?", (phone,)).fetchone()


@bp.post("/auth/login")
def login():
    """Log in with a phone number OR a confirmed email address, and the password."""
    db, d = get_db(), json_body()
    ident = d.get("login") or d.get("phone") or d.get("email")
    key = (str(ident or "").strip().lower(), request.remote_addr)
    throttle_check(current_app.config, key)
    u = find_by_login(db, ident)
    if not u or u["account_status"] == "closed" or not verify_password(u["password_hash"], str(d.get("password") or "")):
        throttle_fail(key)
        raise ApiError("Wrong phone number, email or password", 401)
    throttle_clear(key)
    return _finish_login(db, u)


@bp.post("/auth/google")
def google_login():
    """'Continue with Google'. The browser gets a signed ID token from Google; we check it with Google, then either
    log the person in (account linked to this Google account or with the same confirmed email) or ask them to finish
    registration (phone, role, document). Needs GOOGLE_CLIENT_ID."""
    from ..services import google_auth
    db, d = get_db(), json_body()
    info = google_auth.verify(current_app.config, field(d, "credential", maxlen=5000))
    u = db.execute("SELECT * FROM users WHERE google_sub=?", (info["sub"],)).fetchone()
    if not u:
        same = db.execute("SELECT * FROM users WHERE lower(email)=lower(?) AND role!='admin'", (info["email"],)).fetchall()
        confirmed = [x for x in same if x["email_verified"]]
        if len(confirmed) == 1 or (len(same) == 1 and not confirmed):
            u = (confirmed or same)[0]
            # Google has confirmed this person owns the email, so it is safe to link it and mark the email confirmed
            db.execute("UPDATE users SET google_sub=?, email_verified=1 WHERE id=?", (info["sub"], u["id"]))
            audit.log(db, "GOOGLE_LINKED", u["id"], None, {})
            u = db.execute("SELECT * FROM users WHERE id=?", (u["id"],)).fetchone()
    if u:
        if u["account_status"] == "closed":
            raise ApiError("This account was closed.", 403)
        return _finish_login(db, u)
    session.clear()
    session["google_pending"] = {"sub": info["sub"], "email": info["email"], "name": info.get("name") or "",
                                 "exp": iso_ts() + 1800}
    return jsonify({"need_registration": True, "email": info["email"], "full_name": info.get("name") or ""})


@bp.get("/auth/google/pending")
def google_pending():
    p = session.get("google_pending")
    if not p or p.get("exp", 0) < iso_ts():
        return jsonify({"pending": False})
    return jsonify({"pending": True, "email": p["email"], "full_name": p["name"]})


@bp.post("/auth/logout")
def logout():
    if g.get("login_id"):
        devices.sign_out(get_db(), g.user["id"], only=g.login_id)
    session.clear()
    return jsonify({"ok": True})


@bp.get("/auth/me")
@login_required()
def me():
    db = get_db()
    from ..services import tips
    tips.maybe_send(db, g.user)          # 1.6: today's "Did you know?" tip, once a day, in the app only
    return jsonify({"user": user_json(db, g.user)})


@bp.patch("/users/me")
@login_required()
def update_me():
    db, d = get_db(), json_body()
    u = g.user
    vals = {
        "full_name": field(d, "full_name", required=False, default=u["full_name"], maxlen=100),
        "email": field(d, "email", required=False, default=u["email"], maxlen=120),
        "business_name": field(d, "business_name", required=False, default=u["business_name"], maxlen=120),
        "district": field(d, "district", required=False, default=u["district"], maxlen=60),
        "sector": field(d, "sector", required=False, default=u["sector"], maxlen=60),
        "latitude": field(d, "latitude", "float", required=False, default=u["latitude"], min=-90, max=90),
        "longitude": field(d, "longitude", "float", required=False, default=u["longitude"], min=-180, max=180),
        "vehicle_type": field(d, "vehicle_type", required=False, default=u["vehicle_type"], maxlen=40),
    }
    if vals["email"]:
        from ..common import check_email
        vals["email"] = check_email(vals["email"])
    email_changed = (vals["email"] or None) != (u["email"] or None)
    if email_changed:
        devices.require_unprotected(u)
    db.execute("UPDATE users SET full_name=?, email=?, business_name=?, district=?, sector=?, latitude=?, longitude=?, "
               "vehicle_type=?, updated_at=? WHERE id=?", (*vals.values(), iso(), u["id"]))
    if email_changed:
        db.execute("UPDATE users SET email_verified=0 WHERE id=?", (u["id"],))
    audit.log(db, "PROFILE_UPDATED", u["id"], None, {})
    return jsonify({"user": user_json(db, db.execute("SELECT * FROM users WHERE id=?", (u["id"],)).fetchone())})


@bp.post("/users/me/password")
@login_required()
def change_password():
    db, d = get_db(), json_body()
    if not verify_password(g.user["password_hash"], str(d.get("current_password") or "")):
        raise ApiError("Current password is wrong", 403)
    if g.user["role"] == "admin":
        from ..common import check_staff_password
        check_staff_password(d.get("new_password"))
        if verify_password(g.user["password_hash"], str(d.get("new_password"))):
            raise ApiError("Choose a new password that is different from the old one", 422)
    else:
        check_password_strength(d.get("new_password"))
    db.execute("UPDATE users SET password_hash=?, must_change_password=0, updated_at=? WHERE id=?",
               (hash_password(d["new_password"]), iso(), g.user["id"]))
    signed_out = devices.keep_this_one(db, g.user["id"])      # 1.7: a new password signs the other devices out
    audit.log(db, "PASSWORD_CHANGED", g.user["id"], None, {"devices_signed_out": signed_out})
    return jsonify({"ok": True, "devices_signed_out": signed_out})


@bp.get("/users/me/payment-methods")
@login_required()
def list_methods():
    return jsonify([dict(r) for r in get_db().execute(
        "SELECT id, method_type, label, account_value FROM payment_methods WHERE user_id=? AND is_active=1 ORDER BY id", (g.user["id"],))])


@bp.post("/users/me/payment-methods")
@login_required()
def add_method():
    d = json_body()
    db = get_db()
    devices.require_unprotected(g.user)
    first = not db.execute("SELECT 1 FROM payment_methods WHERE user_id=?", (g.user["id"],)).fetchone()
    mt = field(d, "method_type", choices=("momo_code", "momo_phone", "bank", "other"))
    cur = db.execute("INSERT INTO payment_methods (user_id, method_type, label, account_value, created_at) VALUES (?,?,?,?,?)",
                     (g.user["id"], mt, field(d, "label", maxlen=60), field(d, "account_value", maxlen=80), iso()))
    if not first:
        from ..services.notifier import notify
        notify(db, g.user["id"], "A new payment method was added to your account. If this was not you, protect your account now.", "#/security")
    return jsonify({"id": cur.lastrowid}), 201


@bp.delete("/users/me/payment-methods/<int:mid>")
@login_required()
def delete_method(mid):
    cur = get_db().execute("UPDATE payment_methods SET is_active=0 WHERE id=? AND user_id=?", (mid, g.user["id"]))
    if not cur.rowcount:
        raise ApiError("Payment method not found", 404)
    return jsonify({"ok": True})
