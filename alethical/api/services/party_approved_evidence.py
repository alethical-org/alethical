"""Keep candidate receipts and direct contributions beside, not inside, B2B totals."""

from collections import defaultdict
from hashlib import sha256
import json
from functools import lru_cache
from pathlib import Path

from sqlalchemy import or_, select
from sqlalchemy.orm import undefer

from alethical.db.approved_spending import ApprovedReport, ApprovedRow


@lru_cache(maxsize=1)
def _receipts():
    path = Path(__file__).resolve().parents[2] / "data" / "party_approved_receipts.json"
    return json.loads(path.read_text())


def signature(rows):
    """The multiset of filed vendor, date, purpose and money; preserve equal entries."""
    fields = sorted(
        (
            r.vendor,
            str(r.reported_date),
            r.purpose,
            str(r.paid.normalize()),
            str(r.unpaid.normalize()),
            str(r.total.normalize()),
        )
        for r in rows
    )
    return sha256(json.dumps(fields, ensure_ascii=False).encode()).hexdigest()


def related(db, reports, candidate):
    if not candidate or not reports:
        return []
    output = []
    eligible = defaultdict(list)
    for claim in _receipts():
        if claim["candidate"] == candidate:
            eligible[
                (
                    claim["payer"],
                    claim["year"],
                    claim["report_type"],
                    claim["amendment"],
                )
            ].append(claim)
    # Query the JSON once even on a statewide search. Loading the deferred
    # schedule of every party on separate round trips can take minutes.
    report_list = list(reports)
    eligible_ids = [
        f.id
        for f in report_list
        if (f.payer, f.year, f.report_type, f.amendment) in eligible
    ]
    for f in db.scalars(
        select(ApprovedReport)
        .options(undefer(ApprovedReport.support_rows))
        .where(
            ApprovedReport.id.in_([f.id for f in report_list]),
            or_(
                ApprovedReport.support_rows.contains([{"candidate": candidate}]),
                ApprovedReport.id.in_(eligible_ids),
                (ApprovedReport.support_state == "unavailable")
                & ApprovedReport.id.in_(
                    select(ApprovedRow.filing).where(ApprovedRow.candidate == candidate)
                ),
            ),
        )
        .order_by(ApprovedReport.payer, ApprovedReport.period_end, ApprovedReport.id)
    ):
        b2a = [
            {**r, "source": f"{f.source_url}#page={r['page']}"}
            for r in f.support_rows
            if r["candidate"] == candidate
        ]
        checked = []
        if f.special is False and eligible.get(
            (f.payer, f.year, f.report_type, f.amendment)
        ):
            saved = signature(
                db.scalars(
                    select(ApprovedRow).where(
                        ApprovedRow.filing == f.id, ApprovedRow.candidate == candidate
                    )
                )
            )
            for claim in eligible[(f.payer, f.year, f.report_type, f.amendment)]:
                if (
                    claim["schedule_signature"] == saved
                    and claim["period_start"] == str(f.period_start)
                    and claim["period_end"] == str(f.period_end)
                ):
                    checked.append(claim["receipt"])
        if b2a or checked or f.support_state == "unavailable":
            output.append(
                {
                    "filing": f.id,
                    "year": f.year,
                    "payer": f.payer,
                    "candidate": candidate,
                    "direct_contributions_state": f.support_state,
                    "direct_contributions": b2a,
                    "candidate_receipts": checked,
                    "scope": "Same committees and reporting period; each schedule keeps its own figures",
                }
            )
    return output
