"""Annual refund rows, participating committees and gifts retain their original meanings."""

import csv
from collections import defaultdict
from datetime import date
from decimal import Decimal
from functools import lru_cache
from pathlib import Path

from sqlalchemy import select, values, column, String, Date
from alethical.api.services.campaign_finance_register import name_words_contain
from alethical.db import models as m
from alethical.api.services import committee_finance
from alethical.api.services.investigation_research import _version
from alethical.pipeline.campaign_finance_filings import live_filings_snapshot

ROOT = Path(__file__).resolve().parents[2] / "data" / "pcr"
REVENUE = {
    2024: "https://www.lrl.mn.gov/docs/2025/mandated/251307.pdf",
    2025: "https://www.lrl.mn.gov/docs/2026/mandated/261082.pdf",
}
AGREEMENTS = "https://cfb.mn.gov/reports/#/public-subsidy-agreement/"
# The Revenue reports identify these two accounts separately, even where the Board abbreviates the candidate name.
DEMUTH = {
    (2025, "Governor", "7064.83"): "19287",
    (2025, "House - 13A", "975.00"): "18334",
    (2024, "House - 13A", "1914.28"): "18334",
}


@lru_cache(maxsize=1)
def supplements():
    rows = {}
    spans = defaultdict(set)
    listed = {}
    for year, source in REVENUE.items():
        with (ROOT / f"revenue-{year}.csv").open() as fp:
            for r in csv.DictReader(fp):
                reg = r["registration"]
                rows[year, reg] = {**r, "source": f"{source}#page={r['page']}"}
                if r["subsidy_start"] and r["subsidy_end"]:
                    spans[reg].add(
                        (
                            r["subsidy_start"],
                            r["subsidy_end"],
                            f"{source}#page={r['page']}",
                        )
                    )
    with (ROOT / "agreements-2026.csv").open() as fp:
        for r in csv.DictReader(fp):
            reg = r["registration"]
            listed[reg] = r
            if r["signed"] == "1" and r["signed_date"]:
                spans[reg].add((r["signed_date"], "2026-12-31", AGREEMENTS + reg + "/"))
    return rows, spans, listed


def documented_account_name(registration: str | None) -> str | None:
    """Full committee name corroborated by the agreement and annual refund reports."""
    if registration not in DEMUTH.values():
        return None
    return supplements()[2].get(registration, {}).get("name")


def _active(year, spans):
    return {
        reg: next(
            (
                v
                for v in sorted(periods, reverse=True)
                if v[0] <= f"{year}-12-31" and v[1] >= f"{year}-01-01"
            ),
            None,
        )
        for reg, periods in spans.items()
    }


def _summaries(db):
    s = m.CampaignFinanceRefundSummary
    return db.scalars(
        select(s)
        .where(s.status == m.CampaignFinanceRefundStatus.published)
        .order_by(s.year.desc(), s.kind)
    ).all()


def _roster(db):
    s = live_filings_snapshot(db)
    if not s:
        return {}
    f = m.CampaignFinanceFiler
    return {
        r.registration_number: (r.name, r.kind.value)
        for r in db.execute(
            select(f.registration_number, f.name, f.kind).where(f.snapshot_id == s.id)
        )
    }


