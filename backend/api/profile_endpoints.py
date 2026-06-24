"""
Profile API. All endpoints require JWT auth and verify ownership.

User identity, names and avatar pointer live in PostgreSQL. The avatar binary
itself stays on disk under storage/users/{username}/photos_avatar — the
filesystem is fine for blobs, but the DB is the source of truth for the
"current avatar".

Note: password rotation lives in /api/auth/change-password.
"""
from __future__ import annotations

import os
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, File, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.config import STORAGE_DIR, USERS_DIR
from backend.db import get_session
from backend.models import User
from backend.utils.auth_middleware import get_current_user
from backend.utils.security import (
    normalize_image_to_jpeg,
    random_filename,
    safe_join,
)

router = APIRouter(prefix="/api/profile", tags=["profile"])

DEFAULT_AVATAR = Path("frontend/static/images/default-avatar.svg")
MAX_AVATAR_BYTES = 5 * 1024 * 1024
MIN_PASSWORD_LEN = int(os.getenv("MIN_PASSWORD_LEN", "8"))


def _photos_dir(username: str) -> Path:
    return USERS_DIR / username / "photos_avatar"


def _forbidden() -> JSONResponse:
    return JSONResponse(status_code=403, content={"success": False, "error": "Доступ запрещён"})


def _bad_request(msg: str) -> JSONResponse:
    return JSONResponse(status_code=400, content={"success": False, "error": msg})


async def _load_user(session: AsyncSession, username: str) -> User | None:
    result = await session.execute(select(User).where(User.username == username))
    return result.scalar_one_or_none()


def _avatar_path(user: User) -> Path | None:
    if not user.photo_path:
        return None
    try:
        path = safe_join(STORAGE_DIR, user.photo_path)
    except ValueError:
        return None
    return path if path.exists() else None


@router.get("/{username}")
async def get_profile(
    username: str,
    current_user: str = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    if username != current_user:
        return _forbidden()
    user = await _load_user(session, username)
    if user is None:
        return JSONResponse(status_code=404, content={"success": False, "error": "Профиль не найден"})

    has_avatar = _avatar_path(user) is not None
    return JSONResponse(
        content={
            "success": True,
            "profile": {
                "username": user.username,
                "first_name": user.first_name,
                "last_name": user.last_name,
                "email": user.email,
                "is_admin": user.is_admin,
                "must_change_password": user.must_change_password,
                "has_avatar": has_avatar,
                "avatar_url": f"/api/profile/{user.username}/avatar" if has_avatar else None,
            },
        }
    )


@router.put("/{username}")
async def update_profile(
    username: str,
    request: Request,
    current_user: str = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    if username != current_user:
        return _forbidden()

    try:
        data = await request.json()
    except Exception:
        return _bad_request("Ошибка обработки запроса")

    first_name = (data.get("first_name") or "").strip()
    last_name = (data.get("last_name") or "").strip()
    if not first_name or not last_name:
        return _bad_request("Имя и фамилия обязательны")
    if len(first_name) > 64 or len(last_name) > 64:
        return _bad_request("Имя/фамилия слишком длинные")

    user = await _load_user(session, username)
    if user is None:
        return JSONResponse(status_code=404, content={"success": False, "error": "Профиль не найден"})

    user.first_name = first_name
    user.last_name = last_name
    await session.commit()
    return JSONResponse(content={"success": True, "message": "Профиль успешно обновлён"})


@router.post("/{username}/photo")
async def upload_photo(
    username: str,
    photo: UploadFile = File(...),
    current_user: str = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    if username != current_user:
        return _forbidden()

    user = await _load_user(session, username)
    if user is None:
        return JSONResponse(status_code=404, content={"success": False, "error": "Профиль не найден"})

    content = await photo.read()
    if len(content) > MAX_AVATAR_BYTES:
        return _bad_request("Размер файла не должен превышать 5MB")

    # Accept anything Pillow can decode (JPG, PNG, WEBP, HEIC...) and store as
    # a normalised JPEG. No EXIF leaves the server.
    try:
        jpeg_bytes, _ = normalize_image_to_jpeg(content, max_dimension=512, quality=90)
    except ValueError:
        return _bad_request("Не удалось обработать изображение. Поддерживаются JPG/PNG/HEIC/WEBP.")

    folder = _photos_dir(username)
    folder.mkdir(parents=True, exist_ok=True)
    avatar_path = folder / random_filename(".jpg")
    with open(avatar_path, "wb") as f:
        f.write(jpeg_bytes)

    user.photo_path = avatar_path.relative_to(STORAGE_DIR).as_posix()
    await session.commit()

    return JSONResponse(
        content={
            "success": True,
            "message": "Фото успешно загружено",
            "avatar_url": f"/api/profile/{username}/avatar",
        }
    )


@router.delete("/{username}/photo")
async def delete_photo(
    username: str,
    current_user: str = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    if username != current_user:
        return _forbidden()
    user = await _load_user(session, username)
    if user is None or not user.photo_path:
        return JSONResponse(status_code=404, content={"success": False, "error": "Фото не найдено"})

    user.photo_path = None
    await session.commit()
    return JSONResponse(content={"success": True, "message": "Фото успешно удалено"})


@router.get("/{username}/avatar")
async def get_avatar(
    username: str,
    current_user: str = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    if username != current_user:
        return _forbidden()
    user = await _load_user(session, username)
    if user is None:
        return JSONResponse(status_code=404, content={"success": False, "error": "Профиль не найден"})

    avatar = _avatar_path(user)
    if avatar is not None:
        # All avatars are stored as JPEG since the upload path now normalises.
        media_type = "image/jpeg"
        return FileResponse(
            path=avatar,
            media_type=media_type,
            headers={"Cache-Control": "no-cache"},
        )

    if DEFAULT_AVATAR.exists():
        return FileResponse(
            path=DEFAULT_AVATAR,
            media_type="image/svg+xml",
            headers={"Cache-Control": "no-cache"},
        )

    return JSONResponse(status_code=404, content={"error": "Avatar not found"})
