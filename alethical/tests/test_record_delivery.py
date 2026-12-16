# ruff: noqa: F811
from datetime import UTC, datetime, timedelta
from decimal import Decimal
import httpx
import pytest

from alethical.api.services import record_delivery as delivery
from alethical.tests.finance_fixtures import finance_api, finance_db  # noqa: F401

NOW = datetime(2026, 12, 15, tzinfo=UTC)
RELEASE = "a" * 40
BILL = {"id": "HF1", "file_type": "HF", "file_number": 1, "title": "Test"}
NOTICE = {
    "id": "a",
    "contributor": "Test",
    "amount": "2000.00",
    "contribution_date": "2026-11-01",
    "pdf_url": "https://example.test/notice.pdf",
    "status": "not_yet_on_a_report",
}
WINDOW = {
    "key": "pre_general",
    "label": "Before the general election",
    "start": "2026-10-20",
    "end": "2026-11-02",
    "notices": [NOTICE],
}


@pytest.mark.parametrize(
    "kind,field,page",
    [
        ("bills", "id", {"page": {"total": 1}, "data": [BILL]}),
        (
            "filings",
            "effective_amendment_index",
            {
                "data": {
                    "state": "reported",
                    "filings": [{"effective_amendment_index": 1}],
                }
            },
        ),
        (
            "notices",
            "id",
            {"data": {"state": "listed", "windows": [WINDOW]}},
        ),
    ],
)
def test_only_matching_record_on_available_page_counts(kind, field, page):
    value = {"bills": "HF1", "filings": 1, "notices": "a"}[kind]
    probe = delivery.Probe("check", "/test", kind, {field: value})
    assert probe.matches(page)
    assert not delivery.Probe("check", "/test", kind, {field: "wrong"}).matches(page)
    if kind != "bills":
        page["data"]["state"] = "unavailable"
        assert not probe.matches(page)
    for bad in (
        None,
        [],
        {},
        {"page": {"total": 0}, "data": []},
        {"data": {"state": "listed", "windows": [None, "bad"]}},
    ):
        assert not probe.matches(bad)


def test_count_catches_hidden_bills_even_with_valid_first_result():
    probe = delivery.Probe("bill-list", "/bills", "bills", {}, 10518)

    def matches(total):
        return probe.matches({"page": {"total": total}, "data": [BILL]})

    assert matches(10518) and matches(10519)
    assert not matches(4055) and not matches("10518")
    assert not probe.matches({"page": {"total": 10518}, "data": []})


@pytest.mark.parametrize(
    "status,reason", [(200, "invalid-response"), (302, "http"), (503, "http")]
)
def test_reader_checks_canonical_url_once_without_redirect(status, reason):
    calls = []

    def serve(request):
        assert request.url.host == "api.alethical.com"
        assert "authorization" not in request.headers
        calls.append(request)
        assert str(request.url) == delivery.API + "/bills?limit=10"
        return httpx.Response(
            status, headers={"Location": "https://example.invalid"}, text="invalid"
        )

    with httpx.Client(
        transport=httpx.MockTransport(serve), follow_redirects=False
    ) as client:
        assert delivery.check(
            client, delivery.Probe("bill-list", "/bills?limit=10", "bills", {})
        ) == delivery.Failure("bill-list", reason, "/bills?limit=10")
    assert len(calls) == 1


def test_no_untrusted_path():
    for value in ("1?foo", "abc", "123/456", " 123", "https://example.invalid"):
        with pytest.raises(ValueError):
            delivery._committee(value)


def test_aggregate_without_a_real_bill_fails():
    sample = delivery.Probe("bill-list", "/bills", "bills", {}, 10518)
    for row in (None, {}, {"id": ""}):
        assert not sample.matches({"page": {"total": 10518}, "data": [row]})


def test_false_is_not_an_original_filing():
    sample = delivery.Probe(
        "filing-page", "/filings", "filings", {"effective_amendment_index": 0}
    )
    assert not sample.matches(
        {
            "data": {
                "state": "reported",
                "filings": [{"effective_amendment_index": False}],
            }
        }
    )


