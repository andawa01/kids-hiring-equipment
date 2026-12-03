import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.router import api_router
from app.core.config import assert_safe_to_start, settings
from app.core.database import engine
from app.core.errors import DomainError
from app.core.logging import request_id_var, setup_logging
from app.core.middleware import AppMiddleware
from app.schemas.misc import HealthOut
from app.tasks.scheduler import run_forever

VERSION = "2.0.0"
setup_logging(settings.log_level, settings.log_json)
log = logging.getLogger("partyplay")

if settings.sentry_dsn:  # OPS-7: optional error tracking
    try:
        import sentry_sdk

        sentry_sdk.init(dsn=settings.sentry_dsn, environment=settings.environment, release=VERSION, traces_sample_rate=0.0)  # noqa: E501
    except ImportError:
        log.warning("SENTRY_DSN is set but sentry-sdk is not installed")

TAGS = [
    {
        "name": "bookings",
        "description": "Customer booking requests. Guests identify themselves with booking reference + phone number.",
    },
    {"name": "equipment", "description": "The public catalogue and day-by-day availability."},
    {"name": "packages", "description": "Birthday/event packages by age group."},
    {"name": "offers", "description": "Promotions that are running today."},
    {"name": "transport", "description": "Drivers and boda contacts (tap-to-call)."},
    {"name": "settings", "description": "Public business settings and closed dates."},
    {"name": "auth", "description": "Admin sign-in (bearer token or secure cookie), password reset and two-factor."},
    {"name": "payments", "description": "M-Pesa callback (called by Safaricom)."},
    {"name": "admin: bookings", "description": "Approve / reject / cancel, record payments, calendar and dashboard."},
    {"name": "admin: team", "description": "Admin accounts (owner only)."},
    {"name": "system", "description": "Liveness and readiness probes."},
]


@asynccontextmanager
async def lifespan(app: FastAPI):
    for warning in assert_safe_to_start():
        log.warning("config: %s", warning)
    task = asyncio.create_task(run_forever()) if settings.run_scheduler else None
    yield
    if task:
        task.cancel()


app = FastAPI(
    title=settings.app_name,
    version=VERSION,
    lifespan=lifespan,
    openapi_tags=TAGS,
    description=(
        "Backend for the PartyPlay equipment-hire website. Bookings can never overlap beyond the stock you own. "
        f"Base URL: `{settings.api_prefix}`. Errors always look like `{{detail, code, request_id}}`."
    ),
    docs_url="/docs" if settings.show_docs else None,
    redoc_url="/redoc" if settings.show_docs else None,
    openapi_url="/openapi.json" if settings.show_docs else None,
)

app.add_middleware(AppMiddleware)
app.add_middleware(  # added last = outermost, so CORS headers reach every response
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-CSRF-Token", "Idempotency-Key", "X-Request-ID"],
    expose_headers=["X-Request-ID", "Retry-After", "ETag", "Location", "Idempotent-Replay", "Deprecation"],
    max_age=600,
)


# ---------------------------------------------------------------- one error shape for everything (API-9)
def _body(code: str, detail: str, **extra) -> dict:
    return {"detail": detail, "code": code, "request_id": request_id_var.get(), **extra}


@app.exception_handler(DomainError)
async def domain_error(request: Request, exc: DomainError):
    return JSONResponse(status_code=exc.status_code, content=_body(exc.code, exc.message, **exc.extra), headers=exc.headers)  # noqa: E501


@app.exception_handler(StarletteHTTPException)
async def http_error(request: Request, exc: StarletteHTTPException):
    codes = {401: "unauthorized", 403: "forbidden", 404: "not_found", 405: "method_not_allowed", 429: "rate_limited"}
    return JSONResponse(
        status_code=exc.status_code,
        content=_body(codes.get(exc.status_code, "http_error"), str(exc.detail)),
        headers=getattr(exc, "headers", None),
    )


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError):
    errors = [
        {
            "field": ".".join(str(p) for p in e["loc"][1:]) or str(e["loc"][0]),
            "message": str(e["msg"]).replace("Value error, ", ""),
        }
        for e in exc.errors()
    ]
    summary = "; ".join(f"{e['field']}: {e['message']}" for e in errors[:5])
    return JSONResponse(status_code=422, content=_body("validation_error", f"Invalid request: {summary}", errors=errors))  # noqa: E501


@app.exception_handler(Exception)
async def unhandled(request: Request, exc: Exception):
    log.exception("unhandled error")
    return JSONResponse(
        status_code=500, content=_body("internal_error", "Something went wrong on our side. Quote the request id to support.")  # noqa: E501
    )


# ---------------------------------------------------------------- routes
app.include_router(api_router, prefix=settings.api_prefix)
if settings.enable_legacy_prefix:  # API-15: old /api/* keeps working, flagged Deprecated
    app.include_router(api_router, prefix="/api", include_in_schema=False)


@app.get("/health", response_model=HealthOut, tags=["system"], summary="Liveness: is the process up?")
def health():
    return HealthOut(status="ok", version=VERSION)


@app.get("/health/ready", response_model=HealthOut, tags=["system"], summary="Readiness: can it reach the database?")
def ready():
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception:
        log.exception("readiness check failed")
        return JSONResponse(status_code=503, content={"status": "unavailable", "database": "down", "version": VERSION})
    return HealthOut(status="ok", database="up", version=VERSION)
