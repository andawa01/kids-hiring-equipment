import enum
import uuid
from datetime import date

from sqlalchemy import Boolean, Date, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, enum_check, enum_col


class TransportKind(enum.StrEnum):
    DRIVER = "driver"
    BODA = "boda"


class TransportProvider(Base):
    __tablename__ = "transport_providers"
    __table_args__ = (enum_check("kind", TransportKind, "ck_transport_kind"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    uuid: Mapped[str] = mapped_column(String(36), unique=True, nullable=False, default=lambda: str(uuid.uuid4()))
    name: Mapped[str] = mapped_column(String(120))
    kind: Mapped[TransportKind] = mapped_column(enum_col(TransportKind), default=TransportKind.DRIVER)
    phone: Mapped[str] = mapped_column(String(32))
    areas_served: Mapped[str] = mapped_column(Text, default="")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, server_default="0")


class SiteSetting(Base):
    __tablename__ = "site_settings"

    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    value: Mapped[str] = mapped_column(Text, default="")


class BlackoutDate(Base):
    """Days the business is closed (holidays, maintenance). Pick-up / return days cannot fall inside one (BOOK-12)."""

    __tablename__ = "blackout_dates"

    id: Mapped[int] = mapped_column(primary_key=True)
    start_date: Mapped[date] = mapped_column(Date, index=True)
    end_date: Mapped[date] = mapped_column(Date)
    reason: Mapped[str] = mapped_column(String(200), default="")
