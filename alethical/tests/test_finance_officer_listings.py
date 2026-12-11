"""Officer names read from Board committee pages, report covers and 24-hour notices (#3081)."""

import uuid
from datetime import UTC, date, datetime

import pytest
from sqlalchemy import delete
from sqlalchemy.orm import Session

from alethical.api.services import finance_role_records as roles
from alethical.db import models as m
from alethical.db.session import get_engine
from alethical.pipeline import campaign_finance_officers as officers

Kind = m.CampaignFinanceFilerKind


def contact(position, name):
    return (
        '<div class="col-md-4 spec-contact candidate-contact"><span class="title">'
        f'<span class="position">{position}</span>\n\t\t\t\t\t<span class="name">{name}</span>'
        '</span><span class="email">someone@example.com</span></div>'
    )


def test_committee_page_keeps_only_officer_roles_and_their_printed_names():
    page = "".join(
        [
            contact("Committee", "Lisa Demuth for Governor"),
            contact("Candidate", "Lisa Demuth"),
            contact("Lieutenant Governor", "Ryan Wilson"),
            contact("Chair", "Mike O&#039;Connor"),
            contact("Treasurer", "Jordan Wileman"),
            contact("Deputy Treasurer", "B Kent Eken"),
            contact("Depository", "BMO Bank NA"),
        ]
    )
    assert officers.parse_officer_page(page) == [
        ("Chair", "Mike O'Connor"),
        ("Treasurer", "Jordan Wileman"),
        ("Deputy treasurer", "B Kent Eken"),
    ]
    assert (
        officers.parse_officer_page("<p>No information found for Officers</p>") is None
    )
    assert officers.parse_officer_page(contact("Depository", "Bremer Bank")) == []


NEW_COVER = """Report of Receipts and Expenditures for
Principal Campaign Committee
Period Covered: 01/01/2026 through 03/31/2026
Registration Number: 18336
Committee Name: Keith Ellison for Attorney General
Candidate Name: Ellison, Keith
Treasurer Name: McGrath, Dan
Treasurer Address:   Minneapolis, MN 55417
"""

OLD_FUND_COVER = """Report of Receipts and Expenditures
for Political Committee or Political Fund
Period Covered:  1/1/2022 through 12/31/2022
Lake of the Woods DFL
20908
Fieldseth, Joanne
Committee Information:
Baudette  MN  566230701
Registration number:
Committee name:
Treasurer name:
Treasurer address:
No change since
"""

OLD_CANDIDATE_COVER = """for Principal Campaign Committee
Period Covered:  1/1/2022 through 12/31/2022
Senator (John) Marty Volunteer Committee
11880
Marty, John J
Senate District: 40
Finucane, Hallie
Committee Information:
Roseville  MN  55113
Registration number:
Committee name:
Candidate name:
Office and District:
Treasurer name:
Treasurer address:
No change since
"""


def test_report_cover_reads_both_layouts_and_refuses_to_guess():
    reading, _ = officers.parse_cover(NEW_COVER, "18336")
    assert reading.treasurer == "McGrath, Dan"
    assert (reading.period_start, reading.period_end) == (
        date(2026, 1, 1),
        date(2026, 3, 31),
    )
    reading, _ = officers.parse_cover(OLD_FUND_COVER, "20908")
    assert (reading.treasurer, reading.committee) == (
        "Fieldseth, Joanne",
        "Lake of the Woods DFL",
    )
    reading, _ = officers.parse_cover(OLD_CANDIDATE_COVER, "11880")
    assert reading.treasurer == "Finucane, Hallie"
    # A blank treasurer shifts the value block by 1, so it must fail, never read the
    # office line as a person.
    blank = OLD_CANDIDATE_COVER.replace("Finucane, Hallie\n", "")
    assert officers.parse_cover(blank, "11880") == (
        None,
        "the cover prints no treasurer name",
    )
    assert officers.parse_cover(NEW_COVER, "99999")[0] is None
    assert officers.parse_cover(OLD_FUND_COVER, "99999")[0] is None
    assert officers.parse_cover(NEW_COVER.replace("McGrath, Dan", ""), "18336") == (
        None,
        "the cover prints no treasurer name",
    )
    assert officers.parse_cover("", "1") == (None, "page 1 has no extractable text")
    assert officers.report_pdf_url(
        Kind.candidate_committee, "18336", 2026, "A", 1, False
    ) == (
        "https://cfb.mn.gov/rptViewer/Main.php?do=viewPDF&year=26&type=pcc&period=A"
        "&se=0&regnum=18336&amend=1#page=1"
    )


