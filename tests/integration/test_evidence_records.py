"""Stored evidence resolves finding references and matches its schema (#68)."""

import json
import os
from datetime import timedelta
from pathlib import Path

import httpx
import pytest
import test_approvals as approvals
import test_durable_dispatch as dispatch
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from jsonschema import Draft202012Validator, FormatChecker
from retailops.api.app import create_app
from retailops.application.approvals import decide_proposal
from retailops.application.run_worker import run_dispatch_once
from retailops.infrastructure.app_models import (
    DispatchJobRow,
    EvidenceRow,
    ProposalRow,
    RunRow,
    UserRegionRow,
)
from sqlalchemy import create_engine, delete, select, text

pytestmark = pytest.mark.integration

ROOT = Path(__file__).resolve().parents[2]
db = dispatch.db
VALIDATOR = Draft202012Validator(
    json.loads(
        (ROOT / "contracts/schemas/evidence.schema.json").read_text(encoding="utf-8")
    ),
    format_checker=FormatChecker(),
)


def _client(db) -> TestClient:
    return TestClient(
        create_app(dispatch._settings(), session_factory=db, publish_dispatch=False)
    )


def _run(db, graph_factory, *, request: str | None = None) -> str:
    with db() as session:
        run_id = dispatch._make_run(session)
        if request:
            session.get(RunRow, run_id).normalized_request = request
            session.commit()
    _work(db, run_id, graph_factory)
    return run_id


def _work(db, run_id: str, graph_factory, now=dispatch.NOW) -> None:
    with db() as session:
        job_id = session.scalars(
            select(DispatchJobRow.job_id)
            .where(DispatchJobRow.run_id == run_id)
            .order_by(DispatchJobRow.generation.desc())
        ).first()
    run_dispatch_once(
        db,
        job_id=job_id,
        worker_id="w",
        graph_factory=graph_factory,
        now=now,
        store_region_resolver=approvals.resolver,
    )


def _read(client: TestClient, run_id: str, headers) -> tuple[list, dict]:
    findings = client.get(f"/runs/{run_id}", headers=headers).json()["findings"]
    items = client.get(f"/runs/{run_id}/evidence", headers=headers).json()["items"]
    for item in items:
        VALIDATOR.validate(item)
        assert item["run_id"] == run_id
    return findings, {item["evidence_id"]: item for item in items}


def _assert_stored_references_resolve(db, run_id: str) -> None:
    with db() as session:
        rows = session.scalars(
            select(EvidenceRow).where(EvidenceRow.run_id == run_id)
        ).all()
    ids = {row.evidence_id for row in rows}
    references = [i for row in rows for i in row.payload.get("evidence_ids", [])]
    assert references
    assert set(references) <= ids


def test_finding_references_resolve_to_the_tool_results(db) -> None:
    run_id = _run(db, dispatch._graph_factory)
    _assert_stored_references_resolve(db, run_id)
    client = _client(db)
    findings, evidence = _read(client, run_id, dispatch._login(client, "analyst-ist"))

    [finding] = findings
    stock, sales = (evidence[i] for i in finding["evidence_ids"])
    assert stock["source_type"] == "tool"
    assert stock["source_id"] == "get_store_inventory"
    assert stock["scope"] == ["IST"]
    assert stock["payload"]["result_code"] == "OK"
    [row] = stock["payload"]["result"]["rows"]
    assert row["available_units"] == finding["data"]["available_units"]
    assert sales["source_id"] == "get_sales_metrics"
    assert sales["payload"]["result"]["stores"][0]["total_units"] == 28


def test_approved_transfer_keeps_the_evidence_of_both_passes(db) -> None:
    run_id = _run(
        db,
        approvals._graph_factory,
        request="Transfer SKU-1042 from IST-002 to IST-001",
    )
    with db() as session:
        proposal = session.scalars(
            select(ProposalRow).where(ProposalRow.run_id == run_id)
        ).one()
        decide_proposal(
            session,
            proposal_id=proposal.proposal_id,
            approver=approvals.MANAGER,
            decision="APPROVED",
            expected_digest=proposal.payload_hash,
            store_region_resolver=approvals.resolver,
            now=dispatch.NOW,
        )
        session.commit()
    _work(
        db,
        run_id,
        approvals._graph_factory,
        now=dispatch.NOW + timedelta(minutes=1),
    )
    _assert_stored_references_resolve(db, run_id)

    client = _client(db)
    findings, evidence = _read(client, run_id, dispatch._login(client, "analyst-ist"))
    by_type = {f["type"]: f for f in findings}
    [calculation] = by_type["proposal_candidate"]["evidence_ids"]
    assert evidence[calculation]["source_id"] == "calculate_stock_transfer"
    [policy] = by_type["policy_decision"]["evidence_ids"]
    assert evidence[policy]["source_type"] == "rag"
    assert "Limit each request" not in json.dumps(evidence)
    searches = [
        e for e in evidence.values() if e["source_id"] == "search_company_policies"
    ]
    assert len(searches) == 2


