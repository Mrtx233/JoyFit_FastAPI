"""单 worker 进程内的有界固定窗口限流器。"""

from __future__ import annotations

import hashlib
import math
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass


@dataclass(slots=True)
class _Window:
    started_at: float
    count: int
    expires_at: float


class AuthRateLimiter:
    """不持久化原始IP或账号；部署约束为单Uvicorn worker。"""

    def __init__(self, *, max_keys: int = 4096) -> None:
        if max_keys < 1:
            raise ValueError("max_keys must be positive")
        self._max_keys = max_keys
        self._windows: OrderedDict[tuple[str, str], _Window] = OrderedDict()
        self._lock = threading.Lock()

    @staticmethod
    def client_key(scope: str, address: str | None) -> str:
        value = f"{scope}\0{address or 'unknown'}".encode("utf-8", errors="replace")
        return hashlib.sha256(value).hexdigest()

    def check(
        self,
        scope: str,
        key: str,
        *,
        limit: int,
        window_seconds: int,
        now: float | None = None,
    ) -> int | None:
        """允许请求时返回 None；拒绝时返回至少1秒的 Retry-After。"""
        if limit < 1 or window_seconds < 1:
            raise ValueError("rate limit parameters must be positive")
        current = time.monotonic() if now is None else now
        window_key = (scope, key)
        with self._lock:
            self._prune(current)
            entry = self._windows.get(window_key)
            if entry is None or current - entry.started_at >= window_seconds:
                self._windows[window_key] = _Window(
                    started_at=current,
                    count=1,
                    expires_at=current + window_seconds,
                )
                self._windows.move_to_end(window_key)
                self._evict()
                return None

            self._windows.move_to_end(window_key)
            if entry.count >= limit:
                remaining = entry.started_at + window_seconds - current
                return max(1, math.ceil(remaining))
            entry.count += 1
            return None

    def _prune(self, current: float) -> None:
        expired = [
            key
            for key, entry in self._windows.items()
            if current >= entry.expires_at
        ]
        for key in expired:
            self._windows.pop(key, None)

    def _evict(self) -> None:
        while len(self._windows) > self._max_keys:
            self._windows.popitem(last=False)