def test_a_run_with_many_unreachable_reads_is_not_published():
    result = officers.RunResult(officers.REGISTRATION_PAGE, datetime.now(UTC))
    result.requested = 20
    result.failures = [{"class": "unreadable", "reason": "scanned"}] * 5
    assert result.publishable()
    result.failures.append({"class": "unreachable", "reason": "request failed"})
    result.failures.append({"class": "unreachable", "reason": "request failed"})
    assert not result.publishable()


class FakeReply:
    def __init__(self, body):
        self.body = body
        self.status_code = 200
        self.content_hash = "abc"
        self.completed_at = datetime.now(UTC)

    def json(self):
        if isinstance(self.body, str):
            raise ValueError("not JSON")
        return self.body


def test_registration_pages_record_a_broken_reply_and_wait_between_requests(
    monkeypatch,
):
    filers = [
        m.CampaignFinanceFiler(
            registration_number=r, kind=Kind.candidate_committee, name=f"C {r}"
        )
        for r in (1, 2, 3)
    ]
    replies = iter(
        [
            FakeReply("<html>Down for maintenance</html>"),
            FakeReply({"tabcontent": "<p>No contacts</p>"}),
            FakeReply({"tabcontent": contact("Treasurer", "Pat Doe")}),
        ]
    )
    pauses = []
    monkeypatch.setattr(officers, "current_filers", lambda db: filers)
    monkeypatch.setattr(officers.filings, "post_form", lambda *a: next(replies))
    monkeypatch.setattr(officers.time, "sleep", pauses.append)
    result = officers.read_registration_pages(
        None, http=object(), spacing_seconds=0.25, today=date(2026, 12, 8)
    )
    assert pauses == [0.25, 0.25]
    assert (result.requested, result.read, result.without_officers) == (3, 2, 1)
    assert [f["class"] for f in result.failures] == ["unreachable"]
    assert [(x.role, x.name_as_filed) for x in result.listings] == [
        ("Treasurer", "Pat Doe")
    ]


def test_a_limited_sample_is_never_published(monkeypatch):
    sample = officers.RunResult(officers.REGISTRATION_PAGE, datetime.now(UTC))
    published = []

    class FakeSession:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def get_bind(self):
            return type("B", (), {"url": type("U", (), {"host": "local"})()})()

    monkeypatch.setattr(
        "alethical.db.session.get_session_factory", lambda: lambda: FakeSession()
    )
    monkeypatch.setattr(officers, "read_registration_pages", lambda *a, **k: sample)
    monkeypatch.setattr(officers, "publish", lambda db, r: published.append(r))
    assert officers.main(["registration-pages", "--limit", "5"]) == 1
    assert published == []


NOW = datetime(2026, 12, 8, 15, tzinfo=UTC)


def listing(run, source, reg, role, name, observed, **extra):
    return m.CampaignFinanceOfficerListing(
        id=uuid.uuid4(),
        run_id=run.id,
        source_kind=source,
        registration_number=reg,
        filer_kind=Kind.candidate_committee,
        committee_name_as_filed=extra.pop("committee", f"Committee {reg}"),
        role=role,
        name_as_filed=name,
        observed_on=observed,
        source_url=extra.pop("url", f"https://cfb.mn.gov/{source}/{reg}/{name}"),
        locator="Officers tab, registration " + reg,
        source_hash="a" * 64,
        fetched_at=NOW,
        **extra,
    )


