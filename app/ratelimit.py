"""Rate limiting behind one interface: in-memory by default, Redis when QF_REDIS_URL is set."""

import logging
import math
import time
from collections import defaultdict, deque
from functools import lru_cache
from typing import Any, Protocol

from .config import get_settings

log = logging.getLogger("questforge.ratelimit")


class Limiter(Protocol):
    def hit(self, bucket: str, key: str, limit: int, window: int) -> tuple[bool, int]:
        """Count one request. Returns (allowed, seconds_to_wait)."""

    def reset(self) -> None: ...


class MemoryLimiter:
    """Sliding window, per process."""

    def __init__(self) -> None:
        self._h: dict[tuple[str, str], deque[float]] = defaultdict(deque)

    def hit(self, bucket: str, key: str, limit: int, window: int) -> tuple[bool, int]:
        q, now = self._h[(bucket, key)], time.time()
        while q and now - q[0] > window:
            q.popleft()
        if len(q) >= limit:
            return False, max(1, math.ceil(window - (now - q[0])))
        q.append(now)
        return True, 0

    def reset(self) -> None:
        self._h.clear()


class RedisLimiter:
    """Fixed window shared by all workers. Fails open (with a warning) if Redis is down."""

    def __init__(self, client: Any) -> None:
        self.r = client

    def hit(self, bucket: str, key: str, limit: int, window: int) -> tuple[bool, int]:
        now = time.time()
        k = f"qf:rl:{bucket}:{key}:{int(now // window)}"
        try:
            n = self.r.incr(k)
            if n == 1:
                self.r.expire(k, window + 1)
        except Exception:
            log.warning("Redis rate limiter unavailable; allowing request")
            return True, 0
        return n <= limit, max(1, window - int(now) % window)

    def ping(self) -> None:
        self.r.ping()

    def reset(self) -> None:  # tests only
        for k in self.r.scan_iter("qf:rl:*"):
            self.r.delete(k)


@lru_cache
def get_limiter() -> Limiter:
    url = get_settings().redis_url
    if not url:
        return MemoryLimiter()
    import redis  # optional dependency: pip install redis

    return RedisLimiter(redis.Redis.from_url(url, socket_timeout=0.5))
