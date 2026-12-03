"""Owner-editable settings (social links, phone numbers, booking rules...)."""

import re

from sqlalchemy.orm import Session

from app.core.config import settings as env
from app.models.misc import SiteSetting

PUBLIC_KEYS = [
    "business_name",
    "tagline",
    "phone",
    "whatsapp_number",
    "business_email",
    "address",
    "instagram_url",
    "facebook_url",
    "tiktok_url",
    "mpesa_paybill",
    "mpesa_account_name",
]
PRIVATE_KEYS = [
    "hold_minutes",
    "owner_notification_email",
    "min_lead_hours",
    "max_advance_days",
    "cancel_cutoff_hours",
    "tax_percent",
    "deposit_percent",
]
ALLOWED_KEYS = PUBLIC_KEYS + PRIVATE_KEYS

DEFAULTS = {
    "business_name": "PartyPlay",
    "tagline": "Kids play equipment hiring",
    "hold_minutes": str(env.default_hold_minutes),
    "min_lead_hours": str(env.min_lead_hours),
    "max_advance_days": str(env.max_advance_days),
    "cancel_cutoff_hours": str(env.cancel_cutoff_hours),
    "tax_percent": str(env.tax_percent),
    "deposit_percent": "0",
}
# (minimum, maximum) accepted for numeric settings
NUMERIC_LIMITS = {
    "hold_minutes": (5, 10080),
    "min_lead_hours": (0, 8760),
    "max_advance_days": (1, 1095),
    "cancel_cutoff_hours": (0, 8760),
    "tax_percent": (0, 100),
    "deposit_percent": (0, 100),
}


def get_all(db: Session) -> dict[str, str]:
    data = dict(DEFAULTS)
    for row in db.query(SiteSetting).all():
        data[row.key] = row.value
    return data


def get(db: Session, key: str, default: str = "") -> str:
    row = db.get(SiteSetting, key)
    if row is not None:
        return row.value
    return DEFAULTS.get(key, default)


def get_int(db: Session, key: str, default: int) -> int:
    try:
        return int(float(get(db, key, str(default))))
    except ValueError:
        return default


def get_float(db: Session, key: str, default: float) -> float:
    try:
        return float(get(db, key, str(default)))
    except ValueError:
        return default


def set_many(db: Session, values: dict[str, str]) -> None:
    for key, value in values.items():
        row = db.get(SiteSetting, key)
        if row is None:
            db.add(SiteSetting(key=key, value=value))
        else:
            row.value = value
    db.flush()


def hold_minutes(db: Session) -> int:
    return max(5, get_int(db, "hold_minutes", env.default_hold_minutes))


def public_view(db: Session) -> dict[str, str]:
    data = get_all(db)
    out = {k: data.get(k, "") for k in PUBLIC_KEYS}
    digits = re.sub(r"\D", "", out.get("whatsapp_number", ""))
    out["whatsapp_link"] = f"https://wa.me/{digits}" if digits else ""
    out["currency"] = env.currency
    out["cancel_cutoff_hours"] = data.get("cancel_cutoff_hours", "")
    return out
