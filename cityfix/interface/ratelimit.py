"""In-process sliding-window rate limiter.

Per instance: with several ECS tasks the effective limit is the limit times the task count.
A shared limiter (for example at the load balancer or WAF) is the stronger control.
"""

import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request


class RateLimiter:
    def __init__(self, limit: int, window_seconds: float = 60.0, clock=time.monotonic) -> None:
        self._limit = limit
        self._window = window_seconds
        self._clock = clock
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str) -> bool:
        now = self._clock()
        hits = self._hits[key]
        while hits and now - hits[0] > self._window:
            hits.popleft()
        if len(hits) >= self._limit:
            return False
        hits.append(now)
        return True

    def dependency(self, bucket: str):
        def guard(request: Request) -> None:
            client = request.client.host if request.client else "unknown"
            if not self.check(f"{bucket}:{client}"):
                raise HTTPException(status_code=429, detail="too many requests")

        return guard
