"""Senate minutes fallback, official hosts and named coverage gaps for hearings."""

import json
from datetime import date, datetime
from hashlib import sha256
from urllib.parse import urlsplit

import httpx
import pytest
from sqlalchemy import select

from alethical.db import models as m
from alethical.pipeline import legislative_hearing_archive as archive
from alethical.tests.finance_fixtures import finance_db  # noqa: F401

NAME = (
    "Agriculture, Veterans, Broadband, and Rural Development - Subcommittee on Veterans"
)
HEADER = (
    "Minnesota State Senate\n"
    "Agriculture, Veterans, Broadband, and Rural Development Subcommittee on Veterans\n"
)
PDF = "https://www.lrl.mn.gov/archive/minutes/senate/{y}/vets/{d}/vets_{d}_minutes.pdf"


def minutes(day: str, body: str) -> str:
    return f"{HEADER}{day}\n3:00 PM, 1150 Minnesota Senate Bldg.\nMinutes\nPresent: Senator First\n{body}\nThe meeting was adjourned at 4:00 PM"


def test_minutes_need_a_recorded_motion_for_each_bill():
    text = minutes(
        "Monday, February 10, 2025",
        "S.F. 586: Senator Hauschild: Veterans on the Lake appropriation.\n"
        "Testifiers: Andy Berkenpas, General Manager\n"
        "Senator Putnam moved that S.F. 586, be laid over for possible\n"
        "9/17/25, 12:15 PM Minnesota Senate\n"
        "https://www.senate.mn/schedule/hearing_minutes.html?hearing_id=1&ls=94 1/2\n"
        "inclusion in the omnibus bill. - MOTION PREVAILED.\n"
        "S.F. 613: Senator Hauschild: Grant appropriation.\n"
        "Senator Putnam moved that S.F. 613, be amended. - MOTION ADOPTED.\n"
        "Senator Putnam moved that S.F. 613, as amended, be recommended to pass.\n"
        "- MOTION PREVAILED.\n"
        "S.F. 674: Senator Seeberger: Mental health services.\n"
        "Senator Putnam moved that S.F. 674 be laid over. - MOTION WITHDRAWN.\n"
        "H.F. 12: Senator Lieske: Presented without action.\n"
        "Adjournment\n",
    )

    hearings, unmatched = archive.parse_minutes(
        text, name=NAME, meeting=date(2025, 2, 10)
    )

    # A page footer inside a motion never breaks it, and the last motion is the outcome.
    assert hearings == [
        (
            "SF",
            586,
            "Senator Putnam moved that S.F. 586, be laid over for possible "
            "inclusion in the omnibus bill. - MOTION PREVAILED.",
        ),
        (
            "SF",
            613,
            "Senator Putnam moved that S.F. 613, as amended, be recommended to pass. "
            "- MOTION PREVAILED.",
        ),
    ]
    # A withdrawn motion or a bill with no motion is named, never counted as heard.
    assert unmatched == [
        "SF 674 has no recorded motion",
        "HF 12 has no recorded motion",
    ]


def test_a_withdrawn_motion_is_not_quoted_with_the_next_one():
    text = minutes(
        "Monday, February 10, 2025",
        "S.F. 674: Senator Seeberger: Mental health services.\n"
        "Senator Putnam moved that S.F. 674 be laid over. - MOTION WITHDRAWN.\n"
        "Senator Kupec moved that S.F. 674 be recommended to pass.\n"
        "- MOTION PREVAILED.\n",
    )
    assert archive.parse_minutes(text, name=NAME, meeting=date(2025, 2, 10)) == (
        [
            (
                "SF",
                674,
                "Senator Kupec moved that S.F. 674 be recommended to pass. "
                "- MOTION PREVAILED.",
            )
        ],
        [],
    )


def test_minutes_for_another_meeting_or_unreadable_text_are_refused():
    text = minutes("Monday, February 10, 2025", "Adjournment\n")
    assert archive.parse_minutes(text, name=NAME, meeting=date(2025, 2, 10)) == ([], [])
    with pytest.raises(ValueError, match="different committee or date"):
        archive.parse_minutes(text, name=NAME, meeting=date(2025, 2, 11))
    with pytest.raises(ValueError, match="different committee or date"):
        archive.parse_minutes(
            text, name="Taxes - Subcommittee on Veterans", meeting=date(2025, 2, 10)
        )
    with pytest.raises(ValueError, match="unreadable"):
        archive.parse_minutes(
            "/0/1 /2 /2 /3/4\n\nKeely Spens", name=NAME, meeting=date(2025, 3, 19)
        )


