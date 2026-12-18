"""Finance-only lobbying directory. Registration is current even for a past money year."""

from collections import defaultdict
from datetime import date
from decimal import Decimal
import re
from urllib.parse import quote, urlencode

from fastapi import HTTPException
from sqlalchemy import String, case, cast, func, literal, or_, select

from alethical.api.services import (
    committee_finance,
    finance_role_records,
    lobbying,
    lobbying_activity,
    lobbying_donations,
    lobbying_registration_history,
    lobbying_spending,
)
from alethical.api.services.campaign_finance_register import name_words_contain
from alethical.api.services.finance_name_matching import direct_text
from alethical.db import models as m
from alethical.pipeline.campaign_finance_filing_calendars import (
    printed_period_start_for_end,
)
from alethical.pipeline.campaign_finance_reader import (
    ReleaseNoLongerHeld,
    TRANSFER_EXPENDITURE_TYPE,
)
from alethical.pipeline.campaign_finance_officers import (
    REPORT_TYPE_BY_KIND,
    report_pdf_url,
)


def _pair(db):
    pair = lobbying.published_pair(db)
    if not pair:
        raise HTTPException(503, "Lobbying release unavailable")
    return pair


def _matches(q, *names):
    if not q:
        return True
    expanded = re.sub(r"\bmn\b", "Minnesota", q, flags=re.I)
    if "minnesota" not in expanded.casefold():
        return any(direct_text(q, name) for name in names if name)
    return any(
        direct_text(expanded, re.sub(r"\bmn\b", "Minnesota", name, flags=re.I))
        for name in names
        if name
    )


def overview_names(pair, q):
    """Shared by saved Research queries and the live directory. IDs are namespaced."""
    p, a = m.LobbyistRow, m.LobbyistAssociation
    names = lobbying._principal_names(pair).c
    registration = lobbying.registration_query(q)
    person_match = or_(
        name_words_contain(p.name, q),
        name_words_contain(p.formatted_name, q),
    )
    if registration:
        person_match = or_(
            person_match, func.ltrim(p.registration_number, "0") == registration
        )
    people = select(
        (literal("person-") + p.registration_number).label("key"),
        p.name.label("title"),
        p.registration_number.label("registration"),
        literal("lobbyist").label("role"),
        (literal("/lobbying/lobbyists/") + p.registration_number).label("_path"),
        literal(pair.lobbyist_source_url).label("_source"),
    ).where(
        p.snapshot_id == pair.lobbyist_snapshot_id,
        person_match,
    )
    aliases = select(cast(a.entity_id, String)).where(
        a.snapshot_id == pair.lobbyist_snapshot_id,
        lobbying.principal_name_match(a.principal_name, q),
    )
    associations = select(
        literal("association-") + names.entity_id,
        names.name,
        names.entity_id,
        literal("association"),
        literal("/lobbying/principals/") + names.entity_id,
        case(
            (names.source == "0", pair.expenditure_source_url),
            else_=pair.lobbyist_source_url,
        ),
    ).where(
        names.entity_id.regexp_match("^[0-9]+$"),
        or_(
            lobbying.principal_name_match(names.name, q),
            names.entity_id.icontains(q, autoescape=True),
            names.entity_id.in_(aliases),
        ),
    )
    return people.union_all(associations)


def _person_path(number):
    return "/lobbying/lobbyists/" + quote(number, safe="")


def _association_path(number):
    return f"/lobbying/principals/{number}"


def _validate_donation_year(year):
    if (
        year is not None
        and not 2015 <= year <= lobbying_donations.last_completed_year() + 1
    ):
        raise HTTPException(
            422,
            "Select a filing year between 2015 and the current year",
        )


def _coverage(gifts, year):
    years = gifts.metadata["available_years"]
    current = lobbying_donations.last_completed_year() + 1
    return dict(
        from_year=min(years, default=None),
        through_year=max(years, default=None),
        partial_year=current
        if year == current or (year is None and current in years)
        else None,
    )


