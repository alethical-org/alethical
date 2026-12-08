"""Read exact or confirmed source records. The Board's row number is local to one file."""

from __future__ import annotations

from collections import Counter
import hashlib
import json
import re
from urllib.parse import quote
from uuid import UUID

from sqlalchemy import and_, exists, or_, select
from sqlalchemy.orm import Session

from alethical.api.services import identity_confirmations as identities
from alethical.api.services import (
    investigation_documents,
    finance_role_records,
    finance_tracking_accounts as accounts,
)
from alethical.api.services.finance_payment_kinds import vendor_expense
from alethical.db import models as m

DONOR = "donor_name"
VENDORS = ("payee_name", "independent_payee_name")
REGISTERED_DONORS = (
    "Political Committee/Fund",
    "Candidate Committee",
    "Political Committee",
    "Political Fund",
    "Political Party Unit",
    "Party Unit",
)


def name_path(name, role):
    if not name:
        return None
    return (
        "/money/names/"
        + quote(name, safe="")
        + "?role="
        + ("donor" if role == "donor" else "payee")
    )


def committee_path(reg):
    return "/money/committees/" + quote(reg, safe="") if reg else None


def entity_for(db, key):
    try:
        ident = UUID(key)
    except ValueError:
        return None
    if not db.get(m.IdentityEntity, ident):
        return None
    entity = identities._today(db, ident)
    return entity if entity.status == "active" else None


def subject(db, release, role, kind, key, aliases):
    if role == "treasurer" and kind == "officer":
        appointments = accounts.terms(key)
        if appointments:
            return (
                key,
                appointments[0]["name_as_filed"],
                "/money/officers/" + quote(key, safe=""),
            )
        return None
    if role == "committee" and kind == "registration":
        filer = m.CampaignFinanceFiler
        pointer = m.CampaignFinanceFilingCurrentSnapshot
        name = db.scalar(
            select(filer.name)
            .join(pointer, pointer.snapshot_id == filer.snapshot_id)
            .where(
                pointer.id,
                filer.registration_number == key,
                filer.retained_from_snapshot_id.is_(None),
            )
        )
        if not name:
            notice = m.CampaignFinanceContributionNotice
            name = db.scalar(
                select(notice.tracking_copy["committee_name_as_filed"].astext)
                .where(
                    notice.registration_number == key,
                    notice.tracking_copy["committee_name_as_filed"].astext.is_not(None),
                )
                .order_by(notice.fetched_at.desc())
                .limit(1)
            )
        if not name:
            account = finance_role_records.documented_account(key)
            if account:
                name = account["name"]
        if name:
            return key, name, committee_path(key)
    elif kind == "identity":
        entity = entity_for(db, key)
        if entity:
            ids = [entity.id, *identities._merged_in(db, entity.id)]
            kinds = [DONOR, "committee"] if role == "donor" else VENDORS
            claims = m.IdentityConfirmation
            confirmed = db.scalar(
                select(
                    exists().where(
                        claims.entity_id.in_(ids),
                        claims.active,
                        claims.record_kind.in_(kinds),
                    )
                )
            )
            if not confirmed and not (
                role == "vendor" and any(a.entity_id in ids for a in aliases)
            ):
                return None
            prefix = "/people/" if entity.kind == "person" else "/organizations/"
            return str(entity.id), entity.name, prefix + str(entity.id)
    elif kind == "spelling":
        for source_kind in [DONOR] if role == "donor" else VENDORS:
            printed = identities._PRINTED[source_kind]
            model = printed.model
            where = [
                model.snapshot_id
                == getattr(release, printed.dataset.value + "_snapshot_id"),
                printed.name == key,
            ]
            if role == "donor":
                where.append(model.receipt_type == "Contribution")
            else:
                where.append(vendor_expense(model))
            if db.scalar(select(exists().where(*where))):
                return key, key, name_path(key, role)
    elif kind == "registration" and role == "donor":
        gift = m.CampaignFinanceContributionRow
        label = db.scalar(
            select(gift.contributor)
            .where(
                gift.snapshot_id == release.contributions_snapshot_id,
                gift.contrib_reg_num == key,
                gift.contrib_type.in_(REGISTERED_DONORS),
                gift.receipt_type == "Contribution",
                gift.contributor.is_not(None),
            )
            .order_by(gift.receipt_date.desc().nulls_last(), gift.row_number)
            .limit(1)
        )
        if label:
            return key, label, committee_path(key)
    if (role == "committee" and kind == "registration") or (
        role == "vendor" and kind == "spelling"
    ):
        from alethical.api.services import finance_tracking_approved

        return finance_tracking_approved.subject(db, role, key)
    return None


