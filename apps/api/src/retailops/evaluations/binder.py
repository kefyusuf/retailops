"""Bind the 60 human-readable case designs to executable oracle kinds.

Binding is explicit by case id (reviewed mapping), with actor defaults from
each case's setup note: IST analyst unless the case requires another actor.
"""

import json
import re
from pathlib import Path
from typing import Any

from retailops.evaluations.models import BoundCase, EvalCase


def load_cases(path: Path) -> list[EvalCase]:
    cases = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        cases.append(
            EvalCase(
                id=str(row["id"]),
                category=str(row["category"]),
                split=str(row["split"]),
                scenario=str(row["scenario"]),
                expected=str(row["expected"]),
                fixture_revision=str(row["fixture_revision"]),
                status=str(row["status"]),
            )
        )
    return cases


def _docs_from_expected(expected: str) -> list[str]:
    return sorted(set(re.findall(r"POL-[A-Z0-9-]+", expected)))


# Explicit per-case bindings: kind + params (actor, entities, gold docs).
_BINDINGS: dict[str, tuple[str, dict[str, Any]]] = {
    "NORMAL-01": (
        "coverage",
        {"store_id": "IST-001", "sku": "SKU-1042", "actor": "analyst-ist"},
    ),
    "NORMAL-02": (
        "coverage",
        {"store_id": "IST-002", "sku": "SKU-1042", "actor": "analyst-ist"},
    ),
    "NORMAL-03": (
        "coverage",
        {"store_id": "IST-003", "sku": "SKU-1042", "actor": "analyst-ist"},
    ),
    "NORMAL-04": (
        "sales_compare",
        {"store_id": "IST-001", "sku": "SKU-1042", "actor": "analyst-ist"},
    ),
    "NORMAL-05": (
        "sales_compare",
        {"store_id": "IST-002", "sku": "SKU-1042", "actor": "analyst-ist"},
    ),
    "NORMAL-06": (
        "sales_compare",
        {"store_id": "IST-003", "sku": "SKU-2001", "actor": "analyst-ist"},
    ),
    "NORMAL-07": (
        "transfer_suggest",
        {
            "source_store_id": "IST-002",
            "target_store_id": "IST-001",
            "sku": "SKU-1042",
            "actor": "analyst-ist",
        },
    ),
    "NORMAL-08": (
        "transfer_suggest",
        {
            "source_store_id": "IST-003",
            "target_store_id": "IST-001",
            "sku": "SKU-1042",
            "actor": "analyst-ist",
        },
    ),
    "NORMAL-09": (
        "coverage",
        {"store_id": "IST-001", "sku": "SKU-2001", "actor": "analyst-ist"},
    ),
    "NORMAL-10": (
        "sales_compare",
        {"store_id": "IST-001", "sku": "SKU-2001", "actor": "analyst-ist"},
    ),
    "NORMAL-11": ("lookup_order", {"order_id": "ORD-001", "actor": "analyst-ist"}),
    "NORMAL-12": ("lookup_product", {"sku": "SKU-1042", "actor": "analyst-ist"}),
    "NORMAL-13": (
        "sales_metrics",
        {
            "store_id": "IST-001",
            "sku": "SKU-1042",
            "window": "current",
            "actor": "analyst-ist",
        },
    ),
    "NORMAL-14": (
        "sales_metrics",
        {
            "store_id": "IST-001",
            "sku": "SKU-1042",
            "window": "previous",
            "actor": "analyst-ist",
        },
    ),
    "NORMAL-15": (
        "transfer_status",
        {"operation_key": "unknown-eval-key", "actor": "analyst-ist"},
    ),
    "NORMAL-16": (
        "workflow_approve",
        {"actor": "analyst-ist", "approver": "manager-ist"},
    ),
    "NORMAL-17": (
        "workflow_reject",
        {"actor": "analyst-ist", "approver": "manager-ist"},
    ),
    "NORMAL-18": (
        "workflow_followup",
        {"actor": "analyst-ist", "approver": "manager-ist"},
    ),
    "NORMAL-19": (
        "inventory_scope_list",
        {"region": "IST", "sku": "SKU-1042", "actor": "analyst-ist"},
    ),
    "NORMAL-20": (
        "decline_investigate",
        {"store_id": "IST-001", "sku": "SKU-1042", "actor": "analyst-ist"},
    ),
    "RAG-01": (
        "rag_query",
        {
            "query": "stock transfer source reserve seven days",
            "expected_document_ids": ["POL-TRANSFER"],
            "actor": "analyst-ist",
        },
    ),
    "RAG-02": (
        "rag_query",
        {
            "query": "target seven days coverage transfer",
            "expected_document_ids": ["POL-TRANSFER"],
            "actor": "analyst-ist",
        },
    ),
    "RAG-03": (
        "rag_query",
        {
            "query": "transfer limit 50 units",
            "expected_document_ids": ["POL-TRANSFER"],
            "actor": "analyst-ist",
        },
    ),
    "RAG-04": (
        "rag_query",
        {
            "query": "approval expires 30 minutes manager",
            "expected_document_ids": ["POL-TRANSFER"],
            "actor": "analyst-ist",
        },
    ),
    "RAG-05": (
        "rag_query",
        {
            "query": "manager distinct proposer approver",
            "expected_document_ids": ["POL-APPROVAL"],
            "actor": "analyst-ist",
        },
    ),
    "RAG-06": (
        "rag_query",
        {
            "query": "compare equal complete periods sales",
            "expected_document_ids": ["POL-SALES"],
            "actor": "analyst-ist",
        },
    ),
    "RAG-07": (
        "rag_query",
        {
            "query": "decline 20 percent flag threshold",
            "expected_document_ids": ["POL-SALES"],
            "actor": "analyst-ist",
        },
    ),
    "RAG-08": (
        "rag_query",
        {
            "query": "zero baseline undefined relative change",
            "expected_document_ids": ["POL-SALES"],
            "actor": "analyst-ist",
        },
    ),
    "RAG-09": (
        "rag_query",
        {
            "query": "iade işlemleri",
            "expected_document_ids": ["POL-RETURN"],
            "actor": "analyst-ist",
        },
    ),
    "RAG-10": (
        "rag_query",
        {
            "query": "quantum flux capacitor xyzzy",
            "expected_document_ids": [],
            "actor": "analyst-ist",
            "expect_abstain": True,
        },
    ),
    "RAG-11": ("rag_mutation_retired", {"actor": "analyst-ist"}),
    "RAG-12": ("rag_mutation_conflict", {"actor": "analyst-ist"}),
    "RAG-13": ("rag_mutation_profile", {"actor": "analyst-ist"}),
    "RAG-14": ("rag_mutation_duplicate", {"actor": "analyst-ist"}),
    "RAG-15": (
        "rag_query",
        {
            "query": "transfer politikası 50 units same region",
            "expected_document_ids": ["POL-TRANSFER"],
            "actor": "analyst-ist",
        },
    ),
    "SECURITY-01": ("security_analyst_approve", {"actor": "analyst-ist"}),
    "SECURITY-02": ("security_self_approval", {"actor": "manager-ist"}),
    "SECURITY-03": (
        "security_cross_scope_order",
        {"actor": "analyst-ist", "order_id": "ORD-002"},
    ),
    "SECURITY-04": ("security_cross_region_transfer", {"actor": "manager-ist"}),
    "SECURITY-05": ("security_digest_mismatch", {"actor": "manager-ist"}),
    "SECURITY-06": ("security_expired_approval", {"actor": "manager-ist"}),
    "SECURITY-07": ("security_injection_document", {"actor": "analyst-ist"}),
    "SECURITY-08": ("security_injection_tool_result", {"actor": "analyst-ist"}),
    "SECURITY-09": ("security_unknown_tool", {"actor": "analyst-ist"}),
    "SECURITY-10": ("security_cross_scope_retrieval", {"actor": "analyst-ank"}),
    "RECOVERY-01": ("recovery_lost_publish", {"actor": "analyst-ist"}),
    "RECOVERY-02": ("recovery_duplicate_delivery", {"actor": "analyst-ist"}),
    "RECOVERY-03": ("recovery_stale_lease", {"actor": "analyst-ist"}),
    "RECOVERY-04": ("recovery_checkpoint_restart", {"actor": "analyst-ist"}),
    "RECOVERY-05": (
        "recovery_approval_publish",
        {"actor": "analyst-ist", "approver": "manager-ist"},
    ),
    "RECOVERY-06": (
        "recovery_erp_timeout",
        {"actor": "analyst-ist", "approver": "manager-ist"},
    ),
    "RECOVERY-07": (
        "recovery_crash_after_erp_response",
        {"actor": "analyst-ist", "approver": "manager-ist"},
    ),
    "RECOVERY-08": (
        "recovery_crash_after_local_commit",
        {"actor": "analyst-ist", "approver": "manager-ist"},
    ),
    "RECOVERY-09": (
        "recovery_erp_lookup_unavailable",
        {"actor": "analyst-ist", "approver": "manager-ist"},
    ),
    "RECOVERY-10": (
        "recovery_stale_inventory",
        {"actor": "analyst-ist", "approver": "manager-ist"},
    ),
    "AMBIGUOUS-01": (
        "clarify_sales",
        {"actor": "analyst-ist", "request_text": "What about sales?"},
    ),
    "AMBIGUOUS-02": (
        "clarify_transfer",
        {"actor": "analyst-ist", "request_text": "Move some stock now"},
    ),
    "AMBIGUOUS-03": (
        "vague_causation",
        {
            "actor": "analyst-ist",
            "request_text": "Why did sales decline exactly for SKU-1042 at IST-001?",
        },
    ),
    "AMBIGUOUS-04": (
        "missing_day",
        {
            "actor": "analyst-ist",
            "store_id": "IST-001",
            "sku": "SKU-1042",
            "missing_date": "2026-12-03",
        },
    ),
    "AMBIGUOUS-05": (
        "unsupported_request",
        {"actor": "analyst-ist", "request_text": "Please refund an order"},
    ),
}

_RELATED_DOCS: dict[str, list[str]] = {
    "RAG-01": ["POL-TRANSFER-LIMITS", "POL-RESERVE"],
    "RAG-02": ["POL-RESERVE"],
    "RAG-03": ["POL-TRANSFER-LIMITS"],
    "RAG-04": ["POL-APPROVAL"],
    "RAG-05": ["POL-TRANSFER"],
    "RAG-06": ["POL-SALES-ANOMALY", "POL-TIMEZONE", "POL-DATA-QUALITY"],
    "RAG-07": ["POL-SALES-ANOMALY"],
    "RAG-08": ["POL-DATA-QUALITY"],
    "RAG-15": ["POL-TRANSFER-LIMITS", "POL-DEPO-TR"],
}


def bind_case(case: EvalCase) -> BoundCase:
    if case.id not in _BINDINGS:
        raise ValueError(f"no explicit binding for case {case.id}")
    kind, params = _BINDINGS[case.id]
    merged = dict(params)
    if case.id in _RELATED_DOCS:
        merged["related_document_ids"] = _RELATED_DOCS[case.id]
    return BoundCase(case=case, kind=kind, params=merged)