def _spending(rows):
    # This matches the Overview card even if a category is the only amount supplied.
    reported = any(
        any(row[k] is not None for k in lobbying.MONEY_COLUMNS) for row in rows
    )
    amount = rows[0]["total_spent"] if len(rows) == 1 else None
    reason = None
    if not rows:
        reason = "No record for this year in the published spending file."
    elif not reported:
        reason = "The spending fields are blank."
    elif len(rows) > 1:
        reason = "Multiple records for this year. No combined total."
    elif amount is None:
        reason = "The report lists categories without an annual total."
    return dict(
        reporting_status="reported" if reported else "missing",
        spending=amount,
        explanation=reason,
        filings=rows,
    )


def _reports(db, pair, year, entity_ids=None):
    e = m.LobbyingExpenditureRow
    rows = db.execute(
        select(
            e.entity_id,
            e.report_year,
            e.row_number,
            e.principal,
            *(getattr(e, c) for c in lobbying.MONEY_COLUMNS),
        )
        .where(
            e.snapshot_id == pair.expenditure_snapshot_id,
            e.report_year == year if year is not None else True,
            e.entity_id.in_(entity_ids) if entity_ids is not None else True,
        )
        .order_by(e.report_year.desc(), e.row_number)
    )
    reports = defaultdict(list)
    for row in rows:
        reports[row.entity_id].append(
            dict(
                year=row.report_year,
                record_number=row.row_number,
                name=row.principal,
                **{
                    c: str(getattr(row, c)) if getattr(row, c) is not None else None
                    for c in lobbying.MONEY_COLUMNS
                },
            )
        )
    return reports


def _association_names(db, pair, q, represented):
    """Only read distinct alternate spellings for a typed name."""
    aliases = defaultdict(set)
    if q:
        a = m.LobbyistAssociation
        for key, name in db.execute(
            select(a.entity_id, a.principal_name)
            .where(a.snapshot_id == pair.lobbyist_snapshot_id)
            .distinct()
        ):
            aliases[str(key)].add(name)
    names = lobbying._principal_names(pair, include_representation=True).c
    query = select(names.entity_id, names.name, names.represented)
    if represented:
        query = query.where(names.represented)
    for key, name, current in db.execute(query):
        if key and key.isdigit() and _matches(q, name, key, *aliases.get(key, ())):
            yield key, name, current


