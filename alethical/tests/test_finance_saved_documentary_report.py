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


def test_advertising_order_and_gift_add_to_existing_draft_with_independent_sources(api):  # noqa: F811
    from uuid import uuid4
    from alethical.api.services.finance_advertising_findings import documents_for

    draft = post(api, "/reports", {"title": "Campaign advertising"})
    groups = []
    for group in ("orders", "gifts"):
        records = documents_for("19287", 2026, group)
        groups.append(
            {
                "context": {
                    "question": "Advertising",
                    "position": "/money/committees/19287?tab=advertising&year=2026",
                    "scope": records["scope"],
                },
                "mode": "selected",
                "source_version": records["source_version"],
                "ids": [records["findings"][0]["id"]],
            }
        )
    path = "/reports/" + draft["id"]
    params = {
        "request_id": str(uuid4()),
        "expected_revision": draft["revision"],
        "add_groups": groups,
    }
    updated = api("PUT", path + "/draft", params)
    assert updated.status_code == 200, updated.text
    assert (
        api("PUT", path + "/draft", params).json()["data"]["revision"]
        == updated.json()["data"]["revision"]
    )
    detail = api("GET", path).json()["data"]
    assert detail["finding_count"] == 2
    buy, gift = detail["findings"]
    assert buy["fields"]["net_amount_due"] == "4228.75"
    assert {c["document_id"] for c in buy["citations"]} == {
        c["document_id"]
        for c in documents_for("19287", 2026, "orders")["findings"][0]["citations"]
    }
    assert gift["fields"]["in_kind"] == "501760.00"
    assert {c["pdf_page"] for c in gift["citations"]} == {32, 216, 225}
    assert api("GET", path, who="B").status_code == 404
