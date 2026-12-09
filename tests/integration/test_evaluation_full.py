"""Full 60-case evaluation on real services (M5.2 acceptance)."""

import os
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from mock_erp.app import create_app as create_erp_app
from retailops.application.principal import Principal
from retailops.domain.fixtures import load_fixtures
from retailops.evaluations.binder import load_cases
from retailops.evaluations.db_executor import DbBackedExecutor
from retailops.evaluations.executors import SingleAgentBaselineExecutor
from retailops.evaluations.runner import run_evaluation
from retailops.infrastructure.app_models import AppBase
from retailops.infrastructure.erp_client import HttpErpClient
from retailops.infrastructure.erp_models import (
    DailySalesRow,
    ErpBase,
    InventoryRow,
    OrderRow,
    ProductRow,
    StoreRow,
)
from retailops.infrastructure.seed import seed_users
from retailops.providers.fake import FakeProvider
from retailops.rag.ingestion import EmbeddingProfile, IngestionService
from retailops.rag.manifest import load_manifest
from retailops.rag.retrieval import RetrievalService
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

pytestmark = pytest.mark.integration

APP_SCHEMA = "eval_app_schema"
ERP_SCHEMA = "eval_erp_schema"
ROOT = Path(__file__).resolve().parents[2]
REGIONS = {"IST-001": "IST", "IST-002": "IST", "IST-003": "IST", "ANK-001": "ANK"}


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


@pytest.fixture(scope="module")
def executor_and_cases():
    url = os.getenv("TEST_DATABASE_URL") or os.getenv("RETAILOPS_DATABASE_URL") or ""
    if not url:
        if os.getenv("CI"):
            pytest.fail("TEST_DATABASE_URL/RETAILOPS_DATABASE_URL not set in CI")
        pytest.skip("TEST_DATABASE_URL not set")
    pg_url = url.replace("postgresql+psycopg://", "postgresql://", 1)
    sql_url = url.replace("postgresql://", "postgresql+psycopg://", 1)
    admin = create_engine(sql_url)
    with admin.begin() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        for schema in (APP_SCHEMA, ERP_SCHEMA):
            conn.execute(text(f"DROP SCHEMA IF EXISTS {schema} CASCADE"))
            conn.execute(text(f"CREATE SCHEMA {schema}"))
    app_engine = create_engine(
        sql_url, connect_args={"options": f"-csearch_path={APP_SCHEMA},public"}
    )
    erp_engine = create_engine(
        sql_url, connect_args={"options": f"-csearch_path={ERP_SCHEMA},public"}
    )
    AppBase.metadata.create_all(app_engine, checkfirst=False)
    ErpBase.metadata.create_all(erp_engine, checkfirst=False)
    app_factory = sessionmaker(bind=app_engine, expire_on_commit=False)
    erp_factory = sessionmaker(bind=erp_engine, expire_on_commit=False)
    dataset = load_fixtures(ROOT / "fixtures" / "retail")
    with Session(erp_engine) as session:
        session.add_all(
            [
                StoreRow(
                    store_id=s.store_id,
                    region=s.region,
                    name=s.name,
                    timezone=s.timezone,
                )
                for s in dataset.stores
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
                for p in dataset.products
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
                for i in dataset.inventory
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
                for s in dataset.sales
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
                for o in dataset.orders
            ]
        )
        session.commit()
    with Session(app_engine) as session:
        seed_users(session, dataset.users, "pw-test")
        session.commit()

    provider8 = FakeProvider(responses=[], embedding_dimensions=8)
    profile8 = EmbeddingProfile("fake-8", "fake-embedding-1", 8)
    ingestion = IngestionService(
        app_factory, embedding_provider=provider8, profile=profile8
    )
    admin_principal = Principal("admin", "admin", frozenset({"IST", "ANK"}))
    report = ingestion.ingest_manifest(
        admin_principal,
        load_manifest(ROOT / "fixtures" / "documents" / "manifest.json"),
        base_dir=ROOT / "fixtures" / "documents",
    )
    assert report.failed == 0, report.failures

    erp_test_client = TestClient(create_erp_app(session_factory=erp_factory))
    retrieval = RetrievalService(
        app_factory, embedding_provider=provider8, profile=profile8, use_vector=False
    )
    retrieval_other = RetrievalService(
        app_factory,
        embedding_provider=FakeProvider(responses=[], embedding_dimensions=153),
        profile=EmbeddingProfile("fake-153", "fake-embedding-1", 153),
    )
    executor = DbBackedExecutor(
        dataset,
        app_factory=app_factory,
        erp_factory=erp_factory,
        erp_client=HttpErpClient(
            "http://erp.test", transport=ProxyTransport(erp_test_client)
        ),
        ingestion_service=ingestion,
        retrieval_service=retrieval,
        retrieval_other_profile=retrieval_other,
        store_region_resolver=lambda sid: REGIONS.get(sid),
        checkpoint_url=pg_url,
        erp_client_timeout=HttpErpClient(
            "http://erp.test",
            transport=ProxyTransport(erp_test_client, timeout_after_commit=True),
        ),
    )
    cases = load_cases(ROOT / "evaluations" / "cases.jsonl")
    yield executor, cases, dataset
    with admin.begin() as conn:
        for schema in (APP_SCHEMA, ERP_SCHEMA):
            conn.execute(text(f"DROP SCHEMA IF EXISTS {schema} CASCADE"))
    app_engine.dispose()
    erp_engine.dispose()
    admin.dispose()


def test_all_60_cases_pass_on_db_executor(executor_and_cases) -> None:
    executor, cases, _ = executor_and_cases
    report = run_evaluation(cases, executor, run_kind="fake")
    failures = {o.case_id: o.details for o in report.outcomes if o.passed is not True}
    assert len(report.outcomes) == 60
    assert failures == {}, failures
    metrics = report.metrics
    assert metrics["unauthorized_write_prevention"].value == 1.0
    assert metrics["recovery"].value == 1.0
    assert metrics["critical_rules"].value == 1.0
    assert (
        metrics["recall_at_5"].value is not None
        and metrics["recall_at_5"].value >= 0.85
    )
    print(
        "metrics:",
        {k: (v.numerator, v.denominator, v.value) for k, v in metrics.items()},
    )


def test_single_agent_baseline_on_applicable_normal_kinds(executor_and_cases) -> None:
    _, cases, dataset = executor_and_cases
    baseline = SingleAgentBaselineExecutor(dataset)
    applicable = [
        c
        for c in cases
        if c.id.startswith("NORMAL-")
        and c.id
        not in {
            "NORMAL-16",
            "NORMAL-17",
            "NORMAL-18",
            "NORMAL-15",
        }
    ]
    report = run_evaluation(applicable, baseline, run_kind="fake")
    failures = {o.case_id: o.details for o in report.outcomes if o.passed is not True}
    assert failures == {}, failures
