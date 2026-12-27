"""Milk alerts, saved listings and "For you" (1.7)."""
from ..common import BUYER_ROLES, SELLER_ROLES, iso
from .notifier import notify

MAX_ALERTS = 5


def tell(db, owner, lst, skip=()):
    """Called when a listing is posted: everyone whose saved search fits it gets one alert."""
    from .blocks import hidden_ids
    skip = set(skip) | {owner["id"]} | hidden_ids(db, owner["id"])
    sell = lst["listing_type"] == "SELL"
    price = "(a.price_limit IS NULL OR a.price_limit >= ?)" if sell else "(a.price_limit IS NULL OR a.price_limit <= ?)"
    rows = db.execute("SELECT DISTINCT a.user_id FROM milk_alerts a JOIN users u ON u.id=a.user_id WHERE u.account_status='active' "
                      "AND a.listing_type=? AND (a.district IS NULL OR a.district=?) AND (a.min_litres IS NULL OR a.min_litres<=?) AND " + price,
                      (lst["listing_type"], lst["district"], lst["litres_total"], lst["price_per_litre"])).fetchall()
    what = "Milk for sale" if sell else "Milk wanted"
    where = f" in {lst['district']}" if lst["district"] else ""
    for r in rows:
        if r["user_id"] not in skip:
            notify(db, r["user_id"], f"Milk alert: {what}{where}, {lst['litres_total']:g} L at {lst['price_per_litre']} RWF/L.", f"#/listing/{lst['public_id']}")


def for_you(db, user, most=3):
    """Open listings that fit this person, each with the reasons in plain words. Only facts from the market and from
    the person's own deals count; nothing is bought and nothing is hidden."""
    from .blocks import hidden_ids
    types = [t for t, roles in (("SELL", BUYER_ROLES), ("BUY", SELLER_ROLES)) if user["role"] in roles]
    if not types:
        return []
    hidden = hidden_ids(db, user["id"])
    follows = {r[0] for r in db.execute("SELECT followee_id FROM follows WHERE follower_id=?", (user["id"],))}
    partners, prices = set(), {"SELL": [], "BUY": []}
    for t in db.execute("SELECT * FROM transactions WHERE status='COMPLETED' AND (seller_id=? OR buyer_id=?) ORDER BY id DESC LIMIT 30", (user["id"], user["id"])):
        bought = t["buyer_id"] == user["id"]
        partners.add(t["seller_id"] if bought else t["buyer_id"])
        prices["SELL" if bought else "BUY"].append(t["price_per_litre"])
    out = []
    for r in db.execute("SELECT l.*, u.is_verified FROM listings l JOIN users u ON u.id=l.owner_id WHERE l.status='OPEN' AND l.litres_remaining>0 "
                        "AND l.owner_id!=? AND u.account_status='active' AND (l.available_until IS NULL OR l.available_until>=?) "
                        "ORDER BY l.id DESC LIMIT 200", (user["id"], iso())):
        if r["owner_id"] in hidden or r["listing_type"] not in types:
            continue
        points, why = 0, []
        if user["district"] and r["district"] == user["district"]:
            points += 4
            why.append("in your district")
        if r["owner_id"] in partners:
            points += 3
            why.append("you completed a deal together")
        if r["owner_id"] in follows:
            points += 3
            why.append("you follow this person")
        past = prices[r["listing_type"]]
        if past:
            usual = sum(past) / len(past)
            if (r["price_per_litre"] <= usual) if r["listing_type"] == "SELL" else (r["price_per_litre"] >= usual):
                points += 2
                why.append("same or better price than your usual deals")
        if why:                                 # "verified" alone is not a reason to call it a match
            if r["is_verified"]:
                points += 1
                why.append("verified")
            out.append((points, r["id"], r, why))
    out.sort(key=lambda x: (-x[0], -x[1]))
    return [(r, why) for _, _, r, why in out[:most]]
