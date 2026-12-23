"""Loopback session, CSRF, host and origin checks."""

from __future__ import annotations

import secrets
from urllib.parse import urlparse

from fastapi import HTTPException, Request, WebSocket
from starlette.responses import Response

SESSION_COOKIE = "framepilot_session"
CSRF_HEADER = "x-framepilot-csrf"
ALLOWED_HOSTS = {"127.0.0.1", "localhost"}


class SessionStore:
    def __init__(self) -> None:
        self.session_id = secrets.token_urlsafe(32)
        self.csrf = secrets.token_urlsafe(32)
        self.console_marker = f"Framepilot · {secrets.token_hex(4)}"

    def attach(self, response: Response) -> None:
        response.set_cookie(
            SESSION_COOKIE,
            self.session_id,
            httponly=True,
            samesite="strict",
            secure=False,
            path="/",
        )


def host_allowed(host: str | None) -> bool:
    if not host:
        return False
    hostname = host.split(":")[0].strip().lower()
    return hostname in ALLOWED_HOSTS


def origin_allowed(origin: str | None, host: str | None) -> bool:
    if not origin:
        return True
    parsed = urlparse(origin)
    if parsed.hostname not in ALLOWED_HOSTS:
        return False
    if host and parsed.hostname != host.split(":")[0].strip().lower() and parsed.hostname not in ALLOWED_HOSTS:
        return False
    return True


def require_http(request: Request, store: SessionStore, mutation: bool) -> None:
    if not host_allowed(request.headers.get("host")):
        raise HTTPException(status_code=403, detail="Host is not allowed")
    if not origin_allowed(request.headers.get("origin"), request.headers.get("host")):
        raise HTTPException(status_code=403, detail="Origin is not allowed")
    cookie = request.cookies.get(SESSION_COOKIE)
    if cookie != store.session_id:
        raise HTTPException(status_code=401, detail="Local session required")
    if mutation:
        token = request.headers.get(CSRF_HEADER)
        if token != store.csrf:
            raise HTTPException(status_code=403, detail="CSRF check failed")


async def require_ws(websocket: WebSocket, store: SessionStore) -> None:
    host = websocket.headers.get("host")
    origin = websocket.headers.get("origin")
    if not host_allowed(host) or not origin_allowed(origin, host):
        await websocket.close(code=4403)
        raise HTTPException(status_code=403, detail="WebSocket origin rejected")
    cookie = websocket.cookies.get(SESSION_COOKIE)
    if cookie != store.session_id:
        await websocket.close(code=4401)
        raise HTTPException(status_code=401, detail="Local session required")
