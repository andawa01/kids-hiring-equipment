from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import select

from app.api.deps import AdminDep, DbDep, created
from app.api.pagination import PageDep, PageParams, paginate
from app.core.errors import Conflict, DomainError, NotFound
from app.core.security import get_current_admin
from app.models.booking import BookingItem
from app.models.catalog import AgeCategory, Equipment, Package, PackageItem
from app.schemas.catalog import PackageAvailability, PackageCreate, PackageItemIn, PackageOut, PackageUpdate
from app.schemas.common import Page
from app.services import audit
from app.services.availability import calendar_for_package, resolve_window

router = APIRouter(prefix="/packages", tags=["packages"])
admin_router = APIRouter(prefix="/admin/packages", tags=["admin: packages"], dependencies=[Depends(get_current_admin)])

SORTS = {
    "default": (Package.sort_order.asc(), Package.age_category.asc(), Package.price.asc()),
    "category": (Package.age_category.asc(), Package.price.asc()),
    "price_asc": (Package.price.asc(),),
    "price_desc": (Package.price.desc(),),
    "name": (Package.name.asc(),),
}
Sort = Literal["default", "category", "price_asc", "price_desc", "name"]


def _build_items(db, items: list[PackageItemIn]) -> list[PackageItem]:
    merged: dict[int, int] = {}
    for it in items:
        merged[it.equipment_id] = merged.get(it.equipment_id, 0) + it.quantity
    problems = []
    for eid, qty in merged.items():  # BOOK-16: a package must be possible to book
        eq = db.get(Equipment, eid)
        if eq is None:
            problems.append(f"equipment #{eid} does not exist")
        elif qty > eq.total_units:
            problems.append(f"'{eq.name}': package needs {qty} but only {eq.total_units} exist")
    if problems:
        raise DomainError("Package cannot be saved: " + "; ".join(problems), 422, "invalid_package")
    return [PackageItem(equipment_id=eid, quantity=qty) for eid, qty in merged.items()]


def _filters(stmt, q, age_category):
    if q:
        stmt = stmt.where(Package.name.ilike(f"%{q.strip()}%") | Package.description.ilike(f"%{q.strip()}%"))
    if age_category:
        stmt = stmt.where(Package.age_category == age_category)
    return stmt


@router.get("", response_model=Page[PackageOut], summary="Packages, optionally for one age group")
def list_packages(
    db: DbDep,
    page: PageParams = PageDep,
    age_category: AgeCategory | None = None,
    q: str | None = Query(None, max_length=100),
    sort: Sort = "default",
):
    stmt = _filters(select(Package).where(Package.is_active.is_(True)), q, age_category)
    return paginate(db, stmt.order_by(*SORTS[sort]), page)


@router.get(
    "/{package_id}/availability",
    response_model=PackageAvailability,
    summary="Day-by-day availability for a whole package (limited by its scarcest item)",
)
def package_availability(
    package_id: int, db: DbDep, start: date | None = None, end: date | None = None
):
    """`available_units` is how many complete copies of the package can be booked that day.
    Dates are inclusive; ask for up to `AVAILABILITY_MAX_DAYS` days (366 by default)."""
    pkg = db.get(Package, package_id)
    if pkg is None or not pkg.is_active:
        raise NotFound("Package not found.")
    start, end = resolve_window(start, end)
    days = calendar_for_package(db, pkg, start, end)
    return {
        "package_id": package_id,
        "days": days,
        "min_available": min(day["available_units"] for day in days),
    }


@router.get("/{package_id}", response_model=PackageOut)
def get_package(package_id: int, db: DbDep):
    pkg = db.get(Package, package_id)
    if pkg is None or not pkg.is_active:
        raise NotFound("Package not found.")
    return pkg


@admin_router.get("", response_model=Page[PackageOut])
def admin_list(
    db: DbDep,
    page: PageParams = PageDep,
    age_category: AgeCategory | None = None,
    q: str | None = Query(None, max_length=100),
    active: bool | None = None,
    sort: Sort = "default",
):
    stmt = _filters(select(Package), q, age_category)
    if active is not None:
        stmt = stmt.where(Package.is_active.is_(active))
    return paginate(db, stmt.order_by(*SORTS[sort]), page)


@admin_router.get("/{package_id}", response_model=PackageOut)
def admin_get(package_id: int, db: DbDep):
    pkg = db.get(Package, package_id)
    if pkg is None:
        raise NotFound("Package not found.")
    return pkg


@admin_router.post("", response_model=PackageOut, status_code=201)
def create(data: PackageCreate, response: Response, admin: AdminDep, db: DbDep):
    pkg = Package(**data.model_dump(exclude={"items"}))
    pkg.items = _build_items(db, data.items)
    db.add(pkg)
    db.flush()
    audit.add(
        db, admin, "create", "package", pkg.id,
        after={**audit.snap(pkg), "items": [i.model_dump() for i in data.items]}
    )
    db.commit()
    created(response, f"/admin/packages/{pkg.id}")
    return pkg


@admin_router.put("/{package_id}", response_model=PackageOut, include_in_schema=False)
@admin_router.patch("/{package_id}", response_model=PackageOut, summary="Edit a package (send only what changes)")
def update(package_id: int, data: PackageUpdate, admin: AdminDep, db: DbDep):
    pkg = db.get(Package, package_id)
    if pkg is None:
        raise NotFound("Package not found.")
    before = {**audit.snap(pkg), "items": [{"equipment_id": i.equipment_id, "quantity": i.quantity} for i in pkg.items]}
    changes = data.model_dump(exclude_unset=True)
    items = changes.pop("items", None)
    for key, value in changes.items():
        setattr(pkg, key, value)
    if items is not None:
        assert data.items is not None
        new_items = _build_items(db, data.items)
        pkg.items.clear()
        db.flush()  # remove old rows first so the unique (package, equipment) rule is never hit
        pkg.items = new_items  # existing bookings keep their own saved copy
    db.flush()
    db.refresh(pkg)
    audit.add(
        db,
        admin,
        "update",
        "package",
        pkg.id,
        before=before,
        after={**audit.snap(pkg), "items": [{"equipment_id": i.equipment_id, "quantity": i.quantity} for i in pkg.items]
        },
    )
    db.commit()
    return pkg


@admin_router.delete("/{package_id}", status_code=204)
def delete(package_id: int, admin: AdminDep, db: DbDep):
    pkg = db.get(Package, package_id)
    if pkg is None:
        raise NotFound("Package not found.")
    if db.execute(select(BookingItem.id).where(BookingItem.package_id == package_id).limit(1)).first():
        raise Conflict("This package is part of past bookings. Switch it to inactive instead.", "in_use")
    audit.add(db, admin, "delete", "package", pkg.id, before=audit.snap(pkg))
    db.delete(pkg)
    db.commit()
