import pytest

from app.core.exceptions import ShopifyDispatchError, ShopifyRateLimitError
from app.workers.tasks import ensure_group, process_entry


class FakeShopify:
    def __init__(self, error: Exception | None = None) -> None:
        self._error = error
        self.calls: list[tuple[int, int]] = []

    async def set_inventory_level(self, inventory_item_id: int, available: int) -> None:
        self.calls.append((inventory_item_id, available))
        if self._error is not None:
            raise self._error


async def _claim_one(redis, settings):
    batch = await redis.xreadgroup(
        settings.consumer_group, settings.consumer_name, {settings.sync_stream: ">"}, count=1
    )
    _stream, entries = batch[0]
    return entries[0]


async def test_successful_dispatch_acks_entry(redis, settings):
    await ensure_group(redis, settings)
    await redis.xadd(settings.sync_stream, {"sku": "JKT-BLK-MED", "available": 4, "retries": 0})
    entry_id, fields = await _claim_one(redis, settings)
    shopify = FakeShopify()

    await process_entry(redis, shopify, settings, entry_id, fields)

    assert shopify.calls == [(0, 4)]
    pending = await redis.xpending(settings.sync_stream, settings.consumer_group)
    assert pending["pending"] == 0


async def test_dispatch_failure_requeues_with_incremented_retries(redis, settings):
    await ensure_group(redis, settings)
    await redis.xadd(settings.sync_stream, {"sku": "JKT-BLK-MED", "available": 4, "retries": 0})
    entry_id, fields = await _claim_one(redis, settings)
    shopify = FakeShopify(ShopifyDispatchError("boom"))

    await process_entry(redis, shopify, settings, entry_id, fields)

    _next_id, requeued = await _claim_one(redis, settings)
    assert requeued["retries"] == "1"


async def test_rate_limit_requeues(redis, settings):
    await ensure_group(redis, settings)
    await redis.xadd(settings.sync_stream, {"sku": "JKT-BLK-MED", "available": 4, "retries": 0})
    entry_id, fields = await _claim_one(redis, settings)
    shopify = FakeShopify(ShopifyRateLimitError(0.01))

    await process_entry(redis, shopify, settings, entry_id, fields)

    _next_id, requeued = await _claim_one(redis, settings)
    assert requeued["retries"] == "1"


async def test_exhausted_retries_go_to_dlq(redis, settings):
    await ensure_group(redis, settings)
    fields = {"sku": "JKT-BLK-MED", "available": "4", "retries": str(settings.max_sync_retries)}
    await redis.xadd(settings.sync_stream, fields)
    entry_id, claimed = await _claim_one(redis, settings)
    shopify = FakeShopify(ShopifyDispatchError("permanent"))

    await process_entry(redis, shopify, settings, entry_id, claimed)

    dlq_entries = await redis.xrange(settings.dlq_stream)
    assert len(dlq_entries) == 1
    assert dlq_entries[0][1]["reason"] == "permanent"
