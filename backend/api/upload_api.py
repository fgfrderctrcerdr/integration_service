"""
Upload to external server (verifyx.com).

Settings are stored in `upload_settings` (Postgres) — never on disk. The
BasicAuth password is never persisted; the user re-enters it for every
upload-to-server call.

Photo bytes for the upload come from `session_files` (kind=matched_photo),
so we don't depend on the disk layout at all.
"""
from __future__ import annotations

import asyncio
import io
import json
import logging
import os
import traceback
from datetime import datetime, timezone
from typing import Optional

import pandas as pd
from fastapi import APIRouter, Depends, Request
from fastapi.responses import Response, JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.db import get_session
from backend.models import (
    MatchingResult,
    MatchingSession,
    SessionFile,
    UploadSettings,
)
from backend.services.photo_uploader import PhotoUploader
from backend.utils.audit import record_audit
from backend.utils.auth_middleware import get_current_user
from backend.utils.security import is_valid_session_id

router = APIRouter()
logger = logging.getLogger(__name__)

upload_progress_storage: dict[str, dict] = {}


class UploadSettingsIn(BaseModel):
    host: str = Field(..., min_length=1, max_length=512)
    username: str = Field(..., min_length=1, max_length=128)
    filial_id: str = Field(..., min_length=1, max_length=64)
    project_code: str = "vhr"
    upload_route: Optional[str] = None


class UploadRequest(BaseModel):
    password: str = Field(..., min_length=1, max_length=512)
    host: Optional[str] = None
    username: Optional[str] = None
    filial_id: Optional[str] = None
    project_code: Optional[str] = None
    upload_route: Optional[str] = None


def _forbidden() -> JSONResponse:
    return JSONResponse(status_code=403, content={"success": False, "error": "Доступ запрещён"})


async def _owned_session(db: AsyncSession, username: str, session_id: str) -> Optional[MatchingSession]:
    if not is_valid_session_id(session_id):
        return None
    return await db.scalar(
        select(MatchingSession).where(
            MatchingSession.session_id == session_id,
            MatchingSession.username == username,
        )
    )


