"""Policy gate + approval flow on real PostgreSQL (M4.1 RED)."""

import os
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from retailops.agents.graph import build_graph
from retailops.api.app import create_app
from retailops.application.approvals import (
    ApprovalError,
    ProposalPayload,
    create_proposal,
    decide_proposal,
    expire_proposals,
)
from retailops.application.budget import RunBudget
from retailops.application.dispatch import create_dispatch_for_run
from retailops.application.planning import Planner
from retailops.application.principal import Principal
from retailops.application.run_worker import run_dispatch_once
from retailops.config import Settings
from retailops.domain.fixtures import load_fixtures
from retailops.infrastructure.app_models import (
    AppBase,
    DispatchJobRow,
    ProposalRow,
    RunRow,
)
from retailops.infrastructure.erp_client import HttpErpClient
from retailops.infrastructure.seed import seed_users
from retailops.providers.fake import FakeProvider
from retailops.tools.gateway import ToolGateway
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import Session, sessionmaker

pytestmark = pytest.mark.integration

SCHEMA = "approvals_test_schema"
ROOT = Path(__file__).resolve().parents[2]
NOW = datetime(2026, 12, 9, 12, 0, tzinfo=UTC)
PASSWORD = "test-only-password-not-a-secret"
REGIONS = {"IST-001": "IST", "IST-002": "IST", "IST-003": "IST", "ANK-001": "ANK"}
STOCK = {"IST-001": 2, "IST-002": 100, "IST-003": 5, "ANK-001": 80}

ANALYST = Principal("analyst-ist", "analyst", frozenset({"IST"}))
MANAGER = Principal("manager-ist", "manager", frozenset({"IST"}))
MANAGER2 = Principal("manager-ist-2", "manager", frozenset({"IST"}))
ANK_MANAGER = Principal("manager-ank", "manager", frozenset({"ANK"}))


def resolver(store_id: str) -> str | None:
    return REGIONS.get(store_id)


def payload(**over) -> ProposalPayload:
    data = {
        "schema_version": 1,
        "sku": "SKU-1042",
        "source_store_id": "IST-002",
        "target_store_id": "IST-001",
        "quantity": 26,
        "source_inventory_version": 3,
        "target_inventory_version": 7,
        "policy_version": "rules-v1",
    }
    data.update(over)
    return ProposalPayload(**data)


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
        conn.execute(text(f"DROP SCHEMA IF EXISTS {SCHEMA} CASCADE"))
        conn.execute(text(f"CREATE SCHEMA {SCHEMA}"))
    scoped = create_engine(
        url, connect_args={"options": f"-csearch_path={SCHEMA},public"}
    )
    AppBase.metadata.create_all(scoped, checkfirst=False)
    factory = sessionmaker(bind=scoped, expire_on_commit=False)
    with Session(scoped) as session:
        seed_users(session, load_fixtures(ROOT / "fixtures" / "retail").users, PASSWORD)
        session.commit()
    yield factory
    with admin.begin() as conn:
        conn.execute(text(f"DROP SCHEMA IF EXISTS {SCHEMA} CASCADE"))
    scoped.dispose()
    admin.dispose()


def _run_with_proposal(
    factory,
    proposer: Principal = ANALYST,
    run_id: str = "run_appr_1",
    now: datetime = NOW,
):
    with factory() as session:
        run = RunRow(
            run_id=run_id,
            actor_id=proposer.user_id,
            status="WAITING_FOR_APPROVAL",
            normalized_request="Transfer SKU-1042 from IST-002 to IST-001",
            state_version=1,
        )
        session.add(run)
        session.flush()
        create_dispatch_for_run(session, run)
        proposal = create_proposal(
            session,
            run_id=run_id,
            proposer=proposer,
            payload=payload(),
            store_region_resolver=resolver,
            citations=["chunk-1"],
            now=now,
        )
        session.commit()
        return proposal.proposal_id, proposal.payload_hash


