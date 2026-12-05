from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.property import Property
from app.schemas.property import PropertyCreate, PropertyUpdate


async def create_property(
    db: AsyncSession, property_in: PropertyCreate, owner_id: int
) -> Property:
    db_property = Property(
        **property_in.model_dump(),
        owner_id=owner_id,
    )
    db.add(db_property)
    await db.commit()
    await db.refresh(db_property)
    return db_property


async def get_property_by_id(db: AsyncSession, property_id: int) -> Property | None:
    result = await db.execute(select(Property).where(Property.id == property_id))
    return result.scalar_one_or_none()


async def get_properties(
    db: AsyncSession,
    *,
    city: str | None = None,
    min_price: Decimal | None = None,
    max_price: Decimal | None = None,
    rooms: int | None = None,
    only_available: bool = True,
    limit: int = 20,
    offset: int = 0,
) -> list[Property]:
    query = select(Property)

    if only_available:
        query = query.where(Property.is_available.is_(True))
    if city:
        query = query.where(Property.city.ilike(f"%{city}%"))
    if min_price is not None:
        query = query.where(Property.price_per_month >= min_price)
    if max_price is not None:
        query = query.where(Property.price_per_month <= max_price)
    if rooms is not None:
        query = query.where(Property.rooms == rooms)

    query = query.order_by(Property.created_at.desc()).limit(limit).offset(offset)
    result = await db.execute(query)
    return list(result.scalars().all())


async def update_property(
    db: AsyncSession, db_property: Property, property_in: PropertyUpdate
) -> Property:
    update_data = property_in.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(db_property, field, value)

    await db.commit()
    await db.refresh(db_property)
    return db_property


async def delete_property(db: AsyncSession, db_property: Property) -> None:
    await db.delete(db_property)
    await db.commit()
