"""
Per-request correlation id.

A short hex token attached to each incoming request so all log lines from
the same request share an id. Reads `X-Request-Id` from the client if
present, otherwise generates a new one. The id is also echoed back in the
response so clients can quote it in bug reports.
"""
from __future__ import annotations

from contextvars import ContextVar
from typing import Optional
from uuid import uuid4

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

correlation_id_var: ContextVar[Optional[str]] = ContextVar("correlation_id", default=None)


class CorrelationIdMiddleware(BaseHTTPMiddleware):
    HEADER = "X-Request-Id"

    async def dispatch(self, request: Request, call_next):
        cid = request.headers.get(self.HEADER) or uuid4().hex[:12]
        token = correlation_id_var.set(cid)
        try:
            response: Response = await call_next(request)
        finally:
            correlation_id_var.reset(token)
        response.headers[self.HEADER] = cid
        return response


def current_correlation_id() -> Optional[str]:
    return correlation_id_var.get()
