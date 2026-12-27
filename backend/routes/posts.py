"""Community corner "Inka" (1.6): what people feel, photos of their cows, amazina y'inka (cow praise names),
ibyivugo by'amahomvu (herders' praise poems), sayings, and milk and cow vocabulary.

Rules: posts are PUBLIC - visitors without an account can read them (they see only the author's first name,
district and role, never the full name, profile link or phone); posting, liking and reporting need an account.
Photos are re-encoded as JPEG so hidden location data (EXIF/GPS) and anything that is not a picture is removed;
ten posts a day at most; people report posts and staff hide them. A hidden or deleted post disappears everywhere."""
import io
import secrets
from pathlib import Path

from flask import Blueprint, current_app, g, jsonify, request, send_file

from .. import audit
from ..common import ApiError, field, iso, new_public_id
from ..database import get_db
from ..security import login_required
from ..services import blocks
from ..services.notifier import notify, notify_staff
from ..staff import can

bp = Blueprint("posts", __name__, url_prefix="/api")

KINDS = ("feeling", "cow_photo", "amazina", "ibyivugo", "saying", "vocabulary")
MAX_PER_DAY = 10
MAX_SIDE = 1600


def clean_photo(data: bytes) -> bytes:
    """Open the upload as a picture and save a fresh JPEG: drops EXIF (GPS location, phone model) and any
    hidden content; turns the picture the right way up; makes very large photos smaller."""
    from PIL import Image, ImageOps, UnidentifiedImageError
    try:
        im = Image.open(io.BytesIO(data))
        im.load()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
        raise ApiError("Upload a photo (JPG, PNG or WebP)", 415)
    if im.width * im.height > 40_000_000:
        raise ApiError("This photo is too large", 413)
    im = ImageOps.exif_transpose(im).convert("RGB")
    im.thumbnail((MAX_SIDE, MAX_SIDE))
    out = io.BytesIO()
    im.save(out, "JPEG", quality=82, optimize=True)        # no exif= argument: nothing from the original is kept
    return out.getvalue()


def _post_json(db, r, me=None, public=False):
    likes = db.execute("SELECT COUNT(*) FROM post_likes WHERE post_id=?", (r["id"],)).fetchone()[0]
    d = {"id": r["public_id"], "kind": r["kind"], "title": r["title"], "body": r["body"], "created_at": r["created_at"],
         "comments": db.execute("SELECT COUNT(*) FROM post_comments WHERE post_id=? AND status='VISIBLE'", (r["id"],)).fetchone()[0],
         "likes": likes, "has_photo": bool(r["photo_filename"]),
         "author": {"name": r["full_name"].split(" ")[0] if public else r["full_name"], "role": r["role"],
                    "district": r["district"], "verified": bool(r["is_verified"])}}
    if not public:
        d["author"]["id"] = r["author_pid"]
        d["mine"] = me is not None and r["author_id"] == me["id"]
        d["liked"] = me is not None and db.execute("SELECT 1 FROM post_likes WHERE post_id=? AND user_id=?",
                                                   (r["id"], me["id"])).fetchone() is not None
    return d


FEED_SQL = ("SELECT p.*, u.full_name, u.role, u.district, u.is_verified, u.public_id author_pid FROM posts p "
            "JOIN users u ON u.id=p.author_id WHERE p.status='VISIBLE' AND u.account_status='active'")


def _feed_rows(db, kind=None, before=None, limit=20, viewer=None):
    if kind and kind not in KINDS:
        raise ApiError("Unknown kind", 422)
    sql, args = FEED_SQL, []
    if kind:
        sql += " AND p.kind=?"
        args.append(kind)
    if viewer:                                           # 1.7: people who blocked each other do not see each other's posts
        sql += (" AND p.author_id NOT IN (SELECT blocked_id FROM blocks WHERE user_id=? UNION SELECT user_id FROM blocks WHERE blocked_id=?)")
        args += [viewer["id"]] * 2
    if before:                                           # public id of the last post already shown
        sql += " AND p.id < (SELECT id FROM posts WHERE public_id=?)"
        args.append(before)
    return db.execute(sql + " ORDER BY p.id DESC LIMIT ?", args + [limit]).fetchall()


