"""Single shared SlowAPI Limiter — imported by both main.py and auth_api.py."""
from __future__ import annotations

from slowapi import Limiter
from slowapi.util import get_remote_address

limiter = Limiter(key_func=get_remote_address)
