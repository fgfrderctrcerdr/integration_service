"""
On startup, ensure at least one admin exists.

Reads ADMIN_USERNAME / ADMIN_PASSWORD / ADMIN_EMAIL from the environment. If
the users table is empty, creates that admin with `must_change_password=True`
so the first login is forced to rotate the password.
"""
from __future__ import annotations

import os
import sys
from datetime import datetime, timezone

from sqlalchemy import select

from backend.auth.password import hash_password
from backend.db import SessionLocal
from backend.models import User
from backend.utils.security import is_valid_username


async def ensure_initial_admin() -> None:
    username = os.getenv("ADMIN_USERNAME", "").strip()
    password = os.getenv("ADMIN_PASSWORD", "")
    email = (os.getenv("ADMIN_EMAIL") or "").strip() or None

    async with SessionLocal() as session:
        any_user = await session.scalar(select(User).limit(1))
        if any_user is not None:
            return  # Someone already there.

        if not username or not password:
            print(
                "[bootstrap] No users yet, but ADMIN_USERNAME/ADMIN_PASSWORD are not set. "
                "Set them in env to seed the first admin.",
                flush=True,
            )
            return

        if not is_valid_username(username):
            print(
                "[bootstrap] ADMIN_USERNAME is invalid (3-32 chars, [A-Za-z0-9_-]). Skipping.",
                file=sys.stderr,
                flush=True,
            )
            return
        if len(password) < 8:
            print(
                "[bootstrap] ADMIN_PASSWORD is shorter than 8 chars. Skipping.",
                file=sys.stderr,
                flush=True,
            )
            return

        admin = User(
            username=username,
            email=email,
            first_name="Admin",
            last_name="",
            password_hash=hash_password(password),
            is_admin=True,
            must_change_password=True,
            password_changed_at=datetime.now(timezone.utc),
            created_by="bootstrap",
        )
        session.add(admin)
        await session.commit()
        print(f"[bootstrap] Seeded admin user '{username}'.", flush=True)
