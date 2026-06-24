"""
Authentication API: login, logout, force-password-change.

Public registration is intentionally disabled — only admins create accounts
via /api/admin/users. The first login of a freshly-created account forces a
password change before any access token is issued.
"""
from __future__ import annotations

import logging
import os
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.auth.password import hash_password, verify_password
from backend.db import get_session
from backend.models import User
from backend.utils.audit import record_audit
from backend.utils.jwt_utils import (
    ACCESS_TOKEN_EXPIRE_HOURS,
    create_access_token,
    create_password_change_token,
    decode_token,
    fingerprint,
)
from backend.utils.rate_limit import limiter
from backend.utils.security import is_valid_username

logger = logging.getLogger(__name__)

router = APIRouter(prefix="", tags=["authentication"])

COOKIE_MAX_AGE = ACCESS_TOKEN_EXPIRE_HOURS * 3600
COOKIE_SECURE = os.getenv("ENV", "development").lower() in {"production", "prod"}
MIN_PASSWORD_LEN = int(os.getenv("MIN_PASSWORD_LEN", "8"))


def _attach_auth_cookie(response: JSONResponse, token: str) -> None:
    response.set_cookie(
        key="access_token",
        value=token,
        httponly=True,
        secure=COOKIE_SECURE,
        samesite="strict",
        max_age=COOKIE_MAX_AGE,
        path="/",
    )


# Public registration is disabled. Admins create users via /api/admin/users.
# Kept as a 404-stub so we explicitly reject any leftover client calls.
@router.post("/api/register")
async def register_disabled():
    return JSONResponse(
        status_code=404,
        content={
            "success": False,
            "error": "Регистрация отключена. Учётную запись создаёт администратор.",
        },
    )


@router.post("/api/login")
@limiter.limit("10/minute")
async def login(request: Request, session: AsyncSession = Depends(get_session)):
    try:
        data = await request.json()
    except Exception:
        return JSONResponse(
            status_code=400, content={"success": False, "error": "Некорректный формат запроса"}
        )

    username = (data.get("username") or "").strip()
    password = data.get("password") or ""

    user: User | None = None
    if username:
        result = await session.execute(select(User).where(User.username == username))
        user = result.scalar_one_or_none()

    fake_hash = "$2b$12$" + "x" * 53
    if user is not None:
        ok = verify_password(password, user.password_hash)
    else:
        try:
            verify_password(password, fake_hash)
        except Exception:
            pass
        ok = False

    if not username or not password or not ok:
        await record_audit(
            session, action="login_fail", actor=username or None, request=request, success=False,
            details={"reason": "bad_credentials"},
        )
        return JSONResponse(
            status_code=401, content={"success": False, "error": "Неверный логин или пароль"}
        )

    if not is_valid_username(user.username):
        return JSONResponse(
            status_code=401, content={"success": False, "error": "Неверный логин или пароль"}
        )

    if user.must_change_password:
        change_token = create_password_change_token(user.username)
        await record_audit(
            session, action="login_force_change_required", actor=user.username, request=request,
        )
        return JSONResponse(
            status_code=200,
            content={
                "success": True,
                "must_change_password": True,
                "username": user.username,
                "change_token": change_token,
                "message": "Требуется смена временного пароля",
            },
        )

    token = create_access_token(user.username, fp=fingerprint(request.headers.get("User-Agent")))
    response = JSONResponse(
        status_code=200,
        content={
            "success": True,
            "message": "Вход выполнен успешно",
            "username": user.username,
            "is_admin": user.is_admin,
        },
    )
    _attach_auth_cookie(response, token)
    await record_audit(
        session, action="login_success", actor=user.username, request=request,
        details={"is_admin": user.is_admin},
    )
    return response


