# Real-Time Omnichannel Inventory Sync Engine

Event-driven inventory synchronization that eliminates omnichannel double-selling. A POS
checkout atomically decrements local stock under a per-SKU distributed lock and enqueues an
async task that pushes the new level to Shopify — no cron latency window, no oversell.

## Why

Batch/cron syncs (every 15–60 min) leave a window where the last unit of a SKU can be sold in
store **and** online. This engine closes that window: stock mutations are atomic, idempotent,
and dispatched to the e-commerce channel in the background with retries and a dead-letter queue.

## Architecture

```
POST /api/v1/sync/pos-decrement
  1. Idempotency claim   SET NX idem:{txn} (24h TTL)
  2. Acquire SKU lock    SET NX lock:inventory:{sku} = token (PX 2500ms)
  3. Atomic decrement    Lua: guard stock >= qty, then DECRBY   <- correctness guarantee
  4. Enqueue sync task   XADD inventory_sync_stream
  5. Release lock (owner-checked Lua) -> 200 OK

Worker (separate process)
  XREADGROUP inventory_sync_stream
    -> ShopifyClient.set_inventory_level()   (250ms timeout)
    -> 429: honor Retry-After, exp backoff, requeue (max 3)
    -> exhausted / hard failure: XADD inventory_sync_dlq
```

Stock counts live in Redis (atomic Lua). The Shopify adapter is **pluggable** — with
`SHOPIFY_MOCK=true` (default) it runs end-to-end without real credentials.

## Run

```bash
cp .env.example .env
docker-compose up --build      # redis + api (:8000) + worker
curl localhost:8000/health
```

Seed and exercise a SKU:

```bash
# seed stock=1 directly in Redis
docker-compose exec redis redis-cli SET stock:JKT-BLK-MED 1

curl -X POST localhost:8000/api/v1/sync/pos-decrement \
  -H 'Content-Type: application/json' \
  -d '{"transaction_id":"tx_1","store_id":"store_01_khi","sku":"JKT-BLK-MED","quantity_change":-1,"timestamp":"2026-08-17T12:00:00Z"}'
```

## Local development

```bash
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload          # API
python -m app.workers.tasks            # worker (separate shell)
```

## Tests

```bash
pytest        # uses fakeredis — no live Redis required
```

Coverage includes the four acceptance criteria: concurrent N=1 race (exactly one success),
idempotent replay (decrement once), lock TTL auto-release, and worker dispatch → retry → DLQ.

## Layout

```
app/
  api/routes/    sync + health endpoints
  core/          redis client, Lua scripts, domain exceptions
  services/      lock_manager, inventory_service, idempotency, shopify_client
  workers/       tasks (stream consumer), dlq_handler
  schemas/       pydantic request/response models
tests/           locking, sync endpoints, idempotency, worker
```

## Idempotency & keys

- Idempotency key: `X-Idempotency-Key` header, else the request `transaction_id`.
- `SHOPIFY_MOCK=false` requires `SHOPIFY_BASE_URL`, `SHOPIFY_ACCESS_TOKEN`, `SHOPIFY_LOCATION_ID`,
  and a per-SKU `shopify_item:{sku}` → `inventory_item_id` mapping in Redis.
