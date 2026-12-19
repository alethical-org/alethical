"""Annual held contribution sums supported by recipient or donor-specific proof.

A known unresolved donor record withholds the whole annual amount. Official
report evidence can establish a held row's identity without changing its source.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from alethical.api.services.committee_finance import current_release
from alethical.api.services.lobbyist_donation_evidence import active_evidence
from alethical.db import models as schema
from alethical.pipeline.campaign_finance_filings import pinned_memo
from alethical.pipeline.campaign_finance_reader import ReleaseNoLongerHeld


def local_date() -> date:
    return datetime.now(ZoneInfo("America/Chicago")).date()


def last_completed_year() -> int:
    return local_date().year - 1


@dataclass(frozen=True)
class DonationYears:
    metadata: dict
    # A key with None has records, but cannot support an amount. No key means no
    # matching records, and must never be treated as a recorded zero.
    amounts: dict[tuple[str, int], Decimal | None]
    by_recipient: dict[tuple[str, int | None, str | None], Decimal | None] = field(
        default_factory=dict
    )

    # Signed itemized rows with known identities. Never used for verified rankings.
    documented_by_recipient: dict[tuple[str, int, str], Decimal] = field(
        default_factory=dict
    )


def summary(groups, state, documented=None):
    """Verified amount or an explicitly separate subtotal, never an inferred zero."""
    if state == "unavailable" or not groups:
        return dict(
            contributions=None,
            partial_contributions=None,
            recipient_count=None,
            contribution_status=(
                "unavailable" if state == "unavailable" else "no_matching_records"
            ),
        )
    recipients = {recipient for _, recipient in groups}
    count = len(recipients) if all(r and r != "0" for r in recipients) else None
    incomplete = count is None or any(
        y is None or amount is None for (y, _), amount in groups.items()
    )
    return dict(
        contributions=None if incomplete else str(sum(groups.values(), Decimal(0))),
        partial_contributions=str(sum(documented.values(), Decimal(0)))
        if incomplete and documented
        else None,
        recipient_count=count,
        contribution_status="incomplete" if incomplete else "reported",
    )


def groups_by_donor(source, year):
    result = defaultdict(dict)
    for (number, filing_year, recipient), amount in source.items():
        if year is None or filing_year == year:
            result[number][filing_year, recipient] = amount
    return result


def donor_summaries(gifts, year=None):
    """Group by registration before paging, counting recipient IDs once across years."""
    documented = groups_by_donor(gifts.documented_by_recipient, year)
    return {
        number: summary(groups, gifts.metadata["state"], documented.get(number))
        for number, groups in groups_by_donor(gifts.by_recipient, year).items()
    }


def documented_order(verified, partial):
    """Compare exact signed amounts. Missing comes last, verified wins equal amounts."""
    value = verified if verified is not None else partial
    return (
        value is None,
        -Decimal(value) if value is not None else 0,
        verified is None,
    )


def same_source(raw, metadata):
    return (
        raw["state"] != "unavailable"
        and metadata["state"] != "unavailable"
        and raw["release_id"] == metadata["release_id"]
        and raw.get("evidence_id") == metadata.get("evidence_id")
    )


def donor_profile_summary(gifts, number, raw=None):
    """The persistent all-years header and filing-year choices use one source."""
    state = gifts.metadata["state"]
    if raw is not None and not same_source(raw, gifts.metadata):
        return dict(all_years=summary({}, "unavailable"), annual_summaries=[])
    groups = groups_by_donor(gifts.by_recipient, None)[number]
    documented = groups_by_donor(gifts.documented_by_recipient, None)[number]
    if raw is not None:
        # Reject a verified rollup if the corresponding itemization cannot reproduce it.
        observed = {}
        through = last_completed_year() + 1
        for annual in raw["years"]:
            year = annual["year"]
            if year is None or not 2015 <= year <= through:
                continue
            for committee in annual["committees"]:
                key = (year, committee["registration_number"])
                amounts = [p["amount"] for p in committee["payments"]]
                observed[key] = (
                    sum(map(Decimal, amounts), Decimal(0))
                    if amounts and None not in amounts
                    else None
                )
        for key in groups.keys() | observed.keys():
            if key not in observed or key not in groups or groups[key] != observed[key]:
                groups[key] = None
    yearly = defaultdict(dict)
    partial = defaultdict(dict)
    for key, value in groups.items():
        if key[0] is not None:
            yearly[key[0]][key] = value
    for key, value in documented.items():
        partial[key[0]][key] = value
    return dict(
        all_years=summary(groups, state, documented),
        annual_summaries=[
            dict(year=y, **summary(yearly[y], state, partial[y]))
            for y in sorted(yearly, reverse=True)
        ],
    )


def proof_associations(evidence, registration=None):
    """A payment must have one donor, one filing year and one recipient.

    Check conflicting assignments across donors before narrowing a profile query.
    """
    claims = {}
    if not evidence:
        return claims
    seen = set()
    conflicting = set()
    for recipient in evidence["recipients"]:
        for donor, proof in recipient["donors"].items():
            key = (donor, recipient["year"], recipient["registration_number"])
            # Two proofs for one donor/recipient/year could otherwise replace
            # one another in the ranking while the profile lists both sets.
            if key in seen:
                conflicting.add(key)
            seen.add(key)
            if proof["status"] != "agrees":
                continue
            for number in proof["row_numbers"]:
                claims[number] = key if number not in claims else None
    return {
        n: key
        for n, key in claims.items()
        if key
        and key not in conflicting
        and (registration is None or key[0] == registration)
    }


def matches_proof(row, key, today):
    return (
        key[2] not in (None, "", "0")
        and row.recipient_reg_num == key[2]
        and row.year == key[1]
        and row.amount is not None
        and row.receipt_date is not None
        and row.receipt_date.year == row.year
        and row.receipt_date <= today
    )


def read_evidence(db, source):
    """Reuse the proof artifact only inside this request's repeatable read."""
    memo = pinned_memo(db)
    key = ("lobbying_evidence", source.snapshot_id, source.row_count)
    if memo is not None and key in memo:
        return memo[key]
    evidence = active_evidence(db, source.snapshot_id, source.row_count)
    if memo is not None:
        memo[key] = evidence
    return evidence