def directory(
    db,
    *,
    view,
    q="",
    year=None,
    sort="name",
    client_type="",
    industry="",
    reporting_status="",
    represented=False,
    limit=25,
    offset=0,
):
    if (
        sort == "documented"
        and view != "lobbyists"
        or sort == "spending"
        and view != "associations"
        or sort == "contributions"
        and view not in {"associations", "lobbyists"}
    ):
        raise HTTPException(422, "Unsupported sort for this directory")
    if view != "associations" and (
        client_type or industry or reporting_status or represented
    ):
        raise HTTPException(
            422, "Association filters require the association directory"
        )
    combined = year == "all"
    if combined and view != "associations":
        raise HTTPException(422, "Only association spending accepts year=all")
    if view == "lobbyists":
        _validate_donation_year(year)
    pair = _pair(db)
    data = {**lobbying._stamp(pair), "roster_observed_at": pair.roster_observed_at}
    q = q.strip()
    rows = []
    if view == "overview":
        result = overview_names(pair, q).subquery()
        page = (
            db.execute(
                select(result, func.count().over().label("total"))
                .order_by(result.c.title, result.c.key)
                .limit(limit)
                .offset(offset)
            )
            .mappings()
            .all()
        )
        total = page[0]["total"] if page else 0
        if offset and not page:
            total = db.scalar(select(func.count()).select_from(result))
        return dict(
            **data,
            year=year,
            total=total,
            next_offset=offset + limit if offset + limit < total else None,
            rows=[
                dict(
                    kind=r["role"],
                    id=r["registration"],
                    name=r["title"],
                    path=r["_path"],
                    source_url=r["_source"],
                )
                for r in page
            ],
        )
    if view != "associations":
        p = m.LobbyistRow
        people = {
            r.registration_number: r
            for r in db.execute(
                select(p.registration_number, p.name, p.formatted_name).where(
                    p.snapshot_id == pair.lobbyist_snapshot_id
                )
            )
        }
    if view == "lobbyists":
        gifts = lobbying_donations.annual_donations(
            db, pair.lobbyist_snapshot_id, include_current=True
        )
        summaries = lobbying_donations.donor_summaries(gifts, year)
        missing = lobbying_donations.summary({}, gifts.metadata["state"])
        data.update(_coverage(gifts, year))
        registration = lobbying.registration_query(q)
        for number, person in people.items():
            if (registration and number.lstrip("0") == registration) or _matches(
                q, person.name, person.formatted_name
            ):
                rows.append(
                    dict(
                        kind="lobbyist",
                        id=number,
                        name=person.name,
                        formatted_name=person.formatted_name,
                        path=_person_path(number),
                        **summaries.get(number, missing),
                    )
                )
        # Explain ranking coverage across the full filtered list before paging.
        available = gifts.metadata["state"] != "unavailable"
        data["finance"] = dict(
            **gifts.metadata,
            eligible_count=sum(r["contributions"] is not None for r in rows)
            if available
            else None,
            partial_count=sum(r["partial_contributions"] is not None for r in rows)
            if available
            else None,
        )
    if view == "registrations":
        a = m.LobbyistAssociation
        register = db.execute(
            select(
                a.registration_number, a.entity_id, a.principal_name, a.position
            ).where(a.snapshot_id == pair.lobbyist_snapshot_id)
        ).all()
        registration = lobbying.registration_query(q)
        for r in register:
            key = str(r.entity_id)
            person = people[r.registration_number]
            if (
                registration and r.registration_number.lstrip("0") == registration
            ) or _matches(q, person.name, person.formatted_name, r.principal_name, key):
                rows.append(
                    dict(
                        kind="registration",
                        id=f"{r.registration_number}:{r.position}",
                        registration_number=r.registration_number,
                        name=person.name,
                        path=_person_path(r.registration_number),
                        association=r.principal_name,
                        entity_id=key,
                        association_path=_association_path(key),
                        observed_at=pair.roster_observed_at,
                    )
                )
    if view == "associations":
        data["source_years"], latest, _ = lobbying.spending_coverage(db, pair)
        data["source_latest_year"] = latest
        if combined:
            year = None
            available = len(data["source_years"])
            summaries = lobbying_spending.summaries(db, pair, available)
        else:
            year = year or latest
            reports = _reports(db, pair, year)
        classes = lobbying.client_classifications()
        data["filters"] = lobbying.classification_options()
        amounts, data["finance"] = _account_amounts(db, year)
        for key, name, listed in _association_names(db, pair, q, represented):
            row = dict(
                kind="association",
                id=key,
                name=name,
                path=_association_path(key),
                represented=listed,
            )
            item = classes.get(key, {"type": "Other or unclassified", "industry": None})
            if (client_type and item["type"] != client_type) or (
                industry and item["industry"] != industry
            ):
                continue
            row.update(
                (summaries.get(key) or lobbying_spending.all_years([], available))
                if combined
                else _spending(reports[key]),
                classification=item,
                **amounts.get(
                    key,
                    dict(
                        contributions=None,
                        contribution_status="no_verified_account",
                    ),
                ),
            )
            if reporting_status and reporting_status != row["reporting_status"]:
                continue
            rows.append(row)

    def order(row):
        if sort == "documented":
            return (
                *lobbying_donations.documented_order(
                    row["contributions"], row["partial_contributions"]
                ),
                (row["name"] or "").casefold(),
                row["id"],
            )
        value = row.get(sort) if sort != "name" else None
        return (
            value is None,
            # Put unranked subtotals ahead of unavailable records, in name order.
            sort == "contributions"
            and value is None
            and row.get("partial_contributions") is None,
            -Decimal(value) if value is not None else 0,
            (row["name"] or "").casefold(),
            row["kind"],
            row["id"],
        )

    rows.sort(key=order)
    page = rows[offset : offset + limit]
    if combined and page:
        filings = _reports(db, pair, None, [row["id"] for row in page])
        for row in page:
            row["filings"] = filings[row["id"]]
    return dict(
        **data,
        year=year,
        total=len(rows),
        rows=page,
        next_offset=offset + limit if offset + limit < len(rows) else None,
    )