def test_failed_tool_call_is_evidence_for_the_missing_answer(db) -> None:
    def no_stock(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/erp/inventory":
            return httpx.Response(
                404, json={"code": "NOT_FOUND", "detail": "raw upstream text"}
            )
        return dispatch.fake_erp_handler(request)

    run_id = _run(db, lambda p: dispatch._graph_factory(p, handler=no_stock))
    client = _client(db)
    findings, evidence = _read(client, run_id, dispatch._login(client, "analyst-ist"))
    [finding] = findings
    assert finding["type"] == "insufficient_evidence"
    [reference] = finding["evidence_ids"]
    assert evidence[reference]["payload"]["result_code"] == "NOT_FOUND"
    assert "raw upstream text" not in json.dumps(evidence)


def test_references_to_unreadable_records_are_left_out(db) -> None:
    run_id = _run(db, dispatch._graph_factory)
    client = _client(db)
    headers = dispatch._login(client, "analyst-ist")
    with db() as session:
        hidden = session.scalars(
            select(EvidenceRow).where(
                EvidenceRow.run_id == run_id,
                EvidenceRow.source_id == "get_sales_metrics",
            )
        ).one()
        hidden.scope = ["ANK", "IST"]
        hidden_id = hidden.evidence_id
        session.commit()
    findings, evidence = _read(client, run_id, headers)
    assert hidden_id not in evidence
    assert len(findings[0]["evidence_ids"]) == 1


def test_records_of_users_without_regions_match_the_schema(db) -> None:
    with db() as session:
        session.execute(
            delete(UserRegionRow).where(UserRegionRow.user_id == "analyst-ist")
        )
        session.commit()
    run_id = _run(db, dispatch._graph_factory)
    client = _client(db)
    findings, _ = _read(client, run_id, dispatch._login(client, "analyst-ist"))
    assert [f["type"] for f in findings] == ["insufficient_evidence"]


def test_migration_converts_records_written_by_v0_1_1() -> None:
    url = os.environ["TEST_DATABASE_URL"].replace(
        "postgresql://", "postgresql+psycopg://", 1
    )
    name = "evidence_migration_test"
    admin = create_engine(url, isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(text(f"DROP DATABASE IF EXISTS {name} WITH (FORCE)"))
        conn.execute(text(f"CREATE DATABASE {name}"))
    target = url.rsplit("/", 1)[0] + f"/{name}"
    config = Config(str(ROOT / "alembic.ini"))
    engine = create_engine(target)
    previous = os.environ.get("RETAILOPS_DATABASE_URL")
    os.environ["RETAILOPS_DATABASE_URL"] = target
    try:
        command.upgrade(config, "0009_document_authority")
        with engine.begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO users (user_id, password_hash, role)"
                    " VALUES ('u', 'x', 'admin')"
                )
            )
            conn.execute(
                text(
                    "INSERT INTO runs (run_id, actor_id, status, normalized_request,"
                    " client_idempotency_key, state_version)"
                    " VALUES ('r', 'u', 'COMPLETED', 'q', 'k', 1)"
                )
            )
            conn.execute(
                text(
                    "INSERT INTO evidence_records (evidence_id, run_id, source_type,"
                    " source_id, content_sha256, scope, locator, payload, observed_at)"
                    " VALUES ('ev_old', 'r', 'agent_finding', 'inventory_risk',"
                    " repeat('a', 64), '[]', NULL, '{\"available_units\": 2}', now())"
                )
            )
        command.upgrade(config, "head")
        with engine.connect() as conn:
            row = dict(
                conn.execute(text("SELECT * FROM evidence_records")).mappings().one()
            )
        row["observed_at"] = row["observed_at"].isoformat()
        VALIDATOR.validate(row)
        assert row["payload"] == {"available_units": 2}
        assert row["scope"] == ["*"]
        command.downgrade(config, "0009_document_authority")
        command.upgrade(config, "head")
    finally:
        if previous is None:
            os.environ.pop("RETAILOPS_DATABASE_URL")
        else:
            os.environ["RETAILOPS_DATABASE_URL"] = previous
        engine.dispose()
        with admin.connect() as conn:
            conn.execute(text(f"DROP DATABASE IF EXISTS {name} WITH (FORCE)"))
        admin.dispose()
