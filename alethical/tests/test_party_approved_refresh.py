"""Scheduled party reads rotate, discover new filing years and follow actual amendments."""

from contextlib import nullcontext
from datetime import UTC, datetime
from types import SimpleNamespace
from uuid import uuid4

import pytest
from sqlalchemy import select

from alethical.db import models as m
from alethical.db.approved_spending import ApprovedReport
from alethical.pipeline import party_approved_refresh as refresh
from alethical.pipeline.campaign_finance_filings import CatalogueReport
from alethical.pipeline.party_approved_index import publish
from alethical.tests.finance_fixtures import finance_db  # noqa: F401
from alethical.tests.test_party_approved_spending import ORIGINAL, DAY, parse
from scripts import index_party_approved_spending as index

# ruff: noqa: F811
NOW = datetime(2026, 12, 7, tzinfo=UTC)
LEASE = SimpleNamespace(refusal=lambda: None)


def test_rotation_gives_discovery_a_turn_and_retries_a_previous_failure():
    indexed = {("1", 2026), ("2", 2026), ("3", 2026), ("4", 2025)}
    positive = {("8", 2026), ("9", 2024)}
    progress = {}
    seen = []
    for n in range(5):
        queue = refresh.cohort_order(indexed, positive, progress, 2026)
        assert len(queue) == len(set(queue)) == 3
        for payer, year in queue:
            progress[f"{payer}/{year}"] = {"attempt": str(n)}
        seen.extend(queue)
    assert set(seen) == indexed | positive
    assert seen.count(("8", 2026)) > 1


def test_cohorts_come_from_index_and_the_published_positive_party_figure(finance_db):
    from sqlalchemy.dialects.postgresql import insert

    publish(finance_db, ORIGINAL, parse(), uuid4())
    snapshots = []
    for _ in range(2):
        snap = m.CampaignFinanceFilingSnapshot(
            fetch_started_at=NOW,
            fetch_completed_at=NOW,
            status=m.CampaignFinanceSnapshotStatus.loaded,
        )
        finance_db.add(snap)
        finance_db.flush()
        snapshots.append(snap)
    pointer = m.CampaignFinanceFilingCurrentSnapshot
    finance_db.execute(
        insert(pointer)
        .values(id=True, snapshot_id=snapshots[0].id)
        .on_conflict_do_update(
            index_elements=[pointer.id], set_={"snapshot_id": snapshots[0].id}
        )
    )
    kind = m.CampaignFinanceFilerKind
    for payer, source_year, amount, snapshot, filer_kind in [
        ("20004", 2025, 1, snapshots[0], kind.party_unit),
        ("20005", 2027, 0, snapshots[0], kind.party_unit),
        ("20006", 2026, 10, snapshots[1], kind.party_unit),
        ("19004", 2026, 12, snapshots[0], kind.candidate_committee),
    ]:
        f = m.CampaignFinanceFiling(
            snapshot_id=snapshot.id,
            registration_number=payer,
            filing_year=source_year,
            filer_kind=filer_kind,
            segment_start=source_year,
            segment_end=source_year + 1,
            block_heading=str(source_year),
            response_hash="a" * 64,
            archive_line=1,
        )
        f.figures.append(
            m.CampaignFinanceFilingFigure(
                line_key="approved_expenditures",
                label_as_served="Approved expenditures",
                amount=amount,
            )
        )
        finance_db.add(f)
    finance_db.flush()
    indexed, positive = refresh.eligible_cohorts(finance_db, 2027)
    assert indexed == {("20003", 2026), ("20003", 2027)}
    assert positive == {("20004", 2025)}