def test_reader_stops_at_size_limit(monkeypatch):
    monkeypatch.setattr(delivery, "MAX_BYTES", 30, raising=False)

    def serve(request):
        return httpx.Response(
            200, json={"page": {"total": 0}, "data": [], "large": "." * 256}
        )

    with httpx.Client(transport=httpx.MockTransport(serve)) as client:
        assert (
            delivery.check(
                client, delivery.Probe("bill-list", "/bills", "bills", {})
            ).reason
            == "invalid-response"
        )


def test_eligible_amendment_and_notice_samples(finance_db, client, monkeypatch):
    from alethical.api.services import campaign_finance_register

    monkeypatch.setattr(campaign_finance_register, "_utc_today", lambda: NOW.date())
    from alethical.db import models as m
    from alethical.db.session import get_db
    from alethical.tests.test_campaign_finance_payments import Published

    db = finance_db
    client.app.dependency_overrides[get_db] = lambda: db
    cutoff = NOW - delivery.GRACE
    Published(db)
    published = m.CampaignFinanceFilingSnapshot(
        fetch_started_at=NOW - timedelta(hours=3),
        fetch_completed_at=NOW - timedelta(hours=2),
        status=m.CampaignFinanceSnapshotStatus.loaded,
    )
    db.add(published)
    db.flush()
    db.merge(m.CampaignFinanceFilingCurrentSnapshot(id=True, snapshot_id=published.id))
    db.add(
        m.CampaignFinanceFiler(
            snapshot_id=published.id,
            registration_number="11223",
            kind=m.CampaignFinanceFilerKind.candidate_committee,
            name="Test",
        )
    )
    db.add(
        m.CampaignFinanceFilingReport(
            snapshot_id=published.id,
            row_number=1,
            registration_number="11223",
            filing_year=2026,
            report_type="G",
            report_name="Pre-General",
            filed_date=cutoff.date(),
            cut_off_date=cutoff.date(),
            effective_amendment_index=1,
            special_election=False,
        )
    )
    copy = m.CampaignFinanceNoticeListCopy(
        fetched_at=NOW - timedelta(hours=1),
        page_sha256="0" * 64,
        notice_count=4,
        covered_years=[2026],
        source_url="https://example.test/notices",
    )
    db.add(copy)
    for i, kind in enumerate(
        (
            "good",
            "unreadable",
            "special",
            "new",
            "party",
            "uncounted",
            "wrong-window",
            "amendment-in-grace",
        )
    ):
        notice = m.CampaignFinanceContributionNotice(
            registration_number="11223",
            filer_kind=m.CampaignFinanceFilerKind.party_unit
            if kind == "party"
            else m.CampaignFinanceFilerKind.candidate_committee,
            filing_year=2025 if kind == "uncounted" else 2026,
            notice_period="General" if kind == "wrong-window" else "PreGeneral",
            board_notice_id=str(i),
            special_election=kind == "special",
            document_hash="0" * 64,
            parse_error="bad" if kind == "unreadable" else None,
            first_listed_at=NOW
            if kind == "new"
            else cutoff - timedelta(minutes=10 - i),
            fetched_at=NOW if kind == "amendment-in-grace" else cutoff,
            last_listed_at=NOW,
            contributor_name="Test Contributor",
            contribution_date=datetime(2026, 11, 1).date(),
            amount=Decimal("2500"),
        )
        db.add(notice)
        if kind == "good":
            eligible = notice
    db.flush()
    filing, landing = delivery.filing_probes(db, cutoff)
    assert landing.path == "/campaign-finance/filings?limit=5"
    landing_data = client.get("/api/v1" + landing.path).json()
    assert landing.matches(landing_data)
    landing_data["data"]["filings"][0]["filed_date"] = None
    assert not landing.matches(landing_data)
    assert filing.expected["effective_amendment_index"] == 1
    registration = filing.expected["registration_number"]
    assert filing.path == f"/committees/{registration}/filings?limit=100&offset=0"
    (notice_probe,) = delivery.notice_probes(db, cutoff)
    assert notice_probe.expected["id"] == str(eligible.id)
    for probe in (filing, notice_probe):
        response = client.get("/api/v1" + probe.path)
        assert response.status_code == 200
        assert probe.matches(response.json()), probe.name
    data = client.get("/api/v1" + notice_probe.path).json()["data"]
    eligible_response = next(
        row
        for window in data["windows"]
        for row in window["notices"]
        if row["id"] == str(eligible.id)
    )
    assert "treasurer_name" not in eligible_response
    eligible_response["amount"] = "1.00"
    assert not notice_probe.matches({"data": data})
    stale = client.get("/api/v1" + filing.path).json()
    stale["data"]["snapshot_id"] = "prior"
    assert not filing.matches(stale)
    assert [p.site for p in delivery._site_probes([notice_probe])] == ["com", "ai"]

    # The newest successful source copy no longer claims 2026 coverage. A
    # 2026 notice can remain stored while the public page properly hides it.
    copy.covered_years = [2027]
    db.flush()
    assert list(delivery.notice_probes(db, cutoff)) == []
    assert (
        client.get("/api/v1" + notice_probe.path).json()["data"]["state"]
        == "not_covered"
    )

    # Fresh replacement snapshots get the same grace as new bills and notices.
    published.fetch_completed_at = NOW
    db.flush()
    assert list(delivery.filing_probes(db, cutoff)) == []


