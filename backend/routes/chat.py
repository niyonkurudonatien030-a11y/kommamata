"""Deal chat and customer analytics endpoints (version 1.5)."""
from flask import Blueprint, Response, g, jsonify, request

from .. import audit
from ..common import ApiError, field, json_body
from ..database import get_db
from ..security import login_required
from ..services import analytics as A
from ..services import chat as C
from ..services import transactions as T

bp = Blueprint("chat", __name__, url_prefix="/api")

TRADER_ROLES = ("farmer", "buyer", "collector", "coop_admin")


# ---------- deal chat ----------
@bp.get("/transactions/<pid>/messages")
@login_required()
def list_messages(pid):
    db = get_db()
    tx, rel = T.require_access(db, pid, g.user)
    try:
        after = max(0, int(request.args.get("after", 0)))
    except ValueError:
        raise ApiError("'after' must be a number", 422)
    out = C.messages(db, tx, g.user, rel, after)
    if C.chat_role(rel) is None and after == 0:
        # 1.5.1: a staff member opening a deal chat is recorded (Constitution art. 23; Law 058/2021 art. 16).
        # Only the first load is logged, not the automatic refreshes that follow while the chat stays open.
        audit.log(db, "DEAL_CHAT_VIEWED_BY_STAFF", g.user["id"], tx["id"], {"messages": len(out.get("messages", []))})
    return jsonify(out)


@bp.post("/transactions/<pid>/messages")
@login_required()
def send_message(pid):
    db, d = get_db(), json_body()
    tx, rel = T.require_access(db, pid, g.user)
    body = field(d, "body", maxlen=4000)            # trimmed and checked against the 1000-character rule in the service
    return jsonify(C.post(db, tx, g.user, rel, body)), 201


# ---------- analytics ----------
def _period():
    return request.args.get("period", "90")


@bp.get("/analytics")
@login_required()
def analytics():
    db, u = get_db(), g.user
    if u["role"] in TRADER_ROLES:
        return jsonify(A.trader(db, u, _period()))
    if u["role"] == "driver":
        return jsonify(A.driver(db, u, _period()))
    raise ApiError("Analytics are for farmers, buyers, collectors, cooperatives and drivers", 403)


@bp.get("/analytics/export.csv")
@login_required(*TRADER_ROLES)
def analytics_csv():
    period = request.args.get("period", "all")
    data = A.csv_export(get_db(), g.user, period)
    return Response("﻿" + data, mimetype="text/csv",            # BOM so Excel opens Kinyarwanda names correctly
                    headers={"Content-Disposition": f'attachment; filename="AmataShield-my-deals-{period}.csv"'})
