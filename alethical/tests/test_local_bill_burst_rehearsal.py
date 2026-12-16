from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlsplit
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import delete, select
from sqlalchemy.orm import sessionmaker

from alethical.db.models import SourceRefreshAttempt, SourceRefreshState
from alethical.db.session import get_engine
from alethical.pipeline import minnesota, record_refresh
from alethical.pipeline.minnesota import BillSearchResult
from alethical.pipeline.roll_call_review import PENDING_ROLL_CALL_REVIEW
from alethical.pipeline.request_limits import (
    DatabaseRequestLimiter,
    DEFAULT_SOURCE_REQUEST_INTERVAL_SECONDS,
)
from scripts import discover_legislative_records as fast
from scripts import run_scheduled_bill_refresh as full

JAN4 = datetime(2027, 1, 4, 6, tzinfo=UTC)
JAN12 = datetime(2027, 1, 12, 6, tzinfo=UTC)
# The real SQL lease fence uses the database's wall clock.
RUN_START = max(JAN12, datetime.now(UTC) + timedelta(days=1))
NEW_FAST = "bills-discovery-0952027"
NEW_FULL = "bills-0952027"
OLD_FAST = "bills-discovery-0942026"
OLD_FULL = "bills-0942026"


def own_sessions(monkeypatch):
    monkeypatch.setenv("ALETHICAL_SOURCE_REFRESH_FAMILIES", '["legislative"]')
    sessions = sessionmaker(get_engine())
    with sessions.begin() as db:
        db.execute(delete(SourceRefreshAttempt))
        db.execute(delete(SourceRefreshState))
    return sessions


class Source:
    def close(self):
        pass


def fake_inventory(monkeypatch, *, per_chamber=500):
    requests = []

    def search(_source, *, chamber, bill_range, session_code):
        lo, hi = map(int, bill_range.split("-"))
        file_type = "HF" if chamber == "House" else "SF"
        requests.append((chamber, lo, hi))
        return [
            BillSearchResult(
                chamber,
                file_type,
                n,
                f"Sample bill {n}",
                f"https://api.revisor.mn.gov/bills/v1/95/2027/0/{file_type}/{n}/",
                f"https://www.revisor.mn.gov/bills/95/2027/0/{file_type}/{n}/versions/latest/",
                session_code,
            )
            for n in range(lo, min(hi, per_chamber) + 1)
        ]

    monkeypatch.setattr(minnesota, "discover_bill_range", search)
    return requests


def searched_bills(chamber, numbers):
    file_type = "HF" if chamber == "House" else "SF"
    return (
        "<SEARCH_RESULTS><API_INFO>Web service API information: www.revisor.mn.gov/bills/service</API_INFO>"
        + "".join(
            f"<BILL_RESULT><FILE_TYPE>{file_type}</FILE_TYPE><FILE_NUMBER>{n}</FILE_NUMBER>"
            f"<DESCRIPTION>Sample</DESCRIPTION>"
            f"<STATUS_XML_URI>api.revisor.mn.gov/bills/v1/95/2027/0/{file_type}/{n}/</STATUS_XML_URI>"
            f"<LATEST_TEXT_HTML_URI>www.revisor.mn.gov/bills/95/2027/0/{file_type}/{n}/versions/latest/</LATEST_TEXT_HTML_URI></BILL_RESULT>"
            for n in numbers
        )
        + "</SEARCH_RESULTS>"
    )


def set_fast_clock(monkeypatch, now):
    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return now.astimezone(tz)

    monkeypatch.setattr(fast, "datetime", Clock)
    monkeypatch.setattr(fast, "rate_limited_source_session", lambda *a, **k: Source())


def claim_turn(sessions, name, now):
    with sessions() as db:
        claim = record_refresh.claim_job(db, record_refresh.jobs(JAN12)[name], now=now)
    assert claim is not None
    return claim


