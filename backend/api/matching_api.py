"""
Matching API — photo flow and Google Drive flow.

Session metadata and per-row results live in PostgreSQL (`matching_sessions`,
`matching_results`). Photos and Excel files stay on disk under
`storage/users/{user}/sessions/{session_id}` because they're blobs.

Every meaningful step emits a log line and an audit entry, so failures are
traceable from Railway logs alone.
"""
from __future__ import annotations

import asyncio
import io
import json
import logging
import os
import shutil
import time
import traceback
import uuid
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

import pandas as pd
from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from fastapi.responses import JSONResponse
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.config import USERS_DIR
from backend.db import get_session
from backend.models import MatchingResult, MatchingSession, SessionFile
from backend.services.drive_service import GoogleDriveService
from backend.utils.audit import record_audit
from backend.utils.auth_middleware import get_current_user
from backend.utils.security import (
    ALLOWED_IMAGE_EXTS,
    is_valid_session_id,
    normalize_image_to_jpeg,
    safe_filename,
    safe_join,
)

router = APIRouter()
logger = logging.getLogger(__name__)

# Upload limits — keep in sync with the frontend so users see the same numbers.
MAX_PHOTO_BYTES = int(os.getenv("MAX_PHOTO_BYTES", str(10 * 1024 * 1024)))      # 10 MB
MAX_PHOTOS_PER_REQUEST = int(os.getenv("MAX_PHOTOS_PER_REQUEST", "5000"))
# Сколько ОТДЕЛЬНЫХ фото (не в ZIP) можно прислать за один запрос. Больше —
# просим упаковать в ZIP: браузер шлёт один файл вместо сотен, и запрос не
# обрывается по таймауту. ZIP под этот лимит не подпадает (внутри сколько
# угодно фото в любых вложенных папках).
MAX_DIRECT_PHOTOS = int(os.getenv("MAX_DIRECT_PHOTOS", "200"))
MAX_EXCEL_BYTES = int(os.getenv("MAX_EXCEL_BYTES", str(20 * 1024 * 1024)))      # 20 MB

# ZIP guards (defenders for zip-bomb / zip-slip / depth-explosion).
MAX_ZIP_BYTES = int(os.getenv("MAX_ZIP_BYTES", str(500 * 1024 * 1024)))            # 500 MB
MAX_ZIP_UNCOMPRESSED = int(os.getenv("MAX_ZIP_UNCOMPRESSED", str(2 * 1024 * 1024 * 1024)))  # 2 GB
MAX_FILES_IN_ZIP = int(os.getenv("MAX_FILES_IN_ZIP", "20000"))
MAX_NESTED_ZIP_DEPTH = int(os.getenv("MAX_NESTED_ZIP_DEPTH", "3"))

download_progress: dict[str, dict] = {}


# --- Helpers ------------------------------------------------------------

def _new_session_id() -> str:
    """Stable, URL-safe id. Doubles as folder name on disk."""
    return uuid.uuid4().hex


def _session_dir(username: str, session_id: str) -> Path:
    base = USERS_DIR / username / "sessions"
    base.mkdir(parents=True, exist_ok=True)
    target = base / session_id
    target.mkdir(parents=True, exist_ok=True)
    return target


def _ensure_owner(token_user: str, claimed_user: str) -> JSONResponse | None:
    if token_user != claimed_user:
        logger.warning("forbidden access: token=%s claimed=%s", token_user, claimed_user)
        return JSONResponse(
            status_code=403,
            content={"success": False, "error": "Доступ запрещён"},
        )
    return None


def _allocate_target_name(dest_dir: Path, cleaned: str, seen: set[str]) -> tuple[Path, str]:
    target = dest_dir / cleaned
    if cleaned not in seen and not target.exists():
        return target, cleaned
    stem = Path(cleaned).stem
    ext = Path(cleaned).suffix.lower()
    counter = 1
    while True:
        candidate = f"{stem}_{counter}{ext}"
        candidate_path = dest_dir / candidate
        if candidate not in seen and not candidate_path.exists():
            return candidate_path, candidate
        counter += 1


