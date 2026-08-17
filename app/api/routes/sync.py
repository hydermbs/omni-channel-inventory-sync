from fastapi import APIRouter, Depends, Header

from app.api.deps import get_inventory_service
from app.schemas.inventory import (
    EcommerceOrderWebhook,
    EcommerceWebhookResponse,
    PosDecrementRequest,
    PosDecrementResponse,
)
from app.services.inventory_service import InventoryService

router = APIRouter(prefix="/api/v1/sync", tags=["sync"])


def _idempotency_key(header_key: str | None, transaction_id: str) -> str:
    return header_key or transaction_id


@router.post("/pos-decrement", response_model=PosDecrementResponse)
async def pos_decrement(
    request: PosDecrementRequest,
    service: InventoryService = Depends(get_inventory_service),
    x_idempotency_key: str | None = Header(default=None),
) -> PosDecrementResponse:
    key = _idempotency_key(x_idempotency_key, request.transaction_id)
    return await service.process_pos_decrement(request, key)


@router.post("/ecommerce-order-webhook", response_model=EcommerceWebhookResponse)
async def ecommerce_order_webhook(
    webhook: EcommerceOrderWebhook,
    service: InventoryService = Depends(get_inventory_service),
) -> EcommerceWebhookResponse:
    return await service.apply_ecommerce_webhook(webhook)