@pytest.fixture()
def held(seed_database):
    with Session(get_engine()) as db:
        page = m.CampaignFinanceOfficerRun(
            id=uuid.uuid4(),
            source_kind="registration_page",
            started_at=NOW,
            finished_at=NOW,
            status="published",
            requested=40,
            read=39,
            failures=[{"registration": "88009", "class": "unreachable", "reason": "x"}],
            covered_years=[2026],
        )
        cover = m.CampaignFinanceOfficerRun(
            id=uuid.uuid4(),
            source_kind="report_cover",
            started_at=NOW,
            finished_at=NOW,
            status="published",
            requested=10,
            read=8,
            failures=[],
            covered_years=[2024, 2026],
        )
        rejected = m.CampaignFinanceOfficerRun(
            id=uuid.uuid4(),
            source_kind="registration_page",
            started_at=NOW,
            finished_at=datetime(2026, 12, 9, tzinfo=UTC),
            status="rejected",
        )
        db.add_all([page, cover, rejected])
        db.flush()
        rows = [
            listing(
                page,
                "registration_page",
                "88001",
                "Chair",
                "Avery Quillfeather",
                date(2026, 12, 8),
            ),
            listing(
                page,
                "registration_page",
                "88001",
                "Treasurer",
                "Blake Quillfeather",
                date(2026, 12, 8),
            ),
            listing(
                page,
                "registration_page",
                "88002",
                "Treasurer",
                "Casey Marrowdale",
                date(2026, 12, 8),
            ),
            listing(
                page,
                "registration_page",
                "41174",
                "Chair",
                "Dana Victorson",
                date(2026, 12, 8),
            ),
            listing(
                rejected,
                "registration_page",
                "88001",
                "Chair",
                "Not Served",
                date(2026, 12, 9),
            ),
            # 2 reports in 2024 under 1 name, with different spacing and case.
            listing(
                cover,
                "report_cover",
                "88002",
                "Treasurer",
                "Marrowdale, Casey",
                date(2024, 6, 30),
                filing_year=2024,
                period_start=date(2024, 1, 1),
                period_end=date(2024, 6, 30),
                url="https://cfb.mn.gov/r1#page=1",
            ),
            listing(
                cover,
                "report_cover",
                "88002",
                "Treasurer",
                "MARROWDALE,  Casey",
                date(2024, 12, 31),
                filing_year=2024,
                period_start=date(2024, 7, 1),
                period_end=date(2024, 12, 31),
                url="https://cfb.mn.gov/r2#page=1",
            ),
            # The same filing a hand-checked appointment already cites.
            listing(
                cover,
                "report_cover",
                "19287",
                "Treasurer",
                "Wileman, Jordan",
                date(2026, 7, 20),
                filing_year=2026,
                period_end=date(2026, 7, 20),
                url="https://cfb.mn.gov/r3#page=1",
            ),
        ]
        rows += [
            listing(
                page,
                "registration_page",
                f"8810{i:02d}",
                "Treasurer",
                f"Pagewright {i:02d}",
                date(2026, 12, 8),
            )
            for i in range(30)
        ]
        db.add_all(rows)
        for i, day in enumerate((date(2026, 8, 3), date(2026, 10, 30))):
            db.add(
                m.CampaignFinanceContributionNotice(
                    registration_number="88001",
                    filer_kind=Kind.candidate_committee,
                    filing_year=2026,
                    notice_period="PreGeneral",
                    board_notice_id=f"26100{i}_000000",
                    first_listed_at=NOW,
                    last_listed_at=NOW,
                    committee_name_as_filed="Committee 88001",
                    treasurer_name="Quillfeather, Blake",
                    submitted_on=day,
                    document_hash="b" * 64,
                )
            )
        db.commit()
        yield db
        db.execute(
            delete(m.CampaignFinanceContributionNotice).where(
                m.CampaignFinanceContributionNotice.registration_number == "88001"
            )
        )
        db.execute(
            delete(m.CampaignFinanceOfficerRun).where(
                m.CampaignFinanceOfficerRun.id.in_([page.id, cover.id, rejected.id])
            )
        )
        db.commit()


def test_directory_lists_every_official_name_with_its_record(held):
    db = held
    data = roles.read(db, roles.RoleScope(q="Quillfeather"))
    names = {
        (f["title"], f["fields"]["role"], f["fields"]["record"])
        for f in data["findings"]
    }
    assert names == {
        ("Avery Quillfeather", "Chair", "Board committee page"),
        ("Blake Quillfeather", "Treasurer", "Board committee page"),
        ("Quillfeather, Blake", "Treasurer", "24-hour notice"),
    }
    # A rejected run is never served.
    assert not roles.read(db, roles.RoleScope(q="Not Served"))["total"]
    notice = next(
        f for f in data["findings"] if f["fields"]["record"] == "24-hour notice"
    )
    assert notice["fields"]["records"] == 2 and len(notice["citations"]) == 2
    assert notice["fields"]["period"] == (
        "Listed on 2 notices submitted August 3 to October 30, 2026 · service dates unconfirmed"
    )
    assert notice["citations"][0]["source_url"].startswith(
        "https://cfb.mn.gov/rptViewer/Main.php?do=viewPDF&year=26&type=notice"
    )
    for f in data["findings"]:
        assert f["fields"]["service_status"] == "listed"
        assert f["fields"]["identity_confirmed"] is False
        assert f["fields"]["supported_start"] is None
    # Same name on 2 committees stays 2 people: each row is its own person.
    assert len({f["fields"]["person_id"] for f in data["findings"]}) == 3