def homepage_posts(db, limit=6):
    return [_post_json(db, r, public=True) for r in _feed_rows(db, limit=limit)]


@bp.get("/public/posts")
def public_feed():
    """The same feed for visitors without an account: no full names, no profile links."""
    db = get_db()
    rows = _feed_rows(db, request.args.get("kind") or None, request.args.get("before") or None)
    from ..services import tips
    lang = "rw" if (request.args.get("lang") == "rw") else "en"
    return jsonify({"posts": [_post_json(db, r, public=True) for r in rows],
                    "next": rows[-1]["public_id"] if len(rows) == 20 else None,
                    "tip": tips.tip_json(tips.tip_of_day(), lang)})


def _get(db, pid, any_status=False):
    r = db.execute(FEED_SQL.replace("WHERE p.status='VISIBLE' AND", "WHERE") + " AND p.public_id=?", (pid,)).fetchone()
    if not r or (r["status"] != "VISIBLE" and not any_status):
        raise ApiError("Post not found", 404)
    if g.get("user") and blocks.between(db, r["author_id"], g.user["id"]):
        raise ApiError("Post not found", 404)
    return r


@bp.get("/posts")
@login_required()
def feed():
    db = get_db()
    rows = _feed_rows(db, request.args.get("kind") or None, request.args.get("before") or None, viewer=g.user)
    from ..services import tips
    t = tips.tip_of_day()
    return jsonify({"posts": [_post_json(db, r, g.user) for r in rows], "next": rows[-1]["public_id"] if len(rows) == 20 else None,
                    "tip": tips.tip_json(t, g.user["language"])})


@bp.get("/posts/<pid>")
def one(pid):
    """One post (shared link). Visitors get the public version."""
    db = get_db()
    me = g.get("user")
    return jsonify(_post_json(db, _get(db, pid), me, public=me is None))


@bp.post("/posts")
@login_required()
def create():
    db, u = get_db(), g.user
    if u["role"] == "admin":
        raise ApiError("Staff accounts do not post in the community", 409)
    f = request.form
    kind = field(f, "kind", choices=KINDS)
    title = field(f, "title", required=False, maxlen=80)
    body = field(f, "body", required=kind != "cow_photo", maxlen=2000) or ""
    file = request.files.get("photo")
    if kind == "cow_photo" and not file:
        raise ApiError("Add the photo of your cow", 422)
    today = iso()[:10]
    n = db.execute("SELECT COUNT(*) FROM posts WHERE author_id=? AND substr(created_at,1,10)=?", (u["id"], today)).fetchone()[0]
    if n >= MAX_PER_DAY:
        raise ApiError(f"You can share up to {MAX_PER_DAY} posts a day. Come back tomorrow.", 429)
    photo_name = None
    if file:
        data = file.read()
        if not data:
            raise ApiError("The photo is empty", 422)
        clean = clean_photo(data)
        photo_name = f"post-{secrets.token_hex(12)}.jpg"
        (Path(current_app.config["POSTS_DIR"]) / photo_name).write_bytes(clean)
    pid, ts = new_public_id("P"), iso()
    db.execute("INSERT INTO posts (public_id, author_id, kind, title, body, photo_filename, created_at, updated_at) "
               "VALUES (?,?,?,?,?,?,?,?)", (pid, u["id"], kind, title, body.strip(), photo_name, ts, ts))
    return jsonify(_post_json(db, _get(db, pid), u)), 201


@bp.get("/posts/<pid>/photo")
def photo(pid):
    """Public, like the posts: only photos of visible posts by active accounts."""
    db = get_db()
    r = db.execute("SELECT p.photo_filename FROM posts p JOIN users u ON u.id=p.author_id "
                   "WHERE p.public_id=? AND p.status='VISIBLE' AND u.account_status='active'", (pid,)).fetchone()
    if not r or not r["photo_filename"]:
        raise ApiError("Photo not found", 404)
    path = Path(current_app.config["POSTS_DIR"]) / r["photo_filename"]
    if not path.is_file():
        raise ApiError("Photo not found", 404)
    resp = send_file(path, mimetype="image/jpeg", max_age=3600)
    resp.headers["X-Content-Type-Options"] = "nosniff"
    return resp