def test_readback_uses_current_scope_and_excludes_just_added_bills(seed_database):
    from datetime import timedelta
    from sqlalchemy import select
    from alethical.db import models as m
    from alethical.db.session import get_session_factory

    with get_session_factory()() as db:
        scope = delivery.current_legislature_scope(db)
        other = db.scalar(select(m.Bill).where(m.Bill.session_id == scope.primary.id))
        now = datetime.now(UTC) + timedelta(days=1)
        for number, created in ((98761, now - delivery.GRACE), (98762, now)):
            db.add(
                m.Bill(
                    session_id=scope.primary.id,
                    chamber_id=other.chamber_id,
                    bill_key=f"94-2025-SF{number}",
                    file_type="SF",
                    file_number=number,
                    title="Test",
                    created_at=created,
                )
            )
        db.flush()
        probes = list(delivery.bill_probes(db, now - delivery.GRACE))
        assert {p.name for p in probes} == {
            "bill-list",
            "bill-search",
            "bill-directory",
        }
        paths = [p.path for p in probes]
        assert any("98761" in path for path in paths)
        assert not any("98762" in path for path in paths)
        assert any(path.endswith("&q=SF98761") for path in paths)
        db.rollback()


def test_bad_family_does_not_hide_other_checks_or_leak_details(monkeypatch):
    from alethical.db.session import get_engine

    def fail(*_):
        raise RuntimeError("private text")

    runs = []
    monkeypatch.setattr(delivery, "bill_probes", fail)
    monkeypatch.setattr(
        delivery,
        "filing_probes",
        lambda *_: [delivery.Probe("filing-page", "/test", "filings", {"id": "a"})],
    )
    monkeypatch.setattr(delivery, "notice_probes", fail)

    def check(client, probe):
        runs.append(probe.name)
        return delivery.Failure(probe.name, "content", probe.path)

    monkeypatch.setattr(delivery, "check", check)
    assert delivery.delivery_problems(
        get_engine(), {"legislative", "campaign"}, NOW
    ).failures == [
        delivery.Failure("bill-sample"),
        delivery.Failure("filing-page", "content", "/test"),
    ]
    assert runs == ["filing-page"]


@pytest.mark.asyncio
async def test_hosted_readback_is_separate_and_survives_errors(monkeypatch):
    import asyncio
    from types import SimpleNamespace
    from alethical.api.services import record_alarm as alarm
    from alethical.pipeline import record_refresh

    app = SimpleNamespace(state=SimpleNamespace())
    calls = []

    def read(engine, families, now, **kwargs):
        calls.append(families)
        if len(calls) in (1, 2):
            raise RuntimeError("sensitive")
        return delivery.DeliverySample(
            [delivery.Failure("bill-search", "http", "/bills")], release_ready=True
        )

    sent = []
    monkeypatch.setattr(record_refresh, "enabled_families", lambda: {"legislative"})
    monkeypatch.setattr(delivery, "delivery_problems", read)
    monkeypatch.setattr(alarm, "observe", lambda **kw: set())
    # The independent TV check can report a problem during a reader outage.
    monkeypatch.setattr(
        alarm, "national_fcc_problems", lambda now: {"national-fcc-access"}
    )
    monkeypatch.setattr(
        alarm,
        "capture_operational_error",
        lambda exc, **kw: sent.append(kw["operation"]) or "event",
    )
    monkeypatch.setattr(alarm, "DELIVERY_START", 0.01, raising=False)
    monkeypatch.setattr(alarm, "DELIVERY_INTERVAL", 0.01, raising=False)
    monkeypatch.setenv("ALETHICAL_RELEASE_COMMIT", RELEASE)
    monkeypatch.delenv("RAILWAY_ENVIRONMENT_NAME", raising=False)
    async with alarm.record_alarm_lifespan(app):
        await asyncio.sleep(0.04)
        assert not calls
    monkeypatch.setenv("RAILWAY_ENVIRONMENT_NAME", "production")
    async with alarm.record_alarm_lifespan(app):
        async with asyncio.timeout(2):
            while len(calls) < 4:
                await asyncio.sleep(0.01)
        assert app.state.record_alarm.ok
    count = len(calls)
    await asyncio.sleep(0.04)
    assert len(calls) == count
    assert sorted(sent) == [
        "bill-search-http",
        "delivery-unavailable",
        "national-fcc-access",
    ]


