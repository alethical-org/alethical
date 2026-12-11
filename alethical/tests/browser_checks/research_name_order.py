"""Run the real search pages and APIs on a temporary database with Chromium.

Run: uv run pytest -q alethical/tests/browser_checks/research_name_order.py
"""

# ruff: noqa: F811
from __future__ import annotations

import subprocess
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from threading import Thread

from alethical.api.services import election_analytics, election_source_io
from alethical.api.services import election_expense_analytics as expenses
from alethical.db import models as m
from alethical.tests.finance_fixtures import finance_api, finance_db  # noqa: F401
from alethical.tests.test_election_expense_analytics import retained_read_store
from alethical.tests.test_election_finance_reads import comparison  # noqa: F401
from alethical.tests.test_election_outside_spending import spending  # noqa: F401
from alethical.tests.test_finance_legislative_reads import _bill
from alethical.tests.test_finance_people import service_member


def test_name_orders_through_search_and_export(
    finance_api, finance_db, comparison, monkeypatch
):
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
    # Every real reader in this browser walk must use the retained fixture sources.
    # No external storage connection or credentials are required.
    monkeypatch.setattr(expenses, "raw_file_store_from_env", lambda: store)
    monkeypatch.setattr(election_analytics, "raw_file_store_from_env", lambda: store)
    monkeypatch.setattr(election_source_io, "reader_store_from_env", lambda: store)

    class LocalReader(BaseHTTPRequestHandler):
        def do_GET(self):
            if not self.path.startswith("/api/v1/"):
                return self.send_error(404)
            response = finance_api.get(self.path)
            self.send_response(response.status_code)
            for name in ("content-type", "content-disposition"):
                if name in response.headers:
                    self.send_header(name, response.headers[name])
            self.end_headers()
            self.wfile.write(response.content)

        def log_message(self, *_):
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
                ],
                cwd=Path(__file__).resolve().parents[3] / "apps/alethical-ai",
                check=True,
                timeout=180,
            )
        finally:
            server.shutdown()
            worker.join()
