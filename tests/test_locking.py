import asyncio

import pytest

from app.core.exceptions import LockAcquisitionError
from app.services.lock_manager import SkuLock, lock_key


async def test_acquires_and_releases_lock(redis, scripts, settings):
    async with SkuLock(redis, scripts.release_lock, "JKT-BLK-MED", settings):
        assert await redis.get(lock_key("JKT-BLK-MED")) is not None

    assert await redis.get(lock_key("JKT-BLK-MED")) is None


async def test_second_holder_times_out(redis, scripts, settings):
    await redis.set(lock_key("JKT-BLK-MED"), "other-owner")

    with pytest.raises(LockAcquisitionError):
        async with SkuLock(redis, scripts.release_lock, "JKT-BLK-MED", settings):
            pass


async def test_release_ignores_foreign_token(redis, scripts):
    await redis.set(lock_key("JKT-BLK-MED"), "owner-a")

    await scripts.release_lock(keys=[lock_key("JKT-BLK-MED")], args=["owner-b"])

    assert await redis.get(lock_key("JKT-BLK-MED")) == "owner-a"


async def test_lock_auto_expires_after_ttl(redis, scripts):
    await redis.set(lock_key("JKT-BLK-MED"), "crashed-owner", px=50)

    await asyncio.sleep(0.1)

    assert await redis.get(lock_key("JKT-BLK-MED")) is None
