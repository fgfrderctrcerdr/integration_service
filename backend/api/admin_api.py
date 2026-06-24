"""
Admin API. All endpoints require an authenticated user with `is_admin=True`.

Admins can create, list, update and delete user accounts. New users are always
created with `must_change_password=True` so the temporary password set here
can't be reused indefinitely.
"""
from __future__ import annotations

import io
import json
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import delete as sql_delete, func as sql_func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.auth.password import hash_password
from backend.db import get_session
from backend.models import (
    AuditLog,
    MatchingResult,
    MatchingSession,
    SessionFile,
    UploadSettings,
    User,
)
from backend.utils.audit import record_audit
from backend.utils.auth_middleware import get_current_user
from backend.utils.security import is_valid_username

router = APIRouter(prefix="/api/admin", tags=["admin"])


async def _require_admin(
    request: Request, session: AsyncSession = Depends(get_session)
) -> User:
    username = get_current_user(request)
    result = await session.execute(select(User).where(User.username == username))
    user = result.scalar_one_or_none()
    if user is None or not user.is_admin:
        # Same status as missing-auth, no detail leak about admin existence.
        raise _forbidden_exception()
    return user


def _forbidden_exception():
    return HTTPException(status_code=403, detail="Admin access required")


class CreateUserIn(BaseModel):
    username: str = Field(..., min_length=3, max_length=32)
    first_name: str = Field("", max_length=64)
    last_name: str = Field("", max_length=64)
    email: EmailStr | None = None
    temporary_password: str = Field(..., min_length=8, max_length=256)
    is_admin: bool = False


class UpdateUserIn(BaseModel):
    first_name: str | None = Field(None, max_length=64)
    last_name: str | None = Field(None, max_length=64)
    email: EmailStr | None = None
    is_admin: bool | None = None
    reset_password: str | None = Field(None, min_length=8, max_length=256)


def _user_to_dict(u: User) -> dict:
    return {
        "username": u.username,
        "email": u.email,
        "first_name": u.first_name,
        "last_name": u.last_name,
        "is_admin": u.is_admin,
        "must_change_password": u.must_change_password,
        "created_at": u.created_at.isoformat() if u.created_at else None,
        "password_changed_at": u.password_changed_at.isoformat() if u.password_changed_at else None,
        "created_by": u.created_by,
    }


@router.get("/users")
async def list_users(
    admin: User = Depends(_require_admin),
    session: AsyncSession = Depends(get_session),
):
    result = await session.execute(select(User).order_by(User.created_at.desc()))
    users = result.scalars().all()
    return {"success": True, "users": [_user_to_dict(u) for u in users]}


@router.post("/users")
async def create_user(
    payload: CreateUserIn,
    request: Request,
    admin: User = Depends(_require_admin),
    session: AsyncSession = Depends(get_session),
):
    if not is_valid_username(payload.username):
        return JSONResponse(
            status_code=400,
            content={
                "success": False,
                "error": "Логин: 3–32 символа, латиница/цифры/_/-",
            },
        )

    existing = await session.execute(select(User).where(User.username == payload.username))
    if existing.scalar_one_or_none() is not None:
        return JSONResponse(
            status_code=400,
            content={"success": False, "error": "Пользователь с таким логином уже существует"},
        )

    user = User(
        username=payload.username,
        email=payload.email,
        first_name=payload.first_name,
        last_name=payload.last_name,
        password_hash=hash_password(payload.temporary_password),
        is_admin=payload.is_admin,
        must_change_password=True,
        password_changed_at=datetime.now(timezone.utc),
        created_by=admin.username,
    )
    session.add(user)
    await session.commit()
    await session.refresh(user)
    await record_audit(
        session, action="user_created", actor=admin.username, target=user.username, request=request,
        details={"is_admin": user.is_admin, "email": user.email},
    )
    return {"success": True, "user": _user_to_dict(user)}


