"""2026 personal candidate contributions and itemized outside spending.

Rank only traceable amounts. Each drill-down uses the same source and membership as
its ranking. Registration on a gift date must be proved by a dated Board record.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date
from decimal import Decimal
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path

from fastapi import HTTPException
from sqlalchemy import and_, case, func, null, or_, select, true, union_all
from sqlalchemy.orm import Session, load_only

from alethical.api.services.finance_investigations import BOARD
from alethical.api.services.lobbyist_donation_evidence import (
    active_evidence,
    matched_row_numbers,
)
from alethical.db import models as m
from alethical.pipeline.campaign_finance_filing_calendars import (
    printed_period_start_for_end,
)

YEAR = 2026
Gift = m.CampaignFinanceContributionRow
Expense = m.CampaignFinanceIndependentExpenditureRow
Filer = m.CampaignFinanceFiler
Split = m.CampaignFinanceStatedSplit
Report = m.CampaignFinanceFilingReport
CANDIDATE = m.CampaignFinanceFilerKind.candidate_committee
STATE_OFFICES = {
    "House",
    "Senate",
    "Governor",
    "Lieutenant Governor",
    "Secretary of State",
    "State Auditor",
    "Attorney General",
    "District Court",
    "Appellate Court",
    "Supreme Court",
}
DIRECTIONS = {
    "support": "Support",
    "oppose": "Oppose",
    "unreported": "Direction not reported",
}
_REG_FILE = (
    Path(__file__).resolve().parents[2]
    / "data/dashboard_lobby_outside_registrations.json"
)


@lru_cache(maxsize=1)
def registration_evidence():
    data = _REG_FILE.read_bytes()
    return json.loads(data), sha256(data).hexdigest()


def interval_for_gift(source, ident, when):
    if when is None or not ident or when.isoformat() > source["checked_at"][:10]:
        return None
    for entry in source["registrations"].get(ident, ()):
        if (
            entry["start"]
            <= when.isoformat()
            <= (entry["end"] or source["checked_at"][:10])
        ):
            return entry
    return None


def _currency(amount):
    return format(amount, "f") if amount is not None else None


def _stamp(db, source, table):
    rows = select(table.row_number).where(table.snapshot_id == source.snapshot_id)
    if source.checks is not None:
        # Validated snapshots are retired atomically. An indexed existence check
        # distinguishes an empty file at publication from a file since pruned.
        available = rows.exists() if source.row_count else true()
    else:
        count = (
            select(func.count())
            .select_from(table)
            .where(table.snapshot_id == source.snapshot_id)
        )
        available = count.scalar_subquery() == source.row_count
    register = select(
        m.CampaignFinanceFilingCurrentSnapshot.snapshot_id
    ).scalar_subquery()
    present, filing_id = db.execute(select(available, register)).one()
    if not present:
        raise HTTPException(503, "These filing records are unavailable")
    if not filing_id:
        raise HTTPException(503, "The filing register is unavailable")
    return filing_id


def _page_groups(groups, offset, limit, version):
    for group in groups:
        rows = group["rows"]
        group["total"] = len(rows)
        group["rows"] = rows[offset : offset + limit]
    return {
        "groups": groups,
        "records": [],
        "total": max((g["total"] for g in groups), default=0),
        "source_version": version,
    }


def _dates(group, cutoffs):
    dates = sorted(set(filter(None, cutoffs)))
    group.update(from_date=None, to_date=None)
    if not dates:
        return "Filing coverage dates unavailable"
    starts = {printed_period_start_for_end(end) for end in dates}
    if len(starts) == 1 and None not in starts:
        group["from_date"] = starts.pop().isoformat()
    group["to_date"] = dates[-1].isoformat()
    if len(dates) == 1:
        return ""
    return f"Latest filing cutoffs range from {dates[0]:%b} {dates[0].day} to {dates[-1]:%b} {dates[-1].day}, {YEAR}"


def _citation(source, release, number, dataset):
    copied = release.copied_at(source.dataset)
    return {
        "source": BOARD,
        "source_url": source.source_url,
        "source_version": str(source.snapshot_id),
        "retrieved_at": copied.isoformat() if copied else None,
        "locator": f"Board {dataset} download, record {number}",
    }


def _id(source, number):
    return f"{source.dataset.value}:{source.snapshot_id}:{number}"


def _finding(ident, title, kind, fields, citations):
    return {
        "id": ident,
        "evidence_key": ident,
        "kind": kind,
        "title": title,
        "fields": fields,
        "citations": citations,
        "qualifications": [],
        "export_rows": {},
    }


def _candidate_match(reg, snapshot):
    return and_(
        Filer.snapshot_id == snapshot,
        Filer.registration_number == reg,
        Filer.kind == CANDIDATE,
        Filer.office.in_(STATE_OFFICES),
    )


def _bulk_dates(first, last):
    if first is None:
        return "Payment dates unavailable in the Board download"
    end = f" to {last:%b} {last.day}, {last.year}" if last != first else ""
    start = f"{first:%b} {first.day}" + (f", {first.year}" if not end else "")
    return f"Board download payment dates {start}{end}"


def _outside(db, release, *, key, group, measure, offset, limit, ids):
    source = release.independent_expenditures
    filing_id = _stamp(db, source, Expense)
    direction = case(
        (func.lower(func.trim(Expense.for_against)) == "for", "support"),
        (func.lower(func.trim(Expense.for_against)) == "against", "oppose"),
        else_="unreported",
    )
    reg = func.nullif(func.nullif(func.trim(Expense.spender_reg_num), ""), "0")
    spender = case(
        (reg.is_not(None), func.concat("reg:", reg)),
        (
            func.nullif(Expense.spender, "").is_not(None),
            func.concat("name:", Expense.spender),
        ),
        else_=func.concat("row:", Expense.row_number),
    )
    where = [Expense.snapshot_id == source.snapshot_id, Expense.year == YEAR]

    def scoped(*cols):
        return (
            select(*cols)
            .select_from(Expense)
            .join(
                Filer, _candidate_match(Expense.affected_committee_reg_num, filing_id)
            )
            .where(*where)
        )

    label = "Outside groups by reported independent expenditures"

    def metadata(numbers):
        # The ranking already found its spender IDs. Read only those register
        # entries and periods, without scanning the expense file again.
        numbers = {n for n in numbers if n is not None}
        if not numbers:
            return {}, {}
        statement = select(Filer.registration_number, Filer.name, null()).where(
            Filer.snapshot_id == filing_id, Filer.registration_number.in_(numbers)
        )
        observed = release.copied_at(source.dataset)
        if observed and release.paired_filings(source.dataset) == filing_id:
            period = (
                select(
                    Report.registration_number, null(), func.max(Report.cut_off_date)
                )
                .where(
                    Report.snapshot_id == filing_id,
                    Report.registration_number.in_(numbers),
                    Report.filing_year == YEAR,
                    Report.effective_amendment_index.is_not(None),
                    Report.special_election.is_(False),
                    Report.cut_off_date <= observed.date(),
                )
                .group_by(Report.registration_number)
            )
            statement = union_all(statement, period)
        names, periods = {}, {}
        for number, name, end in db.execute(statement):
            if name is not None:
                names[number] = name
            if end is not None:
                periods[number] = end
        return names, periods

    def spender_name(filed_name, registration):
        if filed_name and filed_name.strip():
            return filed_name.strip()
        if registration and registration != "0":
            return names.get(registration) or f"Spender registration {registration}"
        return "Spender not named"

    version = f"{release.id}:{filing_id}"
    if key is None:
        summaries = db.execute(
            scoped(
                spender.label("spender"),
                func.array_agg(Expense.spender_reg_num.distinct()).label("numbers"),
                func.min(func.nullif(func.trim(Expense.spender), "")).label("name"),
                direction.label("direction"),
                func.count().label("n"),
                func.count(Expense.amount).label("present"),
                func.sum(Expense.amount).label("amount"),
                func.min(Expense.transaction_date).label("first"),
                func.max(Expense.transaction_date).label("last"),
            ).group_by(spender, direction)
        ).all()
        names, periods = metadata(n for row in summaries for n in row.numbers)
        entities = {}
        include_unknown = False
        observed_dates = []
        for row in summaries:
            observed_dates.extend(d for d in (row.first, row.last) if d)
            entity = entities.setdefault(
                row.spender,
                {
                    "key": row.spender,
                    "label": spender_name(
                        row.name,
                        row.spender.removeprefix("reg:")
                        if row.spender.startswith("reg:")
                        else None,
                    ),
                    "count": 0,
                    "amounts": dict.fromkeys(DIRECTIONS, Decimal(0)),
                    "counts": dict.fromkeys(DIRECTIONS, 0),
                },
            )
            entity["count"] += row.n
            entity["counts"][row.direction] = row.n
            entity["amounts"][row.direction] = (
                row.amount if row.present == row.n else None
            )
            if row.direction == "unreported":
                include_unknown = True
        ranked, withheld = [], []
        for entity in entities.values():
            amounts = entity["amounts"]
            total = (
                sum(amounts.values(), Decimal(0))
                if all(v is not None for v in amounts.values())
                else None
            )
            entity["_sort"] = total or Decimal(0)
            if not include_unknown:
                del amounts["unreported"]
            entity["amounts"] = {k: _currency(v) for k, v in amounts.items()}
            if total is None:
                entity["note"] = "A spending record has no amount"
            (ranked if total is not None else withheld).append(entity)
        ranked.sort(key=lambda x: (-x["_sort"], x["label"].casefold(), x["key"]))
        withheld.sort(key=lambda x: (x["label"].casefold(), x["key"]))
        for entity in entities.values():
            del entity["_sort"]
        section = {"key": "outside", "label": label, "rows": ranked}
        coverage = _dates(section, periods.values())
        receipt_dates = (
            _bulk_dates(min(observed_dates), max(observed_dates))
            if observed_dates
            else ""
        )
        section["note"] = " · ".join(
            filter(
                None,
                [
                    coverage,
                    receipt_dates,
                    "Totals include payments outside the regular filing periods"
                    if any(
                        row.last
                        and (periods.get(row.spender.removeprefix("reg:")) or date.min)
                        < row.last
                        for row in summaries
                    )
                    else "",
                ],
            )
        )
        groups = [section]
        if withheld:
            groups.append(
                {
                    "key": "outside-incomplete",
                    "label": "Not ranked · missing amounts",
                    "rows": withheld,
                }
            )
        return _page_groups(groups, offset, limit, version)

    if group not in {"outside", "outside-incomplete"} or measure not in {
        *DIRECTIONS,
        "total",
        None,
    }:
        raise HTTPException(422, "Unknown spending group or measure")
    where.append(spender == key)
    # Validate the full spender before filtering by direction or saved IDs.
    # The filtered count and date span belong to all matching rows, even on
    # an empty page beyond the last result.
    selected = []
    if measure in DIRECTIONS:
        selected.append(direction == measure)
    if ids is not None:
        numbers = [
            number for item in ids if (number := _parse_id(item, source)) is not None
        ]
        selected.append(Expense.row_number.in_(numbers))
    included = and_(true(), *selected)
    inventory = db.execute(
        scoped(
            func.count().label("all_rows"),
            func.count(Expense.amount).label("present"),
            func.min(func.nullif(func.trim(Expense.spender), "")).label("name"),
            func.array_agg(Expense.spender_reg_num.distinct()).label("numbers"),
            func.count().filter(included).label("n"),
            func.min(Expense.transaction_date).filter(included).label("first"),
            func.max(Expense.transaction_date).filter(included).label("last"),
        )
    ).one()
    if not inventory.all_rows or (
        (group == "outside-incomplete") != (inventory.all_rows != inventory.present)
    ):
        raise HTTPException(404, "This spending group is outside the ranking")
    names, periods = metadata(inventory.numbers)
    where.extend(selected)
    rows = db.execute(
        scoped(Expense, direction.label("direction"))
        .order_by(Expense.transaction_date.asc().nulls_last(), Expense.row_number)
        .offset(offset)
        .limit(limit)
    ).all()
    findings = []
    for payment, side in rows:
        name = spender_name(payment.spender, payment.spender_reg_num)
        when = (
            payment.transaction_date.isoformat() if payment.transaction_date else None
        )
        recipient = payment.affected_committee_name or "Candidate committee"
        fields = {
            "date": when,
            "amount": _currency(payment.amount),
            "payer": name,
            "payer_registration": payment.spender_reg_num,
            "recipient": recipient,
            "recipient_registration": payment.affected_committee_reg_num,
            "direction": DIRECTIONS[side],
            "vendor": payment.vendor_name,
            "purpose": payment.purpose,
            "filing_cutoff": periods[payment.spender_reg_num].isoformat()
            if payment.spender_reg_num in periods
            else None,
        }
        findings.append(
            _finding(
                _id(source, payment.row_number),
                f"{name} · {recipient}",
                "independent_expenditure",
                fields,
                [
                    _citation(
                        source, release, payment.row_number, "independent expenditure"
                    )
                ],
            )
        )
    end = periods.get(key.removeprefix("reg:")) if key.startswith("reg:") else None
    span = inventory.first, inventory.last
    start = printed_period_start_for_end(end) if end else None
    return {
        "groups": [],
        "records": findings,
        "total": inventory.n,
        "title": spender_name(
            inventory.name, key.removeprefix("reg:") if key.startswith("reg:") else None
        )
        + (f" · {DIRECTIONS[measure]}" if measure in DIRECTIONS else ""),
        "from_date": start.isoformat() if start else None,
        "to_date": end.isoformat() if end else None,
        "note": _bulk_dates(*span)
        + (
            " · Regular filing period unavailable"
            if end is None
            else " · Includes payments after the regular filing cutoff"
            if span[1] and span[1] > end
            else ""
        ),
        "source_version": version,
    }


def _parse_id(value, source):
    prefix = f"{source.dataset.value}:{source.snapshot_id}:"
    if value.startswith(prefix):
        number = value.removeprefix(prefix)
        if number.isascii() and number.isdigit() and len(number) <= 10:
            return int(number)
    return None


def _normalized(name):
    return " ".join(
        "".join(c if c.isalnum() else " " for c in (name or "").casefold()).split()
    )


def _donor_groups(db, source, filing_id, calendar, observed, key):
    evidence = active_evidence(db, source.snapshot_id, source.row_count) or {}
    associations = matched_row_numbers(
        {"recipients": [r for r in evidence.get("recipients", []) if r["year"] == YEAR]}
    )
    held_back = {
        r["registration_number"]
        for r in evidence.get("withheld_recipients", [])
        if r["year"] == YEAR
    }
    rejected = {
        (r["donor_registration_number"], r["recipient_registration_number"])
        for r in evidence.get("unresolved_donors", [])
        if r["year"] == YEAR
    }
    for recipient in evidence.get("recipients", []):
        if recipient["year"] == YEAR:
            rejected.update(
                (reg, recipient["registration_number"])
                for reg, proof in recipient["donors"].items()
                if proof["status"] != "agrees"
            )
    # Use the Board's filed contributor number; a reviewed recipient report can
    # also identify precisely which original payment row a number belongs to.
    gift_type = Gift.contrib_type == "Lobbyist"
    if associations:
        gift_type = or_(gift_type, Gift.row_number.in_(associations))
    statement = (
        select(
            Gift,
            Filer.name.label("campaign"),
            Split.cut_off_date,
            Split.status,
            Split.self_test,
            Split.filings_snapshot_id,
            Split.stated_itemized,
            Split.ours_itemized,
            Split.amendment_index,
        )
        .select_from(Gift)
        .options(
            load_only(
                Gift.row_number,
                Gift.contrib_reg_num,
                Gift.receipt_date,
                Gift.contributor,
                Gift.recipient,
                Gift.recipient_reg_num,
                Gift.amount,
            )
        )
        .outerjoin(Filer, _candidate_match(Gift.recipient_reg_num, filing_id))
        .outerjoin(
            Split,
            and_(
                Split.snapshot_id == Gift.snapshot_id,
                Split.registration_number == Gift.recipient_reg_num,
                Split.filing_year == Gift.year,
            ),
        )
        .where(
            Gift.snapshot_id == source.snapshot_id,
            Gift.year == YEAR,
            Gift.receipt_type == "Contribution",
            gift_type,
            or_(Filer.registration_number.is_not(None), Gift.recipient_type == "PCC"),
        )
        .order_by(Gift.row_number)
    )
    if key is not None:
        prefix, _, value = key.partition(":")
        if prefix == "reg" and value.isdecimal():
            by_donor = Gift.contrib_reg_num == value
            corrected = [row for row, donor in associations.items() if donor == value]
            if corrected:
                by_donor = or_(by_donor, Gift.row_number.in_(corrected))
            statement = statement.where(by_donor)
        elif (
            prefix == "row"
            and value.isascii()
            and value.isdecimal()
            and len(value) <= 10
        ):
            statement = statement.where(Gift.row_number == int(value))
        else:
            return {}
    donors = {}
    for record in db.execute(statement):
        gift = record[0]
        ident = associations.get(gift.row_number) or gift.contrib_reg_num
        number = ident if ident and ident.isdecimal() and int(ident) > 0 else None
        key = "reg:" + number if number else "row:" + str(gift.row_number)
        voter = donors.setdefault(
            key,
            {
                "name": gift.contributor or "Donor not named",
                "rows": [],
                "reasons": set(),
                "money_ok": True,
            },
        )
        period = interval_for_gift(calendar, number, gift.receipt_date)
        if not number:
            voter["reasons"].add("No verified donor registration number")
        elif period is None:
            voter["reasons"].add("Registration on the gift date unverified")
        elif gift.row_number not in associations and _normalized(
            gift.contributor
        ) != _normalized(period["name"]):
            voter["reasons"].add("Filed donor name differs from the registration")
            period = None
        else:
            voter["name"] = period["name"]
        if record.campaign is None:
            voter["reasons"].add("Candidate committee registration unverified")
        cutoff = (
            record.cut_off_date
            if (
                record.cut_off_date is not None
                and observed
                and record.cut_off_date.year == YEAR
                and record.cut_off_date <= observed.date()
                and record.filings_snapshot_id == filing_id
                and record.amendment_index is not None
                and record.self_test == "passed"
                and record.status == m.CampaignFinanceStatedSplitStatus.agrees
            )
            else None
        )
        amount_ok = (
            gift.amount is not None
            and cutoff is not None
            and record.filings_snapshot_id == filing_id
            and record.self_test == "passed"
            and record.status == m.CampaignFinanceStatedSplitStatus.agrees
            and record.amendment_index is not None
            and record.stated_itemized is not None
            and record.ours_itemized is not None
            and abs(record.stated_itemized - record.ours_itemized) <= Decimal("0.01")
            and gift.receipt_date is not None
            and gift.receipt_date.year == YEAR
            and gift.receipt_date <= cutoff
            and gift.recipient_reg_num not in held_back
            and (number, gift.recipient_reg_num) not in rejected
        )
        if not amount_ok:
            voter["money_ok"] = False
            voter["reasons"].add("Contribution total unverified against the filing")
        voter["rows"].append((gift, period, number, cutoff))
    # Donor evidence can identify a recipient missing entirely from the bulk
    # rows. It cannot be ignored simply because this query has no row for it.
    if rejected:
        affected = set(
            db.scalars(
                select(Filer.registration_number).where(
                    Filer.snapshot_id == filing_id,
                    Filer.kind == CANDIDATE,
                    Filer.office.in_(STATE_OFFICES),
                    Filer.registration_number.in_(
                        [recipient for _, recipient in rejected]
                    ),
                )
            )
        )
        for number, recipient in rejected:
            voter = donors.get("reg:" + number)
            if voter and recipient in affected:
                voter["money_ok"] = False
                voter["reasons"].add("Contribution total unverified against the filing")
    return donors


def _gift_finding(gift, period, number, cutoff, source, release, calendar):
    citations = [_citation(source, release, gift.row_number, "contribution")]
    if period and number:
        citations.append(
            {
                "source": BOARD,
                "source_url": f"{calendar['viewer']}{number}/",
                "source_version": calendar["checked_at"],
                "retrieved_at": calendar["checked_at"],
                "locator": f"Complete client list · registration {number} · {period['organization']} ({period['organization_id']}) · registered {period['start']}"
                + (f" · ended {period['end']}" if period["end"] else ""),
            }
        )
    return _finding(
        _id(source, gift.row_number),
        f"{gift.contributor or 'Donor not named'} → {gift.recipient or 'Candidate campaign'}",
        "contribution",
        {
            "date": gift.receipt_date.isoformat() if gift.receipt_date else None,
            "amount": _currency(gift.amount),
            "payer": gift.contributor,
            "payer_registration": number,
            "recipient": gift.recipient,
            "recipient_registration": gift.recipient_reg_num,
            "filing_cutoff": cutoff.isoformat() if cutoff else None,
            "registration_basis": f"Registration {number} · {period['organization']} · registered {period['start']}"
            if period
            else "Registration on the gift date unverified",
        },
        citations,
    )


def _lobby(db, release, *, key, group, measure, offset, limit, ids):
    source = release.contributions
    filing_id = _stamp(db, source, Gift)
    calendar, revision = registration_evidence()
    donors = _donor_groups(
        db, source, filing_id, calendar, release.copied_at(source.dataset), key
    )
    version = f"{release.id}:{filing_id}:{revision}"
    sections = {
        "lobbyists": {
            "key": "lobbyists",
            "label": "Ranked · identity and registration verified on the gift date",
            "rows": [],
        },
        "lobbyists-unverified": {
            "key": "lobbyists-unverified",
            "label": "Not ranked · identity, registration or contribution total unverified",
            "rows": [],
        },
    }
    cutoffs = defaultdict(set)
    for donor_key, d in donors.items():
        identity_ok = not d["reasons"]
        bucket = "lobbyists" if identity_ok else "lobbyists-unverified"
        rows = d["rows"]
        amount = (
            sum((row[0].amount for row in rows), Decimal(0)) if d["money_ok"] else None
        )
        reason = " · ".join(sorted(d["reasons"]))
        item = {
            "key": donor_key,
            "label": d["name"],
            "amounts": {"total": _currency(amount)},
            "count": len(rows),
            "note": reason,
        }
        sections[bucket]["rows"].append(item)
        cutoffs[bucket].update(row[3] for row in rows)
        if key == donor_key:
            if bucket != group or measure not in {"total", None}:
                raise HTTPException(404, "This donor is outside the selected ranking")
            rows = sorted(
                rows,
                key=lambda row: (row[0].receipt_date or date.max, row[0].row_number),
            )
            detail = {
                "groups": [],
                "records": [],
                "title": d["name"],
                "note": "",
                "source_version": version,
            }
            coverage = _dates(detail, cutoffs={row[3] for row in rows})
            if ids is not None:
                rows = [row for row in rows if _id(source, row[0].row_number) in ids]
            detail["records"] = [
                _gift_finding(*row, source, release, calendar)
                for row in rows[offset : offset + limit]
            ]
            detail["total"] = len(rows)
            identity = (
                reason
                or f"Filed donor and registration {donor_key.removeprefix('reg:')} verified on each gift date"
            )
            detail["note"] = " · ".join(filter(None, [identity, coverage]))
            return detail
    if key is not None:
        raise HTTPException(404, "This donor is outside the selected ranking")
    ranked = sections["lobbyists"]
    ranked["rows"].sort(
        key=lambda r: (-Decimal(r["amounts"]["total"]), r["label"].casefold(), r["key"])
    )
    sections["lobbyists-unverified"]["rows"].sort(
        key=lambda r: (r["label"].casefold(), r["key"])
    )
    for bucket, section in sections.items():
        section["note"] = _dates(section, cutoffs[bucket])
        if bucket == "lobbyists":
            unverified = len(sections["lobbyists-unverified"]["rows"])
            if not section["rows"]:
                section["note"] = "No verified ranking for this period"
            elif unverified:
                section["note"] = " · ".join(
                    filter(
                        None,
                        [
                            section["note"],
                            f"{unverified} donors are outside this ranking pending verification",
                        ],
                    )
                )
    groups = [ranked]
    if sections["lobbyists-unverified"]["rows"]:
        groups.append(sections["lobbyists-unverified"])
    return _page_groups(groups, offset, limit, version)


def read_ranking(
    db: Session,
    release,
    kind,
    *,
    group=None,
    key=None,
    measure=None,
    offset=0,
    limit=50,
    ids=None,
):
    if release is None:
        raise HTTPException(503, "These filing records are unavailable")
    if kind == "lobbyist-donors":
        return _lobby(
            db,
            release,
            group=group,
            key=key,
            measure=measure,
            offset=offset,
            limit=limit,
            ids=ids,
        )
    if kind == "outside-spending":
        return _outside(
            db,
            release,
            group=group,
            key=key,
            measure=measure,
            offset=offset,
            limit=limit,
            ids=ids,
        )
    raise HTTPException(422, "Unknown ranking")
