from redis.asyncio import Redis

from app.config import Settings


def create_redis(settings: Settings) -> Redis:
    """Build a single shared async Redis client with string decoding enabled."""
    return Redis.from_url(settings.redis_url, decode_responses=True)
