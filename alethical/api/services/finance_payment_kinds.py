"""Classify an individual Board row. A filed payee name never determines its service."""

from datetime import date
from decimal import Decimal
from typing import Literal

from sqlalchemy import and_, case, func, literal, or_, tuple_

from alethical.db import models as m

Service = Literal[
    "advertising",
    "printing",
    "mail",
    "consulting",
    "staff",
    "travel",
    "other",
    "unspecified",
]
SERVICE_LABELS = {
    "advertising": "Advertising",
    "printing": "Printing",
    "mail": "Mail and postage",
    "consulting": "Consulting",
    "staff": "Staff",
    "travel": "Travel",
    "other": "Other services",
    "unspecified": "Service unspecified",
}
# Filed categories before a colon have a different standing from a category
# derived from a free-text description. Keep the original purpose in both cases.
FILED_SERVICE = {
    "advertising": "advertising",
    "advertising - general": "advertising",
    "advertising - print": "advertising",
    "advertising - radio": "advertising",
    "advertising - billboard": "advertising",
    "advertising - television": "advertising",
    "printing and photocopying": "printing",
    "postage/ delivery": "mail",
    "mailing / voter list rent/purchase": "mail",
    "fundraising consulting": "consulting",
    "employee expense": "staff",
    "travel": "travel",
}
# Match service words, never the identity or address of the vendor. Each
# multi-service row belongs to one group and keeps the full, unallocated amount.
DESCRIPTION_GROUPS = (
    ("advertising", r"\m(advertis(ing|ement|ements)|ads?|airtime|media buy)\M"),
    ("printing", r"\m(printing|photocopying|printers?)\M"),
    ("mail", r"\m(postage|mailing|mailers?|stamps)\M"),
    ("consulting", r"\m(consulting|consultants?)\M"),
    ("staff", r"\m(payroll|salary|salaries|wages)\M"),
    ("travel", r"\m(travel|mileage|airfare)\M"),
)
DEMUTH_REPORT = (
    "https://cfb.mn.gov/rptViewer/Main.php?do=viewPDF&searchType=Candidate"
    "&downloadpdf=true&year=26&type=pcc&period=E&se=0&regnum=19287"
    "&amend=0&disc=&date=&show=0"
)
# The four exact dated entries appear as in-kind receipts on page 216 and
# mirrored expenditures with zero paid on page 225 of the same filing.
DEMUTH_IN_KIND = (
    (date(2026, 9, 22), Decimal("488760")),
    (date(2026, 9, 29), Decimal("501760")),
    (date(2026, 10, 6), Decimal("76000")),
    (date(2026, 10, 13), Decimal("400000")),
)


def sourced_in_kind_transfer(model):
    return and_(
        model.committee_reg_num == "19287",
        model.year == 2026,
        model.vendor_name == "Republican Party of Minn",
        model.in_kind == "Yes",
        model.purpose.startswith("Advertising - general: TV Ad Buy - Strategic Media"),
        tuple_(model.transaction_date, model.amount).in_(DEMUTH_IN_KIND),
    )


# Match filed transaction descriptions. A wire transfer fee or contribution
# processing fee describes a service and must stay with vendor purchases.
_GIFT = (
    r"^((direct |political |charitable |out-of-state )?contributions?($|:| (to|for) )"
    r"|donation($|:| to )|other miscellaneous spending: contribution to )"
)
_LOAN = r"^(loan (repayment|payments?|principal)|repayment of loan)\M"
_REFUND = r"^(refund($|:| of )|contribution refund\M|return of (prior|current) year contributions?\M)"
_TRANSFER = r"^(transfer (to|from) |allocation transfer to )"


def _purpose(model):
    return func.lower(func.trim(func.coalesce(model.purpose, "")))


def payment_kind(model):
    purpose = _purpose(model)
    gift = purpose.op("~")(_GIFT)
    loan = purpose.op("~")(_LOAN)
    refund = purpose.op("~")(_REFUND)
    transfer = purpose.op("~")(_TRANSFER)
    rules = [(loan, "loan_repayment"), (refund, "refund")]
    if model is m.CampaignFinanceExpenditureRow:
        rules.append((sourced_in_kind_transfer(model), "in_kind_transfer"))
        rules.append(
            (
                and_(
                    or_(model.type == "Contribution", gift),
                    model.affected_committee_reg_num.is_not(None),
                ),
                "committee_transfer",
            )
        )
    return case(
        *rules,
        (or_(model.type == "Contribution", gift), "contribution"),
        (transfer, "transfer"),
        (model.in_kind == "Yes", "in_kind"),
        else_="vendor_expense",
    )


def vendor_expense(model):
    # A purchase excludes all non-vendor kinds. Committee transfers already
    # match the gift rule, and the sourced in-kind transfers always have Yes.
    # One pattern match per row avoids classifying every excluded payment.
    return and_(
        model.type.is_distinct_from("Contribution"),
        model.in_kind.is_distinct_from("Yes"),
        _purpose(model).op("!~")("|".join((_GIFT, _LOAN, _REFUND, _TRANSFER))),
    )


def reported_service(model):
    prefix = func.trim(func.split_part(model.purpose, ":", 1))
    return case(
        (func.strpos(model.purpose, ":") > 0, prefix),
        (func.lower(prefix).in_(list(FILED_SERVICE)), prefix),
        else_=None,
    )


def service_group(model):
    filed = func.lower(func.trim(func.split_part(model.purpose, ":", 1)))
    return case(
        (func.nullif(func.trim(model.purpose), "").is_(None), "unspecified"),
        else_=case(
            FILED_SERVICE,
            value=filed,
            else_=case(
                *(
                    (model.purpose.op("~*")(pattern), group)
                    for group, pattern in DESCRIPTION_GROUPS
                ),
                else_=literal("other"),
            ),
        ),
    )
