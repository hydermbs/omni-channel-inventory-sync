import asyncio

from app.services.inventory_service import stock_key


def _pos_payload(transaction_id: str, sku: str = "JKT-BLK-MED", quantity_change: int = -1) -> dict:
    return {
        "transaction_id": transaction_id,
        "store_id": "store_01_khi",
        "sku": sku,
        "quantity_change": quantity_change,
        "timestamp": "2026-08-17T12:00:00Z",
    }


async def test_pos_decrement_success(client, redis):
    await redis.set(stock_key("JKT-BLK-MED"), 5)

    response = await client.post("/api/v1/sync/pos-decrement", json=_pos_payload("tx_1"))

    assert response.status_code == 200
    body = response.json()
    assert body["new_local_stock"] == 4
    assert body["sync_task_id"]


async def test_pos_decrement_unknown_sku_returns_404(client):
    response = await client.post("/api/v1/sync/pos-decrement", json=_pos_payload("tx_2", sku="NOPE"))

    assert response.status_code == 404
    assert response.json()["code"] == "unknown_sku"


async def test_pos_decrement_insufficient_stock_returns_409(client, redis):
    await redis.set(stock_key("JKT-BLK-MED"), 0)

    response = await client.post("/api/v1/sync/pos-decrement", json=_pos_payload("tx_3"))

    assert response.status_code == 409
    assert response.json()["code"] == "insufficient_stock"


async def test_positive_quantity_change_is_rejected(client):
    response = await client.post("/api/v1/sync/pos-decrement", json=_pos_payload("tx_4", quantity_change=1))

    assert response.status_code == 422


async def test_concurrent_purchases_never_oversell(client, redis):
    await redis.set(stock_key("JKT-BLK-MED"), 1)

    payloads = [_pos_payload(f"tx_race_{i}") for i in range(20)]
    responses = await asyncio.gather(
        *(client.post("/api/v1/sync/pos-decrement", json=payload) for payload in payloads)
    )

    statuses = [r.status_code for r in responses]
    assert statuses.count(200) == 1
    assert statuses.count(409) == 19
    assert int(await redis.get(stock_key("JKT-BLK-MED"))) == 0


async def test_ecommerce_webhook_decrements_snapshot(client, redis):
    await redis.set(stock_key("JKT-BLK-MED"), 3)

    response = await client.post(
        "/api/v1/sync/ecommerce-order-webhook",
        json={"transaction_id": "web_1", "sku": "JKT-BLK-MED", "quantity": 1, "timestamp": "2026-08-17T12:00:00Z"},
    )

    assert response.status_code == 200
    assert response.json()["new_local_stock"] == 2


async def test_health_reports_ok(client):
    response = await client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"
