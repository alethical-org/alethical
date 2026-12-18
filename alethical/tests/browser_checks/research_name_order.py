"""Run the real search pages and APIs on a temporary database with Chromium.

Run: uv run pytest -q alethical/tests/browser_checks/research_name_order.py
"""

# ruff: noqa: F811
from __future__ import annotations

import csv
import subprocess
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from threading import Thread

from alethical.api.services import election_analytics, election_source_io
from alethical.api.services import election_expense_analytics as expenses
from alethical.db import models as m
from alethical.tests import test_lobbying_api as lobbying_fixture
from alethical.tests.finance_fixtures import finance_api, finance_db  # noqa: F401
from alethical.tests.test_election_expense_analytics import (
    held,  # noqa: F401
    money,
    payee,
    retained_read_store,
)
from alethical.tests.test_election_finance_reads import (
    _fixture_reports,
    _publish_fixture_variant,
    comparison,  # noqa: F401
)
from alethical.tests.test_election_outside_spending import spending  # noqa: F401
from alethical.tests.test_finance_legislative_reads import _bill
from alethical.tests.test_finance_people import service_member


def test_name_orders_through_search_and_export(
    finance_api, finance_db, comparison, held, monkeypatch, tmp_path
):
    # Put the target below the fold so a reset to the top cannot pass as Back.
    associations = [f"({98000 + n}) Example Chamber {n:02}" for n in range(16)]
    associations.append("(98016) Minnesota Chamber of Commerce")
    monkeypatch.setitem(
        lobbying_fixture.FIXTURE,
        "active",
        [
            {
                "Reg num": "98000",
                "Name": "Example, Jordan",
                "Formatted Name": "Jordan Example",
                "Associations": "; ".join(associations),
            }
        ],
    )
    # This represented organization filed in two earlier years and not in 2025.
    # All years must show it once, with both filings in the directory total.
    monkeypatch.setitem(
        lobbying_fixture.FIXTURE,
        "spending",
        [
            *lobbying_fixture.FIXTURE["spending"],
            *(
                {
                    "row_number": number,
                    "entity_id": "98000",
                    "principal": "Example Chamber 00",
                    "report_year": year,
                    "total_spent": "50.0000",
                }
                for number, year in enumerate((2023, 2024), 98000)
            ),
        ],
    )
    lobbying_fixture._pair(finance_db)
    member = service_member(finance_db, "browser-author-order")
    member.full_name = "Dulce Lawmaker"
    finance_db.add(
        m.Sponsorship(
            bill_id=_bill(finance_db).id,
            legislator_id=member.id,
            role=m.SponsorshipRole.chief_author,
        )
    )
    finance_db.commit()
    store, _, _ = retained_read_store(finance_db, comparison)
    reports = _fixture_reports(finance_db)
    selected = next(r for r in reports if r["report_key"] == "1" * 64)
    detail = held[3]["19399"][0].payload["campaign_expenses"]
    payment = detail["rows"][0]
    payment["payee"] = payee("Tessaly, Rowan")
    payment["source_row_id"] = selected["document_hash"] + ":3:8"
    for location in [
        *payment["source"],
        *payment["payee"]["source"],
        payment["payee_header_source"],
    ]:
        location["source_sha256"] = selected["document_hash"]
    payment["amounts"] = payment["raw_amounts"] = detail["itemized_totals"] = money(
        "0.00", "4.00", "3.00"
    )
    detail["non_itemized_totals"] = money("0.00", "0.00", "0.00")
    selected["payload"]["campaign_expenses"] = detail
    _publish_fixture_variant(finance_db, reports=reports)
    # Every real reader in this browser walk must use the retained fixture sources.
    # No external storage connection or credentials are required.
    monkeypatch.setattr(expenses, "raw_file_store_from_env", lambda: store)
    monkeypatch.setattr(election_analytics, "raw_file_store_from_env", lambda: store)
    monkeypatch.setattr(election_source_io, "reader_store_from_env", lambda: store)

    class LocalReader(BaseHTTPRequestHandler):
        def do_GET(self):
            if not self.path.startswith("/api/v1/"):
                return self.send_error(404)
            # A previous request (such as identity lookup) can close the session's
            # savepoint. Rejoin the fixture's REPEATABLE READ transaction before
            # the next request tries to pin an already-open connection.
            finance_db.connection()
            response = finance_api.get(self.path)
            self.send_response(response.status_code)
            for name in ("content-type", "content-disposition"):
                if name in response.headers:
                    self.send_header(name, response.headers[name])
            self.end_headers()
            self.wfile.write(response.content)

        def log_message(self, format, *args):
            pass

    # One request at a time uses the same transaction as the fixtures.
    with HTTPServer(("127.0.0.1", 0), LocalReader) as server:
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            subprocess.run(
                [
                    "node",
                    "scripts/test-research-name-order.mjs",
                    str(server.server_port),
                    str(tmp_path),
                ],
                cwd=Path(__file__).resolve().parents[3] / "apps/alethical-ai",
                check=True,
                timeout=180,
            )
        finally:
            server.shutdown()
            worker.join()

    for width in (390, 1280):
        for order in (0, 1):
            with (tmp_path / f"payee-{width}-{order}.csv").open(newline="") as exported:
                rows = [
                    r for r in csv.DictReader(exported) if r["Row type"] == "Payment"
                ]
            assert len(rows) == 1
            row = rows[0]
            assert row["Payee"] == "Tessaly, Rowan"
            assert row["Source row ID"] == payment["source_row_id"]
            # Numeric IDs export as spreadsheet text to preserve every digit.
            assert row["Report key"] == "'" + selected["report_key"]
            assert row["Payment total USD"] == "7.00"
            assert (
                row["Matches name search"] == row["Included in filtered view"] == "Yes"
            )
