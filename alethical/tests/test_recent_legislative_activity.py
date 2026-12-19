from datetime import UTC, date, datetime

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select

from alethical.api.routers.legislative_activity import router
from alethical.api.services import legislative_activity as activity
from alethical.db import models as m
from alethical.pipeline.legislative_hearing_archive import (
    ADAPTER,
    Archive,
    parse_recordings,
    parse_senate_index,
    record,
)
from alethical.tests.finance_fixtures import finance_api, finance_db  # noqa: F401


def test_minnesota_day_and_invalid_custom_dates():
    now = datetime(2026, 3, 12, 1, 30, tzinfo=UTC)
    assert activity.date_range("today", None, None, now=now) == (date(2026, 3, 11),) * 2
    assert (
        activity.date_range("yesterday", None, None, now=now)
        == (date(2026, 3, 10),) * 2
    )
    with pytest.raises(ValueError):
        activity.date_range("custom", date(2026, 3, 11), date(2026, 3, 12), now=now)


def test_senate_requires_a_dated_action_and_reads_hearing_date():
    def row(number, hearing, action):
        return (
            "<tr>"
            + "".join(
                f"<td>{cell}</td>"
                for cell in [
                    number,
                    "Author",
                    "Description",
                    "03/09/2026",
                    hearing,
                    action,
                    "",
                ]
            )
            + "</tr>"
        )

    html = (
        "<!--startindex--><h2>Taxes</h2><p>2025-2026 Regular Session</p><table><tbody>"
        + "".join(
            [
                row("SF 3826", "03/12/2026", "Laid over"),
                row("SF 3827", "03/12/2026", ""),
                row("SF 3828", "03/12/2026", "Hearing canceled"),
                row("SF 3829", "", "Recommended to pass"),
                row("SF 3830", "03/12/2026", "No action taken"),
                row("SF 3831", "03/12/2026", "Heard; no action taken"),
                row("SF 3832", "03/12/2024", "Heard; no action taken"),
                row("SF 3833", "03/13/2026", "Recommended to pass"),
            ]
        )
        + "</tbody></table>"
    )

    def parse(legislature: int):
        return parse_senate_index(
            html,
            legislature=legislature,
            code="1019",
            name="Taxes",
            source_url="https://www.senate.mn/index",
            through=date(2026, 3, 12),
        )

    assert [(event[4], event[6]) for event in parse(94)] == [
        (3826, "Laid over"),
        (3831, "Heard; no action taken"),
    ]
    with pytest.raises(ValueError, match="different legislative session"):
        parse(95)


def test_house_requires_expected_session_and_past_recorded_chapter():
    def recording(day, video_session, file, bill_session):
        return (
            '<b>House Taxes Committee</b><br /><font color="#0080FF">'
            f'{day}</font> - <a href="https://www.house.mn.gov/hjvid/{video_session}/{file}">'
            "Archive Video</a><br /><br />05:10 - "
            '<a href="https://www.house.mn.gov/bills/billnum.asp?'
            f'Billnumber=HF{file}&ls_year={bill_session}&session_year=2025&session_number=0">'
            f"HF{file}</a><br />"
        )

    html = "".join(
        [
            recording("Wednesday, March 11 2026", 94, 1, 94),
            recording("Thursday, March 12 2026", 94, 2, 94),
            recording("Monday, March 11 2024", 94, 3, 94),
            recording("Wednesday, March 11 2026", 93, 4, 94),
            recording("Wednesday, March 11 2026", 94, 5, 93),
        ]
    )
    assert [
        event[4]
        for event in parse_recordings(
            html, legislature=94, code="94001", name="Taxes", through=date(2026, 3, 11)
        )
    ] == [1]
    with pytest.raises(ValueError, match="committee heading"):
        parse_recordings(
            html,
            legislature=94,
            code="94002",
            name="Housing",
            through=date(2026, 3, 11),
        )
    for label in [" House Taxes Committee ", "House Taxes Committee - part 2"]:
        normalized = html.replace("House Taxes Committee", label)
        assert [
            event[4]
            for event in parse_recordings(
                normalized,
                legislature=94,
                code="94001",
                name="Taxes",
                through=date(2026, 3, 11),
            )
        ] == [1]


