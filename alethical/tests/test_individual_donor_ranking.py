"""Exercise the ranked public filings and their links with the same cases as the drawings."""

# ruff: noqa: F811 -- fixtures are injected under their import names

from decimal import Decimal
from urllib.parse import parse_qsl, urlsplit

from alethical.api.services import investigation_research as research
from alethical.db import models as m
from alethical.tests.finance_fixtures import finance_api, finance_db  # noqa: F401
from alethical.tests.test_identity_confirmations import board  # noqa: F401
from alethical.tests.test_identity_confirmations import (
    create,
    donor,
    gift,
    prints,
    DONOR,
)  # noqa: F401


def test_gift_forms_unknowns_and_refunds_are_counted_independently(finance_db, board):  # noqa: F811
    spelling = "Filed Example, Terry"
    scope = {"topic": "donors", "tab": "individuals", "year": 2026}
    for i, name, form, amt, typ, year in [
        (1, spelling, "No", "25", "Contribution", 2026),
        (2, spelling, "Yes", "12", "Contribution", 2026),
        (3, spelling, "Yes", None, "Contribution", 2026),
        (4, spelling, None, "3", "Contribution", 2026),
        (5, spelling, "No", "99", "Contribution Refund", 2026),
        (6, spelling, "No", "101", "Contribution", 2025),
        (7, "Filed Example, Ava", "No", "39", "Contribution", 2026),
    ]:
        finance_db.add(
            gift(
                board.contributions_snapshot_id,
                300 + i,
                contributor=name,
                in_kind=form,
                amount=Decimal(amt) if amt else None,
                receipt_type=typ,
                year=year,
                contrib_type="Individual",
            )
        )
    for i, name, purpose, amount, assoc in [
        (1, spelling, "Refund of contribution", "8", None),
        (2, spelling, "Refund of contribution", None, None),
        (3, spelling, "Refund for printing", "36", None),
        (4, spelling, "Refund of contribution", "99", "123"),
        (
            5,
            "Filed Example, Refund only",
            "Return of prior year contributions",
            "17",
            None,
        ),
    ]:
        finance_db.add(
            m.CampaignFinanceExpenditureRow(
                snapshot_id=board.expenditures_snapshot_id,
                row_number=300 + i,
                year=2026,
                vendor_name=name,
                purpose=purpose,
                affected_committee_reg_num=assoc,
                amount=Decimal(amount) if amount else None,
            )
        )
    finance_db.flush()
    page = research.read(finance_db, {**scope, "q": "Filed Example"})
    assert [r["title"] for r in page["findings"]] == [
        spelling,
        "Filed Example, Ava",
        "Filed Example, Refund only",
    ]
    top, other, only = page["findings"]
    for typed in ("Terry Filed Example", spelling):
        results = research.read(finance_db, {**scope, "q": typed})["findings"]
        assert [(r["id"], r["title"], r["fields"]) for r in results] == [
            (top["id"], spelling, top["fields"])
        ]
    facts = top["fields"]
    assert [
        Decimal(facts[k]) for k in ("total_giving", "cash", "in_kind_value", "refunds")
    ] == [40, 25, 12, 8]
    assert [
        facts[k]
        for k in (
            "records",
            "total_giving_missing",
            "in_kind_value_missing",
            "refunds_count",
            "refunds_missing",
            "unclassified_gifts",
        )
    ] == [4, 1, 1, 2, 1, 1]
    assert len({c["source_url"] for c in top["citations"]}) == 2
    assert other["fields"]["refunds_count"] == 0
    assert only["fields"]["records"] == 0 and only["fields"]["total_giving"] is None
    assert Decimal(only["fields"]["refunds"]) == 17
    args = dict(parse_qsl(urlsplit(only["path"]).query))
    assert (
        research.read(
            finance_db,
            {"topic": "donors", **{k: v for k, v in args.items() if k != "version"}},
            version=args["version"],
        )["total"]
        == 1
    )
    assert (
        research.read(
            finance_db, page["scope"], version=page["source_version"], freeze=True
        )["findings"]
        == page["findings"]
    )


def test_same_spelling_confirmation_covers_only_its_fingerprinted_gifts(
    finance_db, finance_api, board
):  # noqa: F811
    g = m.CampaignFinanceContributionRow
    for row in (
        finance_db.query(g)
        .filter_by(snapshot_id=board.contributions_snapshot_id, contributor=DONOR)
        .all()
    ):
        row.contrib_type, row.in_kind = "Individual", "No"
    finance_db.add(
        gift(
            board.contributions_snapshot_id,
            240,
            contrib_type="Individual",
            in_kind="No",
            amount=Decimal("55"),
        )
    )
    finance_db.add(
        m.CampaignFinanceExpenditureRow(
            snapshot_id=board.expenditures_snapshot_id,
            row_number=240,
            year=2026,
            purpose="Contribution refund",
            vendor_name=DONOR,
            amount=Decimal("5"),
        )
    )
    finance_db.flush()
    person = create(
        finance_api, "person", "Jordan Example", donor(board, [prints(finance_api)[31]])
    )
    page = research.read(
        finance_db, {"topic": "donors", "tab": "individuals", "year": 2026, "q": DONOR}
    )
    rows = page["findings"]
    assert len(rows) == 2
    confirmed, unresolved = rows
    assert confirmed["fields"]["person_id"] == person["id"] and confirmed[
        "path"
    ].startswith("/people/" + person["id"])
    assert (
        confirmed["fields"]["records"] == 2
        and Decimal(confirmed["fields"]["total_giving"]) == 500
    )
    assert not confirmed["fields"]["refunds_count"]
    assert (
        unresolved["fields"]["person_id"] is None
        and Decimal(unresolved["fields"]["refunds"]) == 5
    )
    assert (
        unresolved["fields"]["records"] == 1
        and Decimal(unresolved["fields"]["cash"]) == 55
    )
    args = dict(parse_qsl(urlsplit(unresolved["path"]).query))
    version = args.pop("version")
    history = research.read(finance_db, {"topic": "donors", **args}, version=version)
    assert (
        history["total"] == 1
        and Decimal(history["findings"][0]["fields"]["amount"]) == 55
    )

    # The unfiltered all-year ranking reads in file order. Its page and saved
    # rows must still split the confirmed gifts from the unconfirmed spelling.
    broad_scope = {"topic": "donors", "tab": "individuals"}
    broad = research.read(finance_db, broad_scope)
    all_years = research.read(finance_db, {**broad_scope, "q": DONOR})["findings"]
    facts_by_id = {r["id"]: r["fields"] for r in broad["findings"]}
    assert [r["id"] for r in all_years] == [confirmed["id"], unresolved["id"]]
    assert [facts_by_id[r["id"]] for r in all_years] == [r["fields"] for r in all_years]
    assert Decimal(facts_by_id[unresolved["id"]]["total_giving"]) == 155
    selected = research.read(
        finance_db,
        broad_scope,
        version=broad["source_version"],
        ids=[confirmed["id"], unresolved["id"]],
        freeze=True,
    )
    assert [r["fields"] for r in selected["findings"]] == [
        r["fields"] for r in all_years
    ]
