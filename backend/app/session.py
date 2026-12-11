"""Anonymous desk sessions: a random token in an HttpOnly cookie, and nothing else.

There are no accounts. The first request that needs a desk gets a new 256-bit random token
in a cookie that page scripts cannot read. The database never sees the token itself, only
its SHA-256 hash (the desk id), so a copy of the database cannot be used to open a desk.

Requests that change something must also come from one of our own pages: a browser always
names the page's origin on such requests, so a mismatch is refused (cross-site request
forgery). Clients that are not browsers send no origin and carry no visitor's cookie, so
they are let through.
"""

from __future__ import annotations

import hashlib
import re
import secrets
from urllib.parse import urlsplit

from fastapi import HTTPException, Request, Response, status

from .config import get_settings

TOKEN_RE = re.compile(r"^[A-Za-z0-9_-]{43}$")  # secrets.token_urlsafe(32)
UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


def cookie_name() -> str:
    # The __Host- prefix makes browsers refuse the cookie unless it is Secure, host-only and Path=/.
    return "__Host-cd_session" if get_settings().session_cookie_secure_on else "cd_session"


def desk_of(token: str) -> str:
    return hashlib.sha256(f"concept-desk|{token}".encode()).hexdigest()


def read_token(request: Request) -> str | None:
    token = request.cookies.get(cookie_name())
    return token if token and TOKEN_RE.fullmatch(token) else None


def desk_session(request: Request) -> str:
    """The desk of this browser, making a new one if it has none. The cookie is (re)sent by
    `apply_cookie` in the response middleware, so every visit keeps it alive."""
    token = read_token(request)
    if token is None:
        token = secrets.token_urlsafe(32)
    request.state.session_token = token
    return desk_of(token)


def apply_cookie(request: Request, response: Response) -> None:
    s = get_settings()
    name = cookie_name()
    if getattr(request.state, "clear_session", False):
        response.delete_cookie(name, path="/", secure=s.session_cookie_secure_on, httponly=True, samesite="lax")
        return
    token = getattr(request.state, "session_token", None)
    if token:
        response.set_cookie(name, token, max_age=s.session_max_age_seconds, path="/", secure=s.session_cookie_secure_on,
                            httponly=True, samesite="lax")


# ------------------------------------------------------------------ cross-site request forgery


def _origin_of(url: str) -> str | None:
    try:
        p = urlsplit(url)
    except ValueError:
        return None
    return f"{p.scheme}://{p.netloc}".lower() if p.scheme and p.netloc else None


def allowed_origins() -> set[str]:
    return {o.rstrip("/").lower() for o in get_settings().cors_origin_list}


def check_origin(request: Request) -> None:
    """Refuse a state-changing request that a browser made from someone else's page."""
    if request.method not in UNSAFE_METHODS:
        return
    origin = request.headers.get("origin")
    if origin is None and (referer := request.headers.get("referer")):
        origin = _origin_of(referer) or "null"
    if origin is not None:
        if origin.rstrip("/").lower() not in allowed_origins():
            raise HTTPException(status.HTTP_403_FORBIDDEN, "This request did not come from Concept Desk.")
        return
    # No origin at all: an old browser, or not a browser. Browsers that say where a request
    # came from are believed when they say it is another site.
    if request.headers.get("sec-fetch-site", "").lower() == "cross-site":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This request did not come from Concept Desk.")
