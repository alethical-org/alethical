"""Exercise the deployed API paths against real account-scoped PostgreSQL tables."""

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from fastapi import Header, HTTPException
import pytest
from sqlalchemy import event, text

from alethical.api.finance_access import require_finance_access
from alethical.api.services import finance_workspace as w
from alethical.api.services import finance_workspace_evidence as evidence
from alethical.api.services.finance_access import FinanceAccount
from alethical.db.session import get_engine


BASE = "/api/v1/finance/workspace"


@pytest.fixture
def api(client):
    prefix = str(uuid4())

    def account(authorization: str | None = Header(None)):
        if authorization not in {"Bearer A", "Bearer B"}:
            raise HTTPException(401)
        return FinanceAccount(
            f"{prefix}-{authorization}",
            "private@example.test",
            False,
            False,
        )

    client.app.dependency_overrides[require_finance_access] = account

    def request(method, path, payload=None, who="A"):
        return client.request(
            method,
            BASE + path,
            json=payload,
            headers={"Authorization": f"Bearer {who}"},
        )

    return request


def post(api, where, body, who="A"):
    result = api("POST", where, {"request_id": str(uuid4()), **body}, who)
    assert result.status_code == 200, result.text
    return result.json()["data"]


def finding(key, amount):
    return {
        "id": key,
        "evidence_key": key,
        "kind": "payment",
        "title": "Example committee",
        "fields": {"amount": amount},
        "citations": [{"source": "Held filing", "source_url": None, "locator": key}],
        "qualifications": [],
        "export_rows": {"payment": [{"amount": amount}]},
    }


def context(q="Who paid?"):
    return {
        "question": q,
        "scope": {"name": "Example"},
        "position": "/investigate?q=Example",
        "trail": [],
    }


def test_workspace_owner_and_readonly(api):
    for collection in (
        "/summary",
        "/matters",
        "/reports",
        "/saved-searches",
        "/watchlists",
    ):
        assert api("GET", collection, who="shared").status_code == 401
        assert api("GET", collection, who="unknown").status_code == 401
    client = post(api, "/matters", {"type": "client", "name": "A private client"})
    audience = post(
        api,
        "/matters",
        {"type": "engagement", "name": "Review", "parent_client_id": client["id"]},
    )
    assert api("GET", "/matters/" + client["id"], who="B").status_code == 404
    assert (
        api(
            "POST",
            "/reports",
            {
                "request_id": str(uuid4()),
                "title": "Wrong matter",
                "matter_id": audience["id"],
            },
            "B",
        ).status_code
        == 404
    )
    query = post(
        api, "/saved-searches", {"context": context(), "matter_id": audience["id"]}
    )
    report = post(
        api,
        "/reports",
        {
            "title": "Private draft",
            "contexts": [context()],
            "matter_id": audience["id"],
        },
    )
    related = api("GET", "/matters/" + audience["id"]).json()["data"]
    assert (
        related["reports"][0]["id"] == report["id"]
        and related["saved_searches"][0]["id"] == query["id"]
    )
    assert api("GET", "/reports/" + report["id"], who="B").status_code == 404
    assert api("GET", "/saved-searches", who="B").json()["data"]["items"] == []
    assert api("DELETE", "/saved-searches/" + query["id"], who="B").status_code == 204
    assert api("GET", "/summary").json()["data"]["saved_search_count"] == 1
    assert api("DELETE", "/saved-searches/" + query["id"]).status_code == 204
    assert api("GET", "/summary").json()["data"]["saved_search_count"] == 0
    assert (
        api(
            "POST",
            "/saved-searches",
            {
                "context": {**context(), "position": "//foreign.example"},
                "request_id": str(uuid4()),
            },
        ).status_code
        == 422
    )
    assert "private" in api("GET", "/reports").headers["cache-control"]


