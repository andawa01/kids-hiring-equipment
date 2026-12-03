"""Audit trail of admin actions (DB-6)."""

import logging
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.core.logging import client_ip_var, request_id_var
from app.models.system import AuditLog

log = logging.getLogger("partyplay.audit")
_SKIP = {"password_hash", "totp_secret", "raw_callback"}


def snap(obj: Any, fields: list[str] | None = None) -> dict:
    """JSON-safe snapshot of a model (or dict) for the audit log. Secrets are never included."""
    data = obj if isinstance(obj, dict) else {c.name: getattr(obj, c.name) for c in obj.__table__.columns}
    out = {}
    for k, v in data.items():
        if k in _SKIP or (fields and k not in fields):
            continue
        out[k] = str(v) if isinstance(v, (Decimal, datetime, date)) else (v.value if hasattr(v, "value") else v)
    return out


def _row(actor, action, entity, entity_id, before, after) -> AuditLog:
    return AuditLog(
        actor=getattr(actor, "email", actor) or "system",
        action=action,
        entity=entity,
        entity_id=None if entity_id is None else str(entity_id),
        before=before,
        after=after,
        ip=client_ip_var.get(),
        request_id=request_id_var.get(),
    )


def add(db: Session, actor, action: str, entity: str, entity_id=None, before=None, after=None) -> None:
    """Adds the audit row to the caller's transaction, so it is saved (or rolled back) together with the change."""
    db.add(_row(actor, action, entity, entity_id, before, after))


def log_independent(actor, action: str, entity: str, entity_id=None, before=None, after=None) -> None:
    """Saved immediately in its own transaction (for events like failed logins)."""
    try:
        with SessionLocal() as s:
            s.add(_row(actor, action, entity, entity_id, before, after))
            s.commit()
    except Exception:  # auditing must never break a request
        log.exception("could not write audit log")
