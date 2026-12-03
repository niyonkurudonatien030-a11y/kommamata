"""Staff tools added in version 1.3:
  * Train the help assistant: questions and answers in English and Kinyarwanda, a test box, unanswered questions.
  * Email: see whether automatic email works, send a test email, retry failed emails.
Every change is written to the audit history."""
from flask import Blueprint, current_app, g, jsonify, request

from .. import audit
from ..common import ApiError, check_email, field, iso, json_body, new_public_id
from ..database import get_db, rows
from ..services import knowledge, mailer
from ..staff import staff_required

bp = Blueprint("kb", __name__, url_prefix="/api/staff")


def _clean(d):
    out = {}
    for k in ("question_en", "answer_en", "question_rw", "answer_rw"):
        v = str(d.get(k) or "").strip()
        lim = 300 if k.startswith("question") else 2000
        if len(v) > lim:
            raise ApiError(f"{k.replace('_', ' ')} is too long (at most {lim} characters)", 422)
        out[k] = v or None
    kw = [x.strip().lower() for x in str(d.get("keywords") or "").split(",") if x.strip()]
    out["keywords"] = ", ".join(dict.fromkeys(kw))[:400]
    if not (out["answer_en"] or out["answer_rw"]):
        raise ApiError("Write the answer in English, Kinyarwanda or both", 422)
    if out["answer_en"] and not out["question_en"] and not kw:
        raise ApiError("Write the English question (or some keywords) for the English answer", 422)
    if out["answer_rw"] and not out["question_rw"] and not kw:
        raise ApiError("Andika ikibazo mu Kinyarwanda (or some keywords) for the Kinyarwanda answer", 422)
    return out


def _entry(db, pid):
    e = db.execute("SELECT * FROM kb_entries WHERE public_id=?", (pid,)).fetchone()
    if not e:
        raise ApiError("Entry not found", 404)
    return e


@bp.get("/kb")
@staff_required("kb.manage")
def kb_list():
    db = get_db()
    q = (request.args.get("q") or "").strip().lower()
    items = [knowledge.entry_json(e) for e in db.execute("SELECT * FROM kb_entries ORDER BY is_active DESC, updated_at DESC")]
    if q:
        items = [i for i in items if q in " ".join(str(i[k] or "") for k in ("question_en", "answer_en", "question_rw", "answer_rw", "keywords")).lower()]
    unanswered = rows(db.execute("SELECT id, question, lang, times, last_at FROM kb_unanswered WHERE status='OPEN' "
                                 "ORDER BY times DESC, last_at DESC LIMIT 50"))
    from ..services.faq import FAQ
    return jsonify({"entries": items, "unanswered": unanswered, "builtin_count": len(FAQ),
                    "ai_enabled": bool(current_app.config.get("GEMINI_API_KEY"))})


@bp.post("/kb")
@staff_required("kb.manage")
def kb_add():
    db, d = get_db(), json_body()
    v = _clean(d)
    pid, now = new_public_id("KB"), iso()
    db.execute("INSERT INTO kb_entries (public_id, question_en, answer_en, question_rw, answer_rw, keywords, created_by, updated_by, "
               "created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
               (pid, v["question_en"], v["answer_en"], v["question_rw"], v["answer_rw"], v["keywords"], g.user["id"], g.user["id"], now, now))
    uq = d.get("unanswered_id")
    if uq:
        db.execute("UPDATE kb_unanswered SET status='ANSWERED' WHERE id=?", (int(uq),))
    audit.log(db, "KB_ENTRY_ADDED", g.user["id"], None, {"entry": pid, "q_en": v["question_en"], "q_rw": v["question_rw"]})
    return jsonify(knowledge.entry_json(_entry(db, pid))), 201


