class DomainError(Exception):
    """A business-rule problem that should be shown to the caller."""

    def __init__(
        self, message: str, status_code: int = 400,
        code: str = "error", extra: dict | None = None,
        headers: dict | None = None
    ):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.code = code
        self.extra = extra or {}
        self.headers = headers or {}


class NotFound(DomainError):
    def __init__(self, message: str = "Not found"):
        super().__init__(message, 404, "not_found")


class Conflict(DomainError):
    def __init__(self, message: str, code: str = "conflict", extra: dict | None = None):
        super().__init__(message, 409, code, extra)


class Unauthorized(DomainError):
    def __init__(self, message: str = "Not authenticated", code: str = "unauthorized"):
        super().__init__(message, 401, code, headers={"WWW-Authenticate": "Bearer"})


class Forbidden(DomainError):
    def __init__(self, message: str = "You do not have permission to do this.", code: str = "forbidden"):
        super().__init__(message, 403, code)


class TooManyRequests(DomainError):
    def __init__(self, retry_after: int):
        super().__init__(
            "Too many attempts. Please try again later.",
            429,
            "rate_limited",
            {"retry_after_seconds": int(retry_after)},
            {"Retry-After": str(int(retry_after))},
        )


class AvailabilityError(DomainError):
    """Not enough free stock for the requested dates."""

    def __init__(self, shortages: list[dict]):
        super().__init__(
            "Not enough stock available for the selected dates.",
            409, "not_available", {"shortages": shortages}
        )


class AppError(DomainError):
    """Convenience exception for API responses.

    Accepts args in the friend-compatible order: (status_code, code, message, extra, headers).
    Normalizes to DomainError order: (message, status_code, code, extra, headers).
    """

    def __init__(self, status_code: int, code: str, message: str,
                 extra: dict | None = None, headers: dict | None = None):
        super().__init__(message, status_code, code, extra, headers)
