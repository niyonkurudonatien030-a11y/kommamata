"""AmataShield application factory.   Run:  python run.py"""
import logging
from pathlib import Path

from flask import Flask, g, jsonify, redirect, request, send_from_directory
from werkzeug.exceptions import HTTPException

from .common import ApiError
from .config import load_config
from .database import close_db, get_db, init_db
from .security import check_csrf, load_user
from .services import mailer, push

VERSION = "1.7.2"


def mailer_ready(c):
    return mailer.ready(c)


def load_sample_if_empty(cfg):
    """LOAD_SAMPLE_DATA=1 (or DEMO_DATA=1, the name used by the first deployment) fills an EMPTY database with the
    fictional demo users and listings. Useful on Render's free plan, where the disk is wiped at every restart.
    The demo staff password is public, so the demo staff account is switched off on servers. Never use with real users."""
    if not cfg.get("LOAD_SAMPLE_DATA"):
        return
    import sqlite3
    from .database import connect
    con = connect(cfg["DATABASE_PATH"])
    try:
        if con.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
            try:
                with open(Path(cfg["SCHEMA_PATH"]).parent / "sample_data.sql", encoding="utf-8") as fh:
                    con.executescript(fh.read())
                con.execute("UPDATE users SET is_active=0, account_status='suspended', username=NULL WHERE public_id='U-DEMO0001'")
                logging.warning("Empty database: fictional demo data loaded (demo staff account switched off)")
            except (sqlite3.IntegrityError, sqlite3.OperationalError) as exc:   # another worker did it first
                logging.info("Demo data skipped: %s", exc)
    finally:
        con.close()


def bootstrap_admin_phone(cfg):
    """First deployment used ADMIN_PHONE / ADMIN_PASSWORD. Version 1.2 turns them into the owner STAFF account:
    sign in at /staff.html with the name "admin" and ADMIN_PASSWORD; you are then asked for a new 12-character
    password and to set up an authenticator app."""
    phone_raw, password = cfg.get("ADMIN_PHONE"), cfg.get("ADMIN_PASSWORD")
    if not phone_raw or not password:
        return
    import sqlite3
    from .common import ApiError, check_password_strength, iso, new_public_id, normalise_phone
    from .database import connect
    from .security import hash_password
    try:
        phone = normalise_phone(phone_raw)
        check_password_strength(password)
    except ApiError as exc:
        logging.error("ADMIN_PHONE / ADMIN_PASSWORD ignored: %s", exc.message)
        STAFF_SETUP["status"] = "ADMIN_PHONE / ADMIN_PASSWORD ignored: " + exc.message
        return
    con = connect(cfg["DATABASE_PATH"])
    try:
        row = con.execute("SELECT * FROM users WHERE phone=?", (phone,)).fetchone()
        name_taken = con.execute("SELECT 1 FROM users WHERE username='admin'").fetchone()
        if row:
            if row["role"] == "admin" and not row["username"] and not name_taken:
                con.execute("UPDATE users SET username='admin', staff_role=COALESCE(staff_role,'owner') WHERE id=?", (row["id"],))
            return
        ts = iso()
        try:
            con.execute("INSERT INTO users (public_id, full_name, phone, password_hash, role, staff_role, username, must_change_password, "
                        "is_verified, consent_at, created_at, updated_at) VALUES (?,?,?,?,'admin','owner',?,1,1,?,?,?)",
                        (new_public_id("U"), cfg.get("ADMIN_NAME") or "System Administrator", phone, hash_password(password),
                         None if name_taken else "admin", ts, ts, ts))
            logging.warning("Owner staff account created from ADMIN_PHONE (staff name: admin)")
        except sqlite3.IntegrityError:
            pass
    finally:
        con.close()


STAFF_SETUP = {"status": "not set: add STAFF_OWNER_USERNAME and STAFF_OWNER_PASSWORD in the server settings"}


