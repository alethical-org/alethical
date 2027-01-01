"""Index Minnesota party Schedule B2B–CAN. With no --apply, plan DB work only.

A batch appends independently verified report editions and complete official
catalogue checks. Retrying a batch cannot duplicate a payment. Rollback removes
only that batch's additions. Raw filing versions remain at their official links.
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from collections import defaultdict
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from uuid import UUID, uuid4

from requests import RequestException
from sqlalchemy import column, create_engine, func, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Session

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from alethical.api.services.finance_tracking_approved import rollback_batch  # noqa: E402
from alethical.db.approved_spending import ApprovedCatalogue, ApprovedReport  # noqa: E402
from alethical.db import models as m  # noqa: E402
from alethical.db.session import database_url_for_target, NO_PREPARED_STATEMENTS  # noqa: E402
from alethical.pipeline.campaign_finance_filings import (
    fetch_catalogue,
    fetch_directory,
    http_session,
    segment_for_year,
)  # noqa: E402
from alethical.pipeline.campaign_finance_report_documents import (
    DocumentOutcome,
    fetch_document,
)  # noqa: E402
from alethical.pipeline.campaign_finance_report_document_store import DocumentLibrary  # noqa: E402
from alethical.pipeline.raw_file_store import raw_file_store_from_env  # noqa: E402
from alethical.pipeline.party_approved_index import (
    Edition,
    catalogue,
    publish,
    record_catalogue,
    record_recheck,
)  # noqa: E402
from alethical.pipeline.party_approved_spending import UnreadableSchedule, parse_pdf  # noqa: E402


def positive_summary_payers(db, year):
    """Read likely populated schedules first. Every remaining filer is still eligible."""
    f, figure, current = (
        m.CampaignFinanceFiling,
        m.CampaignFinanceFilingFigure,
        m.CampaignFinanceFilingCurrentSnapshot,
    )
    query = select(f.registration_number).where(
        current.id,
        f.snapshot_id == current.snapshot_id,
        f.filer_kind == m.CampaignFinanceFilerKind.party_unit,
        figure.filing_id == f.id,
        figure.line_key == "approved_expenditures",
        figure.amount != 0,
    )
    if year is not None:
        query = query.where(f.filing_year == year)
    return set(db.scalars(query))


def _previously_posted(db, edition, indexed):
    """A failed PDF fetch must not erase the earlier Board listing."""
    if any(
        row.payer == edition.payer
        and row.year == edition.year
        and row.report_type == edition.report_type
        and row.special == edition.special
        and row.amendment is not None
        for row in indexed
    ):
        return True
    stored = select(ApprovedReport.id).where(
        ApprovedReport.payer == edition.payer,
        ApprovedReport.year == edition.year,
        ApprovedReport.report_type == edition.report_type,
        ApprovedReport.special == edition.special,
    )
    items = func.jsonb_array_elements(ApprovedCatalogue.editions).table_valued(
        column("value", JSONB), joins_implicitly=True
    )
    listed = select(ApprovedCatalogue.batch_id).where(
        ApprovedCatalogue.payer == edition.payer,
        ApprovedCatalogue.year == edition.year,
        items.c.value["period"].astext == edition.report_type,
        items.c.value["special"].as_boolean() == edition.special,
        items.c.value["amendment"].astext.is_not(None),
    )
    return db.scalar(select(stored.exists() | listed.exists()))


def run(
    db,
    *,
    year=None,
    payers=(),
    period=None,
    apply=False,
    limit=None,
    batch=None,
    retained_first=False,
    history=False,
    recheck=False,
    retries=None,
    read_http=None,
    pending_after=None,
):
    batch = batch or uuid4()
    q = catalogue(db, year=year)
    if payers:
        q = q.where(m.CampaignFinanceFilingReport.registration_number.in_(payers))
    indexed = list(db.execute(q))
    by_filer = defaultdict(set)
    for e in indexed:
        by_filer[e.payer].add(e.year)
    if year and payers:
        for payer in payers:
            by_filer[payer].add(year)
    summary = {
        "batch": str(batch),
        "payers": len(by_filer),
        "catalogued_reports": len(indexed),
        "published": 0,
        "unchanged": 0,
        "rows": 0,
        "unavailable": [],
    }
    if not apply:
        return summary
    priority = positive_summary_payers(db, year)
    http = read_http or http_session()
    if not payers:
        # Also discover party units added to the official directory since the
        # shared filing snapshot. Retired units still in that snapshot stay in scope.
        try:
            _, directory, errors = fetch_directory(
                http, m.CampaignFinanceFilerKind.party_unit
            )
        except (ValueError, RequestException) as exc:
            directory, errors = (
                [],
                [f"Could not read party directory ({type(exc).__name__})"],
            )
        summary["unavailable"].extend(errors)
        years_to_read = (
            {year} if year else {e.year for e in indexed} | {datetime.now(UTC).year}
        )
        for filer in directory:
            years = {
                y
                for y in years_to_read
                if (not filer.registration_date or y >= filer.registration_date.year)
                and (not filer.termination_date or y <= filer.termination_date.year)
            }
            if years:
                by_filer[filer.registration_number].update(years)
        summary["payers"] = len(by_filer)
    store = raw_file_store_from_env() if retained_first else None
    now = datetime.now(UTC)
    attempts = 0
    with tempfile.TemporaryDirectory() as directory:
        library = (
            DocumentLibrary(db=db, store=store, directory=directory) if store else None
        )
        for payer, years in sorted(
            by_filer.items(), key=lambda p: (p[0] not in priority, p[0])
        ):
            for segment in sorted({segment_for_year(y) for y in years}, reverse=True):
                # The Alethical.AI catalogue may lag a newly posted amendment. Read the
                # actual party register once per segment before trusting a PDF version.
                checked_at = datetime.now(UTC)
                try:
                    _, source, errors = fetch_catalogue(
                        http, m.CampaignFinanceFilerKind.party_unit, payer, segment
                    )
                except (ValueError, RequestException) as exc:
                    source, errors = (
                        [],
                        [f"Could not read the Board catalogue ({type(exc).__name__})"],
                    )
                if errors:
                    summary["unavailable"].append(
                        f"{payer} catalogue: {'; '.join(errors)}"
                    )
                    continue
                for y in sorted(set(segment) & years, reverse=True):
                    entries = {
                        Edition(
                            r.registration_number,
                            r.filing_year,
                            r.report_type,
                            r.special_election,
                            r.effective_amendment_index,
                            r.cut_off_date,
                        ): r.amendment_indexes
                        for r in source
                        if r.filing_year == y
                    }
                    record_catalogue(
                        db,
                        payer=payer,
                        year=y,
                        checked_at=checked_at,
                        editions=sorted(entries, key=str),
                        batch=batch,
                    )
                    db.commit()
                    ordered = sorted(
                        entries,
                        key=lambda r: (
                            str(r.cutoff),
                            r.report_type,
                            r.amendment if r.amendment is not None else -1,
                        ),
                        reverse=True,
                    )
                    # Preserve room for missing reports before retrying failures,
                    # then rotate the oldest unsuccessful check first.
                    if retries:
                        ordered.sort(key=lambda e: retries.get(e, (None, ""))[1])
                    for e in ordered:
                        if period and e.report_type != period:
                            continue
                        if e.amendment is None:
                            # The automatic check keeps a future, unfiled period
                            # in the catalogue and pending queue. An early filing
                            # with a real edition still downloads immediately.
                            if (
                                pending_after is not None
                                and e.cutoff is not None
                                and e.cutoff.year == y
                                and e.cutoff > pending_after
                                and not _previously_posted(db, e, indexed)
                            ):
                                continue
                            summary["unavailable"].append(
                                f"{payer} {y} {e.report_type}: the Board lists no effective amendment"
                            )
                            continue
                        amendments = entries[e] if history else (e.amendment,)
                        for amendment in amendments:
                            edition = Edition(
                                e.payer,
                                e.year,
                                e.report_type,
                                e.special,
                                amendment,
                                e.cutoff,
                            )
                            already = db.scalar(
                                select(ApprovedReport)
                                .where(
                                    ApprovedReport.payer == payer,
                                    ApprovedReport.year == y,
                                    ApprovedReport.report_type == e.report_type,
                                    ApprovedReport.special == e.special,
                                    ApprovedReport.amendment == amendment,
                                    ApprovedReport.period_end == e.cutoff,
                                )
                                .order_by(
                                    ApprovedReport.indexed_at.desc(),
                                    ApprovedReport.id.desc(),
                                )
                                .limit(1)
                            )
                            if (
                                already
                                and not recheck
                                and (
                                    not retries
                                    or retries.get(edition, (None,))[0] != already.id
                                )
                            ):
                                summary["unchanged"] += 1
                                continue
                            if limit is not None and attempts >= limit:
                                return summary
                            attempts += 1
                            started = datetime.now(UTC)
                            form = edition.form()
                            kept = (
                                library.body_for(
                                    **{k: v for k, v in form.items() if k != "kind"}
                                )
                                if library and not already and not recheck
                                else None
                            )
                            failure = digest = follow_up = older_revision = None
                            if kept:
                                body = kept.body
                            else:
                                try:
                                    response, outcome, _note = fetch_document(
                                        http, **form
                                    )
                                except RequestException as exc:
                                    failure = f"could not fetch original ({type(exc).__name__})"
                                else:
                                    if outcome is DocumentOutcome.served:
                                        body = response.body
                                    else:
                                        failure = outcome.value
                                        if (
                                            outcome is DocumentOutcome.http_error
                                            and getattr(response, "status_code", None)
                                        ):
                                            failure = f"HTTP {response.status_code}"
                            if not failure:
                                digest = sha256(body).hexdigest() if already else None
                                try:
                                    parsed = parse_pdf(body, payer=payer, year=y)
                                    ident, created = publish(db, edition, parsed, batch)
                                    if already and not created and ident != already.id:
                                        older_revision = ident
                                        failure = f"Original matches an earlier retained version {ident}"
                                except UnreadableSchedule as exc:
                                    failure = (
                                        str(exc) or "Schedule could not be checked"
                                    )
                            if already:
                                follow_up = record_recheck(
                                    db,
                                    already,
                                    batch=batch,
                                    checked_at=started,
                                    reason=failure,
                                    digest=digest,
                                    accepted=None if failure else ident,
                                    older_revision=older_revision,
                                )
                            if failure:
                                # The daily stage reads these from the durable
                                # check records, never a second, stale progress copy.
                                if follow_up and retries is not None:
                                    summary.setdefault("failed_rechecks", []).append(
                                        follow_up
                                    )
                                else:
                                    summary["unavailable"].append(
                                        follow_up
                                        or f"{payer} {y} {e.report_type}/{amendment}: {failure}"
                                    )
                                if already:
                                    db.commit()
                                continue
                            db.commit()
                            if created:
                                summary["published"] += 1
                                summary["rows"] += len(parsed.rows)
                                print(
                                    f"{ident}: {payer} {y} {e.report_type}/{amendment} {len(parsed.rows)} itemized rows",
                                    flush=True,
                                )
                            else:
                                summary["unchanged"] += 1
    summary["seconds"] = (datetime.now(UTC) - now).total_seconds()
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", choices=("local", "production"), default="local")
    parser.add_argument("--year", type=int)
    parser.add_argument("--payer", action="append", default=[])
    parser.add_argument("--period")
    parser.add_argument("--max-documents", type=int)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument(
        "--recheck",
        action="store_true",
        help="Read an already indexed edition from the Board and keep any newly served revision",
    )
    parser.add_argument(
        "--retained-first",
        action="store_true",
        help="Read the existing protected document store before fetching originals",
    )
    parser.add_argument(
        "--history",
        action="store_true",
        help="Keep earlier available amendments for separate historical lookup",
    )
    parser.add_argument("--batch", type=UUID)
    parser.add_argument("--rollback-batch", type=UUID)
    args = parser.parse_args()
    if args.max_documents is not None and args.max_documents < 1:
        parser.error("--max-documents must be positive")
    engine = create_engine(
        database_url_for_target(args.target), connect_args=NO_PREPARED_STATEMENTS
    )
    with Session(engine) as db:
        if args.rollback_batch:
            result = rollback_batch(db, args.rollback_batch, apply=args.apply)
            if args.apply:
                db.commit()
            print(
                json.dumps(
                    {
                        "batch": str(args.rollback_batch),
                        "applied": args.apply,
                        **result,
                    },
                    indent=2,
                )
            )
            return 0
        result = run(
            db,
            year=args.year,
            payers=args.payer,
            period=args.period,
            apply=args.apply,
            limit=args.max_documents,
            batch=args.batch,
            retained_first=args.retained_first,
            history=args.history,
            recheck=args.recheck,
        )
        print(json.dumps(result, indent=2))
        return 2 if result["unavailable"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