def identity_scope(db, watch, kind, approved_aliases):
    entity = entity_for(db, watch.subject_key)
    if not entity:
        return [], None, {}
    entity_ids = [entity.id, *identities._merged_in(db, entity.id)]
    confirmation = m.IdentityConfirmation
    scope = select(confirmation.id, confirmation.record_key).where(
        confirmation.active,
        confirmation.record_kind == kind,
        confirmation.entity_id.in_(entity_ids),
    )
    claims = db.execute(scope).all()
    aliases = (
        {a.name: a for a in approved_aliases if a.entity_id in entity_ids}
        if watch.role == "vendor"
        else {}
    )
    names = sorted({c.record_key for c in claims} | set(aliases))
    regs = []
    if kind == DONOR:
        regs = list(
            db.scalars(
                select(confirmation.record_key).where(
                    confirmation.active,
                    confirmation.record_kind == "committee",
                    confirmation.entity_id.in_(entity_ids),
                )
            )
        )
    if not names and not regs:
        return [], None, {}
    printed = identities._PRINTED[kind]
    record = m.IdentityConfirmedRecord
    # A confirmed spelling in this system normally covers selected records only.
    # Whole-name vendor aliases require a separate documented, checked decision.
    confirmed_row = exists(
        select(record.confirmation_id)
        .join(confirmation, confirmation.id == record.confirmation_id)
        .where(
            record.active,
            confirmation.active,
            confirmation.entity_id.in_(entity_ids),
            confirmation.record_kind == kind,
            confirmation.record_key == printed.name,
            record.fingerprint == printed.fingerprint(kind),
        )
    )
    direct = and_(
        printed.name.in_(names), or_(confirmed_row, printed.name.in_(list(aliases)))
    )
    if regs:
        direct = or_(
            direct,
            and_(
                printed.model.contrib_reg_num.in_(regs),
                printed.model.contrib_type.in_(REGISTERED_DONORS),
            ),
        )
    return names, direct, aliases


def mention_terms(names):
    # A text mention may omit a corporate suffix. This never broadens a direct payee match.
    values = set(names)
    suffixes = {
        "inc",
        "inc.",
        "incorporated",
        "llc",
        "l.l.c.",
        "ltd",
        "ltd.",
        "corp",
        "corp.",
    }
    for name in names:
        parts = name.rsplit(None, 1)
        if len(parts) == 2 and parts[1].casefold() in suffixes:
            short = parts[0].removesuffix(",")
            if len(short.split()) >= 2:
                values.add(short)
    return sorted(values, key=lambda s: (-len(s), s))


def row_fingerprint(row, model):
    """Hash every filed field. Coordinates are specific to one source copy."""
    filed = {
        c.name: getattr(row, c.name)
        for c in model.__table__.columns
        if c.name not in {"snapshot_id", "row_number"}
    }
    return hashlib.sha256(
        json.dumps(filed, default=str, sort_keys=True, ensure_ascii=False).encode()
    ).hexdigest()


def carried_numbers(db, kind, snapshot_id, current):
    """Find an already documented refund/correction verbatim if its new copy moved it."""
    documented = {
        key: record
        for key, record in current.items()
        if record.record.get("change_evidence")
        and record.kind in {"refund", "correction"}
    }
    if not documented:
        return []
    printed = identities._PRINTED[kind]
    field = "payer" if kind == DONOR else "payee"
    names = {event.record.get(field) for event in documented.values()}
    lookup = (
        select(printed.model)
        .where(printed.model.snapshot_id == snapshot_id, printed.name.in_(names))
        .order_by(printed.model.row_number)
    )
    counts = Counter()
    numbers = []
    for row in db.scalars(lookup):
        fp = row_fingerprint(row, printed.model)
        counts[fp] += 1
        if (fp, counts[fp], "direct") in documented:
            numbers.append(row.row_number)
    return numbers


