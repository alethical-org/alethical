"""Check official reports without relying on the Board’s register list pages.

Minn. Stat. § 10A.20 subd. 1b makes 8 a.m. the day after the deadline
the earliest public time. The clock alone proves nothing has been published.
The job queues the totals collector before touching the Board. It independently
checks a sample of sitting members' confirmed legislative committees against
the catalogue and summary. A match proves 1 report, never complete coverage.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
import re
from typing import Any, Callable, Iterable, Mapping, Optional
from zoneinfo import ZoneInfo

from alethical.pipeline import campaign_finance_filings as filings
from alethical.pipeline.campaign_finance_filing_calendars import CALENDARS, CalendarKey

CENTRAL = ZoneInfo("America/Chicago")
#: The statute's release hour, in Minnesota time.
RELEASE_TIME = time(8, 0)
#: How long after a release the job stays registered and checking.
RELEASE_WINDOW = timedelta(days=3)
#: The monitor's targets: a release proven by 8:15, published totals by 10:00.
RELEASE_PROOF_TARGET = timedelta(minutes=15)
TOTALS_TARGET = timedelta(hours=2)
#: Committees asked per turn; each costs 2 Board requests.
PROBES_PER_TURN = 4
#: The calendars a sitting legislator's committee is on, in an election year or not.
MEMBER_CALENDARS = frozenset(
    {
        CalendarKey.legislative_candidate_filing_for_office,
        CalendarKey.candidate_not_filing_for_office,
    }
)
REVIEW_EXIT = 2


# Match the names on the calendars and in the Board's report catalogue. The
# catalogue's type letters have changed meaning and vary by filer in the same year.
REPORT_NAMES = (
    ("pre-primary", re.compile(r"\bpre[\s_-]*prim", re.I)),
    ("pre-general", re.compile(r"\bpre[\s_-]*gen", re.I)),
    ("year-end", re.compile(r"\b(?:year[\s_-]*end|annual report)\b", re.I)),
    ("first", re.compile(r"\b(?:first report|1st quarter)\b", re.I)),
    ("second", re.compile(r"\b(?:second|june) report\b", re.I)),
    ("third", re.compile(r"\bthird report\b", re.I)),
    ("fourth", re.compile(r"\b(?:fourth|september) report\b", re.I)),
    ("fifth", re.compile(r"\bfifth report\b", re.I)),
)


def report_kind(name: str | None) -> str | None:
    if name:
        return next(
            (kind for kind, pattern in REPORT_NAMES if pattern.search(name)), None
        )
    return None


@dataclass(frozen=True)
class Release:
    """One due date's release: when its reports become public, and what they cover."""

    due_date: date
    at: datetime
    #: The member report released that morning, when sitting legislators owe one.
    member_report: Optional[str] = None
    member_period_end: Optional[date] = None

    @property
    def key(self) -> str:
        return f"release:{self.due_date.isoformat()}"


def release_at(due_date: date) -> datetime:
    """8:00 a.m. Central on the day after ``due_date``, as a UTC time."""
    local = datetime.combine(due_date + timedelta(days=1), RELEASE_TIME, CENTRAL)
    return local.astimezone(UTC)


# Board IE/BQ handbook, p. 39, and Minn. Stat. 10A.20 subd. 2a.
# Only some local spending triggers these reports. Wake the collector without
# assigning a filing obligation to any particular committee or candidate.
LOCAL_REPORT_DUE_DATES = (
    date(2027, 4, 14),
    date(2027, 6, 14),
    date(2027, 7, 26),
    date(2027, 9, 21),
    date(2027, 10, 25),
)


def releases(calendars=None) -> list[Release]:
    """Every release the transcribed calendars name, oldest first, 1 per due date."""
    member: dict[date, tuple[str, date]] = {}
    dues: set[date] = set()
    if calendars is None:
        calendars = CALENDARS
        dues.update(LOCAL_REPORT_DUE_DATES)
    for (key, _year), entries in calendars.items():
        for entry in entries:
            dues.add(entry.due_date)
            if key in MEMBER_CALENDARS:
                member.setdefault(entry.due_date, (entry.report_name, entry.period_end))
    return [
        Release(due, release_at(due), *(member.get(due) or (None, None)))
        for due in sorted(dues)
    ]


def latest_release(now: datetime, calendars=None) -> Optional[Release]:
    """The newest release at or before ``now``."""
    passed = [r for r in releases(calendars) if r.at <= now]
    return passed[-1] if passed else None


def active_release(now: datetime, calendars=None) -> Optional[Release]:
    """The release whose window holds ``now``, if any."""
    release = latest_release(now, calendars)
    return release if release and now < release.at + RELEASE_WINDOW else None


def release_reason(
    now: datetime,
    last_full_refresh_at: Optional[datetime],
    calendars=None,
    *,
    verified_after_run: datetime | None = None,
) -> Optional[str]:
    """Why the totals are due because of a release, or None.

    Even an unchanged list cannot rule out publication. A source sample
    verified after an earlier totals load can require one more full pass.
    """
    release = latest_release(now, calendars)
    if release is None:
        return None
    if last_full_refresh_at is not None and last_full_refresh_at >= release.at:
        if verified_after_run and last_full_refresh_at < verified_after_run <= now:
            return (
                "a matching Board summary was first observed after the last totals run"
            )
        return None
    local = release.at.astimezone(CENTRAL)
    return (
        f"the public window opened for reports due {release.due_date.isoformat()} at "
        f"{local:%H:%M} Central on {local.date().isoformat()}, after the last full "
        "totals refresh"
    )