def test_repeated_reports_are_one_listing_and_years_are_kept_apart(held):
    db = held
    rows = roles.read(db, roles.RoleScope(committee="88002"), limit=100)["findings"]
    by_year = {f["fields"]["observation_date"][:4]: f for f in rows}
    assert set(by_year) == {"2024", "2026"}
    assert by_year["2024"]["fields"]["records"] == 2
    assert (
        by_year["2024"]["fields"]["period"]
        == "Listed on 2 reports for 2024 · service dates unconfirmed"
    )
    assert [c["pdf_page"] for c in by_year["2024"]["citations"]] == [1, 1]
    only_2024 = roles.read(db, roles.RoleScope(committee="88002", year=2024))
    assert [f["fields"]["observation_date"][:4] for f in only_2024["findings"]] == [
        "2024"
    ]


def test_a_listing_that_repeats_a_reviewed_appointment_adds_its_citation(held):
    db = held
    rows = roles.read(db, roles.RoleScope(committee="19287"))["findings"]
    assert [f["id"] for f in rows] == ["appointment:treasurer-board-19287-2026-C-0"]
    assert rows[0]["citations"][0]["document_id"] == "board-19287-2026-C-0"
    assert rows[0]["citations"][-1]["source_url"] == "https://cfb.mn.gov/r3#page=1"


def test_new_evidence_closes_an_unavailable_role_and_coverage_says_what_was_read(held):
    db = held
    data = roles.read(db, roles.RoleScope(q="DGA", role="Chair"))
    assert data["unavailable_officers"] == []
    data = roles.read(db, roles.RoleScope(committee="41174"), limit=100)
    assert {f["fields"]["role"] for f in data["findings"]} == {"Chair", "Treasurer"}
    coverage = " ".join(data["coverage"])
    assert "39 of 40 registered committees read, 1 could not be read" in coverage
    assert "Report covers 2024 to 2026: 8 of 10 reports" in coverage
    assert "Reports filed before 2022" in coverage


def test_paging_past_the_first_page_and_held_findings_resolve(held):
    db = held
    first = roles.read(db, roles.RoleScope(q="Pagewright"))
    second = roles.read(db, roles.RoleScope(q="Pagewright"), offset=25)
    assert first["total"] == second["total"] == 30
    assert len(first["findings"]) == 25 and len(second["findings"]) == 5
    assert not {f["id"] for f in first["findings"]} & {
        f["id"] for f in second["findings"]
    }
    picked = second["findings"][0]
    assert roles.resolve_findings(
        db, second["scope"], second["source_version"], [picked["id"]]
    )["findings"] == [picked]
    person = roles.read(db, roles.RoleScope(person=picked["fields"]["person_id"]))
    assert person["total"] == 1 and person["person_profile"] == {
        "name": picked["title"]
    }


def test_the_directory_opens_on_the_newest_records_not_the_hand_checked_sample(held):
    db = held

    def year(f):
        day = (
            f["fields"].get("observation_date")
            or f["fields"].get("supported_end")
            or f["fields"].get("supported_start")
            or ""
        )
        return int(day[:4]) if day[:4].isdigit() else 0

    everything = roles.read(db, roles.RoleScope(), limit=None)
    years = [year(f) for f in everything["findings"]]
    assert years == sorted(years, reverse=True)
    first_page = roles.read(db, roles.RoleScope())["findings"]
    reviewed = {"appointment:" + a["id"] for a in roles.catalog()["appointments"]}
    assert everything["total"] > 25
    assert len({f["id"] for f in first_page} & reviewed) < len(reviewed)
    assert first_page[0]["id"] not in reviewed


def test_the_whole_directory_lists_no_unavailable_notes_but_a_search_still_does(held):
    db = held
    assert roles.read(db, roles.RoleScope())["unavailable_officers"] == []
    assert roles.read(db, roles.RoleScope(role="Chair"))["unavailable_officers"] == []
    searched = roles.read(db, roles.RoleScope(q="PEOPLE"))["unavailable_officers"]
    assert [u["registration"] for u in searched] == ["30686"]
    on_page = roles.read(db, roles.RoleScope(committee="30686"))["unavailable_officers"]
    assert [u["registration"] for u in on_page] == ["30686"]


