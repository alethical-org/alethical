"""Individual cash by ZIP-derived state for one checked candidate committee-year.

These are the current bulk file's calendar-year rows, like the named donor list.
They are not a reconstruction of the particular report used for the split check.
The reference maps ZIPs, not people: a printed name can occur in multiple states.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import text
from alethical.pipeline.campaign_finance_check_identity import READER_PREDICATE
from sqlalchemy.orm import Session

from alethical.pipeline import campaign_finance_reader as reader
from alethical.pipeline.campaign_finance_reader import Release
from alethical.api.services.zip_state_reference import load_zip_state_reference


@dataclass(frozen=True)
class DonorStateAmounts:
    names: int
    cash_total: Decimal


@dataclass(frozen=True)
class DonorStateRow(DonorStateAmounts):
    state: str


@dataclass(frozen=True)
class DonorStateSummary:
    minnesota: DonorStateAmounts
    other_states: DonorStateAmounts
    unknown: DonorStateAmounts


@dataclass(frozen=True)
class DonorStates:
    state: str
    year: int
    rows: tuple[DonorStateRow, ...]
    summary: DonorStateSummary
    reference: dict[str, str]


def donor_states(
    db: Session, release: Release, registration_number: str, year: int
) -> DonorStates | None:
    result = donor_state_evidence(db, release, registration_number, year)
    return result[0] if result else None


def donor_state_evidence(
    db: Session, release: Release, registration_number: str, year: int
) -> tuple[DonorStates, dict[str, int]] | None:
    """Derive dollars, printed names and underlying cash-row counts in one checked read."""
    reference = load_zip_state_reference()
    if reference is None:
        return None
    params = {
        "snapshot": release.contributions.snapshot_id,
        "registration": registration_number,
        "year": year,
        "legacy_pair": release.contributions.checks is None,
        "paired_filings": release.contributions.filing_snapshot_id,
    }
    # The eligibility test and the rows in 1 statement (18 Sep 2026): the test is a
    # 1-row derived table, and the rows are a lateral read that runs only where it is
    # true. So the answer is 1 row saying "not eligible", 1 row saying "eligible, no
    # rows", or the rows themselves -- and each is told apart below by exactly the
    # column that carries it, never by counting.
    answer = db.execute(
        text(f"""
            SELECT eligible.ok, held.contributor, held.contrib_zip, held.cash,
                   held.unreadable, held.cash_rows
              FROM (
                SELECT EXISTS (
                  SELECT 1
                    FROM cf_filing_current current_copy
                    JOIN cf_filing filing ON filing.snapshot_id = current_copy.snapshot_id
                    JOIN cf_stated_split verdict
                      ON verdict.filings_snapshot_id = filing.snapshot_id
                     AND verdict.registration_number = filing.registration_number
                     AND verdict.filing_year = filing.filing_year
                   WHERE current_copy.id IS TRUE
                     AND filing.registration_number = :registration
                     AND filing.filing_year = :year
                     AND filing.filer_kind = 'candidate_committee'
                     AND extract(year FROM filing.reported_through) = :year
                     AND verdict.snapshot_id = :snapshot
                     AND (:legacy_pair OR filing.snapshot_id = :paired_filings)
                     AND {READER_PREDICATE.replace("OR reader_identity =", "OR verdict.reader_identity =")}
                   AND verdict.status = 'agrees'
                     AND verdict.cut_off_date = filing.reported_through
                     AND NOT EXISTS (
                         SELECT 1 FROM cf_filing_report report
                          WHERE report.snapshot_id = filing.snapshot_id
                            AND report.registration_number = filing.registration_number
                            AND report.filing_year = filing.filing_year
                            AND report.special_election IS TRUE
                     )
                ) AS ok
              ) eligible
              LEFT JOIN LATERAL (
                SELECT contributor, contrib_zip,
                       coalesce(sum(amount) FILTER (WHERE lower(in_kind) = 'no'), 0) AS cash,
                       count(*) FILTER (WHERE lower(in_kind) = 'no') AS cash_rows,
                       count(*) FILTER (
                           WHERE lower(coalesce(in_kind, '')) NOT IN ('yes', 'no')
                              OR (lower(in_kind) = 'no' AND amount IS NULL)
                       ) AS unreadable
                  FROM cf_contribution_row
                 WHERE eligible.ok
                   AND snapshot_id = :snapshot
                   AND recipient_reg_num = :registration
                   AND year = :year
                   AND contrib_type = 'Individual'
                   AND receipt_type = 'Contribution'
                 GROUP BY contributor, contrib_zip
              ) held ON TRUE
        """),
        params,
    ).all()
    if not answer or not answer[0].ok:
        return None
    # ``cash`` is coalesced inside the lateral read, so it is NULL only where the
    # read found no row at all.
    rows = [row for row in answer if row.cash is not None]
    if not rows:
        reader._refuse_if_rows_are_gone(db, release, reader.Dataset.contributions)
    cash: dict[str, Decimal] = {"unknown": Decimal(0)}
    names: dict[str, set[str]] = {"unknown": set()}
    summary_cash = dict.fromkeys(("minnesota", "other_states", "unknown"), Decimal(0))
    summary_names: dict[str, set[str]] = {key: set() for key in summary_cash}
    cash_rows = dict.fromkeys(summary_cash, 0)
    for row in rows:
        if row.unreadable:
            return None
        state = reference.state_for(row.contrib_zip) or "unknown"
        category = (
            "minnesota"
            if state == "MN"
            else ("unknown" if state == "unknown" else "other_states")
        )
        cash[state] = cash.get(state, Decimal(0)) + row.cash
        summary_cash[category] += row.cash
        cash_rows[category] += row.cash_rows
        state_names = names.setdefault(state, set())
        if row.contributor is not None:
            state_names.add(row.contributor)
            summary_names[category].add(row.contributor)
    return DonorStates(
        state="reported",
        year=year,
        rows=tuple(
            DonorStateRow(len(names[state]), cash[state], state)
            for state in sorted(cash, key=lambda state: (state == "unknown", state))
        ),
        summary=DonorStateSummary(
            **{
                category: DonorStateAmounts(len(summary_names[category]), total)
                for category, total in summary_cash.items()
            }
        ),
        reference=reference.public_metadata(),
    ), cash_rows
