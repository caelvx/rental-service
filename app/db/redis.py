from typing import Annotated

from fastapi import Depends
from redis.asyncio import Redis, from_url

from app.core.config import settings

redis_client: Redis = from_url(
    settings.redis_url,
    encoding="utf-8",
    decode_responses=True,
)


async def get_redis() -> Redis:
    return redis_client


RedisDep = Annotated[Redis, Depends(get_redis)]


async def invalidate_properties_cache(redis: Redis) -> None:
    keys = [key async for key in redis.scan_iter(match="properties:list:*")]
    if keys:
        await redis.delete(*keys)
