"""Idempotent executor + reconciliation on real PostgreSQL (M4.2 RED).

ERP side runs the real mock ERP app (TestClient) on a disposable schema;
the executor talks to it through HttpErpClient with a proxy transport.
A commit-then-timeout transport simulates ERP committing before the
response is lost.
"""

import os
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from mock_erp.app import create_app as create_erp_app
from retailops.api.app import create_app
from retailops.application.approvals import (
    ProposalPayload,
    create_proposal,
    decide_proposal,
)
from retailops.application.dispatch import create_dispatch_for_run
from retailops.application.executor import ExecutorService
from retailops.application.principal import Principal
from retailops.application.run_worker import run_dispatch_once
from retailops.config import Settings
from retailops.domain.fixtures import load_fixtures
from retailops.infrastructure.app_models import (
    AppBase,
    OperationAttemptRow,
    ProposalRow,
    RunRow,
)
from retailops.infrastructure.erp_client import HttpErpClient
from retailops.infrastructure.erp_models import (
    DailySalesRow,
    ErpBase,
    InventoryRow,
    OrderRow,
    ProductRow,
    StoreRow,
    TransferRequestRow,
)
from retailops.infrastructure.seed import seed_users
from sqlalchemy import create_engine, func, select, text, update
from sqlalchemy.orm import Session, sessionmaker

pytestmark = pytest.mark.integration

APP_SCHEMA = "executor_app_schema"
ERP_SCHEMA = "executor_erp_schema"
ROOT = Path(__file__).resolve().parents[2]
NOW = datetime(2026, 12, 9, 12, 0, tzinfo=UTC)
REGIONS = {"IST-001": "IST", "IST-002": "IST", "IST-003": "IST", "ANK-001": "ANK"}
ANALYST = Principal("analyst-ist", "analyst", frozenset({"IST"}))
MANAGER = Principal("manager-ist", "manager", frozenset({"IST"}))


def resolver(store_id: str) -> str | None:
    return REGIONS.get(store_id)


class ProxyTransport(httpx.BaseTransport):
    """Sync transport delegating to the mock ERP TestClient (in-process)."""

    def __init__(self, erp_client: TestClient) -> None:
        self._erp = erp_client

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        response = self._erp.request(
            request.method,
            request.url.path
            + (f"?{request.url.query.decode()}" if request.url.query else ""),
            content=request.content,
            headers={
                "Content-Type": request.headers.get("content-type", "application/json")
            },
        )
        return httpx.Response(
            response.status_code,
            headers=dict(response.headers),
            content=response.content,
            request=request,
        )


class CommitThenTimeoutTransport(ProxyTransport):
    """Forwards the request (ERP commits) then loses the response."""

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        if request.method == "POST" and request.url.path == "/erp/transfer-requests":
            super().handle_request(request)  # ERP commits here
            raise httpx.ConnectTimeout(
                "response lost after ERP commit", request=request
            )
        return super().handle_request(request)


@pytest.fixture()
def env():
    url = os.getenv("TEST_DATABASE_URL") or os.getenv("RETAILOPS_DATABASE_URL") or ""
    if not url:
        if os.getenv("CI"):
            pytest.fail("TEST_DATABASE_URL/RETAILOPS_DATABASE_URL not set in CI")
        pytest.skip("TEST_DATABASE_URL not set")
    url = url.replace("postgresql://", "postgresql+psycopg://", 1)
    admin = create_engine(url)
    with admin.begin() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        for schema in (APP_SCHEMA, ERP_SCHEMA):
            conn.execute(text(f"DROP SCHEMA IF EXISTS {schema} CASCADE"))
            conn.execute(text(f"CREATE SCHEMA {schema}"))
    app_engine = create_engine(
        url, connect_args={"options": f"-csearch_path={APP_SCHEMA},public"}
    )
    erp_engine = create_engine(
        url, connect_args={"options": f"-csearch_path={ERP_SCHEMA},public"}
    )
    AppBase.metadata.create_all(app_engine, checkfirst=False)
    ErpBase.metadata.create_all(erp_engine, checkfirst=False)
    app_factory = sessionmaker(bind=app_engine, expire_on_commit=False)
    erp_factory = sessionmaker(bind=erp_engine, expire_on_commit=False)

    data = load_fixtures(ROOT / "fixtures" / "retail")
    with Session(erp_engine) as session:
        session.add_all(
            [
                StoreRow(
                    store_id=s.store_id,
                    region=s.region,
                    name=s.name,
                    timezone=s.timezone,
                )
                for s in data.stores
            ]
        )
        session.add_all(
            [
                ProductRow(
                    sku=p.sku,
                    name=p.name,
                    category=p.category,
                    unit_price_minor=p.unit_price_minor,
                )
                for p in data.products
            ]
        )
        session.flush()
        session.add_all(
            [
                InventoryRow(
                    store_id=i.store_id,
                    sku=i.sku,
                    available_units=i.available_units,
                    inventory_version=i.inventory_version,
                    as_of=i.as_of,
                )
                for i in data.inventory
            ]
        )
        session.add_all(
            [
                DailySalesRow(
                    store_id=s.store_id,
                    sku=s.sku,
                    business_date=s.business_date,
                    units=s.units,
                    net_sales_minor=s.net_sales_minor,
                )
                for s in data.sales
            ]
        )
        session.add_all(
            [
                OrderRow(
                    order_id=o.order_id,
                    store_id=o.store_id,
                    status=o.status,
                    updated_at=o.updated_at,
                )
                for o in data.orders
            ]
        )
        session.commit()
    with Session(app_engine) as session:
        seed_users(session, data.users, "pw-test")
        session.commit()

    erp_test_client = TestClient(create_erp_app(session_factory=erp_factory))
    yield app_factory, erp_engine, erp_test_client
    with admin.begin() as conn:
        for schema in (APP_SCHEMA, ERP_SCHEMA):
            conn.execute(text(f"DROP SCHEMA IF EXISTS {schema} CASCADE"))
    app_engine.dispose()
    erp_engine.dispose()
    admin.dispose()


