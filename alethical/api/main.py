from __future__ import annotations

import asyncio
import os
import re
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.responses import JSONResponse

from alethical.api.problems import (
    PUBLIC_EXCEPTIONS,
    http_exception_handler,
    is_private_api_path,
    unexpected_exception_handler,
    validation_exception_handler,
)
from alethical.api.rate_limit import (
    DEFAULT_ADDRESS_SUGGESTIONS_PER_MINUTE,
    DEFAULT_ASK_PER_MINUTE,
    DEFAULT_CONTACT_EMAILS_PER_DAY,
    DEFAULT_CONTACT_PER_MINUTE,
    DEFAULT_LOOKUP_PER_MINUTE,
    DEFAULT_PENDING_ACTION_PER_MINUTE,
    daily_cap_from_env,
    limiter_from_env,
)
from alethical.api.routers import policy_ads as policy_ad_routes
from alethical.api.routers.mail_upload import (
    router as mail_upload_router,
    admin_router as mail_upload_admin_router,
)
from alethical.api.routers.tv_ads import router as tv_ads_router
from alethical.api.routers.admin import router as admin_router
from alethical.api.routers.finance import router as finance_router
from alethical.api.routers.legislative_activity import router as activity_router
from alethical.api.routers.legislator_rosters import router as roster_router
from alethical.api.routers.finance_workspace import router as finance_workspace_router
from alethical.api.routers.finance_investigation_research import (
    router as research_topic_router,
)
from alethical.api.routers.finance_investigation_documents import (
    router as documentary_router,
)
from alethical.api.routers.finance_identities import router as finance_identities_router
from alethical.api.routers.finance_media_buys import router as finance_media_router
from alethical.api.routers.finance_landing import router as finance_landing_router
from alethical.api.routers.finance_sign_in import router as finance_sign_in_router
from alethical.api.routers.finance_similar_agencies import (
    router as finance_similar_agencies_router,
)
from alethical.api.routers.finance_similar_names import (
    router as finance_similar_names_router,
)
from alethical.api.routers.ask import router as ask_router
from alethical.api.routers.contact import router as contact_router
from alethical.api.routers.candidates import router as candidates_router
from alethical.api.routers.candidate_claims import router as candidate_claims_router
from alethical.api.routers.people import router as people_router
from alethical.api.routers.comments import router as comments_router
from alethical.api.routers.email_subscriptions import (
    router as email_subscriptions_router,
)
from alethical.api.routers.internal import router as internal_router
from alethical.api.routers.search_measurements import (
    router as search_measurements_router,
)
from alethical.api.routers.me import router as me_router
from alethical.api.routers.lobbying import router as lobbying_router
from alethical.api.routers.pending_actions import router as pending_actions_router
from alethical.api.routers.public import (
    MONEY_RECORDS_CACHE_CONTROL,
    MONEY_RECORDS_EDGE_CACHE_CONTROL,
    public_cache_control_for_path,
)
from alethical.api.routers.public import router as public_router
from alethical.api.routers.site_metrics import router as site_metrics_router
from alethical.api.edge_secret import EdgeSecretMiddleware
from alethical.api.readiness import database_schema_is_ready
from alethical.api.request_admission import (
    MAX_IN_FLIGHT_REQUESTS,
    RequestAdmissionMiddleware,
)
from alethical.api.services.contact import log_contact_delivery_readiness
from alethical.api.services.source_refresh_lifespan import source_refresh_lifespan
from alethical.api.services.record_alarm import (
    record_alarm_lifespan,
    record_updates_health,
)
from alethical.api.services.mail_analysis import mail_analysis_lifespan
from alethical.api.services import finance_account_research, finance_national_search
from alethical.api.services.comment_email import comment_email_lifespan
from alethical.api.services.candidate_claim_email import candidate_claim_email_lifespan
from alethical.api.services.address_suggestion_index import (
    get_address_suggestion_index,
    log_capacity,
)
from alethical.logging import configure_logging
from alethical.release import release_commit


