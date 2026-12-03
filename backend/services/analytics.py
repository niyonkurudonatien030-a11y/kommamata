"""Customer analytics (version 1.5): what I sold and bought, how much I earned and spent, who I trade with most,
and my recent deals. Every number is read from the deal records and payments the two sides confirmed;
AmataShield still never moves money.

Definitions used everywhere (also shown in the app):
  * Sold / bought milk = deals where the buyer ACCEPTED the delivery (status ACCEPTED or COMPLETED), counted with
    the accepted litres x the agreed price. The date of a deal is the day it was booked.
  * Earned / paid = payments the receiver CONFIRMED (milk and transport), dated on the day of confirmation.
  * Waiting = payments not yet confirmed (requested, reported or rejected).
"""
import csv
import io
from datetime import timedelta

from ..common import ApiError, iso, now, parse_iso

PERIODS = {"30": 30, "90": 90, "365": 365, "all": None}
SOLD_STATES = ("ACCEPTED", "COMPLETED")
AGREED_STATES = ("AGREED", "IN_TRANSIT", "DELIVERED", "ACCEPTED", "COMPLETED", "DISPUTED")
ENDED_WITHOUT_DEAL = ("EXPIRED", "DECLINED", "CANCELLED")


def period_start(period):
    if period not in PERIODS:
        raise ApiError("period must be one of: 30, 90, 365, all", 422)
    days = PERIODS[period]
    return iso(now() - timedelta(days=days)) if days else "0000"


def _buckets(period, start_iso):
    """Chart buckets: daily for 30 days, weekly for 90 days, monthly for a year or everything."""
    end = now()
    if period == "30":
        days = [end - timedelta(days=i) for i in range(29, -1, -1)]
        return "day", [(d.strftime("%Y-%m-%d"), d.strftime("%d %b")) for d in days]
    if period == "90":
        out = []
        for i in range(12, -1, -1):
            d = end - timedelta(weeks=i)
            monday = d - timedelta(days=d.weekday())
            out.append((monday.strftime("%Y-%m-%d"), monday.strftime("%d %b")))
        return "week", out
    months = []
    y, m = end.year, end.month
    count = 12 if period == "365" else 24
    for _ in range(count):
        months.append((f"{y:04d}-{m:02d}", f"{['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'][m-1]} {str(y)[2:]}"))
        m -= 1
        if m == 0:
            y, m = y - 1, 12
    months.reverse()          # "all" shows the last 24 months in the chart; the totals still cover everything
    return "month", months


def _bucket_key(kind, ts):
    d = parse_iso(ts)
    if kind == "day":
        return d.strftime("%Y-%m-%d")
    if kind == "week":
        return (d - timedelta(days=d.weekday())).strftime("%Y-%m-%d")
    return d.strftime("%Y-%m")