def test_source_snapshot_freeze_refresh_and_cross_question_counts(api, monkeypatch):
    evidence_version = "one"
    rows = [finding("row-1", "11.67"), finding("row-2", "-2.58")]

    def resolve(db, scope, version, ids):
        level = db.scalar(text("SHOW transaction_isolation"))
        assert level == "repeatable read"
        if version and version != evidence_version:
            raise HTTPException(409, "Changed")
        return {
            "scope": scope,
            "source_version": evidence_version,
            "findings": deepcopy([r for r in rows if ids is None or r["id"] in ids]),
            "gaps": [],
        }

    monkeypatch.setattr(evidence, "canonical", resolve)
    grp = {"context": context(), "mode": "all_filtered", "source_version": "one"}
    req = {
        "title": "A report",
        "groups": [
            grp,
            {
                **grp,
                "context": context("Follow-up"),
                "mode": "selected",
                "ids": ["row-1"],
            },
        ],
        "request_id": str(uuid4()),
    }
    created = api("POST", "/reports", req).json()["data"]
    path = "/reports/" + created["id"]
    assert created["mutation"] == {"added": 2, "already_present": 1, "removed": 0}
    assert len(created["findings"][0]["context_ids"]) == 2
    assert created["totals"] == [
        {
            "type": "payment",
            "amount": "9.09",
            "currency": "USD",
            "count": 2,
            "missing_count": 0,
        }
    ]
    assert api("POST", "/reports", req).json()["data"] == created
    assert api("POST", "/reports", {**req, "title": "Not the same"}).status_code == 409
    assert (
        api(
            "POST",
            "/reports",
            {**req, "request_id": str(uuid4()), "findings": [{"amount": "99"}]},
        ).status_code
        == 422
    )
    assert (
        api(
            "POST",
            "/reports",
            {
                **req,
                "request_id": str(uuid4()),
                "groups": [grp, {**grp, "mode": "selected", "ids": ["other"]}],
            },
        ).status_code
        == 409
    )
    assert len(api("GET", "/reports").json()["data"]["items"]) == 1
    frozen = post(api, path + "/versions", {"expected_revision": 1})
    draft_req = {"request_id": str(uuid4()), "expected_revision": 1, "title": "stale"}
    assert api("PUT", path + "/draft", draft_req).status_code == 409
    assert api("GET", path + "/versions/1", who="B").status_code == 404
    assert api("GET", path + "/versions/2").status_code == 404
    evidence_version = "two"
    rows[0] = {**finding("amended", "12.67"), "supersedes_evidence_key": "row-1"}
    preview = api("GET", path + "/versions/1/changes").json()["data"]
    assert preview["changes"][0]["difference"] == "1.00"
    second = post(
        api,
        path + "/versions",
        {
            "base_version": 1,
            "expected_revision": frozen["revision"],
            "checked_revision": preview["checked_revision"],
        },
    )
    assert second["version"] == 2 and second["totals"][0]["amount"] == "10.09"
    assert api("GET", path + "/versions/1").json()["data"]["totals"] == frozen["totals"]
    reopened = post(
        api,
        path + "/draft",
        {"base_version": 1, "expected_revision": second["revision"]},
    )
    assert reopened["totals"] == frozen["totals"] and reopened["status"] == "draft"
    trimmed = api(
        "PUT",
        path + "/draft",
        {
            "expected_revision": reopened["revision"],
            "request_id": str(uuid4()),
            "remove_finding_ids": ["row-1"],
            "title": "Working title",
        },
    ).json()["data"]
    assert trimmed["totals"][0]["amount"] == "-2.58"
    saved = api("GET", "/reports?status=saved").json()["data"]["items"][0]
    latest = api("GET", "/summary").json()["data"]["recent_versions"][0]
    assert latest == saved
    assert (saved["title"], saved["finding_count"], saved["status"]) == (
        "A report",
        2,
        "saved",
    )
    assert (
        api("GET", "/reports?status=draft").json()["data"]["items"][0]["title"]
        == "Working title"
    )


def test_concurrent_retries_and_stale_writers(api):
    req = {"title": "Concurrent", "request_id": str(uuid4())}
    with ThreadPoolExecutor(2) as workers:
        replies = list(workers.map(lambda _: api("POST", "/reports", req), range(2)))
    assert all(r.status_code == 200 for r in replies)
    assert replies[0].json() == replies[1].json()
    item = replies[0].json()["data"]
    with ThreadPoolExecutor(2) as workers:
        replies = list(
            workers.map(
                lambda title: api(
                    "PUT",
                    f"/reports/{item['id']}/draft",
                    {
                        "request_id": str(uuid4()),
                        "expected_revision": 1,
                        "title": title,
                    },
                ),
                ["Alpha", "Beta"],
            )
        )
    assert sorted(r.status_code for r in replies) == [200, 409]


def test_delete_only_the_owners_unversioned_draft_with_a_repeatable_receipt(api):
    first = post(api, "/reports", {"title": "Disposable draft"})
    other = post(api, "/reports", {"title": "Keep this draft"})
    path = "/reports/" + first["id"]
    deletion = {"expected_revision": first["revision"], "request_id": str(uuid4())}
    assert (
        api("DELETE", path, {"request_id": deletion["request_id"]}).status_code == 422
    )
    assert api("DELETE", path, deletion, who="shared").status_code == 401
    assert api("DELETE", path, deletion, who="B").status_code == 404
    assert api("DELETE", path, {**deletion, "expected_revision": 2}).status_code == 409
    assert api("GET", path).status_code == 200
    with ThreadPoolExecutor(2) as workers:
        replies = list(workers.map(lambda _: api("DELETE", path, deletion), range(2)))
    assert [r.status_code for r in replies] == [204, 204]
    assert api("DELETE", path, deletion).status_code == 204
    assert api("GET", path).status_code == 404
    assert api("DELETE", "/reports/" + other["id"], deletion).status_code == 409
    items = api("GET", "/reports?status=draft").json()["data"]["items"]
    assert [r["id"] for r in items] == [other["id"]]


