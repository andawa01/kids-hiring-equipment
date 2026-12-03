from fastapi import APIRouter, Depends, Query
from sqlalchemy import select

from app.api.deps import DbDep
from app.api.pagination import PageDep, PageParams, paginate
from app.core.security import get_current_admin
from app.models.system import AuditLog
from app.schemas.common import Page
from app.schemas.misc import AuditOut

admin_router = APIRouter(prefix="/admin", tags=["admin: audit"], dependencies=[Depends(get_current_admin)])


@admin_router.get("/audit-log", response_model=Page[AuditOut], summary="Who changed what, and when")
def audit_log(
    db: DbDep,
    page: PageParams = PageDep,
    actor: str | None = None,
    entity: str | None = None,
    action: str | None = None,
    entity_id: str | None = Query(None, max_length=64),
):
    stmt = select(AuditLog).order_by(AuditLog.id.desc())
    for col, val in (
        (AuditLog.actor, actor),
        (AuditLog.entity, entity),
        (AuditLog.action, action),
        (AuditLog.entity_id, entity_id),
    ):
        if val:
            stmt = stmt.where(col == val)
    return paginate(db, stmt, page)
