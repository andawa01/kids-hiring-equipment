from datetime import timedelta

from fastapi import APIRouter, Depends, Response
from sqlalchemy import select

from app.api.deps import AdminDep, DbDep, created
from app.api.pagination import PageDep, PageParams, paginate
from app.core.errors import DomainError, NotFound
from app.core.security import get_current_admin
from app.core.timeutil import today_local
from app.models.misc import BlackoutDate
from app.schemas.common import Page
from app.schemas.misc import BlackoutIn, BlackoutOut
from app.services import audit, site_settings
from app.services.uploads import sign_upload

router = APIRouter(tags=["settings"])
admin_router = APIRouter(prefix="/admin", tags=["admin: settings"], dependencies=[Depends(get_current_admin)])


@router.get(
    "/settings",
    response_model=dict[str, str],
    summary="Social links, WhatsApp link, phone, email and payment details for the website",
)
def public_settings(db: DbDep):
    return site_settings.public_view(db)


@router.get("/closed-dates", response_model=list[BlackoutOut], summary="Upcoming days the business is closed")
def closed_dates(db: DbDep):
    return (
        db.execute(
            select(BlackoutDate)
            .where(
            BlackoutDate.end_date >= today_local(),
            BlackoutDate.start_date <= today_local() + timedelta(days=730)
        )
            .order_by(BlackoutDate.start_date)
        )
        .scalars()
        .all()
    )


def _all(db) -> dict[str, str]:
    data = site_settings.get_all(db)
    return {k: data.get(k, "") for k in site_settings.ALLOWED_KEYS}


@admin_router.get("/settings", response_model=dict[str, str])
def admin_get(db: DbDep):
    return _all(db)


@admin_router.patch("/settings", response_model=dict[str, str], summary="Change one or more settings")
@admin_router.put("/settings", response_model=dict[str, str], include_in_schema=False)
def admin_put(values: dict[str, str], admin: AdminDep, db: DbDep):
    unknown = set(values) - set(site_settings.ALLOWED_KEYS)
    if unknown:
        raise DomainError(f"Unknown setting(s): {sorted(unknown)}", 422, "unknown_setting")
    for key, value in values.items():
        if len(value) > 500:
            raise DomainError(f"'{key}' is too long.", 422, "too_long")
        if key in site_settings.NUMERIC_LIMITS:
            lo, hi = site_settings.NUMERIC_LIMITS[key]
            try:
                ok = lo <= float(value) <= hi
            except ValueError:
                ok = False
            if not ok:
                raise DomainError(f"'{key}' must be a number between {lo} and {hi}.", 422, "invalid_setting")
        if key == "whatsapp_number" and value.strip() and not site_settings.normalize_whatsapp_number(value):
            raise DomainError(
                "'whatsapp_number' must be a Kenyan mobile (0712…, 712…, +254 712…) or an international number "
                "with its country code.",
                422,
                "invalid_setting",
            )
        if key == "payment_provider" and value not in site_settings.PAYMENT_PROVIDERS:
            raise DomainError(
                f"'payment_provider' must be one of {', '.join(site_settings.PAYMENT_PROVIDERS)}.",
                422,
                "invalid_setting",
            )
    before = _all(db)
    site_settings.set_many(db, values)
    audit.add(db, admin, "update", "settings", None, before={k: before[k] for k in values}, after=values)
    db.commit()
    return _all(db)


@admin_router.post("/uploads/sign", summary="Short-lived signature to upload a photo straight to Cloudinary")
def upload_signature():
    return sign_upload()


# ---- blackout dates (BOOK-12)
@admin_router.get("/blackout-dates", response_model=Page[BlackoutOut], tags=["admin: settings"])
def list_blackouts(db: DbDep, page: PageParams = PageDep):
    return paginate(db, select(BlackoutDate).order_by(BlackoutDate.start_date), page)


@admin_router.post("/blackout-dates", response_model=BlackoutOut, status_code=201)
def add_blackout(data: BlackoutIn, response: Response, admin: AdminDep, db: DbDep):
    row = BlackoutDate(**data.model_dump())
    db.add(row)
    db.flush()
    audit.add(db, admin, "create", "blackout_date", row.id, after=data.model_dump(mode="json"))
    db.commit()
    created(response, f"/admin/blackout-dates/{row.id}")
    return row


@admin_router.delete("/blackout-dates/{row_id}", status_code=204)
def delete_blackout(row_id: int, admin: AdminDep, db: DbDep):
    row = db.get(BlackoutDate, row_id)
    if row is None:
        raise NotFound("Closed date not found.")
    audit.add(db, admin, "delete", "blackout_date", row.id, before=audit.snap(row))
    db.delete(row)
    db.commit()
