"""Delivery workflow steps: quality checks, arrival, buyer decision."""
import secrets

from flask import current_app

from .. import audit
from ..common import ApiError, iso, new_public_id
from ..security import throttle_check, throttle_fail
from . import disputes as D
from . import payments as P
from . import quality as Q
from . import routing as R
from . import transactions as T
from .notifier import notify


def _evidence_for(db, tx, user, evidence_pid):
    ev = db.execute("SELECT * FROM evidence WHERE public_id=? AND transaction_id=?", (evidence_pid, tx["id"])).fetchone()
    if not ev or ev["category"] != "lactometer_photo" or ev["submitted_by"] != user["id"]:
        raise ApiError("Attach a lactometer photo that you uploaded to this deal", 422)
    return ev


def record_quality(db, tx, rel, user, stage, evidence_pid, reading_sg, temperature_c, tested_at, photo_legible, tester_name):
    job = T.get_job(db, tx["id"])
    transport_ready = tx["transport_mode"] == "SELF" or (job is not None and job["status"] == "ACCEPTED")
    if stage == "PICKUP":
        if tx["status"] != "AGREED":
            raise ApiError("The pickup check is recorded while the deal is agreed and waiting for pickup", 409)
        if not transport_ready:
            raise ApiError("Arrange transport first: hire a driver (and wait for acceptance) or choose self-transport", 409)
        if not (rel["seller"] or rel["carrier"]):
            raise ApiError("Only the seller or the carrier records the pickup check", 403)
        if rel["driver"] and job["stage"] != "AT_FARMER":
            raise ApiError("Mark that you arrived at the farm first", 409)
    else:
        if tx["status"] != "DELIVERED":
            raise ApiError("The arrival check is recorded after the milk is marked as arrived", 409)
        if not (rel["buyer"] or rel["carrier"]):
            raise ApiError("Only the buyer or the carrier records the arrival check", 403)
    ev = _evidence_for(db, tx, user, evidence_pid)
    result, detail = Q.evaluate(reading_sg, temperature_c, photo_legible, tx)
    pid = new_public_id("QC")
    db.execute("INSERT INTO quality_checks (public_id, transaction_id, stage, recorded_by, evidence_id, tester_name, reading_sg, "
               "temperature_c, tested_at, photo_legible, result, result_detail, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
               (pid, tx["id"], stage, user["id"], ev["id"], tester_name, reading_sg, temperature_c, tested_at,
                1 if photo_legible else 0, result, detail, iso()))
    audit.log(db, "QUALITY_RECORDED", user["id"], tx["id"], {"check": pid, "stage": stage, "result": result, "reading_sg": reading_sg})
    new_status = tx["status"]
    if stage == "PICKUP" and result in T.PASSED:
        _release(db, tx, job)
        new_status = "IN_TRANSIT"
    elif stage == "PICKUP" and result == "OUTSIDE_AGREED_RANGE":
        notify(db, tx["buyer_id"], f"Pickup reading is outside the agreed range on deal {tx['public_id']}. Your decision is needed.",
               f"#/transaction/{tx['public_id']}")
    return {"id": pid, "result": result, "result_detail": detail, "transaction_status": new_status}


def _release(db, tx, job):
    # 1.7: the buyer gets four numbers and gives them only when the milk is in hand (not needed when the buyer carries it)
    code = None if tx["carrier_id"] == tx["buyer_id"] else f"{secrets.randbelow(10000):04d}"
    T.touch(db, tx["id"], status="IN_TRANSIT", pickup_at=iso(), handover_code=code)
    tx = T.get_tx_by_id(db, tx["id"])
    est = R.ensure_dropoff_estimate(db, tx)
    if est is not None and tx["max_transit_minutes"] and est["personal_seconds"] / 60 > tx["max_transit_minutes"]:
        audit.log(db, "TRANSIT_ETA_EXCEEDS_LIMIT", None, tx["id"], {"expected_minutes": round(est["personal_seconds"] / 60),
                                                                    "limit_minutes": tx["max_transit_minutes"]})
        for uid in (tx["seller_id"], tx["buyer_id"]):
            notify(db, uid, f"Warning: expected trip time ({round(est['personal_seconds'] / 60)} min) is longer than the agreed limit "
                   f"({tx['max_transit_minutes']} min) on deal {tx['public_id']}.", f"#/transaction/{tx['public_id']}")
    if job:
        db.execute("UPDATE delivery_jobs SET stage='IN_TRANSIT' WHERE id=?", (job["id"],))
    audit.log(db, "DELIVERY_RELEASED", None, tx["id"], {"basis": "pickup check inside agreed range or waived by buyer"})
    notify(db, tx["buyer_id"], f"Milk for deal {tx['public_id']} is on its way." + (" Open the deal to see your handover code. "
           "Give it only when the milk is in your hands." if code else ""), f"#/transaction/{tx['public_id']}")


