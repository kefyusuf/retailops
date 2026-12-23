"""Durable dispatch, leasing, worker execution and SSE (M2.3 RED, real PostgreSQL)."""

import os
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from retailops.agents.graph import build_graph
from retailops.api.app import create_app
from retailops.application.budget import RunBudget
from retailops.application.dispatch import (
    claim_dispatch,
    create_dispatch_for_run,
    reconcile_dispatches,
    record_evidence,
    renew_dispatch_lease,
)
from retailops.application.planning import Planner
from retailops.application.principal import Principal
from retailops.application.run_worker import run_dispatch_once
from retailops.config import Settings
from retailops.domain.fixtures import load_fixtures
from retailops.infrastructure.app_models import (
    AppBase,
    DispatchJobRow,
    EvidenceRow,
    ProposalRow,
    RunEventRow,
    RunRow,
)
from retailops.infrastructure.erp_client import HttpErpClient
from retailops.infrastructure.seed import seed_users
from retailops.providers.fake import FakeProvider
from retailops.tools.gateway import ToolGateway
from sqlalchemy import create_engine, select, text, update
from sqlalchemy.orm import Session, sessionmaker

pytestmark = pytest.mark.integration

SCHEMA = "dispatch_test_schema"
ROOT = Path(__file__).resolve().parents[2]
PASSWORD = "test-only-password-not-a-secret"
NOW = datetime(2026, 12, 9, 12, 0, tzinfo=UTC)

REGIONS = {"IST-001": "IST", "IST-002": "IST", "IST-003": "IST", "ANK-001": "ANK"}
STOCK = {"IST-001": 2, "IST-002": 100, "IST-003": 5, "ANK-001": 80}


def fake_erp_handler(request: httpx.Request) -> httpx.Response:
    path, params = request.url.path, request.url.params
    if path == "/erp/stores":
        return httpx.Response(
            200,
            json=[
                {"store_id": s, "region": r, "name": s, "timezone": "Europe/Istanbul"}
                for s, r in REGIONS.items()
            ],
        )
    if path.startswith("/erp/stores/"):
        sid = path.rsplit("/", 1)[-1]
        return httpx.Response(
            200,
            json={
                "store_id": sid,
                "region": REGIONS[sid],
                "name": sid,
                "timezone": "Europe/Istanbul",
            },
        )
    if path == "/erp/inventory":
        return httpx.Response(
            200,
            json=[
                {
                    "store_id": s,
                    "region": REGIONS[s],
                    "sku": params["sku"],
                    "available_units": STOCK[s],
                    "inventory_version": 1,
                    "as_of": "2026-12-07T09:00:00Z",
                }
                for s in params["store_ids"].split(",")
            ],
        )
    if path == "/erp/sales":
        from datetime import date as _date
        from datetime import timedelta as _td

        start, end = (
            _date.fromisoformat(params["start"]),
            _date.fromisoformat(params["end"]),
        )
        rows, day = [], start
        while day <= end:
            rows.append(
                {
                    "store_id": params["store_id"],
                    "sku": params.get("sku", "SKU-1042"),
                    "business_date": day.isoformat(),
                    "units": 4,
                    "net_sales_minor": 40000,
                }
            )
            day += _td(days=1)
        return httpx.Response(200, json=rows)
    return httpx.Response(404, json={"code": "NOT_FOUND"})


@pytest.fixture()
def db():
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
    yield factory
    with admin.begin() as conn:
        conn.execute(text(f"DROP SCHEMA IF EXISTS {SCHEMA} CASCADE"))
    scoped.dispose()
    admin.dispose()


def _settings(url: str = "") -> Settings:
    return Settings(
        environment="test", auth_secret="test-auth-secret", database_url=url or None
    )


def _make_run(session: Session, actor: str = "analyst-ist") -> str:
    run_id = f"run_{actor}_{id(session)}_{len(session.scalars(select(RunRow)).all())}"
    run = RunRow(
        run_id=run_id,
        actor_id=actor,
        status="PENDING",
        normalized_request="Inventory risk for SKU-1042 at IST-001",
        client_idempotency_key=f"key-{run_id}",
        state_version=1,
    )
    session.add(run)
    session.flush()
    create_dispatch_for_run(session, run)
    session.commit()
    return run_id