def test_daily_turn_supersedes_edition_even_if_pdf_is_unavailable_then_retries(
    finance_db, monkeypatch
):
    publish(finance_db, ORIGINAL, parse(), uuid4())
    finance_db.commit()
    listed = CatalogueReport(
        "20003", 2026, "E", "Pre-general", DAY, False, 3, 2, None, (0, 3)
    )
    monkeypatch.setattr(index, "fetch_catalogue", lambda *_: (None, [listed], []))
    calls = []

    def get_pdf(_http, **form):
        calls.append(form["amendment_index"])
        if len(calls) == 1:
            return None, index.DocumentOutcome.not_released, "Not released"
        return SimpleNamespace(body=b"original"), index.DocumentOutcome.served, ""

    monkeypatch.setattr(index, "fetch_document", get_pdf)
    monkeypatch.setattr(index, "parse_pdf", lambda *a, **kw: parse())
    first = refresh.refresh_party_approved(finance_db, lease=LEASE, now=NOW)
    assert first.failures and first.missing and first.published == 0
    assert refresh.missing_periods(finance_db, "20003", 2026) == ["E"]
    next_day = refresh.refresh_party_approved(finance_db, lease=LEASE, now=NOW)
    assert next_day.published == 1 and next_day.rows == 3 and not next_day.missing
    again = refresh.refresh_party_approved(finance_db, lease=LEASE, now=NOW)
    assert again.published == 0 and not again.failures and calls == [3, 3]
    assert sorted(finance_db.scalars(select(ApprovedReport.amendment))) == [0, 3]


def test_posted_edition_gets_a_turn_ahead_of_placeholders(finance_db, monkeypatch):
    from dataclasses import replace

    from alethical.pipeline.party_approved_index import record_catalogue

    future = replace(ORIGINAL, report_type="A", amendment=None)
    record_catalogue(
        finance_db,
        payer=ORIGINAL.payer,
        year=ORIGINAL.year,
        checked_at=NOW,
        editions=[future, ORIGINAL],
        batch=uuid4(),
    )
    finance_db.commit()
    entries = [
        CatalogueReport(
            e.payer,
            e.year,
            e.report_type,
            e.report_type,
            e.cutoff,
            e.special,
            e.amendment,
            None,
            None,
        )
        for e in (future, ORIGINAL)
    ]
    monkeypatch.setattr(
        refresh,
        "eligible_cohorts",
        lambda *_: (set(), {(ORIGINAL.payer, ORIGINAL.year)}),
    )
    monkeypatch.setattr(index, "fetch_catalogue", lambda *_: (None, entries, []))
    calls = []

    def get_pdf(_http, **form):
        calls.append(form["report_type"])
        return SimpleNamespace(body=b"original"), index.DocumentOutcome.served, ""

    monkeypatch.setattr(index, "fetch_document", get_pdf)
    monkeypatch.setattr(index, "parse_pdf", lambda *a, **kw: parse())
    turn = refresh.refresh_party_approved(finance_db, lease=LEASE, now=NOW)
    assert calls == [ORIGINAL.report_type]
    assert turn.published == 1
    assert refresh.missing_periods(finance_db, ORIGINAL.payer, ORIGINAL.year) == ["A"]
    assert any("missing editions in periods A" in item for item in turn.missing)


def test_exact_independent_release_clears_stale_pending_period(finance_db, monkeypatch):
    from dataclasses import replace

    from alethical.pipeline.party_approved_index import record_catalogue

    key = f"{ORIGINAL.payer}/{ORIGINAL.year}"
    advertised = replace(ORIGINAL, amendment=1)
    record_catalogue(
        finance_db,
        payer=ORIGINAL.payer,
        year=ORIGINAL.year,
        checked_at=NOW,
        editions=[advertised],
        batch=uuid4(),
    )
    publish(finance_db, ORIGINAL, parse(), uuid4())
    finance_db.commit()
    refresh.state_set(
        finance_db,
        refresh.STATE,
        {
            key: {
                "attempt": NOW.isoformat(),
                "outstanding": "missing editions in periods E",
                "failed": False,
            }
        },
    )
    monkeypatch.setattr(refresh, "cohort_order", lambda *_: [])
    before = refresh.refresh_party_approved(finance_db, lease=LEASE, now=NOW)
    assert before.missing == [f"{key}: missing editions in periods E"]

    publish(finance_db, advertised, parse(), uuid4())
    finance_db.commit()
    after = refresh.refresh_party_approved(finance_db, lease=LEASE, now=NOW)
    assert not after.missing
    assert not after.failures
    assert refresh.state_get(finance_db, refresh.STATE)[key]["outstanding"] == ""