def test_real_public_bill_probes_require_fields_the_sites_display(client):
    from alethical.db.session import get_session_factory

    with get_session_factory()() as db:
        probes = list(delivery.bill_probes(db, datetime.now(UTC) + timedelta(days=1)))
    assert any(p.name == "bill-list" for p in probes)
    assert any(p.name == "bill-directory" and "q=" not in p.path for p in probes)
    for probe in probes:
        response = client.get("/api/v1" + probe.path)
        assert response.status_code == 200
        body = response.json()
        assert probe.matches(body), probe.name
        if len(body["data"]) > 1:
            truncated = {**body, "data": body["data"][:-1]}
            assert not probe.matches(truncated), probe.name
        body["data"] = [{"id": row["id"]} for row in body["data"]]
        assert not probe.matches(body), probe.name


def test_bare_ai_bill_page_needs_a_verified_account(finance_api):
    path = "/api/v1/finance/research/bills"
    assert finance_api.get(path, headers={"Authorization": ""}).status_code == 401
    overview = finance_api.get(path)
    assert overview.status_code == 200
    assert overview.json()["data"]["active_tab"] == "overview"
    response = finance_api.get(path + "?tab=bills&q=SF1832")
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["active_tab"] == "bills"
    assert any(row["fields"]["bill"].endswith("SF1832") for row in data["findings"])


def test_reader_drops_a_notice_without_the_fields_required_on_screen():
    probe = delivery.Probe("notice-page", "/test", "notices", {"id": "sample"})
    assert not probe.matches(
        {
            "data": {
                "state": "listed",
                "windows": [
                    {
                        "key": "pre_general",
                        "label": "Before the general election",
                        "start": "2026-10-20",
                        "end": "2026-11-02",
                        "notices": [{"id": "sample"}],
                    }
                ],
            }
        }
    )


def test_sample_request_does_not_log_the_registration_number(caplog):
    import logging

    path = "/committees/8573912/filings?limit=100&offset=0"

    def serve(request):
        assert request.url.path == "/api/v1/committees/8573912/filings"
        return httpx.Response(503)

    with caplog.at_level(logging.INFO, logger="httpx"):
        with httpx.Client(transport=httpx.MockTransport(serve)) as client:
            assert (
                delivery.check(
                    client, delivery.Probe("filing-page", path, "filings", {})
                ).reason
                == "http"
            )
        logging.getLogger("httpx").info("unrelated request marker")
    assert "8573912" not in caplog.text
    assert "unrelated request marker" in caplog.text


def test_expired_budget_does_not_report_an_unattempted_page_as_broken(monkeypatch):
    from alethical.db.session import get_engine

    times = iter((0, 1, 2, 46))
    monkeypatch.setattr(delivery, "monotonic", lambda: next(times))
    monkeypatch.setattr(
        delivery,
        "bill_probes",
        lambda *_: [delivery.Probe("bill-list", "/test", "bills", {})],
    )
    failed = delivery.Failure("bill-list", "content", "/test")
    monkeypatch.setattr(delivery, "check", lambda *_: failed)
    assert delivery.delivery_problems(
        get_engine(), {"legislative", "campaign"}, NOW
    ).failures == [failed, delivery.Failure("delivery-unavailable")]


