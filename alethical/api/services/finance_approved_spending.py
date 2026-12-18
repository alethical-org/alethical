"""Read party-approved purchases across comparable, non-overlapping filing periods."""

from collections import defaultdict
from datetime import date
from hashlib import sha256

from fastapi import HTTPException
from sqlalchemy import func, select

from alethical.api.services import committee_finance, party_approved_evidence
from alethical.db.approved_spending import (
    ApprovedCatalogue,
    ApprovedReport as Report,
    ApprovedRow as Row,
)
from alethical.pipeline.party_approved_index import catalogue, effective_catalogue


def current_reports(catalogued, reports):
    """Apply the published amendment first; never sum a cumulative predecessor.

    A later unindexed filing can contain any earlier payment. Its coverage stays
    open rather than presenting a superseded number as current.
    """
    versions = defaultdict(list)
    for report in reports:  # newest retained copy of this edition comes first
        versions[
            (
                report.payer,
                report.year,
                report.report_type,
                report.special,
                report.amendment,
            )
        ].append(report)
    families = defaultdict(list)
    for e in catalogued:
        families[(e.payer, e.year, e.special)].append(e)
    ids = []
    missing = overlap = checked = superseded = 0
    for editions in families.values():
        intervals = []
        for e in sorted(
            editions,
            key=lambda e: (
                e.cutoff or date.max,
                e.amendment if e.amendment is not None else -1,
                e.report_type,
            ),
            reverse=True,
        ):
            key = (e.payer, e.year, e.report_type, e.special, e.amendment)
            report = next(
                (
                    r
                    for r in versions[key]
                    if e.cutoff is None or r.period_end == e.cutoff
                ),
                None,
            )
            if report:
                checked += 1
            if not report:
                if any(
                    start <= (e.cutoff or date.max) <= end for start, end in intervals
                ):
                    superseded += 1
                    continue
                missing += 1
                intervals.append((date.min, e.cutoff or date.max))
                continue
            if any(
                start <= report.period_start and report.period_end <= end
                for start, end in intervals
            ):
                superseded += 1
                continue
            if any(
                start <= report.period_end and report.period_start <= end
                for start, end in intervals
            ):
                overlap += 1
                # Do not combine partly overlapping ranges. The more recent
                # signed report was selected already; this exclusion is exposed.
                continue
            ids.append(report.id)
            intervals.append((report.period_start, report.period_end))
    return ids, {
        "catalogued": len(catalogued),
        "indexed": checked,
        "used": len(ids),
        "missing": missing,
        "overlapping": overlap,
        "superseded": superseded,
    }


def _metadata(report):
    return {
        "filing": report.id,
        "document_sha256": report.doc_hash,
        "payer": report.payer,
        "payer_name": report.payer_name,
        "year": report.year,
        "report_type": report.report_type,
        "special_election": report.special,
        "amendment": report.amendment,
        "period_start": report.period_start,
        "period_end": report.period_end,
        "source": report.source_url,
    }


