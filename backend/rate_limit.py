"""Process-local sliding-window rate limiter for API abuse protection."""

from collections import defaultdict, deque
from threading import Lock
import time


class InMemoryRateLimiter:
    """Bounded per-key request limiter; use a shared store for multi-worker deployments."""

    def __init__(self, max_requests: int, window_seconds: int, max_keys: int = 10000):
        if max_requests < 1 or window_seconds < 1 or max_keys < 1:
            raise ValueError("Rate-limit values and max_keys must be positive.")
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self.max_keys = max_keys
        self._events = defaultdict(deque)
        self._lock = Lock()

    def allow(self, key: str, now: float | None = None) -> tuple[bool, float]:
        current = time.monotonic() if now is None else now
        with self._lock:
            cutoff = current - self.window_seconds
            if key not in self._events and len(self._events) >= self.max_keys:
                expired = [
                    existing_key for existing_key, timestamps in self._events.items()
                    if not timestamps or timestamps[-1] <= cutoff
                ]
                for existing_key in expired:
                    self._events.pop(existing_key, None)
                if len(self._events) >= self.max_keys:
                    return False, float(self.window_seconds)
            events = self._events[key]
            while events and events[0] <= cutoff:
                events.popleft()
            if len(events) >= self.max_requests:
                return False, max(0.0, self.window_seconds - (current - events[0]))
            events.append(current)
            return True, 0.0