def test_delete_protects_saved_versions_including_a_return_to_draft(api):
    draft = post(api, "/reports", {"title": "Keep saved history"})
    path = "/reports/" + draft["id"]
    version = post(api, path + "/versions", {"expected_revision": draft["revision"]})
    deletion = {"request_id": str(uuid4()), "expected_revision": version["revision"]}
    assert api("DELETE", path, deletion).status_code == 409
    copy = post(
        api,
        path + "/draft",
        {"expected_revision": version["revision"], "base_version": 1},
    )
    assert copy["status"] == "draft"
    deletion["expected_revision"] = copy["revision"]
    assert api("DELETE", path, deletion).status_code == 409
    # A stale draft summary must not mask an existing immutable snapshot.
    with get_engine().begin() as conn:
        conn.execute(
            text("UPDATE finance_workspace_report SET latest_version=0 WHERE id=:id"),
            {"id": draft["id"]},
        )
    assert api("DELETE", path, deletion).status_code == 409
    assert (
        api("GET", path + "/versions/1").json()["data"]["title"] == "Keep saved history"
    )


def test_delete_and_first_version_cannot_both_win(api):
    draft = post(api, "/reports", {"title": "Race a save"})
    path = "/reports/" + draft["id"]
    with ThreadPoolExecutor(2) as workers:
        drop, save = [
            workers.submit(
                api,
                method,
                url,
                {"request_id": str(uuid4()), "expected_revision": draft["revision"]},
            )
            for method, url in [("DELETE", path), ("POST", path + "/versions")]
        ]
    result = (drop.result().status_code, save.result().status_code)
    assert result in {(204, 404), (409, 200)}
    assert api("GET", path + "/versions/1").status_code == save.result().status_code


def test_watch_source_change_and_pagination(api, monkeypatch):
    held = {
        "label": "Example bill",
        "path": "/bills/example",
        "hash": "before",
        "observed_at": None,
        "citation": {"source": "Official bill"},
    }
    monkeypatch.setattr(
        w,
        "observation",
        lambda db, kind, key: held.copy() if key == "example" else None,
    )
    item = post(api, "/watchlists", {"name": "My watchlist"})
    path = "/watchlists/" + item["id"]
    ref = {"kind": "bill", "id": "example"}
    watch = post(api, path + "/subjects", {"subject": ref, "expected_revision": 1})
    assert watch["subject_count"] == 1 and watch["updates"] == []
    assert (
        post(api, path + "/subjects", {"subject": ref, "expected_revision": 1})[
            "subject_count"
        ]
        == 1
    )
    assert api("GET", path, who="B").status_code == 404
    held["hash"] = "later"
    assert api("GET", path).json()["data"]["gaps"]
    held["observed_at"] = (
        datetime.now(timezone.utc) + timedelta(seconds=2)
    ).isoformat()
    assert api("GET", path).json()["data"]["updates"][0]["subject"] == ref
    post(api, "/watchlists", {"name": "Second"})
    first = api("GET", "/watchlists?limit=1").json()["data"]
    second = api("GET", "/watchlists?limit=1&cursor=" + first["next_cursor"]).json()[
        "data"
    ]
    assert (
        second["items"][0]["id"] != first["items"][0]["id"]
        and second["next_cursor"] is None
    )
    assert (
        api("GET", "/watchlists?cursor=" + first["next_cursor"], who="B").status_code
        == 422
    )


def test_private_tables_deny_browser_access(seed_database):
    with get_engine().connect() as db:
        rows = db.execute(
            text("""SELECT relname,relrowsecurity FROM pg_class
        WHERE relname IN ('finance_workspace_matter','finance_saved_search','finance_workspace_report','finance_report_version','finance_watchlist','finance_watch_subject','finance_workspace_request')""")
        ).all()
        assert len(rows) == 7 and all(r.relrowsecurity for r in rows)


def test_known_payment_subtotals_and_missing_amounts():
    rows = [
        finding("a", "0"),
        finding("b", "10270.00"),
        finding("c", None),
        finding("d", None),
    ]
    totals, kinds = evidence.totals({"findings": rows})
    assert totals == [
        {
            "type": "payment",
            "amount": "10270.00",
            "currency": "USD",
            "count": 2,
            "missing_count": 2,
        }
    ]
    assert kinds == ["payment"]
    assert evidence.totals({"findings": rows[2:]}) == ([], ["payment"])