def test_hearing_refresh_keeps_previous_evidence_and_ignores_report_timestamp(
    finance_db,  # noqa: F811
):
    url = "https://www.senate.mn/committees/cmte_bill_index.php?ls=95&cmte_id=1019"
    first = ["2027-01-20", "1019", "Taxes", "SF", 10, url, "Laid over"]
    second = ["2027-01-21", "1019", "Taxes", "SF", 20, url, "Recommended to pass"]
    record(finance_db, "senate", 95, [Archive("1019", url, "first source", [first])])
    record(
        finance_db, "senate", 95, [Archive("1019", url, "corrected source", [second])]
    )
    record(
        finance_db,
        "senate",
        95,
        [Archive("1019", url, "report timestamp changed", [second])],
    )
    assert [
        row["file_number"]
        for row in activity._hearing_events(
            finance_db, date(2027, 1, 20), date(2027, 1, 21)
        )
    ] == [20]
    versions = finance_db.scalars(
        select(m.SourceArtifact).where(m.SourceArtifact.adapter == ADAPTER)
    ).all()
    assert {row.metadata_json["conditional_body"] for row in versions} == {
        "first source",
        "corrected source",
    }
    assert sum(row.is_current for row in versions) == 1

    # An already-current historical snapshot can be healed without discarding
    # either source page or creating a duplicate current copy of it.
    next(row for row in versions if not row.is_current).is_current = True
    record(finance_db, "senate", 95, [Archive("1019", url, "first source", [first])])
    assert sum(row.is_current for row in versions) == 1
    assert [
        row["file_number"]
        for row in activity._hearing_events(
            finance_db, date(2027, 1, 20), date(2027, 1, 21)
        )
    ] == [10]


def test_skipped_committee_is_reported_and_last_good_copy_survives(finance_db):  # noqa: F811
    url = "https://www.senate.mn/committees/cmte_bill_index.php?ls=95&cmte_id="
    row = ["2027-01-20", "1019", "Taxes", "SF", 10, url + "1019", "Laid over"]
    record(finance_db, "senate", 95, [Archive("1019", url + "1019", "copy", [row])])
    record(
        finance_db,
        "senate",
        95,
        [Archive("1020", url + "1020", "empty", [])],
        skipped=["1019"],
    )
    run = finance_db.scalar(
        select(m.IngestionRun).where(
            m.IngestionRun.adapter == ADAPTER,
            m.IngestionRun.status == m.IngestionStatus.failed,
        )
    )
    assert run.stats["skipped"] == ["1019"]
    assert run.stats["verified"] == ["1020"]
    assert run.stats["expected"] == ["1019", "1020"]
    assert [
        e["file_number"]
        for e in activity._hearing_events(
            finance_db, date(2027, 1, 20), date(2027, 1, 20)
        )
    ] == [10]
    record(finance_db, "senate", 95, [Archive("1019", url + "1019", "postponed", [])])
    assert not activity._hearing_events(
        finance_db, date(2027, 1, 20), date(2027, 1, 20)
    )


