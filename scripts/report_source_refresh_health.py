#!/usr/bin/env python3
"""Keep one quiet, grouped source-update issue; no AI calls or source writes."""

from __future__ import annotations
from datetime import UTC, date, datetime, timedelta
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
import time
import subprocess

import httpx
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from alethical.db.session import database_url_for_target, NO_PREPARED_STATEMENTS
from alethical.pipeline.candidate_election_calendar import (
    CALENDAR_URL,
    SPECIAL_CALENDAR_URL,
)
from alethical.pipeline.roll_call_review import roll_call_identity

REPO = "alethical-org/alethical"
TITLE = "Public-record updates need attention"
MARKER = "<!-- source-refresh-health:"
#: The problems the issue body last described, so a new one can be told apart.
PROBLEMS_MARKER = "<!-- source-refresh-problems:"
#: When each problem last mentioned the owner, so a problem that clears and returns
#: between hourly runs is not announced again every time.
MENTIONED_MARKER = "<!-- source-refresh-mentioned:"
MENTION_QUIET = timedelta(hours=24)
#: Problems held back by that quiet period, announced once it passes if still open.
DEFERRED_MARKER = "<!-- source-refresh-deferred:"
#: A failed workflow step always comes with the failed job's own row, so it is shown
#: but never announced on its own.
UNANNOUNCED = ("workflow-collect:",)
#: Who is told when a new problem appears. An edited issue body notifies nobody.
OWNER = "euglopi"
_REGISTRATION = re.compile(r"[0-9]{3,8}")
_CHECK = re.compile(r"[A-Za-z0-9_ ./:-]{1,80}")


def health(db):
    # Keep the public warning usable even if a new collector cannot import.
    from alethical.pipeline.record_refresh import (
        enabled_families,
        health as source_health,
    )

    rows = source_health(db)
    if "campaign" in enabled_families():
        try:
            from alethical.api.services.expected_reports import (
                expected_report_problems,
                publication_problems,
            )

            now = datetime.now(UTC)
            rows.extend(publication_problems(db, now=now))
            rows.extend(expected_report_problems(db, now=now))
        except Exception:
            # Preserve the earlier feed findings when this separate proof fails.
            rows.append(
                {
                    "name": "campaign-release-check",
                    "status": "failed",
                    "running": False,
                    "overdue": False,
                    "source": "https://cfb.mn.gov/reports/",
                }
            )
    return rows


def monitor_problems() -> list[dict]:
    """GitHub can still report a silent API worker, even if its DB read failed."""
    workflow = f"{REPO}/.github/workflows/source-record-refresh.yml@refs/heads/main"
    if os.getenv("GITHUB_WORKFLOW_REF") != workflow:
        return []
    url = "https://api.alethical.com/record-updates/health"
    for delay in (0, 20, 20):
        if delay:
            time.sleep(delay)
        try:
            response = httpx.get(url, timeout=5, follow_redirects=False)
            if response.status_code == 200:
                sample = response.json()
                if isinstance(sample, dict) and sample.get("ok") is True:
                    return []
        except (httpx.HTTPError, ValueError):
            pass
    return [
        {
            "name": "record-monitor-unavailable",
            "status": "failed",
            "overdue": False,
            "running": False,
            "source": url,
        }
    ]


def workflow_problems() -> list[dict]:
    return [
        {
            "name": f"workflow-{stage}",
            "status": "failed",
            "overdue": False,
            "running": False,
            "source": f"https://github.com/{REPO}/actions/workflows/source-record-refresh.yml",
        }
        for stage in ("plan", "collect")
        if os.getenv(f"SOURCE_REFRESH_{stage.upper()}_RESULT")
        in ("failure", "cancelled")
    ]