def test_budget_counts_retries_and_stops_an_oversized_body():
    import time
    from unittest.mock import Mock

    response = SimpleNamespace(
        status_code=200,
        headers={},
        iter_content=lambda _: iter([b"123", b"456", b"789"]),
    )
    session = Mock()
    session.post.side_effect = lambda *a, **k: nullcontext(response)
    http = refresh.BoardReadBudget(session, time.monotonic() + 5, 2, 12)
    assert http.post("https://example.test").content == b"123456789"
    with pytest.raises(refresh.BatchBudgetExhausted, match="body budget"):
        http.post("https://example.test")
    assert session.post.call_count == 2
    http = refresh.BoardReadBudget(session, time.monotonic() + 5, 1, 99)
    http.post("https://example.test")
    with pytest.raises(refresh.BatchBudgetExhausted, match="request or elapsed"):
        http.post("https://example.test")
    assert session.post.call_count == 3


def test_lost_lease_never_reads_or_advances_progress():
    result = refresh.refresh_party_approved(
        None, lease=SimpleNamespace(refusal=lambda: "another writer")
    )
    assert result.failures == ["another writer"] and not result.attempts


def test_interrupted_turn_counts_commits_and_records_unfinished_cohort(
    finance_db, monkeypatch
):
    from dataclasses import replace

    publish(finance_db, ORIGINAL, parse(), uuid4())
    finance_db.commit()

    def interrupted(db, **kwargs):
        publish(db, replace(ORIGINAL, amendment=4), parse(), kwargs["batch"])
        db.commit()
        raise refresh.BatchBudgetExhausted("elapsed-time budget reached")

    monkeypatch.setattr(refresh, "index_reports", interrupted)
    result = refresh.refresh_party_approved(finance_db, lease=LEASE, now=NOW)
    assert (result.status(), result.published, result.rows) == ("failed", 1, 3)
    assert any("elapsed-time" in note for note in result.missing)


@pytest.mark.parametrize("broken", [False, True])
def test_scheduled_command_runs_party_stage_only_with_campaign_lease(
    monkeypatch, broken
):
    from alethical.pipeline import record_refresh
    from scripts import refresh_campaign_finance as cli

    job = record_refresh.jobs(NOW)["campaign-money"]
    arguments = job.arguments
    assert (
        "--party-approved"
        not in record_refresh.jobs(NOW)["campaign-rechecks"].arguments
    )
    monkeypatch.setattr("sys.argv", [x.replace("{target}", "local") for x in arguments])
    monkeypatch.setattr(
        cli, "database_url_for_target", lambda _: "postgresql://local.test"
    )
    monkeypatch.setattr(cli, "create_engine", lambda *a, **kw: object())
    monkeypatch.setattr(cli, "Session", lambda _: nullcontext(object()))
    lease = SimpleNamespace(held=True)
    monkeypatch.setattr(cli, "hold_full_run_lease", lambda *a, **kw: nullcontext(lease))
    order = []

    def collect(_session, **kwargs):
        assert kwargs["lease"] is lease
        order.append("campaign")
        return SimpleNamespace(ok=True, summary=lambda: "collected campaign records")

    def purchase(_session, **kwargs):
        assert kwargs["lease"] is lease
        order.append("party")
        return refresh.PartyTurn(
            eligible=3, failures=["unavailable amendment"] if broken else []
        )

    monkeypatch.setattr(cli, "refresh_campaign_money", collect)
    monkeypatch.setattr(refresh, "refresh_party_approved", purchase)
    stages = []
    monkeypatch.setattr(
        cli, "record_stage", lambda name, status, **rest: stages.append((name, status))
    )
    monkeypatch.setattr(cli, "record_refresh_report", lambda _: None)
    assert job.review_exit is None
    assert cli.main() == (77 if broken else 0)
    assert order == ["campaign", "party"]
    assert stages == [("party approved purchases", "failed" if broken else "unchanged")]


def test_party_failure_is_retained_without_rerunning_the_full_campaign_downloads_early(
    finance_db,
):
    from datetime import timedelta
    from alethical.pipeline import record_refresh as runner

    job = runner.jobs(NOW)["campaign-money"]
    claim = runner.claim_job(finance_db, job, now=NOW, force=True)
    finding = {"stages": [{"stage": "party approved purchases", "status": "failed"}]}
    assert runner.finish_job(finance_db, claim, code=77, now=NOW, finding=finding)
    state = finance_db.get(m.SourceRefreshState, "campaign-money")
    assert state.last_status == "failed" and state.failures == 1
    assert state.last_succeeded_at is None and state.finding == finding
    assert state.next_due_at == NOW + timedelta(days=1)