def test_signed_in_feed_pages_real_hearings_and_bill_actions(finance_api, finance_db):  # noqa: F811
    db = finance_db
    legislature = db.scalar(
        select(m.LegislativeSession).where(
            m.LegislativeSession.slug == "94-2025-regular"
        )
    )
    house = db.scalar(select(m.Chamber).where(m.Chamber.slug == "house"))
    senate = db.scalar(select(m.Chamber).where(m.Chamber.slug == "senate"))
    bill = m.Bill(
        session_id=legislature.id,
        chamber_id=house.id,
        bill_key="test-hf3826",
        file_type="HF",
        file_number=3826,
        title="Test bill for source-date joins",
        description="Official description for the source-date test",
        short_title="Obsolete title",
        has_current_summary=False,
    )
    committee = m.Committee(
        session_id=legislature.id,
        chamber_id=house.id,
        name="State Government Finance and Policy",
        code="94020",
    )
    source = db.scalar(
        select(m.SourceArtifact).where(m.SourceArtifact.source_url.like("https://%"))
    )
    source.source_url = "https://api.revisor.mn.gov/bills/v1/94/2026/0/HF/3826/"
    db.add_all([bill, committee])
    db.flush()
    for number, chamber_id, committee_id, day, action_text in [
        (1, house.id, None, 2, "Prefiled"),
        (2, house.id, None, 4, "Introduction and first reading"),
        (3, senate.id, None, 6, "Introduction and first reading"),
        (4, house.id, committee.id, 16, "Committee report, to adopt and re-refer to"),
        (5, house.id, None, 18, "Rule 12.10: report of votes in committee"),
        (6, house.id, None, 19, "Motion to recall and re-refer, motion failed"),
    ]:
        db.add(
            m.BillAction(
                bill_id=bill.id,
                chamber_id=chamber_id,
                committee_id=committee_id,
                source_artifact_id=source.id,
                action_number=number,
                action_at=datetime(2026, 3, day, tzinfo=UTC),
                action_text=action_text,
            )
        )
    db.flush()
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides.update(finance_api.app.dependency_overrides)
    client = TestClient(app)
    endpoint = "/finance/research/legislative-activity"
    assert client.get(endpoint).status_code == 401
    client.headers.update(finance_api.headers)
    query = {"period": "custom", "start_date": "2026-03-01", "end_date": "2026-03-31"}
    response = client.get(endpoint, params=query)
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    events = [item for item in data["events"] if item["bill_key"] == bill.bill_key]
    assert events and all(item["bill_title"] == bill.description for item in events)
    assert all(item["bill_label"] is None for item in events)
    bill.has_current_summary = True
    bill.short_title = "Current short label"
    db.flush()
    assert all(
        item["bill_label"] == bill.short_title
        for item in client.get(endpoint, params=query).json()["data"]["events"]
        if item["bill_key"] == bill.bill_key
    )
    assert {(item["kind"], item["date"]) for item in events} >= {
        ("introduction", "2026-03-04"),
        ("committee_movement", "2026-03-16"),
        ("committee_hearing", "2026-03-11"),
        ("committee_hearing", "2026-03-17"),
        ("committee_hearing", "2026-03-25"),
    }
    # Two separate committees heard the same bill on March 25.
    assert sorted(
        (item["date"], item["committee_name"])
        for item in events
        if item["kind"] == "committee_hearing"
    ) == [
        ("2026-03-11", "Public Safety Finance and Policy"),
        ("2026-03-17", "State Government Finance and Policy"),
        ("2026-03-25", "Judiciary Finance and Civil Law"),
        ("2026-03-25", "Public Safety Finance and Policy"),
    ]
    assert "2026-03-02" not in {item["date"] for item in events}
    assert "2026-03-06" not in {item["date"] for item in events}
    assert "2026-03-18" not in {item["date"] for item in events}
    assert "2026-03-19" not in {item["date"] for item in events}
    assert [item["date"] for item in events] == sorted(
        (item["date"] for item in events), reverse=True
    )
    picked = {
        **query,
        "committee": str(committee.id),
        "chamber": "house",
        "limit": 1,
    }
    first = client.get(endpoint, params=picked).json()["data"]
    next_page = {**picked, "offset": 1, "version": first["source_version"]}
    second = client.get(endpoint, params=next_page).json()["data"]
    assert second["source_version"] == first["source_version"]
    assert first["has_more"] is True
    assert first["events"][0]["kind"] == "committee_hearing"
    assert "hjvid/94/" in first["events"][0]["source_url"]
    assert second["events"][0]["kind"] == "committee_movement"
    assert second["events"][0]["source_url"] == (
        "https://www.revisor.mn.gov/bills/94/2026/0/HF/3826/"
    )
    assert second["has_more"] is False
    bill.short_title = "Corrected short label"
    db.flush()
    assert client.get(endpoint, params=next_page).status_code == 409
    fresh = client.get(endpoint, params=picked).json()["data"]
    assert fresh["source_version"] != first["source_version"]
    assert fresh["events"][0]["bill_label"] == bill.short_title
    assert client.get(endpoint, params={**picked, "offset": 25}).status_code == 409
    assert (
        client.get(endpoint, params={**picked, "topic": "Education"}).json()["data"][
            "events"
        ]
        == []
    )
    assert client.get(endpoint, params={"period": "custom"}).status_code == 422


