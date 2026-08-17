import httpx

from app.config import Settings
from app.core.exceptions import ShopifyDispatchError, ShopifyRateLimitError


class ShopifyClient:
    """Dispatches inventory levels to Shopify's Admin API.

    When ``shopify_mock`` is enabled the network call is skipped so the engine
    runs end-to-end without real store credentials. Real mode maps failures to
    ``ShopifyRateLimitError`` (429, honoring Retry-After) or ``ShopifyDispatchError``.
    """

    def __init__(self, settings: Settings, client: httpx.AsyncClient | None = None) -> None:
        self._settings = settings
        self._client = client

    @property
    def _endpoint(self) -> str:
        base = self._settings.shopify_base_url.rstrip("/")
        return f"{base}/admin/api/2024-01/inventory_levels/set.json"

    async def set_inventory_level(self, inventory_item_id: int, available: int) -> None:
        if self._settings.shopify_mock:
            return
        if self._client is None:
            raise ShopifyDispatchError("shopify client not configured")

        payload = {
            "location_id": self._settings.shopify_location_id,
            "inventory_item_id": inventory_item_id,
            "available": available,
        }
        headers = {"X-Shopify-Access-Token": self._settings.shopify_access_token}
        timeout = self._settings.shopify_timeout_ms / 1000

        try:
            response = await self._client.post(self._endpoint, json=payload, headers=headers, timeout=timeout)
        except httpx.TimeoutException as exc:
            raise ShopifyDispatchError("shopify request timed out") from exc
        except httpx.HTTPError as exc:
            raise ShopifyDispatchError("shopify request failed") from exc

        if response.status_code == 429:
            raise ShopifyRateLimitError(_parse_retry_after(response))
        if response.status_code >= 400:
            raise ShopifyDispatchError(f"shopify responded {response.status_code}")


def _parse_retry_after(response: httpx.Response) -> float:
    raw = response.headers.get("Retry-After", "")
    try:
        return max(0.0, float(raw))
    except ValueError:
        return 1.0
