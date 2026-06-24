"""
Logging configuration.

Sets up a single root handler that writes to stdout in a Railway-friendly
format. Every module should grab its logger via `logging.getLogger(__name__)`
and use it instead of `print()`.

Levels are controlled by the `LOG_LEVEL` env var (default INFO). Set to DEBUG
locally when you need stack traces for everything.
"""
from __future__ import annotations

import logging
import sys

from backend.settings import settings
from backend.utils.correlation import correlation_id_var


class _CorrelationFilter(logging.Filter):
    """Inject a request-scoped correlation id into every log record."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.correlation_id = correlation_id_var.get() or "-"
        return True


def setup_logging() -> None:
    level = settings.log_level.upper()
    fmt = "%(asctime)s | %(levelname)-7s | %(correlation_id)s | %(name)s | %(message)s"
    datefmt = "%Y-%m-%d %H:%M:%S"

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(logging.Formatter(fmt=fmt, datefmt=datefmt))
    handler.addFilter(_CorrelationFilter())

    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(level)

    for noisy in ("uvicorn.access", "asyncio", "openpyxl", "PIL"):
        logging.getLogger(noisy).setLevel(logging.WARNING)

    logging.getLogger("backend").setLevel(level)
