"""Small in-memory TTL + LRU cache (swap for Redis when running multiple workers)."""

import time
from collections import OrderedDict
from typing import Any


class TTLCache:
    def __init__(self, ttl: int, max_items: int) -> None:
        self.ttl, self.max = ttl, max_items
        self._d: OrderedDict[str, tuple[float, Any]] = OrderedDict()

    def get(self, key: str) -> Any | None:
        item = self._d.get(key)
        if item is None or item[0] < time.time():
            self._d.pop(key, None)
            return None
        self._d.move_to_end(key)
        return item[1]

    def set(self, key: str, value: Any) -> None:
        self._d[key] = (time.time() + self.ttl, value)
        self._d.move_to_end(key)
        while len(self._d) > self.max:
            self._d.popitem(last=False)
