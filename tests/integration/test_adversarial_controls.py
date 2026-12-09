"""Adversarial controls + failure drill on real PostgreSQL (M4.3 RED)."""

import os
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from mock_erp.app import create_app as create_erp_app
from retailops.api.app import create_app
from retailops.application.approvals import (
    ApprovalError,
    ProposalPayload,
    create_proposal,
    decide_proposal,
)
from retailops.application.cancellation import CancellationError, cancel_run
from retailops.application.dispatch import (
    create_dispatch_for_run,
    reconcile_dispatches,
)
from retailops.application.executor import ExecutorService
from retailops.application.principal import Principal
from retailops.application.rate_limit import RateLimiter
from retailops.config import Settings
from retailops.domain.fixtures import load_fixtures
from retailops.infrastructure.app_models import (
    AppBase,
    DispatchJobRow,
    RunRow,
    UserRegionRow,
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
from sqlalchemy import create_engine, delete, func, select, text
from sqlalchemy.orm import Session, sessionmaker

pytestmark = pytest.mark.integration

APP_SCHEMA = "adv_app_schema"
ERP_SCHEMA = "adv_erp_schema"
ROOT = Path(__file__).resolve().parents[2]
NOW = datetime(2026, 12, 9, 12, 0, tzinfo=UTC)
PASSWORD = "test-only-password-not-a-secret"
REGIONS = {"IST-001": "IST", "IST-002": "IST", "IST-003": "IST", "ANK-001": "ANK"}
ANALYST = Principal("analyst-ist", "analyst", frozenset({"IST"}))
MANAGER = Principal("manager-ist", "manager", frozenset({"IST"}))


def resolver(store_id: str) -> str | None:
    return REGIONS.get(store_id)


class ProxyTransport(httpx.BaseTransport):
    def __init__(
        self, erp_client: TestClient, *, timeout_after_commit: bool = False
    ) -> None:
        self._erp = erp_client
        self._timeout = timeout_after_commit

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
        if (
            self._timeout
            and request.method == "POST"
            and request.url.path == "/erp/transfer-requests"
        ):
            raise httpx.ConnectTimeout(
                "response lost after ERP commit", request=request
            )
        return httpx.Response(
            response.status_code,
            headers=dict(response.headers),
            content=response.content,
            request=request,
        )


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
        seed_users(session, data.users, PASSWORD)
        session.commit()
    erp_client = TestClient(create_erp_app(session_factory=erp_factory))
    yield app_factory, erp_engine, erp_client
    with admin.begin() as conn:
        for schema in (APP_SCHEMA, ERP_SCHEMA):
            conn.execute(text(f"DROP SCHEMA IF EXISTS {schema} CASCADE"))
    app_engine.dispose()
    erp_engine.dispose()
    admin.dispose()


def _payload() -> ProposalPayload:
    return ProposalPayload(
        schema_version=1,
        sku="SKU-1042",
        source_store_id="IST-002",
        target_store_id="IST-001",
        quantity=26,
        source_inventory_version=1,
        target_inventory_version=1,
        policy_version="rules-v1",
    )


def _approved(factory, run_id: str) -> str:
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
            payload=_payload(),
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


def _executor(
    factory, erp_client: TestClient, *, timeout: bool = False
) -> ExecutorService:
    http = HttpErpClient(
        "http://erp.test",
        transport=ProxyTransport(erp_client, timeout_after_commit=timeout),
    )
    return ExecutorService(factory, erp_client=http, store_region_resolver=resolver)


def _erp_count(erp_engine) -> int:
    with Session(erp_engine) as session:
        return int(
            session.scalar(select(func.count()).select_from(TransferRequestRow)) or 0
        )


def _api(factory, **kwargs):
    settings = Settings(environment="test", auth_secret="test-auth-secret")
    return TestClient(
        create_app(
            settings, session_factory=factory, store_region_resolver=resolver, **kwargs
        )
    )


def _token(client: TestClient, user: str) -> str:
    return client.post(
        "/auth/token", json={"user_id": user, "password": PASSWORD}
    ).json()["access_token"]


def test_cancel_pending_run_blocks_worker(env) -> None:
    factory, _, _ = env
    client = _api(factory, publish_dispatch=False)
    token = _token(client, "analyst-ist")
    headers = {"Authorization": f"Bearer {token}"}
    created = client.post(
        "/runs",
        headers=headers,
        json={
            "request_text": "Inventory risk for SKU-1042 at IST-001",
            "client_idempotency_key": "cancel-key-1",
        },
    )
    run_id = created.json()["run_id"]

    cancelled = client.post(f"/runs/{run_id}/cancel", headers=headers)
    assert cancelled.status_code == 200, cancelled.text
    assert cancelled.json()["status"] == "CANCELLED"

    with factory() as session:
        job = session.scalars(
            select(DispatchJobRow).where(DispatchJobRow.run_id == run_id)
        ).one()
        assert job.status == "CANCELLED"
        again = cancel_run(session, run_id, ANALYST, now=NOW)
        assert again.status == "CANCELLED"  # idempotent on already-cancelled


def test_cancel_completed_run_conflicts(env) -> None:
    factory, _, _ = env
    with factory() as session:
        session.add(
            RunRow(
                run_id="run_done",
                actor_id="analyst-ist",
                status="COMPLETED",
                normalized_request="done",
                state_version=2,
            )
        )
        session.commit()
    with factory() as session:
        with pytest.raises(CancellationError) as excinfo:
            cancel_run(session, "run_done", ANALYST, now=NOW)
        assert excinfo.value.code == "CONFLICT"


def test_revoked_scope_takes_effect_immediately(env) -> None:
    factory, _, _ = env
    client = _api(factory, publish_dispatch=False)
    token = _token(client, "analyst-ist")
    headers = {"Authorization": f"Bearer {token}"}
    created = client.post(
        "/runs",
        headers=headers,
        json={
            "request_text": "Inventory risk for SKU-1042 at IST-001",
            "client_idempotency_key": "revoke-key-1",
            "store_filter": ["IST-001"],
        },
    )
    assert created.status_code == 202

    # Revoke IST region in DB; the same unexpired token must lose scope at once.
    with factory() as session:
        session.execute(
            delete(UserRegionRow).where(UserRegionRow.user_id == "analyst-ist")
        )
        session.commit()

    denied = client.post(
        "/runs",
        headers=headers,
        json={
            "request_text": "Inventory risk again",
            "client_idempotency_key": "revoke-key-2",
            "store_filter": ["IST-001"],
        },
    )
    assert denied.status_code == 403


def test_auth_rate_limit(env) -> None:
    factory, _, _ = env
    limiter = RateLimiter(limit=3, window_seconds=60)
    client = _api(factory, publish_dispatch=False, rate_limiter=limiter)
    statuses = [
        client.post(
            "/auth/token", json={"user_id": "analyst-ist", "password": "wrong"}
        ).status_code
        for _ in range(4)
    ]
    assert statuses[:3] == [401, 401, 401]
    assert statuses[3] == 429


def test_admin_cannot_approve(env) -> None:
    factory, _, _ = env
    pid = _approved(factory, "run_adv_admin") if False else None
    # Build an undecided proposal then attempt admin approval.
    with factory() as session:
        run = RunRow(
            run_id="run_adv_admin",
            actor_id="analyst-ist",
            status="WAITING_FOR_APPROVAL",
            normalized_request="Transfer",
            state_version=1,
        )
        session.add(run)
        session.flush()
        create_dispatch_for_run(session, run)
        proposal = create_proposal(
            session,
            run_id="run_adv_admin",
            proposer=ANALYST,
            payload=_payload(),
            store_region_resolver=resolver,
            citations=["c1"],
            now=NOW,
        )
        session.commit()
        pid, digest = proposal.proposal_id, proposal.payload_hash
    admin = Principal("admin", "admin", frozenset({"IST", "ANK"}))
    with factory() as session:
        with pytest.raises(ApprovalError) as excinfo:
            decide_proposal(
                session,
                proposal_id=pid,
                approver=admin,
                decision="APPROVED",
                expected_digest=digest,
                store_region_resolver=resolver,
                now=NOW,
            )
        assert excinfo.value.code == "FORBIDDEN_ROLE"
        session.rollback()


def test_executor_rechecks_revoked_approver_scope(env) -> None:
    factory, erp_engine, erp_client = env
    _approved(factory, "run_adv_revoke")
    with factory() as session:
        session.execute(
            delete(UserRegionRow).where(UserRegionRow.user_id == "manager-ist")
        )
        session.commit()
    result = _executor(factory, erp_client).execute_approved("run_adv_revoke")
    assert result.status == "FAILED"
    assert _erp_count(erp_engine) == 0


def test_failure_drill_timeout_then_reclaim_exactly_once(env) -> None:
    factory, erp_engine, erp_client = env
    _approved(factory, "run_adv_drill")
    flaky = _executor(factory, erp_client, timeout=True)
    first = flaky.execute_approved("run_adv_drill")
    assert first.status == "RECONCILING"
    assert _erp_count(erp_engine) == 1

    # A second executor (reclaimed worker) resumes from RECONCILING state.
    healthy = _executor(factory, erp_client)
    second = healthy.execute_approved("run_adv_drill")
    assert second.status == "VERIFIED"
    assert _erp_count(erp_engine) == 1


def test_failure_drill_lost_publish_reconciled_then_executed(env) -> None:
    factory, _, erp_client = env
    client = _api(factory, publish_dispatch=False)
    token = _token(client, "analyst-ist")
    created = client.post(
        "/runs",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "request_text": "Inventory risk for SKU-1042 at IST-001",
            "client_idempotency_key": "drill-key-1",
        },
    )
    run_id = created.json()["run_id"]

    published: list[tuple[str, int]] = []
    with factory() as session:
        count = reconcile_dispatches(
            session, lambda r, g: published.append((r, g)) or True, now=NOW
        )
    assert count == 1 and published == [(run_id, 1)]