def waive(db, tx, rel, user, note):
    if not rel["buyer"] or tx["status"] != "AGREED":
        raise ApiError("Only the buyer can accept an out-of-range pickup reading, before pickup", 403)
    q = db.execute("SELECT * FROM quality_checks WHERE transaction_id=? AND stage='PICKUP' ORDER BY id DESC LIMIT 1", (tx["id"],)).fetchone()
    if not q or q["result"] != "OUTSIDE_AGREED_RANGE" or q["waived_at"]:
        raise ApiError("There is no out-of-range pickup check waiting for your decision", 409)
    db.execute("UPDATE quality_checks SET waived_by=?, waived_at=?, waiver_note=? WHERE id=?", (user["id"], iso(), note, q["id"]))
    audit.log(db, "QUALITY_WAIVED_BY_BUYER", user["id"], tx["id"], {"check": q["public_id"], "note": note})
    _release(db, tx, T.get_job(db, tx["id"]))


def mark_arrived(db, tx, rel, user, code=None, no_code_reason=None):
    if tx["status"] != "IN_TRANSIT" or not rel["carrier"]:
        raise ApiError("Only the carrier can mark arrival while the milk is in transit", 409)
    ts, by_code = iso(), False
    if tx["handover_code"]:
        if code:
            key = ("handover", tx["id"])
            throttle_check(current_app.config, key)
            if not secrets.compare_digest(str(code).strip().encode(), tx["handover_code"].encode()):
                throttle_fail(key)
                raise ApiError("Wrong code. Ask the buyer for the four numbers shown on this deal.", 422, "HANDOVER_CODE")
            by_code = True
        elif not no_code_reason or len(no_code_reason) < 5:
            raise ApiError("Enter the buyer's four numbers, or write why you do not have them", 422, "HANDOVER_CODE")
    T.touch(db, tx["id"], status="DELIVERED", arrived_at=ts, handover_confirmed_at=ts if by_code else None,
            handover_note=no_code_reason if tx["handover_code"] and not by_code else None)
    if tx["handover_code"]:
        audit.log(db, "HANDOVER_BY_CODE" if by_code else "HANDOVER_WITHOUT_CODE", user["id"], tx["id"], {} if by_code else {"reason": no_code_reason})
    without = f" It was handed over WITHOUT your code. Reason given: {no_code_reason}." if tx["handover_code"] and not by_code else ""
    tx = T.get_tx_by_id(db, tx["id"])
    actual = None
    if tx["pickup_at"]:
        actual = int((R.parse_iso(ts) - R.parse_iso(tx["pickup_at"])).total_seconds())
        est = R.latest(db, tx["id"], "TO_DROPOFF")
        if est is not None:
            db.execute("UPDATE trip_estimates SET actual_seconds=? WHERE id=?", (actual, est["id"]))   # teaches the carrier's pace
        over = bool(tx["max_transit_minutes"] and actual / 60 > tx["max_transit_minutes"])
        audit.log(db, "TRANSIT_TIME_RECORDED", user["id"], tx["id"], {"actual_minutes": round(actual / 60),
                  "limit_minutes": tx["max_transit_minutes"], "over_limit": over,
                  "predicted_minutes": round(est["personal_seconds"] / 60) if est is not None else None})
    job = T.get_job(db, tx["id"])
    if job:
        db.execute("UPDATE delivery_jobs SET stage='ARRIVED' WHERE id=?", (job["id"],))
    audit.log(db, "DELIVERY_ARRIVED", user["id"], tx["id"], {})
    notify(db, tx["buyer_id"], f"Milk arrived for deal {tx['public_id']}.{without} Please check it and decide.", f"#/transaction/{tx['public_id']}")


def decide(db, tx, rel, user, decision, accepted_litres, reason, category):
    if not rel["buyer"] or tx["status"] != "DELIVERED":
        raise ApiError("Only the buyer can decide, after the milk has arrived", 409)
    has_check = db.execute("SELECT 1 FROM quality_checks WHERE transaction_id=? AND stage='ARRIVAL'", (tx["id"],)).fetchone()
    if not has_check:
        raise ApiError("Record your arrival check (lactometer photo and reading) before deciding", 409)
    if decision == "reject":
        if not reason or len(reason) < 5:
            raise ApiError("Explain why you reject the milk", 422)
        pid = D.open_dispute(db, tx, user, category, reason)
        audit.log(db, "BUYER_REJECTED_DELIVERY", user["id"], tx["id"], {"dispute": pid})
        return {"dispute_id": pid}
    litres = accepted_litres if accepted_litres is not None else tx["litres"]
    if litres <= 0 or litres > tx["litres"] + 1e-9:
        raise ApiError(f"Accepted litres must be between 0 and {tx['litres']:g}", 422)
    T.touch(db, tx["id"], status="ACCEPTED", accepted_litres=round(litres, 2))
    job = T.get_job(db, tx["id"])
    if job:
        db.execute("UPDATE delivery_jobs SET status='COMPLETED' WHERE id=?", (job["id"],))
    tx = db.execute("SELECT * FROM transactions WHERE id=?", (tx["id"],)).fetchone()
    P.create_for_acceptance(db, tx, litres)
    audit.log(db, "BUYER_ACCEPTED_DELIVERY", user["id"], tx["id"], {"accepted_litres": round(litres, 2), "ordered_litres": tx["litres"]})
    notify(db, tx["seller_id"], f"The buyer accepted {litres:g} L on deal {tx['public_id']}. Payment tracking has started.",
           f"#/transaction/{tx['public_id']}")
    return {"accepted_litres": round(litres, 2)}
