"""Blocking a person (1.7). A block works in both directions: the two people no longer see each other's listings,
profile, posts or comments, and cannot book or follow each other. Deals they already have continue, with their chat,
because the record belongs to both."""


def hidden_ids(db, user_id):
    """Everyone this person blocked, and everyone who blocked them."""
    return {r[0] for r in db.execute("SELECT blocked_id FROM blocks WHERE user_id=? UNION SELECT user_id FROM blocks WHERE blocked_id=?",
                                     (user_id, user_id))}


def between(db, a, b):
    return db.execute("SELECT 1 FROM blocks WHERE (user_id=? AND blocked_id=?) OR (user_id=? AND blocked_id=?)", (a, b, b, a)).fetchone() is not None