def public_detail(result: dict) -> str | None:
    """Describe known findings without forwarding source bodies or error strings."""
    source, status = result.get("source", ""), result.get("status")
    if source == "election-results" and status == "failed":
        return (
            "Official election returns could not be checked, or changed in a way "
            "that needs review; the published returns stay in place."
        )
    calendar_url = {
        "candidate-regular-calendar": CALENDAR_URL,
        "candidate-special-calendar": SPECIAL_CALENDAR_URL,
    }.get(source)
    if calendar_url and status in {"unavailable", "review_required"}:
        link = f"[Secretary of State calendar]({calendar_url})"
        if status == "unavailable":
            return f"The election calendar could not be checked. {link}."
        dates = set()
        for item in (result.get("evidence") or {}).get("review_elections", []):
            raw = item.get("date") if isinstance(item, dict) else None
            try:
                day = date.fromisoformat(raw)
            except (TypeError, ValueError):
                continue
            dates.add(day)
        dates_text = ", ".join(
            f"{day:%B} {day.day}, {day.year}" for day in sorted(dates)
        )
        return f"Review candidate lookup coverage for the state Legislature election dates {dates_text or 'listed'}. {link}."
    if status == "unavailable":
        return (
            "The official source could not be checked; retrying keeps the held records."
        )
    if status != "review_required":
        return None
    if source == "campaign-publication":
        return (
            "No matched public filing and figures confirmed since 8 a.m. Central. "
            "Check the Board and the release check separately."
        )
    if source == "expected-campaign-release":
        return (
            "No verified copy of the expected campaign report release is in our "
            "current records. Check the Board's public files and our latest accepted copy."
        )
    if source == "expected-campaign-totals":
        return (
            "A filed report is in our current copy, but no matching totals for its "
            "period were confirmed since the release. Check the Board and the totals import."
        )
    if source == "campaign-calendar":
        return (
            "Check the next campaign calendar before relying on future release alerts."
        )
    if source == "campaign-totals-catch-up":
        return (
            "The Board's summary has covered a later period than our published "
            "totals for longer than the catch-up budget; the automatic totals "
            "refresh has not caught up."
        )
    if source in ("district-map-house", "district-map-senate"):
        return "The official map could not be matched to the reviewed source. Review district data before importing."
    if source == "candidate-ballot":
        return "Review the official ballot mapping for the scheduled election."
    if source == "zip-state-reference":
        return "Review the next HUD ZIP workbook; its availability has not been established."
    return "Official source changes need review before publication."


def _years(values) -> str:
    return ", ".join(
        str(year) for year in values if type(year) is int and 2000 <= year <= 2199
    )


def _is_vote_review_stage(stage, status):
    name = stage.get("stage")
    if name not in ("roll call review", "bill sweep", "bill discovery"):
        return False
    return stage.get("status") == "review_required" or (
        "status" not in stage
        and (name == "roll call review" or status == "review_required")
    )


def _roll_calls(finding):
    calls = {}
    items = finding.get("rejected_roll_calls")
    for item in items if isinstance(items, list) else []:
        if isinstance(item, dict) and (identity := roll_call_identity(item)):
            check = item.get("check")
            if isinstance(check, str) and _CHECK.fullmatch(check):
                calls[identity] = check
    return calls


def _review_overflow(finding):
    value = finding.get("roll_call_review_overflow")
    return (
        value
        if isinstance(value, str) and re.fullmatch("[a-f0-9]{16}", value)
        else None
    )


def _roll_call_lines(calls, *, overflow=False):
    if not calls and not overflow:
        return []
    count = len(calls)
    if overflow:
        title = (
            f"At least {count} roll calls need review"
            if count
            else "Roll calls need review"
        )
    else:
        title = (
            "1 roll call needs review"
            if count == 1
            else f"{count} roll calls need review"
        )
    lines = [f"  - {title}."]
    lines.extend(f"    - {check}" for check in sorted(calls.values())[:12])
    return lines


