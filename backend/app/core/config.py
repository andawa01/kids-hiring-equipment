from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parents[2]  # .../backend  (OPS-1: .env found no matter where you run from)
DEFAULT_SECRET = "dev-only-change-me"  # noqa: S105 (a marker value the production check refuses, not a real secret)
DEFAULT_ADMIN_PASSWORD = "ChangeMe123!"  # noqa: S105 (same: refused in production)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=str(BASE_DIR / ".env"), extra="ignore")

    # ---- mode -----------------------------------------------------------
    environment: Literal["dev", "test", "prod"] = "dev"
    app_name: str = "PartyPlay API"
    api_prefix: str = "/api/v1"
    enable_legacy_prefix: bool = True  # keep /api/* working (marked deprecated) while clients move to /api/v1
    docs_enabled: bool | None = None  # default: on in dev/test, off in prod

    # ---- database -------------------------------------------------------
    database_url: str = "postgresql+psycopg://partyplay:partyplay@localhost:5432/partyplay"
    db_pool_size: int = 10
    db_max_overflow: int = 10
    db_pool_timeout: int = 30
    db_pool_recycle: int = 1800
    statement_timeout_ms: int = 15000
    slow_query_ms: int = 500

    # ---- security -------------------------------------------------------
    secret_key: str = DEFAULT_SECRET
    access_token_minutes: int = 480
    jwt_expire_minutes: int = 480
    session_cookie_name: str = "pp_session"
    csrf_cookie_name: str = "pp_csrf"
    cookie_secure: bool | None = None  # default: True in prod
    cookie_samesite: Literal["lax", "strict", "none"] = "lax"
    cors_origins: str = "http://localhost:5173"
    trust_proxy_headers: bool = False  # set true behind Render/Railway/nginx
    enforce_https: bool | None = None  # default: True in prod
    max_body_bytes: int = 1_000_000
    frontend_url: str = "http://localhost:5173"
    login_max_failures_email: int = 5
    login_max_failures_ip: int = 20
    login_window_seconds: int = 900
    rate_limit_bookings_per_hour: int = 30  # per IP; 0 = unlimited
    rate_limit_bookings_per_phone_per_hour: int = 10  # per normalised phone; 0 = unlimited
    rate_limit_lookup_failures: int = 10  # wrong reference/phone guesses per IP AND per phone per 15 min; 0 = unlimited
    rate_limit_forgot_per_hour: int = 5

    # ---- booking rules (defaults; the owner can change most in Settings) --
    default_hold_minutes: int = 120
    max_rental_days: int = 14
    min_lead_hours: int = 0
    max_advance_days: int = 365
    availability_max_days: int = 366  # longest date range a calendar request may ask for (inclusive)
    cancel_cutoff_hours: int = 24
    tax_percent: float = 0.0
    currency: str = "KES"
    customer_retention_days: int = 730
    timezone: str = "Africa/Nairobi"

    # ---- background jobs ------------------------------------------------
    run_scheduler: bool = True  # in-process scheduler; set false when running a dedicated scheduler container
    sweep_interval_seconds: int = 60

    # ---- first admin ----------------------------------------------------
    first_admin_email: str = "owner@partyplay.co.ke"
    first_admin_password: str = DEFAULT_ADMIN_PASSWORD

    # ---- email ----------------------------------------------------------
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = "PartyPlay <no-reply@partyplay.co.ke>"
    owner_email: str = ""

    # ---- images ---------------------------------------------------------
    cloudinary_cloud_name: str = ""
    cloudinary_api_key: str = ""
    cloudinary_api_secret: str = ""

    # ---- M-Pesa (Safaricom Daraja) - optional ---------------------------
    mpesa_env: Literal["sandbox", "production"] = "sandbox"
    mpesa_consumer_key: str = ""
    mpesa_consumer_secret: str = ""
    mpesa_shortcode: str = ""
    mpesa_passkey: str = ""
    mpesa_callback_base_url: str = ""  # public https URL of this API, e.g. https://api.partyplay.co.ke
    mpesa_callback_secret: str = ""  # random string that is part of the callback URL

    # ---- observability --------------------------------------------------
    log_json: bool = True
    log_level: str = "INFO"
    sentry_dsn: str = ""

    # ---- derived --------------------------------------------------------
    @property
    def is_prod(self) -> bool:
        return self.environment == "prod"

    @property
    def secure_cookies(self) -> bool:
        return self.is_prod if self.cookie_secure is None else self.cookie_secure

    @property
    def https_required(self) -> bool:
        return self.is_prod if self.enforce_https is None else self.enforce_https

    @property
    def show_docs(self) -> bool:
        return (not self.is_prod) if self.docs_enabled is None else self.docs_enabled

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip().rstrip("/") for o in self.cors_origins.split(",") if o.strip()]

    @property
    def mpesa_enabled(self) -> bool:
        return all(
            [
                self.mpesa_consumer_key,
                self.mpesa_consumer_secret,
                self.mpesa_shortcode,
                self.mpesa_passkey,
                self.mpesa_callback_base_url,
                self.mpesa_callback_secret,
            ]
        )

    def production_problems(self) -> list[str]:
        """Things that must NOT be true when running in production."""
        p = []
        if self.secret_key == DEFAULT_SECRET or len(self.secret_key) < 32:
            p.append("SECRET_KEY must be set to a random value of at least 32 characters")
        if self.first_admin_password == DEFAULT_ADMIN_PASSWORD:
            p.append("FIRST_ADMIN_PASSWORD still has its default value")
        if not self.secure_cookies:
            p.append("COOKIE_SECURE must be true in production")
        if "*" in self.cors_origin_list or any("localhost" in o or "127.0.0.1" in o for o in self.cors_origin_list):
            p.append("CORS_ORIGINS must list only your real website origins (no * or localhost)")
        if self.cookie_samesite == "none" and not self.secure_cookies:
            p.append("SameSite=None requires secure cookies")
        if self.database_url.startswith("sqlite"):
            p.append("DATABASE_URL must point to PostgreSQL in production")
        return p


@lru_cache
def get_settings() -> Settings:
    return Settings()


def reload_settings() -> Settings:
    """Clear the cache (handy in tests and after changing env vars)."""
    get_settings.cache_clear()
    global settings
    settings = get_settings()
    return settings


settings = get_settings()


def assert_safe_to_start() -> list[str]:
    """Prod: refuse to start with unsafe settings (SEC-1 / OPS-2). Other modes: return warnings."""
    problems = settings.production_problems()
    if settings.is_prod and problems:
        raise RuntimeError("Refusing to start in production:\n - " + "\n - ".join(problems))
    return [] if settings.is_prod else problems