def test_capped_day_wakes_full_inventory_without_advancing_check(monkeypatch):
    sessions = own_sessions(monkeypatch)
    now = RUN_START + timedelta(minutes=1)
    with sessions() as db:
        assert record_refresh.due_names(db, now=now)
        for name in record_refresh.jobs(JAN12):
            if record_refresh.enabled_job(name) and name != NEW_FAST:
                db.get(SourceRefreshState, name).next_due_at = now + timedelta(hours=4)
        db.commit()
    set_fast_clock(monkeypatch, now)
    monkeypatch.setattr(
        minnesota, "fetch_text", lambda *_: searched_bills("House", range(1, 501))
    )
    fast_claim = claim_turn(sessions, NEW_FAST, now)
    with pytest.raises(minnesota.MinnesotaIngestionError, match="single-day cap"):
        fast.refresh(
            get_engine(),
            target="local",
            session_code="0952027",
            name=NEW_FAST,
            token=str(fast_claim.token),
        )
    with sessions() as db:
        record_refresh.finish_job(
            db, fast_claim, code=1, now=now + timedelta(minutes=1)
        )
        assert db.get(SourceRefreshState, NEW_FAST).last_checked_at is None
        assert db.get(SourceRefreshState, NEW_FULL).next_due_at == now
        first_signal = db.get(SourceRefreshState, f"signal:{NEW_FULL}").last_started_at
        assert NEW_FULL in record_refresh.due_names(db, now=now + timedelta(minutes=1))

    later = now + timedelta(minutes=10)
    set_fast_clock(monkeypatch, later)
    retry = claim_turn(sessions, NEW_FAST, later)
    with pytest.raises(minnesota.MinnesotaIngestionError, match="single-day cap"):
        fast.refresh(
            get_engine(),
            target="local",
            session_code="0952027",
            name=NEW_FAST,
            token=str(retry.token),
        )
    with sessions() as db:
        assert (
            db.get(SourceRefreshState, f"signal:{NEW_FULL}").last_started_at
            == first_signal
        )


def test_january_session_phases_use_minnesota_date():
    assert record_refresh.jobs(JAN4)["roster"].arguments[-1] == "0952027"
    assert NEW_FAST not in record_refresh.jobs(JAN4)
    before = record_refresh.jobs(JAN12 - timedelta(minutes=1))
    after = record_refresh.jobs(JAN12)
    assert OLD_FAST in before and NEW_FAST not in before
    opening = JAN12 - timedelta(days=30)
    assert NEW_FULL not in record_refresh.jobs(opening - timedelta(minutes=1))
    assert record_refresh.jobs(opening)[NEW_FULL].interval == timedelta(minutes=15)
    assert before[NEW_FULL].interval == timedelta(minutes=15)
    assert before["votes"].arguments[-1] == "0942026"
    assert before[NEW_FULL].lane == before[OLD_FULL].lane == "legislative"
    assert NEW_FAST in after and OLD_FAST not in after
    assert OLD_FULL in after
    assert after[NEW_FULL].interval == timedelta(hours=4)
    assert after[NEW_FAST].interval == timedelta(minutes=5)


