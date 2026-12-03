import re
from typing import Annotated

from fastapi import Depends, Header, Request, Response
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.errors import DomainError
from app.core.net import client_ip
from app.core.security import get_current_admin, require_owner
from app.models.admin import Admin

DbDep = Annotated[Session, Depends(get_db)]
AdminDep = Annotated[Admin, Depends(get_current_admin)]
OwnerDep = Annotated[Admin, Depends(require_owner)]

_KEY = re.compile(r"^[A-Za-z0-9_\-:.]{8,80}$")


def idempotency_key(
    idempotency_key: Annotated[
        str | None, Header(description="Optional. Send a unique value so retries never create duplicates.")
    ] = None,
) -> str | None:
    if idempotency_key is None:
        return None
    if not _KEY.match(idempotency_key):
        raise DomainError(
            "Idempotency-Key must be 8-80 chars: letters, numbers, - _ : .",
            422,
            "invalid_idempotency_key",
        )
    return idempotency_key


IdemKey = Annotated[str | None, Depends(idempotency_key)]


def ip_of(request: Request) -> str:
    return client_ip(request)


def created(response: Response, location: str) -> None:
    """201 responses tell the client where the new thing lives (API-13)."""
    response.headers["Location"] = f"{settings.api_prefix}{location}"
