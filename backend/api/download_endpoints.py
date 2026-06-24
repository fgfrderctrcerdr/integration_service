"""
Downloads: matching result Excel, ZIP of matched photos, individual photos.

All blobs come from `session_files` in PostgreSQL — no disk reads. Ownership
is enforced through the session row.
"""
from __future__ import annotations

import io
import logging
import zipfile
from pathlib import PurePosixPath

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response, StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.db import get_session
from backend.models import MatchingSession, SessionFile
from backend.utils.auth_middleware import get_current_user
from backend.utils.security import is_valid_session_id

router = APIRouter()
logger = logging.getLogger(__name__)


async def _owned_session(
    db: AsyncSession, username: str, session_id: str
) -> MatchingSession:
    if not is_valid_session_id(session_id):
        raise HTTPException(status_code=400, detail="Некорректный session_id")
    row = await db.scalar(
        select(MatchingSession).where(
            MatchingSession.session_id == session_id,
            MatchingSession.username == username,
        )
    )
    if row is None:
        raise HTTPException(status_code=404, detail="Сессия не найдена")
    return row


@router.get("/api/download-results/{session_id}")
async def download_results(
    session_id: str,
    request: Request,
    db: AsyncSession = Depends(get_session),
):
    username = get_current_user(request)
    sess = await _owned_session(db, username, session_id)
    blob = await db.scalar(
        select(SessionFile).where(
            SessionFile.session_id == sess.session_id,
            SessionFile.kind == "result_xlsx",
        )
    )
    if blob is None:
        raise HTTPException(status_code=404, detail="Файл результатов не найден")

    return Response(
        content=blob.data,
        media_type=blob.mime_type or "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="results_{session_id}.xlsx"'},
    )


@router.get("/api/download-photos/{session_id}")
async def download_photos(
    session_id: str,
    request: Request,
    db: AsyncSession = Depends(get_session),
):
    username = get_current_user(request)
    sess = await _owned_session(db, username, session_id)
    rows = (
        await db.scalars(
            select(SessionFile).where(
                SessionFile.session_id == sess.session_id,
                SessionFile.kind == "matched_photo",
            )
        )
    ).all()
    if not rows:
        raise HTTPException(status_code=404, detail="Фото не найдены")

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for r in rows:
            zf.writestr(r.filename, r.data)
    buf.seek(0)

    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="photos_{session_id}.zip"',
        },
    )


@router.get("/api/photo")
async def view_photo(
    path: str,
    request: Request,
    session: str | None = None,
    db: AsyncSession = Depends(get_session),
):
    """
    Stream an individual photo from the DB.

    Expected `path` shape: "output/matched/<filename>" or "output/unmatched/<filename>".
    `session` is required so we know which session's blobs to query.
    """
    username = get_current_user(request)
    if not session or not is_valid_session_id(session):
        raise HTTPException(status_code=400, detail="Не указан session")
    if not path or len(path) > 256:
        raise HTTPException(status_code=400, detail="Некорректный путь")

    parts = PurePosixPath(path).parts
    if len(parts) != 3 or parts[0] != "output" or parts[1] not in {"matched", "unmatched"}:
        raise HTTPException(status_code=400, detail="Недопустимый путь")

    kind = "matched_photo" if parts[1] == "matched" else "unmatched_photo"
    filename = parts[2]
    if "/" in filename or "\\" in filename:
        raise HTTPException(status_code=400, detail="Недопустимое имя файла")

    sess = await _owned_session(db, username, session)
    blob = await db.scalar(
        select(SessionFile).where(
            SessionFile.session_id == sess.session_id,
            SessionFile.kind == kind,
            SessionFile.filename == filename,
        )
    )
    if blob is None:
        raise HTTPException(status_code=404, detail="Фото не найдено")

    return Response(
        content=blob.data,
        media_type=blob.mime_type or "image/jpeg",
        headers={
            "Cache-Control": "no-cache, no-store, must-revalidate, private",
            "Pragma": "no-cache",
            "Expires": "0",
            "X-Content-Type-Options": "nosniff",
        },
    )
