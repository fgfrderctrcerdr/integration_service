"""JWT helpers. Secret resolved at import time via the centralised settings."""
from __future__ import annotations

import hashlib
from datetime import datetime, timedelta, timezone
from typing import Optional

import jwt

from backend.settings import settings

ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_HOURS = settings.jwt_expire_hours
PWD_CHANGE_TOKEN_EXPIRE_MINUTES = settings.jwt_pwd_change_expire_min

SECRET_KEY = settings.resolve_jwt_secret()


def _now() -> datetime:
    return datetime.now(timezone.utc)


def fingerprint(user_agent: str | None) -> str:
    """Стабильный отпечаток клиента (браузера) для привязки токена.

    Привязываем к User-Agent, а НЕ к IP: IP у мобильных/за NAT меняется и давал
    бы ложные разлогины, а UA стабилен в пределах сессии браузера. Украденную
    куку, проигранную из другого браузера/приложения, это отсекает.
    """
    return hashlib.sha256((user_agent or "").encode("utf-8", "ignore")).hexdigest()[:32]


def create_access_token(username: str, scope: str = "access", fp: str | None = None) -> str:
    payload = {
        "sub": username,
        "scope": scope,
        "iat": _now(),
        "exp": _now() + timedelta(hours=ACCESS_TOKEN_EXPIRE_HOURS),
    }
    if fp:
        payload["fp"] = fp
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def create_password_change_token(username: str) -> str:
    """Short-lived token: only usable to call /api/auth/change-password."""
    payload = {
        "sub": username,
        "scope": "password_change",
        "iat": _now(),
        "exp": _now() + timedelta(minutes=PWD_CHANGE_TOKEN_EXPIRE_MINUTES),
    }
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def decode_token(token: str) -> Optional[dict]:
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    except jwt.ExpiredSignatureError:
        return None
    except jwt.InvalidTokenError:
        return None
    sub = payload.get("sub")
    if not isinstance(sub, str) or not sub:
        return None
    return payload


def verify_token(token: str, expected_fp: str | None = None) -> Optional[str]:
    """Returns username only when this is a normal access token.

    Если в токене есть отпечаток `fp`, он обязан совпасть с отпечатком текущего
    клиента — иначе токен (например, украденная кука) отклоняется.
    """
    payload = decode_token(token)
    if not payload:
        return None
    if payload.get("scope", "access") != "access":
        return None
    token_fp = payload.get("fp")
    if token_fp is not None and expected_fp is not None and token_fp != expected_fp:
        return None
    return payload.get("sub")