def _persist_image_bytes(content: bytes, raw_name: str, dest_dir: Path, seen: set[str]) -> Path | None:
    """
    Validate `content` as an image, normalise it to JPEG, and write it under a
    safe name. Filename keeps its original stem (matching keys off the stem).
    Never raises — returns None on any failure.
    """
    if not content or len(content) > MAX_PHOTO_BYTES:
        return None
    cleaned = safe_filename(raw_name)
    ext = Path(cleaned).suffix.lower()
    if ext not in ALLOWED_IMAGE_EXTS:
        return None
    try:
        # Normalise everything to JPEG: handles HEIC/HEIF from iPhones, PNG with
        # alpha, sideways photos that need EXIF rotation, oversized images, etc.
        jpeg_bytes, _ = normalize_image_to_jpeg(content)
    except ValueError as exc:
        logger.debug("image normalize rejected %r: %s", raw_name, exc)
        return None

    # Replace whatever extension the user uploaded with .jpg.
    cleaned = Path(cleaned).stem + ".jpg"

    target, final_name = _allocate_target_name(dest_dir, cleaned, seen)
    try:
        safe_join(dest_dir, final_name)
    except ValueError:
        return None
    with open(target, "wb") as f:
        f.write(jpeg_bytes)
    seen.add(final_name)
    return target


def _is_zip_bytes(head: bytes) -> bool:
    return head.startswith(b"PK\x03\x04") or head.startswith(b"PK\x05\x06") or head.startswith(b"PK\x07\x08")


def _looks_like_zip(filename: str | None, content_head: bytes) -> bool:
    if Path(filename or "").suffix.lower() == ".zip":
        return True
    return _is_zip_bytes(content_head)


def _extract_photos_from_zip_bytes(
    zip_bytes: bytes,
    dest_dir: Path,
    seen: set[str],
    *,
    depth: int = 0,
) -> tuple[list[Path], str | None]:
    saved: list[Path] = []
    if depth > MAX_NESTED_ZIP_DEPTH:
        return saved, None
    if len(zip_bytes) > MAX_ZIP_BYTES and depth == 0:
        return saved, f"ZIP-архив превышает {MAX_ZIP_BYTES // (1024 * 1024)} MB"

    try:
        zf = zipfile.ZipFile(io.BytesIO(zip_bytes))
    except zipfile.BadZipFile:
        return saved, "Невалидный ZIP-архив"

    members = zf.infolist()
    if len(members) > MAX_FILES_IN_ZIP:
        return saved, f"В ZIP слишком много файлов (макс. {MAX_FILES_IN_ZIP})"

    total_uncompressed = sum(m.file_size for m in members)
    if total_uncompressed > MAX_ZIP_UNCOMPRESSED:
        return saved, "ZIP слишком большой в распакованном виде"

    skipped = 0
    for member in members:
        if member.is_dir():
            continue
        member_name = member.filename or ""
        if "__MACOSX" in member_name or member_name.endswith(".DS_Store") or member_name.endswith("Thumbs.db"):
            continue
        basename = Path(member_name).name
        if not basename or basename.startswith("."):
            continue
        ext = Path(basename).suffix.lower()
        if member.file_size > MAX_PHOTO_BYTES * 10:
            skipped += 1
            continue
        try:
            with zf.open(member) as f:
                content = f.read(member.file_size + 1)
        except Exception as exc:
            logger.warning("zip member %r read failed: %s", member_name, exc)
            skipped += 1
            continue

        if ext == ".zip" or _is_zip_bytes(content[:4]):
            inner_saved, inner_err = _extract_photos_from_zip_bytes(content, dest_dir, seen, depth=depth + 1)
            saved.extend(inner_saved)
            if inner_err and depth == 0:
                return saved, inner_err
            continue

        if ext not in ALLOWED_IMAGE_EXTS:
            skipped += 1
            continue

        target = _persist_image_bytes(content, basename, dest_dir, seen)
        if target is not None:
            saved.append(target)
        else:
            skipped += 1

    if depth == 0:
        logger.info("zip extracted: kept=%d skipped=%d total_members=%d", len(saved), skipped, len(members))
    return saved, None


