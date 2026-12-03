"""Create the first admin and (optionally) sample data.

    python -m app.seed            # admin + settings only
    python -m app.seed --demo     # also sample equipment, packages, offers, transport
Safe to run again: it never duplicates what already exists.
"""

import sys
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import select

from app.core.config import settings
from app.core.database import SessionLocal
from app.core.security import hash_password
from app.models import (
    Admin,
    AgeCategory,
    DiscountType,
    Equipment,
    EquipmentInventory,
    Offer,
    OfferScope,
    Package,
    PackageItem,
    TransportKind,
    TransportProvider,
)
from app.models.misc import SiteSetting
from app.services import site_settings


def seed_admin(db) -> None:
    email = settings.first_admin_email.lower()
    if db.execute(select(Admin).where(Admin.email == email)).scalars().first():
        print(f"Admin {email} already exists")
        return
    db.add(Admin(email=email, full_name="Owner", password_hash=hash_password(settings.first_admin_password)))
    db.commit()
    print(f"Created admin {email}  (change the password after first login!)")


def seed_settings(db) -> None:
    existing = {r.key for r in db.query(SiteSetting).all()}
    defaults = {
        "business_name": "PartyPlay",
        "tagline": "Kids play equipment hiring",
        "phone": "",
        "whatsapp_number": "",
        "business_email": "",
        "instagram_url": "",
        "facebook_url": "",
        "tiktok_url": "",
        "hold_minutes": str(settings.default_hold_minutes),
    }
    site_settings.set_many(db, {k: v for k, v in defaults.items() if k not in existing})
    db.commit()


def seed_demo(db) -> None:
    if db.execute(select(Equipment.id).limit(1)).first():
        print("Equipment already exists - skipping demo data")
        return

    def eq(name, category, price, units, desc):
        e = Equipment(name=name, category=category, price_per_day=Decimal(price), description=desc)
        e.inventory = EquipmentInventory(total_units=units)
        db.add(e)
        return e

    castle = eq("Bouncing Castle (Medium)", "Bouncing Castles", "3500", 5, "12ft x 12ft inflatable castle, fits 8 kids.")  # noqa: E501
    slide = eq("Giant Inflatable Slide", "Slides", "4500", 2, "Big fun for energetic kids.")
    pit = eq("Ball Pit with 500 Balls", "Soft Play", "2000", 3, "Safe, colourful and easy to set up.")
    table = eq("Kids Table & Chairs Set", "Party Essentials", "800", 10, "Seats 6 children.")
    tent = eq("Party Tent (6x6m)", "Party Essentials", "5000", 3, "Shade and shelter for guests.")
    music = eq("Sound System", "Party Essentials", "3000", 2, "Speakers and a microphone.")
    db.flush()

    def pkg(name, age, price, desc, parts):
        p = Package(name=name, age_category=age, price=Decimal(price), description=desc)
        p.items = [PackageItem(equipment_id=e.id, quantity=q) for e, q in parts]
        db.add(p)
        return p

    pkg(
        "Little Stars Birthday",
        AgeCategory.KIDS,
        "7500",
        "Castle, ball pit and a kids table set.",
        [(castle, 1), (pit, 1), (table, 2)],
    )
    pkg(
        "Mega Kids Bash",
        AgeCategory.KIDS,
        "13500",
        "Castle, slide, ball pit and tables.",
        [(castle, 1), (slide, 1), (pit, 1), (table, 3)],
    )
    pkg("Teen Hangout", AgeCategory.TEENAGERS, "9000", "Slide, sound system and tent.", [(slide, 1), (music, 1), (tent, 1)])  # noqa: E501
    pkg("Youth Fun Day", AgeCategory.YOUTHS, "10000", "Tent, sound system and a castle.", [(tent, 1), (music, 1), (castle, 1)])  # noqa: E501
    pkg("Adults Garden Party", AgeCategory.ADULTS, "8000", "Tent, sound system and tables.", [(tent, 1), (music, 1), (table, 4)])  # noqa: E501
    pkg(
        "Golden Years Gathering",
        AgeCategory.ELDERLY,
        "6500",
        "Comfortable shelter, seating and sound.",
        [(tent, 1), (table, 3), (music, 1)],
    )

    today = date.today()
    db.add(
        Offer(
            title="10% off weekday bookings",
            description="Book any equipment and save 10%.",
            discount_type=DiscountType.PERCENT,
            discount_value=Decimal("10"),
            applies_to=OfferScope.ALL,
            starts_on=today,
            ends_on=today + timedelta(days=60),
        )
    )
    db.add(
        Offer(
            title="KES 500 off Little Stars package",
            discount_type=DiscountType.FIXED,
            discount_value=Decimal("500"),
            applies_to=OfferScope.PACKAGE,
            package_id=None,
        )
    )
    db.flush()
    db.add(
        TransportProvider(
            name="Sample Driver", kind=TransportKind.DRIVER, phone="+254700000001", areas_served="Kisumu town, Milimani, Mamboleo"  # noqa: E501
        )
    )
    db.add(
        TransportProvider(name="Sample Boda", kind=TransportKind.BODA, phone="+254700000002", areas_served="Within Kisumu CBD")  # noqa: E501
    )
    db.commit()
    print("Demo equipment, packages, offers and transport contacts created")


if __name__ == "__main__":
    with SessionLocal() as session:
        seed_admin(session)
        seed_settings(session)
        if "--demo" in sys.argv:
            seed_demo(session)
