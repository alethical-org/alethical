"""Accept only requests that came through Cloudflare, once configured.

Cloudflare adds a secret request header to every request it forwards to this
service. With ``ALETHICAL_EDGE_SECRET`` set, a request without a matching header
(such as one sent straight to Railway's own address) gets a plain 403 before any
other work. Unset, nothing is refused. The setup, turn-on order, rotation and
turn-off are in docs/operations/api-cdn-setup.md ("Accepting only traffic that
came through Cloudflare").

The secret and the header's value are never logged. A count of matching,
wrong and missing headers is logged once a minute, so the header's arrival can be
confirmed before anything is refused.
"""

from __future__ import annotations

import hmac
import logging
import os
import time
from collections import Counter
from collections.abc import Callable, Mapping

from starlette.types import ASGIApp, Receive, Scope, Send

logger = logging.getLogger(__name__)

EDGE_SECRET_HEADER = "X-Alethical-Edge-Secret"
_HEADER_NAME = EDGE_SECRET_HEADER.lower().encode()
# Railway's health check reaches the container directly, never through
# Cloudflare. railway.json sets /readyz; the dashboard's own setting, which the
# file overrides, names /healthz. Both answer without the header so a release can
# never fail its health check because of this guard. Exact paths only.
EXEMPT_PATHS = frozenset({"/healthz", "/readyz"})
PUBLIC_HOST = b"api.alethical.com"
REPORT_INTERVAL_SECONDS = 60
_REFUSAL_BODY = b"Forbidden"
_REFUSAL_HEADERS = [
    (b"content-type", b"text/plain; charset=utf-8"),
    (b"content-length", str(len(_REFUSAL_BODY)).encode()),
    (b"cache-control", b"no-store"),
]


class EdgeSecretMiddleware:
    """Refuse HTTP requests that lack Cloudflare's secret header, when set.

    ``ALETHICAL_EDGE_SECRET`` turns the check on. ``ALETHICAL_EDGE_SECRET_PREVIOUS``
    is also accepted while the current secret is set, for rotation without
    downtime. ``ALETHICAL_EDGE_SECRET_REPORT_ONLY=true`` counts without refusing.
    Settings are read once, when the application starts.
    """

    def __init__(
        self,
        app: ASGIApp,
        env: Mapping[str, str] | None = None,
        clock: Callable[[], float] | None = None,
    ) -> None:
        self.app = app
        env = os.environ if env is None else env
        current = env.get("ALETHICAL_EDGE_SECRET", "").strip()
        previous = env.get("ALETHICAL_EDGE_SECRET_PREVIOUS", "").strip()
        self.secrets = (
            tuple(value.encode() for value in (current, previous) if value)
            if current
            else ()
        )
        report_only = env.get("ALETHICAL_EDGE_SECRET_REPORT_ONLY", "").strip().lower()
        self.enforce = bool(self.secrets) and report_only not in {"1", "true", "yes"}
        self.mode = (
            "off" if not self.secrets else "enforce" if self.enforce else "report_only"
        )
        self.clock = clock or time.monotonic
        self.window_start = self.clock()
        self.counts: Counter[str] = Counter()

    def _outcome(self, provided: bytes | None) -> str:
        if provided is None:
            return "missing"
        if not self.secrets:
            return "present"
        # Compare against every accepted secret, never stopping at the first
        # match, so the time taken does not reveal which one matched.
        results = [hmac.compare_digest(provided, secret) for secret in self.secrets]
        return "matched" if any(results) else "wrong"

    def _report(self, now: float) -> None:
        counts, self.counts = self.counts, Counter()
        self.window_start = now
        if self.mode == "off" and not (
            counts["public_host present"] or counts["other_host present"]
        ):
            return
        outcomes = (
            ("present", "missing")
            if self.mode == "off"
            else (
                "matched",
                "wrong",
                "missing",
            )
        )
        parts = [f"EDGE_SECRET_CHECK mode={self.mode}"]
        for host in ("public_host", "other_host"):
            parts.append(host)
            parts.extend(
                f"{outcome}={counts[f'{host} {outcome}']}" for outcome in outcomes
            )
        parts.append(f"refused={counts['refused']}")
        logger.info(" ".join(parts))

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        provided = None
        host = b""
        kept = []
        for name, value in scope["headers"]:
            if name == _HEADER_NAME:
                if provided is None:
                    provided = value
                continue
            if name == b"host":
                host = value
            kept.append((name, value))

        if scope["path"] in EXEMPT_PATHS:
            if provided is not None:
                scope = {**scope, "headers": kept}
            await self.app(scope, receive, send)
            return

        outcome = self._outcome(provided)
        host_class = "public_host" if host == PUBLIC_HOST else "other_host"
        self.counts[f"{host_class} {outcome}"] += 1
        refuse = self.enforce and outcome != "matched"
        if refuse:
            self.counts["refused"] += 1
        now = self.clock()
        if now - self.window_start >= REPORT_INTERVAL_SECONDS:
            self._report(now)

        if refuse:
            await send(
                {
                    "type": "http.response.start",
                    "status": 403,
                    "headers": _REFUSAL_HEADERS,
                }
            )
            await send({"type": "http.response.body", "body": _REFUSAL_BODY})
            return

        # The application below never sees the secret, so no handler, log or
        # error report can repeat it.
        if provided is not None:
            scope = {**scope, "headers": kept}
        await self.app(scope, receive, send)
