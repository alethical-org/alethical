# ruff: noqa: F811
from datetime import UTC, datetime, timedelta
from decimal import Decimal
import httpx
import pytest

from alethical.api.services import record_delivery as delivery
from alethical.tests.finance_fixtures import finance_api, finance_db  # noqa: F401

NOW = datetime(2026, 12, 15, tzinfo=UTC)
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


@pytest.mark.parametrize("status", [200, 302, 500, 503])
def test_reader_retry_keeps_origin_fixed(status):
    calls = []

    def serve(request):
        assert request.url.host == "api.alethical.com"
        assert "authorization" not in request.headers
        calls.append(request)
        if len(calls) == 1:
            return httpx.Response(
                status, headers={"Location": "https://example.invalid"}, text="invalid"
            )
        return httpx.Response(200, json={"page": {"total": 0}, "data": []})

    with httpx.Client(
        transport=httpx.MockTransport(serve), follow_redirects=False
    ) as client:
        assert delivery.check(
            client, delivery.Probe("bill-list", "/bills", "bills", {})
        )
    assert len(calls) == 2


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
        assert not delivery.check(
            client, delivery.Probe("bill-list", "/bills", "bills", {})
        )


def test_eligible_amendment_and_notice_samples(finance_db, client):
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
    (filing,) = delivery.filing_probes(db, cutoff)
    assert filing.expected["effective_amendment_index"] == 1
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
        assert "98761" in str(probes) and "98762" not in str(probes)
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
    monkeypatch.setattr(
        delivery, "check", lambda client, p: runs.append(p.name) or False
    )
    assert delivery.delivery_problems(
        get_engine(), {"legislative", "campaign"}, NOW
    ) == ["bill-sample", "filing-page"]
    assert runs == ["filing-page"]


@pytest.mark.asyncio
async def test_hosted_readback_is_separate_and_survives_errors(monkeypatch):
    import asyncio
    from types import SimpleNamespace
    from alethical.api.services import record_alarm as alarm
    from alethical.pipeline import record_refresh

    app = SimpleNamespace(state=SimpleNamespace())
    calls = []

    def read(engine, families, now):
        calls.append(families)
        if len(calls) in (1, 2):
            raise RuntimeError("sensitive")
        return ["bill-search"]

    sent = []
    monkeypatch.setattr(record_refresh, "enabled_families", lambda: {"legislative"})
    monkeypatch.setattr(delivery, "delivery_problems", read)
    monkeypatch.setattr(alarm, "observe", lambda **kw: set())
    monkeypatch.setattr(
        alarm,
        "capture_operational_error",
        lambda exc, **kw: sent.append(kw["operation"]) or "event",
    )
    monkeypatch.setattr(alarm, "DELIVERY_START", 0.01, raising=False)
    monkeypatch.setattr(alarm, "DELIVERY_INTERVAL", 0.01, raising=False)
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
    assert sent == ["delivery-unavailable", "bill-search"]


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

    path = "/committees/8573912/filings?limit=20"

    def serve(request):
        assert request.url.path == "/api/v1/committees/8573912/filings"
        return httpx.Response(503)

    with caplog.at_level(logging.INFO, logger="httpx"):
        with httpx.Client(transport=httpx.MockTransport(serve)) as client:
            assert not delivery.check(
                client, delivery.Probe("filing-page", path, "filings", {})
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
    monkeypatch.setattr(delivery, "check", lambda *_: False)
    assert delivery.delivery_problems(
        get_engine(), {"legislative", "campaign"}, NOW
    ) == ["bill-list", "delivery-unavailable"]


def test_delivery_requires_two_consecutive_failures_of_the_same_sample(monkeypatch):
    from alethical.api.services import record_alarm as alarm
    from alethical.pipeline import record_refresh

    sent = []
    answers = iter(
        [["bill-list"], [], ["bill-list"], ["bill-directory"], ["bill-directory"]]
    )
    monkeypatch.setattr(record_refresh, "enabled_families", lambda: {"legislative"})
    monkeypatch.setattr(delivery, "delivery_problems", lambda *args: next(answers))
    monkeypatch.setattr(
        alarm,
        "capture_operational_error",
        lambda exc, **kw: sent.append(kw["operation"]) or "event",
    )
    alerts = alarm.Alerts()
    for _ in range(4):
        alarm.delivery_tick(alerts)
        assert not sent
    alarm.delivery_tick(alerts)
    assert sent == ["bill-directory"]