def test_sample_reads_the_public_version_endpoint_and_keeps_the_reader_url(monkeypatch):
    from fastapi.testclient import TestClient

    from alethical.api.main import create_app
    from alethical.db.session import get_engine

    monkeypatch.delenv("RAILWAY_ENVIRONMENT_NAME", raising=False)
    monkeypatch.setenv("ALETHICAL_RELEASE_COMMIT", RELEASE)
    with TestClient(create_app()) as app:
        version = app.get("/version")
    assert version.headers["Cache-Control"] == "no-store"
    calls = []
    bill_path = f"/bills?{delivery.CARD_PAGE}&scope=legislature&sort=progress"

    def serve(request):
        url = str(request.url)
        calls.append(url)
        if url == delivery.ORIGIN + "/version":
            return httpx.Response(
                version.status_code, content=version.content, headers=version.headers
            )
        assert url == delivery.API + bill_path
        return httpx.Response(
            200,
            headers={"Access-Control-Allow-Origin": request.headers["origin"]},
            json={"page": {"total": 1}, "data": [BILL]},
        )

    client = httpx.Client(transport=httpx.MockTransport(serve))
    monkeypatch.setattr(delivery.httpx, "Client", lambda **kwargs: client)
    monkeypatch.setattr(
        delivery,
        "bill_probes",
        lambda *_: [delivery.Probe("bill-list", bill_path, "bills", {}, 1)],
    )
    sample = delivery.delivery_problems(
        get_engine(), {"legislative"}, NOW, expected_release=RELEASE
    )
    assert sample.release_ready
    assert not sample.failures
    assert calls == [delivery.ORIGIN + "/version", delivery.API + bill_path]


def _drive_delivery(monkeypatch, frames, *, already_ready=False, commit=RELEASE):
    from alethical.api.services import record_alarm as alarm
    from alethical.pipeline import record_refresh

    sent = []
    version_checks = []
    answers = iter(answer for _, answer in frames)

    def read(*_args, expected_release):
        version_checks.append(expected_release)
        answer = next(answers)
        if isinstance(answer, Exception):
            raise answer
        return answer

    monkeypatch.setattr(record_refresh, "enabled_families", lambda: {"legislative"})
    monkeypatch.setattr(delivery, "delivery_problems", read)
    monkeypatch.setattr(
        alarm,
        "capture_operational_error",
        lambda exc, **kw: sent.append(kw["operation"]) or "event",
    )
    alerts = alarm.DeliveryAlerts(commit=commit)
    if already_ready:
        alerts.ready_at = NOW - timedelta(hours=1)
    observed = []
    for minute, _answer in frames:
        alarm.delivery_tick(alerts, now=NOW + timedelta(minutes=minute))
        observed.append(list(sent))
    return observed, version_checks


def test_old_copy_through_two_samples_during_release_is_not_a_delivery_failure(
    monkeypatch,
):
    old = delivery.Failure("bill-search", "content", "/bills?q=HF1")
    stale = delivery.DeliverySample([old])
    warming = delivery.DeliverySample([old], release_ready=True)
    good = delivery.DeliverySample()
    sends, versions = _drive_delivery(
        monkeypatch, [(0, stale), (5, stale), (10, warming), (15, good)]
    )
    assert sends == [[], [], [], []]
    assert versions == [RELEASE, RELEASE, RELEASE, None]


def test_version_never_ready_is_reported_and_cannot_hide_ongoing_bad_reads(monkeypatch):
    stale = delivery.DeliverySample(
        [delivery.Failure("bill-search", "content", "/bills?q=HF1")]
    )
    sends, _ = _drive_delivery(
        monkeypatch, [(0, stale), (5, stale), (10, stale), (15, stale)]
    )
    assert sends == [
        [],
        [],
        [],
        ["bill-search-content", "delivery-version-unavailable"],
    ]


def test_old_release_failure_cannot_confirm_first_bad_response_after_release(
    monkeypatch,
):
    stale = delivery.DeliverySample(
        [delivery.Failure("bill-search", "content", "/bills?q=HF1")]
    )
    new = delivery.DeliverySample(release_ready=True)
    sends, _ = _drive_delivery(
        monkeypatch, [(0, stale), (5, stale), (10, new), (16, stale), (22, stale)]
    )
    assert sends == [[], [], [], [], ["bill-search-content"]]


