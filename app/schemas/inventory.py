from datetime import datetime

from pydantic import BaseModel, Field, field_validator


class PosDecrementRequest(BaseModel):
    transaction_id: str = Field(min_length=1)
    store_id: str = Field(min_length=1)
    sku: str = Field(min_length=1)
    quantity_change: int
    timestamp: datetime

    @field_validator("quantity_change")
    @classmethod
    def must_be_negative(cls, value: int) -> int:
        if value >= 0:
            raise ValueError("quantity_change must be negative for a decrement")
        return value


class PosDecrementResponse(BaseModel):
    status: str = "success"
    sku: str
    new_local_stock: int
    sync_task_id: str
    message: str = "Stock decremented locally; external sync queued."


class EcommerceOrderWebhook(BaseModel):
    transaction_id: str = Field(min_length=1)
    sku: str = Field(min_length=1)
    quantity: int = Field(gt=0)
    timestamp: datetime


class EcommerceWebhookResponse(BaseModel):
    status: str = "acknowledged"
    sku: str
    new_local_stock: int
