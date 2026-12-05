from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class PropertyBase(BaseModel):
    title: str = Field(min_length=5, max_length=150)
    description: str | None = Field(default=None, max_length=2000)
    city: str = Field(min_length=2, max_length=100)
    address: str = Field(min_length=5, max_length=255)
    price_per_month: Decimal = Field(gt=0, decimal_places=2)
    deposit: Decimal = Field(default=Decimal("0.00"), ge=0, decimal_places=2)
    rooms: int = Field(ge=1, le=20)
    area_sqm: float = Field(gt=5.0, le=1000.0)


class PropertyCreate(PropertyBase):
    pass


class PropertyUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=5, max_length=150)
    description: str | None = Field(default=None, max_length=2000)
    city: str | None = Field(default=None, min_length=2, max_length=100)
    address: str | None = Field(default=None, min_length=5, max_length=255)
    price_per_month: Decimal | None = Field(default=None, gt=0, decimal_places=2)
    deposit: Decimal | None = Field(default=None, ge=0, decimal_places=2)
    rooms: int | None = Field(default=None, ge=1, le=20)
    area_sqm: float | None = Field(default=None, gt=5.0, le=1000.0)
    is_available: bool | None = None


class PropertyRead(PropertyBase):
    id: int
    owner_id: int
    is_available: bool
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)
