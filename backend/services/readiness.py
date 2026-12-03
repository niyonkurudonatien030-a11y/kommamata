"""What an account must have before it may post milk, a buy request, or book (that is, start a deal):
  * at least one way to be paid or to pay: MoMo Pay code, MoMo wallet number or bank account;
  * an identity document (personal accounts and farmers: ID, passport, driving licence or another identity document)
    or a legal document (companies and cooperatives: RDB registration, RCA certificate or another legal document),
    uploaded and not refused. These make rules enforceable (Terms of Use, section on enforcement)."""
from ..common import ApiError

PAY_TYPES = ("momo_code", "momo_phone", "bank")
PERSONAL_DOCS = ("national_id", "passport", "driving_licence", "other_id")
NUMBER_REQUIRED = ("national_id", "passport", "driving_licence", "company_registration", "cooperative_certificate")
ORG_DOCS = ("company_registration", "cooperative_certificate", "other_legal")

MESSAGES = {
    "payment_method": "Add a payment method (MoMo Pay code, MoMo wallet or bank account) in Me > How I can be paid.",
    "identity_document": "Upload your ID (or another identity document) in Me > Verification.",
    "legal_document": "Upload your legal documents (RDB registration, RCA certificate or another legal document) in Me > Verification.",
}


def docs_for(kind):
    return ORG_DOCS if kind in ("company", "cooperative") else PERSONAL_DOCS


def missing(db, user):
    out = []
    if user["role"] == "admin":
        return out
    if not db.execute(f"SELECT 1 FROM payment_methods WHERE user_id=? AND is_active=1 AND method_type IN ({','.join('?' * len(PAY_TYPES))})",
                      (user["id"], *PAY_TYPES)).fetchone():
        out.append("payment_method")
    allowed = docs_for(user["account_kind"])
    if not db.execute(f"SELECT 1 FROM verification_docs WHERE user_id=? AND status!='REJECTED' AND doc_type IN ({','.join('?' * len(allowed))})",
                      (user["id"], *allowed)).fetchone():
        out.append("legal_document" if user["account_kind"] in ("company", "cooperative") else "identity_document")
    return out


def require_ready(db, user):
    from flask import current_app
    if not current_app.config.get("REQUIRE_TRADE_SETUP", True):
        return
    m = missing(db, user)
    if m:
        e = ApiError("Before you can post or book milk: " + " ".join(MESSAGES[x] for x in m), 409, "SETUP_NEEDED")
        e.extra = {"missing": m}
        raise e


# ---------------------------------------------------------------- one person (or company), one account
def doc_key(number):
    """The document number in a standard form (capitals, no spaces, dashes, dots or slashes), used to find
    the same ID or registration number on two accounts. Very short numbers are ignored."""
    import re
    k = re.sub(r"[\s\-./]", "", str(number or "")).upper()
    return k if len(k) >= 4 else None


def check_document_free(db, number, user_id=None):
    """Refuse a document number that already belongs to another account (except accounts the owner deleted).
    A banned person cannot come back with a new phone number and the same ID: they are told to appeal instead."""
    key = doc_key(number)
    if not key:
        return None
    row = db.execute("SELECT u.id, u.account_status FROM verification_docs v JOIN users u ON u.id=v.user_id "
                     "WHERE v.doc_key=? AND u.id IS NOT ? AND u.account_status!='closed' "
                     "ORDER BY CASE u.account_status WHEN 'banned' THEN 0 WHEN 'suspended' THEN 1 ELSE 2 END LIMIT 1",
                     (key, user_id)).fetchone()
    if row:
        if row["account_status"] in ("banned", "suspended"):
            raise ApiError("This document belongs to an account that is suspended or banned, so a new account cannot be "
                           "opened with it. If you think the decision was wrong, use 'Send an appeal' on the login page.",
                           409, "ID_BLOCKED")
        raise ApiError("This document number is already used by another AmataShield account. One person or company may "
                       "have only one account: log in to it (use 'Forgot password?' if needed). If someone else used your "
                       "document, use 'Contact the team' on the login page.", 409, "ID_IN_USE")
    return key


def check_file_free(db, sha, user_id=None):
    """The very same file (same SHA-256 fingerprint) may not be used as the document of two accounts."""
    if db.execute("SELECT 1 FROM verification_docs v JOIN users u ON u.id=v.user_id WHERE v.sha256=? AND u.id IS NOT ? "
                  "AND u.account_status!='closed' AND v.sha256!='demo'", (sha, user_id)).fetchone():
        raise ApiError("This exact document file is already used by another account. Upload a photo of your own document.",
                       409, "ID_IN_USE")
