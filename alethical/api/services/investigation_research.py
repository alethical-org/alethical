"""Source-pinned Research lists. The same filtered query drives browsing and saving."""

from __future__ import annotations

import hashlib
import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date, datetime
from zoneinfo import ZoneInfo
from enum import Enum
from typing import Annotated, Literal
from urllib.parse import quote, urlencode

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy import (
    BigInteger,
    Numeric,
    String,
    Text,
    column,
    literal,
    and_,
    case,
    cast,
    extract,
    func,
    or_,
    select,
)

from alethical.api.services import (
    committee_finance,
    finance_national_search as fcc,
    finance_versions,
    investigation_donor_ranking as donor_ranking,
    lobbying,
)
from alethical.api.services.campaign_finance_register import name_words_contain
from alethical.api.services.election_comparison_reads import race_candidate_matches
from alethical.db import models as m
from alethical.pipeline.campaign_finance_filings import live_filings_snapshot
from alethical.pipeline.campaign_finance_reader import ReleaseNoLongerHeld

TOPICS = {
    "campaign-finance": (
        "Campaign finance",
        ("Overview", "Committees and PACs", "Contributions", "Expenditures", "Filings"),
    ),
    "donors": (
        "Donors",
        ("Overview", "Individuals", "Organizations", "Recipients", "Giving history"),
    ),
    "lobbying": (
        "Lobbying",
        (
            "Overview",
            "Lobbyists",
            "Clients and organizations",
            "Reported spending",
            "Registrations",
        ),
    ),
    "vendors": (
        "Vendors",
        ("Who received the money?", "Payments", "Paying committees"),
    ),
    "pcr": (
        "PCR program",
        (
            "Overview",
            "Participating committees",
            "Reported contributions",
            "Trends",
            "Sources and coverage",
        ),
    ),
    "elections": (
        "Elections",
        (
            "Overview",
            "Races and candidates",
            "Results",
            "Districts",
            "Historical elections",
        ),
    ),
    "bills": ("Legislation", ("Overview", "Bills", "Authors", "Committees", "Votes")),
    "media-buys": (
        "Media buys",
        ("All filings", "Advertisers", "Stations and providers"),
    ),
}
BOARD = "Minnesota Campaign Finance and Public Disclosure Board"
BOARD_SITE = "https://cfb.mn.gov/reports-and-data/"
SOS = "Minnesota Secretary of State"
SOS_SITE = "https://www.sos.mn.gov/elections-voting/election-results/"
LEG = "Minnesota Legislature"
FCC_SITE = "https://publicfiles.fcc.gov/"
MAX_FINDINGS = 1000


class AccountList(BaseModel):
    model_config = ConfigDict(extra="forbid")
    category: str = Field("", max_length=45)
    subtype: Literal["", "PC", "PF", "IEC", "IEF", "BC", "BF"] = ""


