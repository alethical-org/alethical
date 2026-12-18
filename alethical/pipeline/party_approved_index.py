"""Immutable, replay-safe editions and current filing selection for Schedule B2B."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime
from hashlib import sha256
import json
from urllib.parse import urlencode
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert

from alethical.db import models as m
from alethical.db.approved_spending import (
    ApprovedCatalogue,
    ApprovedReport,
    ApprovedRow,
)
from alethical.pipeline.campaign_finance_report_documents import (
    document_form,
    document_url,
)
from alethical.pipeline.party_approved_spending import Parsed, UnreadableSchedule


@dataclass(frozen=True)
class Edition:
    payer: str
    year: int
    report_type: str
    special: bool
    amendment: int | None
    cutoff: date | None

    def form(self):
        if self.amendment is None:
            raise UnreadableSchedule(
                "The Board has not identified an effective amendment"
            )
        return dict(
            registration_number=self.payer,
            filing_year=self.year,
            kind=m.CampaignFinanceFilerKind.party_unit,
            report_type=self.report_type,
            special_election=self.special,
            amendment_index=self.amendment,
        )

    def source(self):
        return document_url() + "&" + urlencode(document_form(**self.form()))


RECHECK_PREFIX = "party-approved-recheck:"


def open_rechecks(db):
    """Private review records for retained filings only, including historical ones."""
    state = m.CampaignFinanceRefreshState
    return list(
        db.execute(
            select(ApprovedReport, state.value)
            .join(state, state.key == RECHECK_PREFIX + ApprovedReport.id)
            .where(state.value.contains({"open": True}))
            .order_by(ApprovedReport.indexed_at, ApprovedReport.id)
        )
    )


def recheck_message(report, item):
    failure = (
        item.get("published_rejection")
        or item.get("replacement_rejection")
        or item["failure"]
    )
    return (
        f"{report.payer}/{report.year} {report.report_type}/{report.amendment} "
        f"retained filing {report.id}: {failure['status']} ({failure['reason']}). "
        "Compare the original and recheck this edition, including history if superseded."
    )


def record_recheck(
    db,
    report,
    *,
    batch,
    checked_at,
    reason=None,
    digest=None,
    accepted=None,
    older_revision=None,
):
    """Save the evidence alongside publication. Never remove a report on a failed read."""
    from alethical.api.services import finance_tracking_approved

    finance_tracking_approved.lock(db)
    key = RECHECK_PREFIX + report.id
    row = db.get(m.CampaignFinanceRefreshState, key, populate_existing=True)
    prior = row.value if row else {}
    if prior.get("checked_at", "") > checked_at.isoformat():
        return
    attempt = {
        "checked_at": checked_at.isoformat(),
        "batch": str(batch),
        "digest": digest,
    }
    value = {**prior, **attempt, "open": not accepted, "accepted": accepted}
    if not accepted:
        if older_revision:
            status = "older_revision_returned"
        elif digest is None:
            status = "source_unavailable"
        elif digest == report.doc_hash:
            status = "published_bytes_rejected"
        else:
            status = "different_bytes_rejected"
        failure = {**attempt, "status": status, "reason": reason}
        value["failure"] = failure
        # Keep both kinds of document evidence through an outage. Never carry
        # a resolved rejection into a new incident on the same edition.
        if not prior.get("open"):
            value.pop("published_rejection", None)
            value.pop("replacement_rejection", None)
        if status == "published_bytes_rejected":
            value["published_rejection"] = failure
        elif status == "different_bytes_rejected":
            value["replacement_rejection"] = failure
    if row is None:
        db.add(m.CampaignFinanceRefreshState(key=key, value=value))
    else:
        row.value = value
        row.updated_at = datetime.now(UTC)
    if not accepted:
        return recheck_message(report, value)


def catalogue(db, *, year=None, payer=None, period=None):
    """Every distinct effective party report the current Board catalogue says was filed."""
    f, r, current = (
        m.CampaignFinanceFiler,
        m.CampaignFinanceFilingReport,
        m.CampaignFinanceFilingCurrentSnapshot,
    )
    where = [
        r.snapshot_id
        == select(current.snapshot_id).where(current.id).scalar_subquery(),
        f.snapshot_id == r.snapshot_id,
        f.registration_number == r.registration_number,
        f.kind == m.CampaignFinanceFilerKind.party_unit,
    ]
    if year is not None:
        where.append(r.filing_year == year)
    if payer:
        where.append(r.registration_number == payer)
    if period:
        where.append(r.report_type == period)
    return (
        select(
            r.registration_number.label("payer"),
            r.filing_year.label("year"),
            r.report_type.label("report_type"),
            r.special_election.label("special"),
            func.max(r.effective_amendment_index).label("amendment"),
            r.cut_off_date.label("cutoff"),
        )
        .where(*where)
        .group_by(
            r.registration_number,
            r.filing_year,
            r.report_type,
            r.special_election,
            r.cut_off_date,
        )
    )


def file_id(edition, source):
    # The viewer can reprint the same form with a new footer date. Keep the
    # original byte hash as provenance, and version changed facts and locations.
    facts = asdict(source)
    del facts["digest"]
    key = [asdict(edition), facts]
    return sha256(json.dumps(key, sort_keys=True, default=str).encode()).hexdigest()


def publish(db, edition: Edition, source: Parsed, batch_id: UUID):
    """Append one complete edition atomically. Concurrent replays yield one set of rows."""
    if (
        source.payer != edition.payer
        or source.end.year != edition.year
        or (edition.cutoff and source.end != edition.cutoff)
        or edition.amendment is None
        or (
            source.printed_amendment is not None
            and source.printed_amendment != bool(edition.amendment)
        )
    ):
        raise UnreadableSchedule(
            "Original report differs from the catalogue's filer, amendment or coverage"
        )
    from alethical.api.services import finance_tracking_approved

    finance_tracking_approved.lock(db)
    identifier = file_id(edition, source)
    extras = source.non_itemized or (None, None, None)
    created = db.scalar(
        insert(ApprovedReport)
        .values(
            id=identifier,
            doc_hash=source.digest,
            batch_id=batch_id,
            payer=source.payer,
            payer_name=source.payer_name,
            year=edition.year,
            report_type=edition.report_type,
            special=edition.special,
            amendment=edition.amendment,
            period_start=source.start,
            period_end=source.end,
            has_schedule=source.schedule,
            support_state=source.support_state,
            support_rows=source.support_rows,
            source_url=edition.source(),
            non_itemized_paid=extras[0],
            non_itemized_unpaid=extras[1],
            non_itemized_total=extras[2],
        )
        .on_conflict_do_nothing(index_elements=[ApprovedReport.id])
        .returning(ApprovedReport.id)
    )
    if created and source.rows:
        db.execute(
            insert(ApprovedRow),
            [
                {
                    "filing": identifier,
                    "ordinal": i,
                    "candidate": r.candidate,
                    "candidate_name": r.candidate_name,
                    "vendor": r.vendor,
                    "reported_date": r.date,
                    "purpose": r.purpose,
                    "paid": r.paid,
                    "unpaid": r.unpaid,
                    "total": r.total,
                    "page": r.page,
                    "line": r.line,
                }
                for i, r in enumerate(source.rows, 1)
            ],
        )
    if created:
        finance_tracking_approved.published(db, db.get_one(ApprovedReport, identifier))
    return identifier, bool(created)


def record_catalogue(
    db,
    *,
    payer: str,
    year: int,
    checked_at: datetime,
    editions: list[Edition],
    batch: UUID,
):
    from alethical.api.services import finance_tracking_approved

    finance_tracking_approved.lock(db)
    previous_ids, _ = finance_tracking_approved._reports(db, payer, year)
    serialized = [
        {
            "period": e.report_type,
            "special": e.special,
            "amendment": e.amendment,
            "cutoff": e.cutoff.isoformat() if e.cutoff else None,
        }
        for e in editions
    ]
    checkpoint = insert(ApprovedCatalogue).values(
        batch_id=batch,
        payer=payer,
        year=year,
        checked_at=checked_at,
        editions=serialized,
    )
    # A resumed batch may see another amendment. Keep the newer successful
    # register even if the corresponding PDF cannot yet be read.
    db.execute(
        checkpoint.on_conflict_do_update(
            index_elements=[
                ApprovedCatalogue.batch_id,
                ApprovedCatalogue.payer,
                ApprovedCatalogue.year,
            ],
            set_={
                "checked_at": checkpoint.excluded.checked_at,
                "editions": checkpoint.excluded.editions,
            },
            where=ApprovedCatalogue.checked_at < checkpoint.excluded.checked_at,
        )
    )
    finance_tracking_approved.catalogue_changed(
        db, payer, year, checked_at, previous_ids, batch
    )


def effective_catalogue(
    db, *, year, payer, excluding_batch=None, selected_batches=None
):
    """Use the newer successful Board catalogue for each payer and year."""
    base = [Edition(*r) for r in db.execute(catalogue(db, year=year, payer=payer))]
    c = ApprovedCatalogue
    checks = (
        select(c)
        .distinct(c.payer, c.year)
        .order_by(c.payer, c.year, c.checked_at.desc(), c.batch_id.desc())
    )
    if year is not None:
        checks = checks.where(c.year == year)
    if payer:
        checks = checks.where(c.payer == payer)
    if excluding_batch is not None:
        checks = checks.where(c.batch_id != excluding_batch)
    current = db.scalars(checks).all()
    if not current:
        return base
    filer, snapshot, pointer = (
        m.CampaignFinanceFiler,
        m.CampaignFinanceFilingSnapshot,
        m.CampaignFinanceFilingCurrentSnapshot,
    )
    stamps = dict(
        db.execute(
            select(
                filer.registration_number,
                func.coalesce(filer.captured_at, snapshot.fetch_completed_at),
            ).where(
                filer.registration_number.in_([c.payer for c in current]),
                filer.snapshot_id == snapshot.id,
                snapshot.id == pointer.snapshot_id,
                pointer.id,
            )
        ).all()
    )
    newer = {
        (c.payer, c.year): c
        for c in current
        if not stamps.get(c.payer) or c.checked_at >= stamps[c.payer]
    }
    if selected_batches is not None:
        selected_batches.update({row.payer: row.batch_id for row in newer.values()})
    return [e for e in base if (e.payer, e.year) not in newer] + [
        Edition(
            c.payer,
            c.year,
            e["period"],
            e["special"],
            e["amendment"],
            date.fromisoformat(e["cutoff"]) if e["cutoff"] else None,
        )
        for c in newer.values()
        for e in c.editions
    ]
