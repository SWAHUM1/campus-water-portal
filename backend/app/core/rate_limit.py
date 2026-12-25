import math
import threading
import time
from collections import deque
from uuid import uuid4

from app.core.config import get_settings
from app.core.errors import AppError

_settings = get_settings()

RETRY_AFTER_SCRIPT = """
local key = KEYS[1]
local now = tonumber(ARGV[1])
local window = tonumber(ARGV[2])
local limit = tonumber(ARGV[3])
redis.call('ZREMRANGEBYSCORE', key, '-inf', now - window)
local count = redis.call('ZCARD', key)
if count < limit then
  return 0
end
local oldest = redis.call('ZRANGE', key, 0, 0, 'WITHSCORES')
if #oldest == 0 then
  return 1
end
local retry = window - (now - tonumber(oldest[2]))
if retry < 1 then
  retry = 1
end
return math.ceil(retry)
"""

HIT_SCRIPT = """
local key = KEYS[1]
local now = tonumber(ARGV[1])
local window = tonumber(ARGV[2])
local member = ARGV[3]
redis.call('ZREMRANGEBYSCORE', key, '-inf', now - window)
redis.call('ZADD', key, now, member)
redis.call('EXPIRE', key, window + 1)
return 1
"""


class SlidingWindowLimiter:
    def __init__(self, limit: int, window_seconds: int) -> None:
        self.limit = max(1, limit)
        self.window_seconds = max(1, window_seconds)
        self._events: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def _prune(self, events: deque[float], now: float) -> None:
        cutoff = now - self.window_seconds
        while events and events[0] <= cutoff:
            events.popleft()

    def retry_after(self, key: str) -> int | None:
        now = time.monotonic()
        with self._lock:
            events = self._events.setdefault(key, deque())
            self._prune(events, now)
            if len(events) < self.limit:
                return None
            return max(1, math.ceil(self.window_seconds - (now - events[0])))

    def hit(self, key: str) -> None:
        now = time.monotonic()
        with self._lock:
            events = self._events.setdefault(key, deque())
            self._prune(events, now)
            events.append(now)

    def reset(self, key: str | None = None) -> None:
        with self._lock:
            if key is None:
                self._events.clear()
            else:
                self._events.pop(key, None)


class RedisSlidingWindowLimiter:
    """Sliding-window limiter shared across processes via Redis sorted sets."""

    def __init__(self, name: str, limit: int, window_seconds: int, url: str) -> None:
        try:
            import redis
        except ImportError as exc:  # pragma: no cover - dependency is installed in production
            raise RuntimeError("redis package is required for the shared rate limiter") from exc

        self.limit = max(1, limit)
        self.window_seconds = max(1, window_seconds)
        self._prefix = f"cwp:rate:{name}"
        self._client = redis.Redis.from_url(
            url,
            decode_responses=True,
            socket_timeout=2.0,
            socket_connect_timeout=2.0,
            health_check_interval=30,
        )

    def _key(self, key: str) -> str:
        return f"{self._prefix}:{key}"

    def retry_after(self, key: str) -> int | None:
        now = time.time()
        seconds = self._client.eval(
            RETRY_AFTER_SCRIPT,
            1,
            self._key(key),
            now,
            self.window_seconds,
            self.limit,
        )
        seconds = int(seconds)
        return None if seconds <= 0 else seconds

    def hit(self, key: str) -> None:
        now = time.time()
        self._client.eval(
            HIT_SCRIPT,
            1,
            self._key(key),
            now,
            self.window_seconds,
            f"{now}:{uuid4().hex}",
        )

    def reset(self, key: str | None = None) -> None:
        if key is not None:
            self._client.delete(self._key(key))
            return
        batch: list[str] = []
        for item in self._client.scan_iter(match=f"{self._prefix}:*", count=500):
            batch.append(item)
            if len(batch) >= 500:
                self._client.delete(*batch)
                batch = []
        if batch:
            self._client.delete(*batch)


Limiter = SlidingWindowLimiter | RedisSlidingWindowLimiter


def _limiter(name: str, limit: int, window_seconds: int) -> Limiter:
    settings = get_settings()
    if settings.rate_limit_backend == "redis":
        if not settings.redis_url:
            raise RuntimeError("REDIS_URL must be set when RATE_LIMIT_BACKEND=redis")
        return RedisSlidingWindowLimiter(name, limit, window_seconds, settings.redis_url)
    return SlidingWindowLimiter(limit, window_seconds)


login_failure_limiter = _limiter(
    "login_failure", _settings.login_max_failures, _settings.login_failure_window_seconds
)
register_limiter = _limiter(
    "register", _settings.register_max_requests, _settings.register_window_seconds
)
refresh_limiter = _limiter(
    "refresh", _settings.refresh_max_requests, _settings.refresh_window_seconds
)
health_log_limiter = _limiter(
    "health_log", _settings.health_log_max_requests, _settings.health_log_window_seconds
)
ai_limiter = _limiter("ai", _settings.ai_max_requests, _settings.ai_window_seconds)
export_limiter = _limiter("export", _settings.export_max_requests, _settings.export_window_seconds)


def reset_rate_limiters() -> None:
    login_failure_limiter.reset()
    register_limiter.reset()
    refresh_limiter.reset()
    health_log_limiter.reset()
    ai_limiter.reset()
    export_limiter.reset()


def enforce_rate_limit(limiter: Limiter, key: str, message: str) -> None:
    retry_after = limiter.retry_after(key)
    if retry_after is None:
        return
    raise AppError(
        429,
        "RATE_LIMITED",
        message,
        {"retry_after_seconds": retry_after},
        headers={"Retry-After": str(retry_after)},
    )