def finding_lines(finding: dict, *, status=None, include_roll_calls=True) -> list[str]:
    """Code-owned facts from a structured finding, checked before they are printed."""
    lines = []
    bill_review = False
    status = status or finding.get("status")
    calls = _roll_calls(finding)
    typed = "rejected_roll_calls" in finding
    for stage in finding.get("stages", [])[:8]:
        name = str(stage.get("stage", ""))
        if not _CHECK.fullmatch(name):
            continue
        checks = [c for c in stage.get("failed_checks", []) if _CHECK.fullmatch(str(c))]
        committees = [
            c
            for c in stage.get("affected_committees", [])
            if _REGISTRATION.fullmatch(str(c))
        ]
        if _is_vote_review_stage(stage, status):
            if typed:
                continue  # The specific roll calls are listed once below.
            bill_review = name in ("bill sweep", "bill discovery")
            line = "  - Roll calls need review"
        else:
            line = f"  - Stage **{name}** did not finish"
        if checks:
            line += ": " + ", ".join(f"`{c}`" for c in checks[:6])
        if committees:
            line += "; committees " + ", ".join(committees[:10])
        if years := _years(stage.get("affected_years", [])):
            line += f"; years {years}"
        lines.append(line + ".")
    if finding.get("board_ahead_count"):
        lines.append(
            f"  - The Board is ahead of our totals for {int(finding['board_ahead_count'])} "
            "committee-year(s); a totals refresh is requested at most every 6 hours."
        )
    # The votes job's counts. A roll call the official record lists but no vote
    # page matches leaves its bill showing no vote, so the count says so.
    missing = finding.get("missing")
    unmatched = missing.get("no_source_match") if isinstance(missing, dict) else None
    if type(unmatched) is int and unmatched > 0:
        lines.append(
            f"  - {unmatched} official roll call(s) matched no House vote page or "
            "Senate journal. Those roll calls remain unrecorded."
        )
    corrections = finding.get("corrections")
    rejected = corrections.get("rejected") if isinstance(corrections, dict) else None
    if typed:
        unidentified = finding.get("bills_with_unidentified_roll_calls") or []
        if unidentified:
            checks = sorted(
                {
                    item["check"]
                    for item in unidentified
                    if isinstance(item, dict)
                    and _CHECK.fullmatch(str(item.get("check", "")))
                }
            )
            lines.append(
                "  - Some bills have disputed votes without a recorded roll-call identity."
            )
            lines.extend(f"    - {check}" for check in checks[:12])
        if include_roll_calls:
            lines.extend(
                _roll_call_lines(calls, overflow=bool(_review_overflow(finding)))
            )
    elif type(rejected) is int and rejected > 0 and bill_review:
        unit = "bill has" if rejected == 1 else "bills have"
        lines.append(
            f"  - {rejected} {unit} disputed votes. Saved votes stay unchanged until checked."
        )
    elif type(rejected) is int and rejected > 0:
        lines.append(
            f"  - {rejected} saved roll call(s) no longer match the official record "
            "and were kept unchanged until a person checks them."
        )
    service_end = finding.get("needs_review")
    if isinstance(service_end, dict):
        check_failed = service_end.get("service_end_failed")
        if type(check_failed) is int and check_failed == 1:
            lines.append("  - The service-end check could not finish.")
        for key, label in (
            (
                "service_end_fetch_errors",
                "could not be checked because a Library record was unreadable",
            ),
            (
                "service_end_no_single_match",
                "had no unique ending term, which can include a continuing Senate term",
            ),
            ("service_end_no_exact_end", "had no exact end date in the Library record"),
        ):
            count = service_end.get(key)
            if type(count) is int and count > 0:
                lines.append(f"  - Service periods that {label}: {count}.")
    return lines