def test_full_1k_burst_resumes_after_worker_loss(monkeypatch):
    sessions = own_sessions(monkeypatch)
    requests = fake_inventory(monkeypatch)
    published = set()
    votes = set()
    monkeypatch.setattr(full, "rate_limited_source_session", lambda *a, **k: Source())

    def refresh(_engine, *, inventory, **kwargs):
        published.update(item.bill_key for item in inventory)
        return {"failed": []}

    monkeypatch.setattr(full, "refresh_bills", refresh)

    def follow(_engine, *, bill_keys, **kwargs):
        votes.update(key for key in bill_keys if key in published)
        return [], {}

    monkeypatch.setattr(full, "check_pending_votes", follow)
    definition = record_refresh.jobs(JAN12)[NEW_FULL]
    now = RUN_START
    attempts = 0
    abandoned_claim = None
    while True:
        with sessions() as db:
            claim = record_refresh.claim_job(db, definition, now=now)
        assert claim
        if abandoned_claim is not None:
            with sessions() as db:
                assert not record_refresh.finish_job(
                    db, abandoned_claim, code=0, now=now
                )
            abandoned_claim = None
        code = full.run_chunk(
            get_engine(),
            target="local",
            session_code="0952027",
            name=NEW_FULL,
            token=str(claim.token),
            now=now,
        )
        attempts += 1
        if attempts == 5:
            # Kill after the worker's durable checkpoint and before the attempt's final write.
            now = (
                claim.started_at + definition.timeout + timedelta(minutes=15, seconds=1)
            )
            abandoned_claim = claim
            continue
        with sessions() as db:
            assert record_refresh.finish_job(
                db, claim, code=code, now=now + timedelta(seconds=10)
            )
        if code == 0:
            break
        now += timedelta(minutes=1)
        assert attempts < 32
    with sessions() as db:
        state = db.get(SourceRefreshState, NEW_FULL)
        assert len(state.progress["previous_inventory_keys"]) == 1000
        assert db.scalar(
            select(SourceRefreshAttempt).where(
                SourceRefreshAttempt.status == "interrupted"
            )
        )
    print(
        "1,000 full inventory",
        attempts,
        "claims",
        len(requests),
        "range reads",
        len(published),
        "copied",
        len(votes),
        "vote follow-up",
        "after restart",
    )
    assert (attempts, len(published), len(votes)) == (21, 1000, 1000)


def test_full_pass_keeps_signal_from_after_inventory_read(monkeypatch):
    sessions = own_sessions(monkeypatch)
    requests = fake_inventory(monkeypatch, per_chamber=1)
    monkeypatch.setattr(full, "rate_limited_source_session", lambda *a, **k: Source())
    monkeypatch.setattr(full, "refresh_bills", lambda *_a, **_k: {"failed": []})
    monkeypatch.setattr(full, "check_pending_votes", lambda *_a, **_k: ([], {}))

    def turn(now):
        claim = claim_turn(sessions, NEW_FULL, now)
        code = full.run_chunk(
            get_engine(),
            target="local",
            session_code="0952027",
            name=NEW_FULL,
            token=str(claim.token),
            now=now,
        )
        with sessions() as db:
            record_refresh.finish_job(
                db, claim, code=code, now=now + timedelta(seconds=10)
            )
        return code

    assert turn(RUN_START) == 75
    signal_time = RUN_START + timedelta(minutes=1)
    with sessions.begin() as db:
        record_refresh.request_refresh(db, NEW_FULL, now=signal_time)
    assert turn(RUN_START + timedelta(minutes=2)) == 75
    assert turn(RUN_START + timedelta(minutes=3)) == 0
    with sessions() as db:
        assert (
            db.get(SourceRefreshState, f"signal:{NEW_FULL}").last_started_at
            == signal_time
        )
        assert db.get(
            SourceRefreshState, NEW_FULL
        ).next_due_at == RUN_START + timedelta(minutes=3, seconds=10)
    assert turn(RUN_START + timedelta(minutes=4)) == 75
    assert turn(RUN_START + timedelta(minutes=5)) == 75
    assert turn(RUN_START + timedelta(minutes=6)) == 0
    assert len(requests) == 4
    with sessions() as db:
        assert db.get(SourceRefreshState, f"signal:{NEW_FULL}") is None


def test_full_signal_refreshes_inventory_with_older_failed_bill(monkeypatch):
    sessions = own_sessions(monkeypatch)
    requests = fake_inventory(monkeypatch, per_chamber=1)
    monkeypatch.setattr(full, "rate_limited_source_session", lambda *a, **k: Source())
    monkeypatch.setattr(full, "check_pending_votes", lambda *_a, **_k: ([], {}))
    refreshes = []

    def refresh(_engine, *, inventory, **_kwargs):
        keys = [item.bill_key for item in inventory]
        refreshes.append(keys)
        return {"failed": [{"bill_key": keys[0], "error": "HTTPError"}]}

    monkeypatch.setattr(full, "refresh_bills", refresh)
    for offset in range(3):
        now = RUN_START + timedelta(minutes=offset)
        if offset == 2:
            with sessions.begin() as db:
                record_refresh.request_refresh(db, NEW_FULL, now=now)
        claim = claim_turn(sessions, NEW_FULL, now)
        code = full.run_chunk(
            get_engine(),
            target="local",
            session_code="0952027",
            name=NEW_FULL,
            token=str(claim.token),
            now=now,
        )
        with sessions() as db:
            assert record_refresh.finish_job(
                db, claim, code=code, now=now + timedelta(seconds=10)
            )
    assert len(requests) == 4
    assert len(refreshes) == 2 and refreshes[0] == refreshes[1]
    with sessions() as db:
        assert db.get(SourceRefreshState, NEW_FULL).last_checked_at is None