@router.put("/users/{username}")
async def update_user(
    username: str,
    payload: UpdateUserIn,
    request: Request,
    admin: User = Depends(_require_admin),
    session: AsyncSession = Depends(get_session),
):
    result = await session.execute(select(User).where(User.username == username))
    user = result.scalar_one_or_none()
    if user is None:
        return JSONResponse(
            status_code=404, content={"success": False, "error": "Пользователь не найден"}
        )

    if payload.first_name is not None:
        user.first_name = payload.first_name
    if payload.last_name is not None:
        user.last_name = payload.last_name
    if payload.email is not None:
        user.email = payload.email
    if payload.is_admin is not None:
        # Don't let an admin demote themselves accidentally.
        if user.id == admin.id and not payload.is_admin:
            return JSONResponse(
                status_code=400,
                content={"success": False, "error": "Нельзя снять права администратора с самого себя"},
            )
        user.is_admin = payload.is_admin
    pwd_reset = bool(payload.reset_password)
    if pwd_reset:
        user.password_hash = hash_password(payload.reset_password)
        user.must_change_password = True
        user.password_changed_at = datetime.now(timezone.utc)

    await session.commit()
    await session.refresh(user)
    await record_audit(
        session,
        action="user_password_reset" if pwd_reset else "user_updated",
        actor=admin.username, target=user.username, request=request,
        details={
            "is_admin": user.is_admin,
            "first_name": user.first_name,
            "last_name": user.last_name,
            "email": user.email,
        },
    )
    return {"success": True, "user": _user_to_dict(user)}


@router.delete("/users/{username}")
async def delete_user(
    username: str,
    request: Request,
    admin: User = Depends(_require_admin),
    session: AsyncSession = Depends(get_session),
):
    result = await session.execute(select(User).where(User.username == username))
    user = result.scalar_one_or_none()
    if user is None:
        return JSONResponse(
            status_code=404, content={"success": False, "error": "Пользователь не найден"}
        )
    if user.id == admin.id:
        return JSONResponse(
            status_code=400,
            content={"success": False, "error": "Нельзя удалить самого себя"},
        )
    target_username = user.username
    await session.delete(user)
    await session.commit()
    await record_audit(
        session, action="user_deleted", actor=admin.username, target=target_username, request=request,
    )
    return {"success": True, "message": "Пользователь удалён"}


# =====================================================================
# Audit log: list + filter + Excel export
# =====================================================================

class AuditFilters(BaseModel):
    action: Optional[str] = None
    actor: Optional[str] = None
    target: Optional[str] = None
    success: Optional[bool] = None
    date_from: Optional[datetime] = None
    date_to: Optional[datetime] = None


def _apply_audit_filters(stmt, params: AuditFilters):
    if params.action:
        stmt = stmt.where(AuditLog.action == params.action)
    if params.actor:
        stmt = stmt.where(AuditLog.actor_username == params.actor)
    if params.target:
        stmt = stmt.where(AuditLog.target_username == params.target)
    if params.success is not None:
        stmt = stmt.where(AuditLog.success == params.success)
    if params.date_from:
        stmt = stmt.where(AuditLog.timestamp >= params.date_from)
    if params.date_to:
        stmt = stmt.where(AuditLog.timestamp <= params.date_to)
    return stmt


def _audit_to_dict(row: AuditLog) -> dict:
    details = None
    if row.details_json:
        try:
            details = json.loads(row.details_json)
        except Exception:
            details = row.details_json
    return {
        "id": row.id,
        "timestamp": row.timestamp.isoformat() if row.timestamp else None,
        "action": row.action,
        "actor": row.actor_username,
        "target": row.target_username,
        "session_id": row.session_id,
        "ip": row.ip_address,
        "user_agent": row.user_agent,
        "success": row.success,
        "details": details,
    }