def test_throttle_sees_retry_after_before_any_error_body_is_downloaded():
    import time
    from unittest.mock import Mock

    response = Mock(status_code=429, headers={"Retry-After": "60"})
    raw = Mock()
    raw.post.return_value = nullcontext(response)
    limiter = Mock()
    meter = refresh.BoardReadBudget(raw, time.monotonic() + 2, 1, 32)
    http = refresh.RateLimitedSession(meter, limiter)
    source = "https://cfb.mn.gov/test"
    assert http.post(source).status_code == 429
    limiter.wait.assert_called_once_with(source)
    limiter.defer.assert_called_once_with(source, 60)
    response.iter_content.assert_not_called()
    assert meter.requests == 1 and meter.bytes_read == 0


@pytest.mark.parametrize(
    "problem",
    [KeyError, AttributeError, RecursionError, AssertionError, NotImplementedError],
)
def test_damaged_pdf_does_not_abort_other_party_years_and_only_it_is_retried(
    finance_db, monkeypatch, problem
):
    from alethical.pipeline import party_approved_spending as reader
    from alethical.tests.test_party_approved_spending import COVER, HEAD, TAIL

    parties = {("20003", 2026), ("20006", 2026)}
    monkeypatch.setattr(refresh, "eligible_cohorts", lambda db, year: (parties, set()))

    def catalogue(_http, _kind, payer, _segment):
        return (
            None,
            [
                CatalogueReport(
                    payer, 2026, "E", "Pre-general", DAY, False, 0, 1, None, (0,)
                )
            ],
            [],
        )

    monkeypatch.setattr(index, "fetch_catalogue", catalogue)
    requested = []

    def fetch(_http, **form):
        requested.append(form["registration_number"])
        return (
            SimpleNamespace(body=requested[-1].encode()),
            index.DocumentOutcome.served,
            "",
        )

    def pdf(stream):
        payer = stream.read().decode()
        if payer == "20003" and requested.count(payer) == 1:

            def unreadable(**kwargs):
                raise problem("damaged private PDF dictionary")

            if problem is KeyError:
                unreadable()
            return SimpleNamespace(pages=[SimpleNamespace(extract_text=unreadable)])
        return SimpleNamespace(
            pages=[
                SimpleNamespace(
                    extract_text=lambda **kwargs: COVER.replace("20003", payer)
                ),
                SimpleNamespace(extract_text=lambda **kwargs: HEAD),
                SimpleNamespace(extract_text=lambda **kwargs: TAIL),
            ]
        )

    monkeypatch.setattr(index, "fetch_document", fetch)
    monkeypatch.setattr(reader, "PdfReader", pdf)
    first = refresh.refresh_party_approved(finance_db, lease=LEASE, now=NOW)
    assert first.status() == "failed" and first.published == 1 and first.rows == 3
    assert "private" not in str(first.failures)
    assert refresh.missing_periods(finance_db, "20003", 2026) == ["E"]
    second = refresh.refresh_party_approved(finance_db, lease=LEASE, now=NOW)
    assert not second.missing and second.published == 1 and second.rows == 3
    assert requested == ["20003", "20006", "20003"]