@bp.post("/posts/<pid>/like")
@login_required()
def like(pid):
    db, u = get_db(), g.user
    r = _get(db, pid)
    if db.execute("DELETE FROM post_likes WHERE post_id=? AND user_id=?", (r["id"], u["id"])).rowcount == 0:
        db.execute("INSERT INTO post_likes (post_id, user_id, created_at) VALUES (?,?,?)", (r["id"], u["id"], iso()))
        liked = True
    else:
        liked = False
    likes = db.execute("SELECT COUNT(*) FROM post_likes WHERE post_id=?", (r["id"],)).fetchone()[0]
    return jsonify({"liked": liked, "likes": likes})


def _remove_photo(r):
    if r["photo_filename"]:
        try:
            (Path(current_app.config["POSTS_DIR"]) / r["photo_filename"]).unlink(missing_ok=True)
        except OSError:
            pass


@bp.delete("/posts/<pid>")
@login_required()
def delete(pid):
    db, u = get_db(), g.user
    r = _get(db, pid)
    if r["author_id"] != u["id"]:
        raise ApiError("You can delete only your own posts", 403)
    _remove_photo(r)
    db.execute("UPDATE posts SET status='DELETED', body='', title=NULL, photo_filename=NULL, updated_at=? WHERE id=?", (iso(), r["id"]))
    db.execute("DELETE FROM post_likes WHERE post_id=?", (r["id"],))
    db.execute("UPDATE post_comments SET status='DELETED', body='' WHERE post_id=?", (r["id"],))
    return jsonify({"ok": True})


@bp.post("/posts/<pid>/report")
@login_required()
def report(pid):
    db, u, d = get_db(), g.user, request.get_json(silent=True) or {}
    r = _get(db, pid)
    if r["author_id"] == u["id"]:
        raise ApiError("You cannot report your own post", 409)
    category = field(d, "category", choices=("harassment", "scam", "fake_user", "other"))
    text = field(d, "description", maxlen=1000)
    rid = new_public_id("R")
    db.execute("INSERT INTO reports (public_id, reporter_id, target_user_id, post_id, category, description, created_at) "
               "VALUES (?,?,?,?,?,?,?)", (rid, u["id"], r["author_id"], r["id"], category, f"[Post {pid}] {text}", iso()))
    urgent = category in ("scam", "harassment")
    notify_staff(db, "reports.view", ("URGENT - review today: " if urgent else "") + f"Community post {pid} reported ({category}).",
                 f"#/community/{pid}")
    return jsonify({"id": rid, "message": "Thank you for telling us. We confirm every report within 72 hours and look at "
                    "scams and threats first."}), 201


@bp.post("/posts/<pid>/hide")
@login_required("admin")
def hide(pid):
    db, u = get_db(), g.user
    if not can(u, "moderate.warn"):
        raise ApiError("Your staff role cannot hide posts", 403)
    r = _get(db, pid, any_status=True)
    reason = field(request.get_json(silent=True) or {}, "reason", maxlen=300)
    db.execute("UPDATE posts SET status='HIDDEN', hidden_reason=?, hidden_by=?, updated_at=? WHERE id=?", (reason, u["id"], iso(), r["id"]))
    audit.log(db, "POST_HIDDEN", u["id"], None, {"post": pid, "reason": reason})
    notify(db, r["author_id"], f"Your community post was hidden by AmataShield staff. Reason: {reason}. "
                               "See the Code of Conduct; you can reply through Help > Feedback.", "/legal.html#conduct")
    return jsonify({"ok": True})


# =============================== comments (1.7) ===============================
COMMENTS_PER_DAY = 30
COMMENT_SQL = ("SELECT c.*, u.full_name, u.role, u.district, u.is_verified, u.public_id author_pid FROM post_comments c "
               "JOIN users u ON u.id=c.author_id WHERE c.status='VISIBLE' AND u.account_status='active'")