def test_grouped_officer_browse_keeps_every_source_and_original_route(held):
    from fastapi import HTTPException

    scope = {
        "view": "officers",
        "grouped": True,
        "q": "Quillfeather, Blake",
        "year": 2026,
    }
    grouped = roles.read(held, roles.RoleScope(**scope))
    assert grouped["total"] == 1
    (row,) = grouped["findings"]
    assert row["title"] == "Blake Quillfeather"
    assert row["fields"]["person_id"].startswith("officer-listing-")
    assert row["fields"]["identity_confirmed"] is False
    assert len(row["citations"]) == 3
    assert {
        (part["name"], len(part["citations"])) for part in row["officer_records"]
    } == {("Blake Quillfeather", 1), ("Quillfeather, Blake", 2)}
    assert sorted(
        c["source_url"] for part in row["officer_records"] for c in part["citations"]
    ) == sorted(c["source_url"] for c in row["citations"])
    raw_scope = {"view": "officers", "q": "Blake Quillfeather"}
    raw = roles.read(held, roles.RoleScope(**raw_scope))
    assert raw["total"] == 2
    for old in raw["findings"]:
        picked = roles.resolve_findings(
            held, raw_scope, raw["source_version"], [old["id"]]
        )
        assert picked["findings"] == [old]
        for grouped_mode in [False, True]:
            detail = roles.read(
                held,
                roles.RoleScope(
                    person=old["fields"]["person_id"], grouped=grouped_mode
                ),
            )
            assert detail["findings"][0]["id"] == old["id"] and detail["total"] == 1
    for ids in (None, [row["id"]]):
        assert roles.resolve_findings(
            held, grouped["scope"], grouped["source_version"], ids
        )["findings"] == [row]
    with pytest.raises(HTTPException, match="source changed"):
        roles.resolve_findings(held, scope, "stale", [row["id"]])
    assert (
        roles.read(held, roles.RoleScope(person=row["fields"]["person_id"]))[
            "person_profile"
        ]["name"]
        == row["title"]
    )
    assert (
        roles.read(held, roles.RoleScope(**{**scope, "year": 2025}))["findings"] == []
    )


def test_grouped_sources_survive_both_report_snapshot_paths(held):
    import json
    import zlib
    from alethical.api.services import finance_large_evidence as bulk
    from alethical.api.services import finance_workspace_evidence as evidence

    for grouped, expected in [(False, 2), (True, 1)]:
        scope = roles.RoleScope(q="Blake Quillfeather", grouped=grouped)
        read = roles.read(held, scope)
        # The browser's select-all count, verified snapshot, and prebuilt bulk set
        # must agree even when the old name-order variants become one card.
        assert read["total"] == expected
        pages = list(
            bulk.source_pages(
                held, read["scope"], read["source_version"], lambda _: None
            )
        )
        assert pages == [read["findings"]]
        for pos, row in enumerate(pages[0]):
            saved = evidence.safe_finding(row)
            assert saved["evidence_key"] == row["id"]
            packed = bulk.encoded(uuid.uuid4(), uuid.uuid4(), pos, row)
            snapshot = json.loads(zlib.decompress(packed["packed_finding"]))
            assert snapshot["source_id"] == row["id"]
            assert snapshot["citations"] == saved["citations"]
            if grouped:
                assert snapshot["officer_records"] == row["officer_records"]


def test_grouped_lookup_pages_search_both_orders_and_preserves_legacy_filing(held):
    from alethical.api.services import finance_record_lookup as lookup

    for name in ("Quillfeather, Blake", "Blake Quillfeather"):
        result = lookup.lookup(held, name, {"groups": []}, limit=1)
        matches = [
            card
            for card in result["printed"]
            if card["path"].startswith("/money/officers/")
        ]
        assert len(matches) == 1 and matches[0]["name"] == "Blake Quillfeather"
        assert matches[0]["path"].startswith("/money/officers/officer-listing-")
        assert not result["more"]
    pages = [
        roles.read(held, roles.RoleScope(grouped=True, q="Pagewright"), offset=offset)
        for offset in (0, 25)
    ]
    assert pages[0]["total"] == pages[1]["total"] == 30
    assert len({r["id"] for p in pages for r in p["findings"]}) == 30