def _filings(db, keys):
    """Use the unique latest effective report. A special series requires row-specific evidence."""
    if not keys:
        return {}
    f = m.CampaignFinanceFiler
    r = m.CampaignFinanceFilingReport
    current = m.CampaignFinanceFilingCurrentSnapshot
    rows = db.execute(
        select(
            r.registration_number,
            r.filing_year,
            r.report_type,
            r.special_election,
            r.effective_amendment_index,
            r.cut_off_date,
            f.kind,
        )
        .join_from(
            r,
            f,
            (r.snapshot_id == f.snapshot_id)
            & (f.registration_number == r.registration_number),
        )
        .join(current, (current.snapshot_id == r.snapshot_id) & current.id.is_(True))
        .where(
            r.registration_number.in_({k[1] for k in keys}),
            r.filing_year.in_({k[0] for k in keys}),
        )
    )
    reports = defaultdict(list)
    for row in rows:
        key = (row.filing_year, row.registration_number)
        if key in keys:
            reports[key].append(row)
    links = {}
    current = lobbying_donations.last_completed_year() + 1
    for (year, number), records in reports.items():
        if any(r.special_election for r in records):
            continue
        end = (
            date(year, 12, 31)
            if year != current
            else max(
                (
                    r.cut_off_date
                    for r in records
                    if r.cut_off_date and r.cut_off_date.year == year
                ),
                default=None,
            )
        )
        latest = [r for r in records if r.cut_off_date == end]
        if end is None or len(latest) != 1:
            continue
        row = latest[0]
        if (
            row.kind in REPORT_TYPE_BY_KIND
            and row.effective_amendment_index is not None
        ):
            links[year, number] = (
                report_pdf_url(
                    row.kind,
                    number,
                    year,
                    row.report_type,
                    row.effective_amendment_index,
                    False,
                ),
                end,
            )
    return links