def _rows(db, year, summaries, roster, reg=None):
    source_rows, spans, listed = supplements()
    current = _active(year, spans)
    registry = defaultdict(set)
    for ident, (name, kind) in roster.items():
        if kind == "party_unit":
            registry[name.casefold()].add(ident)
    supp = {k[1]: v for k, v in source_rows.items() if k[0] == year}
    for ident, extra in supp.items():
        if roster.get(ident, (None, None))[1] == "party_unit":
            registry[extra["printed_name_start"].casefold()].add(ident)
    output = []
    attached = set()
    row = m.CampaignFinanceRefundRow

    def result(ident, name, kind):
        active = current.get(ident)
        signed = listed.get(ident, {}) if year == 2026 else {}
        return {
            "registration": ident,
            "name": documented_account_name(ident)
            or roster.get(ident, (name, None))[0]
            or name,
            "kind": kind,
            "year": year,
            "participation": "Participating"
            if active
            else "Not listed"
            if signed.get("signed") == "0"
            else "Not held",
            "participation_source": active[2]
            if active
            else (AGREEMENTS + ident + "/" if signed else None),
            "signed_date": active[0] if active else None,
            "amount": None,
            "count": None,
            "source": None,
            "revenue_source": None,
            "printed": None,
            "count_source": None,
        }

    # Keep unmatched Board rows. A party name must resolve to one registered party unit, with full name and filed figures corroborated where available.
    selected = {s.id: s for s in summaries if s.year == year}
    for r in (
        db.scalars(select(row).where(row.summary_id.in_(selected))).all()
        if selected
        else []
    ):
        s = selected[r.summary_id]
        kind = s.kind.value
        name = r.printed_name
        ident = r.matched_registration_number
        if not ident and kind == "party_unit":
            options = registry[name.casefold()]
            if len(options) == 1:
                ident = next(iter(options))
        if (
            not ident
            and kind == "candidate"
            and " ".join(name.casefold().split()) == "demuth, lisa"
        ):
            ident = DEMUTH.get((year, r.office_sought, str(r.refunded_amount)))
        extra = supp.get(ident)
        if reg and ident != reg:
            continue
        item = result(ident, name, kind)
        item.update(
            printed=name,
            office=r.office_sought,
            amount=str(r.refunded_amount),
            count=r.contribution_count,
            source=s.source_url.split("#")[0] + f"#page={r.page_number}",
            row=r.row_number,
            report_key=f"{s.id}:{r.row_number}",
            page=r.page_number,
            count_source="Board" if r.contribution_count is not None else None,
        )
        if extra and Decimal(extra["amount"]) == r.refunded_amount:
            item["revenue_source"] = extra["source"]
            if item["count"] is None:
                item.update(
                    count=int(extra["requests"]),
                    count_source="Department of Revenue requests",
                )
        if ident:
            attached.add(ident)
        output.append(item)
    for ident, extra in supp.items():
        if ident in attached or (reg and ident != reg):
            continue
        name, kind = roster.get(ident, (None, None))
        if not kind:
            continue
        # An unresolved Board row could be this account. Keep Revenue-only evidence in the account's own history, or when the Board source is absent.
        k = (
            "candidate"
            if kind == "candidate_committee"
            else "party_unit"
            if kind == "party_unit"
            else None
        )
        if not k or not reg and any(s.kind.value == k for s in selected.values()):
            continue
        item = result(ident, name, k)
        item.update(
            amount=extra["amount"],
            count=int(extra["requests"]),
            count_source="Department of Revenue requests",
            revenue_source=extra["source"],
            page=extra["page"],
            source=extra["source"],
        )
        output.append(item)
        attached.add(ident)
    participation_ids = {k for k, v in current.items() if v}
    if year == 2026:
        participation_ids.update(listed)
    for ident in sorted(participation_ids - attached):
        if reg and ident != reg:
            continue
        name = roster.get(ident, (None, None))[0] or listed.get(ident, {}).get("name")
        if name and not (reg and ident != reg):
            output.append(result(ident, name, "candidate"))
    return output


def _contributions(db, year, q, sort, limit, offset):
    _, spans, _ = supplements()
    release = committee_finance.current_release(db)
    if not release:
        return {"rows": [], "total": None, "more": False}
    periods = []
    begin, end = f"{year}-01-01", f"{year}-12-31"
    for reg, items in spans.items():
        for first, last, _ in items:
            if first <= end and last >= begin:
                periods.append(
                    (
                        reg,
                        date.fromisoformat(max(first, begin)),
                        date.fromisoformat(min(last, end)),
                    )
                )
    if not periods:
        return {"rows": [], "total": None, "more": False}
    table = (
        values(
            column("reg", String),
            column("start", Date),
            column("end", Date),
            name="held_agreements",
        )
        .data(periods)
        .alias("agreements")
    )
    g = m.CampaignFinanceContributionRow
    where = [
        g.snapshot_id == release.contributions.snapshot_id,
        g.year == year,
        g.contrib_type == "Individual",
        g.receipt_type == "Contribution",
        select(table.c.reg)
        .where(
            table.c.reg == g.recipient_reg_num,
            g.receipt_date.between(table.c.start, table.c.end),
        )
        .exists(),
    ]
    if q:
        where.append(
            name_words_contain(g.contributor, q)
            | g.recipient.icontains(q, autoescape=True)
        )
    result = db.scalars(
        select(g)
        .where(*where)
        .order_by(
            (g.amount if sort == "amount" else g.receipt_date).desc().nulls_last(),
            g.row_number,
        )
        .offset(offset)
        .limit(limit + 1)
    ).all()
    return {
        "source_version": str(release.id),
        "more": len(result) > limit,
        "total": None,
        "rows": [
            {
                "key": r.row_number,
                "name": r.contributor,
                "committee": r.recipient,
                "registration": r.recipient_reg_num,
                "date": r.receipt_date,
                "amount": str(r.amount) if r.amount is not None else None,
                "source": release.contributions.source_url,
            }
            for r in result[:limit]
        ],
    }