def test_saved_investigation_uses_real_held_document(api, client):
    import sqlalchemy.exc

    answer = client.get(
        "/api/v1/finance/investigations",
        params={"q": "What did KSTP charge for airtime?"},
        headers={"Authorization": "Bearer A"},
    ).json()["data"]
    invoice = next(f for f in answer["findings"] if "invoice" in f["title"].lower())
    draft = post(
        api,
        "/reports",
        {
            "title": "Station invoice",
            "groups": [
                {
                    "context": {**context(), "scope": answer["scope"]},
                    "mode": "selected",
                    "source_version": answer["source_version"],
                    "ids": [invoice["id"]],
                }
            ],
        },
    )
    saved = post(
        api,
        "/reports/" + draft["id"] + "/versions",
        {"expected_revision": draft["revision"]},
    )
    assert saved["findings"][0]["citations"] == invoice["citations"]
    assert invoice["citations"] and "payment" not in saved["export_kinds"]
    with get_engine().begin() as db, pytest.raises(sqlalchemy.exc.DBAPIError) as exc:
        db.execute(
            text(
                "UPDATE finance_report_version SET title='Changed' WHERE report_id = :id"
            ),
            {"id": draft["id"]},
        )
    assert exc.value.orig.sqlstate == "55000"


def test_large_filtered_report_frozen_paginated_exact_complete_outputs(
    api, monkeypatch
):
    from io import BytesIO
    import csv
    from pypdf import PdfReader
    from alethical.api.services import finance_large_evidence as bulk

    # On an Apple silicon development Mac the host's Cairo is supplied by Homebrew.
    import sys

    if sys.platform == "darwin":
        monkeypatch.setenv(
            "DYLD_FALLBACK_LIBRARY_PATH", "/opt/homebrew/lib:/usr/local/lib"
        )
    runs = []

    def pages(db, scope, version, on_gaps):
        runs.append(version)
        on_gaps(["1 payment has no amount"])
        for start in range(0, 1003, 250):
            batch = [
                finding("r" + str(i), None if i == 2 else "1.23")
                for i in range(start, min(start + 250, 1003))
            ]
            if start == 0:
                batch[0]["export_rows"]["chart"] = [
                    {
                        "group": "Minnesota",
                        "amount": "4.55",
                        "share_of_in_scope_dollars": "0.25",
                        "rows_behind_group": 2,
                        "denominator": "18.20",
                    },
                    {
                        "group": "Unknown location",
                        "amount": None,
                        "rows_behind_group": 0,
                        "share_of_in_scope_dollars": None,
                    },
                ]
                batch[0]["citations"][0].update(
                    document_id="board-example", pdf_page=7, source_version="abc"
                )
            yield batch

    monkeypatch.setattr(bulk, "source_pages", pages)
    monkeypatch.setattr(bulk, "schedule", bulk.run)
    ctx = {**context(), "scope": {"kind": "research", "term": "all"}}
    preparation = {"context": ctx, "source_version": "release-a"}
    pending = post(api, "/evidence-sets", preparation)
    sid = pending["id"]
    ready = api("GET", "/evidence-sets/" + sid).json()["data"]
    assert ready["status"] == "ready" and ready["finding_count"] == 1003
    assert post(api, "/evidence-sets", preparation)["id"] == sid and runs == [
        "release-a"
    ]
    assert api("GET", "/evidence-sets/" + sid, who="B").status_code == 404
    groups = [{**preparation, "mode": "all_filtered", "evidence_set_id": sid}]
    draft = post(api, "/reports", {"title": "All frozen payments", "groups": groups})
    assert draft["mutation"]["added"] == 1003 and not draft["findings"]
    assert draft["totals"][0] == {
        "type": "payment",
        "amount": "1232.46",
        "currency": "USD",
        "count": 1002,
        "missing_count": 1,
    }
    path = "/reports/" + draft["id"]
    frozen = post(api, path + "/versions", {"expected_revision": draft["revision"]})
    assert (
        frozen["finding_count"] == 1003 and frozen["evidence_sets"][0]["count"] == 1003
    )
    assert frozen["gaps"] == ["1 payment has no amount"]

    def page(suffix, who="A"):
        return api(
            "GET",
            path + "/evidence-sets/" + sid + "?version=1&limit=2" + suffix,
            who=who,
        )

    first = page("").json()["data"]
    assert [v["id"] for v in first["items"]] == ["r0", "r1"]
    second = page("&after=" + str(first["next_after"])).json()["data"]
    assert second["items"][0]["fields"]["amount"] is None
    assert page("&after=1001").json()["data"]["items"][0]["id"] == "r1002"
    assert page("", "B").status_code == 404 and page("", "shared").status_code == 401
    assert (
        api("GET", path + "/output?format=payment&version=1", who="B").status_code
        == 404
    )
    rows = list(
        csv.reader(
            api("GET", path + "/output?format=payment&version=1")
            .content.decode("utf-8-sig")
            .splitlines()
        )
    )
    start = next(i + 1 for i, r in enumerate(rows) if r and r[0] == "payer")
    assert (
        len(rows[start:-1]) == 1003
        and rows[start][4] == "1.23"
        and rows[-1][4] == "1232.46"
    )
    assert rows[start + 1002][11] == "r1002"
    pdf = api("GET", path + "/output?format=pdf&version=1")
    assert pdf.headers["content-type"] == "application/pdf"
    doc = PdfReader(BytesIO(pdf.content))
    assert len(doc.pages) > 20 and "r1002" in doc.pages[-1].extract_text()
    first_page = doc.pages[0].extract_text()
    assert (
        "Minnesota" in first_page
        and "25%" in first_page
        and "2 rows" in first_page
        and "In-scope total: $18" in first_page
    )
    assert (
        "Unknown location" in first_page
        and "Undetermined" in first_page
        and "0 rows" in first_page
    )
    links = [
        str(ref.get_object().get("/A", {}).get("/URI", ""))
        for ref in doc.pages[0].get("/Annots", [])
    ]
    assert (
        "https://alethical.ai/research/documents/board-example?page=7&version=abc"
        in links
    )
    assert not doc.is_encrypted

    resumed = post(
        api,
        path + "/draft",
        {"expected_revision": frozen["revision"], "base_version": 1},
    )

    def resolve(db, scope, source_version, ids):
        return {
            "source_version": source_version,
            "gaps": [],
            "findings": [finding(k, "1.23") for k in ids],
        }

    monkeypatch.setattr(evidence, "canonical", resolve)
    patch = api(
        "PUT",
        path + "/draft",
        {
            "request_id": str(uuid4()),
            "expected_revision": resumed["revision"],
            "add_groups": [
                {**preparation, "mode": "selected", "ids": ["r1", "extra"]},
                *[
                    {**group, "context": {**ctx, "question": "Who else paid?"}}
                    for group in groups
                ],
            ],
        },
    )
    assert patch.status_code == 200, patch.text
    merged = patch.json()["data"]
    assert (
        merged["finding_count"] == 1004 and merged["totals"][0]["amount"] == "1233.69"
    )
    assert merged["mutation"] == {"added": 1, "already_present": 1004, "removed": 0}
    updated_contexts = [c["id"] for c in merged["contexts"]]
    assert len(merged["evidence_sets"]) == 1 and len(updated_contexts) == 2
    first_draft = api("GET", path + "/evidence-sets/" + sid + "?limit=1").json()["data"]
    assert first_draft["items"][0]["context_ids"] == updated_contexts
    assert (
        next(f for f in merged["findings"] if f["id"] == "r1")["context_ids"]
        == updated_contexts
    )
    assert page("").json()["data"]["items"][0]["context_ids"] == updated_contexts[:1]
    assert page("").json()["data"]["count"] == 1003  # v1 retains every member

    removed = api(
        "PUT",
        path + "/draft",
        {
            "request_id": str(uuid4()),
            "expected_revision": merged["revision"],
            "remove_finding_ids": ["r0", "r1"],
        },
    ).json()["data"]
    assert (
        removed["finding_count"] == 1002 and removed["totals"][0]["amount"] == "1231.23"
    )
    current = api("GET", path + "/evidence-sets/" + sid + "?limit=2").json()["data"]
    assert [v["id"] for v in current["items"]] == ["r2", "r3"] and current[
        "count"
    ] == 1001
    assert page("").json()["data"]["items"][0]["id"] == "r0"

    # A different filtered set can overlap most of this report as well. Keep the
    # overlap's third investigation on each matching row, without duplicating it.
    other_context = {
        **ctx,
        "question": "Who bought print?",
        "scope": {**ctx["scope"], "term": "print"},
    }
    other = {**preparation, "context": other_context}
    other_set = post(api, "/evidence-sets", other)["id"]
    joined = api(
        "PUT",
        path + "/draft",
        {
            "request_id": str(uuid4()),
            "expected_revision": removed["revision"],
            "add_groups": [
                {**other, "mode": "all_filtered", "evidence_set_id": other_set}
            ],
        },
    ).json()["data"]
    assert joined["finding_count"] == removed["finding_count"]
    context_ids = [c["id"] for c in joined["contexts"]]
    assert len(context_ids) == 3
    matching = api("GET", path + "/evidence-sets/" + sid + "?limit=1").json()["data"][
        "items"
    ][0]
    assert matching["id"] == "r2" and matching["context_ids"] == context_ids
    assert page("").json()["data"]["items"][0]["context_ids"] == context_ids[:1]


