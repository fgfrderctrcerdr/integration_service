"""
History API. Backed by PostgreSQL — no JSON files involved.

- GET  /api/history/{username}              — list sessions
- GET  /api/history/{username}/{session_id} — one session + all results
- DELETE /api/history/{username}/{session_id} — soft delete
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.db import get_session
from backend.models import MatchingResult, MatchingSession
from backend.utils.audit import record_audit
from backend.utils.auth_middleware import get_current_user
from backend.utils.security import is_valid_session_id

router = APIRouter()
logger = logging.getLogger(__name__)


def _forbidden() -> JSONResponse:
    return JSONResponse(status_code=403, content={"success": False, "error": "Доступ запрещён"})


def _session_to_dict(s: MatchingSession) -> dict:
    return {
        "session_id": s.session_id,
        "username": s.username,
        "session_type": s.session_type,
        "company_name": s.company_name,
        "status": s.status,
        "summary": json.loads(s.summary_json) if s.summary_json else None,
        "upload_status": s.upload_status,
        "upload_stats": json.loads(s.upload_stats_json) if s.upload_stats_json else None,
        "upload_details": json.loads(s.upload_details_json) if s.upload_details_json else None,
        "deleted_by_user": s.deleted_by_user,
        "created_at": s.created_at.isoformat() if s.created_at else None,
        "completed_at": s.completed_at.isoformat() if s.completed_at else None,
    }


def _result_to_dict(r: MatchingResult) -> dict:
    return {
        "employee_id": r.employee_id,
        "fio_excel": r.fio_excel or "",
        "fio_system": r.fio_system or "",
        "file_photo": r.file_photo or "",
        "photo_link": r.photo_link or "",
        "match_percent": r.match_percent,
        "status": r.status,
        "action": r.action or "",
    }


@router.get("/api/history/{username}")
async def get_user_history(
    username: str,
    request: Request,
    current_user: str = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    if username != current_user:
        return _forbidden()

    rows = (
        await db.scalars(
            select(MatchingSession)
            .where(
                MatchingSession.username == username,
                MatchingSession.deleted_by_user.is_(False),
            )
            .order_by(MatchingSession.created_at.desc())
        )
    ).all()

    return {"success": True, "sessions": [_session_to_dict(s) for s in rows]}


@router.get("/api/history/{username}/{session_id}")
async def get_session_details(
    username: str,
    session_id: str,
    request: Request,
    current_user: str = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    if username != current_user:
        return _forbidden()
    if not is_valid_session_id(session_id):
        return JSONResponse(status_code=400, content={"success": False, "error": "Некорректный session_id"})

    sess = await db.scalar(
        select(MatchingSession).where(
            MatchingSession.session_id == session_id,
            MatchingSession.username == username,
        )
    )
    if sess is None:
        return JSONResponse(status_code=404, content={"success": False, "error": "Сессия не найдена"})

    results = (
        await db.scalars(
            select(MatchingResult).where(MatchingResult.session_id == session_id).order_by(MatchingResult.id.asc())
        )
    ).all()

    return {
        "success": True,
        "session": _session_to_dict(sess),
        "results": [_result_to_dict(r) for r in results],
    }


@router.delete("/api/history/{username}/{session_id}")
async def delete_session(
    username: str,
    session_id: str,
    request: Request,
    current_user: str = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    if username != current_user:
        return _forbidden()
    if not is_valid_session_id(session_id):
        return JSONResponse(status_code=400, content={"success": False, "error": "Некорректный session_id"})

    sess = await db.scalar(
        select(MatchingSession).where(
            MatchingSession.session_id == session_id,
            MatchingSession.username == username,
        )
    )
    if sess is None:
        return JSONResponse(status_code=404, content={"success": False, "error": "Сессия не найдена"})

    sess.deleted_by_user = True
    await db.commit()

    await record_audit(
        db, action="session_deleted", actor=username, session_id=session_id, request=request,
    )

    return {"success": True, "message": "Сессия удалена"}
