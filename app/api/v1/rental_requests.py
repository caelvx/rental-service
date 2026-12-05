from fastapi import APIRouter, status

from app.db.redis import RedisDep, invalidate_properties_cache
from app.api.deps import CurrentUser, SessionDep
from app.schemas.rental_request import RentalRequestCreate, RentalRequestRead
from app.services.rental_request_service import (
    approve_rental_request,
    cancel_rental_request,
    create_rental_request,
    get_incoming_requests_for_owner,
    get_my_sent_requests,
    reject_rental_request,
)

router = APIRouter(prefix="/requests", tags=["Rental Requests"])


@router.post("", response_model=RentalRequestRead, status_code=status.HTTP_201_CREATED)
async def apply_for_property(
    request_in: RentalRequestCreate,
    db: SessionDep,
    current_user: CurrentUser,
):
    return await create_rental_request(db, request_in, tenant_id=current_user.id)


@router.get("/sent", response_model=list[RentalRequestRead])
async def list_my_sent_requests(db: SessionDep, current_user: CurrentUser):
    return await get_my_sent_requests(db, tenant_id=current_user.id)


@router.get("/incoming", response_model=list[RentalRequestRead])
async def list_incoming_requests(db: SessionDep, current_user: CurrentUser):
    return await get_incoming_requests_for_owner(db, owner_id=current_user.id)


@router.post("/{request_id}/approve", response_model=RentalRequestRead)
async def approve_request(
    request_id: int,
    db: SessionDep,
    redis: RedisDep,
    current_user: CurrentUser,
):
    approved = await approve_rental_request(db, request_id, owner_id=current_user.id)
    await invalidate_properties_cache(redis)
    return approved


@router.post("/{request_id}/reject", response_model=RentalRequestRead)
async def reject_request(
    request_id: int, db: SessionDep, current_user: CurrentUser
):
    return await reject_rental_request(db, request_id, owner_id=current_user.id)


@router.post("/{request_id}/cancel", response_model=RentalRequestRead)
async def cancel_request(
    request_id: int, db: SessionDep, current_user: CurrentUser
):
    return await cancel_rental_request(db, request_id, tenant_id=current_user.id)