def test_large_evidence_preparation_rolls_back_partial_source_failure_and_retries(
    api, monkeypatch
):
    from alethical.api.services import finance_large_evidence as bulk
    from alethical.db.models import WorkspaceEvidenceMember
    from sqlalchemy import func, select
    from uuid import UUID

    monkeypatch.setattr(bulk, "schedule", bulk.run)

    def interrupted(db, scope, version, on_gaps):
        yield [finding("first", "7.25")]
        raise HTTPException(409, "This source changed")

    monkeypatch.setattr(bulk, "source_pages", interrupted)
    ctx = {**context(), "scope": {"kind": "research", "term": "retry"}}
    req = {"context": ctx, "source_version": "held-a"}
    sid = post(api, "/evidence-sets", req)["id"]
    assert api("GET", "/evidence-sets/" + sid).json()["data"]["status"] == "failed"
    with get_engine().connect() as conn:
        assert (
            conn.scalar(
                select(func.count())
                .select_from(WorkspaceEvidenceMember)
                .where(WorkspaceEvidenceMember.set_id == UUID(sid))
            )
            == 0
        )
    response = api(
        "POST",
        "/reports",
        {
            "request_id": str(uuid4()),
            "title": "Unavailable",
            "groups": [{**req, "mode": "all_filtered", "evidence_set_id": sid}],
        },
    )
    assert response.status_code == 409

    def recovered(db, scope, version, on_gaps):
        yield [finding("first", "7.25"), finding("last", None)]

    monkeypatch.setattr(bulk, "source_pages", recovered)
    assert post(api, "/evidence-sets", req)["id"] == sid
    assert api("GET", "/evidence-sets/" + sid).json()["data"]["finding_count"] == 2


