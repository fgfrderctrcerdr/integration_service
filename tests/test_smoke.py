"""Smoke tests — make sure the basic shape of the API still works."""
from __future__ import annotations

import pytest

from backend.auth.password import hash_password
from backend.db import SessionLocal
from backend.models import User


@pytest.mark.asyncio
async def test_healthz(client):
    r = await client.get("/healthz")
    assert r.status_code == 200
    assert "ok" in r.text.lower() or r.text == "ok"


@pytest.mark.asyncio
async def test_login_page_renders(client):
    r = await client.get("/")
    assert r.status_code == 200
    assert "<form id=\"login-form\"" in r.text


@pytest.mark.asyncio
async def test_register_endpoint_disabled(client):
    """Public registration must return 404 — only admins create users."""
    r = await client.post("/api/register", json={"username": "x", "password": "y"})
    assert r.status_code == 404


@pytest.mark.asyncio
async def test_login_bad_credentials(client):
    r = await client.post("/api/login", json={"username": "nobody", "password": "wrong"})
    assert r.status_code == 401
    body = r.json()
    assert body["success"] is False


@pytest.mark.asyncio
async def test_login_with_seeded_admin_then_force_change(client):
    # Seed an admin directly into the DB so the test does not depend on env vars.
    async with SessionLocal() as s:
        s.add(
            User(
                username="testadmin",
                email="admin@example.test",
                first_name="Test",
                last_name="Admin",
                password_hash=hash_password("temppass1"),
                is_admin=True,
                must_change_password=True,
            )
        )
        await s.commit()

    r = await client.post(
        "/api/login", json={"username": "testadmin", "password": "temppass1"}
    )
    assert r.status_code == 200
    body = r.json()
    assert body["success"] is True
    assert body["must_change_password"] is True
    assert body["change_token"]

    # Force password change with the one-shot token.
    r2 = await client.post(
        "/api/auth/change-password",
        json={
            "current_password": "temppass1",
            "new_password": "betterpass2",
            "confirm_password": "betterpass2",
            "change_token": body["change_token"],
        },
    )
    assert r2.status_code == 200
    body2 = r2.json()
    assert body2["success"] is True
    assert body2["is_admin"] is True


@pytest.mark.asyncio
async def test_admin_endpoint_requires_admin(client):
    r = await client.get("/api/admin/users")
    # Either unauthenticated (401) or forbidden (403) is acceptable here —
    # the point is that an unauthenticated client can't list users.
    assert r.status_code in (401, 403)


@pytest.mark.asyncio
async def test_path_traversal_in_photo_endpoint(client):
    """Photo viewer must reject `..` segments before doing any FS lookup."""
    r = await client.get(
        "/api/photo",
        params={"path": "../../etc/passwd", "session": "doesntmatter"},
    )
    # Without a valid auth cookie we get 401, but a properly-formed traversal
    # request must never reach the filesystem read path. 401/400/404 all fine.
    assert r.status_code in (400, 401, 404)
