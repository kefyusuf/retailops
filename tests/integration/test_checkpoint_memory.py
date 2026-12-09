"""Checkpoint durability + memory lifecycle on real PostgreSQL (M3.3 RED)."""

import os
import uuid
from datetime import UTC, date, timedelta
from pathlib import Path

import httpx
import pytest
from langgraph.checkpoint.postgres import PostgresSaver
from retailops.agents.graph import GRAPH_VERSION, CheckpointedGraph, build_graph
from retailops.application.budget import RunBudget
from retailops.application.coordinator import execute_run
from retailops.application.dispatch import create_dispatch_for_run
from retailops.application.memory import MemoryService
from retailops.application.planning import Planner
from retailops.application.run_worker import run_dispatch_once
from retailops.domain.fixtures import load_fixtures
from retailops.infrastructure.app_models import AppBase, RunRow
from retailops.infrastructure.erp_client import HttpErpClient
from retailops.infrastructure.seed import seed_users
from retailops.providers.fake import FakeProvider
from retailops.tools.gateway import ToolGateway
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

pytestmark = pytest.mark.integration

SCHEMA = "memory_test_schema"
ROOT = Path(__file__).resolve().parents[2]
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


def _db_url() -> str:
    url = os.getenv("TEST_DATABASE_URL") or os.getenv("RETAILOPS_DATABASE_URL") or ""
    return url.replace("postgresql://", "postgresql+psycopg://", 1)


def _psycopg_url() -> str:
    return _db_url().replace("postgresql+psycopg://", "postgresql://", 1)


@pytest.fixture()
def env():
    url = _db_url()
    if not url:
        if os.getenv("CI"):
            pytest.fail("TEST_DATABASE_URL/RETAILOPS_DATABASE_URL not set in CI")
        pytest.skip("TEST_DATABASE_URL not set")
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
        seed_users(
            session, load_fixtures(ROOT / "fixtures" / "retail").users, "pw-test"
        )
        session.commit()
    yield factory, url
    with admin.begin() as conn:
        conn.execute(text(f"DROP SCHEMA IF EXISTS {SCHEMA} CASCADE"))
    scoped.dispose()
    admin.dispose()


def _graph(checkpointer=None, graph_version: str = GRAPH_VERSION):
    erp = HttpErpClient(
        "http://erp.test", transport=httpx.MockTransport(fake_erp_handler)
    )
    gateway = ToolGateway(erp_client=erp)
    provider = FakeProvider(
        responses=[
            {
                "schema_version": 1,
                "intent": "inventory",
                "steps": ["inventory"],
                "summary": "t",
            }
        ]
    )
    planner = Planner(provider=provider, budget=RunBudget())
    return build_graph(
        gateway=gateway,
        erp_client=erp,
        planner=planner,
        checkpointer=checkpointer,
        graph_version=graph_version,
    )


def test_checkpoint_survives_new_graph_instance(env) -> None:
    _, url = env
    run_id = f"run_ckpt_{uuid.uuid4().hex[:8]}"
    config = {"configurable": {"thread_id": run_id}}
    try:
        with PostgresSaver.from_conn_string(_psycopg_url()) as saver:
            saver.setup()
            graph = _graph(checkpointer=saver)
            outcome = execute_run(
                graph,
                request_text="Inventory risk for SKU-1042 at IST-001",
                actor_id="analyst-ist",
                role="analyst",
                regions=frozenset({"IST"}),
                run_id=run_id,
                trace_id=run_id,
            )
            assert outcome.status == "COMPLETED"
            assert outcome.state.get("graph_version") == GRAPH_VERSION

        # Simulated process restart: brand-new saver + graph instance.
        with PostgresSaver.from_conn_string(_psycopg_url()) as saver2:
            graph2 = _graph(checkpointer=saver2)
            state = graph2.get_state(config)
            assert state is not None and state.values
            assert state.values.get("intent") == "inventory"
            assert state.values.get("findings")
            assert state.values.get("graph_version") == GRAPH_VERSION
    finally:
        admin = create_engine(url)
        with admin.begin() as conn:
            for table in ("checkpoints", "checkpoint_writes", "checkpoint_blobs"):
                try:
                    conn.execute(
                        text(f"DELETE FROM {table} WHERE thread_id = :t"), {"t": run_id}
                    )
                except Exception:
                    conn.rollback()
        admin.dispose()