def _payload(**over) -> ProposalPayload:
    data = {
        "schema_version": 1,
        "sku": "SKU-1042",
        "source_store_id": "IST-002",
        "target_store_id": "IST-001",
        "quantity": 26,
        "source_inventory_version": 1,
        "target_inventory_version": 1,
        "policy_version": "rules-v1",
    }
    data.update(over)
    return ProposalPayload(**data)


def _approved_proposal(factory, *, run_id="run_exec_1", payload_data=None) -> str:
    with factory() as session:
        run = RunRow(
            run_id=run_id,
            actor_id="analyst-ist",
            status="WAITING_FOR_APPROVAL",
            normalized_request="Transfer SKU-1042",
            state_version=1,
        )
        session.add(run)
        session.flush()
        create_dispatch_for_run(session, run)
        proposal = create_proposal(
            session,
            run_id=run_id,
            proposer=ANALYST,
            payload=payload_data or _payload(),
            store_region_resolver=resolver,
            citations=["chunk-1"],
            now=NOW,
        )
        session.commit()
        pid, digest = proposal.proposal_id, proposal.payload_hash
    with factory() as session:
        decide_proposal(
            session,
            proposal_id=pid,
            approver=MANAGER,
            decision="APPROVED",
            expected_digest=digest,
            store_region_resolver=resolver,
            now=NOW,
        )
        session.commit()
    return pid


def _executor(factory, erp_client: TestClient, transport=None) -> ExecutorService:
    http = HttpErpClient(
        "http://erp.test",
        transport=transport or ProxyTransport(erp_client),
    )
    return ExecutorService(factory, erp_client=http, store_region_resolver=resolver)


def _erp_request_count(erp_engine) -> int:
    with Session(erp_engine) as session:
        return int(
            session.scalar(select(func.count()).select_from(TransferRequestRow)) or 0
        )


def test_happy_execution_verified(env) -> None:
    factory, erp_engine, erp_client = env
    pid = _approved_proposal(factory)
    executor = _executor(factory, erp_client)

    result = executor.execute_approved("run_exec_1")
    assert result.status == "VERIFIED"
    assert result.request_id
    assert _erp_request_count(erp_engine) == 1

    with factory() as session:
        proposal = session.get(ProposalRow, pid)
        assert proposal.status == "EXECUTED"
        run = session.get(RunRow, "run_exec_1")
        assert run.status == "COMPLETED" and run.outcome == "transfer_requested"
        attempt = session.scalars(select(OperationAttemptRow)).one()
        assert attempt.status == "VERIFIED"
        assert attempt.remote_request_id == result.request_id
        assert attempt.operation_key == f"op-{pid}"


def test_duplicate_execution_returns_same_request_once(env) -> None:
    factory, erp_engine, erp_client = env
    _approved_proposal(factory)
    executor = _executor(factory, erp_client)
    first = executor.execute_approved("run_exec_1")
    second = executor.execute_approved("run_exec_1")
    assert first.status == second.status == "VERIFIED"
    assert first.request_id == second.request_id
    assert _erp_request_count(erp_engine) == 1


def test_erp_commit_then_timeout_reconciles(env) -> None:
    factory, erp_engine, erp_client = env
    pid = _approved_proposal(factory, run_id="run_exec_timeout")
    flaky = _executor(
        factory, erp_client, transport=CommitThenTimeoutTransport(erp_client)
    )

    result = flaky.execute_approved("run_exec_timeout")
    assert result.status == "RECONCILING"
    assert _erp_request_count(erp_engine) == 1  # ERP committed despite lost response
    with factory() as session:
        run = session.get(RunRow, "run_exec_timeout")
        assert run.status == "RECONCILING"

    healed = _executor(factory, erp_client)
    reconciled = healed.reconcile_operation(f"op-{pid}")
    assert reconciled.status == "VERIFIED"
    assert _erp_request_count(erp_engine) == 1
    with factory() as session:
        run = session.get(RunRow, "run_exec_timeout")
        assert run.status == "COMPLETED" and run.outcome == "transfer_requested"


