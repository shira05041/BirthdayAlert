"""Limits on attempts (login, registration, emails), kept in memory.

Enough for one server process. With several processes, each one counts on its own.
"""

import threading
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request, status


class RateLimiter:
    """At most `limit` hits per key in the last `window` seconds (a sliding window)."""

    def __init__(self, limit: int, window: float) -> None:
        self.limit = limit
        self.window = window
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def _recent(self, key: str, now: float) -> deque[float]:
        hits = self._hits[key]
        while hits and hits[0] <= now - self.window:
            hits.popleft()
        return hits

    def blocked(self, key: str) -> bool:
        """True if the key used up its attempts. Does not count as an attempt."""
        with self._lock:
            return len(self._recent(key, time.monotonic())) >= self.limit

    def record(self, key: str) -> None:
        with self._lock:
            now = time.monotonic()
            self._recent(key, now).append(now)

    def hit(self, key: str) -> bool:
        """Count an attempt. False if the key was already over the limit (the attempt is refused)."""
        with self._lock:
            now = time.monotonic()
            hits = self._recent(key, now)
            if len(hits) >= self.limit:
                return False
            hits.append(now)
            return True

    def reset_key(self, key: str) -> None:
        with self._lock:
            self._hits.pop(key, None)

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


# Failed logins: per email (protects one account) and per address (one attacker, many accounts)
failed_logins_per_email = RateLimiter(limit=5, window=15 * 60)
failed_logins_per_ip = RateLimiter(limit=20, window=15 * 60)
# Actions that send an email: registration, forgotten password, resending the link
emails_per_ip = RateLimiter(limit=5, window=60 * 60)

ALL_LIMITERS = (failed_logins_per_email, failed_logins_per_ip, emails_per_ip)

TOO_MANY = HTTPException(
    status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail="Too many attempts, try again later"
)


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def limit_emails(request: Request) -> None:
    """FastAPI dependency for routes that send an email: a limit per client address and route."""
    if not emails_per_ip.hit(f"{request.url.path}:{client_ip(request)}"):
        raise TOO_MANY
