"""In-memory rate limiter for authentication endpoints.

Tracks request counts per identifier (e.g. IP address or username) in a
fixed-size sliding window. Not distributed — suitable for a single
backend instance. For multi-instance deployments, replace with Redis
-backed rate limiting.
"""

from __future__ import annotations

import time
from collections import defaultdict
from typing import Dict, Tuple

from config.settings import settings


class RateLimiter:
    """Fixed-window rate limiter.

    ``check(identifier)`` returns ``(allowed, remaining, reset_at)``.
    """

    def __init__(
        self,
        max_requests: int | None = None,
        window_seconds: int | None = None,
    ) -> None:
        self.max_requests = (
            max_requests if max_requests is not None
            else settings.RATE_LIMIT_REQUESTS
        )
        self.window_seconds = (
            window_seconds if window_seconds is not None
            else settings.RATE_LIMIT_WINDOW_SECONDS
        )
        self._buckets: Dict[str, Tuple[int, float]] = defaultdict(
            lambda: (0, 0.0)
        )

    def check(self, identifier: str) -> Tuple[bool, int, float]:
        """Check whether ``identifier`` can make another request.

        Returns ``(allowed, remaining, reset_at)`` where ``reset_at`` is
        a Unix timestamp when the window resets.
        """
        now = time.time()
        count, window_start = self._buckets[identifier]

        # Reset window if expired.
        if now - window_start >= self.window_seconds:
            count = 0
            window_start = now

        if count >= self.max_requests:
            reset_at = window_start + self.window_seconds
            return False, 0, reset_at

        self._buckets[identifier] = (count + 1, window_start)
        reset_at = window_start + self.window_seconds
        remaining = self.max_requests - count - 1
        return True, remaining, reset_at

    def reset(self, identifier: str) -> None:
        """Reset the rate limit bucket for ``identifier``."""
        self._buckets.pop(identifier, None)


#: Module-level singleton rate limiter.
rate_limiter = RateLimiter()
