"""Shared source pacing, including cooldowns after a state's busy response.

Reservations use the database clock and commit before sleeping or requesting data.
This works across processes and transaction-pooled PostgreSQL connections.
"""

from __future__ import annotations

import time
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from typing import Any
from urllib.parse import urljoin, urlsplit

import requests
from sqlalchemy import text

DEFAULT_SOURCE_REQUEST_INTERVAL_SECONDS = 0.5
MAX_COOLDOWN_SECONDS = 3600


def retry_after_seconds(value: str | None, *, now: datetime | None = None) -> float:
    if not value:
        return 1.0
    try:
        seconds = float(value)
    except ValueError:
        try:
            date = parsedate_to_datetime(value)
            seconds = (date - (now or datetime.now(UTC))).total_seconds()
        except (ValueError, TypeError, OverflowError):
            return 1.0
    return max(0.0, min(seconds, MAX_COOLDOWN_SECONDS))


class DatabaseRequestLimiter:
    def __init__(
        self,
        engine: Any,
        *,
        interval_seconds: float = DEFAULT_SOURCE_REQUEST_INTERVAL_SECONDS,
    ):
        if interval_seconds <= 0:
            raise ValueError("The source request interval must be positive")
        self.engine = engine
        self.interval_seconds = interval_seconds

    @staticmethod
    def key(url: str) -> str:
        hostname = (urlsplit(url).hostname or "").lower().removeprefix("www.")
        if not hostname:
            raise ValueError("A source request must have a hostname")
        # The Senate moved from senate.mn to mnsenate.gov and redirects the old
        # host to the new one; both are 1 service with 1 budget.
        if hostname == "mnsenate.gov" or hostname.endswith(".mnsenate.gov"):
            return "senate.mn"
        # A source's API and website share its public service budget.
        for domain in (
            "revisor.mn.gov",
            "house.mn.gov",
            "senate.mn",
            "leg.mn.gov",
            "lrl.mn.gov",
            "fcc.gov",
        ):
            if hostname == domain or hostname.endswith("." + domain):
                return domain
        return hostname

    def wait(self, url: str, *, deadline: float | None = None) -> None:
        # Re-check cooldown at the reserved instant. Another worker can receive
        # Retry-After while this worker is waiting for its previously reserved slot.
        while True:
            if deadline is not None and time.monotonic() >= deadline:
                raise TimeoutError("source request deadline reached")
            with self.engine.begin() as connection:
                self._deadline_timeout(connection, deadline)
                seconds = connection.execute(
                    text("""
                    INSERT INTO source_request_limits(host, next_request_at, blocked_until)
                    VALUES (:host, clock_timestamp() + :interval * interval '1 second', clock_timestamp())
                    ON CONFLICT (host) DO UPDATE SET next_request_at =
                        GREATEST(source_request_limits.next_request_at,
                                 source_request_limits.blocked_until, clock_timestamp())
                        + :interval * interval '1 second'
                    RETURNING GREATEST(0, EXTRACT(EPOCH FROM
                        (next_request_at - :interval * interval '1 second' - clock_timestamp())))
                """),
                    {"host": self.key(url), "interval": self.interval_seconds},
                ).scalar_one()
                if (
                    deadline is not None
                    and time.monotonic() + float(seconds) >= deadline
                ):
                    # Raising inside the transaction also rolls back this reservation.
                    raise TimeoutError("source cooldown exceeds request deadline")
            if seconds > 0:
                time.sleep(float(seconds))
            if deadline is not None and time.monotonic() >= deadline:
                raise TimeoutError("source request deadline reached")
            with self.engine.begin() as connection:
                self._deadline_timeout(connection, deadline)
                blocked = connection.execute(
                    text("""
                    SELECT blocked_until > clock_timestamp()
                    FROM source_request_limits WHERE host = :host
                """),
                    {"host": self.key(url)},
                ).scalar_one()
            if not blocked:
                return

    @staticmethod
    def _deadline_timeout(connection: Any, deadline: float | None) -> None:
        if deadline is not None:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError("source request deadline reached")
            connection.execute(
                text("SELECT set_config('statement_timeout', :timeout, true)"),
                {"timeout": str(max(1, min(15000, int(remaining * 1000))))},
            )

    def defer(self, url: str, seconds: float, *, deadline: float | None = None) -> None:
        with self.engine.begin() as connection:
            self._deadline_timeout(connection, deadline)
            connection.execute(
                text("""
                INSERT INTO source_request_limits(host, next_request_at, blocked_until)
                VALUES (:host, clock_timestamp(), clock_timestamp() + :seconds * interval '1 second')
                ON CONFLICT (host) DO UPDATE SET blocked_until = GREATEST(
                    source_request_limits.blocked_until, EXCLUDED.blocked_until)
            """),
                {
                    "host": self.key(url),
                    "seconds": max(1.0, min(seconds, MAX_COOLDOWN_SECONDS)),
                },
            )


class RateLimitedSession:
    def __init__(self, session: requests.Session, limiter: DatabaseRequestLimiter):
        self.session = session
        self.limiter = limiter
        self.headers = session.headers

    def get(self, url: str, **kwargs: Any) -> requests.Response:
        # requests follows redirects internally by default, bypassing wrappers.
        # Follow each public hop here so its destination receives its own slot.
        follow = kwargs.pop("allow_redirects", True)
        for _ in range(10):
            self.limiter.wait(url)
            response = self.session.get(url, allow_redirects=False, **kwargs)
            if response.status_code in {429, 503}:
                self.limiter.defer(
                    url, retry_after_seconds(response.headers.get("Retry-After"))
                )
            if not follow or response.status_code not in {301, 302, 303, 307, 308}:
                return response
            location = response.headers.get("Location")
            if not location:
                return response
            destination = urljoin(url, location)
            if urlsplit(destination).scheme not in {"http", "https"}:
                raise requests.InvalidURL(
                    "Source redirected to an unsupported protocol"
                )
            if urlsplit(destination).netloc != urlsplit(url).netloc:
                # Source validators refer to a single resource, not another host.
                kwargs.pop("headers", None)
            response.close()
            kwargs.pop("params", None)
            url = destination
        raise requests.TooManyRedirects("Source exceeded 10 redirects")

    def post(
        self, url: str, *, deadline: float | None = None, **kwargs: Any
    ) -> requests.Response:
        # CFB's directory and catalogue use POST; reserve the same host budget
        # as notice GETs and honor its busy response before any other source job.
        if deadline is None:
            self.limiter.wait(url)
        else:
            self.limiter.wait(url, deadline=deadline)
        response = self.session.post(url, allow_redirects=False, **kwargs)
        if response.status_code in {429, 503}:
            self.limiter.defer(
                url, retry_after_seconds(response.headers.get("Retry-After"))
            )
        return response

    def head(self, url: str, **kwargs: Any) -> requests.Response:
        self.limiter.wait(url)
        kwargs.setdefault("allow_redirects", False)
        response = self.session.head(url, **kwargs)
        if response.status_code in {429, 503}:
            self.limiter.defer(
                url, retry_after_seconds(response.headers.get("Retry-After"))
            )
        return response

    def close(self) -> None:
        self.session.close()
