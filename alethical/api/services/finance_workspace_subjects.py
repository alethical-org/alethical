"""Resolve a watch subject and compare only evidence about that particular subject."""

from datetime import date, datetime, time, timezone
from urllib.parse import quote
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from alethical.api.services import (
    campaign_finance_register,
    committee_finance,
    finance_payments_under_name,
    lobbying,
)
from alethical.api.services.finance_workspace_evidence import digest
from alethical.db import models as m
from alethical.pipeline.campaign_finance_reader import ReleaseNoLongerHeld


def observation(db: Session, kind: str, key: str):
    escaped = quote(key, safe="")
    paths = {
        "bill": "/bills/",
        "legislator": "/legislators/",
        "candidate": "/candidates/",
        "committee": "/money/committees/",
        "lobbyist": "/lobbying/lobbyists/",
        "principal": "/lobbying/principals/",
        "payee": "/money/names/",
        "donor": "/money/names/",
    }
    path = paths[kind] + escaped
    label = None
    source_url = None
    when = None
    value = None
    if kind == "bill":
        row = db.scalar(select(m.Bill).where(m.Bill.bill_key == key))
        if row:
            label = f"{row.file_type} {row.file_number}"
            value = (row.title, row.current_status, row.latest_action_at)
            when = row.latest_action_at
        source = "Minnesota Legislature"
    elif kind == "candidate":
        row = db.get(m.CandidateRecord, key)
        if row:
            label = row.public_payload.get("candidate", {}).get("name")
            value = row.public_payload.get("candidate")
            when = row.checked_at
        source = "Minnesota Secretary of State"
    elif kind == "legislator":
        try:
            uid = UUID(key)
        except ValueError:
            return None
        row = db.get(m.Legislator, uid)
        if row:
            label = row.full_name
            value = (row.full_name, row.biography)
            when = row.updated_at
        source = "Minnesota Legislature"
    elif kind == "committee":
        summary = campaign_finance_register.register_summary(db)
        if summary.snapshot_id:
            row = db.get(m.CampaignFinanceFiler, (summary.snapshot_id, key))
            if row and row.retained_from_snapshot_id is None:
                label = row.name
                value = (
                    row.name,
                    row.kind.value,
                    row.party,
                    row.office,
                    row.termination_date,
                )
                report = m.CampaignFinanceFilingReport
                records = db.execute(
                    select(
                        report.filing_year,
                        report.report_type,
                        report.cut_off_date,
                        report.effective_amendment_index,
                    )
                    .where(
                        report.snapshot_id == summary.snapshot_id,
                        report.registration_number == key,
                    )
                    .order_by(
                        report.filing_year,
                        report.report_type,
                        report.cut_off_date,
                        report.effective_amendment_index,
                    )
                ).all()
                value = (*value, [tuple(r) for r in records])
                when = summary.as_of
        source = "Minnesota Campaign Finance and Public Disclosure Board"
    elif kind in {"lobbyist", "principal"}:
        pair = lobbying.published_pair(db)
        if not pair:
            return None
        if kind == "lobbyist":
            row = db.get(m.LobbyistRow, (pair.lobbyist_snapshot_id, key))
            if row:
                label = row.name
                value = (
                    label,
                    list(
                        db.scalars(
                            select(m.LobbyistAssociation.entity_id)
                            .where(
                                m.LobbyistAssociation.snapshot_id
                                == pair.lobbyist_snapshot_id,
                                m.LobbyistAssociation.registration_number == key,
                            )
                            .order_by(m.LobbyistAssociation.entity_id)
                        )
                    ),
                )
            source_url = pair.lobbyist_source_url
        else:
            if not key.isdecimal() or len(key) > 10:
                return None
            data = lobbying.principal(db, pair, int(key))
            label = data.get("name")
            value = (
                label,
                data.get("spending", {}).get("rows"),
                data.get("lobbyists", {}).get("rows"),
            )
            source_url = pair.expenditure_source_url
        source = "Minnesota Campaign Finance and Public Disclosure Board"
        when = pair.copied_at
    else:
        role = "vendor" if kind == "payee" else "contributor"
        path += "?role=" + kind
        try:
            release = committee_finance.current_release(db)
            if release is None:
                return None
            reader, arg, _ = finance_payments_under_name.ROLES[role]
            records = reader(db, release, **{arg: key}, year=None, limit=1, offset=0)
        except ReleaseNoLongerHeld:
            return None
        if records.payments:
            label = key
            source_file = release.file_for(
                finance_payments_under_name.dataset_for(role)
            )
            when = source_file.copied_at
            source_url = source_file.source_url
            value = (records.total_payments, str(records.payments[0].amount))
        source = "Minnesota Campaign Finance and Public Disclosure Board"
    if not label:
        return None
    if isinstance(when, date) and not isinstance(when, datetime):
        # A day without a time cannot establish an update later on the same day.
        when = datetime.combine(when, time.min, tzinfo=timezone.utc)
    return {
        "label": label,
        "path": path,
        "hash": digest(value),
        "observed_at": when.isoformat() if when else None,
        "citation": {
            "source": source,
            "source_url": source_url,
            "retrieved_at": None,
            "locator": label,
            "source_version": None,
        },
    }
