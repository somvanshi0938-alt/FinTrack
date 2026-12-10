"""Redis cache and rate-limit store with seamless in-memory fallback for standalone local dev."""

import json
import threading
import time
from typing import Any, Optional

import redis

from app.core.config import get_settings


class CacheBackend:
    """Thread-safe cache supporting Redis with automatic local in-memory fallback."""

    def __init__(self) -> None:
        self._settings = get_settings()
        self._lock = threading.Lock()
        self._memory: dict[str, tuple[str, float]] = {}
        self._rate_counts: dict[str, tuple[int, float]] = {}
        self._client: Optional[redis.Redis] = None
        self._redis_available: Optional[bool] = None

    def _get_redis(self) -> Optional[redis.Redis]:
        if self._redis_available is False:
            return None
        if self._client is None:
            try:
                client = redis.Redis.from_url(
                    self._settings.REDIS_URL,
                    decode_responses=True,
                    socket_connect_timeout=0.5,
                    socket_timeout=0.5,
                )
                client.ping()
                self._client = client
                self._redis_available = True
            except Exception:
                self._redis_available = False
                return None
        return self._client

    def ping(self) -> str:
        client = self._get_redis()
        if client is not None:
            try:
                client.ping()
                return "redis"
            except Exception:
                self._redis_available = False
        return "memory-fallback"

    def get_json(self, key: str) -> Optional[Any]:
        client = self._get_redis()
        if client is not None:
            try:
                raw = client.get(key)
                return json.loads(raw) if raw else None
            except Exception:
                pass
        with self._lock:
            entry = self._memory.get(key)
            if not entry:
                return None
            raw, expires_at = entry
            if expires_at and time.time() > expires_at:
                del self._memory[key]
                return None
            return json.loads(raw)

    def set_json(self, key: str, value: Any, ttl_seconds: int = 60) -> None:
        encoded = json.dumps(value, default=str)
        client = self._get_redis()
        if client is not None:
            try:
                client.setex(key, ttl_seconds, encoded)
                return
            except Exception:
                pass
        with self._lock:
            self._memory[key] = (encoded, time.time() + ttl_seconds)

    def invalidate_prefix(self, prefix: str) -> None:
        client = self._get_redis()
        if client is not None:
            try:
                keys = list(client.scan_iter(match=f"{prefix}*"))
                if keys:
                    client.delete(*keys)
            except Exception:
                pass
        with self._lock:
            stale = [k for k in self._memory if k.startswith(prefix)]
            for k in stale:
                del self._memory[k]

    def check_rate_limit(self, identifier: str, limit: int, window_seconds: int = 60) -> bool:
        """Return True if request is allowed, False if rate limit exceeded."""
        key = f"rl:{identifier}"
        client = self._get_redis()
        if client is not None:
            try:
                pipe = client.pipeline()
                pipe.incr(key)
                pipe.expire(key, window_seconds)
                count, _ = pipe.execute()
                return int(count) <= limit
            except Exception:
                pass
        now = time.time()
        with self._lock:
            count, reset_at = self._rate_counts.get(key, (0, now + window_seconds))
            if now > reset_at:
                count = 0
                reset_at = now + window_seconds
            count += 1
            self._rate_counts[key] = (count, reset_at)
            return count <= limit


cache = CacheBackend()
