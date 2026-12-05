from fastapi import APIRouter, Depends, Response
from sqlalchemy import select

from app.api.deps import AdminDep, DbDep, created
from app.api.pagination import PageDep, PageParams, paginate
from app.core.errors import NotFound
from app.core.security import get_current_admin
from app.models.misc import TransportKind, TransportProvider
from app.schemas.common import Page
from app.schemas.misc import TransportCreate, TransportOut, TransportUpdate
from app.services import audit

router = APIRouter(prefix="/transport", tags=["transport"])
admin_router = APIRouter(
    prefix="/admin/transport", tags=["admin: transport"], dependencies=[Depends(get_current_admin)]
)


@router.get("", response_model=Page[TransportOut], summary="Drivers and boda contacts with tap-to-call links")
def list_providers(db: DbDep, page: PageParams = PageDep, kind: TransportKind | None = None):
    stmt = select(TransportProvider).where(TransportProvider.is_active.is_(True))
    if kind:
        stmt = stmt.where(TransportProvider.kind == kind)
    return paginate(
        db, stmt.order_by(TransportProvider.sort_order, TransportProvider.kind, TransportProvider.name), page
    )


@admin_router.get("", response_model=Page[TransportOut])
def admin_list(db: DbDep, page: PageParams = PageDep, kind: TransportKind | None = None, active: bool | None = None):
    stmt = select(TransportProvider)
    if kind:
        stmt = stmt.where(TransportProvider.kind == kind)
    if active is not None:
        stmt = stmt.where(TransportProvider.is_active.is_(active))
    return paginate(db, stmt.order_by(TransportProvider.sort_order, TransportProvider.name), page)


@admin_router.get("/{provider_id}", response_model=TransportOut)
def admin_get(provider_id: int, db: DbDep):
    provider = db.get(TransportProvider, provider_id)
    if provider is None:
        raise NotFound("Transport contact not found.")
    return provider


@admin_router.post("", response_model=TransportOut, status_code=201)
def create(data: TransportCreate, response: Response, admin: AdminDep, db: DbDep):
    provider = TransportProvider(**data.model_dump())
    db.add(provider)
    db.flush()
    audit.add(db, admin, "create", "transport", provider.id, after=audit.snap(provider))
    db.commit()
    created(response, f"/admin/transport/{provider.id}")
    return provider


@admin_router.put("/{provider_id}", response_model=TransportOut, include_in_schema=False)
@admin_router.patch("/{provider_id}", response_model=TransportOut)
def update(provider_id: int, data: TransportUpdate, admin: AdminDep, db: DbDep):
    provider = db.get(TransportProvider, provider_id)
    if provider is None:
        raise NotFound("Transport contact not found.")
    before = audit.snap(provider)
    for key, value in data.model_dump(exclude_unset=True).items():
        setattr(provider, key, value)
    audit.add(db, admin, "update", "transport", provider.id, before=before, after=audit.snap(provider))
    db.commit()
    return provider


@admin_router.delete("/{provider_id}", status_code=204)
def delete(provider_id: int, admin: AdminDep, db: DbDep):
    provider = db.get(TransportProvider, provider_id)
    if provider is None:
        raise NotFound("Transport contact not found.")
    audit.add(db, admin, "delete", "transport", provider.id, before=audit.snap(provider))
    db.delete(provider)
    db.commit()
