"""Help-assistant knowledge that staff train in the website (Staff console > Train the help assistant).

"Training" here means teaching by examples: a staff member writes a question and its answer in English and/or
Kinyarwanda (plus optional extra keywords). The help chat then answers matching questions with that answer, and
Gemini (if a key is set) may use the trained answers as its only facts. No model weights are changed, so a wrong
answer is fixed at once by editing the entry, and every change is recorded in the audit history.
Questions the assistant could not answer are listed for staff (without any user identity) so they know what to teach.
"""
import re

from ..common import iso
from .faq import FAQ, best_match

STOP = set("""a an and are be can do does for from get have how i if in is it me my of on or so the to what when where
which who why will with you your am ni na ya wa cya rya bya za ku mu kuri ko iki ese nte he bite kandi cyangwa
ndashaka nshobora ushobora""".split())


def norm(text):
    return " ".join(re.findall(r"[a-z0-9']+", (text or "").lower()))


def words(text):
    return {w for w in re.findall(r"[a-z0-9']+", (text or "").lower()) if len(w) >= 3 and w not in STOP}


def mask(text):
    """Remove personal details before a question is kept: emails, phone numbers and other long numbers."""
    t = re.sub(r"\S+@\S+", "[email]", text or "")
    t = re.sub(r"\+?\d[\d\s-]{5,}\d", "[number]", t)
    return t.strip()[:300]


def score_entry(e, question):
    q, qn, qw = (question or "").lower(), norm(question), words(question)
    s = 0
    for side in ("question_en", "question_rw"):
        if e[side] and norm(e[side]) == qn:
            return 100                                # the same question was trained
    for k in [x.strip().lower() for x in (e["keywords"] or "").split(",") if x.strip()]:
        if " " in k:
            s += 2 if k in q else 0
        elif k in qw or (len(k) >= 5 and k in q):
            s += 2
    trained = words(e["question_en"]) | words(e["question_rw"])
    s += len(qw & trained)
    if trained and len(qw & trained) >= max(2, int(len(trained) * 0.6)):
        s += 2                                         # most of the trained question's words are present
    return s


def answer_of(e, lang):
    a = e["answer_rw"] if lang == "rw" else e["answer_en"]
    return a or e["answer_en"] or e["answer_rw"]


def best(db, question, lang):
    """Return (answer, source, topic, score) using trained entries first, then the built-in FAQ."""
    top, top_s = None, 0
    for e in db.execute("SELECT * FROM kb_entries WHERE is_active=1"):
        s = score_entry(e, question)
        if s > top_s:
            top, top_s = e, s
    item, faq_s = best_match(question)
    if top is not None and top_s >= 2 and top_s >= faq_s:       # staff-trained answers win ties
        return answer_of(top, lang), "trained", top["public_id"], top_s
    if item and faq_s >= 2:
        return item[lang], "faq", item["id"], faq_s
    return None, None, None, max(top_s, faq_s)


def weak(question, lang):
    item, s = best_match(question)
    return (item[lang], "faq", item["id"]) if item and s >= 1 else (None, None, None)


def facts(db, lang):
    """All knowledge as plain facts, for Gemini: built-in FAQ plus trained answers."""
    out = [f"- {x[lang]}" for x in FAQ]
    for e in db.execute("SELECT * FROM kb_entries WHERE is_active=1 ORDER BY id"):
        q = (e["question_rw"] if lang == "rw" else e["question_en"]) or e["question_en"] or e["question_rw"] or ""
        out.append(f"- Q: {q} A: {answer_of(e, lang)}")
    return "\n".join(out)


def log_unanswered(db, question, lang):
    q = mask(question)
    n = norm(q)
    if len(n) < 4:
        return
    now = iso()
    if db.execute("UPDATE kb_unanswered SET times=times+1, last_at=?, status=CASE WHEN status='ANSWERED' THEN 'OPEN' ELSE status END "
                  "WHERE norm=?", (now, n)).rowcount == 0:
        db.execute("INSERT INTO kb_unanswered (question, norm, lang, first_at, last_at) VALUES (?,?,?,?,?)", (q, n, lang, now, now))


def entry_json(e):
    return {k: e[k] for k in ("public_id", "question_en", "answer_en", "question_rw", "answer_rw", "keywords", "uses",
                              "created_at", "updated_at")} | {"id": e["public_id"], "is_active": bool(e["is_active"])}
