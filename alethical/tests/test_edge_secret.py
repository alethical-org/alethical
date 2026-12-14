"""The API can be set to accept only requests that came through Cloudflare.

Cloudflare adds a secret request header on its way to the origin; the origin
refuses requests without it once ALETHICAL_EDGE_SECRET is set. The setting being
absent must change nothing (docs/operations/api-cdn-setup.md, "Accepting only
traffic that came through Cloudflare").
"""

from __future__ import annotations

import logging

import httpx
import pytest

from alethical.api import edge_secret, main
from alethical.api.edge_secret import (
    EDGE_SECRET_HEADER,
    REPORT_INTERVAL_SECONDS,
    EdgeSecretMiddleware,
)
from alethical.db import session as database

CURRENT = "current-edge-value-0123456789abcdef0123456789abcdef"
PREVIOUS = "previous-edge-value-fedcba9876543210fedcba9876543210"
WRONG = "wrong-edge-value-not-the-secret-0000000000000000000000"


class Inner:
    """A stand-in application that records what reached it."""

    def __init__(self) -> None:
        self.scopes: list[dict] = []

    async def __call__(self, scope, receive, send) -> None:
        self.scopes.append(scope)
        if scope["type"] != "http":
            return
        await send(
            {
                "type": "http.response.start",
                "status": 200,
                "headers": [(b"content-type", b"text/plain")],
            }
        )
        await send({"type": "http.response.body", "body": b"inner"})


async def _call(middleware, path="/api/v1/bills", headers=(), method="GET"):
    scope = {
        "type": "http",
        "method": method,
        "path": path,
        "raw_path": path.encode(),
        "query_string": b"",
        "headers": [
            (b"host", b"alethical-api-production.up.railway.app"),
            *[(k.lower().encode(), v.encode()) for k, v in headers],
        ],
    }
    received = []
    sent: list[dict] = []

    async def receive():
        received.append(True)
        return {"type": "http.request", "body": b"x" * 100, "more_body": False}

    async def send(message):
        sent.append(message)

    await middleware(scope, receive, send)
    start = next(m for m in sent if m["type"] == "http.response.start")
    body = b"".join(
        m.get("body", b"") for m in sent if m["type"] == "http.response.body"
    )
    return start["status"], dict(start["headers"]), body, received


def _middleware(env, clock=None):
    inner = Inner()
    return inner, EdgeSecretMiddleware(inner, env=env, clock=clock)


@pytest.mark.asyncio
async def test_without_the_setting_every_request_passes_unchanged():
    inner, middleware = _middleware({})
    status, _, body, _ = await _call(middleware)
    assert (status, body) == (200, b"inner")
    status, _, body, _ = await _call(middleware, headers=[(EDGE_SECRET_HEADER, WRONG)])
    assert (status, body) == (200, b"inner")
    assert len(inner.scopes) == 2


@pytest.mark.asyncio
async def test_a_previous_secret_alone_does_not_turn_the_check_on():
    """Turning off is 1 step: unsetting the current secret, whatever else is set."""
    inner, middleware = _middleware({"ALETHICAL_EDGE_SECRET_PREVIOUS": PREVIOUS})
    status, _, _, _ = await _call(middleware)
    assert status == 200
    assert len(inner.scopes) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("headers", [(), ((EDGE_SECRET_HEADER, WRONG),)])
async def test_a_missing_or_wrong_header_is_refused_with_a_plain_uncached_403(headers):
    inner, middleware = _middleware({"ALETHICAL_EDGE_SECRET": CURRENT})
    status, response_headers, body, received = await _call(middleware, headers=headers)
    assert status == 403
    assert body == b"Forbidden"
    assert response_headers[b"cache-control"] == b"no-store"
    assert response_headers[b"content-type"] == b"text/plain; charset=utf-8"
    assert response_headers[b"content-length"] == b"9"
    # Nothing about why, and no permission for a browser to read it.
    assert b"access-control-allow-origin" not in response_headers
    assert inner.scopes == []
    # Refused before a byte of the request body was read.
    assert received == []


