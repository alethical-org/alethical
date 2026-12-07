"""Refresh cited registration intervals for IDs in the published 2026 candidate gifts.

Reads the database without writes. Collect the public Complete client list once per
registration, serially. Only allowlisted public evidence is retained; no contact
fields or session cookies are saved. An invalid response leaves the prior file intact.
"""

from __future__ import annotations

import argparse
from datetime import UTC, date, datetime
import json
from pathlib import Path
import sys
from time import sleep

import requests
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import Session

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from alethical.api.services.committee_finance import current_release  # noqa: E402
from alethical.api.services.lobbyist_donation_evidence import active_evidence  # noqa: E402
from alethical.db import models as m  # noqa: E402
from alethical.db.session import (  # noqa: E402
    NO_PREPARED_STATEMENTS,
    database_url_for_target,
    normalize_database_url,
)
from alethical.pipeline.campaign_finance_filings import post_form  # noqa: E402

BOARD = "https://cfb.mn.gov/reports-and-data/viewers/lobbying/lobbyists/"
DEST = ROOT / "alethical/data/dashboard_lobby_outside_registrations.json"
YEAR = 2026


def extract(associations, registration, checked):
    if not isinstance(associations, (dict, list)):
        raise ValueError("Missing public client list")
    rows = associations.values() if isinstance(associations, dict) else associations
    periods = []
    for row in rows:
        if str(row["LobbyistRegisteredEntityID"]) != registration:
            raise ValueError("Registration in list differs from requested registration")
        identity = row["LobbyistFullName"].strip()
        start_raw, end_raw = (
            row["LobbyistRegistrationDate"],
            row["LobbyistTerminationDate"],
        )
        if not start_raw or not identity:
            continue
        start = date.fromisoformat(start_raw[:10])
        end = date.fromisoformat(end_raw[:10]) if end_raw else None
        if (
            (end and end < start)
            or start > checked
            or start.year > YEAR
            or (end and end.year < YEAR)
        ):
            continue
        client = row["AssociationFullName"].strip()
        if client and row["AssociationRegisteredEntityID"]:
            periods.append(
                {
                    "name": identity,
                    "organization": client,
                    "organization_id": str(row["AssociationRegisteredEntityID"]),
                    "start": start.isoformat(),
                    "end": end.isoformat() if end else None,
                }
            )
    # One real client relationship can prove registration for many gifts.
    # Retain enough actual intervals to cover every supported date in the year.
    covered_through = date(YEAR - 1, 12, 31)
    retained = []
    for period in sorted(
        periods,
        key=lambda p: (
            max(date(YEAR, 1, 1).isoformat(), p["start"]),
            -(date.fromisoformat(p["end"]) if p["end"] else checked).toordinal(),
            p["organization_id"],
        ),
    ):
        end = min(
            checked, date.fromisoformat(period["end"]) if period["end"] else checked
        )
        if end > covered_through:
            retained.append(period)
            covered_through = end
    return retained


def registrations(db):
    release = current_release(db)
    if release is None:
        raise ValueError("No published contributions")
    gift = m.CampaignFinanceContributionRow
    numbers = set(
        db.scalars(
            select(gift.contrib_reg_num)
            .distinct()
            .where(
                gift.snapshot_id == release.contributions.snapshot_id,
                gift.year == YEAR,
                gift.contrib_type == "Lobbyist",
                gift.receipt_type == "Contribution",
                gift.recipient_type == "PCC",
                gift.contrib_reg_num.is_not(None),
            )
        )
    )
    evidence = (
        active_evidence(
            db, release.contributions.snapshot_id, release.contributions.row_count
        )
        or {}
    )
    for recipient in evidence.get("recipients", []):
        if recipient["year"] == YEAR:
            numbers.update(recipient["donors"])
    return sorted(n for n in numbers if n.isdecimal() and int(n) > 0)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", choices=("production", "local"), required=True)
    args = parser.parse_args()
    engine = create_engine(
        normalize_database_url(database_url_for_target(args.target)),
        connect_args=NO_PREPARED_STATEMENTS,
    )
    with Session(engine) as db:
        db.execute(text("SET TRANSACTION READ ONLY"))
        numbers = registrations(db)
    if not numbers or len(numbers) > 800:
        raise ValueError("Review donor list before querying the Board")
    captured = datetime.now(UTC)
    result = {}
    with requests.Session() as http:
        http.get(BOARD, timeout=30).raise_for_status()
        for number in numbers:
            response = post_form(
                http,
                BOARD + "api",
                {
                    "id": number,
                    "year": str(YEAR),
                    "period": "1",
                    "tabname": "client_list",
                },
            )
            if response.status_code != 200:
                raise ValueError(
                    f"Public client list unavailable for registration {number}"
                )
            data = json.loads(response.body)["data"]
            result[number] = extract(data["associations"], number, captured.date())
            sleep(0.12)
    data = {
        "year": YEAR,
        "checked_at": captured.isoformat(),
        "viewer": BOARD,
        "registrations": result,
    }
    temporary = DEST.with_suffix(".json.tmp")
    temporary.write_text(
        json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    )
    temporary.replace(DEST)
    print(f"Saved public registration periods for {len(result)} queried registrations")


if __name__ == "__main__":
    main()