def test_incompatible_graph_version_detected(env) -> None:
    from retailops.agents.graph import assert_checkpoint_compatible

    _, url = env
    run_id = f"run_ver_{uuid.uuid4().hex[:8]}"
    config = {"configurable": {"thread_id": run_id}}
    try:
        with PostgresSaver.from_conn_string(_psycopg_url()) as saver:
            saver.setup()
            graph = _graph(checkpointer=saver, graph_version="graph-v999")
            execute_run(
                graph,
                request_text="Inventory risk for SKU-1042 at IST-001",
                actor_id="analyst-ist",
                role="analyst",
                regions=frozenset({"IST"}),
                run_id=run_id,
                trace_id=run_id,
            )
            state = graph.get_state(config)
            assert state.values.get("graph_version") == "graph-v999"
            with pytest.raises(ValueError, match="incompatible"):
                assert_checkpoint_compatible(state.values, GRAPH_VERSION)
            assert_checkpoint_compatible(state.values, "graph-v999")
    finally:
        admin = create_engine(url)
        with admin.begin() as conn:
            for table in ("checkpoints", "checkpoint_writes", "checkpoint_blobs"):
                try:
                    conn.execute(
                        text(f"DELETE FROM {table} WHERE thread_id = :t"), {"t": run_id}
                    )
                except Exception:
                    conn.rollback()
        admin.dispose()


def test_memory_isolation_stale_and_purge(env) -> None:
    factory, _ = env
    from datetime import datetime

    now = datetime(2026, 12, 9, tzinfo=UTC)
    with factory() as session:
        session.add(
            RunRow(
                run_id="run_1",
                actor_id="analyst-ist",
                status="COMPLETED",
                normalized_request="seeded run for memory test",
                state_version=1,
            )
        )
        session.commit()
    memory = MemoryService(factory)

    memory.record_episode(
        "analyst-ist",
        run_id="run_1",
        reference_id="ev_1",
        summary="completed inventory review",
        now=now,
    )
    memory.append_session_summary("analyst-ist", "prefers IST scope", now=now)

    mine = memory.list_episodes("analyst-ist", now=now)
    assert [e.reference_id for e in mine] == ["ev_1"]
    assert memory.list_episodes("analyst-ank", now=now) == []
    assert memory.recall_session_summary("analyst-ist") == "prefers IST scope"
    assert memory.recall_session_summary("analyst-ank") is None

    # Stale recall: after retention expiry the episode is invisible...
    later = now + timedelta(days=91)
    assert memory.list_episodes("analyst-ist", now=later) == []
    # ...and purge removes it physically.
    purged = memory.purge_expired(now=later)
    assert purged["episodes"] == 1
    assert memory.list_episodes("analyst-ist", now=now) == []


def test_worker_with_checkpointer_completes_run(env) -> None:
    factory, url = env
    run_id = f"run_wck_{uuid.uuid4().hex[:8]}"
    with factory() as session:
        run = RunRow(
            run_id=run_id,
            actor_id="analyst-ist",
            status="PENDING",
            normalized_request="Inventory risk for SKU-1042 at IST-001",
            client_idempotency_key=f"key-{run_id}",
            state_version=1,
        )
        session.add(run)
        session.flush()
        job = create_dispatch_for_run(session, run)
        session.commit()
        job_id = job.job_id

    def graph_factory(principal):
        saver_cm = PostgresSaver.from_conn_string(_psycopg_url())
        return CheckpointedGraph(saver_cm, lambda saver: _graph(checkpointer=saver))

    try:
        result = run_dispatch_once(
            factory, job_id=job_id, worker_id="w-ckpt", graph_factory=graph_factory
        )
        assert result.status == "COMPLETED"
        with factory() as session:
            run = session.get(RunRow, run_id)
            assert run is not None and run.status == "COMPLETED"
            assert run.graph_version == GRAPH_VERSION
            episodes = MemoryService(factory).list_episodes("analyst-ist")
            assert any(e.run_id == run_id for e in episodes)
    finally:
        admin = create_engine(url)
        with admin.begin() as conn:
            for table in ("checkpoints", "checkpoint_writes", "checkpoint_blobs"):
                try:
                    conn.execute(
                        text(f"DELETE FROM {table} WHERE thread_id = :t"), {"t": run_id}
                    )
                except Exception:
                    conn.rollback()
        admin.dispose()