@pytest.mark.asyncio
@pytest.mark.parametrize("value", [CURRENT, PREVIOUS])
async def test_the_current_and_previous_secrets_are_both_accepted(value):
    inner, middleware = _middleware(
        {"ALETHICAL_EDGE_SECRET": CURRENT, "ALETHICAL_EDGE_SECRET_PREVIOUS": PREVIOUS}
    )
    status, _, body, _ = await _call(middleware, headers=[(EDGE_SECRET_HEADER, value)])
    assert (status, body) == (200, b"inner")
    # The application below never sees the secret, so no handler can echo it.
    assert all(
        name != EDGE_SECRET_HEADER.lower().encode()
        for name, _ in inner.scopes[0]["headers"]
    )
    assert (b"host", b"alethical-api-production.up.railway.app") in inner.scopes[0][
        "headers"
    ]


@pytest.mark.asyncio
async def test_surrounding_whitespace_in_the_setting_is_ignored():
    inner, middleware = _middleware({"ALETHICAL_EDGE_SECRET": f"  {CURRENT}\n"})
    status, _, _, _ = await _call(middleware, headers=[(EDGE_SECRET_HEADER, CURRENT)])
    assert status == 200


@pytest.mark.asyncio
async def test_the_comparison_runs_in_constant_time(monkeypatch):
    calls = []
    real = edge_secret.hmac.compare_digest

    def spy(a, b):
        calls.append((a, b))
        return real(a, b)

    monkeypatch.setattr(edge_secret.hmac, "compare_digest", spy)
    _, middleware = _middleware(
        {"ALETHICAL_EDGE_SECRET": CURRENT, "ALETHICAL_EDGE_SECRET_PREVIOUS": PREVIOUS}
    )
    await _call(middleware, headers=[(EDGE_SECRET_HEADER, CURRENT)])
    # Both secrets are compared even after the first matches, so the time taken
    # does not say which one matched.
    assert len(calls) == 2


@pytest.mark.asyncio
@pytest.mark.parametrize("path", ["/healthz", "/readyz"])
async def test_health_checks_answer_without_the_header(path):
    """Railway's health check reaches the container directly, never via Cloudflare."""
    inner, middleware = _middleware({"ALETHICAL_EDGE_SECRET": CURRENT})
    status, _, _, _ = await _call(middleware, path=path)
    assert status == 200
    assert len(inner.scopes) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "path", ["/readyz/", "/healthz/x", "//readyz", "/version", "/"]
)
async def test_only_the_exact_health_check_paths_are_exempt(path):
    inner, middleware = _middleware({"ALETHICAL_EDGE_SECRET": CURRENT})
    status, _, _, _ = await _call(middleware, path=path)
    assert status == 403
    assert inner.scopes == []


@pytest.mark.asyncio
async def test_report_only_counts_but_refuses_nothing(caplog):
    clock = [0.0]
    inner, middleware = _middleware(
        {"ALETHICAL_EDGE_SECRET": CURRENT, "ALETHICAL_EDGE_SECRET_REPORT_ONLY": "true"},
        clock=lambda: clock[0],
    )
    caplog.set_level(logging.INFO, logger="alethical.api.edge_secret")
    for headers in (
        (),
        ((EDGE_SECRET_HEADER, WRONG),),
        ((EDGE_SECRET_HEADER, CURRENT),),
    ):
        status, _, _, _ = await _call(middleware, headers=headers)
        assert status == 200
    clock[0] = REPORT_INTERVAL_SECONDS + 1
    await _call(middleware, headers=[(EDGE_SECRET_HEADER, CURRENT)], path="/api/v1/x")
    assert len(inner.scopes) == 4
    lines = [r.getMessage() for r in caplog.records]
    assert lines == [
        "EDGE_SECRET_CHECK mode=report_only public_host matched=0 wrong=0 missing=0 "
        "other_host matched=2 wrong=1 missing=1 refused=0"
    ]


