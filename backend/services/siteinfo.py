"""Business and legal details shown on the Privacy Policy page (legal.html).

The owner fills them in the staff console (Console > Business and legal details). Empty fields show
"not yet published" on the page, so the site works while the business is still being set up.
Only the keys below are accepted; values are plain text (the page inserts them as text, never as HTML)."""
from ..common import ApiError, iso

# key, label shown to the owner, group, maximum length, hint
FIELDS = [
    ("operator_name", "Legal name of the business (or your name as sole trader)", "business", 120, "e.g. AmataShield Ltd"),
    ("registration_number", "RDB registration number / TIN", "business", 60, ""),
    ("address", "Physical address in Rwanda", "business", 200, "e.g. KG 7 Ave, Kacyiru, Kigali"),
    ("phone", "Business phone", "business", 40, "+250 7..."),
    ("email", "Business email", "business", 120, ""),
    ("whatsapp", "WhatsApp for support", "business", 40, ""),
    ("dpo_name", "Data protection officer: name", "privacy", 120, "You can be the DPO at first"),
    ("dpo_email", "Data protection officer: email", "privacy", 120, ""),
    ("dpo_phone", "Data protection officer: phone", "privacy", 40, ""),
    ("complaint_officer_name", "Complaint officer: name", "complaints", 120, ""),
    ("complaint_officer_phone", "Complaint officer: phone", "complaints", 40, ""),
    ("complaint_officer_email", "Complaint officer: email", "complaints", 120, ""),
    ("hosting_region", "Where Render keeps the servers", "providers", 120, "e.g. Frankfurt, Germany (European Union)"),
    ("email_provider", "Email provider and its country", "providers", 120, "e.g. Brevo (France, European Union)"),
    ("ncsa_certificate", "NCSA data controller certificate number", "registrations", 80, "Leave empty until registered"),
    ("transfer_authorisation", "NCSA authorisation to store/transfer data abroad", "registrations", 120, "Leave empty until granted"),
    ("rica_licence", "RICA e-commerce / online intermediary licence number", "registrations", 80, "Leave empty until granted"),
    ("policy_effective_date", "Privacy Policy 1.1 effective date", "registrations", 40, "e.g. 2 December 2026"),
]
KEYS = {f[0]: f for f in FIELDS}


def get_all(db):
    rows = {r["key"]: r["value"] for r in db.execute("SELECT key, value FROM site_info")}
    return {k: rows.get(k, "") for k in KEYS}


def save(db, values, actor_id):
    """Save the given keys. Empty text clears a field. Returns the list of keys that changed."""
    if not isinstance(values, dict):
        raise ApiError("Send the details as a JSON object", 400)
    unknown = [k for k in values if k not in KEYS]
    if unknown:
        raise ApiError("Unknown field: " + ", ".join(unknown[:5]), 422)
    current, changed, ts = get_all(db), [], iso()
    for k, v in values.items():
        if v is None:
            v = ""
        if not isinstance(v, (str, int, float)) or isinstance(v, bool):
            raise ApiError(f"'{k}' must be text", 422)
        v = " ".join(str(v).split())            # one line, no control characters
        if len(v) > KEYS[k][3]:
            raise ApiError(f"'{KEYS[k][1]}' is too long (maximum {KEYS[k][3]} characters)", 422)
        if v == current[k]:
            continue
        if v:
            db.execute("INSERT INTO site_info (key, value, updated_at, updated_by) VALUES (?,?,?,?) "
                       "ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at, "
                       "updated_by=excluded.updated_by", (k, v, ts, actor_id))
        else:
            db.execute("DELETE FROM site_info WHERE key=?", (k,))
        changed.append(k)
    return changed


def form(db):
    vals = get_all(db)
    return [{"key": k, "label": lab, "group": grp, "maxlen": ml, "hint": hint, "value": vals[k]} for k, lab, grp, ml, hint in FIELDS]