def _comment_json(r, me, post):
    mine = r["author_id"] == me["id"]
    return {"id": r["public_id"], "body": r["body"], "created_at": r["created_at"], "mine": mine,
            "can_delete": mine or post["author_id"] == me["id"],
            "author": {"id": r["author_pid"], "name": r["full_name"], "role": r["role"], "verified": bool(r["is_verified"])}}


@bp.get("/posts/<pid>/comments")
@login_required()
def comments(pid):
    """Comments, oldest first, each with its answers. Members only."""
    db, me = get_db(), g.user
    post = _get(db, pid)
    hidden = blocks.hidden_ids(db, me["id"])
    rows = [r for r in db.execute(COMMENT_SQL + " AND c.post_id=? ORDER BY c.id LIMIT 500", (post["id"],)) if r["author_id"] not in hidden]
    top = {r["id"]: {**_comment_json(r, me, post), "answers": []} for r in rows if r["parent_id"] is None}
    for r in rows:
        if r["parent_id"] in top:
            top[r["parent_id"]]["answers"].append(_comment_json(r, me, post))
    return jsonify(list(top.values()))


def _comment(db, cid):
    r = db.execute(COMMENT_SQL + " AND c.public_id=?", (cid,)).fetchone()
    if not r or blocks.between(db, r["author_id"], g.user["id"]):
        raise ApiError("Comment not found", 404)
    return r


@bp.post("/posts/<pid>/comments")
@login_required()
def add_comment(pid):
    """Comment on a post, or answer a comment (answer_to). The author of the post or comment gets an alert."""
    db, u, d = get_db(), g.user, request.get_json(silent=True) or {}
    if u["role"] == "admin":
        raise ApiError("Staff accounts do not post in the community", 409)
    post = _get(db, pid)
    body = field(d, "body", maxlen=600)
    parent = None
    if d.get("answer_to"):
        parent = _comment(db, field(d, "answer_to", maxlen=20))
        if parent["post_id"] != post["id"]:
            raise ApiError("Comment not found", 404)
    n = db.execute("SELECT COUNT(*) FROM post_comments WHERE author_id=? AND substr(created_at,1,10)=?", (u["id"], iso()[:10])).fetchone()[0]
    if n >= COMMENTS_PER_DAY:
        raise ApiError(f"You can write up to {COMMENTS_PER_DAY} comments a day. Come back tomorrow.", 429)
    cid = new_public_id("C")
    db.execute("INSERT INTO post_comments (public_id, post_id, parent_id, author_id, body, created_at) VALUES (?,?,?,?,?,?)",
               (cid, post["id"], (parent["parent_id"] or parent["id"]) if parent else None, u["id"], body, iso()))
    if parent and parent["author_id"] != u["id"]:
        notify(db, parent["author_id"], f"{u['full_name']} answered your comment in the Inka corner.", f"#/community/{pid}", email=False)
    if post["author_id"] != u["id"] and not (parent and parent["author_id"] == post["author_id"]):
        notify(db, post["author_id"], f"{u['full_name']} commented on your post in the Inka corner.", f"#/community/{pid}", email=False)
    return jsonify({"id": cid}), 201


@bp.delete("/comments/<cid>")
@login_required()
def delete_comment(cid):
    """The writer deletes a comment; the author of the post can also remove comments under it."""
    db, u = get_db(), g.user
    r = _comment(db, cid)
    if u["id"] != r["author_id"] and not db.execute("SELECT 1 FROM posts WHERE id=? AND author_id=?", (r["post_id"], u["id"])).fetchone():
        raise ApiError("You can delete only your own comments", 403)
    db.execute("UPDATE post_comments SET status='DELETED', body='' WHERE id=? OR parent_id=?", (r["id"], r["id"]))
    return jsonify({"ok": True})


