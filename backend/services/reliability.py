"""What a person's own record shows (1.7): numbers counted from deals, not opinions, and never a hidden score."""


def of(db, user_id):
    r = db.execute(
        # booking requests this person received: did they answer (yes or no) before the time ended?
        "SELECT COALESCE(SUM(created_by!=:u AND (status='DECLINED' OR (seller_accepted_at IS NOT NULL AND buyer_accepted_at IS NOT NULL))),0) answered, "
        "COALESCE(SUM(created_by!=:u AND status='EXPIRED'),0) missed, "
        "COALESCE(SUM(arrived_at IS NOT NULL),0) delivered, "
        "COALESCE(SUM(handover_confirmed_at IS NOT NULL),0) by_code "
        "FROM transactions WHERE seller_id=:u OR buyer_id=:u OR carrier_id=:u", {"u": user_id}).fetchone()
    return {"requests": r["answered"] + r["missed"], "answered": r["answered"], "delivered": r["delivered"], "delivered_by_code": r["by_code"]}
