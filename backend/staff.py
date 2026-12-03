"""Staff (admin) roles and what each one may do. Least privilege: nobody gets more than their job needs.

owner             project initiator; everything, including bans, plans, staff accounts and the business and legal
                  details shown on the Privacy Policy page (site.manage)
it_admin          technical care (works on Render): staff accounts, system health, email, audit check, bug reports,
                  help-assistant training
operations        support agent for every kind of user: verification documents, password-reset requests, training the help
                  assistant (questions and answers),
                  reports intake, feedback and claims, subscription proofs, warnings and short suspensions
dispute_reviewer  neutral reviewer (may be a lawyer): disputes, reports, strikes, suspensions, bans, appeals
legal_adviser     external lawyer: read-only access to cases, reports, appeals and enforcement history
"""
from functools import wraps

from flask import g

from .common import ApiError

STAFF_ROLES = ("owner", "it_admin", "operations", "dispute_reviewer", "legal_adviser")
STAFF_LABEL = {"owner": "Owner", "it_admin": "IT admin", "operations": "Operations (support) admin",
               "dispute_reviewer": "Dispute reviewer / lawyer", "legal_adviser": "External legal adviser"}

PERMS = {
    "owner": {"*"},
    "it_admin": {"staff.manage", "system", "audit", "feedback.view", "feedback.handle", "kb.manage"},
    "operations": {"users.view", "users.verify", "docs.review", "resets.handle", "reports.view", "moderate.warn",
                   "moderate.suspend", "feedback.view", "feedback.handle", "subs.review", "deals.view", "appeals.view",
                   "kb.manage"},
    "dispute_reviewer": {"users.view", "deals.view", "disputes.decide", "reports.view", "reports.decide",
                         "moderate.warn", "moderate.suspend", "moderate.ban", "appeals.view", "appeals.decide", "audit"},
    "legal_adviser": {"users.view", "deals.view", "reports.view", "appeals.view", "audit"},
}


def is_staff(user):
    return bool(user) and user["role"] == "admin"


def staff_role(user):
    return (user["staff_role"] or "owner") if is_staff(user) else None


def can(user, perm):
    if not is_staff(user):
        return False
    p = PERMS.get(staff_role(user), set())
    return "*" in p or perm in p


def permissions(user):
    if not is_staff(user):
        return []
    p = PERMS.get(staff_role(user), set())
    if "*" in p:
        return sorted({x for v in PERMS.values() for x in v if x != "*"} | {"plans.manage", "moderate.ban", "site.manage"})
    return sorted(p)


def staff_required(perm=None):
    def deco(fn):
        @wraps(fn)
        def wrapper(*a, **kw):
            u = g.get("user")
            if u is None:
                raise ApiError("Please sign in", 401)
            if not is_staff(u):
                raise ApiError("Staff only", 403)
            if u["must_change_password"]:
                raise ApiError("Change your temporary password first", 403, "MUST_CHANGE_PASSWORD")
            if perm and not can(u, perm):
                raise ApiError("Your staff role is not allowed to do this", 403)
            return fn(*a, **kw)
        return wrapper
    return deco