def test_minutes_are_due_at_the_library_on_october_first():
    assert archive.minutes_due(date(2026, 4, 8)) == date(2026, 10, 1)
    assert archive.minutes_due(date(2025, 9, 30)) == date(2025, 10, 1)
    assert archive.minutes_due(date(2025, 10, 15)) == date(2026, 10, 1)


def library_year(year: int, dates: list[str], title: str = NAME) -> str:
    links = "".join(
        f'<a href="comm?commid=26182-21269&amp;year={year}&amp;date={d}">{d}</a>'
        for d in dates
    )
    return (
        '<h2 class="mb-0"><a id="x" href="comm.aspx?commid=26182-21269&amp;'
        f'year={year}&amp;body=senate">{title} (Senate)</a></h2>{links}'
    )


def library_meeting(day: date, *files: str) -> str:
    folder = f"{day:%Y%m%d}"
    return "".join(
        f"<a data-url='https://www.lrl.mn.gov/archive/minutes/senate/{day.year}/vets/"
        f"{folder}/vets_{folder}_{name}'>x</a>"
        for name in ("Agenda.pdf", *files)
    )


def transport(pages: dict, schedule: list | None = None) -> httpx.MockTransport:
    def handle(request: httpx.Request) -> httpx.Response:
        url = request.url
        if url.path == "/minutes/default":
            return httpx.Response(200, text=pages[int(url.params["year"])])
        if url.path == "/minutes/comm":
            day = datetime.strptime(url.params["date"], "%m/%d/%Y").date()
            return httpx.Response(200, text=pages[day])
        if url.path.endswith(".pdf"):
            return httpx.Response(200, content=url.path.encode())
        if url.path == "/api/schedule/committee/biennium":
            return httpx.Response(200, json={"events": schedule or []})
        return httpx.Response(404)

    return httpx.MockTransport(handle)


def test_subcommittee_without_an_index_reads_official_minutes(monkeypatch):
    heard = date(2025, 2, 10)
    unreadable = date(2025, 3, 19)
    missing = date(2025, 4, 2)
    pending = date(2026, 4, 8)
    texts = {
        f"/archive/minutes/senate/2025/vets/{heard:%Y%m%d}/vets_{heard:%Y%m%d}_minutes.pdf": (
            minutes(
                "Monday, February 10, 2025",
                "S.F. 388: Senator Lieske: Burial fee removal.\n"
                "Senator Putnam moved that S.F. 388, be laid over. - MOTION PREVAILED.\n",
            )
        ),
        f"/archive/minutes/senate/2025/vets/{unreadable:%Y%m%d}/vets_{unreadable:%Y%m%d}_Minutes.pdf": (
            "/0/1 /2\nKeely Spens"
        ),
    }
    monkeypatch.setattr(archive, "minutes_text", lambda body: texts[body.decode()])
    pages = {
        2025: library_year(
            2025, ["02/10/2025", "03/19/2025", "04/02/2025", "01/05/2026"]
        ),
        2026: library_year(2026, ["04/08/2026", "12/30/2026"]),
        heard: library_meeting(heard, "minutes.pdf"),
        unreadable: library_meeting(unreadable, "Minutes.pdf"),
        missing: library_meeting(missing),
        pending: library_meeting(pending),
    }
    schedule = [
        {
            "hearing_start": "2025-12-11 10:00:00",
            "hearing_revision_reason": "Meeting canceled",
        },
        {
            "hearing_start": "2025-02-10 15:00:00",
            "hearing_revision_reason": "Documents added",
        },
        {"hearing_start": "2026-01-15 10:00:00", "hearing_revision_reason": None},
        {"hearing_start": "2027-01-20 10:00:00", "hearing_revision_reason": None},
    ]
    monkeypatch.setitem(archive.REVIEWED_MINUTES_GAPS, (94, "3136"), {"2025-03-19"})

    with httpx.Client(transport=transport(pages, schedule)) as client:
        result = archive.collect_minutes(
            client, legislature=94, code="3136", name=NAME, through=date(2026, 6, 1)
        )

    assert result.events == [
        [
            "2025-02-10",
            "3136",
            NAME,
            "SF",
            388,
            PDF.format(y=2025, d="20250210"),
            "Senator Putnam moved that S.F. 388, be laid over. - MOTION PREVAILED.",
        ]
    ]
    # A listed date in another year's slot and a meeting after today are not used.
    assert json.loads(result.body)["meetings"] == [
        "2025-02-10",
        "2025-03-19",
        "2025-04-02",
        "2026-04-08",
    ]
    assert result.gaps == (
        {
            "date": "2025-03-19",
            "reason": "minutes are unreadable",
            "status": "unreviewed",
        },
        {
            "date": "2025-04-02",
            "reason": "no minutes filed at the library",
            "status": "unreviewed",
        },
        {
            "date": "2026-01-15",
            "reason": "meeting on the Senate schedule has no library entry",
            "status": "unreviewed",
        },
        {
            "date": "2026-04-08",
            "reason": "minutes not yet due at the library",
            "status": "pending",
        },
    )


