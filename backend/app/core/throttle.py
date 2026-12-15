import time
from collections import defaultdict, deque
from collections.abc import Callable


class LoginThrottle:
    """In-memory sliding-window limiter for failed logins (per key). Single-process only;
    swap for a DB/Redis-backed version when running multiple workers."""

    def __init__(self, max_attempts: int, window_seconds: int, clock: Callable[[], float] = time.monotonic):
        self.max = max_attempts
        self.window = window_seconds
        self.clock = clock
        self._fails: dict[str, deque[float]] = defaultdict(deque)

    def _prune(self, key: str) -> deque[float]:
        q = self._fails[key]
        cutoff = self.clock() - self.window
        while q and q[0] < cutoff:
            q.popleft()
        return q

    def blocked(self, key: str) -> bool:
        return len(self._prune(key)) >= self.max

    def record_failure(self, key: str) -> None:
        self._prune(key).append(self.clock())

    def reset(self, key: str) -> None:
        self._fails.pop(key, None)