@pytest.mark.parametrize(
    "failure,category",
    [
        ("offline", "source_unavailable"),
        ("refused", "source_unavailable"),
        ("same", "published_bytes_rejected"),
        ("other", "different_bytes_rejected"),
    ],
)
def test_failed_manual_recheck_survives_and_retries_only_the_exact_edition(
    finance_db, monkeypatch, failure, category
):
    from dataclasses import replace
    from hashlib import sha256
    from requests import RequestException
    from alethical.pipeline.party_approved_spending import UnreadableSchedule

    body = b"trusted original"
    source = replace(parse(), digest=sha256(body).hexdigest())
    ident, _ = publish(finance_db, ORIGINAL, source, uuid4())
    publish(finance_db, replace(ORIGINAL, special=True), source, uuid4())
    finance_db.commit()
    reports = [
        CatalogueReport(
            "20003", 2026, "E", "Pre-general", DAY, special, 0, 1, None, (0,)
        )
        for special in (False, True)
    ]
    monkeypatch.setattr(index, "fetch_catalogue", lambda *_: (None, reports, []))
    calls = []

    def fetch(_http, **form):
        calls.append(form["special_election"])
        if not form["special_election"]:
            if failure == "offline":
                raise RequestException("private upstream body")
            if failure == "refused":
                return None, index.DocumentOutcome.http_error, "private upstream body"
            if failure == "other":
                return (
                    SimpleNamespace(body=b"replacement"),
                    index.DocumentOutcome.served,
                    "",
                )
        return SimpleNamespace(body=body), index.DocumentOutcome.served, ""

    def read(body, **kwargs):
        if failure in ("other", "same") and calls[-1] is False:
            raise UnreadableSchedule("B2B group subtotal disagrees with rows on page 2")
        return source

    monkeypatch.setattr(index, "fetch_document", fetch)
    monkeypatch.setattr(index, "parse_pdf", read)
    batch = uuid4()
    result = index.run(
        finance_db,
        payers=("20003",),
        year=2026,
        apply=True,
        recheck=True,
        batch=batch,
        read_http=object(),
    )
    assert result["unavailable"] and result["unchanged"] == 1
    assert finance_db.get(ApprovedReport, ident).doc_hash == source.digest
    assert refresh.missing_periods(finance_db, "20003", 2026) == []
    finance_db.expire_all()
    calls.clear()
    retry = refresh.refresh_party_approved(finance_db, lease=LEASE, now=NOW)
    assert calls == [False] and retry.status() == "failed"
    assert category in str(retry.failures)
    assert "private upstream body" not in str(retry.details())
    if failure in ("same", "other"):
        from alethical.pipeline.party_approved_index import open_rechecks

        rejected = open_rechecks(finance_db)[0][1]["failure"]
        failure = "offline"
        retry = refresh.refresh_party_approved(finance_db, lease=LEASE, now=NOW)
        assert category in str(retry.failures)
        evidence = open_rechecks(finance_db)[0][1]
        assert evidence["failure"]["status"] == "source_unavailable"
        assert rejected in evidence.values()
        assert "subtotal" in str(retry.failures)
    calls.clear()
    failure = None
    recovered = refresh.refresh_party_approved(finance_db, lease=LEASE, now=NOW)
    assert recovered.status() == "unchanged" and calls == [False]
    again = refresh.refresh_party_approved(finance_db, lease=LEASE, now=NOW)
    assert not again.failures and calls == [False]
    assert len(list(finance_db.scalars(select(ApprovedReport)))) == 2


def test_superseding_amendment_cannot_hide_a_failed_historical_recheck(
    finance_db, monkeypatch
):
    from dataclasses import replace
    from hashlib import sha256
    from alethical.pipeline.party_approved_index import open_rechecks
    from alethical.pipeline.party_approved_spending import UnreadableSchedule

    old = replace(parse(), digest=sha256(b"0").hexdigest())
    ident, _ = publish(finance_db, ORIGINAL, old, uuid4())
    finance_db.commit()
    register = [
        CatalogueReport("20003", 2026, "E", "Pre-general", DAY, False, 0, 1, None, (0,))
    ]
    monkeypatch.setattr(index, "fetch_catalogue", lambda *_: (None, register, []))
    broken = True
    calls = []

    def get_doc(_http, **form):
        amendment = form["amendment_index"]
        calls.append(amendment)
        return (
            SimpleNamespace(body=str(amendment).encode()),
            index.DocumentOutcome.served,
            "",
        )

    def read(body, **kwargs):
        if broken and body == b"0":
            raise UnreadableSchedule("B2B group subtotal disagrees with rows on page 2")
        return replace(old, digest=sha256(body).hexdigest())

    monkeypatch.setattr(index, "fetch_document", get_doc)
    monkeypatch.setattr(index, "parse_pdf", read)
    args = dict(
        payers=("20003",), year=2026, apply=True, recheck=True, read_http=object()
    )
    first = index.run(finance_db, **args)
    assert "published_bytes_rejected" in str(first["unavailable"])
    register[0] = CatalogueReport(
        "20003", 2026, "E", "Pre-general", DAY, False, 1, 2, None, (1, 0)
    )
    turn = refresh.refresh_party_approved(finance_db, lease=LEASE, now=NOW)
    assert turn.published == 1 and turn.status() == "failed"
    assert calls == [0, 1]
    assert ident in str(turn.failures)
    assert "published_bytes_rejected" in str(turn.failures)
    assert not index.run(finance_db, **args)["unavailable"]
    ((report, evidence),) = open_rechecks(finance_db)
    assert report.id == ident
    assert evidence["published_rejection"]["digest"] == old.digest
    broken = False
    assert not index.run(finance_db, **args, history=True)["unavailable"]
    assert not open_rechecks(finance_db)
    assert sorted(finance_db.scalars(select(ApprovedReport.amendment))) == [0, 1]