def test_senate_introduction_keeps_its_initial_referral_when_filtered(
    finance_api,  # noqa: F811
    finance_db,  # noqa: F811
):
    db = finance_db
    legislature = db.scalar(
        select(m.LegislativeSession).where(
            m.LegislativeSession.slug == "94-2025-regular"
        )
    )
    senate = db.scalar(select(m.Chamber).where(m.Chamber.slug == "senate"))
    house = db.scalar(select(m.Chamber).where(m.Chamber.slug == "house"))
    bill = m.Bill(
        session_id=legislature.id,
        chamber_id=senate.id,
        bill_key="test-sf-introduction",
        file_type="SF",
        file_number=91233,
        title="Senate bill with a first reading and referral",
    )
    jobs = m.Committee(
        session_id=legislature.id,
        chamber_id=senate.id,
        name="Jobs and Economic Development",
        code="3127",
    )
    source, other_source = db.scalars(
        select(m.SourceArtifact)
        .where(m.SourceArtifact.source_url.like("https://%"))
        .limit(2)
    ).all()
    source.source_url = "https://api.revisor.mn.gov/bills/v1/94/2025/0/SF/91233/"
    db.add_all([bill, jobs])
    db.flush()
    # SF 1832's Revisor history has these first two adjacent Senate actions.
    # A following referral to the same committee is still its own action.
    first_day = datetime(2025, 2, 24, tzinfo=UTC)
    later_day = datetime(2025, 4, 10, tzinfo=UTC)
    actions = []
    for number, at, text, committee, authority, chamber in [
        (1, first_day, "Introduction and first reading", None, source, senate),
        (2, first_day, "Referred to", jobs, source, senate),
        (3, first_day, "Referred to", jobs, source, senate),
        (4, later_day, "Introduction and first reading", None, source, senate),
        (5, later_day, "Referred to", jobs, other_source, senate),
        (2, first_day, "Senate file first reading, referred to", None, source, house),
    ]:
        action = m.BillAction(
            bill_id=bill.id,
            chamber_id=chamber.id,
            committee_id=committee.id if committee else None,
            committee_name=committee.name if committee else None,
            source_artifact_id=authority.id,
            action_number=number,
            action_at=at,
            action_text=text,
        )
        db.add(action)
        actions.append(action)
    db.flush()

    def read(params):
        response = finance_api.get(
            "/api/v1/finance/research/legislative-activity", params=params
        )
        assert response.status_code == 200, response.text
        return response.json()["data"]

    query = {
        "period": "custom",
        "start_date": "2025-02-24",
        "end_date": "2025-04-10",
    }
    filtered = read({**query, "committee": str(jobs.id)})
    assert [
        (row["id"], row["kind"])
        for row in filtered["events"]
        if row["bill_key"] == bill.bill_key
    ] == [
        (str(actions[4].id), "committee_movement"),
        *sorted(
            [
                (str(actions[0].id), "introduction"),
                (str(actions[2].id), "committee_movement"),
            ]
        ),
    ]
    grouped = next(row for row in filtered["events"] if row["id"] == str(actions[0].id))
    assert grouped["committee_name"] == jobs.name
    assert grouped["action_text"] == (
        "Introduction and first reading. Referred to Jobs and Economic Development"
    )
    assert (
        grouped["source_url"] == "https://www.revisor.mn.gov/bills/94/2025/0/SF/91233/"
    )

    first_page_query = {**query, "committee": str(jobs.id), "limit": 1}
    first_page = read(first_page_query)
    next_page_query = {
        **first_page_query,
        "offset": 1,
        "version": first_page["source_version"],
    }
    next_page = read(next_page_query)
    assert first_page["has_more"] and next_page["has_more"]
    assert next_page["events"] == filtered["events"][1:2]

    actions[1].committee_name = "Jobs and Economic Development Committee"
    db.flush()
    assert (
        finance_api.get(
            "/api/v1/finance/research/legislative-activity", params=next_page_query
        ).status_code
        == 409
    )

    unfiltered = read({**query, "limit": 100})
    bill_events = [
        row for row in unfiltered["events"] if row["bill_key"] == bill.bill_key
    ]
    assert {row["id"] for row in bill_events} == {
        str(actions[i].id) for i in (0, 2, 3, 4, 5)
    }
    assert (
        next(row for row in bill_events if row["id"] == str(actions[3].id))[
            "committee_id"
        ]
        is None
    )


