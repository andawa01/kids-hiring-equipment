from fastapi import Request

from app.core.config import settings


def client_ip(request: Request) -> str:
    """Real client address. X-Forwarded-For is trusted ONLY when TRUST_PROXY_HEADERS=true (behind a proxy you control)."""  # noqa: E501
    if settings.trust_proxy_headers:
        fwd = request.headers.get("x-forwarded-for")
        if fwd:
            return fwd.split(",")[0].strip()[:64]
    return (request.client.host if request.client else "-")[:64]


def request_scheme(request: Request) -> str:
    if settings.trust_proxy_headers:
        return request.headers.get("x-forwarded-proto", request.url.scheme).split(",")[0].strip()
    return request.url.scheme