@router.get("/api/upload-settings/{username}/{session_id}")
async def get_upload_settings(
    username: str,
    session_id: str,
    current_user: str = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    if username != current_user:
        return _forbidden()
    sess = await _owned_session(db, username, session_id)
    if sess is None:
        return JSONResponse(status_code=404, content={"success": False, "error": "Сессия не найдена"})

    row = await db.scalar(select(UploadSettings).where(UploadSettings.session_id == session_id))
    if row is None:
        return {"success": True, "settings": None, "message": "Настройки не найдены"}

    return {
        "success": True,
        "settings": {
            "host": row.host,
            "username": row.username,
            "filial_id": row.filial_id,
            "project_code": row.project_code,
            "upload_route": row.upload_route,
            "saved_at": row.saved_at.isoformat() if row.saved_at else None,
        },
    }


@router.post("/api/upload-settings/{username}/{session_id}")
async def save_upload_settings(
    username: str,
    session_id: str,
    settings: UploadSettingsIn,
    request: Request,
    current_user: str = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    if username != current_user:
        return _forbidden()
    sess = await _owned_session(db, username, session_id)
    if sess is None:
        return JSONResponse(status_code=404, content={"success": False, "error": "Сессия не найдена"})

    row = await db.scalar(select(UploadSettings).where(UploadSettings.session_id == session_id))
    if row is None:
        row = UploadSettings(
            session_id=session_id,
            host=settings.host,
            username=settings.username,
            filial_id=settings.filial_id,
            project_code=settings.project_code or "vhr",
            upload_route=settings.upload_route,
        )
        db.add(row)
    else:
        row.host = settings.host
        row.username = settings.username
        row.filial_id = settings.filial_id
        row.project_code = settings.project_code or "vhr"
        row.upload_route = settings.upload_route
        row.saved_at = datetime.now(timezone.utc)

    if sess.upload_status == "not_uploaded":
        sess.upload_status = "settings_saved"
    await db.commit()

    await record_audit(
        db, action="upload_settings_saved", actor=username, session_id=session_id, request=request,
        details={"host": settings.host, "filial_id": settings.filial_id},
    )
    return {"success": True, "message": "Настройки сохранены"}


@router.get("/api/upload-status/{username}/{session_id}")
async def get_upload_status(
    username: str,
    session_id: str,
    current_user: str = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    if username != current_user:
        return _forbidden()
    sess = await _owned_session(db, username, session_id)
    if sess is None:
        return JSONResponse(status_code=404, content={"success": False, "error": "Сессия не найдена"})
    return {
        "success": True,
        "upload_status": sess.upload_status,
        "upload_stats": json.loads(sess.upload_stats_json) if sess.upload_stats_json else None,
    }


@router.get("/api/upload-progress/{username}/{session_id}")
async def get_upload_progress(
    username: str,
    session_id: str,
    current_user: str = Depends(get_current_user),
):
    if username != current_user:
        return _forbidden()
    if not is_valid_session_id(session_id):
        return JSONResponse(status_code=400, content={"error": "invalid session_id"})

    progress_key = f"{username}_{session_id}"
    return upload_progress_storage.get(
        progress_key,
        {"current": 0, "total": 0, "uploaded": 0, "errors": 0, "status": "idle"},
    )


@router.post("/api/upload-to-server/{username}/{session_id}")
async def upload_to_server(
    username: str,
    session_id: str,
    body: UploadRequest,
    request: Request,
    current_user: str = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    if username != current_user:
        return _forbidden()
    sess = await _owned_session(db, username, session_id)
    if sess is None:
        return JSONResponse(status_code=404, content={"success": False, "error": "Сессия не найдена"})

    progress_key = f"{username}_{session_id}"

    # Resolve settings: stored row + body overrides + always-from-body password.
    stored = await db.scalar(select(UploadSettings).where(UploadSettings.session_id == session_id))
    settings = {
        "host": (stored.host if stored else None),
        "username": (stored.username if stored else None),
        "filial_id": (stored.filial_id if stored else None),
        "project_code": (stored.project_code if stored else "vhr"),
        "upload_route": (stored.upload_route if stored else None),
    }
    for field in ("host", "username", "filial_id", "project_code", "upload_route"):
        value = getattr(body, field, None)
        if value:
            settings[field] = value

    missing = [k for k in ("host", "username", "filial_id") if not settings.get(k)]
    if missing:
        return JSONResponse(
            status_code=400,
            content={"success": False, "error": f"Не заданы поля: {', '.join(missing)}"},
        )

    # Photos come from DB (kind=matched_photo). Pull them all once.
    photo_blobs = (
        await db.scalars(
            select(SessionFile).where(
                SessionFile.session_id == session_id,
                SessionFile.kind == "matched_photo",
            )
        )
    ).all()

    if not photo_blobs:
        return JSONResponse(
            status_code=400,
            content={"success": False, "error": "Нет фото в БД для этой сессии"},
        )

    # Build employee_id -> {pin, fio} from MatchingResult rows.
    result_rows = (
        await db.scalars(
            select(MatchingResult).where(MatchingResult.session_id == session_id)
        )
    ).all()
    info_by_emp: dict[str, dict[str, str]] = {}
    for r in result_rows:
        emp_id = str(r.employee_id)
        if not emp_id:
            continue
        info_by_emp[emp_id] = {
            "fio": (r.fio_excel or r.fio_system or f"Employee {emp_id}"),
        }

    # persons_json on the session row maps employee_id -> pin (real pin).
    pin_by_emp: dict[str, str] = {}
    if sess.persons_json:
        try:
            persons = json.loads(sess.persons_json)
            for p in persons:
                pid = str(p.get("person_id") or "").strip()
                pin = str(p.get("pin") or "").strip()
                if pid and pin:
                    pin_by_emp[pid] = pin
        except Exception:
            logger.exception("[%s] persons_json parse failed", session_id)

    employees_to_upload = []
    for blob in photo_blobs:
        emp_id = blob.employee_id or blob.filename.rsplit(".", 1)[0]
        info = info_by_emp.get(emp_id, {})
        employees_to_upload.append(
            {
                "employee_id": emp_id,
                "photo_bytes": blob.data,
                "filename": blob.filename,
                "content_type": blob.mime_type or "image/jpeg",
                "fio": info.get("fio", f"Employee {emp_id}"),
                "pin": pin_by_emp.get(emp_id, emp_id),
            }
        )

    upload_progress_storage[progress_key] = {
        "current": 0, "total": len(employees_to_upload),
        "uploaded": 0, "errors": 0, "status": "uploading",
    }

    sess.upload_status = "uploading"
    sess.upload_started_at = datetime.now(timezone.utc)
    await db.commit()

    await record_audit(
        db, action="upload_to_server_started", actor=username, session_id=session_id, request=request,
        details={"host": settings["host"], "photos": len(employees_to_upload)},
    )

    uploader = PhotoUploader(
        host=settings["host"],
        username=settings["username"],
        password=body.password,
        filial_id=settings["filial_id"],
        project_code=settings.get("project_code") or "vhr",
        upload_route=settings.get("upload_route"),
        max_concurrent=int(os.getenv("UPLOAD_CONCURRENCY", "20")),
    )

    async def progress_callback(current: int, total: int):
        upload_progress_storage[progress_key] = {
            "current": current, "total": total, "uploaded": current,
            "errors": 0, "status": "uploading",
        }

    try:
        stats = await uploader.upload_batch(employees_to_upload, on_progress=progress_callback)
    except Exception as exc:
        logger.exception("[%s] uploader crashed", session_id)
        sess.upload_status = "error"
        sess.upload_error = repr(exc)[:2000]
        sess.upload_completed_at = datetime.now(timezone.utc)
        await db.commit()
        upload_progress_storage.pop(progress_key, None)
        await record_audit(
            db, action="upload_to_server_failed", actor=username, session_id=session_id, request=request,
            success=False, details={"error": repr(exc), "traceback": traceback.format_exc()[:4000]},
        )
        return JSONResponse(status_code=500, content={"success": False, "error": "Ошибка загрузки"})

    if stats.get("auth_error"):
        sess.upload_status = "auth_error"
        sess.upload_error = "HTTP 401 from external server"
        sess.upload_stats_json = json.dumps(stats, ensure_ascii=False, default=str)
        sess.upload_completed_at = datetime.now(timezone.utc)
        await db.commit()

        async def _clear_progress_async():
            await asyncio.sleep(5)
            upload_progress_storage.pop(progress_key, None)

        asyncio.create_task(_clear_progress_async())
        await record_audit(
            db, action="upload_to_server_failed", actor=username, session_id=session_id, request=request,
            success=False, details={"reason": "auth_error"},
        )
        return {
            "success": False,
            "auth_error": True,
            "error": "Ошибка авторизации (HTTP 401): неверный логин или пароль",
            "stats": stats,
        }

    upload_details = []
    error_dict = {
        err.get("employee_id"): err.get("error", "Unknown")
        for err in stats.get("error_details", [])
        if err.get("employee_id")
    }
    for emp in employees_to_upload:
        emp_id = emp["employee_id"]
        upload_details.append(
            {
                "employee_id": emp_id,
                "pin": emp["pin"],
                "fio": emp["fio"],
                "status": "error" if emp_id in error_dict else "uploaded",
            }
        )

    uploaded_count = sum(1 for d in upload_details if d["status"] == "uploaded")
    error_count = sum(1 for d in upload_details if d["status"] == "error")
    stats["uploaded"] = uploaded_count
    stats["errors"] = error_count

    # Build the upload-results xlsx in-memory and store it as a SessionFile row.
    try:
        df = pd.DataFrame(upload_details)
        df_export = df.copy()
        df_export.columns = ["Employee ID", "PIN", "ФИО", "Статус"]
        df_export["Статус"] = df_export["Статус"].map(
            {"uploaded": "Загружено", "error": "Ошибка"}
        )
        buf = io.BytesIO()
        df_export.to_excel(buf, index=False, engine="openpyxl")
        buf.seek(0)
        existing = await db.scalar(
            select(SessionFile).where(
                SessionFile.session_id == session_id,
                SessionFile.kind == "upload_results_xlsx",
            )
        )
        data_bytes = buf.getvalue()
        if existing is not None:
            existing.data = data_bytes
            existing.bytes_size = len(data_bytes)
            existing.created_at = datetime.now(timezone.utc)
        else:
            db.add(
                SessionFile(
                    session_id=session_id,
                    kind="upload_results_xlsx",
                    filename=f"upload_results_{session_id}.xlsx",
                    mime_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    bytes_size=len(data_bytes),
                    data=data_bytes,
                )
            )
    except Exception:
        logger.exception("[%s] upload_results xlsx persist failed", session_id)

    upload_status = "uploaded" if error_count == 0 else "error"
    upload_progress_storage[progress_key] = {
        "current": uploaded_count, "total": stats["total"],
        "uploaded": uploaded_count, "errors": error_count, "status": "completed",
    }

    sess.upload_status = upload_status
    sess.upload_stats_json = json.dumps(stats, ensure_ascii=False, default=str)
    sess.upload_details_json = json.dumps(upload_details, ensure_ascii=False)
    sess.upload_completed_at = datetime.now(timezone.utc)
    await db.commit()

    await record_audit(
        db, action="upload_to_server_completed", actor=username, session_id=session_id, request=request,
        success=(error_count == 0),
        details={"uploaded": uploaded_count, "errors": error_count, "total": stats["total"]},
    )

    async def _clear_progress_async():
        await asyncio.sleep(30)
        upload_progress_storage.pop(progress_key, None)

    asyncio.create_task(_clear_progress_async())

    return {
        "success": True,
        "upload_status": upload_status,
        "stats": stats,
        "upload_details": upload_details,
    }


@router.get("/api/download-upload-results/{username}/{session_id}")
async def download_upload_results(
    username: str,
    session_id: str,
    current_user: str = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    if username != current_user:
        return _forbidden()
    sess = await _owned_session(db, username, session_id)
    if sess is None:
        return JSONResponse(status_code=404, content={"success": False, "error": "Сессия не найдена"})

    blob = await db.scalar(
        select(SessionFile).where(
            SessionFile.session_id == session_id,
            SessionFile.kind == "upload_results_xlsx",
        )
    )
    if blob is None:
        return JSONResponse(
            status_code=404,
            content={"success": False, "error": "Excel с результатами загрузки не найден"},
        )

    return Response(
        content=blob.data,
        media_type=blob.mime_type or "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": f'attachment; filename="upload_results_{session_id}.xlsx"'
        },
    )
