class SyncEngineError(Exception):
    """Base class for domain errors surfaced to API clients."""

    status_code = 500
    code = "internal_error"


class LockAcquisitionError(SyncEngineError):
    status_code = 423
    code = "lock_unavailable"


class UnknownSkuError(SyncEngineError):
    status_code = 404
    code = "unknown_sku"


class InsufficientStockError(SyncEngineError):
    status_code = 409
    code = "insufficient_stock"


class DuplicateInFlightError(SyncEngineError):
    status_code = 409
    code = "duplicate_in_flight"


class ShopifyRateLimitError(Exception):
    """Raised when Shopify returns 429; carries the retry delay it requested."""

    def __init__(self, retry_after_seconds: float) -> None:
        super().__init__("shopify rate limited")
        self.retry_after_seconds = retry_after_seconds


class ShopifyDispatchError(Exception):
    """Raised when a Shopify dispatch fails for a non-rate-limit reason."""