@pytest.mark.asyncio
async def test_counts_are_logged_once_a_minute_and_never_the_secret(caplog):
    clock = [0.0]
    _, middleware = _middleware(
        {"ALETHICAL_EDGE_SECRET": CURRENT, "ALETHICAL_EDGE_SECRET_PREVIOUS": PREVIOUS},
        clock=lambda: clock[0],
    )
    caplog.set_level(logging.DEBUG)
    await _call(middleware, headers=[(EDGE_SECRET_HEADER, WRONG)])
    await _call(middleware, headers=[(EDGE_SECRET_HEADER, PREVIOUS)])
    await _call(middleware)
    assert caplog.records == []
    clock[0] = REPORT_INTERVAL_SECONDS
    await _call(middleware, headers=[(EDGE_SECRET_HEADER, CURRENT)])
    assert [r.getMessage() for r in caplog.records] == [
        "EDGE_SECRET_CHECK mode=enforce public_host matched=0 wrong=0 missing=0 "
        "other_host matched=2 wrong=1 missing=1 refused=2"
    ]
    for secret in (CURRENT, PREVIOUS, WRONG):
        assert secret not in caplog.text
        assert all(secret not in repr(r.args) for r in caplog.records)


@pytest.mark.asyncio
async def test_with_no_secret_set_only_the_header_arriving_is_counted(caplog):
    """The confirmation before turning on: does Cloudflare's header reach us?"""
    clock = [0.0]
    _, middleware = _middleware({}, clock=lambda: clock[0])
    caplog.set_level(logging.INFO, logger="alethical.api.edge_secret")
    # No header anywhere: nothing to report, so no line at all.
    await _call(middleware)
    clock[0] = REPORT_INTERVAL_SECONDS
    await _call(middleware)
    assert caplog.records == []
    await _call(middleware, headers=[(EDGE_SECRET_HEADER, WRONG)])
    clock[0] = 2 * REPORT_INTERVAL_SECONDS
    await _call(middleware)
    assert [r.getMessage() for r in caplog.records] == [
        "EDGE_SECRET_CHECK mode=off public_host present=0 missing=0 "
        "other_host present=1 missing=1 refused=0"
    ]
    assert WRONG not in caplog.text


@pytest.mark.asyncio
async def test_the_public_host_is_counted_apart_from_the_direct_address(caplog):
    clock = [0.0]
    _, middleware = _middleware(
        {"ALETHICAL_EDGE_SECRET": CURRENT}, clock=lambda: clock[0]
    )
    caplog.set_level(logging.INFO, logger="alethical.api.edge_secret")
    scope_host = [(b"host", b"api.alethical.com")]

    async def call_public(value):
        scope = {
            "type": "http",
            "method": "GET",
            "path": "/api/v1/bills",
            "headers": [*scope_host, (EDGE_SECRET_HEADER.lower().encode(), value)],
        }

        async def receive():
            return {"type": "http.request", "body": b"", "more_body": False}

        async def send(message):
            return None

        await middleware(scope, receive, send)

    await call_public(CURRENT.encode())
    clock[0] = REPORT_INTERVAL_SECONDS
    await call_public(CURRENT.encode())
    assert [r.getMessage() for r in caplog.records] == [
        # The request that closes the minute is counted in it.
        "EDGE_SECRET_CHECK mode=enforce public_host matched=2 wrong=0 missing=0 "
        "other_host matched=0 wrong=0 missing=0 refused=0"
    ]


@pytest.mark.asyncio
async def test_lifespan_passes_through():
    inner, middleware = _middleware({"ALETHICAL_EDGE_SECRET": CURRENT})

    async def receive():
        return {"type": "lifespan.startup"}

    async def send(message):
        return None

    await middleware({"type": "lifespan"}, receive, send)
    assert inner.scopes == [{"type": "lifespan"}]


