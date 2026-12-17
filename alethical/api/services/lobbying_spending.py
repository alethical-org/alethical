"""Compare reported years without converting missing filings into zero spending."""

from collections import Counter
from decimal import Decimal


def all_years(rows, available_years):
    from alethical.api.services.lobbying import MONEY_COLUMNS

    counts = Counter(row["year"] for row in rows)
    supported = [
        Decimal(row["total_spent"])
        for row in rows
        if row["year"] is not None
        and counts[row["year"]] == 1
        and row["total_spent"] is not None
    ]
    reported = any(row.get(col) is not None for row in rows for col in MONEY_COLUMNS)
    return summary(
        len(rows),
        len(supported),
        available_years,
        reported,
        sum(supported, Decimal(0)),
        rows,
    )


def summary(records, years, available, reported, total, filings):
    amount = None
    if not records:
        explanation = "No spending report in the published years."
    elif not reported:
        explanation = "The spending fields are blank."
    elif records != years or not years:
        explanation = "A year has multiple records or lacks an annual total. Review the individual filings."
    else:
        amount = str(total)
        explanation = (
            f"Totals reported for {years} of {available} years. Missing years are excluded."
            if years < available
            else None
        )
    return dict(
        reporting_status="reported" if reported else "missing",
        spending=amount,
        reported_years=years,
        available_years=available,
        explanation=explanation,
        filings=filings,
    )


def source_years(db, pair):
    from sqlalchemy import select
    from alethical.db.models import LobbyingExpenditureRow as e

    return list(
        db.scalars(
            select(e.report_year)
            .where(
                e.snapshot_id == pair.expenditure_snapshot_id,
                e.report_year.is_not(None),
            )
            .distinct()
            .order_by(e.report_year.desc())
        )
    )


def summaries(db, pair, available):
    """Group in SQL. Load individual filings only for the visible page."""
    from sqlalchemy import func, or_, select
    from alethical.api.services.lobbying import MONEY_COLUMNS
    from alethical.db.models import LobbyingExpenditureRow as e

    amounts = or_(*(getattr(e, k).is_not(None) for k in MONEY_COLUMNS))
    annual = (
        select(
            e.entity_id,
            e.report_year,
            func.count().label("records"),
            func.count().filter(amounts).label("reported"),
            func.sum(e.total_spent).label("total"),
        )
        .where(e.snapshot_id == pair.expenditure_snapshot_id)
        .group_by(e.entity_id, e.report_year)
        .subquery()
    ).c
    valid = (
        (annual.records == 1)
        & annual.report_year.is_not(None)
        & annual.total.is_not(None)
    )
    result = db.execute(
        select(
            annual.entity_id,
            func.sum(annual.records),
            func.count().filter(valid),
            func.sum(annual.reported),
            func.sum(annual.total).filter(valid),
        ).group_by(annual.entity_id)
    )
    return {
        key: summary(records, years, available, reported, total, [])
        for key, records, years, reported, total in result
    }
