"""Health endpoint contract tests (API-CONTRACT: /health/live, /health/ready)."""

from fastapi.testclient import TestClient
from retailops.api.app import create_app
from retailops.config import Settings


def make_client() -> TestClient:
    return TestClient(create_app(Settings(environment="test")))


def test_health_live_returns_ok_without_sensitive_info() -> None:
    response = make_client().get("/health/live")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_health_ready_without_database_is_503() -> None:
    # M0.3 RED: readiness must fail (503) when the essential database is not configured.
    response = make_client().get("/health/ready")

    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "not_ready"
    assert body["checks"]["database"] == "not_configured"


def test_health_ready_with_database_ok(monkeypatch) -> None:
    monkeypatch.setattr("retailops.api.health.check_database", lambda settings: "ok")
    app = create_app(Settings(environment="test", database_url="postgresql://x"))
    response = TestClient(app).get("/health/ready")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ready"
    assert body["checks"]["config"] == "ok"
    assert body["checks"]["database"] == "ok"


def test_unknown_route_is_404() -> None:
    response = make_client().get("/no-such-route")

    assert response.status_code == 404