def _ranked(raw, groups, metadata, filings, year, documented=None):
    result = {
        **metadata,
        **lobbying_donations.summary(groups, metadata["state"], documented),
        "recipients": [],
    }
    if not lobbying_donations.same_source(raw, metadata):
        return {**result, **lobbying_donations.summary({}, "unavailable")}
    recipients = {}
    observed = {}
    for annual in raw["years"]:
        y = annual["year"]
        if (
            y is not None
            and not 2015 <= y <= lobbying_donations.last_completed_year() + 1
        ) or (year and year != y):
            continue
        for committee in annual["committees"]:
            number = committee["registration_number"]
            key = y, number
            if y is None:
                # Never guess the year for a payment link, even if it is dated.
                observed[key] = None
                result.update(contributions=None, contribution_status="incomplete")
                continue
            if not number or number == "0":
                # Leave other recipients inspectable while withholding the total.
                observed[key] = None
                result.update(
                    contributions=None,
                    contribution_status="incomplete",
                    recipient_count=None,
                )
                continue
            recipient = recipients.setdefault(
                number,
                dict(
                    registration_number=number,
                    name=committee["name"],
                    kind=committee.get("kind"),
                    recipient_type=committee.get("recipient_type"),
                    registered_office=committee.get("registered_office"),
                    registered_district=committee.get("registered_district"),
                    payments=[],
                    amount=None,
                    partial_amount=None,
                ),
            )
            paid = Decimal(0)
            for payment in committee["payments"]:
                if paid is not None:
                    paid = (
                        paid + Decimal(payment["amount"])
                        if payment["amount"] is not None
                        else None
                    )
                # A donor proved by a filing may have been filed as an individual.
                # Let the committee lookup locate the actual tab by record ID.
                target = urlencode(
                    dict(
                        year=y,
                        release_id=raw["release_id"],
                        record_number=payment["record_number"],
                    )
                )
                url, cutoff = filings.get(key, (None, None))
                start = printed_period_start_for_end(cutoff) if cutoff else None
                if (
                    not payment.get("received_on")
                    or not start
                    or not start <= payment["received_on"] <= cutoff
                ):
                    url = None
                recipient["payments"].append(
                    {
                        **{
                            field: payment.get(field)
                            for field in (
                                "record_number",
                                "amount",
                                "received_on",
                                "excluded_date",
                                "in_kind",
                                "identity_basis",
                            )
                        },
                        "year": y,
                        "filing_url": url,
                        "filing_status": (
                            "year_end_report"
                            if cutoff == date(y, 12, 31)
                            else "interim_report"
                        )
                        if url
                        else "no_unique_report",
                        "filing_through": cutoff if url else None,
                        "transaction_api": f"/api/v1/finance/committees/{quote(number, safe='')}/payment-groups?{target}&direction=received"
                        if committee["linkable"]
                        else None,
                        "path": f"/money/committees/{quote(number, safe='')}?{target}&tab=lobbyists"
                        if committee["linkable"]
                        else None,
                    }
                )
            observed[key] = paid
    if observed != groups:
        # Reconciliation can fail after an initially verified summary. Keep
        # independently documented signed rows visible as a subtotal only.
        result.update(
            contributions=None,
            partial_contributions=str(sum(documented.values(), Decimal(0)))
            if documented
            else None,
            contribution_status="incomplete",
        )
        if observed.keys() != groups.keys():
            result["recipient_count"] = None

    # Index once. A large donor can have hundreds of recipient-year pairs.
    def by_recipient(values):
        indexed = defaultdict(dict)
        for (y, reg), value in values.items():
            indexed[reg][y] = value
        return indexed

    verified = by_recipient(groups)
    itemized = by_recipient(observed)
    subtotals = by_recipient(documented or {})
    for reg, recipient in recipients.items():
        parts = verified[reg]
        if parts and None not in parts.values() and parts == itemized[reg]:
            recipient["amount"] = str(sum(parts.values(), Decimal(0)))
        elif reg in subtotals:
            recipient["partial_amount"] = str(sum(subtotals[reg].values(), Decimal(0)))
    result["recipients"] = sorted(
        recipients.values(),
        key=lambda r: (
            *lobbying_donations.documented_order(r["amount"], r["partial_amount"]),
            (r["name"] or "").casefold(),
            r["registration_number"],
        ),
    )
    return result


def person_profile(db, number, year=None, history_offset=0):
    _validate_donation_year(year)
    pair = _pair(db)
    person = lobbying.lobbyist(db, pair, number, show_partial=True)
    if person["state"] == "not_registered_today":
        raise HTTPException(404, "Lobbyist not on the current register")
    raw = person.pop("contributions")
    gifts = lobbying_donations.annual_donations(
        db,
        pair.lobbyist_snapshot_id,
        include_current=True,
        registration=number,
    )
    groups = lobbying_donations.groups_by_donor(gifts.by_recipient, year)[number]
    documented = lobbying_donations.groups_by_donor(
        gifts.documented_by_recipient, year
    )[number]
    person["contributions"] = _ranked(
        raw, groups, gifts.metadata, _filings(db, groups), year, documented
    )
    person["contributions"].update(
        lobbying_donations.donor_profile_summary(gifts, number, raw)
    )
    person["year"] = year
    person.update(_coverage(gifts, year))
    for item in person["principals"]["rows"]:
        item.update(
            path=_association_path(item["entity_id"]),
            linkable=True,
            observed_at=pair.roster_observed_at,
        )
    person["past_organizations"] = lobbying_registration_history.observations(
        db, number, principal=False, offset=history_offset, limit=50
    )
    history = person["past_organizations"]["rows"]
    if history:
        # Past roster observations can name organizations absent from both
        # currently published sources. Never link those rows to a 404.
        names = lobbying._principal_names(pair).c
        available = set(
            db.scalars(
                select(names.entity_id).where(
                    names.entity_id.in_({str(r["entity_id"]) for r in history})
                )
            )
        )
        for item in history:
            item["path"] = (
                _association_path(item["entity_id"])
                if str(item["entity_id"]) in available
                else None
            )
    person["activity"] = lobbying_activity.read(registration=number)["rows"]
    return person