def bootstrap_owner(cfg):
    """Render's free plan has no shell, so the first owner account can be created from environment variables
    (STAFF_OWNER_USERNAME / STAFF_OWNER_PASSWORD / STAFF_OWNER_EMAIL). Nothing happens if it already exists."""
    username, password = cfg.get("STAFF_OWNER_USERNAME"), cfg.get("STAFF_OWNER_PASSWORD")
    if not username or not password:
        return
    from .common import check_staff_password, iso, new_public_id
    from .database import connect
    from .security import hash_password
    try:
        check_staff_password(password)
    except Exception:
        STAFF_SETUP["status"] = "STAFF_OWNER_PASSWORD is too weak (needs 12+ characters with a-z, A-Z, 0-9 and a symbol)"
        logging.error("STAFF_OWNER_PASSWORD is too weak; owner account not created. Use 12+ characters with small and "
                      "capital letters, a number and a symbol.")
        return
    con = connect(cfg["DATABASE_PATH"])
    try:
        row = con.execute("SELECT id FROM users WHERE username=?", (username.lower(),)).fetchone()
        if row:
            if cfg.get("STAFF_OWNER_RESET"):
                con.execute("UPDATE users SET password_hash=?, totp_secret=NULL, totp_pending=NULL, is_active=1, "
                            "role='admin', staff_role='owner', must_change_password=0 WHERE id=?", (hash_password(password), row["id"]))
                logging.warning("Owner staff account '%s': password and authenticator reset from STAFF_OWNER_RESET=1. "
                                "Remove STAFF_OWNER_RESET now.", username)
            STAFF_SETUP["status"] = "ok"
            return
        ts = iso()
        con.execute("INSERT INTO users (public_id, full_name, phone, email, password_hash, role, staff_role, username, "
                    "consent_at, created_at, updated_at, is_verified) VALUES (?,?,?,?,?,'admin','owner',?,?,?,?,1)",
                    (new_public_id("U"), "Owner", f"staff:{username.lower()}", cfg.get("STAFF_OWNER_EMAIL") or None,
                     hash_password(password), username.lower(), ts, ts, ts))
        logging.warning("Owner staff account '%s' created from environment variables", username)
        STAFF_SETUP["status"] = "ok"
    finally:
        con.close()