def trader(db, user, period="90"):
    uid = user["id"]
    start = period_start(period)
    deals = db.execute(
        "SELECT t.*, s.full_name AS s_name, s.business_name AS s_biz, s.public_id AS s_pid, s.role AS s_role, "
        "b.full_name AS b_name, b.business_name AS b_biz, b.public_id AS b_pid, b.role AS b_role "
        "FROM transactions t JOIN users s ON s.id=t.seller_id JOIN users b ON b.id=t.buyer_id "
        "WHERE (t.seller_id=? OR t.buyer_id=?) AND t.created_at>=? ORDER BY t.created_at DESC, t.id DESC", (uid, uid, start)).fetchall()

    sold = {"deals": 0, "litres": 0.0, "value_rwf": 0}
    bought = {"deals": 0, "litres": 0.0, "value_rwf": 0}
    outcomes = {"completed": 0, "in_progress": 0, "disputed": 0, "ended_without_deal": 0, "waiting_confirmation": 0}
    partners = {}
    kind, buckets = _buckets(period, start)
    series = {k: {"label": lbl, "sold_rwf": 0, "bought_rwf": 0, "sold_litres": 0.0, "bought_litres": 0.0} for k, lbl in buckets}

    for t in deals:
        i_sell = t["seller_id"] == uid
        st = t["status"]
        if st == "COMPLETED":
            outcomes["completed"] += 1
        elif st == "DISPUTED":
            outcomes["disputed"] += 1
        elif st in ENDED_WITHOUT_DEAL:
            outcomes["ended_without_deal"] += 1
        elif st == "REQUESTED":
            outcomes["waiting_confirmation"] += 1
        else:
            outcomes["in_progress"] += 1

        if st in SOLD_STATES:
            lit = t["accepted_litres"] if t["accepted_litres"] is not None else t["litres"]
            val = round(lit * t["price_per_litre"])
            side = sold if i_sell else bought
            side["deals"] += 1
            side["litres"] += lit
            side["value_rwf"] += val
            key = _bucket_key(kind, t["created_at"])
            if key in series:
                series[key]["sold_rwf" if i_sell else "bought_rwf"] += val
                series[key]["sold_litres" if i_sell else "bought_litres"] += lit

        if st in AGREED_STATES:
            other = ("b" if i_sell else "s")
            pid = t[other + "_pid"]
            p = partners.setdefault(pid, {"public_id": pid, "name": t[other + "_biz"] or t[other + "_name"],
                                          "role": t[other + "_role"], "deals": 0, "sold_to": 0, "bought_from": 0,
                                          "litres": 0.0, "value_rwf": 0, "last_deal_at": t["created_at"]})
            p["deals"] += 1
            p["sold_to" if i_sell else "bought_from"] += 1
            lit = t["accepted_litres"] if t["accepted_litres"] is not None else t["litres"]
            p["litres"] += lit
            p["value_rwf"] += round(lit * t["price_per_litre"])
            p["last_deal_at"] = max(p["last_deal_at"], t["created_at"])

    money = _money(db, uid, start)
    finished = outcomes["completed"] + outcomes["disputed"] + outcomes["ended_without_deal"]
    top = sorted(partners.values(), key=lambda p: (-p["deals"], -p["value_rwf"], p["name"]))[:5]
    for p in top:
        p["litres"] = round(p["litres"], 2)

    q = db.execute("SELECT COUNT(*) n, SUM(CASE WHEN q.result IN ('WITHIN_AGREED_RANGE','NO_AGREED_RANGE') THEN 1 ELSE 0 END) ok "
                   "FROM quality_checks q JOIN transactions t ON t.id=q.transaction_id "
                   "WHERE t.seller_id=? AND q.stage='PICKUP' AND q.photo_legible=1 AND q.created_at>=?", (uid, start)).fetchone()

    recent = [{"id": t["public_id"], "status": t["status"], "payment_status": t["payment_status"],
               "my_side": "seller" if t["seller_id"] == uid else "buyer",
               "other_party": (t["b_biz"] or t["b_name"]) if t["seller_id"] == uid else (t["s_biz"] or t["s_name"]),
               "litres": t["accepted_litres"] if t["accepted_litres"] is not None else t["litres"],
               "price_per_litre": t["price_per_litre"],
               "value_rwf": round((t["accepted_litres"] if t["accepted_litres"] is not None else t["litres"]) * t["price_per_litre"]),
               "created_at": t["created_at"]} for t in deals[:10]]

    for side in (sold, bought):
        side["litres"] = round(side["litres"], 2)
        side["avg_price_per_litre"] = round(side["value_rwf"] / side["litres"]) if side["litres"] else None
    for s in series.values():
        s["sold_litres"], s["bought_litres"] = round(s["sold_litres"], 2), round(s["bought_litres"], 2)

    return {"kind": "trader", "period": period, "since": None if period == "all" else start, "generated_at": iso(),
            "sold": sold, "bought": bought, "money": money, "outcomes": outcomes, "deals_in_period": len(deals),
            "completion_rate": round(outcomes["completed"] / finished, 3) if finished else None,
            "quality": {"pickup_checks": q["n"] or 0, "within_terms": q["ok"] or 0},
            "chart": {"bucket": kind, "points": [{"key": k, **v} for k, v in series.items()]},
            "top_partners": top, "recent": recent}


def _money(db, uid, start):
    def total(sql, args):
        return db.execute(sql, args).fetchone()[0] or 0
    amount = "COALESCE(amount_reported_rwf, amount_due_rwf)"
    return {
        "earned_confirmed_rwf": total(f"SELECT SUM({amount}) FROM payments WHERE payee_id=? AND status='CONFIRMED' AND confirmed_at>=?", (uid, start)),
        "earned_milk_rwf": total(f"SELECT SUM({amount}) FROM payments WHERE payee_id=? AND status='CONFIRMED' AND purpose='MILK' AND confirmed_at>=?", (uid, start)),
        "earned_transport_rwf": total(f"SELECT SUM({amount}) FROM payments WHERE payee_id=? AND status='CONFIRMED' AND purpose='TRANSPORT' AND confirmed_at>=?", (uid, start)),
        "waiting_to_receive_rwf": total("SELECT SUM(amount_due_rwf) FROM payments WHERE payee_id=? AND status!='CONFIRMED' AND created_at>=?", (uid, start)),
        "paid_confirmed_rwf": total(f"SELECT SUM({amount}) FROM payments WHERE payer_id=? AND status='CONFIRMED' AND confirmed_at>=?", (uid, start)),
        "still_to_pay_rwf": total("SELECT SUM(amount_due_rwf) FROM payments WHERE payer_id=? AND status!='CONFIRMED' AND created_at>=?", (uid, start)),
    }


