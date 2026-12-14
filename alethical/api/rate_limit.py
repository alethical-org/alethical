"""First-line rate limiting for public endpoints that call paid/third-party
services (Grounded Ask's model call and the public address sources used by
representative lookup). See issue #98.

Scope and limits: state is in-memory and per-process, so behind multiple uvicorn
workers or Railway replicas the effective ceiling is
``workers * replicas * max_requests``. That is a deliberate first step — it stops
naive hammering and runaway client loops — not a hard security boundary. A shared
store (Redis) keyed by a trusted-proxy-validated client identity is the
multi-instance follow-up. Keying is documented on ``client_ip`` below.
"""

from __future__ import annotations

import os
import threading
import time
from collections import deque
from collections.abc import Callable
from datetime import UTC, date, datetime
from ipaddress import ip_address
from math import ceil

from fastapi import Request

from alethical.api.problems import problem_exception

DEFAULT_ASK_PER_MINUTE = 20
DEFAULT_LOOKUP_PER_MINUTE = 10
DEFAULT_ADDRESS_SUGGESTIONS_PER_MINUTE = 60
DEFAULT_CONTACT_PER_MINUTE = 5
# Resend's free plan allows 100 emails a day, shared with sign-in and other product
# email, so Contact us may use at most this many of them.
DEFAULT_CONTACT_EMAILS_PER_DAY = 40
DEFAULT_PENDING_ACTION_PER_MINUTE = 20
_WINDOW_SECONDS = 60.0


class SlidingWindowLimiter:
    """Per-key sliding-window counter. ``allow`` records a hit and returns
    whether the key is still within ``max_requests`` over ``window_seconds``."""

    def __init__(self, max_requests: int, window_seconds: float) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._hits: dict[str, deque[float]] = {}

    def allow(self, key: str, now: float) -> bool:
        hits = self._active_hits(key, now)
        # A rejected request is not recorded, so a hammering client's window can
        # still drain and recover once it backs off.
        if len(hits) >= self.max_requests:
            return False
        hits.append(now)
        return True

    def retry_after_seconds(self, key: str, now: float) -> int | None:
        """Whole seconds until this key can record another request."""
        hits = self._active_hits(key, now)
        if len(hits) < self.max_requests:
            return None
        return max(1, ceil(hits[0] + self.window_seconds - now))

    def _active_hits(self, key: str, now: float) -> deque[float]:
        window_start = now - self.window_seconds
        hits = self._hits.get(key)
        if hits is None:
            hits = deque()
            self._hits[key] = hits
        while hits and hits[0] <= window_start:
            hits.popleft()
        return hits


def limiter_from_env(
    env_var: str, default_max: int, window_seconds: float = _WINDOW_SECONDS
) -> SlidingWindowLimiter:
    """Build a limiter, letting ops tune the ceiling via env without a code
    change. A missing/invalid/non-positive value falls back to the default."""
    try:
        max_requests = int(os.environ.get(env_var, ""))
    except ValueError:
        max_requests = default_max
    if max_requests <= 0:
        max_requests = default_max
    return SlidingWindowLimiter(max_requests, window_seconds)


class DailyCap:
    """A count shared by every caller that allows ``max_per_day`` per UTC day.

    Like the per-minute limiters, the count lives in this process's memory, so a
    restart starts the day's count again. A request id already counted today is
    let through again without a second count: a retry of the same submission uses
    the same provider idempotency key and cannot send a second email.
    """

    def __init__(
        self,
        max_per_day: int,
        today: Callable[[], date] = lambda: datetime.now(UTC).date(),
    ) -> None:
        self.max_per_day = max_per_day
        self._today = today
        self._day: date | None = None
        self._counted: set[str] = set()
        self._lock = threading.Lock()

    def take(self, request_id: str) -> bool:
        with self._lock:
            today = self._today()
            if today != self._day:
                self._day = today
                self._counted = set()
            if request_id in self._counted:
                return True
            if len(self._counted) >= self.max_per_day:
                return False
            self._counted.add(request_id)
            return True


def daily_cap_from_env(env_var: str, default_max: int) -> DailyCap:
    """Build a daily cap from a setting; a missing, invalid or non-positive value
    falls back to the default."""
    try:
        max_per_day = int(os.environ.get(env_var, ""))
    except ValueError:
        max_per_day = default_max
    if max_per_day <= 0:
        max_per_day = default_max
    return DailyCap(max_per_day)


def client_ip(request: Request) -> str:
    """Best-effort client identity for rate-limit keying.

    Behind Railway's proxy every request's socket peer is the proxy, so keying
    on ``request.client.host`` would throttle all users as one bucket. The
    left-most ``X-Forwarded-For`` entry is the original client. This trusts XFF,
    which a client could spoof to rotate keys — acceptable for a first-line
    cost/abuse limiter (see module docstring); a trusted-proxy allowlist is the
    hardening follow-up.
    """
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        first = forwarded.split(",")[0].strip()
        if first:
            return first
    client = request.client
    return client.host if client else "unknown"


def trusted_client_ip(request: Request) -> str:
    """A client address that a caller cannot rotate with forwarding headers.

    Railway's public edge supplies ``X-Real-IP`` as the client's remote address.
    We trust that platform-owned value only when Railway's own environment marker
    is present. Everywhere else, including local development, forwarding headers
    are untrusted and the socket peer is the only usable identity.
    """
    if os.environ.get("RAILWAY_ENVIRONMENT_NAME"):
        real_ip = request.headers.get("x-real-ip", "").strip()
        try:
            return str(ip_address(real_ip))
        except ValueError:
            # One fixed bucket, not a caller-controlled fallback. A broken or
            # missing platform header therefore fails toward less traffic.
            return "railway-unknown"
    client = request.client
    return client.host if client else "unknown"


def rate_limit(
    state_attr: str,
    scope: str,
    client_identity: Callable[[Request], str] = client_ip,
):
    """FastAPI dependency that enforces the limiter stored at
    ``request.app.state.<state_attr>`` (per-app so tests get fresh state)."""

    def dependency(request: Request) -> None:
        limiter: SlidingWindowLimiter = getattr(request.app.state, state_attr)
        key = f"{scope}:{client_identity(request)}"
        now = time.monotonic()
        if not limiter.allow(key, now):
            retry_after = limiter.retry_after_seconds(key, now) or 1
            raise problem_exception(
                429,
                "Too Many Requests",
                "Rate limit exceeded — please wait a moment and try again.",
                type_slug="rate-limited",
                headers={"Retry-After": str(retry_after)},
            )

    return dependency
