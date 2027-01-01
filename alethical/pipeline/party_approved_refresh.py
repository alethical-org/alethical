"""Bounded party Schedule B2B reads inside the existing campaign collection lease."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from datetime import datetime
from types import SimpleNamespace
from uuid import uuid4
from zoneinfo import ZoneInfo

from sqlalchemy import func, select, tuple_

from alethical.db import models as m
from alethical.db.approved_spending import ApprovedReport, ApprovedRow
from alethical.pipeline.campaign_finance_filings import http_session
from alethical.pipeline.campaign_finance_recheck_batches import (
    BatchBudgetExhausted,
    BudgetSession,
    elapsed_budget,
)
from alethical.pipeline.campaign_finance_refresh import state_get, state_set
from alethical.pipeline.party_approved_index import (
    Edition,
    effective_catalogue,
    open_rechecks,
    recheck_message,
)
from alethical.pipeline.request_limits import DatabaseRequestLimiter, RateLimitedSession
from scripts.index_party_approved_spending import run as index_reports

STATE = "party_approved_refresh_progress"
MAX_COHORTS = 3
MAX_SECONDS = 90
MAX_REQUESTS = 12
MAX_BYTES = 8 * 1024 * 1024
MAX_PDFS_PER_COHORT = 2


class BoardReadBudget(BudgetSession):
    """Count decoded response bodies, including retries, and close oversized responses."""

    def __init__(self, session, deadline, requests, byte_limit):
        super().__init__(session, deadline, requests)
        self.headers = session.headers
        self.bytes_read = 0
        self.byte_limit = byte_limit

    def post(self, url, **kwargs):
        if self.bytes_read >= self.byte_limit:
            raise BatchBudgetExhausted("response body budget reached")
        # RateLimitedSession disallows uncounted redirects on Board form posts.
        with super().post(url, stream=True, **kwargs) as response:
            body = bytearray()
            if response.status_code == 200:
                for chunk in response.iter_content(16 * 1024):
                    self.bytes_read += len(chunk)
                    if self.bytes_read > self.byte_limit:
                        raise BatchBudgetExhausted("response body budget reached")
                    body.extend(chunk)
            return SimpleNamespace(
                status_code=response.status_code,
                headers=response.headers,
                content=bytes(body),
            )


def eligible_cohorts(db, year):
    """A filed positive figure is a discovery lead only, never an indexed payment."""
    indexed = {
        tuple(row)
        for row in db.execute(
            select(ApprovedReport.payer, ApprovedReport.year).distinct()
        )
    }
    # Watch for a new calendar year's first reports from last year's indexed filers.
    indexed.update(
        {(payer, year) for payer, previous in indexed if previous == year - 1}
    )
    f, line, current = (
        m.CampaignFinanceFiling,
        m.CampaignFinanceFilingFigure,
        m.CampaignFinanceFilingCurrentSnapshot,
    )
    positive = {
        tuple(row)
        for row in db.execute(
            select(f.registration_number, f.filing_year)
            .distinct()
            .where(
                current.id,
                current.snapshot_id == f.snapshot_id,
                f.filer_kind == m.CampaignFinanceFilerKind.party_unit,
                line.filing_id == f.id,
                line.line_key == "approved_expenditures",
                line.amount > 0,
            )
        )
    }
    return indexed, positive


def cohort_order(indexed, positive, progress, year):
    """Reserve room for discovery/history while keeping current cohorts in rotation."""

    def order(cohort):
        payer, filing_year = cohort
        stamp = progress.get(f"{payer}/{filing_year}", {}).get("attempt", "")
        return stamp, -filing_year, payer

    current = {key for key in indexed if key[1] >= year - 1}
    others = sorted((positive | indexed) - current, key=order)
    recent = sorted(current, key=order)
    first = recent[:2] + others[:1]
    first.extend((recent[2:] + others[1:])[: MAX_COHORTS - len(first)])
    return sorted(first, key=order)


def missing_periods(db, payer, year, *, effective_only=False):
    stored = set(
        db.execute(
            select(
                ApprovedReport.report_type,
                ApprovedReport.special,
                ApprovedReport.amendment,
                ApprovedReport.period_end,
            ).where(ApprovedReport.payer == payer, ApprovedReport.year == year)
        ).all()
    )
    return sorted(
        {
            e.report_type
            for e in effective_catalogue(db, year=year, payer=payer)
            if (not effective_only or e.amendment is not None)
            and (e.report_type, e.special, e.amendment, e.cutoff) not in stored
        }
    )


def refresh_pending_periods(db, progress, eligible_keys):
    """Remove an old pending finding only after checking the current editions."""
    pending = {}
    for key, item in progress.items():
        if (
            key in eligible_keys
            and item.get("failed") is False
            and item.get("outstanding")
            and item.get("attempt")
        ):
            payer, year = key.split("/")
            pending[(payer, int(year))] = item
    if not pending:
        return

    latest_publications = db.execute(
        select(
            ApprovedReport.payer,
            ApprovedReport.year,
            func.max(ApprovedReport.indexed_at),
        )
        .where(tuple_(ApprovedReport.payer, ApprovedReport.year).in_(pending))
        .group_by(ApprovedReport.payer, ApprovedReport.year)
    )
    changed = False
    for payer, year, indexed_at in latest_publications:
        item = pending[(payer, year)]
        if indexed_at <= datetime.fromisoformat(item["attempt"]):
            continue
        due = missing_periods(db, payer, year)
        outstanding = f"missing editions in periods {', '.join(due)}" if due else ""
        if outstanding != item["outstanding"]:
            progress[f"{payer}/{year}"] = {**item, "outstanding": outstanding}
            changed = True
    if changed:
        state_set(db, STATE, progress)


@dataclass
class PartyTurn:
    eligible: int = 0
    attempts: list[str] = field(default_factory=list)
    failures: list[str] = field(default_factory=list)
    limited: str = ""
    published: int = 0
    rows: int = 0
    requests: int = 0
    bytes_read: int = 0
    missing: list[str] = field(default_factory=list)

    def status(self):
        if self.failures:
            return "failed"
        if self.missing or self.limited:
            return "pending"
        if self.published:
            return "published"
        return "unchanged" if self.eligible else "skipped"

    def counts(self):
        return {
            "eligible payer-years": self.eligible,
            "attempted payer-years": len(self.attempts),
            "editions indexed": self.published,
            "itemized rows indexed": self.rows,
            "source requests": self.requests,
            "response body bytes": self.bytes_read,
        }

    def details(self):
        return list(
            dict.fromkeys(
                [
                    *self.attempts,
                    *self.missing,
                    *self.failures,
                    *([self.limited] if self.limited else []),
                ]
            )
        )


def refresh_party_approved(db, *, lease, now=None):
    now = now or datetime.now(ZoneInfo("America/Chicago"))
    today = now.astimezone(ZoneInfo("America/Chicago")).date()
    year = today.year
    result = PartyTurn()
    # Renew before entering a stage much shorter than the campaign lease. This
    # also prevents any progress writes by a collector that already lost it.
    if refusal := lease.refusal():
        result.failures.append(refusal)
        return result
    with http_session() as session:
        limiter = DatabaseRequestLimiter(db.get_bind())
        meter = BoardReadBudget(
            session,
            time.monotonic() + MAX_SECONDS,
            MAX_REQUESTS,
            MAX_BYTES,
        )
        http = RateLimitedSession(meter, limiter)
        progress = {}
        eligible_keys = set()
        key = None
        batch = None
        batches = []
        payers = set()
        try:
            with elapsed_budget(MAX_SECONDS):
                indexed, positive = eligible_cohorts(db, year)
                result.eligible = len(indexed | positive)
                eligible_keys = {f"{p}/{y}" for p, y in indexed | positive}
                progress = state_get(db, STATE) or {}
                retries = {
                    Edition(
                        r.payer,
                        r.year,
                        r.report_type,
                        r.special,
                        r.amendment,
                        r.period_end,
                    ): (r.id, item["checked_at"])
                    for r, item in open_rechecks(db)
                }
                queue = cohort_order(indexed, positive, progress, year)
                for payer, filing_year in queue:
                    if meter.requests >= MAX_REQUESTS or meter.bytes_read >= MAX_BYTES:
                        result.limited = (
                            "Remaining payer-years wait for the next campaign turn"
                        )
                        break
                    key = f"{payer}/{filing_year}"
                    previous = progress.get(key, {})
                    missing = missing_periods(
                        db, payer, filing_year, effective_only=True
                    )
                    # An unfiled period stays visible but cannot use a download turn.
                    # After an error or a limit, rotate through missing report types.
                    # Each check still reads the complete current Board catalogue.
                    period = None
                    if missing:
                        # One permanently missing period must not starve
                        # a flagged current edition in another period.
                        if retries:
                            missing = sorted(
                                set(missing)
                                | {
                                    e.report_type
                                    for e in effective_catalogue(
                                        db, year=filing_year, payer=payer
                                    )
                                    if e in retries
                                }
                            )
                        last = previous.get("period") or ""
                        period = next((p for p in missing if p > last), missing[0])
                    attempt = {
                        "attempt": now.isoformat(),
                        "period": period,
                        "outstanding": "check interrupted before reaching the end",
                        "failed": True,
                    }
                    progress = {**progress, key: attempt}
                    state_set(db, STATE, progress)
                    batch = uuid4()
                    batches.append(batch)
                    payers.add(payer)
                    result.attempts.append(f"{key} batch {batch}")
                    read = index_reports(
                        db,
                        year=filing_year,
                        payers=(payer,),
                        period=period,
                        apply=True,
                        batch=batch,
                        limit=MAX_PDFS_PER_COHORT,
                        read_http=http,
                        pending_after=today,
                        retries=retries,
                    )
                    pending = missing_periods(db, payer, filing_year)
                    outstanding = "; ".join(read["unavailable"])
                    if pending and not outstanding:
                        outstanding = (
                            f"missing editions in periods {', '.join(pending)}"
                        )
                    progress = {
                        **progress,
                        key: {
                            **attempt,
                            "outstanding": outstanding,
                            "failed": bool(read["unavailable"]),
                        },
                    }
                    state_set(db, STATE, progress)
                    batch = None
        except BatchBudgetExhausted as exc:
            db.rollback()
            result.limited = f"{exc}; unfinished work remains due"
            if batch is not None and key is not None:
                progress = {**progress, key: {**progress[key], "outstanding": str(exc)}}
                state_set(db, STATE, progress)
        finally:
            result.requests = meter.requests
            result.bytes_read = meter.bytes_read
    refresh_pending_periods(db, progress, eligible_keys)
    for report, item in open_rechecks(db):
        result.failures.append(recheck_message(report, item))
    for key, item in progress.items():
        if key in eligible_keys and item.get("outstanding"):
            message = f"{key}: {item['outstanding']}"
            result.missing.append(message)
            if item.get("failed"):
                result.failures.append(message)
    if batches:
        # Count actual commits even when a later edition in this turn was interrupted.
        result.published, result.rows = db.execute(
            select(
                func.count(ApprovedReport.id.distinct()),
                func.count(ApprovedRow.ordinal),
            )
            .select_from(ApprovedReport)
            .outerjoin(ApprovedRow, ApprovedReport.id == ApprovedRow.filing)
            .where(
                ApprovedReport.payer.in_(payers), ApprovedReport.batch_id.in_(batches)
            )
        ).one()
    return result
