"""Help chat: answers from questions and answers trained by staff, then the built-in FAQ (English or Kinyarwanda).
Gemini is used only as a fallback and only with that knowledge as its facts. Chat conversations are not stored;
only questions nobody could answer are kept (masked, without user identity) so staff can teach the answer."""
import time

from flask import Blueprint, current_app, jsonify, request

from ..ai.gemini_client import AIUnavailable, generate
from ..common import ApiError, field, json_body
from ..database import get_db
from ..services import knowledge
from ..services.faq import FALLBACK, suggestions

bp = Blueprint("assistant", __name__, url_prefix="/api")
_hits = {}


def _rate_limit():
    ip = request.remote_addr or "?"
    recent = [t for t in _hits.get(ip, []) if time.time() - t < 60]
    if len(recent) >= 20:
        raise ApiError("Too many questions in one minute. Please wait a moment.", 429)
    recent.append(time.time())
    _hits[ip] = recent


def answer(db, q, lang, log=True):
    text, source, topic, _score = knowledge.best(db, q, lang)
    if text:
        if source == "trained":
            db.execute("UPDATE kb_entries SET uses=uses+1 WHERE public_id=?", (topic,))
        return {"answer": text, "source": source, "topic": topic}
    if current_app.config.get("GEMINI_API_KEY"):
        system = ("You are the AmataShield help assistant. Answer in " + ("Kinyarwanda" if lang == "rw" else "English") +
                  " in at most 4 short sentences, using ONLY the facts below. If the facts do not answer the question, "
                  "say you do not know and suggest sending feedback to the team. Never ask for passwords, PINs or codes.\n"
                  "FACTS:\n" + knowledge.facts(db, lang))
        try:
            ai_text = generate([{"text": q}], system=system, timeout=20)
            if ai_text:
                if log:
                    knowledge.log_unanswered(db, q, lang)
                return {"answer": ai_text, "source": "ai", "topic": None,
                        "note": "AI answer based on the AmataShield knowledge. Check important details with the team."}
        except AIUnavailable:
            pass
    text, source, topic = knowledge.weak(q, lang)
    if text:
        return {"answer": text, "source": source, "topic": topic}
    if log:
        knowledge.log_unanswered(db, q, lang)
    return {"answer": FALLBACK[lang], "source": "fallback", "topic": None}


@bp.post("/assistant")
def ask():
    _rate_limit()
    d = json_body()
    q = field(d, "message", maxlen=500)
    lang = field(d, "lang", required=False, default="en", choices=("en", "rw"))
    out = answer(get_db(), q, lang)
    out["suggestions"] = suggestions(lang)
    return jsonify(out)