@asynccontextmanager
async def email_lifespan(app):
    # Off unless ALETHICAL_ADDRESS_SUGGESTION_INDEX_ENABLED is set; starting an
    # off copy does nothing. Stopping leaves the shared copy for other processes.
    # The capacity line prints whether on or off, for the activation check.
    address_copy = get_address_suggestion_index()
    log_capacity(address_copy)
    address_copy.start()
    finance_national_search.warm()
    finance_account_research.warm_overview()
    try:
        async with (
            comment_email_lifespan(app),
            candidate_claim_email_lifespan(app),
            source_refresh_lifespan(app),
            record_alarm_lifespan(app),
            mail_analysis_lifespan(app),
        ):
            yield
    finally:
        await asyncio.to_thread(address_copy.stop)


def create_app() -> FastAPI:
    configure_logging()
    log_contact_delivery_readiness()
    app = FastAPI(title="Alethical API", version="1.0.0", lifespan=email_lifespan)
    # Added before CORS so overload responses retain the same cross-origin
    # permissions as successful reads and browsers can see the 503 response.
    app.add_middleware(RequestAdmissionMiddleware, max_in_flight=MAX_IN_FLIGHT_REQUESTS)
    cors_origins = os.environ.get(
        "ALETHICAL_CORS_ORIGINS",
        "http://localhost:19006,http://127.0.0.1:19006,http://localhost:8081,http://127.0.0.1:8081,"
        # Alethical.AI's development server (apps/alethical-ai).
        "http://localhost:5174,http://127.0.0.1:5174",
    )
    allowed_origins = [
        origin.strip() for origin in cors_origins.split(",") if origin.strip()
    ]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        # `Age` so the app can learn what the shared caches added to an answer.
        # Every hop between us and a reader raises it by the time it held the
        # response, and it is the only signal that reports that: a body field
        # cannot, because a cache replays a body unchanged. Without this the
        # browser is refused the header and has to assume the worst the window
        # allows, which is safe and needlessly pessimistic
        # (`apps/frontend/src/lib/currentClaimFreshness.ts`, issue 2023).
        # Retry-After lets a browser wait before its existing bounded retry when
        # request admission reports that this service is temporarily full.
        expose_headers=["Age", "Retry-After"],
    )

    @app.middleware("http")
    async def let_any_site_read_the_public_finance_counts(request: Request, call_next):
        """Let every site's browser read Alethical.AI's public landing counts.

        The counts are public and the landing page asks for them without
        credentials, so 1 answer that any site may read serves the page at every
        address it is served from, and no cached copy depends on whether that
        address was on this service's list of allowed sites when the copy was
        made. Signed-in answers keep naming the asking site.
        """
        response = await call_next(request)
        if request.url.path in PUBLIC_EXCEPTIONS:
            response.headers["Access-Control-Allow-Origin"] = "*"
            if "access-control-allow-credentials" in response.headers:
                del response.headers["Access-Control-Allow-Credentials"]
        return response

    @app.middleware("http")
    async def let_our_own_pages_read_their_request_timings(request: Request, call_next):
        """Let a page on our own site see what a request to this service spent its
        time on, rather than only how long it took in total.

        A browser hides a cross-origin request's connection, server wait and
        download from the page that made it, and reports its size as 0, unless the
        answering service says otherwise with this header. The site and this
        service are different addresses, so every measurement of a page load
        stopped at 1 number for the data request and could not say which part of it
        was slow (#2039). On `/bills` that was a 490 ms figure nobody could split.

        The header names an exact origin, so it echoes the asking origin only when
        that origin is already on the list this service accepts requests from, and
        says nothing to anybody else. It exposes timings of our own answers and no
        reader data: a page can already time its own requests end to end, and this
        only breaks that total into its parts.
        """
        response = await call_next(request)
        origin = request.headers.get("origin")
        if origin and origin in allowed_origins:
            response.headers["Timing-Allow-Origin"] = origin
        return response

    @app.middleware("http")
    async def default_public_cache(request: Request, call_next):
        """Stamp a shared-cacheable Cache-Control on anonymous public GET reads
        that don't set their own, so the whole /api/v1 read surface is
        explicitly cacheable for the CDN (docs/operations/api-cdn-setup.md) rather than
        relying on the edge's default guess. Endpoints that vary by user
        (bills/bill_detail with tracking) set their own header first and win; a
        request carrying Authorization (any /me route, authed tracking) is never
        stamped, so no per-user response can be edge-cached.

        Which window a read gets is decided from a named list of paths, never
        from the shape of the address: a route not on the list gets the short
        window, including a brand-new one nobody has classified yet. The list,
        the 2 windows, and the test that separates a dated record from a claim
        about who holds office right now all live in
        alethical/api/routers/public.py."""
        response = await call_next(request)
        if is_private_api_path(request.url.path):
            response.headers["Cache-Control"] = "private, no-store"
            response.headers["Vary"] = ", ".join(
                filter(None, [response.headers.get("Vary"), "Authorization"])
            )
            response.headers["X-Robots-Tag"] = "noindex, nofollow"
            response.headers["Referrer-Policy"] = "no-referrer"
            return response
        if request.url.path.startswith("/api/v1/"):
            # The JSON is a resource the site's pages read, never a page of its
            # own: Google's crawl statistics put JSON at 53% of its requests to us
            # (7 Sep 2026), and a JSON address that ranks would hand a searcher a
            # wall of braces. The header unlists the address without blocking the
            # fetch, so a crawler rendering a page can still read what it needs.
            response.headers.setdefault("X-Robots-Tag", "noindex")
        if (
            request.method == "GET"
            and response.status_code == 200
            and request.url.path.startswith("/api/v1/")
            and "authorization" not in request.headers
            and "cache-control" not in response.headers
        ):
            response.headers["Cache-Control"] = public_cache_control_for_path(
                request.url.path
            )
        if response.headers.get("cache-control") == MONEY_RECORDS_CACHE_CONTROL:
            # Cloudflare's own window for a money record; the browser keeps none
            # (the 2 headers are explained in alethical/api/routers/public.py).
            response.headers["Cloudflare-CDN-Cache-Control"] = (
                MONEY_RECORDS_EDGE_CACHE_CONTROL
            )
        return response

    app.add_exception_handler(HTTPException, http_exception_handler)
    app.add_exception_handler(StarletteHTTPException, http_exception_handler)
    app.add_exception_handler(RequestValidationError, validation_exception_handler)
    app.add_exception_handler(Exception, unexpected_exception_handler)

    # Per-endpoint rate limiters for the paid/third-party call paths (#98).
    # Held on app.state so each app (and each test) gets isolated state.
    app.state.ask_limiter = limiter_from_env(
        "ALETHICAL_ASK_RATE_PER_MIN", DEFAULT_ASK_PER_MINUTE
    )
    app.state.lookup_limiter = limiter_from_env(
        "ALETHICAL_LOOKUP_RATE_PER_MIN", DEFAULT_LOOKUP_PER_MINUTE
    )
    app.state.address_suggestion_limiter = limiter_from_env(
        "ALETHICAL_ADDRESS_SUGGESTION_RATE_PER_MIN",
        DEFAULT_ADDRESS_SUGGESTIONS_PER_MINUTE,
    )
    app.state.contact_limiter = limiter_from_env(
        "ALETHICAL_CONTACT_RATE_PER_MIN", DEFAULT_CONTACT_PER_MINUTE
    )
    app.state.contact_daily_cap = daily_cap_from_env(
        "ALETHICAL_CONTACT_EMAILS_PER_DAY", DEFAULT_CONTACT_EMAILS_PER_DAY
    )
    app.state.finance_sign_in_limiter = limiter_from_env(
        "ALETHICAL_FINANCE_SIGN_IN_RATE_PER_MIN", 10
    )
    app.state.comment_limiter = limiter_from_env("ALETHICAL_COMMENT_RATE_PER_MIN", 60)
    app.state.pending_action_limiter = limiter_from_env(
        "ALETHICAL_PENDING_ACTION_RATE_PER_MIN",
        DEFAULT_PENDING_ACTION_PER_MINUTE,
    )

    app.state.policy_ad_count_limiter = limiter_from_env(
        "ALETHICAL_POLICY_AD_COUNT_RATE_PER_MIN", 120
    )
    app.state.mail_upload_limiter = limiter_from_env(
        "ALETHICAL_MAIL_UPLOAD_RATE_PER_MIN", 60
    )
    app.state.mail_upload_image_gate = asyncio.Semaphore(1)

    @app.middleware("http")
    async def bound_comment_request_size(request: Request, call_next):
        # This is a transport limit, not a public-name length rule. Bound JSON
        # before parsing, including requests without a Content-Length header.
        if (
            request.method in {"POST", "PUT", "DELETE"}
            and not re.fullmatch(
                r"/api/v1/mail-upload/submissions/[0-9a-fA-F-]{36}/images/(front|back)",
                request.url.path,
            )
            and request.url.path.startswith(
                (
                    "/api/v1/mail-upload/",
                    "/api/v1/comments/",
                    "/api/v1/me/comments/",
                    "/api/v1/candidates/",
                    "/api/v1/candidate-claims",
                    "/api/v1/candidate-statements/",
                    "/api/v1/admin/political-ads",
                    "/api/v1/admin/candidate-claims",
                    "/api/v1/admin/candidate-statement-reports",
                    "/api/v1/finance/",
                )
            )
        ):
            # A large printed name can select fingerprints across every page.
            # Keep other Alethical.AI writes at the existing transport limit.
            identity_selection = request.method == "POST" and re.fullmatch(
                r"/api/v1/finance/identities(?:/[0-9a-fA-F-]{36}/confirmations)?/?",
                request.url.path,
            )
            limit = 16 * 1024 * 1024 if identity_selection else 65_536
            body = bytearray()
            async for chunk in request.stream():
                body.extend(chunk)
                if len(body) > limit:
                    headers = {
                        "Cache-Control": "private, no-store",
                        "Referrer-Policy": "no-referrer",
                        "X-Robots-Tag": "noindex, nofollow",
                        "Vary": "Origin, Authorization",
                    }
                    origin = request.headers.get("origin")
                    if origin in allowed_origins:
                        headers["Access-Control-Allow-Origin"] = origin
                        headers["Access-Control-Allow-Credentials"] = "true"
                    return JSONResponse(
                        status_code=413,
                        content={
                            "detail": (
                                "The selected records exceed Alethical's request limit. Use an All records or year selection."
                                if identity_selection
                                else "The request is too large"
                            )
                        },
                        headers=headers,
                    )
            request._body = bytes(body)
        return await call_next(request)

    app.add_api_route(
        "/record-updates/health",
        record_updates_health,
        methods=["GET"],
        include_in_schema=False,
    )

    @app.get("/healthz")
    async def healthz():
        return {"status": "ok"}

    # Read once, at start, because a running process cannot change which commit
    # it was built from, and because this route must never need a worker thread:
    # it is the one thing still answerable when everything else is saturated.
    built_from = release_commit()

    @app.get("/version", response_model=None)
    async def version() -> JSONResponse:
        """Which commit this API was built from, so anyone can ask.

        A merge that never rebuilt the API left no red check, no alert and no
        failed deployment record, and the only way to find it was to read a live
        answer and recognise old behaviour
        ([issue 2046](https://github.com/alethical-org/alethical/issues/2046)).
        This turns that into one request.
        `.github/workflows/api-release-missing.yml` reads it after every merge,
        and by hand it is `curl -s https://api.alethical.com/version`.

        `null` means this process cannot know, which is normal on a laptop and
        is a fault on a deployed release. Never cached: a cached answer here
        would report a version that is no longer running.
        """
        return JSONResponse(
            content={"commit": built_from},
            headers={"Cache-Control": "no-store"},
        )

    @app.get("/readyz", response_model=None)
    def readyz() -> JSONResponse:
        if not database_schema_is_ready():
            return JSONResponse(status_code=503, content={"status": "not_ready"})
        if not finance_national_search.ready_for_traffic():
            return JSONResponse(status_code=503, content={"status": "loading_search"})
        return JSONResponse(content={"status": "ready"})

    app.include_router(mail_upload_router, prefix="/api/v1")
    app.include_router(mail_upload_admin_router, prefix="/api/v1")
    for policy_ad_router in (
        policy_ad_routes.customer,
        policy_ad_routes.admin,
        policy_ad_routes.public,
        policy_ad_routes.owner,
    ):
        app.include_router(policy_ad_router, prefix="/api/v1", tags=["policy-ads"])
    app.include_router(tv_ads_router, prefix="/api/v1")
    app.include_router(admin_router, prefix="/api/v1", tags=["admin"])
    app.include_router(activity_router, prefix="/api/v1", tags=["finance"])
    app.include_router(research_topic_router, prefix="/api/v1", tags=["finance"])
    app.include_router(documentary_router, prefix="/api/v1", tags=["finance"])
    app.include_router(
        finance_workspace_router, prefix="/api/v1/finance", tags=["finance"]
    )
    app.include_router(finance_router, prefix="/api/v1", tags=["finance"])
    app.include_router(finance_identities_router, prefix="/api/v1", tags=["finance"])
    app.include_router(finance_media_router, prefix="/api/v1", tags=["finance"])
    app.include_router(finance_landing_router, prefix="/api/v1", tags=["finance"])
    app.include_router(finance_sign_in_router, prefix="/api/v1", tags=["finance"])
    app.include_router(finance_similar_names_router, prefix="/api/v1", tags=["finance"])
    app.include_router(
        finance_similar_agencies_router, prefix="/api/v1", tags=["finance"]
    )
    app.include_router(roster_router, prefix="/api/v1", tags=["public"])
    app.include_router(public_router, prefix="/api/v1", tags=["public"])
    app.include_router(lobbying_router, prefix="/api/v1", tags=["lobbying"])
    app.include_router(site_metrics_router, prefix="/api/v1", tags=["site-metrics"])
    app.include_router(ask_router, prefix="/api/v1", tags=["ask"])
    app.include_router(contact_router, prefix="/api/v1", tags=["contact"])
    app.include_router(comments_router, prefix="/api/v1", tags=["comments"])
    app.include_router(candidates_router, prefix="/api/v1", tags=["candidates"])
    app.include_router(people_router, prefix="/api/v1", tags=["people"])
    app.include_router(
        candidate_claims_router, prefix="/api/v1", tags=["candidate-claims"]
    )
    app.include_router(
        email_subscriptions_router, prefix="/api/v1", tags=["email-subscriptions"]
    )
    app.include_router(me_router, prefix="/api/v1", tags=["me"])
    app.include_router(
        pending_actions_router, prefix="/api/v1", tags=["pending-actions"]
    )
    app.include_router(internal_router, prefix="/internal/v1", tags=["internal"])
    app.include_router(search_measurements_router, tags=["search-measurements"])
    # Added last, so it runs first: a request that did not come through
    # Cloudflare is refused before any other middleware reads its body, takes an
    # admission place or touches the database. Off unless ALETHICAL_EDGE_SECRET is
    # set (docs/operations/api-cdn-setup.md, "Accepting only traffic that came
    # through Cloudflare").
    app.add_middleware(EdgeSecretMiddleware)
    return app