# --- Proving a release ----------------------------------------------------------------


@dataclass(frozen=True)
class Committee:
    registration_number: str
    kind: filings.FilerKind


def filed_in_catalogue(
    catalogue: Iterable[filings.CatalogueReport], release: Release, number: str
) -> bool:
    kind = report_kind(release.member_report)
    period_end = release.member_period_end
    if kind is None or period_end is None:
        return False
    return any(
        report.registration_number == number
        and report.filing_year == period_end.year
        and report.cut_off_date == period_end
        and report_kind(report.report_name) == kind
        and not report.special_election
        and report.effective_amendment_index is not None
        and report.effective_amendment_index >= 0
        for report in catalogue
    )


def summary_covers(tab: filings.FinancialTab, period_end: date) -> bool:
    """Whether the Board's own summary covers the report's period end."""
    figures = tab.years.get(period_end.year)
    return figures is not None and figures.reported_through == period_end


def probe_order(
    committees: Iterable[Committee], probed: Mapping[str, str]
) -> list[Committee]:
    """Never-asked committees first, then the longest-unasked."""
    return sorted(
        committees,
        key=lambda c: (probed.get(c.registration_number) or "", c.registration_number),
    )


ProbeFn = Callable[[Committee, tuple[int, int]], tuple[list, filings.FinancialTab]]


def start(
    release: Release,
    state: Mapping[str, Any],
    now: datetime,
    money_started_at: datetime | None,
) -> tuple[dict, bool]:
    """Persist this with the signal in one commit before the first network call."""
    updated = dict(state)
    if updated.get("money_requested_at") or now < release.at:
        return updated, False
    if money_started_at and money_started_at >= release.at:
        updated["money_requested_at"] = money_started_at.isoformat()
        updated["money_started_on_its_own"] = True
        return updated, False
    updated["money_requested_at"] = now.isoformat()
    return updated, True


def check(
    release: Release,
    state: Mapping[str, Any],
    *,
    now: datetime,
    committees: list[Committee],
    members_published: int,
    probe: ProbeFn,
    clock: Callable[[], datetime] | None = None,
) -> tuple[dict[str, Any], dict[str, Any], int]:
    """Return new state, safe evidence and exit code for one bounded turn."""
    if now < release.at:
        raise ValueError("The public window has not opened")
    state = dict(state)
    observed = clock or (lambda: now)
    probes: list[dict[str, str]] = []
    failed = 0
    period_end = release.member_period_end
    if period_end is not None and not state.get("release_verified_at"):
        probed = dict(state.get("probed") or {})
        segment = filings.segment_for_year(period_end.year)
        for committee in probe_order(committees, probed)[:PROBES_PER_TURN]:
            probed[committee.registration_number] = now.isoformat()
            try:
                catalogue, tab = probe(committee, segment)
            except Exception:  # a Board failure on 1 committee is not fatal
                failed += 1
                probes.append(
                    {"registration": committee.registration_number, "outcome": "failed"}
                )
                continue
            if tab.errors:
                failed += 1
                probes.append(
                    {"registration": committee.registration_number, "outcome": "failed"}
                )
                continue
            filed = filed_in_catalogue(
                catalogue, release, committee.registration_number
            )
            if filed and not state.get("catalogue_filed_at"):
                # Catalogue and summary publication can be days apart.
                state["catalogue_filed_at"] = observed().isoformat()
                state["catalogue_filed_by"] = committee.registration_number
            if filed and summary_covers(tab, period_end):
                state["release_verified_at"] = observed().isoformat()
                state["verified_by"] = committee.registration_number
                probes.append(
                    {
                        "registration": committee.registration_number,
                        "outcome": "released",
                    }
                )
                break
            probes.append(
                {
                    "registration": committee.registration_number,
                    "outcome": "filed_summary_not_updated" if filed else "not_yet",
                }
            )
        state["probed"] = probed

    if (
        period_end is not None
        and members_published
        and not state.get("totals_verified_at")
    ):
        state["totals_verified_at"] = now.isoformat()
    if period_end is not None:
        state["members_with_new_totals"] = members_published

    verified_at = state.get("release_verified_at")
    totals_at = state.get("totals_verified_at") if members_published else None
    finding: dict[str, Any] = {
        "status": "release_window",
        "release_due": release.due_date.isoformat(),
        "released_at": release.at.isoformat(),
        "member_report": release.member_report,
        "money_requested_at": state.get("money_requested_at"),
        "release_verified": bool(verified_at),
        "release_verified_at": verified_at,
        "verified_by": state.get("verified_by"),
        "catalogue_filed_at": state.get("catalogue_filed_at"),
        "catalogue_filed_by": state.get("catalogue_filed_by"),
        "totals_verified": bool(totals_at),
        "totals_verified_at": totals_at,
        "members_with_new_totals": state.get("members_with_new_totals"),
        "probes": probes,
    }
    if period_end is None:
        finding["status"] = "no_member_report_scheduled"

    finished = observed()
    code = 0
    if probes and failed == len(probes):
        code = 1
    elif period_end is not None and (
        (not verified_at and finished >= release.at + RELEASE_PROOF_TARGET)
        or (not totals_at and finished >= release.at + TOTALS_TARGET)
    ):
        code = REVIEW_EXIT
    finding["complete"] = period_end is None or bool(verified_at and totals_at)
    return state, finding, code
