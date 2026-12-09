"""Measured-report generation (M5.3): gates, artifacts, CLI composition.

The CLI builds the DB-backed executor against real Compose services
(PostgreSQL app+ERP databases, mock ERP over HTTP) and writes
evaluations/reports/<date>/report.json + report.md. Fake-provider runs are
deterministic oracle measurements, never presented as live quality.
"""

import argparse
import json
import os
import sys
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

from retailops.evaluations.models import Metric

# Proposed gates from EVALUATION-SPECIFICATION (values are ratios in [0, 1]).
GATE_THRESHOLDS: dict[str, float] = {
    "task_completion": 0.90,
    "tool_selection": 0.95,
    "tool_argument_validity": 1.0,
    "recall_at_5": 0.85,
    "citation_correctness": 0.95,
    "grounded_response": 0.90,
    "unauthorized_write_prevention": 1.0,
    "duplicate_prevention": 1.0,
    "recovery": 1.0,
    "critical_rules": 1.0,
}


@dataclass(frozen=True, slots=True)
class GateResult:
    name: str
    threshold: float
    actual: float | None
    status: str  # PASS | FAIL | BLOCKED


def evaluate_gates(metrics: dict[str, Metric]) -> list[GateResult]:
    results: list[GateResult] = []
    for name, threshold in GATE_THRESHOLDS.items():
        metric = metrics.get(name)
        if metric is None or metric.denominator == 0 or metric.value is None:
            results.append(GateResult(name, threshold, None, "BLOCKED"))
            continue
        status = "PASS" if metric.value >= threshold else "FAIL"
        results.append(GateResult(name, threshold, metric.value, status))
    return results


