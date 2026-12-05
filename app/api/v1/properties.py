import json
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status
from pydantic import TypeAdapter

from app.api.deps import CurrentUser, SessionDep
from app.db.redis import RedisDep, invalidate_properties_cache
from app.schemas.property import PropertyCreate, PropertyRead, PropertyUpdate
from app.services.property_service import (
    create_property,
    delete_property,
    get_properties,
    get_property_by_id,
    update_property,
)

router = APIRouter(prefix="/properties", tags=["Properties"])

CACHE_TTL_SECONDS = 300
properties_list_adapter = TypeAdapter(list[PropertyRead])


@router.post("", response_model=PropertyRead, status_code=status.HTTP_201_CREATED)
async def create_new_property(
    property_in: PropertyCreate,
    db: SessionDep,
    redis: RedisDep,
    current_user: CurrentUser,
):
    new_prop = await create_property(db, property_in, owner_id=current_user.id)
    await invalidate_properties_cache(redis)
    return new_prop


@router.get("", response_model=list[PropertyRead])
async def list_properties(
    db: SessionDep,
    redis: RedisDep,
    city: str | None = Query(default=None, min_length=2),
    min_price: Decimal | None = Query(default=None, ge=0),
    max_price: Decimal | None = Query(default=None, ge=0),
    rooms: int | None = Query(default=None, ge=1),
    only_available: bool = True,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    cache_key = (
        f"properties:list:{city}:{min_price}:{max_price}:"
        f"{rooms}:{only_available}:{limit}:{offset}"
    )

    cached_data = await redis.get(cache_key)
    if cached_data:
        return json.loads(cached_data)

    properties = await get_properties(
        db,
        city=city,
        min_price=min_price,
        max_price=max_price,
        rooms=rooms,
        only_available=only_available,
        limit=limit,
        offset=offset,
    )

    validated = properties_list_adapter.validate_python(properties)
    await redis.set(
        cache_key,
        properties_list_adapter.dump_json(validated).decode("utf-8"),
        ex=CACHE_TTL_SECONDS,
    )
    return validated


@router.get("/{property_id}", response_model=PropertyRead)
async def read_property(property_id: int, db: SessionDep):
    db_property = await get_property_by_id(db, property_id)
    if not db_property:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Property not found",
        )
    return db_property


@router.patch("/{property_id}", response_model=PropertyRead)
async def patch_property(
    property_id: int,
    property_in: PropertyUpdate,
    db: SessionDep,
    redis: RedisDep,
    current_user: CurrentUser,
):
    db_property = await get_property_by_id(db, property_id)
    if not db_property:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Property not found",
        )
    if db_property.owner_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not enough permissions to edit this property",
        )
    updated_prop = await update_property(db, db_property, property_in)
    await invalidate_properties_cache(redis)
    return updated_prop


@router.delete("/{property_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_property(
    property_id: int,
    db: SessionDep,
    redis: RedisDep,
    current_user: CurrentUser,
):
    db_property = await get_property_by_id(db, property_id)
    if not db_property:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Property not found",
        )
    if db_property.owner_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not enough permissions to delete this property",
        )
    await delete_property(db, db_property)
    await invalidate_properties_cache(redis)
