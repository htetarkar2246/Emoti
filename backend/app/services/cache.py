import asyncio
import json
import time
from collections.abc import AsyncGenerator

from redis.asyncio import Redis
from redis.exceptions import ConnectionError as RedisConnectionError, TimeoutError as RedisTimeoutError

from app.core.config import settings

redis_client = Redis.from_url(
    settings.REDIS_URL,
    decode_responses=True,
    socket_connect_timeout=0.35,
    socket_timeout=0.35,
    health_check_interval=15,
    retry_on_timeout=True,
)

_fallback_kv: dict[str, tuple[float, str]] = {}
_fallback_counter: dict[str, int] = {}
_redis_unavailable_until = 0.0
_REDIS_RETRY_COOLDOWN_SECONDS = 20.0
_REDIS_RETRIES = 2


def _fallback_setex(key: str, ttl_seconds: int, value: str) -> None:
    _fallback_kv[key] = (time.time() + ttl_seconds, value)


def _fallback_get(key: str) -> str | None:
    item = _fallback_kv.get(key)
    if not item:
        return None
    expire_at, value = item
    if time.time() > expire_at:
        _fallback_kv.pop(key, None)
        return None
    return value


async def _with_retry(op):
    global _redis_unavailable_until
    if time.time() < _redis_unavailable_until:
        raise RedisConnectionError("Redis temporarily unavailable")

    last_exc: Exception | None = None
    for attempt in range(_REDIS_RETRIES):
        try:
            return await op()
        except (RedisConnectionError, RedisTimeoutError) as exc:
            last_exc = exc
            _redis_unavailable_until = time.time() + _REDIS_RETRY_COOLDOWN_SECONDS
            # Drop stale sockets in pool and back off briefly before retry.
            try:
                await redis_client.connection_pool.disconnect()
            except Exception:
                pass
            if attempt < (_REDIS_RETRIES - 1):
                await asyncio.sleep(0.05 * (attempt + 1))
    if last_exc:
        raise last_exc


async def get_redis() -> AsyncGenerator[Redis]:
    yield redis_client


async def store_pre_auth(token: str, user_id: int) -> None:
    key = f"preauth:{token}"
    try:
        await _with_retry(lambda: redis_client.setex(key, 300, str(user_id)))
    except (RedisConnectionError, RedisTimeoutError):
        _fallback_setex(key, 300, str(user_id))


async def get_pre_auth_user(token: str) -> int | None:
    key = f"preauth:{token}"
    try:
        value = await _with_retry(lambda: redis_client.get(key))
    except (RedisConnectionError, RedisTimeoutError):
        value = _fallback_get(key)
    return int(value) if value else None


async def mark_liveness_ok(token: str) -> None:
    key = f"liveness:{token}"
    try:
        await _with_retry(lambda: redis_client.setex(key, 300, "1"))
    except (RedisConnectionError, RedisTimeoutError):
        _fallback_setex(key, 300, "1")


async def is_liveness_ok(token: str) -> bool:
    key = f"liveness:{token}"
    try:
        return (await _with_retry(lambda: redis_client.get(key))) == "1"
    except (RedisConnectionError, RedisTimeoutError):
        return _fallback_get(key) == "1"


async def store_control_token(session_id: int, token: str, ttl_seconds: int) -> None:
    key = f"control:{session_id}:{token}"
    try:
        await _with_retry(lambda: redis_client.setex(key, ttl_seconds, "1"))
    except (RedisConnectionError, RedisTimeoutError):
        _fallback_setex(key, ttl_seconds, "1")


async def is_control_token_valid(session_id: int, token: str) -> bool:
    key = f"control:{session_id}:{token}"
    try:
        return (await _with_retry(lambda: redis_client.get(key))) == "1"
    except (RedisConnectionError, RedisTimeoutError):
        return _fallback_get(key) == "1"


async def rate_limit(key: str, per_seconds: int, max_requests: int) -> bool:
    now = int(time.time())
    bucket_key = f"ratelimit:{key}:{now // per_seconds}"
    try:
        count = await _with_retry(lambda: redis_client.incr(bucket_key))
        if count == 1:
            await _with_retry(lambda: redis_client.expire(bucket_key, per_seconds))
        return count <= max_requests
    except (RedisConnectionError, RedisTimeoutError):
        # In-memory fallback bucket; key is already time-windowed.
        _fallback_counter[bucket_key] = _fallback_counter.get(bucket_key, 0) + 1
        return _fallback_counter[bucket_key] <= max_requests


async def save_robot_telemetry(payload: dict) -> None:
    key = "robot:last_telemetry"
    body = json.dumps(payload)
    try:
        await _with_retry(lambda: redis_client.set(key, body, ex=60))
    except (RedisConnectionError, RedisTimeoutError):
        _fallback_setex(key, 60, body)


async def get_robot_telemetry() -> dict:
    key = "robot:last_telemetry"
    try:
        payload = await _with_retry(lambda: redis_client.get(key))
    except (RedisConnectionError, RedisTimeoutError):
        payload = _fallback_get(key)
    if not payload:
        return {"status": "unknown"}
    return json.loads(payload)


async def save_robot_command(robot_id: str, payload: dict) -> None:
    key = f"robot:command:{robot_id}"
    body = json.dumps(payload)
    try:
        await _with_retry(lambda: redis_client.set(key, body, ex=settings.CONTROL_COMMAND_TTL_SECONDS))
    except (RedisConnectionError, RedisTimeoutError):
        _fallback_setex(key, settings.CONTROL_COMMAND_TTL_SECONDS, body)


async def get_robot_command(robot_id: str) -> dict | None:
    key = f"robot:command:{robot_id}"
    try:
        payload = await _with_retry(lambda: redis_client.get(key))
    except (RedisConnectionError, RedisTimeoutError):
        payload = _fallback_get(key)
    if not payload:
        return None
    return json.loads(payload)