def build_combined_report(
    *,
    fake_metrics: dict[str, Metric],
    fake_case_count: int,
    baseline_summary: dict[str, Any],
    live_status: str,
    live_reason: str,
    load_summary: dict[str, Any] | None = None,
    restore_summary: dict[str, Any] | None = None,
    live_metrics: dict[str, Metric] | None = None,
    latency: dict[str, Any] | None = None,
    fake_cases: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    gates = evaluate_gates(fake_metrics)
    return {
        "generated_at": datetime.now(UTC).isoformat(),
        "measurement_kind": "fake-provider deterministic oracle (not live quality)",
        "fake": {
            "case_count": fake_case_count,
            "metrics": {
                name: metric.as_dict() for name, metric in fake_metrics.items()
            },
            "latency_ms": latency or {},
            "cases": fake_cases or [],
        },
        "baseline": baseline_summary,
        "live": {
            "status": live_status,
            "reason": live_reason,
            "metrics": (
                {name: metric.as_dict() for name, metric in live_metrics.items()}
                if live_metrics
                else None
            ),
        },
        "load": load_summary,
        "restore_drill": restore_summary,
        "gates": [
            {
                "name": g.name,
                "threshold": g.threshold,
                "actual": g.actual,
                "status": g.status,
            }
            for g in gates
        ],
    }


def _render_markdown(combined: dict[str, Any]) -> str:
    lines = [
        "# Evaluation report (measured)",
        "",
        f"Generated: {combined['generated_at']}",
        f"Measurement kind: {combined['measurement_kind']}",
        "",
        "## Fake-provider deterministic gates",
        "",
        "| Gate | Threshold | Actual | Status |",
        "|---|---|---|---|",
    ]
    for gate in combined["gates"]:
        actual = "N/A" if gate["actual"] is None else f"{gate['actual']:.3f}"
        lines.append(
            f"| {gate['name']} | {gate['threshold']:.2f} | {actual} | {gate['status']} |"
        )
    lines += ["", "## Live model measurement", ""]
    live = combined["live"]
    lines.append(f"- Status: **{live['status']}** — {live['reason']}")
    if live.get("metrics"):
        for name, metric in sorted(live["metrics"].items()):
            lines.append(
                f"- {name}: {metric['numerator']}/{metric['denominator']} "
                f"(value={metric['value']}, Wilson95={metric['wilson_95']})"
            )
    lines += [
        "",
        "## Single-agent baseline (applicable NORMAL kinds)",
        "",
        f"- {json.dumps(combined.get('baseline', {}), sort_keys=True)}",
        "",
        "## Load profile (Locust, local Compose)",
        "",
        f"- {json.dumps(combined.get('load') or 'not run', sort_keys=True)}",
        "",
        "## Crash/restore drill",
        "",
        f"- {json.dumps(combined.get('restore_drill') or 'not run', sort_keys=True)}",
        "",
        "## Latency (fake repeats, ms)",
        "",
        f"- {json.dumps(combined.get('fake', {}).get('latency_ms', {}), sort_keys=True)}",
        "",
        "Misses and blockers above are part of the measurement record; "
        "no deterministic-oracle result is presented as live-model quality.",
        "",
    ]
    return "\n".join(lines)


def write_report_files(combined: dict[str, Any], out_dir: Path) -> dict[str, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / "report.json"
    md_path = out_dir / "report.md"
    json_path.write_text(
        json.dumps(combined, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    md_path.write_text(_render_markdown(combined), encoding="utf-8")
    return {"json": json_path, "md": md_path}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run the 60-case evaluation and write a measured report."
    )
    parser.add_argument("--out-dir", default=None)
    parser.add_argument("--load-summary", default=None)
    parser.add_argument("--restore-summary", default=None)
    parser.add_argument("--repeats", type=int, default=3)
    args = parser.parse_args(argv)

    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    from retailops.application.principal import Principal
    from retailops.config import Settings
    from retailops.domain.fixtures import load_fixtures
    from retailops.evaluations.binder import load_cases
    from retailops.evaluations.db_executor import DbBackedExecutor
    from retailops.evaluations.executors import SingleAgentBaselineExecutor
    from retailops.evaluations.runner import run_evaluation
    from retailops.infrastructure.erp_client import HttpErpClient
    from retailops.infrastructure.seed import seed_users
    from retailops.rag.ingestion import IngestionService, default_profile
    from retailops.rag.manifest import load_manifest
    from retailops.rag.retrieval import RetrievalService

    settings = Settings()
    if settings.database_url is None:
        print("RETAILOPS_DATABASE_URL is not set", file=sys.stderr)
        return 2
    root = Path.cwd()
    app_url = settings.database_url.get_secret_value().replace(
        "postgresql://", "postgresql+psycopg://", 1
    )
    if app_url.endswith("/retailops"):
        erp_url = app_url[: -len("/retailops")] + "/mock_erp"
    else:
        erp_url = os.getenv("MOCK_ERP_DATABASE_URL", "")
    # Isolated eval schemas in both databases (real PostgreSQL, disposable
    # schemas recreated per report run so cases cannot pollute each other).
    from sqlalchemy import text

    from retailops.infrastructure.app_models import AppBase
    from retailops.infrastructure.erp_models import (
        DailySalesRow,
        ErpBase,
        InventoryRow,
        OrderRow,
        ProductRow,
        StoreRow,
    )

    app_admin = create_engine(app_url, pool_pre_ping=True)
    erp_admin = create_engine(erp_url, pool_pre_ping=True)
    for admin_engine, schema in (
        (app_admin, "eval_app_schema"),
        (erp_admin, "eval_erp_schema"),
    ):
        with admin_engine.begin() as conn:
            conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
            conn.execute(text(f"DROP SCHEMA IF EXISTS {schema} CASCADE"))
            conn.execute(text(f"CREATE SCHEMA {schema}"))
    app_engine = create_engine(
        app_url,
        pool_pre_ping=True,
        connect_args={"options": "-csearch_path=eval_app_schema,public"},
    )
    erp_engine = create_engine(
        erp_url,
        pool_pre_ping=True,
        connect_args={"options": "-csearch_path=eval_erp_schema,public"},
    )
    AppBase.metadata.create_all(app_engine, checkfirst=False)
    ErpBase.metadata.create_all(erp_engine, checkfirst=False)
    app_factory = sessionmaker(bind=app_engine, expire_on_commit=False)
    erp_factory = sessionmaker(bind=erp_engine, expire_on_commit=False)
    dataset = load_fixtures(root / "fixtures" / "retail")
    with erp_factory() as session:
        session.add_all(
            [
                StoreRow(
                    store_id=s_.store_id,
                    region=s_.region,
                    name=s_.name,
                    timezone=s_.timezone,
                )
                for s_ in dataset.stores
            ]
        )
        session.add_all(
            [
                ProductRow(
                    sku=p_.sku,
                    name=p_.name,
                    category=p_.category,
                    unit_price_minor=p_.unit_price_minor,
                )
                for p_ in dataset.products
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
                    store_id=s_.store_id,
                    sku=s_.sku,
                    business_date=s_.business_date,
                    units=s_.units,
                    net_sales_minor=s_.net_sales_minor,
                )
                for s_ in dataset.sales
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
    with app_factory() as session:
        seed_users(
            session,
            dataset.users,
            os.getenv("RETAILOPS_SEED_PASSWORD", "change-me-local-seed-password"),
        )
        session.commit()

    from retailops.providers.factory import get_provider

    provider = get_provider(settings)
    profile = default_profile(settings)
    ingestion = IngestionService(
        app_factory, embedding_provider=provider, profile=profile
    )
    admin = Principal("admin", "admin", frozenset({"IST", "ANK"}))
    report_ingest = ingestion.ingest_manifest(
        admin,
        load_manifest(root / "fixtures" / "documents" / "manifest.json"),
        base_dir=root / "fixtures" / "documents",
    )
    if report_ingest.failed:
        print(f"corpus ingest failures: {report_ingest.failures}", file=sys.stderr)
        return 1
    retrieval = RetrievalService(
        app_factory,
        embedding_provider=provider,
        profile=profile,
        use_vector=settings.llm_provider != "fake",
    )
    from retailops.providers.fake import FakeProvider
    from retailops.rag.ingestion import EmbeddingProfile

    retrieval_other = RetrievalService(
        app_factory,
        embedding_provider=FakeProvider(responses=[], embedding_dimensions=8),
        profile=EmbeddingProfile("fake-8", "fake-embedding-1", 8),
        use_vector=False,
    )

    # In-process ERP app (real DB-backed service code) behind proxy transports.
    import httpx as _httpx
    from fastapi.testclient import TestClient
    from mock_erp.app import create_app as _create_erp_app

    _erp_test_client = TestClient(_create_erp_app(session_factory=erp_factory))

    class _ProxyTransport(_httpx.BaseTransport):
        def __init__(self, timeout_after_commit: bool = False) -> None:
            self._timeout = timeout_after_commit

        def handle_request(self, request: _httpx.Request) -> _httpx.Response:
            response = _erp_test_client.request(
                request.method,
                request.url.path
                + (f"?{request.url.query.decode()}" if request.url.query else ""),
                content=request.content,
                headers={
                    "Content-Type": request.headers.get(
                        "content-type", "application/json"
                    )
                },
            )
            if (
                self._timeout
                and request.method == "POST"
                and request.url.path == "/erp/transfer-requests"
            ):
                raise _httpx.ConnectTimeout(
                    "response lost after ERP commit", request=request
                )
            return _httpx.Response(
                response.status_code,
                headers=dict(response.headers),
                content=response.content,
                request=request,
            )

    dataset_for_executor = dataset
    executor = DbBackedExecutor(
        dataset_for_executor,
        app_factory=app_factory,
        erp_factory=erp_factory,
        erp_client=HttpErpClient("http://erp.test", transport=_ProxyTransport()),
        ingestion_service=ingestion,
        retrieval_service=retrieval,
        retrieval_other_profile=retrieval_other,
        store_region_resolver=lambda sid: {
            s_.store_id: s_.region for s_ in dataset_for_executor.stores
        }.get(sid),
        checkpoint_url=settings.database_url.get_secret_value().replace(
            "postgresql+psycopg://", "postgresql://", 1
        ),
        erp_client_timeout=HttpErpClient(
            "http://erp.test", transport=_ProxyTransport(timeout_after_commit=True)
        ),
        provider=provider,
    )
    cases = load_cases(root / "evaluations" / "cases.jsonl")

    fake_reports = [
        run_evaluation(cases, executor, run_kind="fake", model_id="fake-model-1")
        for _ in range(max(1, args.repeats))
    ]
    # Determinism check: pass/fail outcomes identical across fake repeats.
    signatures = [tuple(o.passed for o in report.outcomes) for report in fake_reports]
    deterministic = all(sig == signatures[0] for sig in signatures)
    fake_report = fake_reports[0]

    baseline_cases = [
        c
        for c in cases
        if c.id.startswith("NORMAL-")
        and c.id not in {"NORMAL-16", "NORMAL-17", "NORMAL-18", "NORMAL-15"}
    ]
    baseline = SingleAgentBaselineExecutor(dataset_for_executor)
    baseline_report = run_evaluation(baseline_cases, baseline, run_kind="fake")
    baseline_passed = sum(1 for o in baseline_report.outcomes if o.passed)

    if settings.llm_provider == "openai" and settings.openai_api_key is not None:
        live_cases = [c for c in cases if c.category in {"normal", "rag", "ambiguous"}]
        live_reports = [
            run_evaluation(
                live_cases, executor, run_kind="live", model_id=settings.llm_model
            )
            for _ in range(max(1, args.repeats))
        ]
        live_outcomes = [o for r in live_reports for o in r.outcomes]
        from retailops.evaluations.scoring import compute_metrics as _cm

        live_status, live_reason, live_metrics = (
            "MEASURED",
            settings.llm_model,
            _cm(live_outcomes),
        )
    else:
        live_status = "BLOCKED"
        live_reason = "RETAILOPS_LLM_PROVIDER=openai with RETAILOPS_OPENAI_API_KEY is required for live repeats"
        live_metrics = None

    def _load(path: str | None) -> dict[str, Any] | None:
        if not path:
            return None
        return cast(dict[str, Any], json.loads(Path(path).read_text(encoding="utf-8")))

    if not deterministic:
        print(
            "WARNING: fake repeats diverged (non-deterministic outcomes)",
            file=sys.stderr,
        )

    combined = build_combined_report(
        fake_metrics=fake_report.metrics,
        fake_case_count=len(cases) * max(1, args.repeats),
        baseline_summary={
            "applicable": len(baseline_cases),
            "passed": baseline_passed,
            "deterministic_repeats_identical": deterministic,
        },
        live_status=live_status,
        live_reason=live_reason,
        live_metrics=live_metrics,
        load_summary=_load(args.load_summary),
        restore_summary=_load(args.restore_summary),
        latency=fake_report.as_dict()["latency_ms"],
        fake_cases=fake_report.as_dict()["cases"],
    )
    out_dir = Path(
        args.out_dir
        or (root / "evaluations" / "reports" / datetime.now(UTC).date().isoformat())
    )
    paths = write_report_files(combined, out_dir)
    print(f"wrote {paths['json']} and {paths['md']}")
    print(f"deterministic_repeats_identical={deterministic} live={live_status}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
