"""Celery application (broker only; PostgreSQL remains the source of truth).

Task acks are late and prefetch is 1: a killed worker's delivery is redelivered,
and the dispatch lease/fence makes duplicate execution safe.
"""

import os
from typing import Any

from celery import Celery  # type: ignore[import-untyped]

from retailops.application.budget import RunBudget
from retailops.application.dispatch import Publisher
from retailops.application.planning import Planner
from retailops.application.principal import Principal
from retailops.config import Settings


def make_celery_app(broker_url: str) -> Celery:
    celery_app = Celery("retailops", broker=broker_url, backend=None)
    celery_app.conf.update(
        task_acks_late=True,
        worker_prefetch_multiplier=1,
        task_default_queue="retailops-runs",
    )
    return celery_app


def make_publisher(settings: Settings, celery_app: Celery | None = None) -> Publisher:
    celery_instance = celery_app or make_celery_app(settings.redis_url)

    def publish(run_id: str, generation: int) -> bool:
        try:
            from retailops.infrastructure.telemetry import inject_trace_context

            carrier: dict[str, str] = {}
            inject_trace_context(carrier)
            celery_instance.send_task(
                "retailops.execute_run",
                args=[run_id, generation],
                headers=carrier or None,
            )
        except Exception:
            return False
        return True

    return publish


celery_app = make_celery_app(
    os.getenv("RETAILOPS_REDIS_URL", "redis://127.0.0.1:6379/0")
)
app = celery_app

try:
    from retailops.infrastructure.telemetry import setup_global_tracing

    setup_global_tracing(
        endpoint=os.getenv("RETAILOPS_OTEL_EXPORTER_ENDPOINT") or None,
        console=os.getenv("RETAILOPS_OTEL_CONSOLE_EXPORTER", "").lower() == "true",
    )
except Exception:
    pass  # telemetry must never break the worker


_SHARED_SAVER: Any = None
_SHARED_SAVER_CM: Any = None


def _setup_saver_once(saver: Any, conninfo: str) -> None:
    """Run saver DDL once across all forked worker children.

    `setup()` builds indexes CONCURRENTLY; concurrent children deadlock each
    other on it (observed in practice). An advisory lock serializes setup and
    the existence check lets every later child skip it entirely.
    """
    import psycopg

    with psycopg.connect(conninfo, connect_timeout=10) as conn:
        conn.execute("SELECT pg_advisory_lock(hashtext('retailops-checkpoint-setup'))")
        try:
            expected = len(type(saver).MIGRATIONS) - 1
            try:
                row = conn.execute(
                    "SELECT max(v) FROM checkpoint_migrations"
                ).fetchone()
                complete = row is not None and row[0] is not None and row[0] >= expected
            except Exception:
                complete = False
                conn.rollback()
            if not complete:
                # Schema is migration-owned (0008); a partial schema here means
                # migrations were not applied — fail fast instead of running
                # DDL (concurrent index builds) inside request execution.
                raise RuntimeError(
                    "checkpoint schema incomplete: run `alembic upgrade head` "
                    "before starting the worker"
                )
        finally:
            conn.execute(
                "SELECT pg_advisory_unlock(hashtext('retailops-checkpoint-setup'))"
            )
            conn.commit()


def _shared_saver(settings: Settings) -> Any:
    """Process-shared PostgresSaver (entered + set up once per worker child)."""
    global _SHARED_SAVER, _SHARED_SAVER_CM
    if _SHARED_SAVER is None:
        from langgraph.checkpoint.postgres import PostgresSaver

        assert settings.database_url is not None
        url = settings.database_url.get_secret_value().replace(
            "postgresql+psycopg://", "postgresql://", 1
        )
        _SHARED_SAVER_CM = PostgresSaver.from_conn_string(url)
        _SHARED_SAVER = _SHARED_SAVER_CM.__enter__()
        _setup_saver_once(_SHARED_SAVER, url)
        _SHARED_SAVER._retailops_setup_done = True
    return _SHARED_SAVER