def test_frozen_report_distinguishes_requested_period_from_observed_rows():
    from alethical.api.services.finance_workspace_output import (
        scope_line,
        retrieval_line,
    )

    context = {"id": "c", "scope": {"kind": "payee", "term": "Vendor"}}
    report = {
        "findings": [
            {"context_ids": ["c"], "fields": {"filing_year": 2025}},
            {"context_ids": ["another"], "fields": {"filing_year": 2024}},
        ]
    }
    line = scope_line(context, report)
    assert "Record type: Campaign expenditures" in line
    assert "All filing years" in line and "Filing year in saved findings: 2025" in line
    assert "2024" not in line
    report["evidence_sets"] = [{"context_id": "c"}]
    assert "in saved findings" not in scope_line(context, report)
    context["scope"]["year"] = 2026
    assert "Filing year: 2026" in scope_line(context, report)
    assert "All filing years" not in scope_line(context, report)
    assert (
        retrieval_line(
            {"retrieved_at": "2026-12-05", "locator": "Board download, row 4"}
        )
        == "Download retrieved 2026-12-05"
    )
    assert (
        retrieval_line({"retrieved_at": "2026-12-05", "document_id": "held"})
        == "Original retrieved 2026-12-05"
    )
    assert retrieval_line({}) == "Retrieval date not recorded"


def test_resumable_investigations_and_earlier_race_follows(api):
    question = context()
    first_body = {
        "request_id": str(uuid4()),
        "context": question,
        "source_version": "one",
        "picks": [{"id": "one", "title": "First payment"}],
        "scroll_y": 81,
    }
    first = post(api, "/investigations", first_body)
    assert post(api, "/investigations", first_body) == first
    second = post(
        api,
        "/investigations",
        {**first_body, "request_id": str(uuid4()), "picks": [], "scroll_y": 256},
    )
    assert second["id"] != first["id"]
    for saved in (first, second):
        path = "/investigations/" + saved["id"]
        assert api("GET", path).json()["data"] == saved
        assert api("GET", path, who="B").status_code == 404
        assert api("GET", path, who="shared").status_code == 401
    assert api("GET", "/investigation-library", who="B").json()["data"]["items"] == []
    assert [first["scroll_y"], second["scroll_y"]] == [81, 256]
    assert first["picks"] == first_body["picks"]
    assert second["picks"] == []
    search = post(api, "/saved-searches", {"context": question})
    race = post(
        api,
        "/saved-searches",
        {
            "context": {
                **question,
                "position": "/elections/race-watch?before=2026-05-31",
                "scope": {"kind": "race_watch", "baseline": "2026-05-31"},
            }
        },
    )
    assert [x["id"] for x in api("GET", "/saved-searches").json()["data"]["items"]] == [
        race["id"],
        search["id"],
    ]
    assert [x["id"] for x in api("GET", "/followed-races").json()["data"]["items"]] == [
        race["id"]
    ]
    library = api("GET", "/investigation-library").json()["data"]["items"]
    assert [x["id"] for x in library] == [race["id"], second["id"], first["id"]]
    assert library[2]["first_pick"] == "First payment" and library[2]["twins"] == 2
    assert library[0]["context"]["scope"]["baseline"] == "2026-05-31"
    summary = api("GET", "/summary").json()["data"]
    assert (summary["report_count"], summary["saved_search_count"]) == (1, 2)
    assert first["saved_search_id"] == second["saved_search_id"] == search["id"]
    assert second["report_id"] is None
    report_path = "/reports/" + first["report_id"]
    draft = api("GET", report_path).json()["data"]
    assert draft["title"] == question["question"]
    assert draft["findings"][0]["title"] == first_body["picks"][0]["title"]
    assert draft["findings"][0]["qualifications"] == [
        "No public link held for this source"
    ]
    assert api("GET", report_path, who="B").status_code == 404
    assert api("DELETE", "/followed-races/" + race["id"], who="B").status_code == 204
    assert api("GET", "/summary").json()["data"]["saved_search_count"] == 2
    assert api("DELETE", "/followed-races/" + race["id"]).status_code == 204
    assert api("GET", "/summary").json()["data"]["saved_search_count"] == 1