@router.post("/api/auth/change-password")
@limiter.limit("10/minute")
async def change_password(request: Request, session: AsyncSession = Depends(get_session)):
    """
    Force-change flow.

    Accepts either:
    - a normal access cookie (regular password rotation while logged in), or
    - a `change_token` issued by /api/login when must_change_password is set.

    Body: { current_password, new_password, confirm_password, change_token? }
    """
    try:
        data = await request.json()
    except Exception:
        return JSONResponse(
            status_code=400, content={"success": False, "error": "Некорректный формат запроса"}
        )

    current_password = data.get("current_password") or ""
    new_password = data.get("new_password") or ""
    confirm_password = data.get("confirm_password") or ""
    change_token = data.get("change_token")

    if not current_password or not new_password or not confirm_password:
        return JSONResponse(
            status_code=400,
            content={"success": False, "error": "Все поля обязательны"},
        )
    if new_password != confirm_password:
        return JSONResponse(
            status_code=400,
            content={"success": False, "error": "Новые пароли не совпадают"},
        )
    if len(new_password) < MIN_PASSWORD_LEN:
        return JSONResponse(
            status_code=400,
            content={
                "success": False,
                "error": f"Новый пароль должен быть не менее {MIN_PASSWORD_LEN} символов",
            },
        )
    if new_password == current_password:
        return JSONResponse(
            status_code=400,
            content={"success": False, "error": "Новый пароль должен отличаться от старого"},
        )

    # Resolve username from either the access cookie or the change_token.
    username: str | None = None
    if change_token:
        payload = decode_token(change_token)
        if payload and payload.get("scope") == "password_change":
            username = payload.get("sub")
    if username is None:
        cookie_token = request.cookies.get("access_token")
        if cookie_token:
            payload = decode_token(cookie_token)
            if payload and payload.get("scope", "access") == "access":
                username = payload.get("sub")

    if not username:
        return JSONResponse(
            status_code=401, content={"success": False, "error": "Требуется авторизация"}
        )

    result = await session.execute(select(User).where(User.username == username))
    user = result.scalar_one_or_none()
    if user is None:
        return JSONResponse(
            status_code=401, content={"success": False, "error": "Пользователь не найден"}
        )

    if not verify_password(current_password, user.password_hash):
        return JSONResponse(
            status_code=401,
            content={"success": False, "error": "Неверный текущий пароль"},
        )

    user.password_hash = hash_password(new_password)
    user.must_change_password = False
    user.password_changed_at = datetime.now(timezone.utc)
    await session.commit()

    token = create_access_token(user.username, fp=fingerprint(request.headers.get("User-Agent")))
    response = JSONResponse(
        status_code=200,
        content={
            "success": True,
            "message": "Пароль успешно изменён",
            "username": user.username,
            "is_admin": user.is_admin,
        },
    )
    _attach_auth_cookie(response, token)
    await record_audit(session, action="password_change", actor=user.username, request=request)
    return response


@router.post("/api/logout")
async def logout(request: Request, session: AsyncSession = Depends(get_session)):
    actor: str | None = None
    cookie_token = request.cookies.get("access_token")
    if cookie_token:
        # Drop any cached /me payload for this token immediately.
        _me_cache.pop(cookie_token, None)
        payload = decode_token(cookie_token)
        if payload and payload.get("scope", "access") == "access":
            actor = payload.get("sub")

    response = JSONResponse(content={"success": True, "message": "Вы вышли из системы"})
    response.delete_cookie(key="access_token", path="/")
    await record_audit(session, action="logout", actor=actor, request=request)
    return response


# In-memory TTL cache. Keyed by JWT (which already encodes user identity) so
# password changes / logout naturally invalidate it (the cookie is replaced or
# wiped). 30s default — short enough that role changes propagate quickly.
_me_cache: dict[str, tuple[float, dict]] = {}
_ME_CACHE_TTL = 30.0  # seconds; aligns with settings.auth_me_cache_ttl_seconds default


def _me_cache_get(key: str) -> dict | None:
    import time as _t
    entry = _me_cache.get(key)
    if entry is None:
        return None
    expires_at, payload = entry
    if _t.monotonic() > expires_at:
        _me_cache.pop(key, None)
        return None
    return payload


def _me_cache_set(key: str, value: dict, ttl: float = _ME_CACHE_TTL) -> None:
    import time as _t
    _me_cache[key] = (_t.monotonic() + ttl, value)
    # Bound the cache so a busy server doesn't grow it without limit.
    if len(_me_cache) > 5000:
        # Drop the 1024 oldest entries.
        oldest = sorted(_me_cache.items(), key=lambda kv: kv[1][0])[:1024]
        for k, _ in oldest:
            _me_cache.pop(k, None)


@router.get("/api/auth/me")
async def me(request: Request, session: AsyncSession = Depends(get_session)):
    """Lightweight introspection — cached per-token to keep page renders fast."""
    token = request.cookies.get("access_token")
    if not token:
        return JSONResponse(status_code=401, content={"authenticated": False})

    cached = _me_cache_get(token)
    if cached is not None:
        return cached

    payload = decode_token(token)
    if not payload or payload.get("scope", "access") != "access":
        return JSONResponse(status_code=401, content={"authenticated": False})
    username = payload.get("sub")
    result = await session.execute(select(User).where(User.username == username))
    user = result.scalar_one_or_none()
    if user is None:
        return JSONResponse(status_code=401, content={"authenticated": False})

    response = {
        "authenticated": True,
        "username": user.username,
        "is_admin": user.is_admin,
        "first_name": user.first_name,
        "last_name": user.last_name,
    }
    _me_cache_set(token, response)
    return response
