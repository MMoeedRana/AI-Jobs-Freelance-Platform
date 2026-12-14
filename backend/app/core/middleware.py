"""Request-ID, security headers and CSRF (double-submit cookie) middleware."""

from __future__ import annotations

import logging
import time
import uuid

from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

from app.core.security import CSRF_COOKIE, CSRF_HEADER, constant_time_equals

logger = logging.getLogger("nuvra.http")

SAFE_METHODS = {"GET", "HEAD", "OPTIONS", "TRACE"}


class RequestContextMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        incoming = request.headers.get("X-Request-ID", "")
        request_id = incoming if 8 <= len(incoming) <= 64 else uuid.uuid4().hex
        request.state.request_id = request_id
        started = time.perf_counter()
        response = await call_next(request)
        elapsed_ms = (time.perf_counter() - started) * 1000
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Cache-Control"] = response.headers.get("Cache-Control", "no-store")
        logger.info(
            "request",
            extra={
                "request_id": request_id,
                "method": request.method,
                "path": request.url.path,
                "status": response.status_code,
                "ms": round(elapsed_ms, 1),
            },
        )
        return response


class CSRFMiddleware(BaseHTTPMiddleware):
    """Double-submit cookie protection for cookie-authenticated, state-changing requests.

    The client first calls ``GET /api/v1/auth/csrf`` (the web app does it automatically)
    which sets a readable ``nv_csrf`` cookie; every unsafe request must echo it in the
    ``X-CSRF-Token`` header. Cross-site attackers can trigger requests but cannot read
    the cookie, so they cannot forge the header.
    """

    def __init__(self, app, prefix: str, exempt_paths: set[str] | None = None) -> None:
        super().__init__(app)
        self.prefix = prefix
        self.exempt_paths = exempt_paths or set()

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        path = request.url.path
        if (
            request.method not in SAFE_METHODS
            and path.startswith(self.prefix)
            and path not in self.exempt_paths
        ):
            cookie = request.cookies.get(CSRF_COOKIE, "")
            header = request.headers.get(CSRF_HEADER, "")
            if not cookie or not header or not constant_time_equals(cookie, header):
                request_id = getattr(request.state, "request_id", None)
                return JSONResponse(
                    {
                        "error": {
                            "code": "csrf_failed",
                            "message": "Security token missing or invalid. Refresh and retry.",
                            "request_id": request_id,
                            "details": None,
                        }
                    },
                    status_code=403,
                )
        return await call_next(request)