def test_preupgrade_private_rows_move_once_on_access_with_original_evidence(
    api, client
):
    from sqlalchemy import select
    from sqlalchemy.orm import Session
    from alethical.db.models import WorkspaceInvestigation, WorkspaceSavedSearch

    answer = client.get(
        "/api/v1/finance/investigations",
        params={"q": "What did KSTP charge for airtime?"},
        headers={"Authorization": "Bearer A"},
    ).json()["data"]
    invoice = next(f for f in answer["findings"] if "invoice" in f["title"].lower())
    ctx = {**context(), "scope": answer["scope"]}
    # Start with a saved search in this reader's actual private workspace.
    original = post(api, "/saved-searches", {"context": ctx})
    with Session(get_engine()) as db:
        search = db.scalars(
            select(WorkspaceSavedSearch).where(
                WorkspaceSavedSearch.id == original["id"]
            )
        ).one()
        search.scope_key = None
        older = WorkspaceInvestigation(
            owner=search.owner,
            context=ctx,
            picks=[{"id": invoice["id"], "title": invoice["title"]}],
            scroll_y=5,
            source_version=answer["source_version"],
        )
        db.add(older)
        db.commit()
        legacy_id = str(older.id)
    assert api("GET", "/summary", who="B").json()["data"]["report_count"] == 0
    assert (
        api("GET", "/reports?status=draft").json()["data"]["items"][0]["finding_count"]
        == 1
    )
    migrated = api("GET", "/investigations/" + legacy_id).json()["data"]
    assert migrated["saved_search_id"] == original["id"]
    report = api("GET", "/reports/" + migrated["report_id"]).json()["data"]
    assert report["findings"][0]["fields"] == invoice["fields"]
    assert report["findings"][0]["citations"] == invoice["citations"]
    assert report["updated_at"] == migrated["saved_at"]
    assert api("DELETE", "/saved-searches/" + original["id"]).status_code == 204
    again = api("GET", "/summary").json()["data"]
    assert (again["saved_search_count"], again["report_count"]) == (0, 1)


def test_saved_search_equivalence_and_owner_status(api):
    from urllib.parse import urlencode

    position = "/research/campaign-finance?tab=pacs&subtype=fund"
    first = post(
        api, "/saved-searches", {"context": {**context(), "position": position}}
    )
    second = post(
        api,
        "/saved-searches",
        {"context": {**context(), "position": position + "&from=%2Fhome&offset=25"}},
    )
    assert first["id"] == second["id"]
    path = "/saved-searches/status?" + urlencode({"position": position})
    assert api("GET", path).json()["data"] == {"saved": True}
    assert api("GET", path, who="B").json()["data"] == {"saved": False}
    assert api("GET", path, who="shared").status_code == 401
    assert api("DELETE", "/saved-searches/" + first["id"]).status_code == 204
    assert api("GET", path).json()["data"] == {"saved": False}