def test_unknown_library_committee_and_foreign_hosts_are_refused():
    pages = {2025: library_year(2025, [], title="Taxes"), 2026: ""}
    with httpx.Client(transport=transport(pages)) as client:
        with pytest.raises(ValueError, match="no minutes"):
            archive.collect_minutes(
                client, legislature=94, code="3136", name=NAME, through=date(2026, 6, 1)
            )

    def redirect(request: httpx.Request) -> httpx.Response:
        if request.url.host == "www.senate.mn":
            return httpx.Response(301, headers={"location": "https://example.com/x"})
        return httpx.Response(200, text="</html>")

    with httpx.Client(
        transport=httpx.MockTransport(redirect), follow_redirects=True
    ) as client:
        with pytest.raises(ValueError, match="unexpected host"):
            archive.fetch(
                client, "https://www.senate.mn/committees/", archive.SENATE_HOSTS
            )


def test_unreviewed_minutes_gap_fails_only_that_committee(monkeypatch, capsys):
    roster = (
        '<a href="/committees/committee_bio.php?cmte_id=3136&amp;ls=94"><u>'
        f"{NAME}</u></a>"
    )
    missing = date(2025, 4, 2)
    pages = {
        2025: library_year(2025, ["04/02/2025"]),
        2026: library_year(2026, []),
        missing: library_meeting(missing),
    }
    inner = transport(pages)

    def handle(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/committees/":
            return httpx.Response(200, text=roster)
        if request.url.path == "/committees/cmte_bill_index.php":
            return httpx.Response(200, text="no senate_action_view")
        return inner.handle_request(request)

    client = httpx.Client
    monkeypatch.setattr(
        archive.httpx,
        "Client",
        lambda **options: client(transport=httpx.MockTransport(handle), **options),
    )

    assert archive.collect("senate", 94) == ([], ["3136"])
    output = capsys.readouterr().out
    assert "2025-04-02: no minutes filed at the library (unreviewed)" in output
    assert f"Skipped {NAME} (3136): unreviewed minutes gaps" in output


def test_recorded_gaps_refresh_even_when_hearings_do_not_change(finance_db):  # noqa: F811
    url = "https://www.lrl.mn.gov/minutes/comm.aspx?commid=1&year=2025&body=senate"
    row = ["2025-02-10", "3136", NAME, "SF", 388, PDF.format(y=2025, d="20250210"), "x"]
    gap = {
        "date": "2025-03-19",
        "reason": "minutes are unreadable",
        "status": "reviewed",
    }
    archive.record(finance_db, "senate", 94, [archive.Archive("3136", url, "a", [row])])
    archive.record(
        finance_db, "senate", 94, [archive.Archive("3136", url, "b", [row], (gap,))]
    )

    current = finance_db.scalars(
        select(m.SourceArtifact).where(
            m.SourceArtifact.adapter == archive.ADAPTER,
            m.SourceArtifact.is_current.is_(True),
        )
    ).all()
    assert [(a.artifact_type, a.metadata_json["gaps"]) for a in current] == [
        (m.ArtifactType.json, [gap])
    ]
    run = finance_db.scalars(
        select(m.IngestionRun)
        .where(m.IngestionRun.adapter == archive.ADAPTER)
        .order_by(m.IngestionRun.finished_at.desc())
    ).first()
    assert run.stats["gaps"] == {"3136": [gap]}


def test_checked_reading_applies_only_to_the_identical_minutes_file(monkeypatch):
    meeting = date(2025, 3, 19)
    url = PDF.format(y=2025, d="20250319").replace("_minutes", "_Minutes")
    pages = {
        2025: library_year(2025, ["03/19/2025"]),
        2026: library_year(2026, []),
        meeting: library_meeting(meeting, "Minutes.pdf"),
    }
    monkeypatch.setattr(archive, "minutes_text", lambda body: "/0/1 /2\nKeely Spens")
    motion = "Senator Kupec moved that S.F. 568, be laid over. - MOTION PREVAILED."

    def run(fingerprint: str):
        monkeypatch.setitem(
            archive.REVIEWED_MINUTES, url, (fingerprint, (("SF", 568, motion),))
        )
        with httpx.Client(transport=transport(pages)) as client:
            return archive.collect_minutes(
                client,
                legislature=94,
                code="3136",
                name=NAME,
                through=date(2026, 12, 17),
            )

    same = run(sha256(urlsplit(url).path.encode()).hexdigest())
    assert same.events == [["2025-03-19", "3136", NAME, "SF", 568, url, motion]]
    assert same.gaps == ()

    changed = run("0" * 64)
    assert changed.events == []
    assert changed.gaps == (
        {
            "date": "2025-03-19",
            "reason": "minutes are unreadable",
            "status": "unreviewed",
        },
    )


def test_shipped_reading_of_the_scanned_veterans_minutes_is_pinned():
    fingerprint, reading = archive.REVIEWED_MINUTES[
        "https://www.lrl.mn.gov/archive/minutes/senate/2025/vets/20250319/"
        "vets_20250319_Minutes.pdf"
    ]
    assert len(fingerprint) == 64
    assert sorted(number for _, number, _ in reading) == [
        488,
        568,
        1706,
        1893,
        1959,
        2550,
    ]
    assert (94, "3136") not in archive.REVIEWED_MINUTES_GAPS


def test_house_page_with_no_recordings_neither_verifies_nor_erases(monkeypatch, capsys):
    roster = '<h2 class="x"><a href="/Committees/Home/94001">Taxes</a></h2>'
    empty = (
        "<html><h2>House Television Archives - House Committee Archives</h2>"
        "<h1>No Files Found</h1></html>"
    )

    def handle(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/comm/commemlist.asp":
            return httpx.Response(200, text=roster)
        return httpx.Response(200, text=empty)

    client = httpx.Client
    monkeypatch.setattr(
        archive.httpx,
        "Client",
        lambda **options: client(transport=httpx.MockTransport(handle), **options),
    )

    assert archive.collect("house", 94) == ([], [])
    assert "No published recordings for Taxes (94001)" in capsys.readouterr().out


def test_archive_redirect_is_checked_before_requesting_its_target():
    import httpx

    from alethical.pipeline.legislative_hearing_archive import SENATE_HOSTS, fetch

    seen = []

    def respond(request):
        seen.append(request.url.host)
        return (
            httpx.Response(302, headers={"location": "https://other.invalid/"})
            if len(seen) == 1
            else httpx.Response(200)
        )

    with httpx.Client(
        transport=httpx.MockTransport(respond), follow_redirects=True
    ) as client:
        with pytest.raises(ValueError, match="unexpected host"):
            fetch(client, "https://www.senate.mn/committees/", SENATE_HOSTS)
    assert seen == ["www.senate.mn"]


def test_minutes_never_attach_the_next_motion_or_lose_a_different_bill():
    meeting = date(2025, 2, 10)
    day = "Monday, February 10, 2025"
    with pytest.raises(ValueError, match="incomplete"):
        archive.parse_minutes(HEADER + day, name=NAME, meeting=meeting)
    body = (
        "S.F. 388: A bill.\n"
        "Senator First moved that S.F. 388 be reported.\n"
        "Senator Second moved that this committee adjourn. - MOTION PREVAILED.\n"
        "Senator Third moved that H.F. 10 be reported. - MOTION PREVAILED.\n"
    )
    hearings, gaps = archive.parse_minutes(
        minutes(day, body), name=NAME, meeting=meeting
    )
    assert not hearings
    assert any("SF 388" in gap for gap in gaps)
    assert "HF 10 motion outside a bill heading" in gaps