def rows_are_held(db, source):
    """Verify the snapshot once per pinned transaction. Never trust a response flag."""
    memo = pinned_memo(db)
    key = ("lobbying_rows_held", source.snapshot_id, source.row_count)
    if memo is not None and key in memo:
        return memo[key]
    gifts = schema.CampaignFinanceContributionRow
    held = (
        db.scalar(
            select(func.count())
            .select_from(gifts)
            .where(gifts.snapshot_id == source.snapshot_id)
        )
        == source.row_count
    )
    if memo is not None:
        memo[key] = held
    return held


def annual_donations(
    db: Session,
    lobbyist_snapshot_id: UUID,
    *,
    include_current: bool = False,
    registration: str | None = None,
) -> DonationYears:
    """Read one profile or aggregate all registered donors before paging."""
    unavailable = DonationYears(
        metadata={
            "state": "unavailable",
            "available_years": [],
            "release_id": None,
            "copied_at": None,
            "source_url": None,
        },
        amounts={},
    )
    try:
        release = current_release(db)
    except ReleaseNoLongerHeld:
        return unavailable
    if release is None:
        return unavailable
    gifts = schema.CampaignFinanceContributionRow
    # Comparisons were made against an immutable, complete snapshot. A partial
    # prune must not silently turn a previously supported amount into a smaller one.
    if not rows_are_held(db, release.contributions):
        return unavailable

    compared = schema.CampaignFinanceStatedSplit
    people = schema.LobbyistRow
    filing_pointer = schema.CampaignFinanceFilingCurrentSnapshot
    current_filings = (
        select(filing_pointer.snapshot_id)
        .where(filing_pointer.id.is_(True))
        .scalar_subquery()
    )
    today = local_date()
    final_year = last_completed_year()
    through_year = final_year + int(include_current)
    period = compared.cut_off_date == func.make_date(gifts.year, 12, 31)
    in_scope = gifts.year.between(2015, through_year)
    if include_current:
        # Keep undated records in finance all-years reads. A receipt date cannot
        # establish the missing filing year or make an overall sum complete.
        in_scope = or_(in_scope, gifts.year.is_(None))
        # Finance research also shows itemized payments in the open filing year.
        # Every payment must still fit the period compared to the filed statement.
        period = or_(
            and_(gifts.year <= final_year, period),
            and_(
                gifts.year == through_year,
                compared.cut_off_date.between(
                    func.make_date(through_year, 1, 1),
                    today,
                ),
                gifts.receipt_date >= func.make_date(through_year, 1, 1),
            ),
        )
    supported = func.coalesce(
        and_(
            gifts.amount.is_not(None),
            gifts.recipient_reg_num.not_in(("", "0")),
            # The completed-year API follows the filed source year even for
            # an earlier payment. New filing-scope rankings require in-year dates.
            or_(
                not include_current,
                gifts.receipt_date.is_(None),
                gifts.receipt_date >= func.make_date(gifts.year, 1, 1),
            ),
            compared.filings_snapshot_id == current_filings,
            compared.status == schema.CampaignFinanceStatedSplitStatus.agrees,
            compared.self_test == "passed",
            period,
            func.abs(compared.stated_itemized - compared.ours_itemized)
            <= Decimal("0.01"),
            or_(
                gifts.receipt_date.is_(None),
                gifts.receipt_date <= compared.cut_off_date,
            ),
        ),
        False,
    )
    evidence = read_evidence(db, release.contributions)
    # Group the small lobbyist-only slice before joining the roster. Joining
    # raw gifts first can scan unrelated contributors in registration order.
    totals = (
        select(
            gifts.contrib_reg_num,
            gifts.year,
            gifts.recipient_reg_num,
            func.sum(gifts.amount).label("amount"),
            func.count().label("row_count"),
            func.sum(gifts.amount)
            .filter(
                or_(
                    gifts.receipt_date.is_(None),
                    and_(
                        gifts.receipt_date <= today,
                        gifts.receipt_date.between(
                            func.make_date(gifts.year, 1, 1),
                            func.make_date(gifts.year, 12, 31),
                        ),
                    ),
                )
            )
            .label("documented"),
            func.bool_and(supported).label("supported"),
        )
        .outerjoin(
            compared,
            and_(
                compared.snapshot_id == gifts.snapshot_id,
                compared.registration_number == gifts.recipient_reg_num,
                compared.filing_year == gifts.year,
            ),
        )
        .where(
            gifts.snapshot_id == release.contributions.snapshot_id,
            *(
                (gifts.contrib_reg_num == registration,)
                if registration is not None
                else ()
            ),
            gifts.contrib_type == "Lobbyist",
            gifts.receipt_type == "Contribution",
            in_scope,
        )
        .group_by(gifts.contrib_reg_num, gifts.year, gifts.recipient_reg_num)
        .subquery()
    )
    rows = db.execute(
        select(totals).join(
            people,
            and_(
                people.snapshot_id == lobbyist_snapshot_id,
                people.registration_number == totals.c.contrib_reg_num,
            ),
        )
    )
    # Read each grouped row once. A directory can contain thousands of donor,
    # year and recipient tuples. Row counts are only needed for active proofs.
    groups = {}
    documented = {}
    held_counts = {}
    for donor, year, recipient, amount, count, subtotal, verified in rows:
        key = (donor, year, recipient)
        groups[key] = amount if verified else None
        if (
            subtotal is not None
            and year is not None
            and recipient not in (None, "", "0")
        ):
            documented[key] = subtotal
        if evidence is not None:
            held_counts[key] = count
    unproved = set()
    if evidence is not None:
        people_numbers = set(
            db.scalars(
                select(people.registration_number).where(
                    people.snapshot_id == lobbyist_snapshot_id,
                    *(
                        (people.registration_number == registration,)
                        if registration is not None
                        else ()
                    ),
                )
            )
        )
        # Sum unchanged held rows, not a total supplied by the evidence artifact.
        numbers = proof_associations(evidence, registration)
        values = (
            {
                row.row_number: row
                for row in db.execute(
                    select(
                        gifts.row_number,
                        gifts.amount,
                        gifts.receipt_date,
                        gifts.year,
                        gifts.recipient_reg_num,
                        gifts.receipt_type,
                        gifts.contrib_reg_num,
                        gifts.contrib_type,
                    ).where(
                        gifts.snapshot_id == release.contributions.snapshot_id,
                        gifts.row_number.in_(numbers),
                    )
                ).all()
            }
            if numbers
            else {}
        )
        withheld = {
            (r["year"], r["registration_number"])
            for r in evidence.get("withheld_recipients", [])
        }
        # Withhold superseded committee comparisons. A newer, complete
        # donor-specific proof below can independently support the held rows.
        for key in groups:
            if key[1:] in withheld:
                groups[key] = None
        for recipient in evidence["recipients"]:
            year = recipient["year"]
            if not 2015 <= year <= through_year:
                continue
            for donor, proof in recipient["donors"].items():
                if donor not in people_numbers:
                    continue
                row_numbers = proof["row_numbers"]
                key = (donor, year, recipient["registration_number"])
                supported = (
                    proof["status"] == "agrees"
                    and recipient["registration_number"] not in (None, "", "0")
                    and bool(row_numbers)
                    and len(set(row_numbers)) == len(row_numbers)
                    and all(
                        number in values
                        and numbers[number] == key
                        and (
                            (
                                values[number].contrib_reg_num == donor
                                and values[number].contrib_type == "Lobbyist"
                            )
                            or (
                                not values[number].contrib_reg_num
                                and values[number].contrib_type
                                in {"Individual", "Lobbyist"}
                            )
                        )
                        and matches_proof(values[number], key, today)
                        and values[number].receipt_type == "Contribution"
                        for number in row_numbers
                    )
                )
                # A proof containing only missing-ID rows adds distinct payments
                # to an independently reconciled group. A proof that claims any
                # direct rows must cover every one, even if omitted rows net to 0.
                amount = None
                if supported:
                    direct = sum(bool(values[n].contrib_reg_num) for n in row_numbers)
                    proven = sum((values[n].amount for n in row_numbers), Decimal(0))
                    if direct == held_counts.get(key, 0):
                        amount = proven
                    elif direct == 0 and groups.get(key) is not None:
                        amount = groups[key] + proven
                if amount is None and key not in groups:
                    unproved.add(key)
                groups[key] = amount
                if amount is not None:
                    documented[key] = amount
        # Previously proved missing-ID rows remain known even when a newer report
        # cannot be read. Losing the proof must not publish a smaller partial amount.
        for unresolved in evidence.get("unresolved_donors", []):
            donor = unresolved["donor_registration_number"]
            year = unresolved["year"]
            if donor in people_numbers and 2015 <= year <= through_year:
                key = (donor, year, unresolved["recipient_registration_number"])
                unproved.add(key)
                groups[key] = None
    amounts: dict[tuple[str, int], Decimal | None] = {}
    for (donor, year, _), amount in groups.items():
        if year is None:
            continue
        key = (donor, year)
        if amount is None or (key in amounts and amounts[key] is None):
            amounts[key] = None
        else:
            amounts[key] = (amounts.get(key) or Decimal(0)) + amount
    return DonationYears(
        metadata={
            "state": "reported",
            "available_years": sorted(
                {
                    year
                    for (_, year), amount in amounts.items()
                    if include_current or amount is not None
                },
                reverse=True,
            ),
            "release_id": str(release.id),
            "copied_at": release.copied_at(release.contributions.dataset),
            "source_url": release.contributions.source_url,
            "evidence_id": evidence["id"] if evidence else None,
            "evidence_checked_at": evidence["checked_at"] if evidence else None,
        },
        amounts=amounts,
        documented_by_recipient=documented,
        # A missing amount still has a countable recipient when held rows
        # identify both parties. An unresolved donor match is not a receipt.
        by_recipient={
            (
                donor,
                year,
                None if (donor, year, recipient) in unproved else recipient,
            ): amount
            for (donor, year, recipient), amount in groups.items()
        }
        if unproved
        else groups,
    )
