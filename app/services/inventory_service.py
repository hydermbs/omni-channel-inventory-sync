from redis.asyncio import Redis

from app.config import Settings
from app.core.exceptions import (
    DuplicateInFlightError,
    InsufficientStockError,
    UnknownSkuError,
)
from app.core.scripts import STOCK_INSUFFICIENT, STOCK_MISSING, RedisScripts
from app.schemas.inventory import (
    EcommerceOrderWebhook,
    EcommerceWebhookResponse,
    PosDecrementRequest,
    PosDecrementResponse,
)
from app.services import idempotency
from app.services.lock_manager import SkuLock


def stock_key(sku: str) -> str:
    return f"stock:{sku}"


class InventoryService:
    """Orchestrates idempotent, lock-guarded stock mutations and async sync dispatch."""

    def __init__(self, redis: Redis, scripts: RedisScripts, settings: Settings) -> None:
        self._redis = redis
        self._scripts = scripts
        self._settings = settings

    async def seed_stock(self, sku: str, quantity: int) -> None:
        await self._redis.set(stock_key(sku), quantity)

    async def get_stock(self, sku: str) -> int | None:
        value = await self._redis.get(stock_key(sku))
        return None if value is None else int(value)

    async def process_pos_decrement(
        self, request: PosDecrementRequest, idempotency_key: str
    ) -> PosDecrementResponse:
        cached = await idempotency.reserve(
            self._redis, idempotency_key, self._settings.idempotency_ttl_seconds
        )
        if cached is not None:
            if cached.get("__in_flight__"):
                raise DuplicateInFlightError("transaction already being processed")
            return PosDecrementResponse(**cached)

        try:
            response = await self._decrement_and_enqueue(request)
        except Exception:
            await idempotency.release(self._redis, idempotency_key)
            raise

        await idempotency.store_result(
            self._redis, idempotency_key, response.model_dump(), self._settings.idempotency_ttl_seconds
        )
        return response

    async def _decrement_and_enqueue(self, request: PosDecrementRequest) -> PosDecrementResponse:
        quantity = abs(request.quantity_change)
        async with SkuLock(self._redis, self._scripts.release_lock, request.sku, self._settings):
            new_stock = await self._atomic_decrement(request.sku, quantity)
            task_id = await self._enqueue_sync(request.sku, new_stock)
        return PosDecrementResponse(sku=request.sku, new_local_stock=new_stock, sync_task_id=task_id)

    async def apply_ecommerce_webhook(self, webhook: EcommerceOrderWebhook) -> EcommerceWebhookResponse:
        async with SkuLock(self._redis, self._scripts.release_lock, webhook.sku, self._settings):
            new_stock = await self._atomic_decrement(webhook.sku, webhook.quantity)
        return EcommerceWebhookResponse(sku=webhook.sku, new_local_stock=new_stock)

    async def _atomic_decrement(self, sku: str, quantity: int) -> int:
        result = await self._scripts.decrement_stock(keys=[stock_key(sku)], args=[quantity])
        result = int(result)
        if result == STOCK_MISSING:
            raise UnknownSkuError(f"unknown sku {sku}")
        if result == STOCK_INSUFFICIENT:
            raise InsufficientStockError(f"insufficient stock for {sku}")
        return result

    async def _enqueue_sync(self, sku: str, available: int) -> str:
        return await self._redis.xadd(
            self._settings.sync_stream,
            {"sku": sku, "available": available, "retries": 0},
        )