def test_create_proposal_digest_expiry_and_scope(env) -> None:
    proposal_id, digest = _run_with_proposal(env)
    assert len(digest) == 64
    with env() as session:
        row = session.get(ProposalRow, proposal_id)
        assert row is not None and row.status == "PENDING"
        assert row.expires_at == NOW + timedelta(minutes=30)
        assert row.payload["quantity"] == 26

    # Out-of-scope proposer cannot create for ANK store.
    ank_analyst = Principal("analyst-ank", "analyst", frozenset({"ANK"}))
    with env() as session:
        with pytest.raises(ApprovalError) as excinfo:
            create_proposal(
                session,
                run_id="run_appr_1",
                proposer=ank_analyst,
                payload=payload(),
                store_region_resolver=resolver,
                citations=["chunk-1"],
                now=NOW,
            )
        assert excinfo.value.code == "FORBIDDEN_SCOPE"
        session.rollback()


def test_self_approval_denied(env) -> None:
    proposal_id, digest = _run_with_proposal(env, proposer=MANAGER)
    with env() as session:
        with pytest.raises(ApprovalError) as excinfo:
            decide_proposal(
                session,
                proposal_id=proposal_id,
                approver=MANAGER,
                decision="APPROVED",
                expected_digest=digest,
                store_region_resolver=resolver,
                now=NOW,
            )
        assert excinfo.value.code == "SELF_APPROVAL"


def test_scope_mismatch_manager_denied(env) -> None:
    proposal_id, digest = _run_with_proposal(env)
    with env() as session:
        with pytest.raises(ApprovalError) as excinfo:
            decide_proposal(
                session,
                proposal_id=proposal_id,
                approver=ANK_MANAGER,
                decision="APPROVED",
                expected_digest=digest,
                store_region_resolver=resolver,
                now=NOW,
            )
        assert excinfo.value.code == "FORBIDDEN_SCOPE"
        session.rollback()


def test_changed_digest_rejected(env) -> None:
    proposal_id, _ = _run_with_proposal(env)
    with env() as session:
        with pytest.raises(ApprovalError) as excinfo:
            decide_proposal(
                session,
                proposal_id=proposal_id,
                approver=MANAGER,
                decision="APPROVED",
                expected_digest="b" * 64,
                store_region_resolver=resolver,
                now=NOW,
            )
        assert excinfo.value.code == "DIGEST_MISMATCH"
        session.rollback()


def test_expiry_rejects_and_marks_expired(env) -> None:
    proposal_id, digest = _run_with_proposal(env)
    with env() as session:
        with pytest.raises(ApprovalError) as excinfo:
            decide_proposal(
                session,
                proposal_id=proposal_id,
                approver=MANAGER,
                decision="APPROVED",
                expected_digest=digest,
                store_region_resolver=resolver,
                now=NOW + timedelta(minutes=31),
            )
        assert excinfo.value.code == "PROPOSAL_EXPIRED"
        session.commit()
    with env() as session:
        assert session.get(ProposalRow, proposal_id).status == "EXPIRED"


def test_rejection_is_terminal(env) -> None:
    proposal_id, digest = _run_with_proposal(env)
    with env() as session:
        record = decide_proposal(
            session,
            proposal_id=proposal_id,
            approver=MANAGER,
            decision="REJECTED",
            expected_digest=digest,
            store_region_resolver=resolver,
            now=NOW,
        )
        session.commit()
    assert record.decision == "REJECTED"
    with env() as session:
        assert session.get(ProposalRow, proposal_id).status == "REJECTED"
        assert session.get(RunRow, "run_appr_1").status == "REJECTED"


def test_concurrent_approvals_single_winner(env) -> None:
    proposal_id, digest = _run_with_proposal(env)
    with env() as session:
        first = decide_proposal(
            session,
            proposal_id=proposal_id,
            approver=MANAGER,
            decision="APPROVED",
            expected_digest=digest,
            store_region_resolver=resolver,
            now=NOW,
        )
        session.commit()
    assert first.decision == "APPROVED"
    with env() as session:
        with pytest.raises(ApprovalError) as excinfo:
            decide_proposal(
                session,
                proposal_id=proposal_id,
                approver=MANAGER2,
                decision="REJECTED",
                expected_digest=digest,
                store_region_resolver=resolver,
                now=NOW,
            )
        assert excinfo.value.code == "CONFLICT"
        session.rollback()