def lookup(
    db,
    *,
    year=None,
    all_years=False,
    payer=None,
    candidate=None,
    vendor=None,
    q="",
    filing=None,
    series=None,
    sort="newest",
    version=None,
    limit=25,
    offset=0,
    rows_only=False,
):
    committee_finance.pin_to_one_view(db)
    if all_years and (year is not None or filing):
        raise HTTPException(422, "Choose all years or a specific year or filing")
    if sort == "filing" and not filing:
        raise HTTPException(422, "Choose a single filing to use its printed order")
    stmt = select(Report).order_by(Report.indexed_at.desc(), Report.id.desc())
    if filing:
        requested = db.get(Report, filing)
        if requested is None:
            raise HTTPException(404, "This filing version is unavailable")
        ids = [requested.id]
        coverage = {
            "catalogued": None,
            "indexed": 1,
            "used": 1,
            "missing": 0,
            "overlapping": 0,
            "superseded": 0,
        }
        reports = [requested]
        if (
            year is not None
            and year != requested.year
            or payer
            and payer != requested.payer
            or series is not None
            and (series == "special") != requested.special
        ):
            raise HTTPException(422, "The selected filing does not match these filters")
        year = requested.year
        series = "special" if requested.special else "regular"
    else:
        series = series or "regular"
        if year is None and not all_years:
            available = catalogue(db, payer=payer).subquery()
            checks = select(func.max(ApprovedCatalogue.year))
            if payer:
                checks = checks.where(ApprovedCatalogue.payer == payer)
            year = db.scalar(
                select(
                    func.greatest(func.max(available.c.year), checks.scalar_subquery())
                )
            )
        editions = effective_catalogue(db, year=year, payer=payer)
        if payer:
            stmt = stmt.where(Report.payer == payer)
        if not all_years:
            stmt = stmt.where(Report.year == year)
        reports = db.scalars(stmt).all()
        special = series == "special"
        ids, coverage = current_reports(
            [e for e in editions if e.special == special], reports
        )
    stamp = sha256(repr((sorted(ids), coverage, year, series)).encode()).hexdigest()[
        :16
    ]
    if version is not None and version != stamp:
        raise HTTPException(
            409, "The approved spending filings changed. Open the results again"
        )
    scope = [Row.filing.in_(ids)]
    if candidate:
        scope.append(Row.candidate == candidate)
    if vendor:
        scope.append(Row.vendor == vendor)
    if q.strip():
        scope.append(Row.vendor.icontains(q.strip(), autoescape=True))
    selected_ids = set(ids)
    current = {r.id: r for r in reports if r.id in selected_ids}
    order = {
        "newest": [Row.reported_date.desc()],
        "amount": [Row.total.desc(), Row.reported_date.desc()],
        "filing": [],
    }[sort]
    rows = []
    for row in db.scalars(
        select(Row)
        .where(*scope)
        .order_by(*order, Row.filing, Row.ordinal)
        .offset(offset)
        .limit(limit + 1 if rows_only else limit)
    ):
        report = current[row.filing]
        rows.append(
            {
                **_metadata(report),
                "ordinal": row.ordinal,
                "candidate": row.candidate,
                "candidate_name": row.candidate_name,
                "vendor": row.vendor,
                "purpose": row.purpose,
                "date": row.reported_date,
                "paid": str(row.paid),
                "unpaid": str(row.unpaid),
                "total": str(row.total),
                "page": row.page,
                "source": f"{report.source_url}#page={row.page}",
            }
        )
    if rows_only:
        # The corroboration reader needs exact filed rows and a completeness
        # check, never the reporting screen's totals, groups or related evidence.
        return {"rows": rows[:limit], "has_more": len(rows) > limit}
    aggregate = db.execute(
        select(
            func.count(), func.sum(Row.paid), func.sum(Row.unpaid), func.sum(Row.total)
        ).where(*scope)
    ).one()
    count, paid, unpaid, total = aggregate
    groups = []
    if candidate or vendor or payer:
        # Account and vendor totals cover all matching rows, regardless of the page selected below.
        years = [Report.year] if all_years else []
        for group in db.execute(
            select(
                *years,
                Report.payer,
                Report.payer_name,
                Row.candidate,
                Row.candidate_name,
                Row.vendor,
                func.count().label("records"),
                func.sum(Row.paid).label("paid"),
                func.sum(Row.unpaid).label("unpaid"),
                func.sum(Row.total).label("total"),
            )
            .join_from(Row, Report, Report.id == Row.filing)
            .where(*scope)
            .group_by(
                *years,
                Report.payer,
                Report.payer_name,
                Row.candidate,
                Row.candidate_name,
                Row.vendor,
            )
            .order_by(
                *(col.desc() for col in years),
                Report.payer_name,
                Row.candidate_name,
                Row.vendor,
                Report.payer,
                Row.candidate,
            )
        ):
            groups.append(
                {
                    **group._mapping,
                    "paid": str(group.paid),
                    "unpaid": str(group.unpaid),
                    "total": str(group.total),
                }
            )
    status = (
        "unavailable"
        if not coverage["catalogued"] and not filing or not ids
        else "partial"
        if coverage["missing"] or coverage["overlapping"]
        else "reported"
        if count
        else "not_reported"
    )

    def known_amount(value):
        return str(value if value is not None else 0) if ids else None

    return {
        "state": status,
        "version": stamp,
        "year": year,
        "all_years": all_years,
        "schedule": "B2B–CAN",
        "series": series,
        "rows": rows,
        "groups": groups,
        "records": count if ids else None,
        "has_more": offset + len(rows) < count,
        "paid": known_amount(paid),
        "unpaid": known_amount(unpaid),
        "total": known_amount(total),
        "coverage": coverage,
        "related_support": party_approved_evidence.related(
            db, current.values(), candidate
        ),
        "other_editions": [
            _metadata(r)
            for r in db.scalars(
                select(Report)
                .where(
                    Report.payer == requested.payer,
                    Report.year == requested.year,
                    Report.report_type == requested.report_type,
                    Report.special == requested.special,
                    Report.id != requested.id,
                )
                .order_by(Report.amendment.desc(), Report.indexed_at.desc(), Report.id)
            )
        ]
        if filing
        else [],
        "source_scope": "Itemized party-approved expenditures for candidate committees in the filings checked",
        "filing": {
            **_metadata(requested),
            "has_schedule": requested.has_schedule,
            "reported_non_itemized": {
                k: str(getattr(requested, f"non_itemized_{k}"))
                for k in ("paid", "unpaid", "total")
            }
            if requested.non_itemized_total is not None
            else None,
        }
        if filing
        else None,
    }
