from fastapi import APIRouter, Depends, Response
from sqlalchemy import func, select

from app.api.deps import DbDep, OwnerDep, created
from app.api.pagination import PageDep, PageParams, paginate
from app.core.errors import Conflict, DomainError, NotFound
from app.core.security import hash_password, require_owner, validate_password
from app.models.admin import Admin, AdminRole
from app.schemas.common import Page
from app.schemas.misc import AdminCreate, AdminOut, AdminUpdate
from app.services import audit

router = APIRouter(prefix="/admin/admins", tags=["admin: team"], dependencies=[Depends(require_owner)])


def _active_owners(db) -> int:
    return db.execute(
        select(func.count()).select_from(Admin).where(Admin.role == AdminRole.OWNER, Admin.is_active.is_(True))
    ).scalar_one()


@router.get("", response_model=Page[AdminOut], summary="List admin accounts (owner only)")
def list_admins(db: DbDep, page: PageParams = PageDep, q: str | None = None, active: bool | None = None):
    stmt = select(Admin).order_by(Admin.id)
    if q:
        stmt = stmt.where(Admin.email.ilike(f"%{q}%") | Admin.full_name.ilike(f"%{q}%"))
    if active is not None:
        stmt = stmt.where(Admin.is_active.is_(active))
    return paginate(db, stmt, page)


@router.get("/{admin_id}", response_model=AdminOut)
def get_admin(admin_id: int, db: DbDep):
    admin = db.get(Admin, admin_id)
    if admin is None:
        raise NotFound("Admin not found.")
    return admin


@router.post("", response_model=AdminOut, status_code=201, summary="Create an admin or staff account")
def create_admin(data: AdminCreate, response: Response, owner: OwnerDep, db: DbDep):
    email = data.email.lower()
    if db.execute(select(Admin.id).where(Admin.email == email)).first():
        raise Conflict("An admin with this email already exists.", "email_taken")
    validate_password(data.password, email)
    admin = Admin(email=email, full_name=data.full_name, role=data.role, password_hash=hash_password(data.password))
    db.add(admin)
    db.flush()
    audit.add(db, owner, "create", "admin", admin.id, after=audit.snap(admin))
    db.commit()
    created(response, f"/admin/admins/{admin.id}")
    return admin


@router.patch("/{admin_id}", response_model=AdminOut, summary="Change name, role, active state or reset the password")
def update_admin(admin_id: int, data: AdminUpdate, owner: OwnerDep, db: DbDep):
    admin = db.get(Admin, admin_id)
    if admin is None:
        raise NotFound("Admin not found.")
    before = audit.snap(admin)
    changes = data.model_dump(exclude_unset=True)
    new_password = changes.pop("new_password", None)
    losing_owner = (admin.role == AdminRole.OWNER and admin.is_active) and (
        changes.get("role") == AdminRole.STAFF or changes.get("is_active") is False
    )
    if losing_owner and _active_owners(db) <= 1:
        raise DomainError("There must always be at least one active owner.", 409, "last_owner")
    if changes.get("is_active") is False and admin.id == owner.id:
        raise DomainError("You cannot deactivate your own account.", 409, "self_deactivate")
    for k, v in changes.items():
        setattr(admin, k, v)
    if new_password:
        validate_password(new_password, admin.email)
        admin.password_hash = hash_password(new_password)
    if new_password or changes.get("is_active") is False or "role" in changes:
        admin.token_version += 1  # their current sessions stop working
    audit.add(db, owner, "update", "admin", admin.id, before=before, after=audit.snap(admin))
    db.commit()
    return admin
