"""
FastAPI app entrypoint.

Wiring order matters:
1. settings  — fail fast if production secrets are missing
2. sentry    — capture errors that happen during startup too
3. logging   — once Sentry is up so its breadcrumbs include log lines
4. routers / middleware
"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from backend.settings import settings
from backend.utils.sentry_setup import init_sentry
from backend.utils.logging_config import setup_logging

init_sentry()
setup_logging()

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware
from sqlalchemy import text
from starlette.middleware.base import BaseHTTPMiddleware

from backend.api.admin_api import router as admin_router
from backend.api.auth_api import router as auth_router
from backend.api.download_endpoints import router as download_router
from backend.api.history_api import router as history_router
from backend.api.matching_api import router as matching_router
from backend.api.md_files_api import router as md_router
from backend.api.profile_endpoints import router as profile_router
from backend.api.upload_api import router as upload_router
from backend.auth.bootstrap import ensure_initial_admin
from backend.db import ENGINE, init_db
from backend.utils.correlation import CorrelationIdMiddleware
from backend.utils.rate_limit import limiter

logger = logging.getLogger("backend.main")

IS_PRODUCTION = settings.is_production


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        response: Response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault(
            "Permissions-Policy", "geolocation=(), microphone=(), camera=()"
        )
        if IS_PRODUCTION:
            response.headers.setdefault(
                "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
            )
        response.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; "
            "script-src 'self' https://cdn.tailwindcss.com 'unsafe-inline'; "
            "style-src 'self' https://cdn.tailwindcss.com 'unsafe-inline'; "
            "img-src 'self' data: blob:; "
            "font-src 'self' data:; "
            "connect-src 'self'; "
            "frame-ancestors 'none'; "
            "base-uri 'self'",
        )
        return response


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("startup begin (env=%s)", settings.env)
    try:
        await init_db()
        logger.info("DB init complete")
    except Exception:
        logger.exception("DB init failed")
        raise
    try:
        await ensure_initial_admin()
    except Exception:
        logger.exception("admin bootstrap failed")
    logger.info("startup done")
    yield
    logger.info("shutdown")


app = FastAPI(title="Employee Photo Matching System", lifespan=lifespan)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
app.add_middleware(SlowAPIMiddleware)
app.add_middleware(SecurityHeadersMiddleware)
# Correlation id is the outermost wrapper: it must run first so every other
# middleware (and every log line emitted from them) sees the id.
app.add_middleware(CorrelationIdMiddleware)


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    logger.exception("unhandled %s %s -> %r", request.method, request.url.path, exc)
    return JSONResponse(status_code=500, content={"success": False, "error": "Internal error"})


templates = Jinja2Templates(directory="frontend/templates")
app.mount("/static", StaticFiles(directory="frontend/static"), name="static")
app.mount("/MD", StaticFiles(directory="MD"), name="md_files")

app.include_router(auth_router)
app.include_router(admin_router)
app.include_router(matching_router)
app.include_router(download_router)
app.include_router(history_router)
app.include_router(profile_router)
app.include_router(upload_router)
app.include_router(md_router)


@app.get("/healthz")
async def healthz():
    """Liveness check that also pings the DB so Railway can detect a wedge."""
    try:
        async with ENGINE.connect() as conn:
            await conn.execute(text("SELECT 1"))
        return PlainTextResponse("ok")
    except Exception as exc:
        logger.warning("healthz: DB ping failed: %r", exc)
        return PlainTextResponse("db unreachable", status_code=503)


@app.get("/")
def root(request: Request):
    return templates.TemplateResponse(request, "login.html")


@app.get("/login")
def login_page(request: Request):
    return templates.TemplateResponse(request, "login.html")


@app.get("/dashboard")
def dashboard_page(request: Request):
    return templates.TemplateResponse(request, "dashboard.html")


@app.get("/history")
def history_page(request: Request):
    return templates.TemplateResponse(request, "history.html")


@app.get("/upload")
def upload_page(request: Request):
    return templates.TemplateResponse(request, "upload.html")


@app.get("/admin")
def admin_page(request: Request):
    return templates.TemplateResponse(request, "admin.html")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        app,
        host="0.0.0.0",
        port=settings.port,
        proxy_headers=True,
        forwarded_allow_ips="*",
    )
