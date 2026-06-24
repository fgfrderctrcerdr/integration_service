"""
Audit log helpers.

Every meaningful action calls `record_audit(...)` which writes a row into
`audit_log`. The helper accepts the FastAPI Request so we can capture IP and
User-Agent without each call site repeating the boilerplate.

The function never raises — audit failures must not break user-facing flows.
"""
from __future__ import annotations

import json
import logging
from typing import Any, Mapping, Optional

from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession

from backend.models import AuditLog

logger = logging.getLogger(__name__)


def _client_ip(request: Optional[Request]) -> Optional[str]:
    if request is None:
        return None
    # Honour the proxy chain so Railway's load balancer doesn't always show as 100.x.
    fwd = request.headers.get("x-forwarded-for")
    if fwd:
        return fwd.split(",")[0].strip()
    return request.client.host if request.client else None


def _user_agent(request: Optional[Request]) -> Optional[str]:
    if request is None:
        return None
    return request.headers.get("user-agent")


async def record_audit(
    session: AsyncSession,
    *,
    action: str,
    actor: Optional[str] = None,
    target: Optional[str] = None,
    session_id: Optional[str] = None,
    request: Optional[Request] = None,
    success: bool = True,
    details: Optional[Mapping[str, Any]] = None,
    auto_commit: bool = True,
) -> None:
    """
    Write one audit-log row.

    Parameters
    ----------
    session : AsyncSession
        Active SQLAlchemy session.
    action : str
        Short, machine-readable verb. Recommended values:
            login_success, login_fail, login_force_change_required,
            password_change, logout,
            user_created, user_updated, user_password_reset, user_deleted,
            match_started, match_completed, match_failed,
            upload_settings_saved, upload_to_server_started,
            upload_to_server_completed, upload_to_server_failed,
            session_deleted, profile_updated, avatar_uploaded, avatar_deleted.
    actor / target / session_id
        Optional context. `actor` is whoever triggered the action; `target`
        is who's affected (when different).
    request
        FastAPI Request — used to capture IP and User-Agent.
    success
        False on failed login attempts, blocked actions, etc.
    details
        Free-form dict. Will be JSON-serialised. Avoid putting secrets here.
    auto_commit
        Commit immediately. Pass False if the caller is wrapping a larger
        transaction and wants to commit once at the end.
    """
    try:
        details_json: Optional[str] = None
        if details is not None:
            details_json = json.dumps(details, ensure_ascii=False, default=str)
        entry = AuditLog(
            action=action,
            actor_username=actor,
            target_username=target,
            session_id=session_id,
            ip_address=_client_ip(request),
            user_agent=_user_agent(request),
            success=success,
            details_json=details_json,
        )
        session.add(entry)
        if auto_commit:
            await session.commit()
        else:
            await session.flush()
    except Exception:
        logger.exception("audit log write failed (action=%s)", action)
        try:
            await session.rollback()
        except Exception:
            pass