def test_unverified_committee_fails_the_job(monkeypatch):
    from alethical.pipeline import legislative_hearing_archive as archive

    monkeypatch.setattr(
        archive,
        "collect",
        lambda *_: ([Archive("95111", "url", "body", [])], ["95222"]),
    )
    monkeypatch.setattr("sys.argv", ["archive", "house", "95", "--dry-run"])
    with pytest.raises(SystemExit) as exc:
        archive.main()
    assert exc.value.code == 1


def test_reader_history_keeps_session_and_bill_from_legacy_status_address():
    address = "https://www.revisor.mn.gov/bills/status_result.php?session=0942025&body=House&bill=HF3826"
    for suffix in ("&format=xml", "&type=xml", ""):
        item = {"kind": "introduction", "source_url": address + suffix}
        assert activity._reader_event(item)["source_url"] == address


def test_current_committee_copy_supersedes_shipped_hearings(finance_db):  # noqa: F811
    # A withdrawn chapter must disappear even if it came from the initial export.
    db = finance_db
    day = date(2026, 3, 25)

    def records():
        return {
            r["committee_code"]
            for r in activity._hearing_events(db, day, day)
            if r["file_type"] == "HF" and r["file_number"] == 3826
        }

    assert records() == {"94015", "94018"}
    url = "https://www.house.mn.gov/htv/archivesCOMM.asp?comm=94018&ls_year=94"
    record(db, "house", 94, [Archive("94018", url, "withdrawn", [])])
    assert records() == {"94015"}

    # A damaged pointer cannot withdraw a different committee's records
    # or block the rest of the archive.
    saved = db.scalar(
        select(m.SourceArtifact).where(m.SourceArtifact.adapter == ADAPTER)
    )
    for key in (None, "house:invalid:94015", "senate:94:94015"):
        saved.source_key = key
        db.flush()
        assert records() == {"94015", "94018"}
    saved.source_key = "house:94:94015"
    saved.metadata_json = {**saved.metadata_json, "events": None}
    db.flush()
    assert records() == {"94015", "94018"}


def test_page_and_filter_choices_do_not_repeat_the_event_query(finance_db):  # noqa: F811
    from sqlalchemy import event

    statements = []

    def capture(connection, cursor, statement, *_):
        if "bill_action" in statement:
            statements.append(statement)

    db = finance_db
    connection = db.connection()
    event.listen(connection, "before_cursor_execute", capture)
    try:
        data = activity.read(
            db,
            start=date(2025, 1, 1),
            end=date(2026, 12, 1),
            chamber="house",
            topic="",
            committee="",
            limit=1,
            offset=0,
        )
    finally:
        event.remove(connection, "before_cursor_execute", capture)
    assert "committees" in data["filters"]
    assert len(statements) == 1