# A program reference does not establish account ownership for any year.
# Add owned accounts only with source proof for the specific filing year.
OWNED_ACCOUNTS: dict[tuple[str, int], dict[str, str]] = {}
PROGRAMS = {
    "444": (
        ("70001", "Minnesota Chamber Leadership Fund PAC", "affiliated_pac"),
        ("41047", "Pro Jobs Majority", "related_program"),
    )
}


def _account_amounts(db, year):
    if year is None:
        # Never project an ownership finding onto a different filing year.
        parts = defaultdict(list)
        source = None
        for y in sorted({y for _, y in OWNED_ACCOUNTS}):
            annual, source = _account_amounts(db, y)
            for key, fields in annual.items():
                parts[key].append(fields["contributions"])
        return {
            key: dict(contributions=None, contribution_status="incomplete")
            if None in values
            else dict(
                contributions=str(sum(map(Decimal, values), Decimal(0))),
                contribution_status="reported",
            )
            for key, values in parts.items()
        }, source
    accounts = {
        key: regs for (key, y), regs in OWNED_ACCOUNTS.items() if y == year and regs
    }
    if not accounts:
        return {}, None
    withheld = {
        key: dict(contributions=None, contribution_status="unavailable")
        for key in accounts
    }
    try:
        release = committee_finance.current_release(db)
    except ReleaseNoLongerHeld:
        return withheld, None
    if not release:
        return withheld, None
    e = m.CampaignFinanceExpenditureRow
    source = release.expenditures
    held = e.snapshot_id == source.snapshot_id
    if db.scalar(select(func.count()).select_from(e).where(held)) != source.row_count:
        return withheld, None
    numbers = {n for regs in accounts.values() for n in regs}
    # The bulk file can contain superseded rows. Only rank an account whose
    # current filed spending comparison agrees through the complete filing year.
    check = m.CampaignFinanceStatedSpending
    filings = m.CampaignFinanceFilingCurrentSnapshot
    totals = dict(
        db.execute(
            select(e.committee_reg_num, func.sum(e.amount))
            .join(
                check,
                (check.snapshot_id == e.snapshot_id)
                & (check.registration_number == e.committee_reg_num)
                & (check.filing_year == e.year),
            )
            .join(
                filings,
                (check.filings_snapshot_id == filings.snapshot_id)
                & filings.id.is_(True),
            )
            .where(
                held,
                e.year == year,
                e.type == TRANSFER_EXPENDITURE_TYPE,
                e.committee_reg_num.in_(numbers),
                check.status == m.CampaignFinanceStatedSpendingStatus.agrees,
                check.self_test == "passed",
                check.cut_off_date == date(year, 12, 31),
                func.abs(check.stated_itemized - check.ours_itemized)
                <= Decimal("0.01"),
            )
            .group_by(e.committee_reg_num)
            .having(
                func.count() == func.count(e.amount),
                func.count() == func.count(e.transaction_date),
                func.min(e.transaction_date) >= date(year, 1, 1),
                func.max(e.transaction_date) <= date(year, 12, 31),
            )
        ).all()
    )
    result = {}
    for key, regs in accounts.items():
        if all(n in totals and proof for n, proof in regs.items()):
            result[key] = dict(
                contributions=str(sum((totals[n] for n in regs), Decimal(0))),
                contribution_status="reported",
            )
        else:
            result[key] = dict(contributions=None, contribution_status="incomplete")
    return result, dict(
        release_id=str(release.id),
        source_url=source.source_url,
        copied_at=release.copied_at(source.dataset),
    )


