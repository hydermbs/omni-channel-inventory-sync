from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration loaded from environment variables."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    redis_url: str = "redis://localhost:6379/0"

    lock_ttl_ms: int = 2500
    lock_acquire_timeout_ms: int = 1000
    lock_retry_delay_ms: int = 20

    idempotency_ttl_seconds: int = 86_400

    sync_stream: str = "inventory_sync_stream"
    dlq_stream: str = "inventory_sync_dlq"
    consumer_group: str = "sync_workers"
    consumer_name: str = "worker_1"
    worker_block_ms: int = 5000
    worker_batch_size: int = 16

    max_sync_retries: int = 3
    backoff_base_ms: int = 100

    shopify_mock: bool = True
    shopify_base_url: str = "https://example.myshopify.com"
    shopify_access_token: str = ""
    shopify_location_id: int = 0
    shopify_timeout_ms: int = 250


@lru_cache
def get_settings() -> Settings:
    return Settings()
