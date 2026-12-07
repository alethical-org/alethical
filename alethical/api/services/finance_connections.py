"""Direct, source-backed relations. No traversal or combined money across edges."""

from __future__ import annotations

import hashlib
import json
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any, Literal
from uuid import UUID

from sqlalchemy import (
    String,
    Text,
    and_,
    any_,
    case,
    cast,
    column,
    false,
    func,
    literal,
    null,
    or_,
    select,
    text,
    true,
    union_all,
    values,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.exc import DBAPIError
from sqlalchemy.sql import Select, visitors
from sqlalchemy.sql.elements import ColumnClause

from alethical.api.services import (
    committee_finance,
    identity_confirmations as identities,
)
from alethical.api.services import lobbying, tv_ads as station_reader
from alethical.api.services.finance_name_matching import (
    configure_discovery,
    indexed_discovery_match,
    discovery_text,
)
from alethical.api.services.campaign_finance_payments import linkable_committees
from alethical.db import models as m
from alethical.pipeline import campaign_finance_graph_summary as summary
from alethical.pipeline import campaign_finance_reader as reader

Relationship = Literal[
    "all",
    "contributions",
    "payments",
    "lobbying_representation",
    "campaign_account",
    "station_advertiser",
    "station_payer",
    "station_named",
    "station_agency",
]
RELATIONSHIPS = [
    "contributions",
    "payments",
    "lobbying_representation",
    "campaign_account",
    "station_advertiser",
    "station_payer",
    "station_named",
    "station_agency",
]
NODE_COLUMNS = tuple(
    f"{side}_{field}"
    for side in ("from", "to")
    for field in ("key", "kind", "id", "label", "role")
)
# Every grouped column participates, including distinct roles of the same identity.
# SQL uses C collation so the database and Python compare text in the same order.
MONEY_ORDER = (
    "from_key",
    "to_key",
    "from_label",
    "to_label",
    "dataset",
    "from_role",
    "to_role",
    "from_kind",
    "to_kind",
    "from_id",
    "to_id",
)


@dataclass(frozen=True)
class _MoneyGroup:
    base: Select
    grouped: Select
    keys: Select
    dataset: str
    account_number: Any
    account_name: Any
    account_side: str
    identifiers: dict


class BroadGraphBusy(Exception):
    """Another broad graph read owns the shared database's hash budget."""


@contextmanager
def _hash_budget(db, enabled):
    """Give one broad query room to group without changing pooled defaults.

    The transaction lock works across API processes and the transaction pooler.
    Each hash node gets at most 3500kB * 8, with at most one parallel worker;
    this is a per-node budget, not a bound on the database's total memory use.
    Other reads retain their settings. A failed SQL transaction must roll back.
    """
    if not enabled:
        yield
        return
    held, work, work_bytes, multiplier, workers = db.execute(
        text("""SELECT pg_try_advisory_xact_lock(4606286, 1),
            current_setting('work_mem'),
            pg_size_bytes(current_setting('work_mem')),
            current_setting('hash_mem_multiplier'),
            current_setting('max_parallel_workers_per_gather')""")
    ).one()
    if not held:
        raise BroadGraphBusy()
    configure = text("""SELECT set_config('work_mem',:work,true),
        set_config('hash_mem_multiplier',:multiplier,true),
        set_config('max_parallel_workers_per_gather',:workers,true)""")
    db.execute(
        configure,
        {
            "work": f"{min(work_bytes // 1024, 3500)}kB",
            "multiplier": "8",
            "workers": str(min(int(workers), 1)),
        },
    )
    failed_sql = False
    try:
        yield
    except DBAPIError:
        # A failed transaction refuses another statement. Its rollback clears
        # both the local settings and the lock; never mask the original error.
        failed_sql = True
        raise
    finally:
        if not failed_sql:
            db.execute(
                configure, {"work": work, "multiplier": multiplier, "workers": workers}
            )


def _identity_maps(db):
    confirmations = list(
        db.scalars(select(m.IdentityConfirmation).where(m.IdentityConfirmation.active))
    )
    entities = {
        str(c.entity_id): identities._today(db, c.entity_id) for c in confirmations
    }
    entities = {
        key: entity for key, entity in entities.items() if entity.status == "active"
    }
    identifiers = {
        (c.record_kind, c.record_key): entities[str(c.entity_id)]
        for c in confirmations
        if str(c.entity_id) in entities and c.record_kind not in identities._PRINTED
    }
    printed_entities = {
        kind: {
            str(c.entity_id): entities[str(c.entity_id)]
            for c in confirmations
            if c.record_kind == kind and str(c.entity_id) in entities
        }
        for kind in identities._PRINTED
    }
    # Every printed name an active confirmation covers, whatever its identity's
    # standing: those names are read from their raw rows, never from the summary.
    confirmed_names = {
        kind: {c.record_key for c in confirmations if c.record_kind == kind}
        for kind in identities._PRINTED
    }
    return printed_entities, identifiers, confirmed_names


def _target(kind, record_id, role=None, version=None):
    if kind in {"person", "organization"}:
        return {"kind": "identity", "id": record_id}
    if kind == "printed_name":
        if role in {"donor", "vendor", "independent_vendor"}:
            return {"kind": "printed_name", "id": record_id, "role": role}
        if role == "agency":
            return {"kind": "agency", "id": station_reader.agency_key(record_id)}
        return None
    if kind == "election":
        # A checked election connection names a specific held race, not a route slug.
        return None
    return {"kind": kind, "id": record_id, **({"version": version} if version else {})}


def _node(kind, record_id, label, *, role=None, version=None, identifiers=None):
    record_id = str(record_id)
    entity = (identifiers or {}).get((kind, record_id))
    if entity:
        kind, record_id, label = entity.kind, str(entity.id), entity.name
    prefix = "identity" if kind in {"person", "organization"} else kind
    key = f"{prefix}:{role + ':' if kind == 'printed_name' and role else ''}{record_id}"
    if version:
        key += ":" + version
    return {
        "key": key,
        "kind": kind,
        "record_id": record_id,
        "label": label,
        "role": role,
        "unresolved": kind == "printed_name",
        **({"version_id": version} if version else {}),
        "target": _target(kind, record_id, role, version),
    }


def _edge(
    relation,
    start,
    end,
    source,
    *,
    key,
    count=1,
    amount=None,
    amount_state="not_applicable",
    first=None,
    last=None,
    undated=0,
    first_year=None,
    last_year=None,
    period_basis="not_applicable",
):
    return {
        "id": relation + ":" + str(key),
        "from": start["key"],
        "to": end["key"],
        "relationship": relation,
        "amount": str(amount) if amount is not None else None,
        "amount_state": amount_state,
        "record_count": count,
        "first_date": first,
        "last_date": last,
        "undated_count": undated,
        "first_year": first_year,
        "last_year": last_year,
        "period_basis": period_basis,
        "source": source,
        "_nodes": [start, end],
    }


def _matches(edge, query, focus):
    return (
        not query or any(discovery_text(query, n["label"]) for n in edge["_nodes"])
    ) and (not focus or focus in (edge["from"], edge["to"]))


def _column_node(kind, record_id, label, role, identifiers):
    """Five SQL columns for a node, using only explicit identifier confirmations."""
    record_id = cast(record_id, String)
    prefix = "printed_name:" + role + ":" if kind == "printed_name" else kind + ":"
    defaults = [
        literal(prefix) + record_id,
        literal(kind),
        record_id,
        label,
        literal(role),
    ]
    mapped = {
        key: entity
        for (held_kind, key), entity in identifiers.items()
        if held_kind == kind
    }
    if not mapped:
        return defaults
    values = [
        {key: "identity:" + str(e.id) for key, e in mapped.items()},
        {key: e.kind for key, e in mapped.items()},
        {key: str(e.id) for key, e in mapped.items()},
        {key: e.name for key, e in mapped.items()},
    ]
    return [
        case(value, value=record_id, else_=default)
        for value, default in zip(values, defaults)
    ] + [literal(role)]


# The per-row inputs every money group is built from, whether a row comes from
# the publish-time summary (1 row per distinct inputs and year, with its counts
# and sums) or from a raw payment row (counts of 1). The first 8 decide a group's
# nodes; the rest are added up.
INPUT_NAMES = (
    "number",
    "account_name",
    "name",
    "donor_number",
    "payment_type",
    "transfer_number",
    "transfer_name",
    "entity_id",
    "year",
    "record_count",
    "amount_sum",
    "missing_amounts",
    "first_date",
    "last_date",
    "undated",
    "position",
)
KEY_INPUTS = INPUT_NAMES[:8]


def _aggregate_money_rows(rows, dataset, where=()):
    records = func.sum(rows.c.record_count)
    all_amounts = func.coalesce(func.sum(rows.c.missing_amounts), 0) == 0
    all_dates = func.coalesce(func.sum(rows.c.undated), 0) == 0
    all_years = (
        func.coalesce(func.sum(rows.c.record_count).filter(rows.c.year.is_(None)), 0)
        == 0
    )
    whole_period = all_dates | all_years
    return (
        select(
            *(rows.c[name] for name in NODE_COLUMNS),
            literal(dataset).label("dataset"),
            func.array_agg(rows.c.printed_name.distinct())
            .filter(rows.c.printed_name.is_not(None))
            .label("printed_names"),
            func.array_agg(rows.c.position.distinct())
            .filter(rows.c.position.is_not(None))
            .label("positions"),
            func.coalesce(
                func.sum(rows.c.record_count).filter(rows.c.position.is_(None)), 0
            ).label("position_missing_count"),
            records.label("count"),
            case(
                (all_amounts & whole_period, func.sum(rows.c.amount_sum)),
                else_=None,
            ).label("amount"),
            case(
                (~all_amounts, "incomplete"),
                (whole_period, "reported"),
                else_="incomplete_period",
            ).label("amount_state"),
            case((all_dates, "dates"), (all_years, "years"), else_="unknown").label(
                "period_basis"
            ),
            func.min(rows.c.year).label("first_year"),
            func.max(rows.c.year).label("last_year"),
            func.min(rows.c.first_date).label("first"),
            func.max(rows.c.last_date).label("last"),
            func.sum(rows.c.undated).label("undated"),
        )
        .where(*where)
        .group_by(*(rows.c[name] for name in NODE_COLUMNS))
    )


def _text_or_null(column):
    return cast(null(), Text) if column is None else column


def _graph_inputs(db, source, graph, *, entities, confirmed_names, summary_held, year):
    """The rows a dataset contributes to the graph, in the shape of INPUT_NAMES.

    A snapshot with summary rows is read from them, except the printed names an
    active confirmation covers: a confirmation claims records 1 by 1, so those
    names are read from their raw rows with the per-record confirmation join.
    A snapshot without summary rows reads every raw row, as before the summary.
    """
    model = graph.model
    confirmation, record = m.IdentityConfirmation, m.IdentityConfirmedRecord
    parts = []
    names = sorted(confirmed_names) if summary_held else None
    if summary_held:
        rows = summary.Summary
        part = select(
            rows.account_number,
            rows.account_name,
            rows.printed_name,
            rows.donor_number,
            rows.payment_type,
            rows.transfer_number,
            rows.transfer_name,
            cast(null(), confirmation.entity_id.type),
            rows.year,
            rows.record_count,
            rows.amount_sum,
            rows.missing_amount_count,
            rows.first_date,
            rows.last_date,
            rows.undated_count,
            rows.position,
        ).where(rows.snapshot_id == source.snapshot_id)
        if names:
            part = part.where(
                or_(rows.printed_name.is_(None), rows.printed_name.not_in(names))
            )
        if year is not None:
            part = part.where(rows.year == year)
        parts.append(part)
    if not summary_held or names:
        kind = {
            reader.Dataset.contributions: "donor_name",
            reader.Dataset.expenditures: "payee_name",
            reader.Dataset.independent_expenditures: "independent_payee_name",
        }[graph.dataset]
        spec = identities._PRINTED[kind]
        part = select(
            graph.account_number,
            graph.account_name,
            graph.printed_name,
            _text_or_null(graph.donor_number),
            _text_or_null(graph.payment_type),
            _text_or_null(graph.transfer_number),
            _text_or_null(graph.transfer_name),
            confirmation.entity_id
            if entities
            else cast(null(), confirmation.entity_id.type),
            graph.year,
            literal(1),
            graph.amount,
            case((graph.amount.is_(None), 1), else_=0),
            graph.date,
            graph.date,
            case((graph.date.is_(None), 1), else_=0),
            _text_or_null(getattr(model, "for_against", None)),
        ).select_from(model)
        if entities:
            part = part.outerjoin(
                record, (record.fingerprint == spec.fingerprint(kind)) & record.active
            ).outerjoin(
                confirmation,
                (confirmation.id == record.confirmation_id)
                & confirmation.active
                & (confirmation.record_kind == kind)
                & (confirmation.record_key == graph.printed_name),
            )
        part = part.where(model.snapshot_id == source.snapshot_id, *graph.eligible())
        if names:
            part = part.where(graph.printed_name.in_(names))
        if year is not None:
            part = part.where(graph.year == year)
        parts.append(part)
    parts = [
        part.with_only_columns(
            *(c.label(name) for c, name in zip(part.selected_columns, INPUT_NAMES))
        )
        for part in parts
    ]
    if len(parts) == 1:
        return parts[0].subquery("graph_inputs")
    return union_all(*parts).subquery("graph_inputs")


def _money_groups(
    db,
    release,
    kind,
    *,
    entities,
    identifiers,
    confirmed_names,
    summary_held,
    file_years,
    query,
    year,
    focus,
):
    spec = identities._PRINTED[kind]
    graph = summary.GRAPH_INPUTS[spec.dataset]
    model = graph.model
    source = release.file_for(spec.dataset)
    is_gift = kind == "donor_name"
    role = {
        "donor_name": "donor",
        "payee_name": "vendor",
        "independent_payee_name": "independent_vendor",
    }[kind]
    inputs = _graph_inputs(
        db,
        source,
        graph,
        entities=entities,
        confirmed_names=confirmed_names,
        summary_held=summary_held,
        year=year,
    )
    number, account_name, name = inputs.c.number, inputs.c.account_name, inputs.c.name
    account = _column_node(
        "committee",
        number,
        func.coalesce(account_name, literal("Committee ") + number),
        "committee",
        identifiers,
    )
    unnamed_account = _column_node(
        "printed_name", account_name, account_name, "recipient", identifiers
    )
    account = [
        case((number.is_not(None), a), else_=b)
        for a, b in zip(account, unnamed_account)
    ]
    printed = _column_node("printed_name", name, name, role, identifiers)
    years = None
    if is_gift:
        if summary_held:
            donor_numbers = db.scalars(
                select(summary.Summary.donor_number)
                .where(
                    summary.Summary.snapshot_id == source.snapshot_id,
                    summary.Summary.donor_number.is_not(None),
                )
                .distinct()
            ).all()
        else:
            donor_numbers = db.scalars(
                select(model.contrib_reg_num)
                .where(
                    model.snapshot_id == source.snapshot_id,
                    model.contrib_reg_num.is_not(None),
                )
                .distinct()
            ).all()
        held_filers = linkable_committees(db, release, donor_numbers)
        registered = _column_node(
            "committee",
            inputs.c.donor_number,
            func.coalesce(name, literal("Committee ") + inputs.c.donor_number),
            "committee",
            identifiers,
        )
        registered_filer = inputs.c.donor_number == any_(
            literal(sorted(held_filers), type_=ARRAY(String))
        )
        printed = [
            case((registered_filer, a), else_=b) for a, b in zip(registered, printed)
        ]
    entity_key = cast(inputs.c.entity_id, String)
    if entities:
        values = [
            {key: "identity:" + str(e.id) for key, e in entities.items()},
            {key: e.kind for key, e in entities.items()},
            {key: str(e.id) for key, e in entities.items()},
            {key: e.name for key, e in entities.items()},
        ]
        printed = [
            case(value, value=entity_key, else_=default)
            for value, default in zip(values, printed)
        ] + [literal(role)]
    if kind == "payee_name":
        # Contributions in the spending file name their recipient separately
        # from a processor/vendor. A vendor confirmation cannot identify it.
        transfer_number = func.nullif(inputs.c.transfer_number, "0")
        transfer = (inputs.c.payment_type == "Contribution") & or_(
            inputs.c.transfer_name.is_not(None), transfer_number.is_not(None)
        )
        transfer_label = func.coalesce(
            inputs.c.transfer_name, literal("Committee ") + transfer_number
        )
        # The filter belongs only to the recipient numbers. Available years cover
        # the entire saved file, including rows that cannot form a graph edge.
        if summary_held:
            numbers = db.scalars(
                select(func.nullif(summary.Summary.transfer_number, "0"))
                .where(
                    summary.Summary.snapshot_id == source.snapshot_id,
                    summary.Summary.payment_type == "Contribution",
                    func.nullif(summary.Summary.transfer_number, "0").is_not(None),
                )
                .distinct()
            ).all()
            years = file_years
            if years is None:
                years = db.scalars(
                    select(model.year)
                    .where(
                        model.snapshot_id == source.snapshot_id,
                        model.year.is_not(None),
                    )
                    .distinct()
                ).all()
        else:
            file_years_held, numbers = db.execute(
                select(
                    func.array_agg(model.year.distinct()).filter(
                        model.year.is_not(None)
                    ),
                    func.array_agg(
                        func.nullif(model.affected_committee_reg_num, "0").distinct()
                    ).filter(
                        (model.type == "Contribution")
                        & func.nullif(model.affected_committee_reg_num, "0").is_not(
                            None
                        )
                    ),
                ).where(model.snapshot_id == source.snapshot_id)
            ).one()
            years = file_years_held or []
        held_recipients = linkable_committees(db, release, numbers or [])
        registered = _column_node(
            "committee", transfer_number, transfer_label, "committee", identifiers
        )
        unresolved = _column_node(
            "printed_name", transfer_label, transfer_label, "recipient", identifiers
        )
        registered_recipient = transfer_number == any_(
            literal(sorted(held_recipients), type_=ARRAY(String))
        )
        recipient = [
            case((registered_recipient, a), else_=b)
            for a, b in zip(registered, unresolved)
        ]
        printed = [case((transfer, a), else_=b) for a, b in zip(recipient, printed)]
    start, end = (printed, account) if is_gift else (account, printed)
    names = NODE_COLUMNS
    columns = [value.label(label) for value, label in zip(start + end, names)]
    base = select(
        *columns,
        (
            case((transfer, transfer_label), else_=inputs.c.name)
            if kind == "payee_name"
            else inputs.c.name
        ).label("printed_name"),
        *(inputs.c[name] for name in INPUT_NAMES[8:]),
    ).select_from(inputs)
    rows = base.subquery()
    where = []
    if query:
        where.append(
            or_(
                indexed_discovery_match(rows.c.from_label, query),
                indexed_discovery_match(rows.c.to_label, query),
            )
        )
    if focus:
        where.append(or_(rows.c.from_key == focus, rows.c.to_key == focus))
    grouped = _aggregate_money_rows(rows, source.dataset.value, where)
    # Many rows share the same node inputs. Reduce those first, before repeating
    # identifier/confirmation expressions for every row, and keep the final
    # distinct step because several raw inputs can resolve to one identity.
    raw = (
        select(*(inputs.c[name] for name in KEY_INPUTS))
        .select_from(inputs)
        .distinct()
        .subquery("graph_key_inputs")
    )

    def input_column(element):
        if isinstance(element, ColumnClause):
            return raw.corresponding_column(element)
        return None

    key_columns = [visitors.replacement_traverse(c, {}, input_column) for c in columns]
    # This unfiltered key set is used only by the broad path. Filtered requests
    # retain the grouped statement with its original label/focus predicates.
    keys = (
        select(*key_columns, literal(source.dataset.value).label("dataset"))
        .select_from(raw)
        .distinct()
    )
    if years is None:
        years = file_years
    if years is None:
        years = db.scalars(
            select(model.year)
            .where(model.snapshot_id == source.snapshot_id, model.year.is_not(None))
            .distinct()
        ).all()
    return _MoneyGroup(
        base,
        grouped,
        keys,
        source.dataset.value,
        number,
        account_name,
        "to" if is_gift else "from",
        identifiers,
    ), years


def _money_page(db, release, groups, *, year, offset, limit, budget=False):
    """Page all money sources in SQL without loading the skipped edges into Python."""
    if not groups:
        return [], 0
    # Count and page the same materialized groups rather than aggregating every
    # source twice. The left join retains the total on empty and past-last pages.
    grouped = union_all(*groups).cte("money_groups")
    totals = select(func.count().label("total")).select_from(grouped).subquery()
    page = (
        select(grouped)
        .order_by(*(grouped.c[name].collate("C") for name in MONEY_ORDER))
        .offset(offset)
        .limit(limit)
        .subquery()
    )
    with _hash_budget(db, budget):
        selected = db.execute(
            select(totals.c.total, page)
            .select_from(totals.outerjoin(page, true()))
            .order_by(*(page.c[name].collate("C") for name in MONEY_ORDER))
        ).all()
    result, total = [], 0
    for row in selected:
        data = row._mapping
        total = data["total"]
        if data["dataset"] is None:
            continue
        dataset = reader.Dataset(data["dataset"])
        source = release.file_for(dataset)
        relation = (
            "contributions" if dataset == reader.Dataset.contributions else "payments"
        )
        nodes = [
            _node(
                data[side + "_kind"],
                data[side + "_id"],
                data[side + "_label"],
                role=data[side + "_role"],
            )
            for side in ("from", "to")
        ]
        printed_side = 0 if dataset == reader.Dataset.contributions else 1
        if nodes[printed_side]["kind"] in {"person", "organization"}:
            nodes[printed_side]["printed_names"] = sorted(data["printed_names"] or [])
        key = hashlib.sha256(
            json.dumps(
                [source.dataset.value, year] + [data[n] for n in NODE_COLUMNS],
                ensure_ascii=False,
            ).encode()
        ).hexdigest()
        result.append(
            _edge(
                relation,
                nodes[0],
                nodes[1],
                {
                    "dataset": source.dataset.value,
                    "snapshot_id": str(source.snapshot_id),
                    "url": source.source_url,
                    "copied_at": release.copied_at(dataset),
                },
                key=key,
                count=data["count"],
                amount=data["amount"],
                amount_state=data["amount_state"],
                first=data["first"],
                last=data["last"],
                undated=data["undated"],
                first_year=data["first_year"],
                last_year=data["last_year"],
                period_basis=data["period_basis"],
            )
        )
        if dataset == reader.Dataset.independent_expenditures:
            result[-1]["positions"] = sorted(data["positions"] or [])
            result[-1]["position_missing_count"] = data["position_missing_count"]
    return result, total


def _account_predicate(group, chosen):
    """An indexed superset; the complete node tuple still decides membership."""
    numbers, names = set(), set()
    side = group.account_side
    for row in chosen:
        kind, record_id = row[side + "_kind"], row[side + "_id"]
        if kind == "committee":
            numbers.add(record_id)
        elif kind in {"person", "organization"}:
            matches = {
                key
                for (held_kind, key), entity in group.identifiers.items()
                if held_kind == "committee" and str(entity.id) == record_id
            }
            if not matches:
                return true()
            numbers.update(matches)
        elif kind == "printed_name":
            names.add(record_id)
        else:
            return true()
    predicates = []
    if numbers:
        predicates.append(
            group.account_number == any_(literal(sorted(numbers), type_=ARRAY(String)))
        )
    if names:
        predicates.append(
            group.account_number.is_(None)
            & (group.account_name == any_(literal(sorted(names), type_=ARRAY(String))))
        )
    return or_(*predicates) if predicates else false()


def _broad_page(db, release, groups, other, *, year, offset, limit):
    """Count exact keys, merge the page, then total only its displayed money rows.

    The request's pinned view covers both queries. The SQL key window can include
    len(other) extra rows for the merge, but the metrics VALUES table has at most
    the requested page size, never that potentially large skipped window.
    """
    keys = union_all(*(group.keys for group in groups)).cte("graph_keys")
    totals = select(func.count().label("total")).select_from(keys).subquery()
    money_offset = max(0, offset - len(other))
    local_offset = offset - money_offset
    page = (
        select(keys)
        .order_by(*(keys.c[name].collate("C") for name in MONEY_ORDER))
        .offset(money_offset)
        .limit(limit + local_offset)
        .subquery()
    )
    with _hash_budget(db, True):
        found = db.execute(
            select(totals.c.total, page).select_from(totals.outerjoin(page, true()))
        ).all()
        total = found[0]._mapping["total"]
        # Money tuples are unique on MONEY_ORDER. Other source datasets are
        # disjoint, so their ID tie-breaker only compares other/other edges.
        combined = [
            (tuple(row._mapping[n] for n in MONEY_ORDER), row._mapping, None)
            for row in found
            if row._mapping["dataset"] is not None
        ]
        combined.extend((_edge_order(edge), None, edge) for edge in other)
        combined.sort(key=lambda item: item[0])
        selected = combined[local_offset : local_offset + limit]
        chosen = [row for _, row, edge in selected if edge is None]
        result = [edge for _, _, edge in selected if edge is not None]
        filtered = []
        for i, group in enumerate(groups):
            held = [row for row in chosen if row["dataset"] == group.dataset]
            if not held:
                continue
            rows = group.base.where(_account_predicate(group, held)).subquery()
            picked = (
                values(
                    *(column(name, String) for name in NODE_COLUMNS),
                    name="picked_" + str(i),
                )
                .data([tuple(row[n] for n in NODE_COLUMNS) for row in held])
                .alias()
            )
            filtered.append(
                _aggregate_money_rows(rows, group.dataset).join(
                    picked, and_(*(rows.c[n] == picked.c[n] for n in NODE_COLUMNS))
                )
            )
        if filtered:
            edges, _ = _money_page(
                db, release, filtered, year=year, offset=0, limit=len(chosen)
            )
            result.extend(edges)
    result.sort(key=_edge_order)
    return result, total


def _edge_order(edge):
    start, end = edge["_nodes"]
    # Same complete tuple as MONEY_ORDER. Money groups are unique on this tuple;
    # the final ID only distinguishes repeated non-money checks of the same relation.
    return (
        edge["from"],
        edge["to"],
        start["label"],
        end["label"],
        edge["source"]["dataset"],
        start["role"] or "",
        end["role"] or "",
        start["kind"],
        end["kind"],
        start["record_id"],
        end["record_id"],
        edge["id"],
    )


def _accounts(db, identifiers, year):
    link = m.LegislatorCampaignCommittee
    edges, years = [], set()
    for row, person in db.execute(
        select(link, m.Legislator)
        .join(m.Legislator, m.Legislator.id == link.legislator_id)
        .where(
            link.decision == m.CommitteeLinkReviewDecision.confirmed,
            link.withdrawn_at.is_(None),
        )
    ):
        first, last = row.first_year_as_reviewed, row.last_year_as_reviewed
        interval = range(0)
        if (
            first
            and last
            and len(first) == len(last) == 4
            and first.isdecimal()
            and last.isdecimal()
            and 1900 <= int(first) <= int(last) <= 2200
        ):
            interval = range(int(first), int(last) + 1)
        years.update(interval)
        if year is not None and year not in interval:
            continue
        edges.append(
            _edge(
                "campaign_account",
                _node(
                    "legislator", person.id, person.full_name, identifiers=identifiers
                ),
                _node(
                    "committee",
                    row.registration_number,
                    row.committee_name_as_reviewed,
                    role="committee",
                    identifiers=identifiers,
                ),
                {
                    "dataset": "campaign_committee_confirmation",
                    "url": None,
                    "copied_at": row.reviewed_at,
                    "first_year": first,
                    "last_year": last,
                },
                key=row.id,
            )
        )
    return edges, years


def _lobbying(db, identifiers, year):
    pair = lobbying.published_pair(db)
    if pair is None:
        return [], False
    # The active list does not establish a historical representation interval.
    if year is not None:
        return [], True
    edges = []
    for association, lobbyist in db.execute(
        select(m.LobbyistAssociation, m.LobbyistRow)
        .join(
            m.LobbyistRow,
            (m.LobbyistRow.snapshot_id == m.LobbyistAssociation.snapshot_id)
            & (
                m.LobbyistRow.registration_number
                == m.LobbyistAssociation.registration_number
            ),
        )
        .where(m.LobbyistAssociation.snapshot_id == pair.lobbyist_snapshot_id)
    ):
        edges.append(
            _edge(
                "lobbying_representation",
                _node(
                    "lobbyist",
                    lobbyist.registration_number,
                    lobbyist.formatted_name,
                    identifiers=identifiers,
                ),
                _node(
                    "principal",
                    association.entity_id,
                    association.principal_name,
                    identifiers=identifiers,
                ),
                {
                    "dataset": "lobbyist_register",
                    "snapshot_id": str(pair.lobbyist_snapshot_id),
                    "url": pair.lobbyist_source_url,
                    "copied_at": pair.copied_at,
                },
                key=f"{lobbyist.registration_number}:{association.position}",
            )
        )
    return edges, True


@station_reader.projection
def _station_edges(db, identifiers, year):
    documents = db.info["tv_projection"]["documents"]
    checks = station_reader._original_checks(db)
    edges, years = [], set()
    fields = {
        "agency_name": ("station_agency", "agency"),
        "advertiser": ("station_advertiser", "advertiser"),
        "payer": ("station_payer", "payer"),
    }
    for version, document in documents.items():
        if document.year is not None:
            years.add(document.year)
        if year is not None and year != document.year:
            continue
        file_key = station_reader.file_key(document.facility_id, document.file_id)
        file = _node("file", file_key, document.name, version=document.content_hash)
        file["saved_at"] = document.first_seen_at
        source = {
            "dataset": "station_file",
            "url": document.url,
            "copied_at": document.first_seen_at,
            "file_key": file_key,
            "version_id": document.content_hash,
        }
        for fact in checks["facts"].get(version, []):
            if fact.status != "checked" or fact.field not in fields:
                continue
            relation, role = fields[fact.field]
            edges.append(
                _edge(
                    relation,
                    _node("printed_name", fact.value, fact.value, role=role),
                    file,
                    {**source, "page": fact.page, "quote": fact.quote},
                    key=fact.id,
                )
            )
        for connection in checks["connections"].get(version, []):
            if connection.status != "checked" or connection.kind not in {
                "committee",
                "candidate",
                "principal",
                "election",
            }:
                continue
            snapshot = connection.target_snapshot or {}
            role = str(snapshot.get("role") or "named").casefold()
            relation = "station_" + (
                role if role in {"advertiser", "payer"} else "named"
            )
            edges.append(
                _edge(
                    relation,
                    _node(
                        connection.kind,
                        connection.target_id,
                        str(snapshot.get("label") or connection.target_id),
                        identifiers=identifiers,
                    ),
                    file,
                    {**source, "page": connection.page, "quote": connection.quote},
                    key=connection.id,
                )
            )
    return edges, years, bool(documents)


def _summaries(db, release):
    """Which of the release's snapshots have summary rows, with each file's years.

    1 statement for the 3 files. A snapshot with summary rows is read from them;
    its year choices come from the file's own measured ``rows_by_year``, which
    counts every row of the file, including rows that cannot form a graph edge,
    exactly as the raw read's ``DISTINCT year`` does. A snapshot whose measured
    years are not held (``None``) reads its years from the raw rows, so no year
    choice is ever lost.
    """
    snapshot = m.CampaignFinanceSnapshot
    wanted = [release.file_for(dataset).snapshot_id for dataset in reader.Dataset]
    held = db.execute(
        select(snapshot.id, snapshot.rows_by_year).where(
            snapshot.id.in_(wanted),
            select(summary.Summary.id)
            .where(summary.Summary.snapshot_id == snapshot.id)
            .exists(),
        )
    ).all()
    return {
        snapshot_id: sorted(int(year) for year in rows_by_year)
        if isinstance(rows_by_year, dict)
        and all(str(year).lstrip("-").isdigit() for year in rows_by_year)
        else None
        for snapshot_id, rows_by_year in held
    }


def connections(
    db,
    *,
    include_private_originals=False,
    query="",
    year=None,
    relationship: Relationship = "all",
    focus=None,
    limit=100,
    offset=0,
):
    committee_finance.pin_to_one_view(db)
    if query:
        configure_discovery(db)
    entities, identifiers, confirmed_names = _identity_maps(db)
    groups, years, unavailable = [], set(), []
    release = None
    if relationship in {"all", "contributions", "payments"}:
        try:
            release = committee_finance.current_release(db)
            if release is None:
                unavailable.append("campaign_finance")
            else:
                summarized = _summaries(db, release)
                for kind in ("donor_name", "payee_name", "independent_payee_name"):
                    if relationship != "all" and (kind == "donor_name") != (
                        relationship == "contributions"
                    ):
                        continue
                    try:
                        reader._refuse_if_rows_are_gone(
                            db, release, identities._PRINTED[kind].dataset
                        )
                    except reader.ReleaseNoLongerHeld:
                        unavailable.append(identities._PRINTED[kind].dataset.value)
                        continue
                    source = release.file_for(identities._PRINTED[kind].dataset)
                    grouped, held_years = _money_groups(
                        db,
                        release,
                        kind,
                        entities=entities[kind],
                        identifiers=identifiers,
                        confirmed_names=confirmed_names[kind],
                        summary_held=source.snapshot_id in summarized,
                        file_years=summarized.get(source.snapshot_id),
                        query=query,
                        year=year,
                        focus=focus,
                    )
                    groups.append(grouped)
                    years.update(held_years)
        except reader.ReleaseNoLongerHeld:
            unavailable.append("campaign_finance")
    other = []
    if relationship in {"all", "campaign_account"}:
        found, held_years = _accounts(db, identifiers, year)
        other.extend(found)
        years.update(held_years)
    if relationship in {"all", "lobbying_representation"}:
        found, available = _lobbying(db, identifiers, year)
        other.extend(found)
        if not available:
            unavailable.append("lobbying")
    if relationship == "all" or relationship.startswith("station_"):
        if include_private_originals:
            found, held_years, available = _station_edges(
                db, identifiers, year, originals=True
            )
            other.extend(found)
            years.update(held_years)
        else:
            available = False
        if not available:
            unavailable.append("station_file")
    other = [
        e
        for e in other
        if (relationship == "all" or e["relationship"] == relationship)
        and _matches(e, query, focus)
    ]
    if groups and not query and year is None and not focus:
        selected, money_total = _broad_page(
            db, release, groups, other, year=year, offset=offset, limit=limit
        )
    else:
        # Filtered reads keep their cheaper single grouped count/page statement.
        money_offset = max(0, offset - len(other))
        local_offset = offset - money_offset
        edges, money_total = _money_page(
            db,
            release,
            [group.grouped for group in groups],
            year=year,
            offset=money_offset,
            limit=limit + local_offset,
        )
        edges.extend(other)
        edges.sort(key=_edge_order)
        selected = edges[local_offset : local_offset + limit]
    total = money_total + len(other)
    nodes = {}
    for edge in selected:
        for node in edge["_nodes"]:
            previous = nodes.get(node["key"], {})
            names = set(previous.get("printed_names", [])) | set(
                node.get("printed_names", [])
            )
            nodes[node["key"]] = {
                **node,
                **({"printed_names": sorted(names)} if names else {}),
            }
    numbers = [n["record_id"] for n in nodes.values() if n["kind"] == "committee"]
    pointer = db.get(m.CampaignFinanceFilingCurrentSnapshot, True)
    kinds = (
        dict(
            db.execute(
                select(
                    m.CampaignFinanceFiler.registration_number,
                    m.CampaignFinanceFiler.kind,
                ).where(
                    m.CampaignFinanceFiler.snapshot_id == pointer.snapshot_id,
                    m.CampaignFinanceFiler.registration_number.in_(numbers),
                )
            ).all()
        )
        if numbers and pointer and pointer.snapshot_id
        else {}
    )
    for node in nodes.values():
        if node["kind"] == "committee" and node["record_id"] in kinds:
            node["register_kind"] = kinds[node["record_id"]].value
    # Identity nodes carry the identity's short reference (ORG-0042, PER-0042).
    identity_ids = {
        n["record_id"]
        for n in nodes.values()
        if n["kind"] in {"person", "organization"}
    }
    references = (
        dict(
            db.execute(
                select(
                    cast(m.IdentityEntity.id, String), m.IdentityEntity.reference
                ).where(
                    m.IdentityEntity.id.in_([UUID(value) for value in identity_ids])
                )
            ).all()
        )
        if identity_ids
        else {}
    )
    for node in nodes.values():
        if node["kind"] in {"person", "organization"}:
            node["reference"] = references.get(node["record_id"])
    if release is not None:
        money_nodes = {
            n["key"]: n
            for e in selected
            if e["relationship"] in {"contributions", "payments"}
            for n in e["_nodes"]
            if n["kind"] == "committee"
        }
        linkable = linkable_committees(
            db, release, [n["record_id"] for n in money_nodes.values()]
        )
        for key, node in money_nodes.items():
            if node["record_id"] not in linkable:
                nodes[key]["target"] = None
    return {
        "state": "partial"
        if unavailable and total
        else "unavailable"
        if unavailable
        else "reported"
        if total
        else "not_reported",
        "nodes": list(nodes.values()),
        "edges": [{k: v for k, v in e.items() if k != "_nodes"} for e in selected],
        "total": total,
        "has_more": offset + len(selected) < total,
        "limit": limit,
        "offset": offset,
        "q": query,
        "year": year,
        "relationship": relationship,
        "focus": focus,
        "years": sorted(years, reverse=True),
        "relationships": RELATIONSHIPS,
        "unavailable_sources": unavailable,
    }