def read(db, *, tab, year, reg, q="", sort="amount", limit=25, offset=0):
    summaries = _summaries(db)
    years = sorted({2026, *REVENUE, *(s.year for s in summaries)}, reverse=True)
    year = year or (
        2026
        if tab in ("candidate-committees", "reported-contributions", "history")
        else max(REVENUE)
    )
    version = (
        _version(
            [(s.id, s.content_hash) for s in sorted(summaries, key=lambda s: s.id)]
        )
        if summaries
        else None
    )
    data = {
        "source_version": version,
        "year": year,
        "years": years,
        "rows": [],
        "total": None,
        "more": False,
    }
    if tab == "reported-contributions":
        return {**data, **_contributions(db, year, q, sort, limit, offset)}
    if tab == "sources-and-coverage":
        release = committee_finance.current_release(db)
        contribution_years = []
        if release:
            contributions = m.CampaignFinanceContributionRow
            contribution_years = db.scalars(
                select(contributions.year)
                .where(contributions.snapshot_id == release.contributions.snapshot_id)
                .distinct()
                .order_by(contributions.year)
            ).all()

        def board_reports(kind):
            return [
                {"year": s.year, "source": s.source_url}
                for s in sorted(summaries, key=lambda s: s.year)
                if s.kind.value == kind
            ]

        coverage = {
            "participation": [{"year": 2026, "source": AGREEMENTS}],
            "contributions": [
                {"year": y, "source": release.contributions.source_url}
                for y in contribution_years
                if y is not None and release
            ],
            "party": board_reports("party_unit"),
            "candidate": board_reports("candidate"),
            "revenue": [{"year": y, "source": u} for y, u in sorted(REVENUE.items())],
        }
        data["coverage"] = coverage
    if tab in ("overview", "trends", "sources-and-coverage"):
        rows = [
            {
                "year": s.year,
                "report_key": str(s.id),
                "kind": s.kind.value,
                "row_count": s.row_count,
                "source": s.source_url,
                "amount": str(s.printed_total_amount)
                if s.printed_total_amount is not None
                else None,
                "count": s.printed_total_count,
            }
            for s in summaries
        ]
        for y, u in REVENUE.items():
            rr = [r for (yr, _), r in supplements()[0].items() if y == yr]
            rows.append(
                {
                    "year": y,
                    "kind": "statewide",
                    "source": u,
                    "amount": str(sum(Decimal(r["amount"]) for r in rr)),
                    "count": sum(int(r["requests"]) for r in rr),
                }
            )
        if tab == "overview":
            roster = _roster(db)
            for party_year in sorted(
                {
                    *REVENUE,
                    *(s.year for s in summaries if s.kind.value == "party_unit"),
                },
                reverse=True,
            ):
                party_rows = [
                    r
                    for r in _rows(db, party_year, summaries, roster)
                    if r["kind"] == "party_unit" and r["amount"] is not None
                ]
                if party_rows:
                    data["party_refunds"] = {
                        "year": party_year,
                        "rows": len(party_rows),
                        "amount": str(sum(Decimal(r["amount"]) for r in party_rows)),
                    }
                    break
        return {
            **data,
            "rows": sorted(rows, key=lambda r: (-r["year"], r["kind"])),
            "agreements_source": AGREEMENTS,
            "agreements_year": 2026,
            "participating": sum(r["signed"] == "1" for r in supplements()[2].values()),
        }
    roster = _roster(db)
    if reg and tab == "history":
        rows = []
        for y in years:
            scoped = _rows(db, y, summaries, roster, reg)
            rows.extend(
                scoped
                or [
                    {
                        "year": y,
                        "registration": reg,
                        "participation": "Not held",
                        "count": None,
                        "amount": None,
                    }
                ]
            )
        return {**data, "rows": rows, "total": len(rows)}
    rows = [
        r
        for r in _rows(db, year, summaries, roster)
        if r["kind"] == ("party_unit" if tab == "party-units" else "candidate")
        and (
            not q
            or any(
                q.casefold() in str(r[k] or "").casefold()
                for k in ("name", "printed", "registration")
            )
        )
    ]
    rows.sort(
        key=lambda r: (
            (r["amount"] is None, -Decimal(r["amount"] or "0"))
            if sort == "amount"
            else (),
            r["name"].casefold(),
            r.get("registration") or "",
            r.get("row", 0),
        )
    )
    return {
        **data,
        "rows": rows[offset : offset + limit],
        "total": len(rows),
        "more": offset + limit < len(rows),
    }
