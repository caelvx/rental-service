from fastapi import HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.property import Property
from app.models.rental_request import RentalRequest, RequestStatus
from app.schemas.rental_request import RentalRequestCreate


async def create_rental_request(
    db: AsyncSession, request_in: RentalRequestCreate, tenant_id: int
) -> RentalRequest:
    result = await db.execute(
        select(Property).where(Property.id == request_in.property_id)
    )
    prop = result.scalar_one_or_none()
    if not prop:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Property not found"
        )
    if not prop.is_available:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Property is no longer available",
        )
    if prop.owner_id == tenant_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You cannot apply for your own property",
        )

    existing = await db.execute(
        select(RentalRequest).where(
            RentalRequest.property_id == request_in.property_id,
            RentalRequest.tenant_id == tenant_id,
            RentalRequest.status == RequestStatus.PENDING,
        )
    )
    if existing.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You already have a pending request for this property",
        )

    db_request = RentalRequest(
        property_id=request_in.property_id,
        tenant_id=tenant_id,
        move_in_date=request_in.move_in_date,
        message=request_in.message,
    )
    db.add(db_request)
    await db.commit()
    await db.refresh(db_request)
    return db_request


async def get_my_sent_requests(db: AsyncSession, tenant_id: int) -> list[RentalRequest]:
    result = await db.execute(
        select(RentalRequest)
        .where(RentalRequest.tenant_id == tenant_id)
        .order_by(RentalRequest.created_at.desc())
    )
    return list(result.scalars().all())


async def get_incoming_requests_for_owner(
    db: AsyncSession, owner_id: int
) -> list[RentalRequest]:
    result = await db.execute(
        select(RentalRequest)
        .join(Property)
        .where(Property.owner_id == owner_id)
        .order_by(RentalRequest.created_at.desc())
    )
    return list(result.scalars().all())


async def _get_request_with_property(
    db: AsyncSession, request_id: int
) -> RentalRequest:
    result = await db.execute(
        select(RentalRequest)
        .options(selectinload(RentalRequest.property))
        .where(RentalRequest.id == request_id)
    )
    db_request = result.scalar_one_or_none()
    if not db_request:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Rental request not found"
        )
    return db_request


async def approve_rental_request(
    db: AsyncSession, request_id: int, owner_id: int
) -> RentalRequest:
    prop_id_res = await db.execute(
        select(RentalRequest.property_id).where(RentalRequest.id == request_id)
    )
    property_id = prop_id_res.scalar_one_or_none()
    if property_id is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Rental request not found"
        )

    prop_result = await db.execute(
        select(Property).where(Property.id == property_id).with_for_update()
    )
    locked_property = prop_result.scalar_one()

    req_result = await db.execute(
        select(RentalRequest).where(RentalRequest.id == request_id).with_for_update()
    )
    db_request = req_result.scalar_one()

    if locked_property.owner_id != owner_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the property owner can approve requests",
        )

    if db_request.status != RequestStatus.PENDING:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot approve request in '{db_request.status.value}' status",
        )
    if not locked_property.is_available:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Property is already rented",
        )

    db_request.status = RequestStatus.APPROVED
    locked_property.is_available = False

    await db.execute(
        update(RentalRequest)
        .where(
            RentalRequest.property_id == db_request.property_id,
            RentalRequest.id != db_request.id,
            RentalRequest.status == RequestStatus.PENDING,
        )
        .values(status=RequestStatus.REJECTED)
    )

    await db.commit()
    await db.refresh(db_request)
    return db_request


async def reject_rental_request(
    db: AsyncSession, request_id: int, owner_id: int
) -> RentalRequest:
    db_request = await _get_request_with_property(db, request_id)

    if db_request.property.owner_id != owner_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the property owner can reject requests",
        )
    if db_request.status != RequestStatus.PENDING:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only pending requests can be rejected",
        )

    db_request.status = RequestStatus.REJECTED
    await db.commit()
    await db.refresh(db_request)
    return db_request


async def cancel_rental_request(
    db: AsyncSession, request_id: int, tenant_id: int
) -> RentalRequest:
    db_request = await _get_request_with_property(db, request_id)

    if db_request.tenant_id != tenant_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only cancel your own requests",
        )
    if db_request.status != RequestStatus.PENDING:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only pending requests can be cancelled",
        )

    db_request.status = RequestStatus.CANCELLED
    await db.commit()
    await db.refresh(db_request)
    return db_request
