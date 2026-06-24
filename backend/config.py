"""
Path constants — kept as a thin compatibility layer over backend.settings.

New code should import from `backend.settings` directly.
"""
from __future__ import annotations

from backend.settings import settings

BASE_DIR = settings.base_dir
STORAGE_DIR = settings.storage_dir
USERS_DIR = settings.users_dir
LOG_DIR = BASE_DIR / "backend" / "logs"
GOOGLE_SERVICE_ACCOUNT_FILE = settings.google_service_account_file

LOG_DIR.mkdir(exist_ok=True, parents=True)