def test_report_assembly_previews_then_saves_one_dated_version_atomically(
    api, monkeypatch
):
    f = finding("payment", "100.43")
    monkeypatch.setattr(
        evidence,
        "canonical",
        lambda *args, **kw: {"source_version": "s1", "findings": [f]},
    )
    group = {
        "context": context(),
        "source_version": "s1",
        "mode": "selected",
        "ids": ["payment"],
    }
    options = api("POST", "/report-options", {"groups": [group]}).json()["data"]
    assert (
        options["export_kinds"] == ["payment"]
        and options["totals"][0]["amount"] == "100.43"
    )
    assert api("GET", "/summary").json()["data"]["report_count"] == 0
    payload = {"request_id": str(uuid4()), "title": "My findings", "groups": [group]}
    first = post(api, "/assemble-report", payload)
    assert first["status"] == "saved" and first["version"] == 1
    assert post(api, "/assemble-report", payload) == first
    path = "/reports/" + first["id"]
    draft = post(
        api,
        path + "/draft",
        {"base_version": 1, "expected_revision": first["revision"]},
    )
    target = {
        "groups": [group],
        "report_id": first["id"],
        "expected_revision": draft["revision"],
    }
    assert api("POST", "/report-options", target, who="B").status_code == 404
    assert (
        api("POST", "/assemble-report", {**payload, **target}, who="B").status_code
        == 404
    )
    second = post(api, "/assemble-report", {**target, "title": "My findings"})
    assert second["version"] == 2 and second["finding_count"] == 1
    # Reading a specific version gets the chosen evidence and every history
    # label in one query, even though both versions hold independent payloads.
    version_reads = []
    engine = get_engine()

    def track_versions(conn, cursor, statement, *args):
        if "finance_report_version" in statement:
            version_reads.append(statement)

    event.listen(engine, "before_cursor_execute", track_versions)
    try:
        historical = api("GET", path + "/versions/1").json()["data"]
    finally:
        event.remove(engine, "before_cursor_execute", track_versions)
    assert historical["as_of"] == first["as_of"]
    assert [v["version"] for v in historical["versions"]] == [2, 1]
    assert len(version_reads) == 1
    assert api("GET", path + "/versions/99").status_code == 404
    listed = api("GET", "/reports?status=saved").json()["data"]["items"][0]
    assert [x["version"] for x in listed["versions"]] == [2, 1]
    assert api("GET", "/summary").json()["data"]["report_count"] == 1


def test_same_payment_from_two_lists_keeps_each_lists_source_id(monkeypatch):
    from alethical.api.finance_workspace_schemas import Selection

    draft = evidence.empty()
    requests = []

    def resolve(db, scope, version, ids):
        kind = scope["kind"]
        requests.append((kind, set(ids)))
        row = finding(kind + ":11", "203.86")
        row["evidence_key"] = "shared-snapshot:11"
        return {"scope": scope, "source_version": "held", "findings": [row], "gaps": []}

    monkeypatch.setattr(evidence, "canonical", resolve)
    groups = [
        Selection.model_validate(
            {
                "context": {**context(kind), "scope": {"kind": kind}},
                "mode": "selected",
                "ids": [kind + ":11"],
                "source_version": "held",
            }
        )
        for kind in ("race_payments", "printed_payments")
    ]
    evidence.add_groups(None, draft, groups, [])
    assert len(draft["findings"]) == 1
    requests.clear()
    evidence.updated(None, draft)
    assert requests == [
        ("race_payments", {"race_payments:11"}),
        ("printed_payments", {"printed_payments:11"}),
    ]


@pytest.mark.parametrize("reverse", [True, False])
def test_same_payment_keeps_evidence_from_both_paths_without_double_counting(
    api, monkeypatch, reverse
):
    from alethical.api.services import finance_workspace_evidence as evidence

    payment = {"evidence_key": "snapshot:10", "amount": "50.25"}
    download = {"source": "Board download", "locator": "Row 10"}
    invoice = {
        "source": "Station invoice",
        "locator": "Page 3",
        "source_version": "invoice-v2",
    }
    scopes = ["printed", "advertising"]

    def resolve(db, scope, version, ids):
        is_ad = scope["name"] == "advertising"
        record = {
            "id": scope["name"] + ":10",
            "evidence_key": "snapshot:10",
            "kind": "payment",
            "title": "Filed payment",
            "fields": {
                "amount": "50.25",
                **({"invoice_number": "123"} if is_ad else {"payer": "Campaign"}),
            },
            "citations": [download, invoice] if is_ad else [download],
            "qualifications": ["Confirmed payment match"]
            if is_ad
            else ["Exact filed spelling"],
            "export_rows": {"payment": [{**payment, "match_basis": scope["name"]}]},
        }
        return {
            "scope": scope,
            "source_version": "v1",
            "findings": [record],
            "gaps": [],
        }

    monkeypatch.setattr(evidence, "canonical", resolve)
    groups = [
        {
            "context": {"question": noun, "scope": {"name": noun}},
            "source_version": "v1",
            "mode": "selected",
            "ids": [noun + ":10"],
        }
        for noun in (reversed(scopes) if reverse else scopes)
    ]
    draft = post(api, "/reports", {"title": "Coverage", "groups": groups})
    detail = api("GET", "/reports/" + draft["id"]).json()["data"]
    (finding,) = detail["findings"]
    assert (
        detail["totals"][0]["count"] == 1 and detail["totals"][0]["amount"] == "50.25"
    )
    assert finding["citations"] == [download, invoice]
    assert set(finding["qualifications"]) == {
        "Exact filed spelling",
        "Confirmed payment match",
    }
    assert (
        finding["fields"]["payer"] == "Campaign"
        and finding["fields"]["invoice_number"] == "123"
    )
    (row,) = finding["export_rows"]["payment"]
    assert set(row["match_basis"].split(" | ")) == set(scopes)