def test_pending_release_and_missing_commit_still_report_database_errors(monkeypatch):
    unavailable = delivery.DeliverySample([delivery.Failure("notice-sample")])
    sends, _ = _drive_delivery(
        monkeypatch, [(0, unavailable), (5, RuntimeError("private text"))]
    )
    assert sends == [["notice-sample"], ["notice-sample", "delivery-unavailable"]]
    sends, _ = _drive_delivery(monkeypatch, [(0, unavailable)], commit=None)
    assert sends == [["delivery-version-unknown", "notice-sample"]]


@pytest.mark.parametrize(
    "name,alert_minute", [("bill-directory", 10), ("notice-page", 5)]
)
def test_stale_responses_report_after_their_confirmation_window(
    monkeypatch, name, alert_minute
):
    stale = delivery.DeliverySample([delivery.Failure(name, "content", "/test")])
    sends, _ = _drive_delivery(
        monkeypatch, [(0, stale), (5, stale), (10, stale)], already_ready=True
    )
    assert sends == [
        ([] if minute < alert_minute else [name + "-content"]) for minute in (0, 5, 10)
    ]


def test_confirms_intermittent_errors_per_path_and_reason(monkeypatch):
    first = delivery.Failure("bill-directory", "http", "/bills?q=HF1")
    second = delivery.Failure("bill-directory", "http", "/bills?q=HF2")
    other_reason = delivery.Failure("bill-directory", "transport", first.path)
    notice = delivery.Failure(
        "notice-page", "http", "/committees/123456/notices?year=2026"
    )
    frames = [(0, [first]), (5, [second, other_reason, notice]), (10, [first, notice])]
    sends, _ = _drive_delivery(
        monkeypatch,
        [(minute, delivery.DeliverySample(failures)) for minute, failures in frames],
        already_ready=True,
    )
    assert sends == [[], [], ["bill-directory-http", "notice-page-http"]]


@pytest.mark.parametrize("reason", ["transport", "content"])
def test_persistent_failure_even_if_each_sample_changes_record(monkeypatch, reason):
    frames = [
        (
            n * 5,
            delivery.DeliverySample(
                [delivery.Failure("bill-search", reason, f"/bills?q=HF{n}")]
            ),
        )
        for n in range(3)
    ]
    sends, _ = _drive_delivery(monkeypatch, frames, already_ready=True)
    assert sends == [[], [], [f"bill-search-{reason}"]]


def test_changing_records_need_three_consecutive_checks_on_current_release(monkeypatch):
    def miss(n, ready=False):
        return delivery.DeliverySample(
            [delivery.Failure("bill-search", "content", f"/bills?q=HF{n}")],
            release_ready=ready,
        )

    frames = [
        (0, miss(1)),
        (5, miss(2, True)),
        (12, miss(3)),
        (17, delivery.DeliverySample()),
        (22, miss(4)),
        (37, miss(5)),
        (42, miss(6)),
    ]
    sends, _ = _drive_delivery(monkeypatch, frames)
    assert all(not row for row in sends)


def test_reader_origin_and_browser_permission_must_both_match():
    paths = []

    def serve(request):
        paths.append(request.headers.get("origin"))
        assert (
            "authorization" not in request.headers and "cookie" not in request.headers
        )
        return httpx.Response(
            200,
            headers={"Access-Control-Allow-Origin": "https://www.alethical.com"},
            json={
                "page": {"total": 1},
                "data": [{**BILL, "file_number": 1, "summary_available": False}],
            },
        )

    with httpx.Client(transport=httpx.MockTransport(serve)) as client:
        assert (
            delivery.check(
                client, delivery.Probe("bill-search", "/bills", "bills", {"id": "HF1"})
            )
            is None
        )
        failure = delivery.check(
            client,
            delivery.Probe("bill-directory", "/bills", "directory", {"id": "HF1"}),
        )
        assert paths == ["https://www.alethical.com", "https://alethical.ai"]
        assert failure and failure.reason == "browser-access"


