"""Checks a Google ID token ("Continue with Google", Google Identity Services).

The token is sent by the browser after the person chooses their Google account. We ask Google's tokeninfo endpoint
to check the signature and expiry, then check it was issued for OUR client ID, by Google, with a confirmed email.
Tests replace the check with app.config["GOOGLE_VERIFY"] (a function taking the token)."""
import time

import requests

from ..common import ApiError

ISSUERS = ("accounts.google.com", "https://accounts.google.com")


def verify(cfg, credential):
    client_id = cfg.get("GOOGLE_CLIENT_ID")
    if not client_id:
        raise ApiError("Google sign-in is not switched on for this server.", 404, "GOOGLE_OFF")
    if cfg.get("GOOGLE_VERIFY"):
        info = cfg["GOOGLE_VERIFY"](credential)
    else:
        try:
            r = requests.get("https://oauth2.googleapis.com/tokeninfo", params={"id_token": credential}, timeout=10)
        except requests.RequestException:
            raise ApiError("Could not reach Google. Try again.", 503)
        if r.status_code != 200:
            raise ApiError("Google sign-in failed. Try again.", 401, "GOOGLE_INVALID")
        info = r.json()
    if info.get("aud") != client_id or info.get("iss") not in ISSUERS:
        raise ApiError("Google sign-in failed (wrong app).", 401, "GOOGLE_INVALID")
    if int(info.get("exp", 0)) < time.time():
        raise ApiError("Google sign-in expired. Try again.", 401, "GOOGLE_INVALID")
    if str(info.get("email_verified")).lower() != "true" or not info.get("email") or not info.get("sub"):
        raise ApiError("Your Google account has no confirmed email.", 401, "GOOGLE_INVALID")
    return {"sub": str(info["sub"]), "email": info["email"].lower(), "name": info.get("name") or ""}
