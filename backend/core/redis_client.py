"""
Redis 客户端 - 支持有/无 Redis 两种模式
无 Redis 时降级为内存字典缓存（仅适合开发/测试）
"""
import json
import time
from typing import Any, Optional

_redis_client = None
_redis_available = False

# 内存缓存降级方案
_memory_cache: dict = {}


async def init_redis():
    """初始化 Redis，失败时降级到内存缓存"""
    global _redis_client, _redis_available
    try:
        import aioredis
        from core.config import settings
        _redis_client = aioredis.from_url(
            settings.REDIS_URL,
            encoding="utf-8",
            decode_responses=True,
            socket_connect_timeout=2,
        )
        await _redis_client.ping()
        _redis_available = True
        print("✅ Redis 连接成功")
    except Exception as e:
        print(f"⚠️  Redis 连接失败（{e}），降级为内存缓存模式")
        _redis_client = None
        _redis_available = False


async def cache_get(key: str) -> Optional[Any]:
    """从缓存获取数据"""
    if _redis_available and _redis_client:
        try:
            val = await _redis_client.get(key)
            return json.loads(val) if val else None
        except Exception:
            pass

    # 内存缓存降级
    entry = _memory_cache.get(key)
    if entry:
        if entry["expires_at"] > time.time():
            return entry["value"]
        else:
            del _memory_cache[key]
    return None


async def cache_set(key: str, value: Any, expire: int = 60):
    """写入缓存"""
    if _redis_available and _redis_client:
        try:
            await _redis_client.setex(key, expire, json.dumps(value, default=str))
            return
        except Exception:
            pass

    # 内存缓存降级
    _memory_cache[key] = {
        "value": value,
        "expires_at": time.time() + expire,
    }


async def cache_delete(key: str):
    """删除缓存"""
    if _redis_available and _redis_client:
        try:
            await _redis_client.delete(key)
            return
        except Exception:
            pass
    _memory_cache.pop(key, None)


async def publish(channel: str, message: Any):
    """Pub/Sub 发布消息（无 Redis 时跳过）"""
    if _redis_available and _redis_client:
        try:
            await _redis_client.publish(channel, json.dumps(message, default=str))
        except Exception:
            pass


def is_redis_available() -> bool:
    return _redis_available
