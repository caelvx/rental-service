from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.rental_request import RequestStatus


class RentalRequestCreate(BaseModel):
    property_id: int
    move_in_date: date
    message: str | None = Field(default=None, max_length=1000)

    @field_validator("move_in_date")
    @classmethod
    def validate_move_in_date(cls, value: date) -> date:
        if value < date.today():
            raise ValueError("Move-in date cannot be in the past")
        return value


class RentalRequestRead(BaseModel):
    id: int
    property_id: int
    tenant_id: int
    move_in_date: date
    message: str | None
    status: RequestStatus
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)
