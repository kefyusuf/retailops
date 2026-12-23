"""Scoped run API + auth on real PostgreSQL (M1.2 RED).

App tables in a disposable schema; users seeded from fixtures with a
runtime-generated test password (never stored in the repository).
"""

import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from retailops.api.app import create_app
from retailops.config import Settings
from retailops.domain.fixtures import load_fixtures
from retailops.infrastructure.app_models import AppBase
from retailops.infrastructure.seed import seed_users
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

pytestmark = pytest.mark.integration

SCHEMA = "app_test_schema"
ROOT = Path(__file__).resolve().parents[2]
PASSWORD = "test-only-password-not-a-secret"


@pytest.fixture()
def api():
    url = os.getenv("TEST_DATABASE_URL") or os.getenv("RETAILOPS_DATABASE_URL") or ""
    if not url:
        if os.getenv("CI"):
            pytest.fail("TEST_DATABASE_URL/RETAILOPS_DATABASE_URL not set in CI")
        pytest.skip("TEST_DATABASE_URL not set")
    url = url.replace("postgresql://", "postgresql+psycopg://", 1)
    admin = create_engine(url)
    with admin.begin() as conn:
        conn.execute(text(f"DROP SCHEMA IF EXISTS {SCHEMA} CASCADE"))
        conn.execute(text(f"CREATE SCHEMA {SCHEMA}"))
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    scoped = create_engine(
        url, connect_args={"options": f"-csearch_path={SCHEMA},public"}
    )
    AppBase.metadata.create_all(scoped, checkfirst=False)
    factory = sessionmaker(bind=scoped, expire_on_commit=False)
    dataset = load_fixtures(ROOT / "fixtures" / "retail")
    with Session(scoped) as session:
        seed_users(session, dataset.users, PASSWORD)
        session.commit()

    settings = Settings(
        environment="test",
        auth_secret="test-auth-secret",
        database_url=url,
    )
    store_regions = {s.store_id: s.region for s in dataset.stores}
    client = TestClient(
        create_app(
            settings,
            session_factory=factory,
            store_region_resolver=store_regions.get,
            store_directory=lambda: [
                {"store_id": s.store_id, "region": s.region, "name": s.name}
                for s in dataset.stores
            ],
        )
    )
    yield client
    with admin.begin() as conn:
        conn.execute(text(f"DROP SCHEMA IF EXISTS {SCHEMA} CASCADE"))
    scoped.dispose()
    admin.dispose()


def _token(client: TestClient, user_id: str) -> str:
    response = client.post(
        "/auth/token", json={"user_id": user_id, "password": PASSWORD}
    )
    assert response.status_code == 200, response.text
    return response.json()["access_token"]


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_token_flow_and_wrong_password(api: TestClient) -> None:
    bad = api.post("/auth/token", json={"user_id": "analyst-ist", "password": "wrong"})
    assert bad.status_code == 401
    assert _token(api, "analyst-ist")


def test_unauthenticated_runs_rejected(api: TestClient) -> None:
    assert api.get("/runs").status_code == 401
    assert (
        api.post(
            "/runs", json={"request_text": "hi", "client_idempotency_key": "k-12345678"}
        ).status_code
        == 401
    )


def test_create_run_idempotent_and_conflicting_reuse(api: TestClient) -> None:
    token = _token(api, "analyst-ist")
    body = {
        "request_text": "inventory risk IST-001 SKU-1042",
        "client_idempotency_key": "run-key-1",
    }
    first = api.post("/runs", headers=_auth(token), json=body)
    assert first.status_code == 202
    run_id = first.json()["run_id"]

    again = api.post("/runs", headers=_auth(token), json=body)
    assert again.status_code == 200
    assert again.json()["run_id"] == run_id

    conflict = api.post(
        "/runs",
        headers=_auth(token),
        json={"request_text": "different text", "client_idempotency_key": "run-key-1"},
    )
    assert conflict.status_code == 409


def test_cross_scope_run_read_is_404_and_create_filter_forbidden(
    api: TestClient,
) -> None:
    analyst = _token(api, "analyst-ist")
    created = api.post(
        "/runs",
        headers=_auth(analyst),
        json={"request_text": "check ANK", "client_idempotency_key": "run-key-ank"},
    )
    run_id = created.json()["run_id"]

    other = _token(api, "analyst-ank")
    assert api.get(f"/runs/{run_id}", headers=_auth(other)).status_code == 404

    forbidden = api.post(
        "/runs",
        headers=_auth(analyst),
        json={
            "request_text": "scan ANK stores",
            "client_idempotency_key": "run-key-2",
            "store_filter": ["ANK-001"],
        },
    )
    assert forbidden.status_code == 403


def test_list_runs_scoped_to_actor(api: TestClient) -> None:
    analyst = _token(api, "analyst-ist")
    api.post(
        "/runs",
        headers=_auth(analyst),
        json={"request_text": "mine", "client_idempotency_key": "run-key-mine"},
    )
    listed = api.get("/runs", headers=_auth(analyst))
    assert listed.status_code == 200
    assert len(listed.json()["items"]) == 1

    ank = _token(api, "analyst-ank")
    listed_ank = api.get("/runs", headers=_auth(ank))
    assert listed_ank.json()["items"] == []


def test_run_responses_include_the_redacted_request_and_outcome(
    api: TestClient,
) -> None:
    headers = _auth(_token(api, "analyst-ist"))
    created = api.post(
        "/runs",
        headers=headers,
        json={
            "request_text": "Inventory risk IST-001 key sk-abcdefghijklmnop",
            "client_idempotency_key": "run-key-text",
        },
    ).json()
    listed = api.get("/runs", headers=headers).json()["items"][0]
    detail = api.get(f"/runs/{created['run_id']}", headers=headers).json()
    for body in (created, listed, detail):
        assert body["request_text"] == "Inventory risk IST-001 key [REDACTED]"
        assert body["outcome"] is None


def test_stores_are_limited_to_the_regions_of_the_caller(api: TestClient) -> None:
    assert api.get("/stores").status_code == 401
    analyst = api.get("/stores", headers=_auth(_token(api, "analyst-ist"))).json()
    assert {"store_id": "IST-001", "name": "North"} in analyst
    assert {s["store_id"] for s in analyst} == {"IST-001", "IST-002", "IST-003"}
    admin = api.get("/stores", headers=_auth(_token(api, "admin"))).json()
    assert "ANK-001" in {s["store_id"] for s in admin}


def test_stores_report_an_unavailable_erp(api: TestClient) -> None:
    def broken():
        raise RuntimeError("mock ERP unreachable")

    api.app.state.store_directory = broken
    response = api.get("/stores", headers=_auth(_token(api, "analyst-ist")))
    assert response.status_code == 503
    assert response.json()["code"] == "UPSTREAM_UNAVAILABLE"
