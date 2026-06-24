"""Sentry initialisation. Skipped silently when SENTRY_DSN is not set."""
from __future__ import annotations

import logging

from backend.settings import settings

logger = logging.getLogger(__name__)


def init_sentry() -> bool:
    """Initialise Sentry if DSN is configured. Returns True when enabled."""
    if not settings.sentry_dsn:
        return False
    try:
        import sentry_sdk
        from sentry_sdk.integrations.fastapi import FastApiIntegration
        from sentry_sdk.integrations.starlette import StarletteIntegration
        from sentry_sdk.integrations.logging import LoggingIntegration
    except ImportError:
        logger.warning("SENTRY_DSN set but sentry-sdk is not installed")
        return False

    env_label = settings.sentry_environment or settings.env

    sentry_sdk.init(
        dsn=settings.sentry_dsn,
        environment=env_label,
        traces_sample_rate=settings.sentry_traces_sample_rate,
        send_default_pii=False,
        integrations=[
            StarletteIntegration(),
            FastApiIntegration(),
            LoggingIntegration(level=logging.INFO, event_level=logging.ERROR),
        ],
    )
    logger.info("Sentry initialised (env=%s)", env_label)
    return True
