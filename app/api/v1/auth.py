from typing import Annotated

import jwt
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from jwt.exceptions import InvalidTokenError

from app.api.deps import SessionDep
from app.core.config import settings
from app.core.security import create_access_token, create_refresh_token
from app.db.redis import RedisDep
from app.schemas.token import RefreshTokenRequest, Token
from app.schemas.user import UserCreate, UserRead
from app.services.user_service import (
    authenticate_user,
    create_user,
    get_user_by_email,
    get_user_by_id,
)

router = APIRouter(prefix="/auth", tags=["Auth"])

REFRESH_TTL_SECONDS = settings.REFRESH_TOKEN_EXPIRE_DAYS * 24 * 60 * 60


def _refresh_redis_key(user_id: str | int, jti: str) -> str:
    return f"refresh_token:{user_id}:{jti}"


@router.post("/register", response_model=UserRead, status_code=status.HTTP_201_CREATED)
async def register(user_in: UserCreate, db: SessionDep):
    existing_user = await get_user_by_email(db, user_in.email)
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="User with this email already exists",
        )
    return await create_user(db, user_in)


@router.post("/login", response_model=Token)
async def login(
    db: SessionDep,
    redis: RedisDep,
    form_data: Annotated[OAuth2PasswordRequestForm, Depends()],
):
    user = await authenticate_user(db, form_data.username, form_data.password)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    access_token = create_access_token(subject=user.id)
    refresh_token, jti = create_refresh_token(subject=user.id)

    await redis.set(
        _refresh_redis_key(user.id, jti),
        "1",
        ex=REFRESH_TTL_SECONDS,
    )

    return Token(access_token=access_token, refresh_token=refresh_token)


@router.post("/refresh", response_model=Token)
async def refresh_tokens(
    body: RefreshTokenRequest,
    db: SessionDep,
    redis: RedisDep,
):
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired refresh token",
    )
    try:
        payload = jwt.decode(
            body.refresh_token,
            settings.SECRET_KEY,
            algorithms=[settings.ALGORITHM],
        )
        user_id: str | None = payload.get("sub")
        jti: str | None = payload.get("jti")
        token_type: str | None = payload.get("type")
        if not user_id or not jti or token_type != "refresh":
            raise credentials_exception
    except InvalidTokenError:
        raise credentials_exception

    redis_key = _refresh_redis_key(user_id, jti)
    is_valid = await redis.get(redis_key)
    if not is_valid:
        raise credentials_exception

    user = await get_user_by_id(db, int(user_id))
    if not user or not user.is_active:
        raise credentials_exception

    await redis.delete(redis_key)

    new_access_token = create_access_token(subject=user.id)
    new_refresh_token, new_jti = create_refresh_token(subject=user.id)

    await redis.set(
        _refresh_redis_key(user.id, new_jti),
        "1",
        ex=REFRESH_TTL_SECONDS,
    )

    return Token(access_token=new_access_token, refresh_token=new_refresh_token)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(body: RefreshTokenRequest, redis: RedisDep):
    try:
        payload = jwt.decode(
            body.refresh_token,
            settings.SECRET_KEY,
            algorithms=[settings.ALGORITHM],
        )
        user_id: str | None = payload.get("sub")
        jti: str | None = payload.get("jti")
        if user_id and jti and payload.get("type") == "refresh":
            await redis.delete(_refresh_redis_key(user_id, jti))
    except InvalidTokenError:
        pass
