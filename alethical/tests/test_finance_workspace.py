"""Exercise the deployed API paths against real account-scoped PostgreSQL tables."""

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from fastapi import Header, HTTPException
import pytest
from sqlalchemy import text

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
        if authorization not in {"Bearer A", "Bearer B", "Bearer shared"}:
            raise HTTPException(401)
        return FinanceAccount(
            f"{prefix}-{authorization}",
            "private@example.test",
            False,
            authorization != "Bearer shared",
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
        assert api("GET", collection, who="shared").status_code == 403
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