class ResearchScope(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    kind: str = "research"
    topic: str
    tab: str = ""
    q: str = Field("", max_length=200, pattern="^[^\\x00]*$")
    year: int | None = Field(None, ge=1900, le=2100)
    session: str = Field(
        "", pattern=r"^(?:[a-fA-F0-9]{8}(?:-[a-fA-F0-9]{4}){3}-[a-fA-F0-9]{12})?$"
    )
    chamber: str = Field("", pattern=r"^(house|senate)?$")
    payer: str = Field("", max_length=30)
    subject_kind: str = ""
    subject: Annotated[str, StringConstraints(strip_whitespace=False)] = Field(
        "", max_length=500, pattern="^[^\x00]*$"
    )
    recipient: str = Field("", max_length=1500, pattern="^[^\x00]*$")
    gifts_only: bool = False
    client_type: str = Field("", max_length=80)
    industry: str = Field("", max_length=100)
    account_type: str = ""
    account_list: AccountList | None = None
    sort: str = ""
    doctype: str = "all"
    pdf_only: bool = False


def tabs(topic):
    if topic not in TOPICS:
        raise HTTPException(404, "This Research topic was not found")
    return [
        {"id": name.lower().replace("?", "").replace(" ", "-"), "label": name}
        for name in TOPICS[topic][1]
    ]


def sort_options(s):
    if (s.topic, s.tab) == ("campaign-finance", "filings"):
        return [
            {"id": "", "label": "Newest filing first"},
            {"id": "committee", "label": "Committee name A–Z"},
        ]
    if s.topic == "media-buys" and s.tab == "all-filings":
        return [
            {"id": "", "label": "Newest upload first"},
            {"id": "name", "label": "Filename A–Z"},
        ]
    if s.tab in {"expenditures", "payments", "giving-history", "contributions"}:
        return [
            {"id": "", "label": "Newest first"},
            {"id": "amount", "label": "Largest amount"},
            {"id": "name", "label": "Name A–Z"},
        ]
    if (s.topic, s.tab) == ("bills", "bills"):
        return [
            {"id": "", "label": "Latest action first"},
            {"id": "num", "label": "Bill number"},
        ]
    if (s.topic, s.tab) == ("bills", "committees"):
        return [
            {"id": "", "label": "Committee name A–Z"},
            {"id": "referred", "label": "Most bills referred"},
        ]
    if s.tab == "votes":
        return [
            {"id": "", "label": "Newest first"},
            {"id": "num", "label": "Bill number"},
            {"id": "close", "label": "Closest vote first"},
        ]
    if s.tab == "reported-spending":
        return [
            {"id": "", "label": "Name A–Z"},
            {"id": "amount", "label": "Largest amount"},
        ]
    if (s.topic, s.tab) == ("donors", "individuals"):
        return [
            {"id": "", "label": "Total giving: largest first"},
            {"id": "name", "label": "Name A–Z"},
        ]
    if s.tab in {
        "who-received-the-money",
        "paying-committees",
        "individuals",
        "organizations",
        "recipients",
    }:
        return [
            {"id": "", "label": "Largest amount first"},
            {"id": "name", "label": "Name A–Z"},
        ]
    return []


def _individual_history(scope):
    return (scope.topic, scope.tab) == ("donors", "giving-history") and (
        scope.subject_kind in {"individuals", "filed_individuals"}
        and bool(scope.subject)
    )


def check(scope: ResearchScope) -> ResearchScope:
    if scope.sort == "newest" and scope.tab in {
        "payments",
        "expenditures",
        "giving-history",
        "contributions",
    }:
        scope = scope.model_copy(update={"sort": ""})
    choices = tabs(scope.topic)
    tab = scope.tab or choices[0]["id"]
    if scope.kind != "research" or tab not in {t["id"] for t in choices}:
        raise HTTPException(422, "Choose an available Research tab")
    if (scope.session and scope.topic != "bills") or (
        # Chamber stays in Filters on every Bills view, By author included.
        scope.chamber
        and (scope.topic, tab) not in {("bills", "bills"), ("bills", "authors")}
    ):
        raise HTTPException(422, "This legislative filter is unavailable here")
    if (scope.client_type or scope.industry) and (scope.topic, tab) != (
        "lobbying",
        "clients-and-organizations",
    ):
        raise HTTPException(422, "Client filters are available on the Clients tab")
    if scope.client_type and scope.client_type not in lobbying.CLIENT_TYPES:
        raise HTTPException(422, "Choose an available client type")
    if scope.subject_kind == "donor_category" and scope.subject not in DONOR_CATEGORIES:
        raise HTTPException(422, "Choose an available contribution type")
    if scope.gifts_only and not (
        _individual_history(scope) or (scope.topic, tab) == ("donors", "individuals")
    ):
        raise HTTPException(422, "The gifts filter is available for individual donors")
    if scope.recipient and not _individual_history(scope):
        raise HTTPException(422, "Choose an individual’s filed giving history first")
    if scope.recipient:
        kind, separator, value = scope.recipient.partition(":")
        if not separator or not (
            (kind in {"reg", "name"} and value) or (kind == "missing" and not value)
        ):
            raise HTTPException(422, "Choose a filed recipient")
    if scope.subject or scope.subject_kind:
        allowed = {
            ("donors", "giving-history"): {
                "individuals",
                "filed_individuals",
                "filed_refunds",
                "organizations",
                "filed_type",
                "type_missing",
                "donor_category",
            },
            ("lobbying", "registrations"): {"client"},
            ("bills", "votes"): {"legislator"},
            ("bills", "authors"): {"legislator"},
        }.get((scope.topic, tab), set())
        if not scope.subject or scope.subject_kind not in allowed:
            raise HTTPException(422, "This record filter is unavailable here")
        if scope.subject_kind == "client" and not (
            scope.subject.isascii()
            and scope.subject.isdecimal()
            and len(scope.subject) <= 9
        ):
            raise HTTPException(422, "Choose a valid registered client")
    if scope.account_list is not None:
        from alethical.api.services import finance_account_research as accounts

        allowed = {
            "committees-and-pacs": {"", *accounts.CATEGORIES},
            "contributions": {"all", "other", *accounts.GROUPS},
            "expenditures": {"all-expenses", "purchases", "contributions-and-refunds"},
        }
        if (
            scope.topic != "campaign-finance"
            or not scope.year
            or scope.account_list.category not in allowed.get(tab, set())
            or (scope.account_list.subtype and tab != "committees-and-pacs")
        ):
            raise HTTPException(422, "Choose an available account list")
    if scope.account_type and (
        scope.topic != "campaign-finance"
        or tab != "committees-and-pacs"
        or scope.account_type not in {k.value for k in m.CampaignFinanceFilerKind}
    ):
        raise HTTPException(422, "This account filter is unavailable here")
    if scope.payer and (
        scope.topic not in {"campaign-finance", "vendors"}
        or tab not in {"expenditures", "payments"}
    ):
        raise HTTPException(422, "This payer filter is unavailable here")
    if scope.doctype not in {"all", "orders"} or (
        (scope.pdf_only or scope.doctype != "all")
        and (scope.topic, tab) != ("media-buys", "all-filings")
    ):
        raise HTTPException(422, "This filing filter is unavailable here")
    checked = scope.model_copy(update={"tab": tab})
    if scope.sort and scope.sort not in {
        entry["id"] for entry in sort_options(checked)
    }:
        raise HTTPException(422, "This sort is unavailable on this tab")
    return checked


@dataclass
class SourceList:
    statement: object
    version: str
    publisher: str
    link: str
    retrieved: object = None
    order: tuple = ("title", "key")
    gaps: list[str] = field(default_factory=list)
    known_total: int | None = None
    ranked_gifts: object | None = None
    donor_years: object | None = None
    donor_categories: object | None = None
    donor_gifts: object | None = None
    giving_years: object | None = None
    expense_release: object = None
    kind: str = "record"
    session_name: str | None = None
    source_id: str | None = None
    # What each source date on the page covers: (label, verb, date).
    updates: list = field(default_factory=list)


def _columns(key, title, **fields):
    return [
        cast(key, String).label("key"),
        title.label("title"),
        *(value.label(label) for label, value in fields.items()),
    ]


def _search(stmt, q, *names):
    return (
        stmt.where(or_(*(name.icontains(q, autoescape=True) for name in names)))
        if q
        else stmt
    )


def _search_name(stmt, q, name, *other):
    if not q:
        return stmt
    return stmt.where(
        or_(
            name_words_contain(name, q),
            *(c.icontains(q, autoescape=True) for c in other),
        )
    )


def _year(stmt, field, scope):
    return stmt.where(field == scope.year) if scope.year is not None else stmt


def _safe_sum(column):
    return case((func.count(column) == func.count(), func.sum(column)), else_=None)


DONOR_CATEGORIES = {
    "individual": "Individual contribution",
    "lobbyist": "Contribution from lobbyist",
    "refund": "Refund of contribution",
}


def _donor_category(g):
    return case(
        (
            (g.receipt_type == "Contribution") & (g.contrib_type == "Individual"),
            "individual",
        ),
        (
            (g.receipt_type == "Contribution") & (g.contrib_type == "Lobbyist"),
            "lobbyist",
        ),
    )


def _refunded_to_donor(e):
    # The expenditure records the committee paying a refund. A generic vendor
    # reimbursement or a refund received by a committee is a different event.
    return m.donor_refund_condition(e.affected_committee_reg_num, e.purpose, e.type)


def _donor_type(stmt, tab, g):
    if tab in {"individuals", "filed_individuals"}:
        return stmt.where(g.contrib_type.in_(["Individual", "Lobbyist"]))
    if tab == "organizations":
        return stmt.where(
            g.contrib_type.in_(
                [
                    "Political Committee",
                    "Political Fund",
                    "Political Party Unit",
                    "Party Unit",
                    "Candidate Committee",
                    "Association",
                    "Organization",
                ]
            )
        )
    return stmt


def _money(db, s):
    try:
        release = committee_finance.current_release(db)
    except ReleaseNoLongerHeld:
        return None
    if release is None:
        return None
    e = m.CampaignFinanceExpenditureRow
    g = m.CampaignFinanceContributionRow
    refunds = (
        s.subject_kind == "donor_category" and s.subject == "refund"
    ) or s.subject_kind == "filed_refunds"
    expenses = s.topic == "vendors" or s.tab == "expenditures" or refunds
    slot = release.expenditures if expenses else release.contributions
    version = str(release.id)
    ranked_individuals = (s.topic, s.tab) == ("donors", "individuals")
    if ranked_individuals or s.subject_kind in {"filed_individuals", "filed_refunds"}:
        version = finance_versions.check(db, None, "money", "identity")
    individual_history = _individual_history(s)
    missing_year = s.year and not committee_finance._covers_year(
        db, release, slot.dataset, s.year
    )
    if ranked_individuals and (
        not missing_year
        or committee_finance._covers_year(
            db, release, release.expenditures.dataset, s.year
        )
    ):
        ranked, gifts = donor_ranking.ranking(
            db, release, s, _refunded_to_donor, gifts_covered=not missing_year
        )
        return SourceList(
            ranked,
            version,
            BOARD,
            slot.source_url,
            release.copied_at(slot.dataset),
            order=("-total_giving", "title", "key"),
            kind="contribution_group",
            ranked_gifts=gifts,
        )
    if missing_year and not individual_history:
        return SourceList(
            None,
            version,
            BOARD,
            slot.source_url,
            gaps=[
                f"The published {slot.dataset.value} file has no records for {s.year}"
            ],
        )
    if expenses and (s.tab in {"payments", "expenditures"} or refunds):
        columns = _columns(
            e.row_number,
            func.coalesce(e.vendor_name, "Payee not listed"),
            _row=e.row_number,
            payer=e.committee_name,
            payer_registration=e.committee_reg_num,
            payee_as_filed=e.vendor_name,
            payment_date=e.transaction_date,
            amount=e.amount,
            unpaid_amount=e.unpaid_amount,
            in_kind=e.in_kind,
            filing_year=e.year,
            purpose_as_filed=e.purpose,
            transaction_type=e.type,
            vendor_city=e.vendor_city,
            vendor_state=e.vendor_state,
        )
        stmt = select(*columns).where(e.snapshot_id == slot.snapshot_id)
        if refunds:
            stmt = stmt.where(_refunded_to_donor(e))
            if s.subject_kind == "filed_refunds":
                stmt = stmt.where(e.vendor_name == s.subject)
                claimed = donor_ranking.confirmed_rows(
                    db, "payee_name", slot.snapshot_id, s.year
                )
                if claimed is not None:
                    stmt = stmt.where(~e.row_number.in_(select(claimed.c.row_number)))
        fields = (
            (e.vendor_name,)
            if refunds
            else (e.vendor_name, e.committee_name, e.purpose)
        )
        stmt = _year(_search_name(stmt, s.q, *fields), e.year, s)
        if s.payer:
            stmt = stmt.where(e.committee_reg_num == s.payer)
        return SourceList(
            stmt,
            version,
            BOARD,
            slot.source_url,
            release.copied_at(slot.dataset),
            order=("row_order",),
            expense_release=release,
            known_total=slot.row_count
            if not (refunds or s.year or s.q or s.payer)
            else None,
            kind="payment",
        )
    if expenses:
        payer = s.tab == "paying-committees"
        # Grouped amounts have a different meaning from individual payment rows.
        # Use a registration to distinguish homonymous paying committees. Keep the
        # literal filed payee, including an unidentified group, in vendor rankings.
        entity = e.committee_reg_num if payer else e.vendor_name
        label = func.min(e.committee_name) if payer else e.vendor_name
        cols = _columns(
            func.md5(func.jsonb_build_array(entity).cast(String)),
            func.coalesce(label, "Name not given"),
            amount=_safe_sum(e.amount),
            records=func.count(),
            # A group keyed by registration already has exactly one payer unless
            # the registration is missing. Vendor groups can span many payers.
            paying_registrations=(
                case((e.committee_reg_num.is_not(None), 1), else_=0)
                if payer
                else func.count(func.distinct(e.committee_reg_num))
            ),
        )
        stmt = select(*cols).where(e.snapshot_id == slot.snapshot_id)
        stmt = _year(
            _search(stmt, s.q, e.committee_name)
            if payer
            else _search_name(stmt, s.q, e.vendor_name),
            e.year,
            s,
        ).group_by(entity)
        return SourceList(
            stmt,
            version,
            BOARD,
            slot.source_url,
            release.copied_at(slot.dataset),
            order=("-amount", "title", "key"),
            kind="payment_group",
        )
    if s.tab in {"contributions", "giving-history"}:
        cols = _columns(
            g.row_number,
            func.coalesce(g.contributor, "Contributor name not given"),
            _row=g.row_number,
            recipient=g.recipient,
            registration=g.recipient_reg_num,
            received_on=g.receipt_date,
            amount=g.amount,
            contributor_type=g.contrib_type,
            receipt_type=g.receipt_type,
            filing_year=g.year,
        )
        stmt = select(*cols).where(g.snapshot_id == slot.snapshot_id)
        if s.subject_kind == "donor_category":
            stmt = stmt.where(_donor_category(g) == s.subject)
        elif s.subject_kind == "type_missing":
            stmt = stmt.where(g.contrib_type.is_(None))
        elif s.subject_kind == "filed_type":
            stmt = stmt.where(g.contrib_type == s.subject)
        elif s.subject:
            stmt = _donor_type(
                stmt.where(g.contributor == s.subject), s.subject_kind, g
            )
        if s.subject_kind == "filed_individuals":
            claimed = donor_ranking.confirmed_rows(
                db, "donor_name", slot.snapshot_id, None
            )
            if claimed is not None:
                stmt = stmt.where(
                    ~g.row_number.in_(
                        select(claimed.c.row_number).where(claimed.c.kind == "person")
                    )
                )
        giving_years = None
        if individual_history:
            giving_years = (
                stmt.with_only_columns(g.year)
                .where(g.receipt_type == "Contribution", g.year.is_not(None))
                .distinct()
                .order_by(g.year.desc())
            )
        fields = (
            (g.contributor, g.contrib_employer_name)
            if s.subject_kind == "donor_category"
            else (g.contributor, g.recipient)
        )
        stmt = _year(_search_name(stmt, s.q, *fields), g.year, s)
        gifts = (
            stmt.where(g.receipt_type == "Contribution") if individual_history else None
        )
        if s.gifts_only or s.recipient:
            stmt = gifts
        if s.recipient:
            kind, _, lookup = s.recipient.partition(":")
            if kind == "reg":
                stmt = stmt.where(g.recipient_reg_num == lookup)
            else:
                stmt = stmt.where(func.nullif(g.recipient_reg_num, "").is_(None))
                stmt = stmt.where(
                    g.recipient == lookup
                    if kind == "name"
                    else func.nullif(g.recipient, "").is_(None)
                )
        return SourceList(
            None if missing_year else stmt,
            version,
            BOARD,
            slot.source_url,
            release.copied_at(slot.dataset),
            order=("row_order",),
            kind="contribution",
            source_id=str(slot.snapshot_id),
            donor_gifts=gifts,
            giving_years=giving_years,
            gaps=[
                f"The published {slot.dataset.value} file has no records for {s.year}"
            ]
            if missing_year
            else [],
        )
    donor_categories = None
    donor_years = None
    if s.topic == "donors" and s.tab == "overview":
        category = _donor_category(g)
        gifts = _year(
            select(
                category.label("category"),
                func.count().label("records"),
                func.sum(g.amount).label("amount"),
                (func.count() - func.count(g.amount)).label("missing"),
            ).where(g.snapshot_id == slot.snapshot_id, category.is_not(None)),
            g.year,
            s,
        ).group_by(category)
        refund_rows = _year(
            select(
                literal("refund"),
                func.count(),
                func.sum(e.amount),
                func.count() - func.count(e.amount),
            ).where(
                e.snapshot_id == release.expenditures.snapshot_id, _refunded_to_donor(e)
            ),
            e.year,
            s,
        ).having(func.count() > 0)
        donor_categories = _search_name(
            gifts, s.q, g.contributor, g.contrib_employer_name
        ).union_all(_search_name(refund_rows, s.q, e.vendor_name))
        donor_years = (
            select(g.year)
            .where(g.snapshot_id == slot.snapshot_id, g.year.is_not(None))
            .distinct()
            .order_by(g.year.desc())
        )

        measured, retained_rows = db.execute(
            select(
                m.CampaignFinanceSnapshot.contribution_type_totals,
                select(func.count())
                .select_from(g)
                .where(g.snapshot_id == slot.snapshot_id)
                .scalar_subquery(),
            ).where(m.CampaignFinanceSnapshot.id == slot.snapshot_id)
        ).one()
        if retained_rows != slot.row_count:
            return None
        if measured is not None and s.year is None and not s.q:
            groups = (
                func.jsonb_to_recordset(literal(measured, JSONB))
                .table_valued(
                    column("filed_type", Text),
                    column("records", BigInteger),
                    column("itemized_amount", Numeric),
                )
                .render_derived(with_types=True)
            )
            stmt = select(
                *_columns(
                    func.md5(func.jsonb_build_array(groups.c.filed_type).cast(String)),
                    func.coalesce(groups.c.filed_type, "Not given"),
                    _type=groups.c.filed_type,
                    itemized_amount=groups.c.itemized_amount,
                    records=groups.c.records,
                )
            )
            return SourceList(
                stmt,
                version,
                BOARD,
                slot.source_url,
                release.copied_at(slot.dataset),
                order=("-itemized_amount", "key"),
                known_total=len(measured),
                donor_categories=donor_categories,
                donor_years=donor_years,
                kind="contribution_group",
            )
    recipient = s.tab == "recipients"
    if recipient:
        entity, title = g.recipient_reg_num, func.min(g.recipient)
    elif s.tab == "overview":
        entity, title = g.contrib_type, g.contrib_type
    else:
        entity, title = g.contributor, g.contributor
    cols = _columns(
        func.md5(func.jsonb_build_array(entity).cast(String)),
        func.coalesce(title, "Not given"),
        **({"_type": g.contrib_type} if s.tab == "overview" else {}),
        itemized_amount=_safe_sum(g.amount),
        records=func.count(),
        **(
            {
                "recipient_registrations": func.count(
                    func.distinct(g.recipient_reg_num)
                ),
                "rows_without_registration": func.count().filter(
                    g.recipient_reg_num.is_(None)
                ),
                "_filed_name": g.contributor,
            }
            if s.tab in {"individuals", "organizations"}
            else {}
        ),
    )
    stmt = select(*cols).where(g.snapshot_id == slot.snapshot_id)
    stmt = _donor_type(stmt, s.tab, g)
    if s.gifts_only:
        stmt = stmt.where(g.receipt_type == "Contribution")
    search_fields = [g.recipient if recipient else entity]
    if s.tab == "individuals":
        search_fields.append(g.contrib_employer_name)
    search = _search_name if s.tab in {"individuals", "organizations"} else _search
    stmt = _year(search(stmt, s.q, *search_fields), g.year, s).group_by(entity)
    return SourceList(
        stmt,
        version,
        BOARD,
        slot.source_url,
        release.copied_at(slot.dataset),
        order=("-itemized_amount", "key"),
        kind="contribution_group",
        donor_categories=donor_categories,
        donor_years=donor_years,
    )


def _filing_source(db):
    """The current catalogue plus receipts read separately from Board documents."""
    current = m.CampaignFinanceFilingCurrentSnapshot
    snapshot = m.CampaignFinanceFilingSnapshot
    r = m.CampaignFinanceFilingReport
    f = m.CampaignFinanceFiler
    live = select(current.snapshot_id).where(current.id.is_(True)).scalar_subquery()
    filed = r.effective_amendment_index.is_not(None)
    # Bind paging to the rows and fields that are actually visible. The count
    # alone cannot detect one report replacing another or a receipt changing.
    revision = func.bit_xor(
        func.hash_record_extended(
            func.ROW(
                r.row_number,
                r.registration_number,
                r.report_name,
                r.filing_year,
                r.cut_off_date,
                r.filed_date,
                r.effective_amendment_index,
                f.name,
                f.captured_at,
            ),
            0,
        )
    ).filter(filed)
    row = db.execute(
        select(
            snapshot.id,
            snapshot.fetch_completed_at,
            snapshot.report_count,
            func.count(r.row_number)
            .filter(r.row_number.between(1, snapshot.report_count))
            .label("held"),
            func.count(r.effective_amendment_index).label("filed"),
            func.count(r.effective_amendment_index)
            .filter(f.registration_number.is_(None))
            .label("orphaned"),
            revision.label("revision"),
        )
        .select_from(snapshot)
        .outerjoin(r, r.snapshot_id == snapshot.id)
        .outerjoin(
            f,
            and_(
                f.snapshot_id == r.snapshot_id,
                f.registration_number == r.registration_number,
            ),
        )
        .where(snapshot.id == live)
        .group_by(snapshot.id)
    ).one_or_none()
    # Carried-forward committees append extra rows after the published count.
    # They must not mask missing records from this run.
    if row is None or row.held != (row.report_count or 0) or row.orphaned:
        return None
    return row


def _register(db, s):
    f = m.CampaignFinanceFiler
    r = m.CampaignFinanceFilingReport
    source = _filing_source(db) if s.tab == "filings" else live_filings_snapshot(db)
    if source is None:
        return None
    if s.tab == "committees-and-pacs":
        stmt = select(
            *_columns(
                f.registration_number,
                f.name,
                registration=f.registration_number,
                account_type=f.kind,
                registered=f.registration_date,
                terminated=f.termination_date,
                _path=func.concat("/money/committees/", f.registration_number),
            )
        ).where(f.snapshot_id == source.id)
        if s.account_type:
            stmt = stmt.where(f.kind == m.CampaignFinanceFilerKind(s.account_type))
        # For a year, the catalogue establishes filers with a report entry in it;
        # a registration-year-only filter would discard still-active committees.
        if s.year:
            stmt = stmt.where(
                f.registration_number.in_(
                    select(r.registration_number).where(
                        r.snapshot_id == source.id, r.filing_year == s.year
                    )
                )
            )
        stmt = _search(stmt, s.q, f.name, f.registration_number)
    elif s.tab == "filings":
        stmt = (
            select(
                *_columns(
                    r.row_number,
                    r.report_name,
                    registration=r.registration_number,
                    committee=f.name,
                    filing_year=r.filing_year,
                    period_end=r.cut_off_date,
                    filed_date=r.filed_date,
                    amendment_index=r.effective_amendment_index,
                    _retrieved=f.captured_at,
                    _path=func.concat("/money/committees/", r.registration_number),
                )
            )
            .join_from(
                r,
                f,
                and_(
                    r.snapshot_id == f.snapshot_id,
                    r.registration_number == f.registration_number,
                ),
            )
            .where(r.snapshot_id == source.id, r.effective_amendment_index.is_not(None))
        )
        stmt = _year(stmt, r.filing_year, s)
        if s.q:
            # Match each committee once instead of comparing the same name
            # and registration number again on every one of its reports.
            matching = _search(
                select(f.registration_number)
                .where(f.snapshot_id == source.id)
                .correlate(None),
                s.q,
                f.name,
                f.registration_number,
            )
            report_matches = (
                r.report_name.contains(s.q, autoescape=True)
                if s.q.isdecimal()
                else r.report_name.icontains(s.q, autoescape=True)
            )
            stmt = stmt.where(or_(r.registration_number.in_(matching), report_matches))
    else:
        stmt = select(
            *_columns(f.kind, cast(f.kind, String), registrations=func.count())
        ).where(f.snapshot_id == source.id)
        if s.year:
            stmt = stmt.where(
                f.registration_number.in_(
                    select(r.registration_number).where(
                        r.snapshot_id == source.id, r.filing_year == s.year
                    )
                )
            )
        stmt = _search(stmt, s.q, cast(f.kind, String)).group_by(f.kind)
    order = ("title", "key")
    if s.tab == "filings":
        # A scheduled cutoff never establishes a receipt date. Undated editions go last.
        order = (
            ("committee", "-filed_date", "key")
            if s.sort == "committee"
            else ("-filed_date", "committee", "key")
        )
        return SourceList(
            stmt,
            _version([source.id, source.revision, source.filed]),
            BOARD,
            BOARD_SITE,
            source.fetch_completed_at,
            order=order,
            source_id=str(source.id),
            known_total=source.filed if not s.q and not s.year else None,
        )
    return SourceList(
        stmt, str(source.id), BOARD, BOARD_SITE, source.fetch_completed_at, order=order
    )


def _lobby(db, s):
    pair = lobbying.published_pair(db)
    if not pair:
        return None
    lobbyist = m.LobbyistRow
    a = m.LobbyistAssociation
    e = m.LobbyingExpenditureRow
    if s.tab == "overview" and s.q.strip():
        from alethical.api.services.lobbying_research import overview_names

        return SourceList(
            overview_names(pair, s.q.strip()),
            str(pair.id),
            BOARD,
            pair.lobbyist_source_url,
            pair.copied_at,
        )
    if s.tab in {"reported-spending", "overview"}:
        stmt = select(
            *_columns(
                e.row_number,
                e.principal,
                report_year=e.report_year,
                amount=e.total_spent,
                general=e.general_lobbying_amount,
                legislative=e.legislative_lobbying_amount,
                administrative=e.administrative_lobbying_amount,
                metropolitan=e.mgu_lobbying_amount,
                puc=e.puc_lobbying_amount,
                principal_id=e.entity_id,
            )
        ).where(e.snapshot_id == pair.expenditure_snapshot_id)
        if s.tab == "overview":
            represented_ids = select(cast(a.entity_id, String)).where(
                a.snapshot_id == pair.lobbyist_snapshot_id
            )
            stmt = (
                select(
                    *_columns(
                        e.report_year,
                        cast(e.report_year, String),
                        registered_lobbyists=select(func.count())
                        .select_from(lobbyist)
                        .where(lobbyist.snapshot_id == pair.lobbyist_snapshot_id)
                        .scalar_subquery(),
                        represented_organizations=select(
                            func.count(func.distinct(a.entity_id))
                        )
                        .where(a.snapshot_id == pair.lobbyist_snapshot_id)
                        .scalar_subquery(),
                        represented_with_spending=func.count(
                            func.distinct(e.entity_id)
                        ).filter(
                            e.entity_id.in_(represented_ids),
                            or_(
                                *(
                                    getattr(e, column).is_not(None)
                                    for column in lobbying.MONEY_COLUMNS
                                )
                            ),
                        ),
                        _register_source=literal(pair.lobbyist_source_url),
                        reporting_organizations=func.count(func.distinct(e.entity_id)),
                        reported_spending=_safe_sum(e.total_spent),
                    )
                )
                .where(e.snapshot_id == pair.expenditure_snapshot_id)
                .group_by(e.report_year)
            )
        stmt = _year(_search(stmt, s.q.strip(), e.principal), e.report_year, s)
        return SourceList(
            stmt, str(pair.id), BOARD, pair.expenditure_source_url, pair.copied_at
        )
    if s.year:
        raise HTTPException(
            422, "The current registration list has no historical-year filter"
        )
    if s.tab == "lobbyists":
        stmt = select(
            *_columns(
                lobbyist.registration_number,
                lobbyist.name,
                registration=lobbyist.registration_number,
                role=literal("Registered lobbyist"),
                _path=func.concat("/lobbying/lobbyists/", lobbyist.registration_number),
            )
        ).where(lobbyist.snapshot_id == pair.lobbyist_snapshot_id)
        stmt = _search(
            stmt,
            s.q,
            lobbyist.name,
            lobbyist.formatted_name,
            lobbyist.registration_number.cast(String),
        )
    elif s.tab == "clients-and-organizations":
        names = lobbying._principal_names(pair)
        represented = (
            select(
                a.entity_id.label("id"),
                func.count(func.distinct(a.registration_number)).label("members"),
            )
            .where(a.snapshot_id == pair.lobbyist_snapshot_id, a.entity_id.is_not(None))
            .group_by(a.entity_id)
            .subquery()
        )
        stmt = select(
            *_columns(
                names.c.entity_id,
                names.c.name,
                registered_lobbyists=func.coalesce(represented.c.members, 0),
                client_id=names.c.entity_id,
                _spending=select(e.entity_id)
                .where(
                    e.snapshot_id == pair.expenditure_snapshot_id,
                    e.entity_id == names.c.entity_id,
                )
                .exists(),
            )
        ).outerjoin(represented, cast(represented.c.id, String) == names.c.entity_id)
        stmt = stmt.where(
            *lobbying.client_filters(names.c.entity_id, s.client_type, s.industry)
        )
        if s.q:
            stmt = stmt.where(
                or_(
                    names.c.name.icontains(s.q, autoescape=True),
                    names.c.entity_id.icontains(s.q, autoescape=True),
                    names.c.entity_id.in_(lobbying.matching_client_descriptions(s.q)),
                )
            )
    else:
        names = lobbying._principal_names(pair)
        stmt = (
            select(
                *_columns(
                    func.concat_ws(":", a.registration_number, a.position),
                    lobbyist.name,
                    client=func.coalesce(names.c.name, a.principal_name),
                    registration=lobbyist.registration_number,
                    name_as_listed=a.principal_name,
                    client_id=a.entity_id,
                    _path=func.concat(
                        "/lobbying/lobbyists/", lobbyist.registration_number
                    ),
                )
            )
            .join_from(
                a,
                lobbyist,
                and_(
                    a.snapshot_id == lobbyist.snapshot_id,
                    a.registration_number == lobbyist.registration_number,
                ),
            )
            .outerjoin(names, names.c.entity_id == cast(a.entity_id, String))
            .where(a.snapshot_id == pair.lobbyist_snapshot_id)
        )
        if s.subject:
            stmt = stmt.where(a.entity_id == int(s.subject))
        stmt = _search(
            stmt, s.q, lobbyist.name, lobbyist.formatted_name, a.principal_name
        )
    return SourceList(
        stmt, str(pair.id), BOARD, pair.lobbyist_source_url, pair.copied_at
    )


def _version(parts):
    return hashlib.sha256(repr(tuple(parts)).encode()).hexdigest()


def _pcr(db, s):
    summary, row = m.CampaignFinanceRefundSummary, m.CampaignFinanceRefundRow
    published = summary.status == m.CampaignFinanceRefundStatus.published
    copies = db.execute(
        select(summary.id, summary.content_hash).where(published).order_by(summary.id)
    ).all()
    if not copies:
        return None
    version = _version(copies)
    if s.tab == "participating-committees":
        return SourceList(
            None,
            version,
            BOARD,
            BOARD_SITE,
            gaps=["A list of signed participation agreements is unavailable here"],
        )
    if s.tab == "reported-contributions":
        stmt = (
            select(
                *_columns(
                    func.concat_ws(":", summary.id, row.row_number),
                    row.printed_name,
                    contribution_count=row.contribution_count,
                    refunded_amount=row.refunded_amount,
                    year=summary.year,
                    summary_type=summary.kind,
                    _source=summary.source_url,
                    _retrieved=summary.fetch_completed_at,
                    _locator=func.concat(
                        "Page ", row.page_number, ", row ", row.row_number
                    ),
                )
            )
            .join_from(row, summary, row.summary_id == summary.id)
            .where(published)
        )
        stmt = _search_name(stmt, s.q, row.printed_name, cast(summary.kind, String))
        gaps = [
            "Counts come from the published refund summaries. Individual refund claims are unavailable"
        ]
    else:
        fields = dict(
            filing_year=summary.year,
            summary_type=summary.kind,
            _source=summary.source_url,
            _retrieved=summary.fetch_completed_at,
        )
        if s.tab == "sources-and-coverage":
            fields.update(
                pages=summary.page_count,
                printed_rows=summary.row_count,
                unreadable=summary.unreadable_count,
            )
        else:
            fields.update(
                reported_refunds=summary.printed_total_amount,
                reported_count=summary.printed_total_count,
            )
        stmt = select(
            *_columns(
                summary.id,
                func.concat(summary.year, " · ", cast(summary.kind, String)),
                **fields,
            )
        ).where(published)
        stmt = _search(
            stmt, s.q, cast(summary.year, String), cast(summary.kind, String)
        )
        gaps = []
    stmt = _year(stmt, summary.year, s)
    return SourceList(stmt, version, BOARD, BOARD_SITE, gaps=gaps)


def _elections(db, s):
    from sqlalchemy.dialects.postgresql import JSONPATH

    snap, cur, race = (
        m.ElectionComparisonSnapshot,
        m.ElectionComparisonCurrent,
        m.ElectionComparisonRace,
    )
    held = (
        select(snap.id, snap.fetched_at)
        .join(cur, cur.snapshot_id == snap.id)
        .where(snap.first_published_at.is_not(None))
    )
    held_rows = db.execute(held.order_by(snap.id)).all()
    if not held_rows:
        return None
    base = (
        select(snap.id)
        .join(cur, cur.snapshot_id == snap.id)
        .where(snap.first_published_at.is_not(None))
    )
    if s.year:
        base = base.where(extract("year", snap.election_date) == s.year)
    named_candidates = func.jsonb_array_length(
        func.jsonb_path_query_array(
            race.payload,
            cast("$.candidates[*] ? (@.is_write_in_aggregate == false)", JSONPATH),
        )
    )
    if s.tab in {"overview", "historical-elections"}:
        fields = dict(
            election_date=snap.election_date,
            stage=snap.stage,
            _retrieved=snap.fetched_at,
        )
        totals = (
            select(
                race.snapshot_id,
                func.count().label("held_races"),
                func.sum(named_candidates).label("held_candidates"),
                func.count()
                .filter(
                    func.jsonb_path_exists(
                        race.payload,
                        cast(
                            '$.candidates[*] ? (@.votes.type() == "number")', JSONPATH
                        ),
                    )
                )
                .label("races_with_votes"),
            )
            .where(race.snapshot_id.in_(base))
            .group_by(race.snapshot_id)
            .subquery()
        )
        fields.update(
            held_races=totals.c.held_races,
            held_candidates=totals.c.held_candidates,
            races_with_votes=totals.c.races_with_votes,
        )
        stmt = (
            select(*_columns(snap.election_key, snap.election_key, **fields))
            .outerjoin(totals, totals.c.snapshot_id == snap.id)
            .where(snap.id.in_(base))
        )
        stmt = _search(stmt, s.q, snap.election_key, cast(snap.election_date, String))
    elif s.tab == "districts":
        district = race.payload["district"].astext
        stmt = (
            select(
                *_columns(
                    func.concat_ws(":", snap.id, race.jurisdiction, district),
                    district,
                    jurisdiction=race.jurisdiction,
                    election=snap.election_key,
                    offices=func.string_agg(func.distinct(race.label), ", "),
                    races=func.count(),
                    held_candidates=func.sum(named_candidates),
                    election_date=snap.election_date,
                    _retrieved=snap.fetched_at,
                )
            )
            .join_from(race, snap, race.snapshot_id == snap.id)
            .where(snap.id.in_(base), district.is_not(None), district != "")
            .group_by(snap.id, district, race.jurisdiction)
        )
        stmt = _search(stmt, s.q, district, race.jurisdiction, race.label)
    else:
        candidates = func.jsonb_array_elements(race.payload["candidates"]).table_valued(
            "value"
        )
        names = (
            select(
                func.string_agg(cast(candidates.c.value, JSONB)["name"].astext, ", ")
            )
            .select_from(candidates)
            .correlate(race)
            .scalar_subquery()
        )
        fields = dict(
            election=snap.election_key,
            election_date=snap.election_date,
            office=race.office_id,
            district=race.payload["district"].astext,
            _retrieved=snap.fetched_at,
        )
        files = func.jsonb_array_elements(snap.sources).table_valued("value")
        file = cast(files.c.value, JSONB)
        fields["_source"] = (
            select(file["url"].astext)
            .select_from(files)
            .where(file["sha256"].astext == race.payload["source_sha256"].astext)
            .correlate(race, snap)
            .limit(1)
            .scalar_subquery()
        )
        fields["_race_id"] = race.id
        fields["_snapshot"] = snap.id
        fields["_locator"] = func.concat(
            "Race ",
            race.id,
            " · office ",
            race.office_id,
            " · jurisdiction ",
            race.jurisdiction,
        )
        if s.tab == "results":
            fields.update(
                reported_votes=race.payload["total_votes"].astext,
                source_stage=snap.stage,
            )
        else:
            fields["candidate_names"] = names
            fields["_candidate_labels"] = (
                select(func.jsonb_agg(cast(candidates.c.value, JSONB)["name"].astext))
                .select_from(candidates)
                .correlate(race)
                .scalar_subquery()
            )
        stmt = (
            select(
                *_columns(func.concat_ws(":", snap.id, race.id), race.label, **fields)
            )
            .join_from(race, snap, snap.id == race.snapshot_id)
            .where(snap.id.in_(base))
        )
        if s.q:
            stmt = stmt.where(
                or_(
                    race.label.icontains(s.q, autoescape=True),
                    race_candidate_matches(s.q),
                    race.payload["district"].astext.icontains(s.q, autoescape=True),
                )
            )
    return SourceList(stmt, _version(held_rows), SOS, SOS_SITE)


def documented_bill_authors(db):
    """Only authors of held Minnesota bills appear in the author picker."""
    person, author, bill, session = (
        m.Legislator,
        m.Sponsorship,
        m.Bill,
        m.LegislativeSession,
    )
    rows = db.execute(
        select(person.slug, person.full_name)
        .join_from(author, person, person.id == author.legislator_id)
        .join(bill, bill.id == author.bill_id)
        .join(session, session.id == bill.session_id)
        .join(m.Jurisdiction, m.Jurisdiction.id == session.jurisdiction_id)
        .where(m.Jurisdiction.slug == "minnesota")
        .distinct()
        .order_by(person.full_name, person.slug)
    )
    return [{"id": slug, "name": name} for slug, name in rows]


def _bills(db, s):
    b, session, v, author, person, committee = (
        m.Bill,
        m.LegislativeSession,
        m.VoteEvent,
        m.Sponsorship,
        m.Legislator,
        m.Committee,
    )
    # Each independently updated source contributing to a result participates in its pin.
    tables = {
        "overview": (v, committee, m.CommitteeMembership, m.Chamber),
        "votes": (v, person) if s.subject else (v,),
        "authors": (author, person),
        "bills": (author, person) if s.q else (),
        "committees": (committee, m.Chamber, m.CommitteeMembership, m.BillAction),
    }.get(s.tab, ())
    # Read the guard values together so a browse or refresh costs one round trip.
    guards = []
    for table in (b, session, *tables):
        guards.extend(
            [
                select(func.count()).select_from(table).scalar_subquery(),
                select(func.max(table.updated_at)).scalar_subquery(),
            ]
        )
    if s.tab == "votes" and s.subject:
        member = m.VoteRecord
        selected = (
            select(person.id)
            .join(m.Jurisdiction, m.Jurisdiction.id == person.jurisdiction_id)
            .where(person.slug == s.subject, m.Jurisdiction.slug == "minnesota")
        )
        for metric in (func.count(), func.max(member.updated_at)):
            guards.append(
                select(metric)
                .select_from(member)
                .where(member.legislator_id.in_(selected))
                .scalar_subquery()
            )
    period = (
        select(session.id)
        .join(m.Jurisdiction, m.Jurisdiction.id == session.jurisdiction_id)
        .where(m.Jurisdiction.slug == "minnesota")
    )
    if s.session:
        period = period.where(session.id == s.session)
        guards.append(
            select(session.name).where(session.id.in_(period)).scalar_subquery()
        )
    parts = list(db.execute(select(*guards)).one())
    session_name = parts.pop() if s.session else None
    if not parts[0] or not parts[2]:
        return None
    # Each tab names only the sources its own records come from.
    latest = dict(zip((b, session, *tables), parts[1::2]))
    updates = []
    if s.tab == "overview":
        updates.append(("Bills", "updated", latest[b]))
        updates.append(("Committee rosters", "copied", latest[m.CommitteeMembership]))
    if s.tab in {"votes", "overview"}:
        years = db.execute(
            select(func.min(session.year_start), func.max(session.year_end))
            .join(b, b.session_id == session.id)
            .join(v, v.bill_id == b.id)
            .where(session.id.in_(period))
        ).one()
        if years[0]:
            span = (
                f"{years[0]}–{str(years[1])[-2:]}"
                if years[1] and years[1] != years[0]
                else str(years[0])
            )
            updates.append((f"Roll calls · session {span}", "updated", latest[v]))
    elif s.tab == "committees":
        updates.append(("Committee rosters", "copied", latest[m.CommitteeMembership]))
        updates.append(("Bills", "updated", latest[b]))
    elif s.tab in {"bills", "authors"}:
        updates.append(("Bills", "updated", latest[b]))
    if s.year:
        period = period.where(session.year_start <= s.year, session.year_end >= s.year)
    if s.tab == "committees":
        action = m.BillAction
        referrals = (
            select(
                action.committee_id,
                func.array_agg(func.distinct(b.bill_key)).label("bills"),
            )
            .join_from(action, b, b.id == action.bill_id)
            .where(
                action.committee_id.is_not(None),
                action.action_text.op("~*")(r"\m(re-?)?referred( to\M|[[:space:]]*$)"),
            )
            .group_by(action.committee_id)
            .subquery()
        )
        stmt = (
            select(
                *_columns(
                    committee.id,
                    committee.name,
                    code=committee.code,
                    chamber=select(m.Chamber.chamber_type)
                    .where(m.Chamber.id == committee.chamber_id)
                    .scalar_subquery(),
                    members=select(
                        func.nullif(
                            func.count(
                                func.distinct(m.CommitteeMembership.legislator_id)
                            ),
                            0,
                        )
                    )
                    .where(m.CommitteeMembership.committee_id == committee.id)
                    .scalar_subquery(),
                    _referred_bills=referrals.c.bills,
                    # No held referral is unknown, never zero, so it sorts last.
                    _referred_count=func.cardinality(referrals.c.bills),
                    _path=func.concat(
                        "/legislature/committees/", committee.id, "/members"
                    ),
                    session=session.name,
                    _source=committee.profile_url,
                    _retrieved=committee.updated_at,
                )
            )
            .join_from(committee, session, session.id == committee.session_id)
            .outerjoin(referrals, referrals.c.committee_id == committee.id)
            .where(session.id.in_(period))
        )
        stmt = _search(stmt, s.q, committee.name, committee.code)
    elif s.tab == "overview":
        # Count each source independently. Joining vote or roster rows to the
        # bill list would count a bill once for each recorded vote or member.
        roll_calls = (
            select(func.count(v.id))
            .join_from(v, b, b.id == v.bill_id)
            .where(b.session_id == session.id)
            .correlate(session)
            .scalar_subquery()
        )
        has_roster = (
            select(m.CommitteeMembership.id)
            .where(m.CommitteeMembership.committee_id == committee.id)
            .exists()
        )
        committees_with_roster = (
            select(func.count(committee.id))
            .where(committee.session_id == session.id, has_roster)
            .correlate(session)
            .scalar_subquery()
        )
        chamber = m.Chamber.chamber_type
        stmt = (
            select(
                *_columns(
                    session.id,
                    session.name,
                    bills=func.count(b.id),
                    house_bills=func.count(b.id).filter(chamber == m.ChamberType.house),
                    senate_bills=func.count(b.id).filter(
                        chamber == m.ChamberType.senate
                    ),
                    recorded_roll_calls=roll_calls,
                    committees_with_roster=committees_with_roster,
                    session_type=session.session_type,
                    session_id=cast(session.id, String),
                    session_name=session.name,
                    first_year=session.year_start,
                    last_year=session.year_end,
                )
            )
            .select_from(session)
            .outerjoin(b, b.session_id == session.id)
            .outerjoin(m.Chamber, m.Chamber.id == b.chamber_id)
            .where(session.id.in_(period))
            .group_by(session.id)
        )
        stmt = _search(stmt, s.q, session.name)
    else:
        # Keep legal-title searches working while naming results from what readers
        # can use: the current summary title or the Legislature's short description.
        label = func.coalesce(
            case((b.has_current_summary, func.nullif(func.btrim(b.short_title), ""))),
            func.nullif(func.btrim(b.description), ""),
            func.concat(b.file_type, " ", b.file_number),
        )
        # HF 5, HF5 and HF 0005 name one number within each covered session.
        reference = re.fullmatch(r"(HF|SF)\s*0*(\d{1,6})", s.q, re.I)
        query = "" if reference else s.q
        fields = dict(
            bill=b.bill_key,
            _source=b.official_url,
            _path=func.concat("/bills/", b.bill_key),
            _retrieved=b.updated_at,
        )
        if s.tab == "authors":
            fields.update(
                author_role=author.role,
                bill_title=label,
                _legislator=person.id,
                _author_slug=person.slug,
            )
            stmt = (
                select(*_columns(author.id, person.full_name, **fields))
                .join_from(author, b, b.id == author.bill_id)
                .join(person, person.id == author.legislator_id)
            )
            if query:
                stmt = stmt.where(
                    or_(
                        name_words_contain(person.full_name, query),
                        b.bill_key.icontains(query, autoescape=True),
                        label.icontains(query, autoescape=True),
                        b.title.icontains(query, autoescape=True),
                    )
                )
            if s.subject:
                stmt = stmt.where(person.slug == s.subject)
        elif s.tab == "votes":
            fields.update(
                motion=v.motion_text,
                reported_result=v.result_text,
                yes=v.yes_count,
                no=v.no_count,
                occurred_at=v.occurred_at,
                _file_type=b.file_type,
                _file_number=b.file_number,
                # 0 yes and 0 no is a roll call without counts, never a tie.
                _margin=case(
                    ((v.yes_count == 0) & (v.no_count == 0), None),
                    else_=func.abs(v.yes_count - v.no_count),
                ),
                _source=func.coalesce(v.official_url, b.official_url),
                _path=func.concat("/votes/", v.id),
                _retrieved=v.updated_at,
            )
            if s.subject:
                member_vote = m.VoteRecord
                fields.update(
                    legislator=person.full_name,
                    recorded_vote=member_vote.vote_value,
                    _locator=func.concat(
                        b.bill_key, " · roll call ", v.id, " · ", person.full_name
                    ),
                )
                stmt = (
                    select(*_columns(member_vote.id, b.bill_key, **fields))
                    .join_from(member_vote, v, v.id == member_vote.vote_event_id)
                    .join(b, b.id == v.bill_id)
                    .join(person, person.id == member_vote.legislator_id)
                    .where(person.id.in_(selected))
                )
            else:
                stmt = select(*_columns(v.id, b.bill_key, **fields)).join_from(
                    v, b, b.id == v.bill_id
                )
            stmt = _search(stmt, query, b.bill_key, v.motion_text, label, b.title)
        else:
            # Older rows stop at "referred to" or "See"; add what the current
            # action names from its own stored fields (see bill_status_text).
            action = m.BillAction
            # Name the target only when every action with that text on the bill's
            # latest action day names the same one; otherwise the status stays as
            # written, so a referral is never given another chamber's committee.
            target = case(
                (func.lower(action.action_text) == "see", action.action_description),
                else_=action.committee_name,
            )
            named = (
                select(
                    case(
                        (func.count(func.distinct(target)) == 1, func.min(target)),
                        else_=None,
                    )
                )
                .where(
                    action.bill_id == b.id,
                    action.action_text == b.current_status,
                    action.action_at.is_not(None),
                    func.date(func.timezone("America/Chicago", action.action_at))
                    == func.date(func.timezone("America/Chicago", b.latest_action_at)),
                    func.coalesce(target, "") != "",
                )
                .correlate(b)
                .scalar_subquery()
            )
            fields.update(
                latest_action=b.latest_action_at,
                _summary_available=b.has_current_summary,
                status=case(
                    (
                        b.current_status.op("~*")(r"(\mto|^see)$"),
                        func.btrim(func.concat(b.current_status, " ", named)),
                    ),
                    else_=b.current_status,
                ),
                _file_type=b.file_type,
                _file_number=b.file_number,
                chamber=select(m.Chamber.chamber_type)
                .where(m.Chamber.id == b.chamber_id)
                .scalar_subquery(),
            )
            stmt = select(*_columns(b.id, label, **fields))
            if query:
                named_author = (
                    select(author.id)
                    .join(person, person.id == author.legislator_id)
                    .where(
                        author.bill_id == b.id,
                        name_words_contain(person.full_name, query),
                    )
                    .exists()
                )
                stmt = stmt.where(
                    or_(
                        b.bill_key.icontains(query, autoescape=True),
                        label.icontains(query, autoescape=True),
                        b.title.icontains(query, autoescape=True),
                        named_author,
                    )
                )
        if reference:
            stmt = stmt.where(
                func.upper(b.file_type) == reference[1].upper(),
                b.file_number == int(reference[2]),
            )
        stmt = stmt.where(b.session_id.in_(period))
        if s.chamber:
            stmt = stmt.where(
                b.chamber_id.in_(
                    select(m.Chamber.id).where(
                        m.Chamber.chamber_type == m.ChamberType(s.chamber)
                    )
                )
            )
    if s.tab == "overview":
        order = ("session_type", "-first_year", "-last_year", "title", "key")
    elif s.tab == "votes" and s.sort == "num":
        # House before Senate, then the number as a number (HF 999 before HF 1014).
        order = ("_file_type", "_file_number", "-occurred_at", "key")
    elif s.tab == "votes" and s.sort == "close":
        # Smallest gap between recorded yes and no first; a roll call without counts last.
        order = ("_margin", "-occurred_at", "_file_type", "_file_number", "key")
    elif s.tab == "votes":
        # Roll calls carry a date without a time, so same-day rows read in bill order.
        order = ("-occurred_at", "_file_type", "_file_number", "key")
    elif s.tab == "bills" and s.sort == "num":
        # House before Senate, then the number as a number (HF 999 before HF 1014).
        order = ("_file_type", "_file_number", "key")
    elif s.tab == "bills":
        # Every matching bill, newest action first; bills without a dated action last.
        order = ("-latest_action", "_file_type", "_file_number", "key")
    elif s.tab == "committees" and s.sort == "referred":
        order = ("-_referred_count", "title", "key")
    else:
        order = ("title", "key")
    return SourceList(
        stmt,
        _version(parts),
        LEG,
        "https://www.leg.mn.gov/leg/legis",
        order=order,
        session_name=session_name,
        updates=updates,
    )


def _account_list_source(db, s):
    """Select the same source rows that the account directory or payment list displays."""
    from alethical.api.services import finance_account_research as accounts

    filters = s.account_list
    release = accounts._release(db)
    if s.tab == "committees-and-pacs":
        filings = live_filings_snapshot(db)
        if not filings:
            return None
        source = _register(db, s.model_copy(update={"q": "", "year": None}))
        matches = accounts.account_query(
            filings, release, s.year, filters.category, filters.subtype, s.q
        ).subquery()
        source.statement = source.statement.where(
            m.CampaignFinanceFiler.registration_number.in_(
                select(matches.c.registration_number)
            )
        )
        source.version = accounts.account_version(
            filings, release, s.q, filters.subtype
        )
        return source
    source = _money(db, s.model_copy(update={"q": ""}))
    if source is None or source.statement is None:
        return source
    if s.tab == "expenditures":
        row = accounts.E
        where = accounts._filters(s.q, row.vendor_name, row.committee_name, row.purpose)
        where.extend(accounts.expense_category(filters.category))
    else:
        row = accounts.G
        where = [
            row.receipt_type == "Contribution",
            *accounts._filters(s.q, row.contributor, row.recipient),
        ]
        if filters.category != "all":
            where.append(accounts._group() == filters.category)
    source.statement = source.statement.where(*where)
    source.known_total = None
    return source


def _source_list(db, s):
    if s.account_list is not None:
        return _account_list_source(db, s)
    if (
        s.topic in {"vendors", "donors"}
        or s.topic == "campaign-finance"
        and s.tab in {"contributions", "expenditures"}
    ):
        return _money(db, s)
    readers = {
        "campaign-finance": _register,
        "pcr": _pcr,
        "lobbying": _lobby,
        "elections": _elections,
        "bills": _bills,
    }
    return readers[s.topic](db, s)


def _records(db, s):
    source = _source_list(db, s)
    if (
        source
        and not s.sort
        and s.tab in {"payments", "expenditures", "giving-history", "contributions"}
    ):
        date_key = "payment_date" if source.kind == "payment" else "received_on"
        source.order = ("-" + date_key, "key")
    if source and s.sort:
        if s.sort == "name":
            source.order = ("title", "key")
        elif s.sort == "amount":
            source.order = ("-amount", "key")
        elif s.sort == "newest":
            source.order = (
                ("-payment_date", "key")
                if source.kind == "payment"
                else ("-received_on", "key")
            )
    return source


def _scalar(value):
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if value is None or isinstance(value, (int, str, bool, float)):
        return value
    return str(value)


def _record(s, src, row):
    from alethical.api.services import investigation_documents

    key = str(row["key"])
    name = row["title"] or "Name not given"
    ident = f"{s.topic}:{s.tab}:{key}"
    version = src.version
    evidence_id = f"{ident}:{version}"
    if src.kind == "contribution":
        evidence_id = f"{src.source_id}:{key}"
    elif src.kind.endswith("_group") or s.tab in {
        "overview",
        "districts",
        "clients-and-organizations",
    }:
        # A filtered aggregate is not interchangeable with the same name or year in a different query.
        unused = {
            name
            for name in (
                "recipient",
                "gifts_only",
                "account_list",
                "client_type",
                "industry",
                "session",
                "chamber",
            )
            if not getattr(s, name)
        }
        if not s.subject:
            unused.update(("subject", "subject_kind"))
        scoped = s.model_dump_json(exclude=unused)
        evidence_id += f":{_version([scoped])}"
    facts = {
        k: _scalar(v)
        for k, v in row.items()
        if not k.startswith("_")
        and k not in {"key", "title", "vendor_state", "vendor_city"}
    }
    locator = (
        row.get("_locator")
        or f"{TOPICS[s.topic][0]}, {s.tab.replace('-', ' ')}, {name}"
    )
    if src.kind in {"payment", "contribution"}:
        locator = f"Board {src.kind if src.kind == 'contribution' else 'expenditure'} download, record {key}"
    citation = dict(
        source=src.publisher,
        source_url=row.get("_source") or src.link,
        source_version=version,
        retrieved_at=_scalar(row.get("_retrieved") or src.retrieved),
        locator=locator,
    )
    citations = [citation]
    if row.get("_register_source"):
        citations.append(
            dict(
                citation,
                source_url=row["_register_source"],
                locator="Active lobbyist register",
            )
        )
    exports = {}
    qualifications = []
    path = row.get("_path")
    if path and (s.topic, s.tab) == ("campaign-finance", "filings"):
        # The Board catalogue extends further back than committee totals.
        year = row["filing_year"]
        if 2015 <= year <= datetime.now(ZoneInfo("America/Chicago")).year:
            # Row numbers belong to a particular Board catalogue copy.
            path += "?" + urlencode(
                {"year": year, "report": key, "report_snapshot": src.source_id}
            )
        else:
            path = None
            qualifications.append("Committee totals unavailable for this filing year")
    if src.ranked_gifts is not None:
        period = {"year": s.year} if s.year else {}
        if row.get("person_id"):
            path = (
                "/people/"
                + row["person_id"]
                + ("?" + urlencode(period) if period else "")
            )
        elif row.get("_filed_name"):
            gift_scope = "filed_individuals" if row["_split"] else "individuals"
            doing_refunds = not row["records"]
            path = "/research/donors?" + urlencode(
                dict(
                    tab="giving-history",
                    subject_kind="filed_refunds" if doing_refunds else gift_scope,
                    subject=row["_filed_name"],
                    version=version
                    if row["_split"] or doing_refunds
                    else row["_money_version"],
                    **({} if doing_refunds else {"gifts_only": "true"}),
                    **period,
                )
            )
        if row.get("refunds_count"):
            citations.append(
                dict(
                    citation,
                    source_url=row["_refund_source"],
                    retrieved_at=_scalar(row["_refund_retrieved"]),
                    locator="Board expenditure download, contribution refunds paid",
                )
            )
    elif s.topic == "donors" and s.tab == "organizations" and row.get("_filed_name"):
        path = "/research/donors?" + urlencode(
            dict(
                tab="giving-history",
                subject_kind=s.tab,
                subject=row["_filed_name"],
                version=version,
                **({"year": s.year} if s.year else {}),
            )
        )
    elif s.topic == "donors" and s.tab == "overview":
        path = "/research/donors?" + urlencode(
            {
                "tab": "giving-history",
                "subject_kind": "filed_type"
                if row.get("_type") is not None
                else "type_missing",
                "subject": row.get("_type") or "Not given",
                "version": version,
                **({"year": s.year} if s.year else {}),
            }
        )
    elif s.topic == "elections" and row.get("_race_id") is not None:
        path = "/money/races/house?" + urlencode(
            {"election": row["election"], "race": row["_race_id"]}
        )
    elif src.kind == "contribution" and row.get("registration"):
        path = "/money/committees/" + quote(str(row["registration"]), safe="")
    elif s.topic == "lobbying" and s.tab == "reported-spending":
        client_id = row.get("principal_id")
        if client_id and re.fullmatch(r"[1-9][0-9]*", client_id):
            path = "/lobbying/principals/" + client_id
    elif s.topic == "lobbying" and s.tab == "clients-and-organizations":
        if row.get("_spending"):
            path = "/lobbying/principals/" + str(row["client_id"])
        else:
            path = "/research/lobbying?" + urlencode(
                {
                    "tab": "registrations",
                    "subject_kind": "client",
                    "subject": row["client_id"],
                    "version": version,
                }
            )
    if src.kind == "payment":
        evidence_id = f"{src.expense_release.expenditures.snapshot_id}:{key}"
        original = investigation_documents.original_board_citation(
            dict(
                amount=row["amount"],
                unpaid_amount=row["unpaid_amount"],
                committee_reg_num=row["payer_registration"],
                vendor_name=row["payee_as_filed"],
                vendor_city=row["vendor_city"],
                vendor_state=row["vendor_state"],
                year=row["filing_year"],
                transaction_date=row["payment_date"],
                type=row["transaction_type"],
                purpose=row["purpose_as_filed"],
                in_kind=row["in_kind"],
            ),
            source_dataset="expenditures",
        )
        if original:
            citations.append(original.model_dump(mode="json"))
        else:
            qualifications.append("Original filing row not verified")
        name = f"{row['payer'] or 'Payer not given'} → {name}"
        exports["payment"] = [
            dict(
                **facts,
                scope_and_period=str(s.year) if s.year else "All held filing years",
                match_basis="Research filters",
                source=src.publisher,
                source_link=src.link,
                row_locator=locator,
                source_version=version,
            )
        ]
    result = dict(
        id=ident,
        evidence_key=evidence_id,
        kind=src.kind,
        title=name,
        fields=facts,
        citations=citations,
        qualifications=qualifications,
        export_rows=exports,
    )
    if src.ranked_gifts is not None:
        result["employers_as_filed"] = row["_employers"]
    if "_summary_available" in row:
        result["summary_available"] = row["_summary_available"]
        result["official_bill_url"] = row["_source"]
    if s.topic == "bills" and s.tab == "committees":
        referred = sorted(row.get("_referred_bills") or [])
        result["fields"]["bills_referred"] = len(referred) or None
        result["referred_bills"] = referred
    if s.topic == "elections" and s.tab == "races-and-candidates":
        result["candidate_names"] = [
            name for name in row.get("_candidate_labels") or [] if name
        ]
    if s.topic == "lobbying" and s.tab == "clients-and-organizations":
        classification = lobbying.client_classifications().get(str(row["client_id"]))
        if classification:
            result["client_classification"] = classification
    if path:
        result["path"] = path
    return result


def _pin(version, requested):
    if requested and requested != version:
        raise HTTPException(
            409, "The source has changed. Open the current records before saving"
        )


def _bound(total):
    if total > MAX_FINDINGS:
        raise HTTPException(
            413,
            f"This scope contains {total:,} records. Narrow the filters, select specific rows, or save the search",
        )


def _page_shape(s, version, findings, total, gaps, offset, state="ready"):
    return dict(
        title=TOPICS[s.topic][0],
        tabs=tabs(s.topic),
        active_tab=s.tab,
        sort_options=sort_options(s),
        scope=s.model_dump(
            exclude={
                key
                for key in ("recipient", "gifts_only", "account_list")
                if not getattr(s, key)
            }
        ),
        findings=findings,
        total=total,
        source_version=version,
        gaps=gaps,
        state=state,
        has_more=total is not None and offset + len(findings) < total,
    )


def navigation(scope):
    """Labels for a topic whose specialist reader already supplies the records."""
    return _page_shape(scope, None, [], None, [], 0, "navigation")


def _fcc_finding(s, ready, row, ident):
    fields = {
        k: ", ".join(map(str, v)) if isinstance(v, list) else v
        for k, v in row.items()
        if k
        not in {
            "key",
            "name",
            "label",
            "minnesota_station",
            "minnesota_key",
            "_publisher_url",
            "_content_hash",
        }
    }
    title = row.get("name") or row.get("label") or row["key"]
    locator = row.get("file_id") or row.get("folder") or row.get("ident") or row["key"]
    citation = dict(
        source="FCC Public Inspection Files",
        source_url=row.get("_publisher_url") or FCC_SITE,
        source_version=ready.release_id,
        retrieved_at=None,
        locator=str(locator),
    )
    if row.get("_content_hash"):
        citation["source_content_hash"] = row["_content_hash"]
    finding = dict(
        id=ident,
        evidence_key=f"fcc:{s.tab}:{ready.release_id}:{row['key']}",
        kind="filing" if s.tab == "all-filings" else "record",
        title=title,
        fields=fields,
        citations=[citation],
        qualifications=[],
        export_rows={},
    )
    if s.tab == "all-filings" and row.get("pdf") == "saved":
        saved_key = row.get("minnesota_key") or ("national-" + row["key"])
        finding["path"] = "/media-buys/files/" + quote(saved_key, safe="")
    elif s.tab == "advertisers":
        finding["qualifications"] = ["Folder name as printed · Not checked"]
        finding["path"] = "/research/media-buys?" + urlencode(
            {"tab": "all-filings", "q": row["label"], "year": s.year}
        )
    elif row.get("minnesota_station"):
        finding["path"] = "/media-buys/stations/" + quote(
            row["minnesota_station"], safe=""
        )
    return finding


def _fcc_original_url(manager):
    value = fcc._text(manager)
    return (
        f"https://files.fcc.gov/download/{value}.pdf"
        if fcc.UUID.fullmatch(value or "")
        else None
    )


def _fcc_page_evidence(ready, rows):
    """Read the publisher link and the verified copy date together for the visible filings."""
    if not rows:
        return
    from contextlib import closing

    keys = [row["key"].split("|", 2) for row in rows]
    binds = ", ".join("(?,?,?)" for _ in keys)
    query = (
        f"WITH wanted(service,entity,file) AS (VALUES {binds}) "
        "SELECT o.service,o.entity_id,f.file_id,f.manager,f.saved_on FROM wanted w "
        "JOIN outlets o ON o.service=w.service AND o.entity_id=w.entity "
        "JOIN filings f ON f.outlet_id=o.id AND f.file_id=w.file"
    )
    params = [
        v
        for service, entity, file in keys
        for v in (service, entity, fcc._compact(file))
    ]
    with closing(fcc._open(ready.path)) as connection:
        evidence = {
            fcc._key(r): (_fcc_original_url(r["manager"]), r["saved_on"])
            for r in connection.execute(query, params)
        }
    for row in rows:
        row["_publisher_url"], row["saved_on"] = evidence.get(row["key"], (None, None))


def _fcc(db, s, *, limit, offset, version, ids, freeze, checking_saved=False):
    try:
        ready = fcc.FILES.current(db)
    except LookupError:
        return _page_shape(
            s, None, [], None, ["The FCC index is unavailable"], offset, "unavailable"
        )
    _pin(ready.release_id, version)
    if s.year is None:
        # Match the existing national reader's opening year and freeze it with the query.
        s = s.model_copy(update={"year": int(ready.meta["index_through"][:4])})

    def get(page):
        if s.tab == "all-filings":
            page_data = fcc.filings(
                ready,
                include_hash=True,
                q=s.q,
                year=s.year,
                doctype=s.doctype,
                pdf_only=s.pdf_only,
                sort=s.sort or "date",
                page=page,
            )
            _fcc_page_evidence(ready, page_data["rows"])
            return page_data
        reader = fcc.advertisers if s.tab == "advertisers" else fcc.outlets
        return reader(ready, q=s.q, year=s.year, page=page)

    prefix = f"{s.topic}:{s.tab}:"
    first_page = offset // fcc.PAGE_SIZE + 1
    if first_page > fcc.MAX_PAGE:
        raise HTTPException(422, "Choose a page within this index")
    pages = {}
    wanted = None
    if ids is not None:
        wanted = set(ids)
        _bound(len(wanted))
        try:
            needed = {
                int(key.removeprefix(prefix).split("/", 1)[0])
                for key in wanted
                if key.startswith(prefix)
            }
        except ValueError as exc:
            raise HTTPException(
                422, "A selected filing is outside this search"
            ) from exc
        if any(p < 1 or p > fcc.MAX_PAGE for p in needed):
            raise HTTPException(422, "Choose a page within this index")
        needed = sorted(needed or {1})
    else:
        pages[first_page] = get(first_page)
        total = pages[first_page]["total"]
        if freeze:
            _bound(total)
        end = total if freeze else min(total, offset + limit)
        needed = range(
            first_page, max(first_page, (end + fcc.PAGE_SIZE - 1) // fcc.PAGE_SIZE) + 1
        )
    found = []
    for page in needed:
        contents = pages.get(page) or get(page)
        total = contents["total"]
        for i, row in enumerate(contents["rows"]):
            index = (page - 1) * fcc.PAGE_SIZE + i
            ident = f"{prefix}{page}/{row['key']}"
            if wanted is not None and ident not in wanted:
                continue
            if wanted is None and not freeze and not offset <= index < offset + limit:
                continue
            found.append(_fcc_finding(s, ready, row, ident))
    if not checking_saved and wanted is not None and wanted != {r["id"] for r in found}:
        raise HTTPException(422, "A selected filing is outside this search")
    result = _page_shape(s, ready.release_id, found, total, [], offset)
    if s.tab == "all-filings":
        result["filing_about"] = fcc.about(ready.meta)
    return result


def _ordered(query, rel, src):
    for key in src.order:
        if key == "row_order":
            expr = rel.c._row
        else:
            expr = rel.c[key.lstrip("-")]
            if key.startswith("-"):
                expr = expr.desc().nulls_last()
        query = query.order_by(expr)
    return query


def _donor_recipients(db, gifts):
    """One registered recipient across spellings; separate literal names when unregistered."""
    rows = gifts.subquery()
    registration = func.nullif(rows.c.registration, "")
    filed = func.nullif(rows.c.recipient, "")
    unregistered_name = case((registration.is_(None), filed))
    amount = func.sum(rows.c.amount)
    name = func.min(filed)
    grouped = (
        select(
            registration.label("registration"),
            name.label("name"),
            func.count().label("count"),
            amount.label("amount"),
            (func.count() - func.count(rows.c.amount)).label("missing"),
        )
        .group_by(registration, unregistered_name)
        .order_by(
            amount.desc().nulls_last(),
            name.asc().nulls_last(),
            registration.asc().nulls_last(),
        )
    )
    result = []
    for row in db.execute(grouped).mappings():
        reg, label = row["registration"], row["name"]
        key = (
            "reg:" + reg
            if reg is not None
            else "name:" + label
            if label is not None
            else "missing:"
        )
        result.append(
            {
                "key": key,
                "name": label or "Recipient not reported",
                "registration": reg,
                "count": row["count"],
                "amount": _scalar(row["amount"]),
                "missing": row["missing"],
            }
        )
    return result


def read(
    db,
    scope,
    *,
    limit=25,
    offset=0,
    version=None,
    ids=None,
    freeze=False,
    checking_saved=False,
):
    try:
        s = check(ResearchScope.model_validate(scope))
    except ValidationError as exc:
        raise HTTPException(422, "These Research filters are unavailable") from exc
    if checking_saved:
        # One saved finding can also belong to other lists. Only query this list's IDs.
        prefix = f"{s.topic}:{s.tab}:"
        ids = [key for key in ids if key.startswith(prefix)]
    if s.topic == "media-buys":
        return _fcc(
            db,
            s,
            limit=limit,
            offset=offset,
            version=version,
            ids=ids,
            freeze=freeze,
            checking_saved=checking_saved,
        )
    src = _records(db, s)
    if src is None or src.statement is None:
        if freeze and not checking_saved:
            raise HTTPException(
                409, "Open an available source before saving these records"
            )
        page = _page_shape(
            s,
            None,
            [],
            None,
            src.gaps if src else ["No published source is available for this list"],
            offset,
            "unavailable",
        )
        if src is not None and src.giving_years is not None:
            page["giving_years"] = list(db.scalars(src.giving_years))
        return page
    filings = (s.topic, s.tab) == ("campaign-finance", "filings")
    if filings:
        finance_versions._check_token(version or None, src.version)
    else:
        _pin(src.version, version)
    rel = src.statement.subquery()
    query = select(rel)
    wanted = None if ids is None else set(ids)
    prefix = f"{s.topic}:{s.tab}:"
    ballot_selection = (
        s.topic == "elections"
        and s.tab in {"races-and-candidates", "results"}
        and wanted is not None
        and any(":candidate:" in key for key in wanted)
    )
    # Count matching filings and ranked groups while sorting them. Avoid
    # running the full search or aggregate twice to show the page count.
    count_on_page = (
        wanted is None
        and not freeze
        and (src.kind.endswith("_group") or (filings and src.known_total is None))
    )
    total = src.known_total
    count_query = select(func.count()).select_from(rel)
    if count_on_page:
        query = query.add_columns(func.count().over().label("_total"))
    if wanted is None and freeze:
        if total is None:
            total = db.scalar(count_query)
        _bound(total)
    elif wanted is not None:
        _bound(len(wanted))
        if any(not key.startswith(prefix) for key in wanted):
            raise HTTPException(422, "A selected record is outside this list")
        keys = [key[len(prefix) :] for key in wanted]
        if ballot_selection:
            keys = [key.rsplit(":candidate:", 1)[0] for key in keys]
        if "_row" in rel.c:
            if any(not k.isascii() or not k.isdecimal() or len(k) > 10 for k in keys):
                raise HTTPException(422, "A selected row is outside this file")
            query = query.where(rel.c._row.in_([int(k) for k in keys]))
        else:
            query = query.where(rel.c.key.in_(keys))
        total = len(wanted)
    query = _ordered(query, rel, src)
    if not freeze:
        query = query.offset(offset).limit(limit)
    rows = db.execute(query).mappings().all()
    if src.ranked_gifts is not None:
        rows = donor_ranking.add_gift_details(db, rows, src.ranked_gifts)
    if count_on_page and rows:
        total = rows[0]["_total"]
    if total is None:
        # A short page proves the exact end. An empty page beyond the first
        # cannot distinguish an empty scope from an offset past its last row.
        if len(rows) < limit and (rows or offset == 0):
            total = offset + len(rows)
        else:
            total = db.scalar(count_query)
    found = [_record(s, src, r) for r in rows]
    if ballot_selection:
        from alethical.api.services.investigation_election_rows import (
            selected_candidates,
        )

        found = selected_candidates(db, rows, found, wanted, results=s.tab == "results")
    elif (
        not freeze
        and s.topic == "elections"
        and s.tab in {"races-and-candidates", "results"}
        and rows
    ):
        from alethical.api.services.investigation_election_rows import add_candidates

        add_candidates(db, rows, found, results=s.tab == "results")
    if (
        not freeze
        and s.topic == "lobbying"
        and s.tab in {"lobbyists", "clients-and-organizations"}
    ):
        from alethical.api.services import lobbying_activity

        activity = lobbying_activity.read()["rows"]
        for finding in found:
            field = "registration" if s.tab == "lobbyists" else "client_id"
            key = str(finding["fields"][field])
            compare = "registration" if s.tab == "lobbyists" else "entity_id"
            finding["activity"] = [
                {
                    "description": row["activity"],
                    "date": row["date"],
                    "sources": row["sources"],
                }
                for row in activity
                if str(row[compare]) == key
            ]
    if not freeze and s.topic == "bills" and s.tab == "authors" and rows:
        links = m.LegislatorCampaignCommittee
        registers = {}
        for leader, reg, label in db.execute(
            select(
                links.legislator_id,
                links.registration_number,
                links.committee_name_as_reviewed,
            )
            .where(
                links.legislator_id.in_({r["_legislator"] for r in rows}),
                links.decision == m.CommitteeLinkReviewDecision.confirmed,
            )
            .order_by(links.committee_name_as_reviewed, links.registration_number)
        ):
            registers.setdefault(leader, []).append(
                {"name": label, "path": "/money/committees/" + quote(reg, safe="")}
            )
        for record, original in zip(found, rows, strict=True):
            record["author_path"] = "/legislators/" + quote(
                original["_author_slug"], safe=""
            )
            record["campaign_accounts"] = registers.get(original["_legislator"], [])
    if not checking_saved and wanted is not None and wanted != {r["id"] for r in found}:
        raise HTTPException(422, "A selected record is outside this list")
    page = _page_shape(s, src.version, found, total, src.gaps, offset)
    if not freeze and wanted is None and src.donor_categories is not None:
        page["giving_years"] = list(db.scalars(src.donor_years))
        groups = {row.category: row for row in db.execute(src.donor_categories)}
        page["donor_categories"] = [
            {
                "label": label,
                "key": key,
                "records": row.records,
                "amount": str(row.amount) if row.amount is not None else None,
                "missing": row.missing,
            }
            for key, label in DONOR_CATEGORIES.items()
            if (row := groups.get(key)) is not None
        ]
    if not freeze and wanted is None and src.donor_gifts is not None:
        page["recipients"] = _donor_recipients(db, src.donor_gifts)
        page["giving_years"] = list(db.scalars(src.giving_years))
    if not freeze and (s.topic, s.tab) == ("lobbying", "clients-and-organizations"):
        page["client_filters"] = lobbying.classification_options()
    if s.session:
        page["session_name"] = src.session_name
    if src.updates:
        page["updates"] = [
            {
                "label": label,
                "verb": verb,
                "date": (
                    when.astimezone(ZoneInfo("America/Chicago")).date().isoformat()
                    if when
                    else None
                ),
            }
            for label, verb, when in src.updates
        ]
    return page


def resolve_findings(db, scope, source_version, ids: Sequence[str] | None = None):
    if not source_version:
        raise HTTPException(409, "Open the current records before saving")
    data = read(db, scope, version=source_version, ids=ids, freeze=True)
    if data["state"] != "ready":
        raise HTTPException(409, "Open an available source before saving these records")
    return {key: data[key] for key in ("scope", "source_version", "findings", "gaps")}


def _fcc_stream_rows(connection, s):
    """Walk the published, immutable SQLite indexes in exactly the native list order."""
    year = int(s.year)
    if s.tab == "all-filings":
        span = connection.execute(
            "SELECT first_id, last_id FROM years WHERE year=?", (year,)
        ).fetchone()
        if span is None:
            return
        where = ["f.id BETWEEN ? AND ?"]
        args = list(span)
        words = fcc.filing_expression(s.q, year)
        if words:
            # The numeric year must exist in the file itself before naming its FTS table.
            table = f"filings_fts_{year}"
            where.append(f"f.id IN (SELECT rowid FROM {table} WHERE {table} MATCH ?)")
            args.append(words)
        if s.doctype == "orders":
            where.append("f.orderish=1")
        if s.pdf_only:
            where.append("f.pdf=1")
        query = f"SELECT {fcc.FILING_FIELDS}, f.manager, f.saved_on FROM {fcc.ROW_SOURCE} WHERE {' AND '.join(where)} ORDER BY f.{'name_rank' if s.sort == 'name' else 'id'}"
        for row in connection.execute(query, args):
            yield {
                **fcc._filing_row(row, include_hash=True),
                "saved_on": row["saved_on"],
                "_publisher_url": _fcc_original_url(row["manager"]),
            }
        return
    expression = fcc.match_expression(s.q)
    args = [year]
    if s.tab == "advertisers":
        where = "d.year=?"
        if expression:
            where += (
                " AND d.id IN (SELECT rowid FROM folders_fts WHERE folders_fts MATCH ?)"
            )
            args.append(expression)
        query = (
            "SELECT d.id,d.label,d.path,d.filings,d.with_pdf,o.name AS station,o.service FROM folders d "
            f"JOIN outlets o ON o.id=d.outlet_id WHERE {where} ORDER BY d.label COLLATE NOCASE,d.id"
        )
        for row in connection.execute(query, args):
            yield dict(
                key=f"folder-{row['id']}",
                label=row["label"],
                folder=row["path"],
                station=row["station"],
                service=fcc.SERVICE_LABEL.get(row["service"], row["service"]),
                filings=row["filings"],
                with_pdf=row["with_pdf"],
            )
        return
    where = ""
    if expression:
        where = (
            "WHERE o.id IN (SELECT rowid FROM outlets_fts WHERE outlets_fts MATCH ?)"
        )
        args.append(expression)
    query = (
        "SELECT o.id,o.name,o.service,o.ident,o.place,o.years,o.mn_station,y.filings,y.with_pdf FROM outlets o "
        f"LEFT JOIN outlet_years y ON y.outlet_id=o.id AND y.year=? {where} ORDER BY o.name COLLATE NOCASE,o.id"
    )
    for row in connection.execute(query, args):
        yield dict(
            key=f"outlet-{row['id']}",
            name=row["name"],
            service=fcc.SERVICE_LABEL.get(row["service"], row["service"]),
            ident=row["ident"],
            place=row["place"],
            years=[int(y) for y in row["years"].split(",") if y],
            filings=row["filings"] or 0,
            with_pdf=row["with_pdf"] or 0,
            minnesota_station=row["mn_station"],
        )


def iter_snapshot_pages(db, scope, source_version, page_size=250, *, on_gaps=None):
    """Yield every matching finding in pinned list order, in bounded pages.

    The workspace owns the repeatable-read PostgreSQL transaction for the entire stream.
    An open read-only SQLite descriptor pins its original file even if a new release
    replaces its path. Cancellation closes either cursor immediately.
    """
    from contextlib import closing
    from itertools import batched
    import sqlite3

    if not source_version:
        raise HTTPException(409, "Open the current source before saving")
    if not 1 <= page_size <= 1000:
        raise ValueError("page_size must be 1 through 1000")
    try:
        s = check(ResearchScope.model_validate(scope))
    except ValidationError as exc:
        raise HTTPException(422, "These Research filters are unavailable") from exc
    if s.topic == "media-buys":
        try:
            ready = fcc.FILES.current(db)
        except LookupError as exc:
            raise HTTPException(
                409, "The named FCC search file is unavailable"
            ) from exc
        _pin(ready.release_id, source_version)
        if s.year is None:
            s = s.model_copy(update={"year": int(ready.meta["index_through"][:4])})
        try:
            connection = fcc._open(ready.path)
        except sqlite3.OperationalError as exc:
            raise HTTPException(
                409, "The FCC search file changed. Open the records again"
            ) from exc
        with closing(connection):
            if on_gaps is not None:
                on_gaps([])
            rows = (
                _fcc_finding(
                    s,
                    ready,
                    row,
                    f"{s.topic}:{s.tab}:{i // fcc.PAGE_SIZE + 1}/{row['key']}",
                )
                for i, row in enumerate(_fcc_stream_rows(connection, s))
            )
            for page in batched(rows, page_size):
                yield list(page)
        return
    source = _records(db, s)
    if source is None or source.statement is None:
        raise HTTPException(409, "The named source is unavailable")
    _pin(source.version, source_version)
    if on_gaps is not None:
        on_gaps(list(source.gaps))
    rel = source.statement.subquery()
    query = _ordered(select(rel), rel, source).execution_options(yield_per=page_size)
    with db.execute(query) as cursor:
        for batch in cursor.mappings().partitions(page_size):
            if source.ranked_gifts is not None:
                batch = donor_ranking.add_gift_details(db, batch, source.ranked_gifts)
            yield [_record(s, source, r) for r in batch]