def test_scoped_1k_rehearsal_splits_days_and_stays_bounded(monkeypatch):
    sessions = own_sessions(monkeypatch)
    set_fast_clock(monkeypatch, RUN_START)
    today = RUN_START.astimezone(ZoneInfo("America/Chicago")).date()
    yesterday = today - timedelta(days=1)
    collected = []
    follow_ups = []
    source_reads = []

    def dated_inventory(_source, url):
        query = parse_qs(urlsplit(url).query)
        chamber = query["body"][0]
        left = datetime.strptime(query["fromDate"][0], "%m/%d/%y").date()
        right = datetime.strptime(query["toDate"][0], "%m/%d/%y").date()
        numbers = [
            number
            for day, start, end in ((yesterday, 1, 251), (today, 251, 501))
            if left <= day <= right
            for number in range(start, end)
        ]
        source_reads.append((chamber, left, right))
        return searched_bills(chamber, numbers)

    def copy_turn(_engine, *, inventory, **kwargs):
        keys = [item.bill_key for item in inventory]
        assert 0 < len(keys) <= 25
        collected.extend(keys)
        return {"accepted_bill_keys": keys}

    def follow_turn(_engine, *, bill_keys, **kwargs):
        assert all(key in collected for key in bill_keys)
        follow_ups.extend(bill_keys)
        return [], {}

    monkeypatch.setattr(minnesota, "fetch_text", dated_inventory)
    monkeypatch.setattr(fast, "refresh_bills", copy_turn)
    monkeypatch.setattr(fast, "check_pending_votes", follow_turn)
    for offset in range(41):
        now = RUN_START + timedelta(minutes=offset)
        claim = claim_turn(sessions, NEW_FAST, now)
        code = fast.refresh(
            get_engine(),
            target="local",
            session_code="0952027",
            name=NEW_FAST,
            token=str(claim.token),
        )
        assert code == (0 if offset == 40 else 75)
        with sessions() as db:
            assert record_refresh.finish_job(
                db, claim, code=code, now=now + timedelta(seconds=10)
            )
    assert len(collected) == len(follow_ups) == len(set(collected)) == 1000
    assert sorted(collected) == sorted(follow_ups)
    assert len(source_reads) == 6
    print("1,000 scoped bills: 40 write turns, 41 claims total, 6 dated search pages.")


def test_request_capacity_lower_bound():
    limiter = DatabaseRequestLimiter
    assert limiter.key("https://api.revisor.mn.gov/bills") == limiter.key(
        "https://www.revisor.mn.gov/bills"
    )
    assert DEFAULT_SOURCE_REQUEST_INTERVAL_SECONDS == 0.5
    slots = 1000 * 2
    print(
        "Seconds before final Revisor request starts:",
        (slots - 1) * DEFAULT_SOURCE_REQUEST_INTERVAL_SECONDS,
    )
    assert (slots - 1) * DEFAULT_SOURCE_REQUEST_INTERVAL_SECONDS > 15 * 60


