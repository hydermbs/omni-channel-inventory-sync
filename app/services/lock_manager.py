import uuid
from time import monotonic

import anyio
from redis.asyncio import Redis
from redis.commands.core import AsyncScript

from app.config import Settings
from app.core.exceptions import LockAcquisitionError


def lock_key(sku: str) -> str:
    return f"lock:inventory:{sku}"


class SkuLock:
    """Async context manager for a per-SKU Redis distributed lock.

    Acquire via SET NX PX with a unique token; release via an owner-checked Lua
    script so a process can never delete a lock it no longer holds (e.g. after TTL
    expiry and re-acquisition by another worker).
    """

    def __init__(self, redis: Redis, release_script: AsyncScript, sku: str, settings: Settings) -> None:
        self._redis = redis
        self._release_script = release_script
        self._key = lock_key(sku)
        self._token = uuid.uuid4().hex
        self._ttl_ms = settings.lock_ttl_ms
        self._timeout_s = settings.lock_acquire_timeout_ms / 1000
        self._retry_delay_s = settings.lock_retry_delay_ms / 1000

    async def __aenter__(self) -> "SkuLock":
        deadline = monotonic() + self._timeout_s
        while True:
            acquired = await self._redis.set(self._key, self._token, nx=True, px=self._ttl_ms)
            if acquired:
                return self
            if monotonic() >= deadline:
                raise LockAcquisitionError(f"could not acquire lock for {self._key}")
            await anyio.sleep(self._retry_delay_s)

    async def __aexit__(self, *_exc_info: object) -> None:
        await self._release_script(keys=[self._key], args=[self._token])
