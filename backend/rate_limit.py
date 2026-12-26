"""Process-local sliding-window rate limiter for API abuse protection."""

from collections import defaultdict, deque
from threading import Lock
import time


class InMemoryRateLimiter:
    """Bounded per-key request limiter; use a shared store for multi-worker deployments."""

    def __init__(self, max_requests: int, window_seconds: int):
        if max_requests < 1 or window_seconds < 1:
            raise ValueError("Rate-limit values must be positive.")
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._events = defaultdict(deque)
        self._lock = Lock()

    def allow(self, key: str, now: float | None = None) -> tuple[bool, float]:
        current = time.monotonic() if now is None else now
        with self._lock:
            events = self._events[key]
            cutoff = current - self.window_seconds
            while events and events[0] <= cutoff:
                events.popleft()
            if len(events) >= self.max_requests:
                return False, max(0.0, self.window_seconds - (current - events[0]))
            events.append(current)
            return True, 0.0