def test_dated_vote_disagreement_survives_a_turn_and_reaches_review(monkeypatch):
    progress = dict(
        inventory=[], cursor=0, scope={}, pending_votes=["95-2027-HF1", "95-2027-HF2"]
    )
    monkeypatch.setattr(fast, "LIMIT", 1)
    monkeypatch.setattr(fast, "load_progress", lambda *_: progress)
    monkeypatch.setattr(fast, "save_progress", lambda *_: None)
    checks = iter([([], {"95-2027-HF1": "95-2027-HF1 roll call review"}), ([], {})])
    monkeypatch.setattr(fast, "check_pending_votes", lambda *a, **kw: next(checks))
    args = dict(target="local", session_code="0952027", name=NEW_FAST, token=None)
    assert fast.refresh(None, **args) == 75
    report = {}
    assert fast.refresh(None, **args, report=report) == 2
    assert report["corrections"]["rejected"] == 1
    assert report["stages"][0]["failed_checks"] == ["95-2027-HF1 roll call review"]
    for prefix in ("bills-discovery-", "bills-backdated-discovery-"):
        assert record_refresh.jobs(JAN12)[prefix + "0952027"].review_exit == 2
    assert not progress["pending_votes"]


@pytest.mark.parametrize("failed_read", [False, True])
def test_review_checkpoint_replays_until_scheduler_retains_the_exact_evidence(
    monkeypatch,
    failed_read,
):
    sessions = own_sessions(monkeypatch)
    now = RUN_START
    first = claim_turn(sessions, NEW_FAST, now)
    bill = "95-2027-HF1"
    items = [
        dict(
            bill_key=bill,
            action_number=number,
            bill_action_id=f"11111111-0000-0000-0000-{number:012d}",
            check=f"{bill} roll call {number}: disputed",
        )
        for number in (1, 2)
    ]
    progress = {
        "inventory": [],
        "cursor": 0,
        "scope": {},
        "pending_votes": [bill, "95-2027-HF2"],
    }
    record_refresh.save_progress(get_engine(), NEW_FAST, str(first.token), progress)
    monkeypatch.setattr(
        fast,
        "check_pending_votes",
        lambda *_a, **_kw: (["95-2027-HF2"] if failed_read else [], {bill: items}),
    )
    args = dict(target="local", session_code="0952027", name=NEW_FAST)
    finding = {}
    code = fast.refresh(get_engine(), **args, token=str(first.token), report=finding)
    assert code == (1 if failed_read else 2)
    assert finding["rejected_roll_calls"] == items
    assert finding["corrections"] == {"rejected": 2}
    if failed_read:
        assert finding["stages"][-1]["status"] == "failed"
    checkpoint = record_refresh.load_progress(get_engine(), NEW_FAST, str(first.token))
    assert checkpoint[PENDING_ROLL_CALL_REVIEW] == {"code": code, "finding": finding}
    assert bill not in checkpoint["pending_votes"]

    # A stopped command yields no JSON. Its report survives until a later lease
    # successfully records the exact evidence, without fetching the source again.
    with sessions() as db:
        record_refresh.finish_job(db, first, code=124, now=now + timedelta(seconds=1))
        assert db.get(SourceRefreshState, NEW_FAST).finding is None
        assert PENDING_ROLL_CALL_REVIEW in db.get(SourceRefreshState, NEW_FAST).progress

    replay_at = now + timedelta(minutes=20)
    next_turn = claim_turn(sessions, NEW_FAST, replay_at)

    def unexpected_read(*_a, **_kw):
        pytest.fail("replay opened the source again before recording evidence")

    monkeypatch.setattr(fast, "rate_limited_source_session", unexpected_read)
    monkeypatch.setattr(fast, "check_pending_votes", unexpected_read)
    replay = {}
    assert (
        fast.refresh(get_engine(), **args, token=str(next_turn.token), report=replay)
        == code
    )
    assert replay == finding
    with sessions() as db:
        assert record_refresh.finish_job(
            db,
            next_turn,
            code=code,
            finding=replay,
            now=replay_at + timedelta(seconds=1),
        )
        row = db.get(SourceRefreshState, NEW_FAST)
        assert row.finding == replay
        assert PENDING_ROLL_CALL_REVIEW not in row.progress
        assert db.get(SourceRefreshAttempt, next_turn.token).finding == replay
