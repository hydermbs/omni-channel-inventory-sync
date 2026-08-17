from redis.asyncio import Redis

from app.config import Settings


async def push_to_dlq(redis: Redis, settings: Settings, fields: dict, reason: str) -> str:
    """Persist a permanently-failed sync task for manual reconciliation."""
    entry = {**fields, "reason": reason}
    return await redis.xadd(settings.dlq_stream, entry)


async def read_dlq(redis: Redis, settings: Settings, count: int = 50) -> list[tuple[str, dict]]:
    """Read pending DLQ entries oldest-first for reconciliation tooling."""
    return await redis.xrange(settings.dlq_stream, count=count)