def driver(db, user, period="90"):
    uid = user["id"]
    start = period_start(period)
    jobs = db.execute(
        "SELECT j.*, t.public_id AS tx_pid, t.litres, t.status AS tx_status, t.pickup_name, t.dropoff_name, "
        "u.full_name AS by_name, u.business_name AS by_biz, u.public_id AS by_pid "
        "FROM delivery_jobs j JOIN transactions t ON t.id=j.transaction_id JOIN users u ON u.id=j.posted_by "
        "WHERE j.assigned_driver_id=? AND j.status IN ('ASSIGNED','ACCEPTED','COMPLETED') AND j.created_at>=? "
        "ORDER BY j.created_at DESC, j.id DESC", (uid, start)).fetchall()
    kind, buckets = _buckets(period, start)
    series = {k: {"label": lbl, "earned_rwf": 0, "jobs": 0} for k, lbl in buckets}
    customers = {}
    done = 0
    litres = 0.0
    for j in jobs:
        if j["status"] == "COMPLETED":
            done += 1
            litres += j["litres"]
        key = _bucket_key(kind, j["created_at"])
        if key in series:
            series[key]["jobs"] += 1
        c = customers.setdefault(j["by_pid"], {"public_id": j["by_pid"], "name": j["by_biz"] or j["by_name"], "jobs": 0,
                                               "wages_rwf": 0, "last_job_at": j["created_at"]})
        c["jobs"] += 1
        c["wages_rwf"] += j["agreed_wage_rwf"] or j["wage_rwf"]
        c["last_job_at"] = max(c["last_job_at"], j["created_at"])
    for p in db.execute("SELECT COALESCE(amount_reported_rwf, amount_due_rwf) a, confirmed_at FROM payments "
                        "WHERE payee_id=? AND purpose='TRANSPORT' AND status='CONFIRMED' AND confirmed_at>=?", (uid, start)):
        key = _bucket_key(kind, p["confirmed_at"])
        if key in series:
            series[key]["earned_rwf"] += p["a"]
    money = _money(db, uid, start)
    return {"kind": "driver", "period": period, "since": None if period == "all" else start, "generated_at": iso(),
            "jobs": {"taken": len(jobs), "completed": done, "litres_carried": round(litres, 2)}, "money": money,
            "chart": {"bucket": kind, "points": [{"key": k, **v} for k, v in series.items()]},
            "top_partners": sorted(customers.values(), key=lambda c: (-c["jobs"], -c["wages_rwf"]))[:5],
            "recent": [{"id": j["tx_pid"], "job_id": j["public_id"], "status": j["status"], "stage": j["stage"],
                        "from": j["pickup_name"], "to": j["dropoff_name"], "litres": j["litres"],
                        "wage_rwf": j["agreed_wage_rwf"] or j["wage_rwf"], "customer": j["by_biz"] or j["by_name"],
                        "created_at": j["created_at"]} for j in jobs[:10]]}


def _cell(v):
    """Spreadsheet-safe cell: text starting with = + - @ is prefixed with ' so it is never run as a formula."""
    s = "" if v is None else str(v)
    return "'" + s if s[:1] in ("=", "+", "-", "@", "\t", "\r") else s


def csv_export(db, user, period="all"):
    uid = user["id"]
    start = period_start(period)
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["date_booked", "deal_id", "my_side", "other_party", "litres_ordered", "litres_accepted", "price_per_litre_rwf",
                "value_rwf", "status", "payment_status"])
    for t in db.execute(
            "SELECT t.*, s.full_name s_name, s.business_name s_biz, b.full_name b_name, b.business_name b_biz FROM transactions t "
            "JOIN users s ON s.id=t.seller_id JOIN users b ON b.id=t.buyer_id WHERE (t.seller_id=? OR t.buyer_id=?) AND t.created_at>=? "
            "ORDER BY t.created_at", (uid, uid, start)):
        i_sell = t["seller_id"] == uid
        lit = t["accepted_litres"] if t["accepted_litres"] is not None else t["litres"]
        w.writerow([_cell(x) for x in (t["created_at"][:10], t["public_id"], "seller" if i_sell else "buyer",
                                        (t["b_biz"] or t["b_name"]) if i_sell else (t["s_biz"] or t["s_name"]),
                                        t["litres"], t["accepted_litres"], t["price_per_litre"], round(lit * t["price_per_litre"]),
                                        t["status"], t["payment_status"])])
    return out.getvalue()
