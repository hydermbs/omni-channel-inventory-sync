from app.services.inventory_service import stock_key


def _payload(transaction_id: str) -> dict:
    return {
        "transaction_id": transaction_id,
        "store_id": "store_01_khi",
        "sku": "JKT-BLK-MED",
        "quantity_change": -1,
        "timestamp": "2026-08-17T12:00:00Z",
    }


async def test_duplicate_transaction_decrements_once(client, redis):
    await redis.set(stock_key("JKT-BLK-MED"), 5)

    responses = [
        await client.post("/api/v1/sync/pos-decrement", json=_payload("tx_dupe")) for _ in range(3)
    ]

    assert all(r.status_code == 200 for r in responses)
    assert all(r.json()["new_local_stock"] == 4 for r in responses)
    assert int(await redis.get(stock_key("JKT-BLK-MED"))) == 4


async def test_failed_transaction_releases_reservation(client, redis):
    await redis.set(stock_key("JKT-BLK-MED"), 0)

    first = await client.post("/api/v1/sync/pos-decrement", json=_payload("tx_retry"))
    assert first.status_code == 409

    await redis.set(stock_key("JKT-BLK-MED"), 5)
    second = await client.post("/api/v1/sync/pos-decrement", json=_payload("tx_retry"))

    assert second.status_code == 200
    assert second.json()["new_local_stock"] == 4
