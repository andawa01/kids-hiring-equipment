"""Owner-editable settings (social links, phone numbers, booking rules...)."""

import re
from urllib.parse import quote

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
    "payment_provider",
]
PAYMENT_PROVIDERS = ("pay_on_delivery", "mpesa")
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
    "payment_provider": "pay_on_delivery",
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


def normalize_whatsapp_number(number: str) -> str:
    """International digits for wa.me, or "" when the number is missing or unusable.

    The owner may save a Kenyan mobile as 0712 345 678, 712345678, +254 712 345 678,
    +254 0712 345 678 or 00254 712 345 678; numbers from other countries are accepted
    when they carry a country code (leading + or 00).
    """
    raw = number.strip()
    digits = re.sub(r"\D", "", raw)
    if not digits:
        return ""
    if raw.startswith("00"):
        digits = digits[2:]
    # A trunk 0 after the Kenyan country code (+254 0712...) must not reach wa.me.
    if len(digits) == 13 and digits.startswith("2540"):
        digits = "254" + digits[4:]
    if len(digits) == 10 and digits.startswith("0"):
        # Only Kenyan mobile prefixes (07xx and 01xx) can drop the trunk 0.
        digits = "254" + digits[1:] if digits[1] in "17" else ""
    elif len(digits) == 9 and digits[0] in "17":
        digits = "254" + digits
    if not digits or digits.startswith("0") or not 8 <= len(digits) <= 15:
        return ""
    return digits


def whatsapp_link(number: str) -> str:
    """A wa.me link, or "" when no usable number is configured."""
    digits = normalize_whatsapp_number(number)
    return f"https://wa.me/{digits}" if digits else ""


def whatsapp_chat_link(db: Session, message: str) -> str:
    """The wa.me link with `message` prefilled, or "" when no number is configured."""
    base = whatsapp_link(get(db, "whatsapp_number"))
    return f"{base}?text={quote(message, safe='')}" if base else ""


def public_view(db: Session) -> dict[str, str]:
    data = get_all(db)
    out = {k: data.get(k, "") for k in PUBLIC_KEYS}
    out["whatsapp_link"] = whatsapp_link(out.get("whatsapp_number", ""))
    out["currency"] = env.currency
    out["cancel_cutoff_hours"] = data.get("cancel_cutoff_hours", "")
    return out