def test_fresh_records_measured_without_skipping_mature_guard(monkeypatch, caplog):
    from alethical.db.session import get_engine

    checked = []

    def build(db, cutoff):
        fresh = cutoff == NOW
        return [
            delivery.Probe(
                "bill-search",
                "/unlogged-identifier-" + ("new" if fresh else "old"),
                "bills",
                {"id": "unlogged-identifier"},
                observed_at=NOW - timedelta(minutes=3 if fresh else 21),
            )
        ]

    def check(client, probe):
        checked.append(probe.path)
        return delivery.Failure(probe.name, "content", probe.path)

    monkeypatch.setattr(delivery, "bill_probes", build)
    monkeypatch.setattr(delivery, "check", check)
    with caplog.at_level("INFO"):
        result = delivery.delivery_problems(get_engine(), {"legislative"}, NOW)
        assert checked == ["/unlogged-identifier-old", "/unlogged-identifier-new"]
        assert result.failures == [
            delivery.Failure("bill-search", "content", checked[0])
        ]
        monkeypatch.setattr(delivery, "check", lambda *_: None)
        assert not delivery.delivery_problems(
            get_engine(), {"legislative"}, NOW
        ).failures
    assert "unlogged-identifier" not in caplog.text
    assert "result=content" in caplog.text and "result=matched" in caplog.text
    assert "site=com" in caplog.text and "since_bill_insert_seconds=" in caplog.text


def test_ai_search_needs_current_bill_and_excludes_prior_or_special(client):
    from alethical.db.session import get_session_factory

    with get_session_factory()() as db:
        regular = list(delivery.bill_probes(db, datetime.now(UTC) + timedelta(days=1)))
    extra = [p for p in delivery._site_probes(regular) if p.name == "ai-bill-lookup"]
    assert extra and extra[0].site == "ai"
    probe = extra[0]
    assert probe.path.startswith("/search?q=") and probe.path.endswith(
        "&types=bills&limit=20"
    )
    result = client.get("/api/v1" + probe.path).json()
    assert probe.matches(result)
    result["data"]["bills"][0]["id"] = "different"
    assert not probe.matches(result)
    earlier = delivery.Probe(
        "bill-directory", "/bills?q=SF2&session=old", "directory", {"id": "old"}
    )
    assert list(delivery._site_probes([earlier])) == [earlier]


def test_roll_call_checks_include_individual_votes_and_both_sites(client):
    from alethical.db.session import get_session_factory
    from sqlalchemy import select
    from alethical.db import models as m
    from alethical.db.session import get_db

    with get_session_factory()() as db:
        # Other tests may leave nonofficial keys in the database. A real
        # bill key and an isolated newest event exercise both actual routes.
        scope = delivery.current_legislature_scope(db)
        source = db.scalar(
            select(m.Bill).where(
                m.Bill.session_id == scope.primary.id, m.Bill.file_type == "SF"
            )
        )
        bill = m.Bill(
            session_id=scope.primary.id,
            chamber_id=source.chamber_id,
            bill_key="94-2025-SF98763",
            file_type="SF",
            file_number=98763,
            title="Vote check",
        )
        db.add(bill)
        db.flush()
        cutoff = datetime.now(UTC) + timedelta(days=1)
        ids = db.scalars(select(m.Legislator.id).limit(2)).all()
        event = m.VoteEvent(
            bill_id=bill.id,
            chamber_id=bill.chamber_id,
            yes_count=1,
            no_count=1,
            occurred_at=NOW,
            updated_at=cutoff,
            motion_text="Test",
            records=[
                m.VoteRecord(legislator_id=k, vote_value=v)
                for k, v in zip(ids, [m.VoteValue.yes, m.VoteValue.no], strict=True)
            ],
        )
        db.add(event)
        db.flush()
        checks = list(delivery.vote_probes(db, cutoff))
        assert checks[0].expected["id"] == str(event.id)
        client.app.dependency_overrides[get_db] = lambda: db
        try:
            _assert_roll_calls(client, checks)
        finally:
            client.app.dependency_overrides.pop(get_db)
            db.rollback()


def _assert_roll_calls(client, checks):
    assert [p.site for p in checks] == ["com", "ai"]
    for probe in checks:
        response = client.get("/api/v1" + probe.path)
        assert response.status_code == 200
        result = response.json()
        assert probe.matches(result)
        row = (
            next(r for r in result["data"] if r["id"] == probe.expected["id"])
            if probe.site == "com"
            else result["data"]
        )
        row["records"].reverse()
        assert probe.matches(result)
        row["records"][0]["vote_value"] = "wrong"
        assert not probe.matches(result)
        row["records"] = []
        assert not probe.matches(result)