def problem_keys(problems: list[dict]) -> list[str]:
    """Use the same key for one disputed roll call, regardless of which job saw it."""
    keys = set()
    for row in problems:
        finding = row.get("finding") or {}
        calls = _roll_calls(finding)
        overflow = _review_overflow(finding)
        keys.update(
            "roll-call-review:" + hashlib.sha256(identity.encode()).hexdigest()[:16]
            for identity in calls
        )
        if overflow:
            keys.add(f"roll-call-review:more:{overflow}")
        other_stages = [
            stage
            for stage in finding.get("stages", [])
            if not _is_vote_review_stage(stage, row["status"])
        ]
        missing = finding.get("missing") or {}
        missing_checks = [
            key
            for key in ("no_source_match", "ambiguous_or_missing_names")
            if missing.get(key)
        ]
        has_review = bool(calls or overflow)
        if (
            has_review
            and row["status"] == "review_required"
            and not row["overdue"]
            and not (
                other_stages
                or missing_checks
                or finding.get("results")
                or finding.get("bills_with_unidentified_roll_calls")
            )
        ):
            continue
        reasons = sorted(
            str(r.get("finding_key") or r.get("source") or "")
            for r in finding.get("results", [])
        )
        if has_review:
            # Separate genuine collection failures and other missing roll calls
            # from the review keys, so a new failure still gets announced.
            reasons.extend(
                sorted(json.dumps(stage, sort_keys=True) for stage in other_stages)
            )
            reasons.extend(missing_checks)
        else:
            reasons.append(str(finding.get("finding_key") or ""))
        reason = hashlib.sha256("|".join(reasons).encode()).hexdigest()[:12]
        keys.add(f"{row['name']}:{row['status']}:{reason}")
    return sorted(keys)


def recent_mentions(body: str | None, now: datetime) -> dict[str, str]:
    """Problem keys the owner was told about within the last week, with when."""
    try:
        saved = json.loads(body.split(MENTIONED_MARKER, 1)[1].split(" -->", 1)[0])
    except (AttributeError, ValueError, IndexError):
        return {}
    if not isinstance(saved, dict):
        return {}
    kept = {}
    for key, when in saved.items():
        try:
            if now - datetime.fromisoformat(when) < timedelta(days=7):
                kept[str(key)] = when
        except (TypeError, ValueError):
            continue
    return kept


def to_announce(
    added: list[str], mentioned: dict[str, str], now: datetime
) -> list[str]:
    """New problems worth a mention: not a workflow step, not announced in 24 hours."""
    return [
        key
        for key in added
        if not key.startswith(UNANNOUNCED)
        and not (
            key in mentioned
            and now - datetime.fromisoformat(mentioned[key]) < MENTION_QUIET
        )
    ]


def deferred_problems(body: str | None) -> list[str]:
    """Problems a quiet period held back on an earlier run."""
    try:
        saved = json.loads(body.split(DEFERRED_MARKER, 1)[1].split(" -->", 1)[0])
    except (AttributeError, ValueError, IndexError):
        return []
    return [str(key) for key in saved] if isinstance(saved, list) else []


def new_problems(body: str | None, keys: list[str]) -> list[str]:
    """Keys absent from the issue's last body; all of them when the issue is new."""
    previous: list[str] = []
    if body and PROBLEMS_MARKER in body:
        try:
            previous = json.loads(body.split(PROBLEMS_MARKER, 1)[1].split(" -->", 1)[0])
        except (ValueError, IndexError):
            previous = []
    return [key for key in keys if key not in set(previous)]


