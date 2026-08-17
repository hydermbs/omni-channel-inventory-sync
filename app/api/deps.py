from fastapi import Request

from app.config import get_settings
from app.services.inventory_service import InventoryService


def get_inventory_service(request: Request) -> InventoryService:
    return InventoryService(
        redis=request.app.state.redis,
        scripts=request.app.state.scripts,
        settings=get_settings(),
    )
