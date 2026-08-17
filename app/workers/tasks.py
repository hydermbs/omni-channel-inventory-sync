import asyncio

from redis.asyncio import Redis
from redis.exceptions import ResponseError

from app.config import Settings, get_settings
from app.core.exceptions import ShopifyDispatchError, ShopifyRateLimitError
from app.core.redis import create_redis
from app.services.shopify_client import ShopifyClient
from app.workers.dlq_handler import push_to_dlq


async def ensure_group(redis: Redis, settings: Settings) -> None:
    try:
        await redis.xgroup_create(settings.sync_stream, settings.consumer_group, id="0", mkstream=True)
    except ResponseError as exc:
        if "BUSYGROUP" not in str(exc):
            raise


def _backoff_seconds(retries: int, base_ms: int) -> float:
    return (base_ms / 1000) * (2**retries)


async def _resolve_inventory_item_id(redis: Redis, sku: str) -> int:
    raw = await redis.get(f"shopify_item:{sku}")
    return int(raw) if raw is not None else 0


async def _requeue_or_deadletter(
    redis: Redis, settings: Settings, fields: dict, retries: int, delay_seconds: float, reason: str
) -> None:
    if retries >= settings.max_sync_retries:
        await push_to_dlq(redis, settings, fields, reason)
        return
    await asyncio.sleep(delay_seconds)
    await redis.xadd(settings.sync_stream, {**fields, "retries": retries + 1})


async def process_entry(
    redis: Redis, shopify: ShopifyClient, settings: Settings, entry_id: str, fields: dict
) -> None:
    """Dispatch one sync task; on failure requeue with backoff or dead-letter it."""
    retries = int(fields.get("retries", 0))
    try:
        item_id = await _resolve_inventory_item_id(redis, fields["sku"])
        await shopify.set_inventory_level(item_id, int(fields["available"]))
    except ShopifyRateLimitError as exc:
        await _requeue_or_deadletter(redis, settings, fields, retries, exc.retry_after_seconds, "rate_limited")
    except ShopifyDispatchError as exc:
        delay = _backoff_seconds(retries, settings.backoff_base_ms)
        await _requeue_or_deadletter(redis, settings, fields, retries, delay, str(exc))
    finally:
        await redis.xack(settings.sync_stream, settings.consumer_group, entry_id)


async def _read_batch(redis: Redis, settings: Settings) -> list:
    return await redis.xreadgroup(
        settings.consumer_group,
        settings.consumer_name,
        {settings.sync_stream: ">"},
        count=settings.worker_batch_size,
        block=settings.worker_block_ms,
    )


async def run_worker(redis: Redis, shopify: ShopifyClient, settings: Settings, stop: asyncio.Event) -> None:
    await ensure_group(redis, settings)
    while not stop.is_set():
        batch = await _read_batch(redis, settings)
        for _stream, entries in batch:
            for entry_id, fields in entries:
                await process_entry(redis, shopify, settings, entry_id, fields)


async def main() -> None:
    settings = get_settings()
    redis = create_redis(settings)
    shopify = ShopifyClient(settings)
    stop = asyncio.Event()
    try:
        await run_worker(redis, shopify, settings, stop)
    finally:
        await redis.aclose()


if __name__ == "__main__":
    asyncio.run(main())