def test_grouping_observations_is_not_a_person_or_term_merge():
    from alethical.api.services import finance_officer_groups as groups

    def row(id, title="Tessaly, Rowan", **kwargs):
        return {
            "id": id,
            "name_as_filed": title,
            "person_id": id,
            "jurisdiction": "Minnesota",
            "registration": "17868",
            "committee": "Example",
            "role": "Treasurer",
            "period": "Listed on the filing for 2026",
            "supported_start": None,
            "supported_end": None,
            "citations": [{"source_url": "https://cfb.mn.gov/list", "locator": id}],
            **kwargs,
        }

    primary = row("board-page-one", "Rowan Tessaly")
    second = row("source-two")
    others = [
        row("different-initial", "Tessaly, Rowan S."),
        row("suffix", "Tessaly Jr., Rowan"),
        row("other-name", "Tim Tessaly"),
        row("other-reg", registration="00009"),
        row("deputy", role="Deputy treasurer"),
        row("other-year", listing_year=2025),
        row("verified", person_id="confirmed-id"),
        row("dated", supported_start="2026-01-01"),
        row("another-jurisdiction", jurisdiction="Federal"),
        row("unknown-year", period="Date unavailable"),
        row("two-years", period="2025 or 2026"),
        row("no-registration", registration=None),
    ]

    def build(rows):
        return groups.make_groups(
            rows, lambda id: id == "confirmed-id", roles._newest_first
        )

    target = build([primary])[0]["id"]
    for members in ([primary, second, *others], [*others, second, primary]):
        got = build(members)
        assert len(got) == 1 + len(others)
        group = next(r for r in got if r["id"] == target)
        assert (
            group["name_as_filed"] == "Rowan Tessaly"
            and group["supported_start"] is None
        )
        assert {p["name"] for p in group["_officer_records"]} == {
            "Tessaly, Rowan",
            "Rowan Tessaly",
        }
        assert len(group["citations"]) == 2  # same URL, distinct locators
    assert groups.name_key("Marlowe Jr., Ivo") == groups.name_key("Ivo Marlowe Jr")
    assert groups.name_key("Tessaly, Rowan A.") != groups.name_key("Rowan Tessaly")
    assert groups.name_key("Tessaly, Rowan") != groups.name_key("Tessaly Rowan")
    assert groups.name_key("Tessaly, Rowan, CPA") != groups.name_key("Rowan Tessaly")


def test_same_document_with_a_different_officer_never_creates_a_match():
    known = next(
        r
        for r in roles.catalog()["appointments"]
        if r["id"] == "dga-notice-41174-20260811"
    )
    source = roles.citation(known["source"])
    listing = {
        **known,
        "id": "different-person",
        "person_id": "different-person",
        "name_as_filed": "A different name",
        "citations": [source],
    }
    rows = roles._merge_with_reviewed([listing])
    assert {r["id"] for r in rows if r["registration"] == "41174"} >= {
        known["id"],
        "different-person",
    }


def test_same_registration_in_another_jurisdiction_is_never_the_same_observation():
    known = next(
        r
        for r in roles.catalog()["appointments"]
        if r["id"] == "dga-notice-41174-20260811"
    )
    listing = {
        **known,
        "id": "other-jurisdiction",
        "person_id": "other-jurisdiction",
        "jurisdiction": "Federal",
        "citations": [roles.citation(known["source"])],
    }
    matched = [
        row
        for row in roles._merge_with_reviewed([listing])
        if row["registration"] == known["registration"]
    ]
    assert {row["id"] for row in matched} == {known["id"], listing["id"]}


def test_grouped_reader_only_builds_payload_for_requested_page(held, monkeypatch):
    calls = []
    original = roles.finding

    def count(*args, **kwargs):
        calls.append(args[0])
        return original(*args, **kwargs)

    monkeypatch.setattr(roles, "finding", count)
    data = roles.read(
        held, roles.RoleScope(grouped=True, q="Pagewright"), offset=25, limit=2
    )
    assert data["total"] == 30
    assert calls == [row["id"] for row in data["findings"]]


def test_a_year_filter_keeps_undated_hand_checked_appointments_when_grouped(held):
    """A hand-checked appointment with no service dates stays under every year, grouped
    or not; only an official listing belongs to the 1 year it was filed."""
    db = held
    reviewed = {
        row["id"]
        for row in roles.catalog()["appointments"]
        if not row.get("supported_start") and not row.get("supported_end")
    }
    assert reviewed
    for year in (2021, 2025, 2026):
        plain = roles.read(db, roles.RoleScope(year=year), limit=None)["findings"]
        grouped = roles.read(db, roles.RoleScope(year=year, grouped=True), limit=None)[
            "findings"
        ]
        kept = {
            record["id"].removeprefix("appointment:")
            for f in grouped
            for record in f.get("officer_records", [])
        }
        assert {
            f["id"].removeprefix("appointment:")
            for f in plain
            if f["id"].removeprefix("appointment:") in reviewed
        } <= kept, year
