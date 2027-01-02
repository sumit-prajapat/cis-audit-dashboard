"""
Sliding-window rate limiting, held in memory.

Counters are per process. Move them to Redis before running more than one worker.
"""
import math
import threading
import time
from collections import deque

from fastapi import HTTPException, Request, status
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

from config_env import CLIENT_IP_HEADER

EXEMPT_PATHS = {"/", "/health", "/health/ready"}


def client_ip(request: Request) -> str:
    """Real client IP. Only trusts a proxy header that was configured explicitly."""
    if CLIENT_IP_HEADER:
        forwarded = request.headers.get(CLIENT_IP_HEADER, "").split(",")[0].strip()
        if forwarded:
            return forwarded[:45]
    return request.client.host if request.client else "unknown"


class RateLimiter:
    SWEEP_INTERVAL = 300

    def __init__(self):
        self._hits = {}  # key -> (window_seconds, deque of timestamps)
        self._lock = threading.Lock()
        self._next_sweep = 0.0

    def hit(self, key: str, limit: int, window_seconds: int) -> int:
        """Record a request. Returns 0 if allowed, else the seconds to wait."""
        now = time.monotonic()
        with self._lock:
            self._sweep(now)
            _, hits = self._hits.setdefault(key, (window_seconds, deque()))
            while hits and now - hits[0] >= window_seconds:
                hits.popleft()
            if len(hits) >= limit:
                return max(1, math.ceil(window_seconds - (now - hits[0])))
            hits.append(now)
            return 0

    def _sweep(self, now: float) -> None:
        """Forget idle clients so the table cannot grow forever."""
        if now < self._next_sweep:
            return
        self._next_sweep = now + self.SWEEP_INTERVAL
        idle = [key for key, (window, hits) in self._hits.items() if not hits or now - hits[-1] >= window]
        for key in idle:
            del self._hits[key]

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


rate_limiter = RateLimiter()


def enforce_rate_limit(request: Request, scope: str, limit: int, window_seconds: int = 900, subject: str = "") -> None:
    """Raise 429 when this client (optionally for one subject, such as an email) goes over the limit."""
    key = f"{scope}:{client_ip(request)}:{subject.strip().lower()}"
    retry_after = rate_limiter.hit(key, limit, window_seconds)
    if retry_after:
        minutes = math.ceil(retry_after / 60)
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Too many attempts. Try again in {minutes} minute{'s' if minutes != 1 else ''}.",
            headers={"Retry-After": str(retry_after)},
        )


class RateLimiterMiddleware(BaseHTTPMiddleware):
    def __init__(self, app, requests_limit: int = 5000, window_seconds: int = 3600):
        super().__init__(app)
        self.requests_limit = requests_limit
        self.window_seconds = window_seconds

    async def dispatch(self, request: Request, call_next):
        if request.url.path in EXEMPT_PATHS:
            return await call_next(request)

        retry_after = rate_limiter.hit(f"global:{client_ip(request)}", self.requests_limit, self.window_seconds)
        if retry_after:
            return JSONResponse(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                content={"detail": "Too many requests"},
                headers={"Retry-After": str(retry_after)},
            )
        return await call_next(request)