def test_only_accepted_bill_actions_appear_after_a_correction(finance_db):  # noqa: F811
    db = finance_db
    bill = db.scalar(select(m.Bill).join(m.Chamber).where(m.Chamber.slug == "house"))
    run = m.IngestionRun(
        adapter="minnesota_live",
        target_type="bill",
        target_key=bill.bill_key,
        status=m.IngestionStatus.succeeded,
        stats={},
    )
    db.add(run)
    db.flush()
    bill.ingestion_run_id = run.id
    # The same source can be fetched again, changing its own run_id.
    sources = db.scalars(
        select(m.SourceArtifact)
        .where(m.SourceArtifact.source_url.like("https://%"))
        .limit(2)
    ).all()
    day = date(2026, 3, 25)
    actions = []
    for number, source in enumerate(sources, 10001):
        action = m.BillAction(
            bill_id=bill.id,
            chamber_id=bill.chamber_id,
            source_artifact_id=source.id,
            action_number=number,
            action_at=datetime(2026, 3, 25, tzinfo=UTC),
            action_text="Referred to Taxes",
        )
        db.add(action)
        actions.append(action)
    db.flush()

    def reported():
        return {
            row["id"]
            for row in db.execute(activity._recorded_actions(day, day)).mappings()
        }

    first, withdrawn = (str(action.id) for action in actions)
    assert {first, withdrawn} <= reported()
    run.stats = {"action_source_id": str(sources[0].id)}
    db.flush()
    ids = reported()
    assert first in ids and withdrawn not in ids
    # An accepted history without actions supersedes all older entries.
    empty = m.SourceArtifact(
        run_id=run.id,
        adapter="minnesota_live",
        artifact_type=m.ArtifactType.xml,
        source_url=sources[0].source_url,
        storage_path="test-empty",
        content_hash="0" * 64,
        http_status=200,
    )
    db.add(empty)
    db.flush()
    run.stats = {"action_source_id": str(empty.id)}
    db.flush()
    assert reported().isdisjoint({first, withdrawn})


def test_bad_hearing_detail_cannot_displace_real_evidence(finance_db):  # noqa: F811
    db = finance_db
    day = date(2026, 3, 25)
    url = "https://www.house.mn.gov/htv/archivesCOMM.asp?comm=94018&ls_year=94"
    record(db, "house", 94, [Archive("94018", url, "copy", [])])
    saved = db.scalar(
        select(m.SourceArtifact).where(m.SourceArtifact.adapter == ADAPTER)
    )
    event = [
        "2026-03-25",
        "94018",
        "Taxes",
        "HF",
        1,
        "https://www.house.mn.gov/hjvid/94/34",
        "01:00",
    ]
    for index, value in [
        (0, "2026-02-30"),
        (0, "2028-03-25"),
        (2, {}),
        (3, "XX"),
        (4, "1"),
        (4, 0),
        (5, "https://example.org/"),
        (6, []),
    ]:
        broken = event.copy()
        broken[index] = value
        saved.metadata_json = {**saved.metadata_json, "events": [broken]}
        db.flush()
        held = activity._hearing_events(db, day, day)
        assert any(
            r["committee_code"] == "94018" and r["file_number"] == 3826 for r in held
        )
    # A real, well-formed replacement can still correct the original.
    saved.metadata_json = {**saved.metadata_json, "events": [event]}
    db.flush()
    assert [
        r["file_number"]
        for r in activity._hearing_events(db, day, day)
        if r["committee_code"] == "94018"
    ] == [1]


def test_minutes_match_the_hearing_date_and_official_document():
    url = "https://www.lrl.mn.gov/archive/minutes/senate/2025/vets/20250210/vets_20250210_minutes.pdf"
    row = ["2025-02-10", "3136", "Subcommittee on Veterans", "SF", 388, url, "Motion"]
    assert activity._valid_hearing(row, "senate", 94, "3136")
    for wrong in (
        url.replace("20250210", "20250211"),
        url.replace("www.lrl.mn.gov", "other.invalid"),
        url.replace("minutes.pdf", "agenda.pdf"),
        url.replace("/vets/", "/../"),
        url.replace("https:", "http:"),
        url + "?next=other",
    ):
        assert not activity._valid_hearing(
            [*row[:5], wrong, "Motion"], "senate", 94, "3136"
        )


