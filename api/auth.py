"""Sign-in: Google says who it is, the access list says who may come in.

The access list is config/users.json in the store, kept with manage.py, so a
person can be added or removed without a restart. An admin sees every match;
everyone else sees the ones they opened. ALLOWED_EMAILS is a second,
fixed list that works even when that file is missing.

With no GOOGLE_CLIENT_ID there is no sign-in at all, which is how it runs on
one machine. A signed-in browser holds a token and sends it as a bearer. Video
and image tags cannot send headers, so their addresses carry a short-lived
ticket that names nobody.
"""
import base64
import hashlib
import hmac
import time

from fastapi import Header, HTTPException, Request

from api import files
from cricreel import config

ENABLED = bool(config.GOOGLE_CLIENT_ID)
TOKEN_SECONDS = 7 * 24 * 3600
TICKET_SECONDS = 12 * 3600

if ENABLED and config.SECRET == "dev":
    raise RuntimeError("Set SECRET to a long random value before turning sign-in on.")


USERS_FILE = "users.json"
USERS_SECONDS = 30
_users = {"at": 0, "data": {}}


def listed():
    """The emails in the access list, re-read every half minute."""
    if time.time() - _users["at"] > USERS_SECONDS:
        try:
            _users["data"] = files.read_setting(USERS_FILE, {})
        except Exception as exc:
            print(f"Could not read the access list: {exc!r}", flush=True)
        _users["at"] = time.time()
    return _users["data"]


def allowed(email):
    return bool(email) and (email in config.ALLOWED_EMAILS or email in listed())


def is_admin(email):
    """An admin sees every match, not only their own. Every ALLOWED_EMAILS address is one."""
    return bool(email) and (email in config.ALLOWED_EMAILS or bool(listed().get(email, {}).get("admin")))


def name_of(email):
    return listed().get(email, {}).get("name") or email


def _sign(text):
    return hmac.new(config.SECRET.encode(), text.encode(), hashlib.sha256).hexdigest()


def make_token(email, now=None):
    body = base64.urlsafe_b64encode(f"{email}|{int((now or time.time()) + TOKEN_SECONDS)}".encode()).decode()
    return f"{body}.{_sign('token:' + body)}"


def read_token(token):
    """The email a token was made for, or None if it is forged, expired or no longer allowed."""
    body, _, sig = (token or "").partition(".")
    if not body or not hmac.compare_digest(_sign("token:" + body), sig):
        return None
    try:
        email, exp = base64.urlsafe_b64decode(body.encode()).decode().rsplit("|", 1)
        if int(exp) < time.time():
            return None
    except ValueError:
        return None
    return email if allowed(email) else None


def make_ticket(now=None):
    exp = int((now or time.time()) + TICKET_SECONDS)
    return f"{exp}.{_sign(f'ticket:{exp}')}"


def good_ticket(ticket):
    exp, _, sig = (ticket or "").partition(".")
    return exp.isdigit() and int(exp) > time.time() and hmac.compare_digest(_sign(f"ticket:{exp}"), sig)


def require(request: Request, authorization: str = Header(default="")):
    """Every project route goes through here."""
    if not ENABLED:
        return ""
    email = read_token(authorization.removeprefix("Bearer ").strip())
    if email:
        return email
    if request.method == "GET" and good_ticket(request.query_params.get("ticket", "")):
        return ""
    raise HTTPException(401, "Sign in first.")


def sign_in(credential):
    """Check a Google sign-in and hand back a session, or refuse."""
    if not ENABLED:
        raise HTTPException(503, "Sign-in is not set up on this site.")
    if not credential:
        raise HTTPException(400, "Google sign-in did not return a token. Try again.")
    try:
        from google.auth.transport import requests as google_requests
        from google.oauth2 import id_token
        info = id_token.verify_oauth2_token(credential, google_requests.Request(), config.GOOGLE_CLIENT_ID)
    except Exception:
        time.sleep(1)
        raise HTTPException(403, "Google could not confirm that account. Try again.")
    email = str(info.get("email") or "").strip().lower()
    if not info.get("email_verified") or not allowed(email):
        raise HTTPException(403, "That account has not been given access.")
    return {"token": make_token(email), "ticket": make_ticket(), "email": email, "name": info.get("name") or "",
            "admin": is_admin(email)}