def test_create_run_persists_dispatch_and_publishes(db) -> None:
    published: list[tuple[str, int]] = []

    def publisher(run_id: str, generation: int) -> bool:
        published.append((run_id, generation))
        return True

    app = create_app(
        _settings(),
        session_factory=db,
        dispatch_publisher=publisher,
        publish_dispatch=True,
    )
    client = TestClient(app)
    token_response = client.post(
        "/auth/token", json={"user_id": "analyst-ist", "password": PASSWORD}
    )
    token = token_response.json()["access_token"]
    created = client.post(
        "/runs",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "request_text": "Inventory risk for SKU-1042 at IST-001",
            "client_idempotency_key": "dispatch-key-1",
        },
    )
    assert created.status_code == 202
    run_id = created.json()["run_id"]
    assert published == [(run_id, 1)]

    with db() as session:
        job = session.scalars(
            select(DispatchJobRow).where(DispatchJobRow.run_id == run_id)
        ).one()
        assert job.generation == 1
        assert job.status == "PENDING"
        assert job.published_at is not None


def test_claim_fencing_and_stale_worker_rejected(db) -> None:
    with db() as session:
        run_id = _make_run(session)
        job = session.scalars(
            select(DispatchJobRow).where(DispatchJobRow.run_id == run_id)
        ).one()
        job_id = job.job_id

    with db() as session:
        fence_a = claim_dispatch(
            session, job_id, worker_id="worker-a", lease_seconds=30, now=NOW
        )
        assert fence_a is not None
        # Active lease blocks worker B.
        assert (
            claim_dispatch(
                session, job_id, worker_id="worker-b", lease_seconds=30, now=NOW
            )
            is None
        )
        # Expire the lease, then B claims with a newer fence.
        session.execute(
            update(DispatchJobRow)
            .where(DispatchJobRow.job_id == job_id)
            .values(lease_until=NOW - timedelta(seconds=1))
        )
        session.commit()
        fence_b = claim_dispatch(
            session, job_id, worker_id="worker-b", lease_seconds=30, now=NOW
        )
        assert fence_b is not None and fence_b > fence_a
        # Stale worker A can no longer renew.
        assert (
            renew_dispatch_lease(
                session,
                job_id,
                worker_id="worker-a",
                fence=fence_a,
                lease_seconds=30,
                now=NOW,
            )
            is False
        )
        assert (
            renew_dispatch_lease(
                session,
                job_id,
                worker_id="worker-b",
                fence=fence_b,
                lease_seconds=30,
                now=NOW,
            )
            is True
        )


def test_reconciler_republishes_unpublished(db) -> None:
    with db() as session:
        run_id = _make_run(session)
    published: list[tuple[str, int]] = []

    def publisher(rid: str, generation: int) -> bool:
        published.append((rid, generation))
        return True

    with db() as session:
        count = reconcile_dispatches(session, publisher, now=NOW)
    assert count == 1
    assert published == [(run_id, 1)]


def _graph_factory(principal: Principal, *, handler=fake_erp_handler):
    erp = HttpErpClient("http://erp.test", transport=httpx.MockTransport(handler))
    gateway = ToolGateway(erp_client=erp)
    provider = FakeProvider(
        responses=[
            {
                "schema_version": 1,
                "intent": "inventory",
                "route": "inventory",
                "summary": "t",
            }
        ]
    )
    planner = Planner(provider=provider, budget=RunBudget())
    return build_graph(gateway=gateway, erp_client=erp, planner=planner)