def _build_graph_for_principal(
    settings: Settings, principal: Principal, session_factory: Any = None
) -> Any:
    from retailops.agents.graph import build_graph
    from retailops.infrastructure.erp_client import (
        HttpErpClient,
    )
    from retailops.providers.factory import get_embedding_provider, get_provider
    from retailops.rag.ingestion import default_profile
    from retailops.rag.retrieval import RetrievalService
    from retailops.tools.gateway import ToolGateway

    del principal  # graph tools authorize via ExecutionContext built per call
    erp = HttpErpClient(settings.mock_erp_url)
    provider = get_provider(settings)
    retriever = None
    if session_factory is not None:
        retrieval_service = RetrievalService(
            session_factory,
            embedding_provider=get_embedding_provider(settings),
            profile=default_profile(settings),
        )

        def retriever(p: Any, q: Any, k: Any) -> Any:
            return retrieval_service.search(p, q, top_k=k)

    gateway = ToolGateway(erp_client=erp, policy_retriever=retriever)
    planner = Planner(provider=provider, budget=RunBudget())
    if session_factory is not None and settings.database_url is not None:
        from retailops.agents.graph import CheckpointedGraph

        return CheckpointedGraph.from_saver(
            _shared_saver(settings),
            lambda saver: build_graph(
                gateway=gateway, erp_client=erp, planner=planner, checkpointer=saver
            ),
        )
    return build_graph(gateway=gateway, erp_client=erp, planner=planner)


_TASK_METER: Any = None


def _task_meter(settings: Settings) -> Any:
    global _TASK_METER
    if _TASK_METER is None:
        from retailops.infrastructure.telemetry import make_meter_provider

        _TASK_METER = make_meter_provider(
            endpoint=settings.otel_exporter_endpoint or None,
            console=settings.otel_console_exporter,
        ).get_meter("retailops")
    return _TASK_METER


def _run_with_context(span: Any, fn: Any) -> Any:
    from opentelemetry import trace as _trace

    with _trace.use_span(span, end_on_exit=False):
        return fn()


@celery_app.task(name="retailops.execute_run", bind=True)  # type: ignore[untyped-decorator]
def execute_run_task(self: Any, run_id: str, generation: int) -> dict[str, Any]:
    """Execute one dispatch generation; safe to deliver more than once."""
    from sqlalchemy import create_engine, select
    from sqlalchemy.orm import sessionmaker

    from retailops.application.executor import ExecutorService
    from retailops.application.run_worker import run_dispatch_once
    from retailops.infrastructure.app_models import DispatchJobRow
    from retailops.infrastructure.erp_client import (
        HttpErpClient,
        make_store_region_resolver,
    )

    settings = Settings()
    if settings.database_url is None:
        raise RuntimeError("RETAILOPS_DATABASE_URL is not set")
    url = settings.database_url.get_secret_value().replace(
        "postgresql://", "postgresql+psycopg://", 1
    )
    factory = sessionmaker(
        bind=create_engine(url, pool_pre_ping=True), expire_on_commit=False
    )
    with factory() as session:
        job = session.scalars(
            select(DispatchJobRow).where(
                DispatchJobRow.run_id == run_id,
                DispatchJobRow.generation == generation,
            )
        ).first()
        if job is None:
            return {"status": "LEASE_UNAVAILABLE", "run_id": run_id}
        job_id = job.job_id

    import time as _time

    from opentelemetry import trace as _trace

    from retailops.infrastructure.telemetry import (
        extract_trace_context,
        record_run_metrics,
    )

    _started = _time.perf_counter()
    _headers = getattr(getattr(self, "request", None), "headers", None) or {}
    _ctx = extract_trace_context(dict(_headers)) if _headers else None
    _parent_span = _trace.get_current_span(_ctx) if _ctx else None

    def _execute() -> Any:
        return run_dispatch_once(
            factory,
            job_id=job_id,
            worker_id=f"celery-{os.getpid()}",
            graph_factory=lambda principal: _build_graph_for_principal(
                settings, principal, factory
            ),
            store_region_resolver=make_store_region_resolver(settings.mock_erp_url),
            executor=ExecutorService(
                factory,
                erp_client=HttpErpClient(settings.mock_erp_url),
                store_region_resolver=make_store_region_resolver(settings.mock_erp_url),
            ),
        )

    result = (
        _execute()
        if _parent_span is None
        else _run_with_context(_parent_span, _execute)
    )
    try:
        record_run_metrics(
            _task_meter(settings),
            status=result.status,
            duration_ms=int((_time.perf_counter() - _started) * 1000),
            tool_calls=0,
            total_tokens=0,
        )
    except Exception:
        pass  # metrics must never fail execution
    return {"status": result.status, "run_id": result.run_id, "outcome": result.outcome}
