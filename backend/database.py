"""SQLite connection handling.

isolation_level=None means we control transactions explicitly: app.py issues BEGIN IMMEDIATE for every
write request and commits only if the response succeeded, so a failed request never half-saves.
"""
import sqlite3

from flask import current_app, g


def connect(path):
    con = sqlite3.connect(path, isolation_level=None, timeout=15)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    return con


def get_db():
    if "db" not in g:
        g.db = connect(current_app.config["DATABASE_PATH"])
    return g.db


def close_db(_exc=None):
    db = g.pop("db", None)
    if db is not None:
        if db.in_transaction:
            db.execute("ROLLBACK")
        db.close()


# Columns added after version 1.1. SQLite cannot add UNIQUE/CHECK columns, so rules live in the code
# and a unique index protects usernames. Each entry: (table, column, SQL type and default).
MIGRATIONS = [
    ("users", "username", "TEXT"),                     # staff sign-in name (staff only)
    ("users", "staff_role", "TEXT"),                   # owner | it_admin | operations | dispute_reviewer | legal_adviser
    ("users", "totp_secret", "TEXT"),                  # authenticator-app secret (staff)
    ("users", "totp_pending", "TEXT"),                 # secret shown during enrolment, not yet confirmed
    ("users", "must_change_password", "INTEGER NOT NULL DEFAULT 0"),
    ("users", "account_kind", "TEXT NOT NULL DEFAULT 'personal'"),   # personal | company | cooperative
    ("users", "email_verified", "INTEGER NOT NULL DEFAULT 0"),
    ("users", "language", "TEXT NOT NULL DEFAULT 'en'"),
    ("users", "theme", "TEXT NOT NULL DEFAULT 'light'"),
    ("users", "notify_email", "INTEGER NOT NULL DEFAULT 1"),
    ("users", "photo_filename", "TEXT"),
    ("users", "account_status", "TEXT NOT NULL DEFAULT 'active'"),  # active | self_deactivated | suspended | banned | closed
    ("users", "suspended_until", "TEXT"),
    ("users", "status_category", "TEXT"),              # which document was not followed: terms | conduct | role_agreement | privacy
    ("users", "strikes", "INTEGER NOT NULL DEFAULT 0"),
    ("users", "closed_at", "TEXT"),
    ("users", "last_seen_at", "TEXT"),
    ("users", "policy_version", "TEXT"),
    ("users", "google_sub", "TEXT"),                   # 1.3: Google account id ("Continue with Google")
    ("verification_docs", "doc_key", "TEXT"),          # 1.4: document number in standard form (one person, one account)
    ("site_feedback", "contact_name", "TEXT"),         # 1.4: "Contact the team" form for people who cannot log in
    ("site_feedback", "contact_phone", "TEXT"),
    ("users", "daily_tips", "INTEGER NOT NULL DEFAULT 1"),   # 1.6: daily "Did you know?" tips in the app
    ("reports", "post_id", "INTEGER"),                       # 1.6: a report about a community post
    ("users", "old_logins_off", "INTEGER NOT NULL DEFAULT 0"),   # 1.7: 1 = logins made before 1.7 no longer work
    ("users", "protected_until", "TEXT"),                    # 1.7: "Protect my account" locks sensitive changes until then
    ("transactions", "handover_code", "TEXT"),               # 1.7: four numbers the buyer gives when the milk is in hand
    ("transactions", "handover_confirmed_at", "TEXT"),
    ("transactions", "handover_note", "TEXT"),               # why the milk was handed over without the code
]


def _upgrade_otp_purposes(con):
    """1.4 adds the 'phone_change' code purpose. SQLite cannot change a CHECK rule, so an older otp_codes table is
    copied into a new one with the wider rule (codes only live 10 minutes, but they are copied anyway)."""
    row = con.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='otp_codes'").fetchone()
    if not row or "phone_change" in row[0]:
        return
    con.execute("BEGIN IMMEDIATE")
    try:
        con.execute("ALTER TABLE otp_codes RENAME TO otp_codes_old")
        con.execute("""CREATE TABLE otp_codes (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          user_id INTEGER NOT NULL REFERENCES users(id),
          purpose TEXT NOT NULL CHECK (purpose IN ('reset','email_verify','staff_login','phone_change')),
          channel TEXT NOT NULL CHECK (channel IN ('email','whatsapp')),
          code_hash TEXT NOT NULL,
          target TEXT,
          attempts INTEGER NOT NULL DEFAULT 0,
          expires_at TEXT NOT NULL,
          used_at TEXT,
          created_at TEXT NOT NULL)""")
        con.execute("INSERT INTO otp_codes SELECT id, user_id, purpose, channel, code_hash, target, attempts, expires_at, used_at, "
                    "created_at FROM otp_codes_old")
        con.execute("DROP TABLE otp_codes_old")
        con.execute("CREATE INDEX IF NOT EXISTS idx_otp_user ON otp_codes(user_id, purpose)")
        con.execute("COMMIT")
    except Exception:
        con.execute("ROLLBACK")
        raise


def migrate(con):
    _upgrade_otp_purposes(con)
    for table, column, decl in MIGRATIONS:
        cols = {r[1] for r in con.execute(f"PRAGMA table_info({table})")}
        if column not in cols:
            con.execute(f"ALTER TABLE {table} ADD COLUMN {column} {decl}")
    con.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_users_username ON users(username) WHERE username IS NOT NULL")
    con.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_users_google ON users(google_sub) WHERE google_sub IS NOT NULL")
    con.execute("CREATE INDEX IF NOT EXISTS idx_docs_key ON verification_docs(doc_key)")
    # fill the standard document number for documents uploaded before version 1.4
    import re
    for r in con.execute("SELECT id, doc_number FROM verification_docs WHERE doc_key IS NULL AND doc_number IS NOT NULL").fetchall():
        k = re.sub(r"[\s\-./]", "", r[1] or "").upper()
        if len(k) >= 4:
            con.execute("UPDATE verification_docs SET doc_key=? WHERE id=?", (k, r[0]))
    con.execute("UPDATE users SET account_status='suspended' WHERE is_active=0 AND account_status='active'")
    con.execute("UPDATE users SET staff_role='owner' WHERE role='admin' AND staff_role IS NULL")


def init_db(db_path, schema_path):
    con = connect(db_path)
    try:
        con.execute("PRAGMA journal_mode = WAL")
        with open(schema_path, encoding="utf-8") as fh:
            con.executescript(fh.read())
        migrate(con)
    finally:
        con.close()


def rows(cur):
    return [dict(r) for r in cur.fetchall()]
