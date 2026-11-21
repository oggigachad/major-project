"""Redis connection and health check."""

import logging
from typing import Optional

from redis.asyncio import Redis, from_url

from app.core.config import get_settings

log = logging.getLogger("evalix.db.redis")
settings = get_settings()


def create_redis_client() -> Optional[Redis]:
    try:
        return from_url(settings.redis_url, decode_responses=True)
    except Exception as exc:
        log.warning("Failed to initialize Redis client: %s", exc)
        return None


async def ping_redis(client: Optional[Redis]) -> bool:
    if client is None:
        return False
    try:
        return await client.ping() is True
    except Exception as exc:
        log.warning("Redis ping failed: %s", exc)
        return False