async def _save_photos(
    photos: Iterable[UploadFile], dest_dir: Path
) -> tuple[list[Path], JSONResponse | None]:
    saved: list[Path] = []
    seen: set[str] = set()
    photos = list(photos)

    if len(photos) > MAX_PHOTOS_PER_REQUEST:
        return saved, JSONResponse(
            status_code=400,
            content={"success": False, "error": f"Слишком много файлов (макс. {MAX_PHOTOS_PER_REQUEST})"},
        )

    # Слишком много ОТДЕЛЬНЫХ фото в одном запросе обрывается по таймауту ещё до
    # обработки. Не молчим — подсказываем упаковать их в ZIP (его браузер
    # отправит одним файлом, а сервер сам разберёт все вложенные папки).
    direct_images = [p for p in photos if Path(p.filename or "").suffix.lower() != ".zip"]
    if len(direct_images) > MAX_DIRECT_PHOTOS:
        return saved, JSONResponse(
            status_code=400,
            content={
                "success": False,
                "error": (
                    f"Слишком много отдельных фотографий: {len(direct_images)} "
                    f"(за один раз можно не больше {MAX_DIRECT_PHOTOS}).\n\n"
                    "📦 Запакуйте фотографии в ZIP-архив и прикрепите его — так "
                    "загрузка идёт быстро и без ошибок. Папки внутри архива, в том "
                    "числе вложенные одна в другую, разбираются автоматически.\n\n"
                    "Можно приложить и ZIP, и отдельные фото вместе."
                ),
            },
        )

    zip_count = 0
    image_count = 0

    for photo in photos:
        original_name = photo.filename or "photo"
        try:
            content = await photo.read()
        except Exception as exc:
            logger.exception("upload read failed for %r: %s", original_name, exc)
            continue
        if not content:
            continue

        head = content[:4]
        if _looks_like_zip(original_name, head):
            if len(content) > MAX_ZIP_BYTES:
                return saved, JSONResponse(
                    status_code=400,
                    content={
                        "success": False,
                        "error": f"ZIP-архив {original_name} превышает {MAX_ZIP_BYTES // (1024 * 1024)} MB",
                    },
                )
            zip_saved, err = _extract_photos_from_zip_bytes(content, dest_dir, seen)
            saved.extend(zip_saved)
            zip_count += 1
            if err is not None:
                return saved, JSONResponse(status_code=400, content={"success": False, "error": err})
            continue

        if len(content) > MAX_PHOTO_BYTES:
            return saved, JSONResponse(
                status_code=400,
                content={
                    "success": False,
                    "error": f"Файл {original_name} превышает {MAX_PHOTO_BYTES // (1024 * 1024)} MB",
                },
            )
        target = _persist_image_bytes(content, original_name, dest_dir, seen)
        if target is not None:
            saved.append(target)
            image_count += 1

    logger.info("photos saved: total=%d (images=%d zips=%d)", len(saved), image_count, zip_count)

    if not saved:
        return saved, JSONResponse(
            status_code=400,
            content={
                "success": False,
                "error": "Не удалось обработать ни одного изображения. Проверьте, что файлы — это JPG/PNG/WEBP/GIF/BMP или ZIP с фотографиями внутри.",
            },
        )

    return saved, None


async def _save_xlsx(upload: UploadFile, dest: Path) -> JSONResponse | None:
    try:
        content = await upload.read()
    except Exception:
        logger.exception("xlsx read failed")
        return JSONResponse(status_code=400, content={"success": False, "error": "Не удалось прочитать Excel"})
    if not content:
        return JSONResponse(status_code=400, content={"success": False, "error": "Excel пуст"})
    if len(content) > MAX_EXCEL_BYTES:
        return JSONResponse(
            status_code=400,
            content={"success": False, "error": f"Excel превышает {MAX_EXCEL_BYTES // (1024*1024)} MB"},
        )
    suffix = Path(upload.filename or "").suffix.lower()
    if suffix == ".xls":
        return JSONResponse(status_code=400, content={"success": False, "error": "Старый формат .xls не поддерживается. Пересохраните файл как .xlsx (Файл → Сохранить как → Книга Excel .xlsx)."})
    if suffix != ".xlsx":
        return JSONResponse(status_code=400, content={"success": False, "error": "Загрузите Excel в формате .xlsx"})
    with open(dest, "wb") as f:
        f.write(content)
    logger.info("xlsx saved to %s (%d bytes)", dest, len(content))
    return None