def test_late_recheck_and_cached_progress_cannot_reopen_a_resolved_failure(
    finance_db, monkeypatch
):
    from alethical.pipeline.party_approved_index import open_rechecks, record_recheck

    ident, _ = publish(finance_db, ORIGINAL, parse(), uuid4())
    finance_db.commit()
    report = finance_db.get(ApprovedReport, ident)
    record_recheck(
        finance_db,
        report,
        batch=uuid4(),
        checked_at=datetime(2000, 1, 1, tzinfo=UTC),
        reason="http_error",
    )
    finance_db.commit()
    listed = CatalogueReport(
        "20003", 2026, "E", "Pre-general", DAY, False, 0, 1, None, (0,)
    )
    monkeypatch.setattr(index, "fetch_catalogue", lambda *_: (None, [listed], []))
    monkeypatch.setattr(
        index,
        "fetch_document",
        lambda *a, **k: (None, index.DocumentOutcome.not_found, ""),
    )
    first = refresh.refresh_party_approved(finance_db, lease=LEASE, now=NOW)
    assert first.status() == "failed"
    monkeypatch.setattr(
        index,
        "fetch_document",
        lambda *a, **k: (
            SimpleNamespace(body=b"good"),
            index.DocumentOutcome.served,
            "",
        ),
    )
    monkeypatch.setattr(index, "parse_pdf", lambda *a, **k: parse())
    result = index.run(
        finance_db,
        year=2026,
        payers=("20003",),
        apply=True,
        recheck=True,
        read_http=object(),
    )
    assert result["unchanged"] == 1 and not result["unavailable"]
    record_recheck(
        finance_db,
        report,
        batch=uuid4(),
        checked_at=datetime(2000, 1, 1, tzinfo=UTC),
        reason="http_error",
    )
    finance_db.commit()
    assert not open_rechecks(finance_db)
    monkeypatch.setattr(refresh, "cohort_order", lambda *_: [])
    no_turn = refresh.refresh_party_approved(finance_db, lease=LEASE, now=NOW)
    assert not no_turn.failures and not no_turn.missing


def test_recheck_cannot_close_on_a_different_older_retained_revision(
    finance_db, monkeypatch
):
    from dataclasses import replace
    from datetime import timedelta
    from hashlib import sha256
    from alethical.pipeline.party_approved_index import open_rechecks

    old = replace(parse(), digest=sha256(b"first").hexdigest())
    current = replace(
        old, payer_name="Changed name", digest=sha256(b"second").hexdigest()
    )
    first, _ = publish(finance_db, ORIGINAL, old, uuid4())
    second, _ = publish(finance_db, ORIGINAL, current, uuid4())
    finance_db.get(ApprovedReport, first).indexed_at = NOW - timedelta(days=1)
    finance_db.get(ApprovedReport, second).indexed_at = NOW
    finance_db.commit()
    listed = CatalogueReport(
        "20003", 2026, "E", "Pre-general", DAY, False, 0, 1, None, (0,)
    )
    monkeypatch.setattr(index, "fetch_catalogue", lambda *_: (None, [listed], []))
    monkeypatch.setattr(
        index,
        "fetch_document",
        lambda *a, **k: (
            SimpleNamespace(body=b"first"),
            index.DocumentOutcome.served,
            "",
        ),
    )
    monkeypatch.setattr(index, "parse_pdf", lambda *a, **k: old)
    result = index.run(
        finance_db,
        year=2026,
        payers=("20003",),
        apply=True,
        recheck=True,
        read_http=object(),
    )
    assert result["unchanged"] == 0 and "older_revision_returned" in str(
        result["unavailable"]
    )
    ((report, evidence),) = open_rechecks(finance_db)
    assert report.id == second and evidence["failure"]["digest"] == old.digest
    assert set(finance_db.scalars(select(ApprovedReport.id))) == {first, second}