@bp.post("/kb/<pid>")
@staff_required("kb.manage")
def kb_edit(pid):
    db = get_db()
    _entry(db, pid)
    v = _clean(json_body())
    db.execute("UPDATE kb_entries SET question_en=?, answer_en=?, question_rw=?, answer_rw=?, keywords=?, updated_by=?, updated_at=? "
               "WHERE public_id=?", (v["question_en"], v["answer_en"], v["question_rw"], v["answer_rw"], v["keywords"], g.user["id"], iso(), pid))
    audit.log(db, "KB_ENTRY_EDITED", g.user["id"], None, {"entry": pid})
    return jsonify(knowledge.entry_json(_entry(db, pid)))


@bp.post("/kb/<pid>/toggle")
@staff_required("kb.manage")
def kb_toggle(pid):
    db = get_db()
    e = _entry(db, pid)
    db.execute("UPDATE kb_entries SET is_active=?, updated_by=?, updated_at=? WHERE id=?", (0 if e["is_active"] else 1, g.user["id"], iso(), e["id"]))
    audit.log(db, "KB_ENTRY_" + ("HIDDEN" if e["is_active"] else "SHOWN"), g.user["id"], None, {"entry": pid})
    return jsonify({"ok": True, "is_active": not e["is_active"]})


@bp.delete("/kb/<pid>")
@staff_required("kb.manage")
def kb_delete(pid):
    db = get_db()
    e = _entry(db, pid)
    db.execute("DELETE FROM kb_entries WHERE id=?", (e["id"],))
    audit.log(db, "KB_ENTRY_DELETED", g.user["id"], None, {"entry": pid, "q_en": e["question_en"], "q_rw": e["question_rw"]})
    return jsonify({"ok": True})


@bp.post("/kb/test")
@staff_required("kb.manage")
def kb_test():
    from .assistant import answer
    d = json_body()
    q = field(d, "message", maxlen=500)
    lang = field(d, "lang", required=False, default="en", choices=("en", "rw"))
    return jsonify(answer(get_db(), q, lang, log=False))


@bp.post("/kb/unanswered/<int:uid>/ignore")
@staff_required("kb.manage")
def kb_ignore(uid):
    get_db().execute("UPDATE kb_unanswered SET status='IGNORED' WHERE id=?", (uid,))
    return jsonify({"ok": True})


# ------------------------------------------------------------------ email
@bp.get("/email")
@staff_required("system")
def email_status():
    db, cfg = get_db(), current_app.config
    return jsonify({"provider": mailer.provider(cfg), "ready": mailer.ready(cfg), "mail_from": cfg.get("MAIL_FROM") or None,
                    "public_url": mailer.public_url(cfg) or None, "counts": mailer.stats(db),
                    "recent": rows(db.execute("SELECT id, to_addr, subject, status, attempts, provider, last_error, created_at, sent_at "
                                              "FROM email_outbox ORDER BY id DESC LIMIT 30"))})


@bp.post("/email/test")
@staff_required("system")
def email_test():
    db, d = get_db(), json_body()
    to = check_email(field(d, "to", maxlen=120))
    if not mailer.enabled():
        raise ApiError("Email is not configured. Set BREVO_API_KEY and MAIL_FROM in Render > Environment.", 409)
    mailer.queue(to, "AmataShield test email", "This is a test. Automatic email from AmataShield works.\n"
                 f"Sent at {iso()} by {g.user['full_name']}.", "#/staff/email")
    audit.log(db, "EMAIL_TEST_QUEUED", g.user["id"], None, {"to": to})
    return jsonify({"ok": True, "message": "Queued. It is sent within a few seconds; refresh to see the result."})


@bp.post("/email/retry")
@staff_required("system")
def email_retry():
    db = get_db()
    n = db.execute("UPDATE email_outbox SET status='PENDING', attempts=0, next_try_at=? WHERE status='FAILED' AND body!=''",
                   (iso(),)).rowcount
    audit.log(db, "EMAIL_RETRY", g.user["id"], None, {"count": n})
    if n:
        from flask import g as _g
        _g.mail_pending = True
    return jsonify({"ok": True, "count": n,
                    "message": f"{n} email(s) queued again." if n else "Nothing to retry (failed emails lose their text for safety)."})