async def _persist_session(
    db: AsyncSession,
    *,
    session_id: str,
    username: str,
    session_type: str,
    company_name: str,
) -> MatchingSession:
    row = MatchingSession(
        session_id=session_id,
        username=username,
        session_type=session_type,
        company_name=company_name,
        status="in_progress",
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return row


async def _persist_results(
    db: AsyncSession,
    *,
    session_id: str,
    summary: dict,
    results: list[dict],
    completed: bool = True,
) -> None:
    sess = await db.scalar(select(MatchingSession).where(MatchingSession.session_id == session_id))
    if sess is None:
        logger.error("persist_results: session %s not found", session_id)
        return
    sess.summary_json = json.dumps(summary, ensure_ascii=False)
    sess.status = "completed" if completed else "error"
    if completed:
        sess.completed_at = datetime.now(timezone.utc)

    for r in results:
        db.add(
            MatchingResult(
                session_id=session_id,
                employee_id=str(r.get("employee_id", "")),
                fio_excel=str(r.get("fio_excel", "") or "")[:256],
                fio_system=(str(r.get("fio_system")) if r.get("fio_system") is not None else None),
                file_photo=(str(r.get("file_photo")) if r.get("file_photo") else None),
                photo_link=(str(r.get("photo_link")) if r.get("photo_link") else None),
                match_percent=float(r.get("match_percent") or 0),
                status=str(r.get("status") or "no_photo"),
                action=(str(r.get("action")) if r.get("action") else None),
            )
        )
    await db.commit()


def _guess_mime(suffix: str) -> str:
    suffix = suffix.lower()
    return {
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".png": "image/png",
        ".webp": "image/webp",
        ".gif": "image/gif",
        ".bmp": "image/bmp",
        ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        ".xls": "application/vnd.ms-excel",
    }.get(suffix, "application/octet-stream")


async def _store_file(
    db: AsyncSession,
    *,
    session_id: str,
    kind: str,
    file_path: Path,
    employee_id: str | None = None,
) -> None:
    """Read a file from disk and store it as a SessionFile row. No-op if missing."""
    if not file_path.exists() or not file_path.is_file():
        return
    try:
        with open(file_path, "rb") as f:
            data = f.read()
    except Exception:
        logger.exception("could not read %s for DB storage", file_path)
        return
    sf = SessionFile(
        session_id=session_id,
        kind=kind,
        employee_id=employee_id,
        filename=file_path.name,
        mime_type=_guess_mime(file_path.suffix),
        bytes_size=len(data),
        data=data,
    )
    db.add(sf)


async def _store_directory_photos(
    db: AsyncSession,
    *,
    session_id: str,
    directory: Path,
    kind: str,
    set_employee_id: bool,
) -> int:
    """Walk a directory, storing every image inside as a SessionFile of `kind`."""
    if not directory.exists() or not directory.is_dir():
        return 0
    count = 0
    for f in directory.iterdir():
        if not f.is_file():
            continue
        if f.suffix.lower() not in ALLOWED_IMAGE_EXTS:
            continue
        emp_id = f.stem if set_employee_id else None
        await _store_file(db, session_id=session_id, kind=kind, file_path=f, employee_id=emp_id)
        count += 1
    return count


async def _mark_session_failed(db: AsyncSession, session_id: str, message: str) -> None:
    try:
        sess = await db.scalar(select(MatchingSession).where(MatchingSession.session_id == session_id))
        if sess is not None:
            sess.status = "error"
            sess.error_message = message[:2000]
            sess.completed_at = datetime.now(timezone.utc)
            await db.commit()
    except Exception:
        logger.exception("could not mark session %s as failed", session_id)
        await db.rollback()


# --- Endpoints ----------------------------------------------------------

@router.get("/api/progress/{session_id}")
async def get_progress(
    session_id: str,
    current_user: str = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    # Раньше эндпоинт был публичным и отдавал прогресс/имя файла любой сессии по
    # её id. Теперь требуем вход и проверяем, что сессия принадлежит юзеру.
    if not is_valid_session_id(session_id):
        return JSONResponse(status_code=400, content={"error": "invalid session_id"})
    owns = await db.scalar(
        select(MatchingSession.id).where(
            MatchingSession.session_id == session_id,
            MatchingSession.username == current_user,
        )
    )
    if owns is None:
        return JSONResponse(status_code=404, content={"error": "session not found"})
    return download_progress.get(
        session_id,
        {"total": 0, "current": 0, "percent": 0, "status": "waiting", "current_file": ""},
    )


@router.post("/api/match")
async def match_photos(
    request: Request,
    username: str = Form(...),
    company_name: str = Form(""),
    photos: list[UploadFile] = File(...),
    excel: UploadFile = File(...),
    token_user: str = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    err = _ensure_owner(token_user, username)
    if err is not None:
        return err

    request_start = time.time()
    company_name = (company_name or "")[:200]
    session_id = _new_session_id()

    logger.info(
        "match start user=%s company=%r session_id=%s photos=%d", username, company_name, session_id, len(photos)
    )

    try:
        await _persist_session(
            db, session_id=session_id, username=username,
            session_type="photo_matching", company_name=company_name,
        )
    except Exception:
        logger.exception("could not persist initial session row")
        return JSONResponse(status_code=500, content={"success": False, "error": "Не удалось создать сессию в БД"})

    await record_audit(
        db, action="match_started", actor=username, session_id=session_id, request=request,
        details={"company_name": company_name, "photos_count": len(photos), "type": "photo_matching"},
    )

    sdir = _session_dir(username, session_id)
    photos_dir = sdir / "input" / "photos"
    excel_dir = sdir / "input" / "excel"
    matched_dir = sdir / "output" / "matched"
    unmatched_dir = sdir / "output" / "unmatched"
    for folder in (photos_dir, excel_dir, matched_dir, unmatched_dir):
        folder.mkdir(parents=True, exist_ok=True)

    try:
        logger.info("[%s] step: save photos", session_id)
        saved_photos, perr = await _save_photos(photos, photos_dir)
        if perr is not None:
            await _mark_session_failed(db, session_id, "save_photos error")
            await record_audit(db, action="match_failed", actor=username, session_id=session_id,
                               request=request, success=False, details={"step": "save_photos"})
            return perr

        logger.info("[%s] step: save excel", session_id)
        excel_path = excel_dir / "input.xlsx"
        eerr = await _save_xlsx(excel, excel_path)
        if eerr is not None:
            await _mark_session_failed(db, session_id, "save_xlsx error")
            await record_audit(db, action="match_failed", actor=username, session_id=session_id,
                               request=request, success=False, details={"step": "save_xlsx"})
            return eerr

        # Build persons.json (used by the upload-to-server flow). Best-effort.
        try:
            logger.info("[%s] step: build persons.json", session_id)
            df_excel = pd.read_excel(excel_path, dtype=str)
            df_excel.columns = df_excel.columns.str.strip()

            employee_id_col = None
            pin_col = None
            for col in df_excel.columns:
                col_lower = col.lower().replace("_", "").replace(" ", "")
                if "employeeid" in col_lower or col_lower == "id":
                    employee_id_col = col
                if col_lower == "pin":
                    pin_col = col

            if employee_id_col and pin_col:
                persons_data = []
                for _, row in df_excel.iterrows():
                    emp_id = str(row[employee_id_col]).strip()
                    pin = str(row[pin_col]).strip()
                    if emp_id and pin and emp_id.lower() != "nan" and pin.lower() != "nan":
                        persons_data.append(
                            {"person_id": int(emp_id) if emp_id.isdigit() else emp_id, "pin": pin}
                        )
                # Persist persons mapping to the matching_sessions row instead of disk.
                sess_row = await db.scalar(
                    select(MatchingSession).where(MatchingSession.session_id == session_id)
                )
                if sess_row is not None:
                    sess_row.persons_json = json.dumps(persons_data, ensure_ascii=False)
                    await db.commit()
                logger.info("[%s] persons mapping persisted (%d entries)", session_id, len(persons_data))
            else:
                logger.warning("[%s] persons mapping skipped: id/pin columns not found", session_id)
        except Exception:
            logger.exception("[%s] persons mapping build failed", session_id)

        # Run matching off the event loop.
        from backend.services.matching_service import MatchingService

        logger.info("[%s] step: run matcher", session_id)
        executor = ThreadPoolExecutor(max_workers=1)
        loop = asyncio.get_event_loop()
        try:
            matching_result = await loop.run_in_executor(
                executor,
                MatchingService.match_employees_photo_method,
                str(photos_dir),
                str(excel_path),
                sdir,
            )
        except Exception as exc:
            # Проблема с данными (нет нужных колонок в Excel, битый файл и т.п.) —
            # отдаём ПОНЯТНУЮ ошибку пользователю вместо «внутренней ошибки» 500.
            logger.exception("[%s] matcher failed", session_id)
            await _mark_session_failed(db, session_id, str(exc))
            await record_audit(
                db, action="match_failed", actor=username, session_id=session_id,
                request=request, success=False,
                details={"step": "matcher", "error": str(exc)[:500]},
            )
            msg = str(exc) if isinstance(exc, ValueError) else (
                "Не удалось выполнить сопоставление. Проверьте, что Excel в формате .xlsx "
                "с колонками ФИО и ID, а фотографии — корректные изображения."
            )
            return JSONResponse(status_code=400, content={"success": False, "error": msg})
        finally:
            executor.shutdown(wait=False)

        summary = matching_result["summary"]
        results = matching_result["results"]
        logger.info("[%s] matcher done: %s", session_id, summary)

        # Excel of results (kept for download).
        logger.info("[%s] step: write result xlsx", session_id)
        output_excel = sdir / "output" / "matching_result.xlsx"
        df_results = pd.DataFrame(results) if results else pd.DataFrame(
            columns=["employee_id", "fio_excel", "file_photo", "match_percent", "status"]
        )
        for col in ("employee_id", "fio_excel", "file_photo", "match_percent", "status"):
            if col not in df_results.columns:
                df_results[col] = "" if col != "match_percent" else 0
        df_excel_out = df_results[["employee_id", "fio_excel", "file_photo", "match_percent", "status"]].copy()
        df_excel_out.rename(
            columns={
                "employee_id": "Employee ID",
                "fio_excel": "ФИО Excel",
                "file_photo": "Файл фото",
                "match_percent": "Совпадение %",
                "status": "Статус",
            },
            inplace=True,
        )
        df_excel_out.to_excel(output_excel, index=False)

        logger.info("[%s] step: persist results to DB", session_id)
        await _persist_results(db, session_id=session_id, summary=summary, results=results, completed=True)

        # Persist binary artifacts to DB so JSON / disk are no longer
        # the source of truth for downloads.
        logger.info("[%s] step: persist input excel + photos + result xlsx to DB", session_id)
        await _store_file(db, session_id=session_id, kind="input_excel", file_path=excel_path)
        n_matched = await _store_directory_photos(
            db, session_id=session_id, directory=matched_dir, kind="matched_photo", set_employee_id=True,
        )
        n_unmatched = await _store_directory_photos(
            db, session_id=session_id, directory=unmatched_dir, kind="unmatched_photo", set_employee_id=False,
        )
        await _store_file(db, session_id=session_id, kind="result_xlsx", file_path=output_excel)
        await db.commit()
        logger.info(
            "[%s] DB blobs stored: matched=%d unmatched=%d", session_id, n_matched, n_unmatched
        )

        await record_audit(
            db, action="match_completed", actor=username, session_id=session_id, request=request,
            details={
                "summary": summary,
                "duration_sec": round(time.time() - request_start, 2),
                "blobs": {"matched": n_matched, "unmatched": n_unmatched},
            },
        )

        logger.info("[%s] match done in %.2fs", session_id, time.time() - request_start)
        return {
            "success": True,
            "session_id": session_id,
            "summary": summary,
            "results": results,
        }

    except Exception as exc:
        tb = traceback.format_exc()
        logger.exception("[%s] match failed", session_id)
        await _mark_session_failed(db, session_id, f"{exc!r}")
        await record_audit(
            db, action="match_failed", actor=username, session_id=session_id, request=request,
            success=False, details={"error": repr(exc), "traceback": tb[:4000]},
        )
        return JSONResponse(
            status_code=500,
            content={"success": False, "error": "Внутренняя ошибка во время сопоставления"},
        )


@router.post("/api/match-google")
async def match_google_drive(
    request: Request,
    username: str = Form(...),
    company_name: str = Form(""),
    links: UploadFile = File(...),
    excel: UploadFile = File(...),
    token_user: str = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    err = _ensure_owner(token_user, username)
    if err is not None:
        return err

    request_start = time.time()
    company_name = (company_name or "")[:200]
    session_id = _new_session_id()
    logger.info("match-google start user=%s company=%r session_id=%s", username, company_name, session_id)

    try:
        await _persist_session(
            db, session_id=session_id, username=username,
            session_type="google_matching", company_name=company_name,
        )
    except Exception:
        logger.exception("could not persist initial google session row")
        return JSONResponse(status_code=500, content={"success": False, "error": "Не удалось создать сессию в БД"})

    await record_audit(
        db, action="match_started", actor=username, session_id=session_id,
        request=request, details={"company_name": company_name, "type": "google_matching"},
    )

    sdir = _session_dir(username, session_id)
    input_dir = sdir / "input"
    matched_dir = sdir / "output" / "matched"
    temp_photos_dir = sdir / "output" / "temp_photos"
    for folder in (input_dir, matched_dir, temp_photos_dir):
        folder.mkdir(parents=True, exist_ok=True)

    try:
        logger.info("[%s] step: save excels", session_id)
        links_path = input_dir / "links.xlsx"
        employees_path = input_dir / "employees.xlsx"
        for upload, dest in ((links, links_path), (excel, employees_path)):
            err_resp = await _save_xlsx(upload, dest)
            if err_resp is not None:
                await _mark_session_failed(db, session_id, "save_xlsx error")
                await record_audit(db, action="match_failed", actor=username, session_id=session_id,
                                   request=request, success=False, details={"step": "save_xlsx"})
                return err_resp

        logger.info("[%s] step: parse links.xlsx", session_id)
        wb_links = load_workbook(links_path)
        ws_links = wb_links.active
        headers = [(cell.value or "").strip() if cell.value else "" for cell in ws_links[1]]
        fio_col_idx = link_col_idx = None
        for idx, header in enumerate(headers):
            if header.lower() in {"fio", "фио", "fio_system"}:
                fio_col_idx = idx
            if header.lower() in {"photo_link", "link", "ссылка", "url"}:
                link_col_idx = idx
        if fio_col_idx is None or link_col_idx is None:
            await _mark_session_failed(db, session_id, "links.xlsx columns not found")
            return JSONResponse(
                status_code=400,
                content={"success": False, "error": "Не найдены колонки FIO/Photo Link в файле ссылок"},
            )

        links_data = []
        for row in ws_links.iter_rows(min_row=2):
            fio_cell = row[fio_col_idx]
            link_cell = row[link_col_idx]
            fio = str(fio_cell.value).strip() if fio_cell.value else ""
            if link_cell.hyperlink:
                photo_link = link_cell.hyperlink.target
            elif link_cell.value:
                photo_link = str(link_cell.value).strip()
            else:
                photo_link = ""
            if fio and photo_link:
                links_data.append({"fio": fio, "photo_link": photo_link})

        logger.info("[%s] parsed %d links", session_id, len(links_data))

        logger.info("[%s] step: parse employees.xlsx", session_id)
        df_employees = pd.read_excel(employees_path, dtype=str)
        df_employees.columns = df_employees.columns.str.strip()
        col_mapping: dict[str, str] = {}
        for col in df_employees.columns:
            col_lower = col.lower().replace("_", "").replace(" ", "")
            if "fiosystem" in col_lower or col_lower == "fio":
                col_mapping["fio_system"] = col
            if "employeeid" in col_lower or col_lower == "id":
                col_mapping["employee_id"] = col
            if col_lower == "pin":
                col_mapping["pin"] = col

        if not all(k in col_mapping for k in ("fio_system", "employee_id", "pin")):
            await _mark_session_failed(db, session_id, "employees.xlsx columns not found")
            return JSONResponse(
                status_code=400,
                content={"success": False, "error": "Не найдены колонки в employees.xlsx"},
            )

        fio_to_data: dict[str, dict[str, str]] = {}
        persons_data = []
        for _, row in df_employees.iterrows():
            fio = str(row[col_mapping["fio_system"]]).strip()
            emp_id = str(row[col_mapping["employee_id"]]).strip()
            pin = str(row[col_mapping["pin"]]).strip()
            fio_to_data[fio] = {"employee_id": emp_id, "pin": pin}
            if emp_id and pin and emp_id.lower() != "nan" and pin.lower() != "nan":
                persons_data.append({"person_id": int(emp_id) if emp_id.isdigit() else emp_id, "pin": pin})

        sess_row = await db.scalar(
            select(MatchingSession).where(MatchingSession.session_id == session_id)
        )
        if sess_row is not None:
            sess_row.persons_json = json.dumps(persons_data, ensure_ascii=False)
            await db.commit()

        items_to_download = []
        for item in links_data:
            data = fio_to_data.get(item["fio"], {"employee_id": "UNKNOWN", "pin": "UNKNOWN"})
            items_to_download.append({
                "fio": item["fio"],
                "employee_id": data["employee_id"],
                "pin": data["pin"],
                "photo_link": item["photo_link"],
            })

        logger.info("[%s] step: init Google Drive client", session_id)
        try:
            drive_service = GoogleDriveService()
        except FileNotFoundError:
            logger.error("[%s] drive.json missing", session_id)
            await _mark_session_failed(db, session_id, "drive.json missing")
            return JSONResponse(status_code=400, content={"success": False, "error": "Service account не найден"})

        download_progress[session_id] = {
            "total": len(items_to_download), "current": 0, "percent": 0,
            "status": "downloading", "current_file": "",
        }

        def progress_callback(current: int, total: int, filename: str):
            percent = int((current / total) * 100) if total > 0 else 0
            download_progress[session_id] = {
                "total": total, "current": current, "percent": percent,
                "status": "downloading", "current_file": filename,
            }

        logger.info("[%s] step: download from Drive (%d items)", session_id, len(items_to_download))
        download_results = drive_service.download_batch(
            items_to_download,
            temp_photos_dir,
            session_id=session_id,
            progress_callback=progress_callback,
        )
        downloaded_count = sum(1 for r in download_results if r["status"] == "DOWNLOADED")

        # Move matched files to output/matched.
        matched_count = 0
        for item in items_to_download:
            emp_id = item["employee_id"]
            if emp_id == "UNKNOWN":
                continue
            primary_file = None
            for ext in (".jpg", ".png", ".gif"):
                temp_file = temp_photos_dir / f"{emp_id}{ext}"
                if temp_file.exists():
                    primary_file = temp_file
                    break
            if primary_file:
                dest = matched_dir / primary_file.name
                shutil.move(str(primary_file), str(dest))
                matched_count += 1
        shutil.rmtree(temp_photos_dir, ignore_errors=True)

        # Build per-row results.
        matching_results = []
        download_map = {r.get("employee_id"): r for r in download_results}

        for _, employee in df_employees.iterrows():
            emp_id = str(employee[col_mapping["employee_id"]]).strip()
            fio_excel = str(employee[col_mapping["fio_system"]]).strip()
            fio_system = ""
            photo_link = ""
            match_percent = 0.0
            status = "no_link"
            action = ""
            for item in items_to_download:
                if item["employee_id"] == emp_id:
                    fio_system = item["fio"]
                    photo_link = item["photo_link"]
                    if emp_id in download_map and download_map[emp_id].get("status") == "DOWNLOADED":
                        for ext in (".jpg", ".png", ".gif"):
                            if (matched_dir / f"{emp_id}{ext}").exists():
                                match_percent = 100.0
                                status = "matched"
                                action = f"output/matched/{emp_id}{ext}"
                                break
                    break
            matching_results.append({
                "employee_id": emp_id,
                "fio_excel": fio_excel,
                "fio_system": fio_system,
                "photo_link": photo_link,
                "match_percent": match_percent,
                "status": status,
                "action": action,
            })

        logger.info("[%s] step: write result xlsx", session_id)
        output_excel = sdir / "output" / "matching_result.xlsx"
        wb = Workbook()
        ws = wb.active
        ws.title = "Результаты"
        ws.append(["Employee ID", "ФИО Excel", "ФИО System", "Photo Link", "Match %", "Status"])
        for idx, row in enumerate(matching_results, 2):
            ws[f"A{idx}"] = row["employee_id"]
            ws[f"B{idx}"] = row["fio_excel"]
            ws[f"C{idx}"] = row["fio_system"]
            if row["photo_link"]:
                ws[f"D{idx}"].hyperlink = row["photo_link"]
                ws[f"D{idx}"].value = "Открыть фото"
                ws[f"D{idx}"].font = Font(color="0563C1", underline="single")
            else:
                ws[f"D{idx}"] = ""
            ws[f"E{idx}"] = row["match_percent"]
            ws[f"F{idx}"] = row["status"]
        for column in ws.columns:
            max_length = 0
            column_letter = column[0].column_letter
            for cell in column:
                try:
                    val = str(cell.value or "")
                    if len(val) > max_length:
                        max_length = len(val)
                except Exception:
                    pass
            ws.column_dimensions[column_letter].width = min(max_length + 2, 50)
        wb.save(output_excel)

        summary = {
            "total_links": len(items_to_download),
            "total_employees": len(df_employees),
            "downloaded_photos": downloaded_count,
            "matched": matched_count,
            "not_found": len(df_employees) - matched_count,
            "errors": 0,
            "avg_match_percent": 100.0 if matched_count > 0 else 0.0,
        }

        logger.info("[%s] step: persist results to DB", session_id)
        await _persist_results(db, session_id=session_id, summary=summary, results=matching_results, completed=True)

        logger.info("[%s] step: persist photos + result xlsx to DB", session_id)
        await _store_file(db, session_id=session_id, kind="links_xlsx", file_path=links_path)
        await _store_file(db, session_id=session_id, kind="employees_xlsx", file_path=employees_path)
        n_matched = await _store_directory_photos(
            db, session_id=session_id, directory=matched_dir, kind="matched_photo", set_employee_id=True,
        )
        await _store_file(db, session_id=session_id, kind="result_xlsx", file_path=output_excel)
        await db.commit()
        logger.info("[%s] DB blobs stored: matched=%d", session_id, n_matched)

        await record_audit(
            db, action="match_completed", actor=username, session_id=session_id, request=request,
            details={
                "summary": summary,
                "duration_sec": round(time.time() - request_start, 2),
                "blobs": {"matched": n_matched},
            },
        )

        logger.info("[%s] google match done in %.2fs", session_id, time.time() - request_start)
        return {
            "success": True,
            "session_id": session_id,
            "summary": summary,
            "results": matching_results,
        }

    except Exception as exc:
        tb = traceback.format_exc()
        logger.exception("[%s] match-google failed", session_id)
        await _mark_session_failed(db, session_id, f"{exc!r}")
        await record_audit(
            db, action="match_failed", actor=username, session_id=session_id, request=request,
            success=False, details={"error": repr(exc), "traceback": tb[:4000]},
        )
        return JSONResponse(
            status_code=500,
            content={"success": False, "error": "Внутренняя ошибка во время сопоставления"},
        )
