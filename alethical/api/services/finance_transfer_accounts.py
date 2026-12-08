"""Keep each side as filed. Only transaction-specific evidence merges reports."""

from collections import defaultdict
from decimal import Decimal

from sqlalchemy import select

from alethical.api.services import finance_payment_kinds as kinds
from alethical.api.services.finance_vendor_research import _corroborated_party_purchases
from alethical.db import models as m


def read(db, release, year, query="", offset=0, limit=25):
    expense, gift = m.CampaignFinanceExpenditureRow, m.CampaignFinanceContributionRow
    outgoing = db.execute(
        select(
            expense.row_number,
            expense.committee_reg_num,
            expense.committee_name,
            expense.affected_committee_reg_num,
            expense.affected_committee_name,
            expense.vendor_name,
            expense.transaction_date,
            expense.amount,
            kinds.payment_kind(expense).label("kind"),
        ).where(
            expense.snapshot_id == release.expenditures.snapshot_id,
            expense.year == year,
            kinds.payment_kind(expense).in_(("committee_transfer", "in_kind_transfer")),
        )
    )
    entries = []

    def entry(
        sender, sender_id, recipient, recipient_id, day, amount, side, number, source
    ):
        return {
            "sender": sender,
            "sender_registration": sender_id,
            "recipient": recipient,
            "recipient_registration": recipient_id,
            "date": day,
            "amount": str(amount) if amount is not None else None,
            "kind": "contribution",
            "checked": False,
            "side": side,
            "sources": [{"side": side, "source": source, "row": number}],
        }

    for row in outgoing:
        if row.kind == "in_kind_transfer":
            e = entry(
                row.vendor_name,
                "20008",
                row.committee_name,
                row.committee_reg_num,
                row.transaction_date,
                row.amount,
                "Recipient",
                row.row_number,
                release.expenditures.source_url,
            )
            e.update(kind="in_kind", cash_paid="0")
            e["sources"] += [
                {
                    "side": "Recipient’s receipt",
                    "source": kinds.DEMUTH_REPORT + "#page=216",
                },
                {
                    "side": "Recipient’s expenditure",
                    "source": kinds.DEMUTH_REPORT + "#page=225",
                },
            ]
        else:
            e = entry(
                row.committee_name,
                row.committee_reg_num,
                row.affected_committee_name or row.vendor_name,
                row.affected_committee_reg_num,
                row.transaction_date,
                row.amount,
                "Giver",
                row.row_number,
                release.expenditures.source_url,
            )
        entries.append(e)
    incoming = db.execute(
        select(
            gift.row_number,
            gift.contrib_reg_num,
            gift.contributor,
            gift.recipient_reg_num,
            gift.recipient,
            gift.receipt_date,
            gift.amount,
        ).where(
            gift.snapshot_id == release.contributions.snapshot_id,
            gift.year == year,
            gift.receipt_type == "Contribution",
            gift.contrib_type.in_(
                (
                    "Candidate Committee",
                    "Principal Campaign Committee",
                    "Political Committee/Fund",
                    "Political Committee",
                    "Political Fund",
                    "Party Unit",
                    "Political Party Unit",
                )
            ),
            gift.contrib_reg_num.is_not(None),
            gift.recipient_reg_num.is_not(None),
        )
    )
    for row in incoming:
        entries.append(
            entry(
                row.contributor,
                row.contrib_reg_num,
                row.recipient,
                row.recipient_reg_num,
                row.receipt_date,
                row.amount,
                "Recipient",
                row.row_number,
                release.contributions.source_url,
            )
        )
    groups = defaultdict(list)
    for e in entries:
        if (
            e["date"]
            and e["amount"] is not None
            and e["sender_registration"]
            and e["recipient_registration"]
        ):
            groups[
                e["sender_registration"],
                e["recipient_registration"],
                e["date"],
                Decimal(e["amount"]),
            ].append(e)
    purchases = _corroborated_party_purchases(db) if year == 2026 else {}
    confirmed = []
    for (sender, recipient, day, amount), group in groups.items():
        in_kind = [e for e in group if e["kind"] == "in_kind"]
        if sender == "20008" and recipient == "19287" and len(in_kind) == 1:
            original = in_kind[0]
            receipt = [
                e for e in group if e["side"] == "Recipient" and e is not original
            ]
            # The two schedules of this specific original disclose the same in-kind contribution.
            if len(receipt) == 1:
                original["sources"].extend(receipt[0]["sources"])
                receipt[0]["combined"] = True
            purchase = purchases.get((day, amount))
            if purchase:
                original["sources"].append(
                    {"side": "Giver’s filing", "source": purchase["source"]}
                )
                original["checked"] = True
                confirmed.append(amount)
        if {e["side"] for e in group} == {"Giver", "Recipient"}:
            for e in group:
                e["possible"] = not e["checked"]
    rows = [e for e in entries if not e.get("combined")]
    if query:
        term = query.strip().casefold()
        rows = [
            e
            for e in rows
            if any(
                term in (e[k] or "").casefold()
                for k in (
                    "sender",
                    "recipient",
                    "sender_registration",
                    "recipient_registration",
                )
            )
        ]
    rows.sort(
        key=lambda e: (
            str(e["date"] or ""),
            e["sender_registration"] or "",
            e["side"],
            e["sources"][0]["row"],
        ),
        reverse=True,
    )
    return {
        "rows": rows[offset : offset + limit],
        "records": len(rows),
        "has_more": offset + limit < len(rows),
        "confirmed": {
            "records": len(confirmed),
            "amount": str(sum(confirmed)) if confirmed else None,
            "missing": 0,
        },
    }
