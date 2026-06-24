"""
Async SQLAlchemy setup. DATABASE_URL is taken from the environment.

- On Railway with the PostgreSQL plugin, DATABASE_URL is set automatically.
- Locally, if it's missing, we fall back to a SQLite file so dev still works.
- Both `postgres://` and `postgresql://` URLs are normalized to use asyncpg.
"""
from __future__ import annotations

import os
from contextlib import asynccontextmanager
from typing import AsyncIterator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase


def _normalize_db_url(url: str) -> str:
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    if url.startswith("postgresql://") and "+asyncpg" not in url:
        url = "postgresql+asyncpg://" + url[len("postgresql://"):]
    return url


def _resolve_database_url() -> str:
    url = os.getenv("DATABASE_URL")
    if url:
        return _normalize_db_url(url)
    # Local-dev fallback. The file lives next to backend/ so it's covered by
    # .gitignore patterns for *.db.
    return "sqlite+aiosqlite:///./local.db"


DATABASE_URL = _resolve_database_url()
ENGINE = create_async_engine(DATABASE_URL, echo=False, future=True, pool_pre_ping=True)
SessionLocal = async_sessionmaker(ENGINE, expire_on_commit=False, class_=AsyncSession)


class Base(DeclarativeBase):
    """Declarative base for ORM models."""


@asynccontextmanager
async def session_scope() -> AsyncIterator[AsyncSession]:
    """Convenience context manager for ad-hoc usage."""
    async with SessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


async def get_session() -> AsyncIterator[AsyncSession]:
    """FastAPI dependency."""
    async with SessionLocal() as session:
        yield session


async def init_db() -> None:
    """Create tables if they don't exist. Safe to call on every startup."""
    # Import models so they register with the metadata.
    from backend import models  # noqa: F401

    async with ENGINE.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    await _apply_runtime_migrations()


async def _apply_runtime_migrations() -> None:
    """
    Idempotent ALTER COLUMN statements that bring an older schema in line with
    the current models. SQLAlchemy `create_all` only creates missing tables —
    it can't widen an existing column. We patch a known set of columns whose
    width was tightened during early development.

    Postgres only: SQLite tolerates schema mismatches and is just for dev.
    """
    import logging
    from sqlalchemy import text

    log = logging.getLogger(__name__)
    if ENGINE.dialect.name != "postgresql":
        return

    statements = [
        # session_files
        "ALTER TABLE session_files ALTER COLUMN mime_type TYPE VARCHAR(255)",
        "ALTER TABLE session_files ALTER COLUMN employee_id TYPE TEXT",
        "ALTER TABLE session_files ALTER COLUMN filename TYPE TEXT",
        # matching_results
        "ALTER TABLE matching_results ALTER COLUMN employee_id TYPE TEXT",
        "ALTER TABLE matching_results ALTER COLUMN fio_excel TYPE TEXT",
        "ALTER TABLE matching_results ALTER COLUMN fio_system TYPE TEXT",
        "ALTER TABLE matching_results ALTER COLUMN file_photo TYPE TEXT",
        "ALTER TABLE matching_results ALTER COLUMN photo_link TYPE TEXT",
        "ALTER TABLE matching_results ALTER COLUMN action TYPE TEXT",
        # upload_settings
        "ALTER TABLE upload_settings ALTER COLUMN host TYPE TEXT",
        "ALTER TABLE upload_settings ALTER COLUMN username TYPE TEXT",
        "ALTER TABLE upload_settings ALTER COLUMN filial_id TYPE TEXT",
        "ALTER TABLE upload_settings ALTER COLUMN project_code TYPE TEXT",
        "ALTER TABLE upload_settings ALTER COLUMN upload_route TYPE TEXT",
        # audit_log
        "ALTER TABLE audit_log ALTER COLUMN user_agent TYPE TEXT",
    ]
    async with ENGINE.begin() as conn:
        for stmt in statements:
            try:
                await conn.execute(text(stmt))
            except Exception as exc:  # nosec — best-effort; relation may not exist yet
                log.debug("migration skipped (%s): %s", stmt, exc)
