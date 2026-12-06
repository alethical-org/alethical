"""A private saved version must retain the exact documentary facts and citations feeding its exports."""

import json

from alethical.tests.test_finance_workspace import api, post  # noqa: F401
from alethical.api.services.investigation_documents import lookup_document_case


def test_saved_kstp_documentary_report_round_trip(api, tmp_path):  # noqa: F811
    case = lookup_document_case("kstp-airtime")
    assert case
    ctx = {
        "question": "What did KSTP charge for airtime?",
        "scope": {"kind": "document", "term": "kstp-airtime"},
        "trail": [],
        "position": "/home?q=KSTP",
    }
    draft = post(
        api,
        "/reports",
        {
            "title": "KSTP airtime",
            "contexts": [ctx],
            "groups": [
                {
                    "mode": "all_filtered",
                    "context": ctx,
                    "source_version": case.source_version,
                }
            ],
        },
    )
    frozen = post(
        api,
        "/reports/" + draft["id"] + "/versions",
        {"expected_revision": draft["revision"]},
    )
    response = api("GET", "/reports/" + draft["id"] + "/versions/1")
    detail = response.json()["data"]
    assert frozen["version"] == detail["version"] == 1
    invoice = next(
        f for f in detail["findings"] if f["title"] == "KSTP invoice 510114-1"
    )
    assert invoice["fields"]["listed_commission"] == "3066.75"
    assert invoice["fields"]["net_amount_due"] == "17378.25"
    assert invoice["fields"]["order_number"] == "510114"
    assert any(c["pdf_page"] == 10 for c in invoice["citations"])
    assert detail["totals"][0]["amount"] == "126180.00"
    assert detail["export_kinds"] == ["payment"]
    # Feed the generated snapshot to the accompanying browser/PDF validation.
    (tmp_path / "kstp-saved-report.json").write_text(json.dumps(detail))
