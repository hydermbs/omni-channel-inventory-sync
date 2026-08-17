from redis.asyncio import Redis
from redis.commands.core import AsyncScript

# Deletes the lock key only if the caller still owns the token (atomic check-and-delete).
_RELEASE_LOCK_LUA = """
if redis.call("get", KEYS[1]) == ARGV[1] then
    return redis.call("del", KEYS[1])
end
return 0
"""

# Guarded decrement. Returns:
#   -1  key missing (unknown SKU)
#   -2  insufficient stock
#   >=0 new stock level after decrement
_DECREMENT_STOCK_LUA = """
local current = redis.call("get", KEYS[1])
if current == false then
    return -1
end
local quantity = tonumber(ARGV[1])
if tonumber(current) < quantity then
    return -2
end
return redis.call("decrby", KEYS[1], quantity)
"""

STOCK_MISSING = -1
STOCK_INSUFFICIENT = -2


class RedisScripts:
    """Registers Lua scripts once and exposes them as callables (EVALSHA with fallback)."""

    def __init__(self, redis: Redis) -> None:
        self.release_lock: AsyncScript = redis.register_script(_RELEASE_LOCK_LUA)
        self.decrement_stock: AsyncScript = redis.register_script(_DECREMENT_STOCK_LUA)