def packet(report: list[dict]) -> tuple[str, str, bool]:
    problems = [
        row
        for row in report
        if row["status"] in ("failed", "review_required", "interrupted")
        or (row["overdue"] and not row["running"])
    ]
    stable = []
    review_checks = {}
    review_overflow = set()
    lines = [
        "Net: These public-record updates need attention; previously accepted records remain available.",
        "",
        "Automatic retries continue for failed collections. Review findings do not replace approved data.",
        "",
    ]
    for row in sorted(problems, key=lambda item: item["name"]):
        finding = row.get("finding") or {}
        keys = sorted(
            str(item.get("finding_key", "")) for item in finding.get("results", [])
        )
        if "unreviewed_session_codes" in finding:
            keys += sorted(finding["unreviewed_session_codes"])
        # Full audit hashes include collection times. The prepared bundle supplies
        # a semantic key; its bytes and private object location remain private.
        keys += [
            finding.get(key)
            for key in ("finding_key", "release_id", "filings_snapshot_id")
        ]
        stable.append((row["name"], row["status"], row["overdue"], keys))
        lines.append(
            f"- **{row['name']}**: last result {row['status'] or 'not yet completed'}; last success or review: {row.get('last_checked_at') or 'none'}. [Official source]({row['source']})."
        )
        for result in finding.get("results", []):
            if detail := public_detail(result):
                lines.append(f"  - {detail}")
        for identity, check in _roll_calls(finding).items():
            review_checks.setdefault(identity, check)
        if overflow := _review_overflow(finding):
            review_overflow.add(overflow)
        lines.extend(
            finding_lines(finding, status=row["status"], include_roll_calls=False)
        )
        if (
            row["name"] == "campaign-discovery"
            and type(read := finding.get("lists_read")) is int
        ):
            from alethical.pipeline.campaign_finance_refresh import LIST_ACTIONS

            if 0 <= read < len(LIST_ACTIONS):
                lines.append(
                    f"  - Read {read} of {len(LIST_ACTIONS)} Board lists. Coverage is incomplete. "
                    "This does not mean no reports were filed. Daily downloads run separately."
                )
        if row["name"] == "campaign-discovery" and isinstance(
            unread := finding.get("unread_lists"), dict
        ):
            from alethical.pipeline.campaign_finance_refresh import LIST_ACTIONS

            missing = [name for name in LIST_ACTIONS if name in unread]
            if missing:
                lines.append(
                    "  - Could not read these Board lists at the last reported check: "
                    + ", ".join(missing)
                    + ". This does not mean no reports were filed."
                )
        if row["name"] in ("notices", "notice-amendments"):
            held, listed = finding.get("notices_held"), finding.get("notices_listed")
            if (
                type(held) is int
                and type(listed) is int
                and held == listed
                and listed > 0
            ):
                lines.append(
                    f"  - {held} of {listed} listed notices held. Separate checks still need attention."
                )
            unread_count = finding.get("notices_needing_reading")
            if type(unread_count) is int and unread_count > 0:
                lines.append(
                    f"  - Notices with unread fields kept out of view: {unread_count}."
                )
        if row["name"] == "record-monitor-unavailable":
            lines.append(
                "  - Check the hosted API and recent collection starts. The independent "
                "monitor could not confirm that the shared updater is working."
            )
        if row["name"] == "donor-proof-preparation":
            if (
                row["status"] == "review_required"
                and finding.get("approved") is False
                and finding.get("object_key")
                and finding.get("audit_hash")
            ):
                lines.append(
                    "  - A private donor-evidence bundle is ready for review; it has not been approved or published."
                )
            else:
                lines.append(
                    "  - No new private bundle confirmed. Earlier evidence stays private."
                )
        if finding.get("unreviewed_session_codes"):
            lines.append(
                "  - New official session codes: "
                + ", ".join(
                    sorted(
                        code
                        for code in finding["unreviewed_session_codes"]
                        if re.fullmatch(r"[0-9]{7,8}", code)
                    )
                )
            )
        for key, label in (
            ("missing_notice_window_years", "Notice filing windows need review for"),
            (
                "ballot_source_years_needing_review",
                "Notice ballot sources need review for",
            ),
        ):
            years = sorted(
                year
                for year in finding.get(key, [])
                if type(year) is int and 2000 <= year <= 2199
            )
            if years:
                lines.append(f"  - {label}: {', '.join(map(str, years))}.")
    if review_checks or review_overflow:
        # These findings belong to several checks, never to the last job.
        lines.extend(["", "## Roll calls", ""])
        lines.extend(
            line.removeprefix("  ")
            for line in _roll_call_lines(review_checks, overflow=bool(review_overflow))
        )
        stable.append(
            ("roll-call-review", sorted(review_checks.items()), sorted(review_overflow))
        )
    fingerprint = hashlib.sha256(
        json.dumps(stable, sort_keys=True).encode()
    ).hexdigest()
    if not problems:
        lines = [
            "Net: No public-record update currently needs attention; some checks may still be running."
        ]
    lines += [
        "",
        f"{PROBLEMS_MARKER}{json.dumps(problem_keys(problems))} -->",
        f"{MARKER}{fingerprint} -->",
    ]
    return "\n".join(lines), fingerprint, bool(problems)


def problem_keys_in(body: str) -> list[str]:
    """The keys a body written by ``packet`` carries."""
    return json.loads(body.split(PROBLEMS_MARKER, 1)[1].split(" -->", 1)[0])


