"""One middleware for the cross-cutting concerns: request id, access log, security headers, body limit,
HTTPS redirect, ETag caching of the public catalogue, and a deprecation notice for the old /api prefix."""

import hashlib
import logging
import re
import time
import uuid

from fastapi import Request
from fastapi.responses import JSONResponse, RedirectResponse, Response
from starlette.middleware.base import BaseHTTPMiddleware

from app.core.config import settings
from app.core.logging import client_ip_var, request_id_var
from app.core.net import client_ip, request_scheme

log = logging.getLogger("partyplay.access")
_RID = re.compile(r"^[A-Za-z0-9_\-]{8,64}$")
# public, rarely-changing GETs (PERF-2). Availability and bookings are live data and are never cached.
_CACHEABLE = re.compile(
    r"^/api(?:/v1)?/(?:equipment(?:/categories|/\d+)?|packages(?:/\d+)?|offers|transport|settings|closed-dates)/?$"
)
_NO_STORE = re.compile(r"^/api(?:/v1)?/(?:admin|auth|bookings|payments)")
_DOCS = ("/docs", "/redoc", "/openapi.json")


def json_error(status: int, code: str, detail: str, request_id: str, headers: dict | None = None) -> JSONResponse:
    return JSONResponse(status_code=status, content={"detail": detail, "code": code, "request_id": request_id}, headers=headers)  # noqa: E501


class AppMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        t0 = time.perf_counter()
        rid = request.headers.get("x-request-id", "")
        rid = rid if _RID.match(rid) else uuid.uuid4().hex
        request_id_var.set(rid)
        ip = client_ip(request)
        client_ip_var.set(ip)
        path = request.url.path

        if settings.https_required and request_scheme(request) != "https" and not path.startswith("/health"):
            return RedirectResponse(str(request.url.replace(scheme="https")), status_code=308)

        response: Response
        length = request.headers.get("content-length", "")
        if length.isdigit() and int(length) > settings.max_body_bytes:  # SEC-10
            response = json_error(413, "payload_too_large", "Request body is too large.", rid)
        else:
            try:
                response = await call_next(request)
            except Exception:
                log.exception("unhandled error")
                response = json_error(
                    500, "internal_error", "Something went wrong on our side. Quote this request id to support.", rid
                )

        # ---- ETag + caching for the public catalogue
        if request.method == "GET" and response.status_code == 200 and _CACHEABLE.match(path):
            body = b"".join([chunk async for chunk in response.body_iterator])  # type: ignore[attr-defined]
            etag = '"' + hashlib.sha1(body, usedforsecurity=False).hexdigest()[:24] + '"'
            headers = {k: v for k, v in response.headers.items() if k.lower() != "content-length"}
            headers.update({"ETag": etag, "Cache-Control": "public, max-age=30, must-revalidate"})
            if request.headers.get("if-none-match") == etag:
                response = Response(status_code=304, headers={"ETag": etag, "Cache-Control": headers["Cache-Control"]})
            else:
                response = Response(content=body, status_code=200, headers=headers, media_type=response.media_type)

        h = response.headers
        h["X-Request-ID"] = rid
        h["X-Content-Type-Options"] = "nosniff"
        h["X-Frame-Options"] = "DENY"
        h["Referrer-Policy"] = "no-referrer"
        h["Permissions-Policy"] = "geolocation=(), camera=(), microphone=()"
        if not path.startswith(_DOCS):
            h["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'"
        if settings.secure_cookies or request_scheme(request) == "https":
            h["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        if _NO_STORE.match(path) and "cache-control" not in h:
            h["Cache-Control"] = "no-store"
        if path.startswith("/api/") and not path.startswith(settings.api_prefix + "/"):
            h["Deprecation"] = "true"
            h["Link"] = f'<{settings.api_prefix}{path[4:]}>; rel="successor-version"'

        if not path.startswith("/health"):
            log.info(
                "request",
                extra={
                    "method": request.method,
                    "path": path,
                    "status": response.status_code,
                    "duration_ms": round((time.perf_counter() - t0) * 1000, 1),
                    "ip": ip,
                },
            )
        return response
