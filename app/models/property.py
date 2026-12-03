from decimal import Decimal

from sqlalchemy import Boolean, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.models.rental_request import RentalRequest
    from app.models.user import User
    

class Property(Base, TimestampMixin):
    __tablename__ = "properties"

    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))

    title: Mapped[str] = mapped_column(String(150))
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    city: Mapped[str] = mapped_column(String(100), index=True)
    address: Mapped[str] = mapped_column(String(255))

    price_per_month: Mapped[Decimal] = mapped_column(Numeric(10, 2), index=True)
    deposit: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=0)

    rooms: Mapped[int] = mapped_column(Integer, index=True)
    area_sqm: Mapped[float] = mapped_column()

    is_available: Mapped[bool] = mapped_column(Boolean, default=True, index=True)

    owner: Mapped["User"] = relationship(back_populates="properties")
    requests: Mapped[list["RentalRequest"]] = relationship(
        back_populates="property", cascade="all, delete-orphan"
    )
