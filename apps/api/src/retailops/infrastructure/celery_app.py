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
            celery_instance.send_task(
                "retailops.execute_run", args=[run_id, generation]
            )
        except Exception:
            return False
        return True

    return publish


celery_app = make_celery_app(
    os.getenv("RETAILOPS_REDIS_URL", "redis://127.0.0.1:6379/0")
)
app = celery_app


def _build_graph_for_principal(
    settings: Settings, principal: Principal, session_factory: Any = None
) -> Any:
    from retailops.agents.graph import build_graph
    from retailops.infrastructure.erp_client import (
        HttpErpClient,
    )
    from retailops.providers.factory import get_provider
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
            embedding_provider=provider,
            profile=default_profile(settings),
        )

        def retriever(p: Any, q: Any, k: Any) -> Any:
            return retrieval_service.search(p, q, top_k=k)

    gateway = ToolGateway(erp_client=erp, policy_retriever=retriever)
    planner = Planner(provider=provider, budget=RunBudget())
    if session_factory is not None and settings.database_url is not None:
        from langgraph.checkpoint.postgres import PostgresSaver

        from retailops.agents.graph import CheckpointedGraph

        psycopg_url = settings.database_url.get_secret_value().replace(
            "postgresql+psycopg://", "postgresql://", 1
        )
        return CheckpointedGraph(
            PostgresSaver.from_conn_string(psycopg_url),
            lambda saver: build_graph(
                gateway=gateway, erp_client=erp, planner=planner, checkpointer=saver
            ),
        )
    return build_graph(gateway=gateway, erp_client=erp, planner=planner)


@celery_app.task(name="retailops.execute_run")  # type: ignore[untyped-decorator]
def execute_run_task(run_id: str, generation: int) -> dict[str, Any]:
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

    result = run_dispatch_once(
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
    return {"status": result.status, "run_id": result.run_id, "outcome": result.outcome}
