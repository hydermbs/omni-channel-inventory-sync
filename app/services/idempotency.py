import json

from redis.asyncio import Redis

_PENDING = "__pending__"


def _key(idempotency_key: str) -> str:
    return f"idem:{idempotency_key}"


async def reserve(redis: Redis, idempotency_key: str, ttl_seconds: int) -> dict | None:
    """Claim an idempotency key for first-time processing.

    Returns None when the caller wins the claim and should process the request.
    Returns the cached response dict when the key was already completed.
    Raises via the ``_PENDING`` sentinel handling in the caller when a duplicate
    is still in flight.
    """
    won = await redis.set(_key(idempotency_key), _PENDING, nx=True, ex=ttl_seconds)
    if won:
        return None
    cached = await redis.get(_key(idempotency_key))
    if cached is None or cached == _PENDING:
        return {"__in_flight__": True}
    return json.loads(cached)


async def store_result(redis: Redis, idempotency_key: str, result: dict, ttl_seconds: int) -> None:
    await redis.set(_key(idempotency_key), json.dumps(result), ex=ttl_seconds)


async def release(redis: Redis, idempotency_key: str) -> None:
    """Drop a reservation so a failed request can be retried under the same key."""
    await redis.delete(_key(idempotency_key))