@bp.post("/comments/<cid>/report")
@login_required()
def report_comment(cid):
    db, u, d = get_db(), g.user, request.get_json(silent=True) or {}
    r = _comment(db, cid)
    if r["author_id"] == u["id"]:
        raise ApiError("You cannot report your own comment", 409)
    category = field(d, "category", choices=("harassment", "scam", "fake_user", "other"))
    text = field(d, "description", maxlen=1000)
    post = db.execute("SELECT public_id FROM posts WHERE id=?", (r["post_id"],)).fetchone()["public_id"]
    rid = new_public_id("R")
    db.execute("INSERT INTO reports (public_id, reporter_id, target_user_id, post_id, category, description, created_at) VALUES (?,?,?,?,?,?,?)",
               (rid, u["id"], r["author_id"], r["post_id"], category, f"[Comment {cid} on post {post}: \"{r['body'][:300]}\"] {text}", iso()))
    urgent = category in ("scam", "harassment")
    notify_staff(db, "reports.view", ("URGENT - review today: " if urgent else "") + f"Comment {cid} reported ({category}).", f"#/community/{post}")
    return jsonify({"id": rid, "message": "Thank you for telling us. We confirm every report within 72 hours and look at "
                    "scams and threats first."}), 201


@bp.post("/comments/<cid>/hide")
@login_required("admin")
def hide_comment(cid):
    db, u = get_db(), g.user
    if not can(u, "moderate.warn"):
        raise ApiError("Your staff role cannot hide comments", 403)
    r = _comment(db, cid)
    reason = field(request.get_json(silent=True) or {}, "reason", maxlen=300)
    db.execute("UPDATE post_comments SET status='HIDDEN' WHERE id=?", (r["id"],))
    audit.log(db, "COMMENT_HIDDEN", u["id"], None, {"comment": cid, "reason": reason})
    notify(db, r["author_id"], f"Your comment was hidden by AmataShield staff. Reason: {reason}. See the Code of Conduct.", "/legal.html#conduct")
    return jsonify({"ok": True})


# =============================== public homepage (1.6) ===============================
@bp.get("/public/home")
def public_home():
    """Hot deals and community highlights for visitors. Deals show no names, phones or exact places: only the
    district, the seller's role and Verified badge, litres, price and the agreed quality range."""
    db = get_db()
    now = iso()
    base = ("SELECT l.*, u.role owner_role, u.is_verified FROM listings l JOIN users u ON u.id=l.owner_id "
            "WHERE l.status='OPEN' AND l.litres_remaining>0 AND u.account_status='active' "
            "AND (l.available_until IS NULL OR l.available_until > ?) AND l.listing_type=? ")

    def deal(r):
        return {"id": r["public_id"], "type": r["listing_type"], "litres": r["litres_remaining"],
                "price_per_litre": r["price_per_litre"], "district": r["district"], "role": r["owner_role"],
                "verified": bool(r["is_verified"]), "min_lactometer": r["min_lactometer"],
                "max_lactometer": r["max_lactometer"], "max_temperature_c": r["max_temperature_c"],
                "available_from": r["available_from"], "created_at": r["created_at"]}

    # "hot": verified sellers first, then the newest and biggest offers
    sell = db.execute(base + "ORDER BY u.is_verified DESC, l.id DESC, l.litres_remaining DESC LIMIT 6", (now, "SELL")).fetchall()
    buy = db.execute(base + "ORDER BY l.id DESC LIMIT 4", (now, "BUY")).fetchall()
    tot = db.execute("SELECT COUNT(*) n, COALESCE(SUM(litres_remaining),0) l, MIN(price_per_litre) lo FROM listings l "
                     "JOIN users u ON u.id=l.owner_id WHERE l.status='OPEN' AND l.listing_type='SELL' AND l.litres_remaining>0 "
                     "AND u.account_status='active' AND (l.available_until IS NULL OR l.available_until > ?)", (now,)).fetchone()
    done = db.execute("SELECT COUNT(*) FROM transactions WHERE status='COMPLETED'").fetchone()[0]
    from ..services import tips
    lang = "rw" if request.args.get("lang") == "rw" else "en"
    return jsonify({"hot_deals": [deal(r) for r in sell], "buy_requests": [deal(r) for r in buy],
                    "stats": {"open_offers": tot["n"], "litres_available": round(tot["l"], 1), "lowest_price": tot["lo"],
                              "completed_deals": done},
                    "posts": homepage_posts(db, 4), "tip": tips.tip_json(tips.tip_of_day(), lang)})