def test_worker_executes_persists_events_and_evidence(db) -> None:
    with db() as session:
        run_id = _make_run(session)
        job = session.scalars(
            select(DispatchJobRow).where(DispatchJobRow.run_id == run_id)
        ).one()
        job_id = job.job_id

    result = run_dispatch_once(
        db,
        job_id=job_id,
        worker_id="worker-test",
        graph_factory=_graph_factory,
        now=NOW,
    )
    assert result.status == "COMPLETED"

    with db() as session:
        run = session.get(RunRow, run_id)
        assert (
            run is not None and run.status == "COMPLETED" and run.outcome == "completed"
        )
        events = session.scalars(
            select(RunEventRow)
            .where(RunEventRow.run_id == run_id)
            .order_by(RunEventRow.sequence)
        ).all()
        types = [e.event_type for e in events]
        assert types[0] == "RUN_STARTED"
        assert types[-1] == "RUN_COMPLETED"
        assert [e.sequence for e in events] == sorted(e.sequence for e in events)
        evidence = session.scalars(
            select(EvidenceRow).where(EvidenceRow.run_id == run_id)
        ).all()
        assert evidence
        job = session.get(DispatchJobRow, job_id)
        assert job is not None and job.status == "COMPLETED"


def test_duplicate_worker_delivery_does_not_reexecute(db) -> None:
    with db() as session:
        run_id = _make_run(session)
        job_id = (
            session.scalars(
                select(DispatchJobRow).where(DispatchJobRow.run_id == run_id)
            )
            .one()
            .job_id
        )

    first = run_dispatch_once(
        db, job_id=job_id, worker_id="w1", graph_factory=_graph_factory, now=NOW
    )
    second = run_dispatch_once(
        db, job_id=job_id, worker_id="w2", graph_factory=_graph_factory, now=NOW
    )
    assert first.status == "COMPLETED"
    assert second.status == "ALREADY_COMPLETED"

    with db() as session:
        events = session.scalars(
            select(RunEventRow).where(RunEventRow.run_id == run_id)
        ).all()
        assert len([e for e in events if e.event_type == "RUN_STARTED"]) == 1


def test_sse_replay_and_scope(db) -> None:
    app = create_app(_settings(), session_factory=db, publish_dispatch=False)
    client = TestClient(app)
    token = client.post(
        "/auth/token", json={"user_id": "analyst-ist", "password": PASSWORD}
    ).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    created = client.post(
        "/runs",
        headers=headers,
        json={
            "request_text": "Inventory risk for SKU-1042 at IST-001",
            "client_idempotency_key": "sse-key-1",
        },
    )
    run_id = created.json()["run_id"]

    with db() as session:
        for seq, payload in [(1, {"status": "PENDING"}), (2, {"status": "COMPLETED"})]:
            session.add(
                RunEventRow(
                    run_id=run_id,
                    sequence=seq,
                    event_type="RUN_STATUS",
                    payload=payload,
                )
            )
        session.execute(
            update(RunRow)
            .where(RunRow.run_id == run_id)
            .values(status="COMPLETED", outcome="completed")
        )
        session.commit()

    response = client.get(f"/runs/{run_id}/events", headers=headers)
    assert response.status_code == 200
    assert "id: 1" in response.text and "id: 2" in response.text

    other_token = client.post(
        "/auth/token", json={"user_id": "analyst-ank", "password": PASSWORD}
    ).json()["access_token"]
    denied = client.get(
        f"/runs/{run_id}/events", headers={"Authorization": f"Bearer {other_token}"}
    )
    assert denied.status_code == 404


def _login(client: TestClient, user_id: str) -> dict[str, str]:
    token = client.post(
        "/auth/token", json={"user_id": user_id, "password": PASSWORD}
    ).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def _finding(
    session: Session,
    run_id: str,
    payload: dict,
    *,
    observed_at: datetime = NOW,
    scope: tuple[str, ...] = ("IST",),
) -> str:
    return record_evidence(
        session,
        run_id=run_id,
        source_type="agent_finding",
        source_id=payload["type"],
        payload=payload,
        scope=list(scope),
        observed_at=observed_at,
    ).evidence_id


def _risk(units: int) -> dict:
    return {"type": "inventory_risk", "store_id": "IST-001", "available_units": units}


