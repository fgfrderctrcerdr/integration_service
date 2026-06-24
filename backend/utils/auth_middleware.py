"""Extracts the username from the JWT in cookie or Authorization header."""
from __future__ import annotations

import logging

from fastapi import HTTPException, Request

from backend.utils.jwt_utils import fingerprint, verify_token

logger = logging.getLogger(__name__)


def _read_token(request: Request) -> str | None:
    cookie_token = request.cookies.get("access_token")
    if cookie_token:
        return cookie_token

    auth_header = request.headers.get("Authorization", "")
    if not auth_header:
        return None

    parts = auth_header.split()
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return None
    return parts[1]


def get_current_user(request: Request) -> str:
    token = _read_token(request)
    if not token:
        # debug-level so we don't spam in production, but it shows up with
        # LOG_LEVEL=DEBUG when you're hunting "why was I logged out?".
        logger.debug("auth: no token (path=%s ip=%s)", request.url.path, request.client.host if request.client else "-")
        raise HTTPException(status_code=401, detail="Authentication required")

    expected_fp = fingerprint(request.headers.get("User-Agent"))
    username = verify_token(token, expected_fp=expected_fp)
    if username is None:
        logger.info(
            "auth: token rejected (path=%s ip=%s) — expired, wrong secret, or fingerprint mismatch",
            request.url.path,
            request.client.host if request.client else "-",
        )
        raise HTTPException(status_code=401, detail="Invalid or expired token")
    return username