# The whole application, to prove where the check sits among the others.


def _client(app):
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app, raise_app_exceptions=False),
        base_url="https://alethical-api-production.up.railway.app",
    )


@pytest.fixture()
def database_calls(monkeypatch):
    calls = []

    def refuse(*args, **kwargs):
        calls.append(True)
        raise AssertionError("the database was touched")

    monkeypatch.setattr(database, "get_engine", refuse)
    monkeypatch.setattr(database, "get_session_factory", refuse)
    monkeypatch.setattr(main, "database_schema_is_ready", lambda: True)
    return calls


@pytest.mark.asyncio
async def test_the_application_refuses_before_any_database_work(
    monkeypatch, database_calls
):
    monkeypatch.setenv("ALETHICAL_EDGE_SECRET", CURRENT)
    async with _client(main.create_app()) as client:
        response = await client.get("/api/v1/bills?limit=1")
    assert response.status_code == 403
    assert response.text == "Forbidden"
    assert response.headers["cache-control"] == "no-store"
    assert database_calls == []


@pytest.mark.asyncio
async def test_the_application_refuses_before_reading_a_request_body(monkeypatch):
    """The comment size guard reads bodies; the edge check must answer first."""
    monkeypatch.setenv("ALETHICAL_EDGE_SECRET", CURRENT)
    async with _client(main.create_app()) as client:
        response = await client.post("/api/v1/comments/bill/1", content=b"x" * 200_000)
    # 413 would mean the body was read before the request was refused.
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_a_preflight_through_cloudflare_reaches_cors(monkeypatch):
    monkeypatch.setenv("ALETHICAL_EDGE_SECRET", CURRENT)
    monkeypatch.setenv("ALETHICAL_CORS_ORIGINS", "https://www.alethical.com")
    preflight = {
        "Origin": "https://www.alethical.com",
        "Access-Control-Request-Method": "GET",
    }
    async with _client(main.create_app()) as client:
        through_cloudflare = await client.options(
            "/api/v1/bills", headers={**preflight, EDGE_SECRET_HEADER: CURRENT}
        )
        direct = await client.options("/api/v1/bills", headers=preflight)
    assert through_cloudflare.status_code == 200
    assert (
        through_cloudflare.headers["access-control-allow-origin"]
        == "https://www.alethical.com"
    )
    assert direct.status_code == 403


@pytest.mark.asyncio
async def test_the_application_answers_health_checks_without_the_header(monkeypatch):
    monkeypatch.setenv("ALETHICAL_EDGE_SECRET", CURRENT)
    monkeypatch.setattr(main, "database_schema_is_ready", lambda: True)
    monkeypatch.setattr(main.finance_national_search, "ready_for_traffic", lambda: True)
    async with _client(main.create_app()) as client:
        assert (await client.get("/healthz")).json() == {"status": "ok"}
        assert (await client.get("/readyz")).json() == {"status": "ready"}
        assert (await client.get("/version")).status_code == 403


@pytest.mark.asyncio
async def test_the_application_with_the_header_answers_normally(monkeypatch):
    monkeypatch.setenv("ALETHICAL_EDGE_SECRET", CURRENT)
    async with _client(main.create_app()) as client:
        response = await client.get("/version", headers={EDGE_SECRET_HEADER: CURRENT})
    assert response.status_code == 200
    assert "commit" in response.json()


@pytest.mark.asyncio
async def test_the_application_without_the_setting_is_unchanged(monkeypatch):
    monkeypatch.delenv("ALETHICAL_EDGE_SECRET", raising=False)
    async with _client(main.create_app()) as client:
        assert (await client.get("/version")).status_code == 200
        response = await client.get("/api/v1/bills?limit=1")
    assert response.status_code == 200
    assert response.json()["data"]
