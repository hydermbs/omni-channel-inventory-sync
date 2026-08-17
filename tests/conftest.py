import fakeredis.aioredis
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app.config import Settings
from app.core.scripts import RedisScripts
from app.main import create_app
from app.services.inventory_service import InventoryService


@pytest.fixture
def settings() -> Settings:
    return Settings(shopify_mock=True, lock_acquire_timeout_ms=500)


@pytest_asyncio.fixture
async def redis():
    client = fakeredis.aioredis.FakeRedis(decode_responses=True)
    await client.flushall()
    yield client
    await client.aclose()


@pytest.fixture
def scripts(redis) -> RedisScripts:
    return RedisScripts(redis)


@pytest.fixture
def service(redis, scripts, settings) -> InventoryService:
    return InventoryService(redis, scripts, settings)


@pytest_asyncio.fixture
async def client(redis, scripts):
    app = create_app()
    app.state.redis = redis
    app.state.scripts = scripts
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as http_client:
        yield http_client