def _account(number, year, role, proof, name=None):
    # ReaderSources projects links by key. A verified account's document
    # must pass through the same checks as all other source URLs.
    if (
        role == "owned"
        and isinstance(proof, str)
        and proof.startswith(("https://", "http://", "/"))
    ):
        proof = {"source_url": proof}
    # Use the committee's existing grouped reads and permission-checked invoice links.
    root = f"/api/v1/finance/committees/{quote(number, safe='')}"
    return dict(
        registration_number=number,
        name=name,
        relationship=role,
        proof=proof,
        path=f"/money/committees/{quote(number, safe='')}"
        + (f"?year={year}" if year else ""),
        documented_flow="/api/v1/finance/investigations/filing-flow/pro-jobs-majority"
        if number == "41047" and year == 2022
        else None,
        received=f"{root}/payment-groups?year={year}&direction=received"
        if year and year >= 2015
        else None,
        made=f"{root}/payment-groups?year={year}&direction=made&tab=made"
        if year and year >= 2015
        else None,
        expenses=f"{root}/payments?year={year}&direction=made"
        if year and year >= 2015
        else None,
    )


def association_profile(db, entity_id, year=None, history_offset=0):
    pair = _pair(db)
    key = str(entity_id)
    record = lobbying.principal(db, pair, entity_id)
    people = record["lobbyists"]["rows"]
    if not record["name"] and not people:
        raise HTTPException(404, "Association unavailable in this release")
    if not record["name"]:
        record["name"] = people[0]["principal_name_as_listed"]
    for person in people:
        person["path"] = _person_path(person["registration_number"])
        person["observed_at"] = pair.roster_observed_at
    combined = year == "all"
    year = None if combined else year or record["source_latest_year"]
    record["year"] = year
    record["annual"] = (
        lobbying_spending.all_years(
            record["spending"]["rows"],
            len(record["source_years"]),
        )
        if combined
        else _spending([r for r in record["spending"]["rows"] if r["year"] == year])
    )
    record["classification"] = lobbying.client_classifications().get(
        key, {"type": "Other or unclassified", "industry": None}
    )
    record["past_lobbyists"] = lobbying_registration_history.observations(
        db, key, principal=True, offset=history_offset, limit=50
    )
    history = record["past_lobbyists"]["rows"]
    if history:
        roster = m.LobbyistRow
        available = set(
            db.scalars(
                select(roster.registration_number).where(
                    roster.snapshot_id == pair.lobbyist_snapshot_id,
                    roster.registration_number.in_(
                        {r["registration_number"] for r in history}
                    ),
                )
            )
        )
        for item in history:
            item["path"] = (
                _person_path(item["registration_number"])
                if item["registration_number"] in available
                else None
            )
    record["activity"] = [
        r for r in lobbying_activity.read()["rows"] if str(r["entity_id"]) == key
    ]
    owned = OWNED_ACCOUNTS.get((key, year), {})
    accounts = [_account(n, year, "owned", proof) for n, proof in owned.items()]
    if combined:
        accounts = [
            dict(_account(n, y, "owned", proof), year=y)
            for (entity, y), regs in sorted(OWNED_ACCOUNTS.items(), reverse=True)
            if entity == key
            for n, proof in regs.items()
        ]
    related = [
        _account(n, year, role, "https://www.mnchamber.com/your-voice/elections", name)
        for n, name, role in PROGRAMS.get(key, ())
    ]
    for n, proof in finance_role_records.catalog()["fund_connections"].items():
        if str(proof["principal_id"]) == key and n not in owned:
            related.append(
                _account(
                    n,
                    year,
                    "related_fund",
                    finance_role_records.fund_connection(n),
                    proof["fund"],
                )
            )
    amounts, source = _account_amounts(db, year)
    explanation = None
    if not accounts:
        explanation = (
            "No verified campaign account for this organization."
            if combined
            else "No verified campaign account for this organization and year."
        )
    elif amounts[key]["contribution_status"] != "reported":
        explanation = "The available records do not establish a complete itemized contribution total."
    record["campaign"] = dict(
        accounts=accounts,
        related=related,
        source=source,
        **amounts.get(
            key, dict(contributions=None, contribution_status="no_verified_account")
        ),
        explanation=explanation,
    )
    return record
