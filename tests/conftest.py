"""
Shared pytest fixtures.

Tests run against a fresh SQLite database in a temp file. JWT_SECRET is set so
production validation does not block startup. Sentry/HEIC are disabled.
"""
from __future__ import annotations

import os
import secrets
import tempfile
from pathlib import Path

# Configure env BEFORE importing the app.
os.environ.setdefault("ENV", "test")
os.environ.setdefault("JWT_SECRET", secrets.token_urlsafe(32))
os.environ.setdefault("LOG_LEVEL", "WARNING")

_tmp_db = Path(tempfile.gettempdir()) / "test_integrators.db"
if _tmp_db.exists():
    _tmp_db.unlink()
os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{_tmp_db.as_posix()}"

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from backend.db import ENGINE, init_db
from backend.main import app


@pytest_asyncio.fixture(scope="session", autouse=True)
async def _setup_database():
    """One DB per test session."""
    await init_db()
    yield
    await ENGINE.dispose()


@pytest_asyncio.fixture
async def client():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