def test_changed_inventory_version_fails_closed(env) -> None:
    factory, erp_engine, erp_client = env
    pid = _approved_proposal(factory, run_id="run_exec_stale")
    with Session(erp_engine) as session:
        session.execute(
            update(InventoryRow)
            .where(InventoryRow.store_id == "IST-002", InventoryRow.sku == "SKU-1042")
            .values(inventory_version=99)
        )
        session.commit()

    executor = _executor(factory, erp_client)
    result = executor.execute_approved("run_exec_stale")
    assert result.status == "FAILED"
    assert _erp_request_count(erp_engine) == 0
    with factory() as session:
        assert session.get(ProposalRow, pid).status == "SUPERSEDED"
        run = session.get(RunRow, "run_exec_stale")
        assert run.status == "FAILED" and run.outcome == "stale_proposal"


def test_stale_policy_version_fails_closed(env) -> None:
    factory, erp_engine, erp_client = env
    pid = _approved_proposal(
        factory,
        run_id="run_exec_policy",
        payload_data=_payload(policy_version="rules-v0"),
    )
    executor = _executor(factory, erp_client)
    result = executor.execute_approved("run_exec_policy")
    assert result.status == "FAILED"
    assert _erp_request_count(erp_engine) == 0
    with factory() as session:
        assert session.get(ProposalRow, pid).status == "SUPERSEDED"


class _StubGraph:
    def invoke(self, initial, config=None):
        return {
            **initial,
            "status": "COMPLETED",
            "outcome": "completed",
            "intent": "transfer",
            "graph_version": "graph-v1",
            "findings": [],
            "evidence_ids": [],
            "tool_calls": [],
        }

    def get_state(self, config):
        raise ValueError("No checkpointer set")


def test_worker_executes_approved_via_executor(env) -> None:
    factory, erp_engine, erp_client = env
    _approved_proposal(factory, run_id="run_exec_worker")
    with factory() as session:
        from retailops.infrastructure.app_models import DispatchJobRow as _DJ
        from sqlalchemy import select as _select

        job = session.scalars(
            _select(_DJ).where(_DJ.run_id == "run_exec_worker", _DJ.generation == 2)
        ).one()

    executor = _executor(factory, erp_client)
    result = run_dispatch_once(
        factory,
        job_id=job.job_id,
        worker_id="w-exec",
        graph_factory=lambda principal: _StubGraph(),
        now=NOW,
        store_region_resolver=resolver,
        executor=executor,
    )
    assert result.status == "COMPLETED"
    assert result.outcome == "transfer_requested"
    assert _erp_request_count(erp_engine) == 1


def _proposal_ref(factory, run_id: str, user_id: str = "analyst-ist"):
    client = TestClient(
        create_app(
            Settings(environment="test", auth_secret="test-auth-secret"),
            session_factory=factory,
            publish_dispatch=False,
        )
    )
    token = client.post(
        "/auth/token", json={"user_id": user_id, "password": "pw-test"}
    ).json()["access_token"]
    response = client.get(
        f"/runs/{run_id}", headers={"Authorization": f"Bearer {token}"}
    )
    if response.status_code != 200:
        return response.status_code
    [proposal] = response.json()["proposals"]
    return proposal


def test_run_detail_shows_decision_and_verified_request(env) -> None:
    factory, _, erp_client = env
    pid = _approved_proposal(factory)
    before = _proposal_ref(factory, "run_exec_1")
    assert before["status"] == "APPROVED"
    assert before["transfer"] is None

    result = _executor(factory, erp_client).execute_approved("run_exec_1")
    proposal = _proposal_ref(factory, "run_exec_1")
    assert proposal["proposal_id"] == pid
    assert proposal["status"] == "EXECUTED"
    decision = proposal["decision"]
    assert decision["decision"] == "APPROVED"
    assert decision["approver_id"] == "manager-ist"
    assert datetime.fromisoformat(decision["decided_at"]) == NOW
    assert proposal["transfer"] == {
        "status": "VERIFIED",
        "request_id": result.request_id,
    }
    assert _proposal_ref(factory, "run_exec_1", "analyst-ank") == 404


def test_run_detail_has_no_request_id_while_unconfirmed(env) -> None:
    factory, _, erp_client = env
    _approved_proposal(factory)
    _executor(
        factory, erp_client, transport=CommitThenTimeoutTransport(erp_client)
    ).execute_approved("run_exec_1")
    assert _proposal_ref(factory, "run_exec_1")["transfer"] == {
        "status": "RECONCILING",
        "request_id": None,
    }


def test_run_detail_of_an_undecided_proposal(env) -> None:
    factory, _, _ = env
    with factory() as session:
        session.add(
            RunRow(
                run_id="run_undecided",
                actor_id="analyst-ist",
                status="WAITING_FOR_APPROVAL",
                normalized_request="Transfer SKU-1042",
                state_version=1,
            )
        )
        session.flush()
        create_proposal(
            session,
            run_id="run_undecided",
            proposer=ANALYST,
            payload=_payload(),
            store_region_resolver=resolver,
            citations=["chunk-1"],
            now=NOW,
        )
        session.commit()
    proposal = _proposal_ref(factory, "run_undecided")
    assert proposal["status"] == "PENDING"
    assert proposal["decision"] is None
    assert proposal["transfer"] is None