def gh(*arguments):
    return subprocess.check_output(["gh", *arguments], text=True)


def main():
    engine = None
    try:
        try:
            engine = create_engine(
                database_url_for_target("production"),
                connect_args=NO_PREPARED_STATEMENTS,
            )
            with Session(engine) as db:
                rows = health(db)
        except Exception:
            # Database URLs and upstream bodies can appear inside exceptions.
            # Never send them to a public issue or hide the missing health read.
            rows = [
                {
                    "name": "source-health-unavailable",
                    "status": "failed",
                    "overdue": False,
                    "running": False,
                    "source": f"https://github.com/{REPO}/actions/workflows/source-record-refresh.yml",
                }
            ]
        body, fingerprint, open_needed = packet(
            rows + workflow_problems() + monitor_problems()
        )
        # Exact marker proves ownership; a matching title alone is not permission
        # to edit an unrelated person's issue.
        issues = json.loads(
            gh(
                "issue",
                "list",
                "--repo",
                REPO,
                "--state",
                "all",
                "--search",
                f'"{TITLE}" in:title',
                "--limit",
                "100",
                "--json",
                "number,body,state",
            )
        )
        ours = next((issue for issue in issues if MARKER in issue["body"]), None)
        now = datetime.now(UTC)
        previous = ours["body"] if ours else None
        # An unchanged issue still needs this run when a held-back problem's quiet
        # day has ended; otherwise the announcement would wait for an unrelated change.
        deferred_due = bool(
            previous
            and to_announce(
                deferred_problems(previous), recent_mentions(previous, now), now
            )
        )
        if (
            ours
            and f"{MARKER}{fingerprint} -->" in ours["body"]
            and (ours["state"] == "OPEN") == open_needed
            and not deferred_due
        ):
            return 0
        if not ours and not open_needed:
            return 0
        mentioned = recent_mentions(previous, now)
        current = problem_keys_in(body) if open_needed else []
        # New since the last body, plus anything the quiet period held back that is
        # still open: a real recurrence inside the 24 hours is announced once they end.
        candidates = sorted(
            set(new_problems(previous, current))
            | (set(deferred_problems(previous)) & set(current))
        )
        added = to_announce(candidates, mentioned, now)
        held = [
            key
            for key in candidates
            if key not in added and not key.startswith(UNANNOUNCED)
        ]
        mentioned.update({key: now.isoformat() for key in added})
        body += f"\n{MENTIONED_MARKER}{json.dumps(mentioned, sort_keys=True)} -->"
        body += f"\n{DEFERRED_MARKER}{json.dumps(held)} -->"
        with tempfile.TemporaryDirectory() as directory:
            file = Path(directory) / "health.md"
            file.write_text(body)
            if ours:
                gh(
                    "issue",
                    "edit",
                    str(ours["number"]),
                    "--repo",
                    REPO,
                    "--body-file",
                    str(file),
                )
                if (ours["state"] == "OPEN") != open_needed:
                    gh(
                        "issue",
                        "reopen" if open_needed else "close",
                        str(ours["number"]),
                        "--repo",
                        REPO,
                    )
            else:
                url = gh(
                    "issue",
                    "create",
                    "--repo",
                    REPO,
                    "--title",
                    TITLE,
                    "--body-file",
                    str(file),
                ).strip()
                ours = {"number": url.rsplit("/", 1)[-1]}
            if added:
                # A mention is what reaches a person; the body edit above does not.
                names = sorted({key.split(":", 1)[0] for key in added})
                note = Path(directory) / "new.md"
                note.write_text(
                    f"@{OWNER} New since the last update: "
                    + ", ".join(f"**{name}**" for name in names)
                    + ". The issue body above says what each needs; nothing was "
                    "published or approved by this notice."
                )
                gh(
                    "issue",
                    "comment",
                    str(ours["number"]),
                    "--repo",
                    REPO,
                    "--body-file",
                    str(note),
                )
        return 0
    finally:
        if engine is not None:
            engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