def test_completed_run_returns_findings_and_evidence(db) -> None:
    with db() as session:
        run_id = _make_run(session)
        job_id = (
            session.scalars(
                select(DispatchJobRow).where(DispatchJobRow.run_id == run_id)
            )
            .one()
            .job_id
        )
    run_dispatch_once(
        db, job_id=job_id, worker_id="w", graph_factory=_graph_factory, now=NOW
    )
    client = TestClient(
        create_app(_settings(), session_factory=db, publish_dispatch=False)
    )
    headers = _login(client, "analyst-ist")

    detail = client.get(f"/runs/{run_id}", headers=headers).json()
    assert detail["outcome"] == "completed"
    assert detail["proposals"] == []
    [finding] = detail["findings"]
    assert finding["type"] == "inventory_risk"
    assert finding["hypothesis"] is False
    # 2 units at 4 units/day.
    assert finding["data"]["coverage_days"] == "1/2"

    response = client.get(f"/runs/{run_id}/evidence", headers=headers)
    assert response.status_code == 200
    # The finding itself is stored next to the tool results behind it.
    [record] = [
        item
        for item in response.json()["items"]
        if item["evidence_id"] == finding["evidence_id"]
    ]
    assert record["run_id"] == run_id
    assert record["scope"] == ["IST"]
    assert record["payload"]["coverage_days"] == "1/2"

    ank = _login(client, "analyst-ank")
    assert client.get(f"/runs/{run_id}/evidence", headers=ank).status_code == 404
    assert client.get("/runs/run_missing/evidence", headers=ank).status_code == 404
    assert client.get(f"/runs/{run_id}/evidence").status_code == 401


def test_run_detail_uses_latest_pass_and_evidence_keeps_all(db) -> None:
    later = NOW + timedelta(minutes=5)
    with db() as session:
        run_id = _make_run(session)
        first = _finding(session, run_id, _risk(2))
        decline = _finding(
            session,
            run_id,
            {"type": "sales_decline", "causal_claim": False},
            observed_at=later,
        )
        second = _finding(session, run_id, _risk(3), observed_at=later)
        session.add(
            ProposalRow(
                proposal_id="prop_65",
                run_id=run_id,
                proposer_id="analyst-ist",
                payload={},
                payload_hash="a" * 64,
                policy_version="v1",
                status="EXECUTED",
                expires_at=later,
            )
        )
        session.commit()
    client = TestClient(
        create_app(_settings(), session_factory=db, publish_dispatch=False)
    )
    headers = _login(client, "analyst-ist")

    detail = client.get(f"/runs/{run_id}", headers=headers).json()
    assert [f["evidence_id"] for f in detail["findings"]] == [second, decline]
    assert [f["hypothesis"] for f in detail["findings"]] == [False, True]
    assert detail["proposals"] == [
        {
            "proposal_id": "prop_65",
            "status": "EXECUTED",
            "expires_at": detail["proposals"][0]["expires_at"],
            "decision": None,
            "transfer": None,
        }
    ]

    items = client.get(f"/runs/{run_id}/evidence", headers=headers).json()["items"]
    assert items[0]["evidence_id"] == first
    assert {i["evidence_id"] for i in items} == {first, second, decline}


def test_evidence_hides_provider_text_and_lost_scope(db) -> None:
    with db() as session:
        run_id = _make_run(session)
        _finding(
            session,
            run_id,
            {
                "type": "error",
                "code": "PLANNER_FAILED",
                "detail": "RAW PROVIDER OUTPUT sk-abcdefghijklmnop",
            },
        )
        _finding(session, run_id, _risk(77), scope=("ANK", "IST"))
        session.commit()
    client = TestClient(
        create_app(_settings(), session_factory=db, publish_dispatch=False)
    )
    owner, admin = _login(client, "analyst-ist"), _login(client, "admin")
    for path in (f"/runs/{run_id}", f"/runs/{run_id}/evidence"):
        body = client.get(path, headers=owner).text
        assert "PLANNER_FAILED" in body
        assert "RAW PROVIDER" not in body and "sk-abc" not in body
        # The record also covers ANK, which the owner may not read (any more).
        assert "inventory_risk" not in body
        assert "inventory_risk" in client.get(path, headers=admin).text
