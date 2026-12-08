"""Private aggregates have server-side access checks and independent sources."""

import pytest

from alethical.api.routers.admin import administrator_access, require_admin
from alethical.api.routers import (
    leadership_metrics as private,
    site_metric_accounts as accounts,
)
from alethical.api.routers import site_metrics


def test_private_report_rejects_unsigned_requests(client):
    response = client.get("/api/v1/admin/site-metrics")
    assert response.status_code == 401
    assert "operations" not in response.json()


def test_private_report_rejects_nonadmin(client):
    client.app.dependency_overrides[administrator_access] = lambda: False
    response = client.get("/api/v1/admin/site-metrics")
    assert response.status_code == 403


def test_private_sources_fail_independently(client, monkeypatch):
    client.app.dependency_overrides[require_admin] = lambda: None

    def failed(*args, **kwargs):
        raise RuntimeError("private@example.invalid should never leave server")

    monkeypatch.setattr(private, "leadership_metrics", failed)
    monkeypatch.setattr(
        private,
        "aggregate_account_signups",
        lambda *a, **kw: {"currentAccountsCreated": 3},
    )
    monkeypatch.setattr(
        site_metrics, "site_metric_data", lambda *a, **kw: {"actions7d": {}}
    )
    response = client.get("/api/v1/admin/site-metrics")
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "private, no-store"
    result = response.json()
    assert result["operations"] is None
    assert result["accounts"]["currentAccountsCreated"] == 3
    assert result["activity"] == {"actions7d": {}}
    assert result["errors"]["operations"]
    assert result["errors"]["accounts"] is None
    assert "private@example" not in response.text


@pytest.mark.parametrize("version", [1, 2, 3])
def test_current_legislator_count_is_opt_in_for_older_browser_bundles(
    client, monkeypatch, version
):
    client.app.dependency_overrides[require_admin] = lambda: None
    monkeypatch.setattr(
        private,
        "leadership_metrics",
        lambda *a, **kw: {"corpus": {"legislators": 206, "current_legislators": 200}},
    )
    monkeypatch.setattr(private, "aggregate_account_signups", lambda *a, **kw: {})
    monkeypatch.setattr(site_metrics, "site_metric_data", lambda *a, **kw: {})
    response = client.get(f"/api/v1/admin/site-metrics?version={version}")
    assert response.status_code == 200
    corpus = response.json()["operations"]["corpus"]
    assert corpus["legislators"] == 206
    assert ("current_legislators" in corpus) is (version >= 2)
    if version == 3:
        assert set(response.json()) == {"asOf", "operations", "errors"}
        assert response.json()["errors"] == {"operations": None}


def test_private_signup_failure_never_becomes_zero(client, monkeypatch):
    client.app.dependency_overrides[require_admin] = lambda: None

    def failed(*args, **kwargs):
        raise RuntimeError("private source detail")

    monkeypatch.setattr(accounts, "aggregate_account_signups", failed)
    response = client.get("/api/v1/site-metrics/accounts")
    assert response.status_code == 503
    assert response.headers["Cache-Control"] == "no-store"
    assert response.json() == {
        "error": "Account creation totals are temporarily unavailable."
    }


def test_private_signup_success_has_only_aggregate_source_result(client, monkeypatch):
    client.app.dependency_overrides[require_admin] = lambda: None
    monkeypatch.setattr(
        accounts,
        "aggregate_account_signups",
        lambda *a, **kw: {"currentAccountsCreated": 3},
    )
    response = client.get("/api/v1/site-metrics/accounts")
    assert response.status_code == 200
    assert response.json() == {"currentAccountsCreated": 3}
    assert response.headers["Cache-Control"] == "private, no-store"


@pytest.mark.parametrize(
    "path", ["/api/v1/site-metrics?version=2", "/api/v1/site-metrics/accounts"]
)
def test_report_sources_reject_unsigned_requests(client, path):
    response = client.get(path)
    assert response.status_code == 401
    assert response.headers.get("cache-control", "no-store") == "no-store"


@pytest.mark.parametrize(
    "path", ["/api/v1/site-metrics?version=2", "/api/v1/site-metrics/accounts"]
)
def test_report_sources_reject_nonadmins(client, path):
    client.app.dependency_overrides[administrator_access] = lambda: False
    assert client.get(path).status_code == 403