def source_records(
    db: Session,
    release,
    watch,
    kind,
    aliases,
    *,
    documented_rows=(),
    shortened_mentions=(),
):
    printed = identities._PRINTED[kind]
    model = printed.model
    dataset = printed.dataset.value
    snapshot = db.get_one(
        m.CampaignFinanceSnapshot, getattr(release, dataset + "_snapshot_id")
    )
    aliases_by_name = {}
    if watch.role in {"committee", "treasurer"}:
        names, direct = [], accounts.predicate(watch, kind, model, REGISTERED_DONORS)
    elif watch.subject_kind == "identity":
        names, direct, aliases_by_name = identity_scope(db, watch, kind, aliases)
        if direct is None:
            direct = printed.name.in_([])
    elif watch.subject_kind == "registration":
        direct = and_(
            model.contrib_reg_num == watch.subject_key,
            model.contrib_type.in_(REGISTERED_DONORS),
        )
        names = []
    else:
        names = [watch.subject_key]
        direct = printed.name == watch.subject_key
    donor = kind == DONOR
    if donor:
        direct = and_(direct, model.receipt_type == "Contribution")
    elif watch.role == "vendor":
        direct = and_(direct, vendor_expense(model))
    matched_identity = direct
    if documented_rows:
        direct = or_(direct, model.row_number.in_(documented_rows))
    terms = mention_terms(names) if watch.mentions and not donor else []
    checked = {
        fp: proof
        for proof in shortened_mentions
        if watch.mentions and kind == "payee_name" and proof.filed_vendor_name in names
        for fp in proof.source_rows.values()
    }
    patterns = [
        (t, re.compile(r"(?<!\w)" + re.escape(t) + r"(?!\w)", re.I)) for t in terms
    ]
    words = [
        col.icontains(term, autoescape=True)
        for term in {*terms, *(rule.term for rule in checked.values())}
        for col in (model.purpose, model.in_kind_descr)
    ]
    statement = (
        select(model, direct, matched_identity)
        .where(model.snapshot_id == snapshot.id, or_(direct, *words))
        .order_by(model.row_number)
    )
    counts = Counter()
    for row, matches_direct, matches_identity in db.execute(statement).yield_per(500):
        fingerprint = row_fingerprint(row, model)
        match = "direct" if matches_direct else "mention"
        term = None
        checked_mention = None
        if match == "mention":
            texts = [
                (getattr(row, key) or "").casefold()
                for key in ("purpose", "in_kind_descr")
            ]
            term = next(
                (
                    t
                    for t, pattern in patterns
                    if any(pattern.search(text) for text in texts)
                ),
                None,
            )
            if not term:
                checked_mention = checked.get(fingerprint)
                if not checked_mention or not any(
                    checked_mention.term.casefold() in text for text in texts
                ):
                    continue
                term = checked_mention.term
        counts[(fingerprint, match)] += 1
        when = row.receipt_date if donor else row.transaction_date
        if donor:
            payer, payee = row.contributor, row.recipient
            payer_path = (
                committee_path(row.contrib_reg_num)
                if row.contrib_type in REGISTERED_DONORS
                else None
            ) or name_path(payer, "donor")
            payee_path = committee_path(row.recipient_reg_num)
        else:
            outside = kind == "independent_payee_name"
            payer, payee = (
                (row.spender if outside else row.committee_name),
                row.vendor_name,
            )
            payer_path = committee_path(
                row.spender_reg_num if outside else row.committee_reg_num
            )
            payee_path = name_path(payee, "vendor")
        if matches_identity and watch.subject_kind == "identity":
            if donor:
                payer_path = watch.path
            else:
                payee_path = watch.path
        citation = investigation_documents.original_board_citation(
            row, source_dataset=dataset
        )
        evidence = {
            "dataset": dataset,
            "source_version": str(snapshot.id),
            "source_url": snapshot.source_url,
            "row_number": row.row_number,
            "transaction_date": when.isoformat() if when else None,
            "payer": payer,
            "payee": payee,
            "payer_path": payer_path,
            "payee_path": payee_path,
            "amount": str(row.amount) if row.amount is not None else None,
            "filing_year": row.year,
            "purpose": row.in_kind_descr if donor else row.purpose,
            "in_kind": row.in_kind,
            "in_kind_description": row.in_kind_descr,
            "mention_term": term,
            "unpaid_amount": str(row.unpaid_amount)
            if not donor and row.unpaid_amount is not None
            else None,
            "filed_type": row.receipt_type if donor else row.type,
            "original": citation.model_dump(mode="json") if citation else None,
        }
        if watch.role == "committee":
            evidence["matched_role"] = (
                ("receipt" if row.recipient_reg_num == watch.subject_key else "giver")
                if donor
                else "reporter"
            )
        elif watch.role == "treasurer":
            reg = (
                row.recipient_reg_num
                if donor
                else row.spender_reg_num
                if kind == "independent_payee_name"
                else row.committee_reg_num
            )
            evidence["matched_role"] = "treasurer"
            evidence["officer_evidence"] = accounts.officer_proof(
                watch.subject_key, reg, when
            )
        if checked_mention:
            evidence["mention_evidence"] = checked_mention.model_dump(
                mode="json", exclude={"source_rows"}
            )
        if matches_identity and not donor and payee in aliases_by_name:
            evidence["alias_evidence"] = aliases_by_name[payee].model_dump(mode="json")
        yield (fingerprint, counts[(fingerprint, match)], match), evidence