@router.get("/audit")
async def list_audit(
    request: Request,
    admin: User = Depends(_require_admin),
    db: AsyncSession = Depends(get_session),
    action: Optional[str] = None,
    actor: Optional[str] = None,
    target: Optional[str] = None,
    success: Optional[bool] = None,
    page: int = 1,
    page_size: int = 50,
):
    if page < 1:
        page = 1
    page_size = max(1, min(page_size, 500))

    filters = AuditFilters(action=action, actor=actor, target=target, success=success)

    # Total count for pagination UI.
    count_stmt = _apply_audit_filters(select(sql_func.count(AuditLog.id)), filters)
    total = (await db.execute(count_stmt)).scalar_one()

    items_stmt = (
        _apply_audit_filters(select(AuditLog), filters)
        .order_by(AuditLog.timestamp.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    rows = (await db.scalars(items_stmt)).all()

    return {
        "success": True,
        "page": page,
        "page_size": page_size,
        "total": total,
        "items": [_audit_to_dict(r) for r in rows],
    }


@router.get("/audit/actions")
async def list_audit_actions(
    admin: User = Depends(_require_admin),
    db: AsyncSession = Depends(get_session),
):
    """Distinct action values, useful for populating a filter dropdown."""
    rows = (await db.execute(select(AuditLog.action).distinct().order_by(AuditLog.action))).all()
    return {"success": True, "actions": [r[0] for r in rows]}


@router.get("/audit/export.xlsx")
async def export_audit_excel(
    request: Request,
    admin: User = Depends(_require_admin),
    db: AsyncSession = Depends(get_session),
    action: Optional[str] = None,
    actor: Optional[str] = None,
    target: Optional[str] = None,
    success: Optional[bool] = None,
):
    """Stream the (filtered) audit log as an .xlsx file."""
    from openpyxl import Workbook  # local import keeps cold-start fast

    filters = AuditFilters(action=action, actor=actor, target=target, success=success)
    items_stmt = _apply_audit_filters(select(AuditLog), filters).order_by(AuditLog.timestamp.desc()).limit(50000)
    rows = (await db.scalars(items_stmt)).all()

    wb = Workbook()
    ws = wb.active
    ws.title = "audit_log"
    ws.append(
        ["timestamp", "action", "success", "actor", "target", "session_id", "ip", "user_agent", "details"]
    )
    for r in rows:
        details = r.details_json or ""
        if details and len(details) > 32_000:
            details = details[:32_000] + "..."
        ws.append([
            r.timestamp.isoformat() if r.timestamp else "",
            r.action,
            "yes" if r.success else "no",
            r.actor_username or "",
            r.target_username or "",
            r.session_id or "",
            r.ip_address or "",
            (r.user_agent or "")[:1000],
            details,
        ])

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)

    await record_audit(
        db, action="audit_exported", actor=admin.username, request=request,
        details={"rows": len(rows)},
    )

    return Response(
        content=buf.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": f'attachment; filename="audit_log_{datetime.now(timezone.utc):%Y%m%d_%H%M%S}.xlsx"'
        },
    )


# =====================================================================
# Sessions: hard delete (admin only)
# =====================================================================

@router.delete("/sessions/{session_id}")
async def hard_delete_session(
    session_id: str,
    request: Request,
    admin: User = Depends(_require_admin),
    db: AsyncSession = Depends(get_session),
):
    """Permanently delete a matching session and every blob/result attached to it."""
    sess = await db.scalar(select(MatchingSession).where(MatchingSession.session_id == session_id))
    if sess is None:
        return JSONResponse(status_code=404, content={"success": False, "error": "Сессия не найдена"})

    owner = sess.username
    # Delete dependents first to be safe even if FK ON DELETE CASCADE isn't enforced.
    await db.execute(sql_delete(SessionFile).where(SessionFile.session_id == session_id))
    await db.execute(sql_delete(MatchingResult).where(MatchingResult.session_id == session_id))
    await db.execute(sql_delete(UploadSettings).where(UploadSettings.session_id == session_id))
    await db.delete(sess)
    await db.commit()

    await record_audit(
        db, action="session_hard_deleted", actor=admin.username, target=owner,
        session_id=session_id, request=request,
    )
    return {"success": True, "message": "Сессия удалена"}


@router.get("/sessions")
async def list_all_sessions(
    admin: User = Depends(_require_admin),
    db: AsyncSession = Depends(get_session),
    page: int = 1,
    page_size: int = 50,
    username: Optional[str] = None,
    include_deleted: bool = False,
):
    if page < 1:
        page = 1
    page_size = max(1, min(page_size, 500))

    stmt = select(MatchingSession)
    if username:
        stmt = stmt.where(MatchingSession.username == username)
    if not include_deleted:
        stmt = stmt.where(MatchingSession.deleted_by_user.is_(False))
    stmt = stmt.order_by(MatchingSession.created_at.desc())

    count_stmt = select(sql_func.count()).select_from(stmt.subquery())
    total = (await db.execute(count_stmt)).scalar_one()

    rows = (await db.scalars(stmt.offset((page - 1) * page_size).limit(page_size))).all()

    def to_dict(s: MatchingSession) -> dict:
        summary = None
        if s.summary_json:
            try:
                summary = json.loads(s.summary_json)
            except Exception:
                summary = None
        return {
            "session_id": s.session_id,
            "username": s.username,
            "session_type": s.session_type,
            "company_name": s.company_name,
            "status": s.status,
            "summary": summary,
            "deleted_by_user": s.deleted_by_user,
            "created_at": s.created_at.isoformat() if s.created_at else None,
            "completed_at": s.completed_at.isoformat() if s.completed_at else None,
        }

    return {
        "success": True,
        "page": page,
        "page_size": page_size,
        "total": total,
        "items": [to_dict(r) for r in rows],
    }