def create_app(overrides=None):
    cfg = load_config(overrides)
    app = Flask(__name__, static_folder=None)
    app.config.update(cfg)
    Path(cfg["DATA_DIR"]).mkdir(parents=True, exist_ok=True)
    Path(cfg["EVIDENCE_DIR"]).mkdir(parents=True, exist_ok=True)
    Path(cfg["DOCS_DIR"]).mkdir(parents=True, exist_ok=True)
    Path(cfg["POSTS_DIR"]).mkdir(parents=True, exist_ok=True)
    init_db(cfg["DATABASE_PATH"], cfg["SCHEMA_PATH"])
    load_sample_if_empty(cfg)
    STAFF_SETUP["status"] = "not set: add STAFF_OWNER_USERNAME and STAFF_OWNER_PASSWORD in the server settings"
    bootstrap_owner(cfg)
    bootstrap_admin_phone(cfg)
    if cfg.get("ON_RENDER") and not cfg.get("STORAGE_PERSISTENT"):
        logging.warning("TEMPORARY STORAGE: the database and uploads are lost on every redeploy or restart. "
                        "Attach a persistent disk and set STORAGE_PERSISTENT=1 for real use.")
    if cfg.get("TRUST_PROXY"):
        # Render (and most hosts) put a proxy in front of the app: use the real visitor IP for login throttling
        from werkzeug.middleware.proxy_fix import ProxyFix
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)
    app.teardown_appcontext(close_db)

    from .routes import (account, admin, ai, assistant, auth, chat, community, dashboard, disputes, kb, listings, payments,
                         posts, safety, staff, subscriptions, transactions)
    for module in (auth, account, listings, transactions, payments, disputes, ai, dashboard, admin, staff, community,
                   subscriptions, assistant, kb, chat, posts, safety):
        app.register_blueprint(module.bp)

    @app.before_request
    def guard():
        if not request.path.startswith("/api/"):
            return
        check_csrf()
        db = get_db()
        if request.method not in ("GET", "HEAD", "OPTIONS") and not request.path.endswith("/eta"):
            db.execute("BEGIN IMMEDIATE")   # (/eta opens its own short write after the slow Google call)  # one writer at a time; everything below commits or rolls back together
        load_user()
        mailer.ensure_worker(app.config)   # starts the automatic email sender once in each server process

    @app.after_request
    def finish(resp):
        db = g.get("db")
        committed = resp.status_code < 400
        if db is not None and db.in_transaction:
            db.execute("COMMIT" if committed else "ROLLBACK")
        mailer.flush(committed)
        if db is not None:
            push.flush(db, committed)
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["X-Frame-Options"] = "DENY"
        resp.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"   # Google sign-in needs the origin
        if app.config["SESSION_COOKIE_SECURE"]:
            resp.headers["Strict-Transport-Security"] = "max-age=15552000"
        resp.headers["Permissions-Policy"] = "camera=(self), geolocation=(self), microphone=()"
        if not request.path.startswith("/api/"):
            resp.headers["Content-Security-Policy"] = (
                "default-src 'self'; img-src 'self' data: blob: https://*.googleusercontent.com; media-src 'self' blob:; "
                "script-src 'self' https://accounts.google.com/gsi/client; style-src 'self' https://accounts.google.com/gsi/style; "
                "frame-src https://accounts.google.com/gsi/; connect-src 'self' https://accounts.google.com/gsi/ https://bwiyandai.onrender.com; "
                "worker-src 'self'; frame-ancestors 'none'")
        elif resp.mimetype == "application/json":
            resp.headers["Cache-Control"] = "no-store"
        return resp

    @app.errorhandler(ApiError)
    def api_error(e):
        return jsonify({**getattr(e, "extra", {}), "error": e.message, "code": e.code}), e.status

    @app.errorhandler(HTTPException)
    def http_error(e):
        if request.path.startswith("/api/"):
            msg = "File is too large" if e.code == 413 else e.description
            return jsonify({"error": msg}), e.code
        return e

    @app.errorhandler(Exception)
    def unexpected(e):
        logging.exception("Unhandled error")
        return jsonify({"error": "Something went wrong on the server. Please try again."}), 500

    def _staff_status():
        """Tells the owner, without revealing any name or password, whether a staff account exists."""
        import sqlite3
        from .database import connect
        try:
            con = connect(app.config["DATABASE_PATH"])
            n = con.execute("SELECT COUNT(*) FROM users WHERE role='admin' AND is_active=1 AND username IS NOT NULL").fetchone()[0]
            con.close()
        except sqlite3.Error:
            return "unknown"
        if n:
            return "ok (%d staff account%s)" % (n, "" if n == 1 else "s")
        return STAFF_SETUP["status"]

    @app.get("/api/health")
    def health():
        import sqlite3
        from .database import connect
        try:
            con = connect(app.config["DATABASE_PATH"])
            con.execute("SELECT 1 FROM users LIMIT 1")
            con.close()
            db_ok = True
        except sqlite3.Error:
            db_ok = False
        return jsonify({"status": "ok" if db_ok else "database-error", "service": "AmataShield", "version": VERSION,
                        "storage": "persistent" if app.config.get("STORAGE_PERSISTENT") else "temporary",
                        "demo_data": bool(app.config.get("LOAD_SAMPLE_DATA")), "gemini": bool(app.config["GEMINI_API_KEY"]),
                        "google_maps": bool(app.config["GOOGLE_MAPS_API_KEY"]),
                        "email": mailer_ready(app.config), "email_provider": mailer.provider(app.config),
                        "booking_hold_seconds": app.config["BOOKING_HOLD_SECONDS"],
                        "staff_owner": _staff_status(),
                        "android_app": ("linked: " + app.config["ANDROID_PACKAGE_NAME"]) if (app.config["ANDROID_PACKAGE_NAME"]
                                        and app.config["ANDROID_SHA256_FINGERPRINTS"]) else "not linked"}), (200 if db_ok else 500)

    @app.get("/api/public/config")
    def public_config():
        c = app.config
        return jsonify({"version": VERSION, "policy_version": c["POLICY_VERSION"], "policy_date": c["POLICY_DATE"],
                        "email_enabled": mailer_ready(c), "support_whatsapp": c["SUPPORT_WHATSAPP"],
                        "contact_email": c["CONTACT_EMAIL"], "contact_phone": c["CONTACT_PHONE"],
                        "profile_photos": c["PROFILE_PHOTOS_ENABLED"], "booking_hold_seconds": c["BOOKING_HOLD_SECONDS"],
                        "ai_enabled": bool(c["GEMINI_API_KEY"]), "google_client_id": c.get("GOOGLE_CLIENT_ID") or None,
                        "registration_doc_required": c.get("REGISTRATION_DOC_REQUIRED", True)})

    @app.get("/api/public/site-info")
    def public_site_info():
        """Business and legal details for the Privacy Policy page; empty fields are sent as empty text."""
        from .services import siteinfo
        return jsonify(siteinfo.get_all(get_db()))

    # ---- frontend ----
    frontend = Path(cfg["FRONTEND_DIR"])

    @app.get("/")
    def home():
        return send_from_directory(frontend, "index.html")

    @app.get("/sw.js")
    def service_worker():
        # Must be served from the site root so it may show notifications for the whole site
        resp = send_from_directory(frontend, "sw.js", mimetype="application/javascript")
        resp.headers["Cache-Control"] = "no-cache"
        resp.headers["Service-Worker-Allowed"] = "/"
        return resp

    @app.get("/manifest.webmanifest")
    def manifest():
        resp = send_from_directory(frontend, "manifest.webmanifest", mimetype="application/manifest+json")
        resp.headers["Cache-Control"] = "no-cache"
        return resp

    @app.get("/.well-known/assetlinks.json")
    def assetlinks():
        """Digital Asset Links for the Android app: proves the APK and this site belong to the same owner, so the
        app opens full screen. Empty list until ANDROID_PACKAGE_NAME and ANDROID_SHA256_FINGERPRINTS are set."""
        pkg, fps = app.config["ANDROID_PACKAGE_NAME"], app.config["ANDROID_SHA256_FINGERPRINTS"]
        data = [] if not (pkg and fps) else [{
            "relation": ["delegate_permission/common.handle_all_urls"],
            "target": {"namespace": "android_app", "package_name": pkg, "sha256_cert_fingerprints": fps}}]
        resp = jsonify(data)
        resp.headers["Cache-Control"] = "no-cache"
        return resp

    # 1.7.2: the real Android app. Put the file at frontend/assets/AmataShield.apk; without it the buttons show the steps.
    apk = frontend / "assets" / "AmataShield.apk"

    def apk_ready():
        try:
            with open(apk, "rb") as fh:
                return fh.read(4) == b"PK\x03\x04"          # a real APK, not an empty or broken file
        except OSError:
            return False

    @app.get("/AmataShield.apk")
    def download_apk():
        if not apk_ready():
            return redirect("/download.html")
        resp = send_from_directory(apk.parent, apk.name, mimetype="application/vnd.android.package-archive", as_attachment=True)
        resp.headers["Cache-Control"] = "no-cache"
        return resp

    @app.get("/api/public/android")
    def android_apk():
        ok = apk_ready()
        return jsonify({"apk": ok, "size_mb": round(apk.stat().st_size / 1e6, 1) if ok else None})

    @app.get("/<name>.html")
    def page(name):
        return send_from_directory(frontend, f"{name}.html")

    @app.get("/<folder>/<path:filename>")
    def assets(folder, filename):
        if folder not in ("css", "js", "assets"):
            raise ApiError("Not found", 404)
        return send_from_directory(frontend / folder, filename)

    return app