@pytest.mark.parametrize(
    ("cutoff", "now", "expected_failure"),
    [
        ("2027-12-31", "2027-01-01T13:00:00+00:00", False),
        ("2027-12-31", "2027-12-31T04:00:00+00:00", False),
        ("2027-12-31", "2027-12-31T06:00:00+00:00", True),
        (None, "2027-01-01T13:00:00+00:00", True),
    ],
)
def test_january_unfiled_future_period_is_pending_without_a_download_failure(
    finance_db, monkeypatch, cutoff, now, expected_failure
):
    from datetime import date

    listed = CatalogueReport(
        "20003",
        2027,
        "YE",
        "Year-end",
        date.fromisoformat(cutoff) if cutoff else None,
        False,
        None,
        None,
        None,
    )
    monkeypatch.setattr(
        refresh, "eligible_cohorts", lambda *_: ({("20003", 2027)}, set())
    )
    monkeypatch.setattr(index, "fetch_catalogue", lambda *_: (None, [listed], []))
    monkeypatch.setattr(
        index, "fetch_document", lambda *a, **kw: pytest.fail("No edition to fetch")
    )
    result = refresh.refresh_party_approved(
        finance_db, lease=LEASE, now=datetime.fromisoformat(now)
    )
    assert bool(result.failures) is expected_failure
    assert result.missing and not result.published
    assert refresh.missing_periods(finance_db, "20003", 2027) == ["YE"]


def test_future_cutoff_never_hides_a_previously_posted_edition(finance_db, monkeypatch):
    publish(finance_db, ORIGINAL, parse(), uuid4())
    finance_db.commit()
    listed = CatalogueReport(
        ORIGINAL.payer,
        ORIGINAL.year,
        ORIGINAL.report_type,
        "Pre-general",
        ORIGINAL.cutoff,
        False,
        None,
        None,
        None,
    )
    monkeypatch.setattr(index, "fetch_catalogue", lambda *_: (None, [listed], []))
    result = refresh.refresh_party_approved(
        finance_db, lease=LEASE, now=datetime(2026, 1, 1, 12, tzinfo=UTC)
    )
    assert result.failures
    assert result.missing


def test_future_period_with_an_edition_is_downloaded_immediately(
    finance_db, monkeypatch
):
    listed = CatalogueReport(
        ORIGINAL.payer,
        ORIGINAL.year,
        ORIGINAL.report_type,
        "Pre-general",
        ORIGINAL.cutoff,
        False,
        0,
        1,
        None,
        (0,),
    )
    monkeypatch.setattr(
        refresh,
        "eligible_cohorts",
        lambda *_: ({(ORIGINAL.payer, ORIGINAL.year)}, set()),
    )
    monkeypatch.setattr(index, "fetch_catalogue", lambda *_: (None, [listed], []))
    calls = []

    def get_pdf(_http, **form):
        calls.append(form["amendment_index"])
        return SimpleNamespace(body=b"original"), index.DocumentOutcome.served, ""

    monkeypatch.setattr(index, "fetch_document", get_pdf)
    monkeypatch.setattr(index, "parse_pdf", lambda *a, **kw: parse())
    result = refresh.refresh_party_approved(
        finance_db, lease=LEASE, now=datetime(2026, 1, 1, 12, tzinfo=UTC)
    )
    assert len(calls) == 1
    assert result.published == 1 and not result.failures


def test_posted_edition_missing_after_failed_download_stays_flagged(
    finance_db, monkeypatch
):
    from dataclasses import replace

    listed = CatalogueReport(
        ORIGINAL.payer,
        ORIGINAL.year,
        ORIGINAL.report_type,
        "Pre-general",
        ORIGINAL.cutoff,
        False,
        0,
        1,
        None,
        (0,),
    )
    monkeypatch.setattr(
        refresh,
        "eligible_cohorts",
        lambda *_: ({(ORIGINAL.payer, ORIGINAL.year)}, set()),
    )
    monkeypatch.setattr(index, "fetch_catalogue", lambda *_: (None, [listed], []))
    monkeypatch.setattr(
        index,
        "fetch_document",
        lambda *a, **kw: (None, index.DocumentOutcome.not_released, "Not released"),
    )

    def check():
        return refresh.refresh_party_approved(
            finance_db, lease=LEASE, now=datetime(2026, 1, 1, 12, tzinfo=UTC)
        )

    assert check().failures
    listed = replace(
        listed,
        effective_amendment_index=None,
        amendment_count=None,
        amendment_indexes=(),
    )
    for _ in range(2):
        turn = check()
        assert turn.failures and not turn.published