def test_shipped_minutes_have_matching_sources_including_the_scanned_meeting():
    hearings = [
        x
        for x in activity.held_hearings()
        if x["committee_code"] == "3136" and x["legislature"] == 94
    ]
    assert len(hearings) >= 31
    assert {x["file_number"] for x in hearings if x["event_date"] == "2025-03-19"} == {
        488,
        568,
        1706,
        1893,
        1959,
        2550,
    }
    for event in hearings:
        assert activity._valid_hearing(list(event.values())[:7], "senate", 94, "3136")


def test_unidentified_house_archive_cannot_erase_verified_hearings():
    with pytest.raises(ValueError, match="committee heading"):
        parse_recordings(
            "<html><h2>House Committee Archives</h2></html>",
            legislature=94,
            code="94001",
            name="Taxes",
            through=date(2026, 3, 11),
        )


def test_late_minutes_cannot_remove_held_evidence(finance_db):  # noqa: F811
    day = date(2027, 3, 19)
    url = "https://www.lrl.mn.gov/minutes/comm.aspx?commid=1&year=2027&body=senate"
    pdf = "https://www.lrl.mn.gov/archive/minutes/senate/2027/vets/20270319/vets_20270319_minutes.pdf"
    row = [str(day), "1019", "Veterans", "SF", 10, pdf, "Motion"]
    gap = {"date": str(day), "status": "pending", "reason": "minutes not yet due"}
    record(finance_db, "senate", 95, [Archive("1019", url, "first", [row])])
    missing = Archive("1019", url, "missing", [], (gap,), minutes_dates=frozenset())
    other_url = (
        "https://www.senate.mn/committees/cmte_bill_index.php?ls=95&cmte_id=1020"
    )
    other = Archive("1020", other_url, "verified", [])
    assert record(finance_db, "senate", 95, [missing, other]) == ["1019"]
    assert finance_db.scalar(
        select(m.SourceArtifact).where(m.SourceArtifact.source_key == "senate:95:1020")
    ).is_current
    assert len(activity._hearing_events(finance_db, day, day)) == 1
    replacement = Archive(
        "1019", url, "revised", [], minutes_dates=frozenset([str(day)])
    )
    assert record(finance_db, "senate", 95, [replacement]) == []
    assert not activity._hearing_events(finance_db, day, day)


def test_missing_minutes_are_scoped_to_the_meeting_and_replaced_by_a_correction(
    finance_db,  # noqa: F811
):
    day = date(2026, 1, 15)

    def gaps(chamber="", when=day, selected=""):
        return activity.read(
            finance_db,
            start=when,
            end=when,
            chamber=chamber,
            topic="",
            committee=selected,
            limit=25,
            offset=0,
        )["coverage"]["missing_minutes"]

    partial = gaps("senate")
    assert len(partial) == 1 and "Federal Impact" in partial[0]["committee"]
    assert partial[0]["dates"] == [str(day)]
    assert gaps(selected="senate:94:3137") == partial
    assert not gaps(selected="senate:94:3136")
    assert not gaps("house") and not gaps(when=date(2026, 1, 16))
    url = "https://www.senate.mn/committees/cmte_bill_index.php?ls=94&cmte_id=3137"
    record(finance_db, "senate", 94, [Archive("3137", url, "verified index", [])])
    assert not gaps()


def test_old_house_check_uses_the_original_roster_only_after_handover():
    from alethical.pipeline import legislative_hearing_archive as archive

    new = '<h2><a href="/Committees/Home/95008">New committee</a></h2>'
    prior = archive.house_committees(new, 94)
    assert len(prior) == 25 and prior["94010"] == "Ethics"
    assert archive.house_committees(new, 95) == {"95008": "New committee"}
    assert not archive.house_committees("<html>error</html>", 94)