def test_approve_creates_resume_dispatch(env) -> None:
    proposal_id, digest = _run_with_proposal(env)
    with env() as session:
        decide_proposal(
            session,
            proposal_id=proposal_id,
            approver=MANAGER,
            decision="APPROVED",
            expected_digest=digest,
            store_region_resolver=resolver,
            now=NOW,
        )
        session.commit()
    with env() as session:
        run = session.get(RunRow, "run_appr_1")
        assert run.status == "PENDING"
        generations = session.scalars(
            select(DispatchJobRow).where(DispatchJobRow.run_id == "run_appr_1")
        ).all()
        assert [g.generation for g in generations] == [1, 2]


def test_expire_sweep(env) -> None:
    _run_with_proposal(env)
    with env() as session:
        count = expire_proposals(session, now=NOW + timedelta(hours=2))
        session.commit()
    assert count == 1


# --- Worker gate flow -------------------------------------------------------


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
        start, end = (
            date.fromisoformat(params["start"]),
            date.fromisoformat(params["end"]),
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
            day += timedelta(days=1)
        return httpx.Response(200, json=rows)
    return httpx.Response(404, json={"code": "NOT_FOUND"})


def _graph_factory(principal: Principal):
    from types import SimpleNamespace

    erp = HttpErpClient(
        "http://erp.test", transport=httpx.MockTransport(fake_erp_handler)
    )

    def retriever(p, q, k):
        return SimpleNamespace(
            abstained=False,
            abstain_reason=None,
            citations=[
                SimpleNamespace(
                    document_id="POL-TRANSFER",
                    policy_key="stock-transfer",
                    revision=1,
                    chunk_id="POL-TRANSFER-r1-c1",
                    heading_path="Policy > Eligibility",
                    anchor="L3-L5",
                    excerpt="Limit each request to 50 units.",
                    content_sha256="a" * 64,
                    score=0.05,
                    rank=1,
                )
            ],
        )

    gateway = ToolGateway(erp_client=erp, policy_retriever=retriever)
    provider = FakeProvider(
        responses=[
            {
                "schema_version": 1,
                "intent": "transfer",
                "route": "transfer_inventory_policy",
                "summary": "t",
            }
        ]
    )
    planner = Planner(provider=provider, budget=RunBudget())
    return build_graph(gateway=gateway, erp_client=erp, planner=planner)


def test_worker_gate_waits_then_approved_resume_completes(env) -> None:
    with env() as session:
        run = RunRow(
            run_id="run_gate_1",
            actor_id="analyst-ist",
            status="PENDING",
            normalized_request="Transfer SKU-1042 from IST-002 to IST-001",
            client_idempotency_key="gate-key-1",
            state_version=1,
        )
        session.add(run)
        session.flush()
        job = create_dispatch_for_run(session, run)
        session.commit()
        job_id = job.job_id

    first = run_dispatch_once(
        env,
        job_id=job_id,
        worker_id="w1",
        graph_factory=_graph_factory,
        now=NOW,
        store_region_resolver=resolver,
    )
    assert first.status == "COMPLETED"  # generation 1 completes into the gate
    with env() as session:
        run = session.get(RunRow, "run_gate_1")
        assert run.status == "WAITING_FOR_APPROVAL"
        proposal = session.scalars(
            select(ProposalRow).where(ProposalRow.run_id == "run_gate_1")
        ).one()
        assert proposal.status == "PENDING"
        assert proposal.payload["quantity"] == 26
        proposal_id, digest = proposal.proposal_id, proposal.payload_hash

    with env() as session:
        decide_proposal(
            session,
            proposal_id=proposal_id,
            approver=MANAGER,
            decision="APPROVED",
            expected_digest=digest,
            store_region_resolver=resolver,
            now=NOW,
        )
        session.commit()
        gen2 = session.scalars(
            select(DispatchJobRow).where(
                DispatchJobRow.run_id == "run_gate_1", DispatchJobRow.generation == 2
            )
        ).one()

    second = run_dispatch_once(
        env,
        job_id=gen2.job_id,
        worker_id="w1",
        graph_factory=_graph_factory,
        now=NOW,
        store_region_resolver=resolver,
    )
    assert second.status == "COMPLETED"
    assert second.outcome == "approved"
    with env() as session:
        run = session.get(RunRow, "run_gate_1")
        assert run.status == "COMPLETED" and run.outcome == "approved"


def test_approvals_api_flow(env) -> None:
    proposal_id, digest = _run_with_proposal(
        env, run_id="run_api_1", now=datetime.now(UTC)
    )
    app = create_app(
        Settings(environment="test", auth_secret="test-auth-secret"),
        session_factory=env,
        publish_dispatch=False,
        store_region_resolver=resolver,
    )
    client = TestClient(app)

    def token(user: str) -> str:
        return client.post(
            "/auth/token", json={"user_id": user, "password": PASSWORD}
        ).json()["access_token"]

    manager_headers = {"Authorization": f"Bearer {token('manager-ist')}"}
    pending = client.get("/approvals?pending=true", headers=manager_headers)
    assert pending.status_code == 200
    assert any(p["proposal_id"] == proposal_id for p in pending.json())

    analyst_headers = {"Authorization": f"Bearer {token('analyst-ist')}"}
    assert (
        client.get("/approvals?pending=true", headers=analyst_headers).status_code
        == 403
    )

    decided = client.post(
        f"/approvals/{proposal_id}/decision",
        headers=manager_headers,
        json={"decision": "APPROVED", "payload_hash": digest},
    )
    assert decided.status_code == 200, decided.text
    assert decided.json()["decision"] == "APPROVED"

    again = client.post(
        f"/approvals/{proposal_id}/decision",
        headers={"Authorization": f"Bearer {token('manager-ist-2')}"},
        json={"decision": "REJECTED", "payload_hash": digest},
    )
    assert again.status_code == 409


def test_approval_shows_the_stock_behind_the_proposal(env) -> None:
    now = datetime.now(UTC)
    with env() as session:
        run = RunRow(
            run_id="run_stock_1",
            actor_id="analyst-ist",
            status="PENDING",
            normalized_request="Transfer SKU-1042 from IST-002 to IST-001",
            state_version=1,
        )
        session.add(run)
        session.flush()
        job_id = create_dispatch_for_run(session, run).job_id
        session.commit()
    run_dispatch_once(
        env,
        job_id=job_id,
        worker_id="w1",
        graph_factory=_graph_factory,
        now=now,
        store_region_resolver=resolver,
    )
    # A proposal without stored findings, as in runs of older releases.
    old_id, _ = _run_with_proposal(env, run_id="run_stock_old", now=now)
    client = TestClient(
        create_app(
            Settings(environment="test", auth_secret="test-auth-secret"),
            session_factory=env,
            publish_dispatch=False,
            store_region_resolver=resolver,
        )
    )

    def get(user: str, path: str):
        token = client.post(
            "/auth/token", json={"user_id": user, "password": PASSWORD}
        ).json()["access_token"]
        return client.get(path, headers={"Authorization": f"Bearer {token}"})

    pending = get("manager-ist", "/approvals?pending=true").json()
    by_run = {p["run_id"]: p for p in pending}
    stock = by_run["run_stock_1"]["stock"]
    assert stock["target"]["units_now"] == 2
    assert stock["target"]["days_after"] == "7"
    assert stock["source"]["units_after"] == 74
    assert stock["sales_until"] == "2026-12-06"
    assert "source_stock" not in by_run["run_stock_1"]["payload"]
    assert by_run["run_stock_old"]["stock"] is None

    path = f"/approvals/{by_run['run_stock_1']['proposal_id']}"
    assert get("manager-ist", path).json()["stock"] == stock
    assert get("manager-ank", path).status_code == 404
    assert get("manager-ank", "/approvals?pending=true").json() == []

    [ref] = get("analyst-ist", "/runs/run_stock_1").json()["proposals"]
    assert ref["expires_at"] == by_run["run_stock_1"]["expires_at"]
