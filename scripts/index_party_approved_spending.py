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
from pathlib import Path
from uuid import UUID, uuid4

from requests import RequestException
from sqlalchemy import create_engine, delete, select
from sqlalchemy.orm import Session

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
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
    read_http=None,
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
                # The Finance catalogue may lag a newly posted amendment. Read the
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
                    for e in sorted(
                        entries,
                        key=lambda r: (
                            str(r.cutoff),
                            r.report_type,
                            r.amendment if r.amendment is not None else -1,
                        ),
                        reverse=True,
                    ):
                        if period and e.report_type != period:
                            continue
                        if e.amendment is None:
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
                                select(ApprovedReport.id)
                                .where(
                                    ApprovedReport.payer == payer,
                                    ApprovedReport.year == y,
                                    ApprovedReport.report_type == e.report_type,
                                    ApprovedReport.special == e.special,
                                    ApprovedReport.amendment == amendment,
                                    ApprovedReport.period_end == e.cutoff,
                                )
                                .limit(1)
                            )
                            if already and not recheck:
                                summary["unchanged"] += 1
                                continue
                            if limit is not None and attempts >= limit:
                                return summary
                            attempts += 1
                            form = edition.form()
                            kept = (
                                library.body_for(
                                    **{k: v for k, v in form.items() if k != "kind"}
                                )
                                if library and not recheck
                                else None
                            )
                            if kept:
                                body = kept.body
                            else:
                                try:
                                    response, outcome, note = fetch_document(
                                        http, **form
                                    )
                                except RequestException as exc:
                                    summary["unavailable"].append(
                                        f"{payer} {y} {e.report_type}/{amendment}: could not fetch original ({type(exc).__name__})"
                                    )
                                    continue
                                if outcome is not DocumentOutcome.served:
                                    summary["unavailable"].append(
                                        f"{payer} {y} {e.report_type}/{amendment}: {note or outcome.value}"
                                    )
                                    continue
                                body = response.body
                            try:
                                parsed = parse_pdf(body, payer=payer, year=y)
                                ident, created = publish(db, edition, parsed, batch)
                            except UnreadableSchedule as exc:
                                summary["unavailable"].append(
                                    f"{payer} {y} {e.report_type}/{amendment}: {exc}"
                                )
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
            b = args.rollback_batch
            ids = list(
                db.scalars(
                    select(ApprovedReport.id).where(ApprovedReport.batch_id == b)
                )
            )
            checks = list(
                db.execute(
                    select(ApprovedCatalogue.payer, ApprovedCatalogue.year).where(
                        ApprovedCatalogue.batch_id == b
                    )
                )
            )
            print(
                f"Batch {b}: {len(ids)} report editions and {len(checks)} catalogue reads"
            )
            if args.apply:
                db.execute(delete(ApprovedReport).where(ApprovedReport.batch_id == b))
                db.execute(
                    delete(ApprovedCatalogue).where(ApprovedCatalogue.batch_id == b)
                )
                db.commit()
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
