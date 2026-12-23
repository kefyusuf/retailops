"""Stored findings are projected through a per-type allowlist (issue #65)."""

from retailops.application.findings import project_finding


def test_inventory_risk_keeps_numbers_and_leaves_references_out_of_data() -> None:
    projected = project_finding(
        {
            "type": "inventory_risk",
            "store_id": "IST-001",
            "sku": "SKU-1042",
            "available_units": 2,
            "coverage_days": "1/2",
            "coverage_status": "ok",
            "evidence_ids": ["ev_tool_call"],
        }
    )
    assert projected == {
        "type": "inventory_risk",
        "store_id": "IST-001",
        "sku": "SKU-1042",
        "available_units": 2,
        "coverage_days": "1/2",
        "coverage_status": "ok",
    }


def test_error_finding_returns_only_the_code() -> None:
    projected = project_finding(
        {
            "type": "error",
            "code": "PLANNER_FAILED",
            "detail": "provider said: SYSTEM PROMPT ... sk-abcdefghijklmnop",
        }
    )
    assert projected == {"type": "error", "code": "PLANNER_FAILED"}


def test_unknown_type_returns_only_the_type() -> None:
    assert project_finding({"type": "new_kind", "raw_prompt": "x"}) == {
        "type": "new_kind"
    }


def test_citations_are_references_without_document_text() -> None:
    projected = project_finding(
        {
            "type": "policy_evidence",
            "citations": [
                {
                    "document_id": "doc-1",
                    "policy_key": "transfer-policy",
                    "revision": 2,
                    "chunk_id": "chunk-1",
                    "heading_path": "Transfers > Limits",
                    "anchor": "limits",
                    "excerpt": "document text",
                    "content_sha256": "a" * 64,
                    "score": 0.5,
                    "rank": 1,
                }
            ],
        }
    )
    assert projected["citations"] == [
        {
            "document_id": "doc-1",
            "policy_key": "transfer-policy",
            "revision": 2,
            "chunk_id": "chunk-1",
            "heading_path": "Transfers > Limits",
            "anchor": "limits",
        }
    ]


def test_free_text_is_redacted() -> None:
    projected = project_finding(
        {"type": "insufficient_evidence", "detail": "failed with sk-abcdefghijklmnop"}
    )
    assert "sk-abcdefghijklmnop" not in projected["detail"]


def test_transfer_suggestion_exposes_only_known_stock_figures() -> None:
    stock = {
        "units_now": 2,
        "sold_in_window": 28,
        "units_after": 28,
        "days_now": "1/2",
        "days_after": "7",
    }
    projected = project_finding(
        {
            "type": "proposal_candidate",
            "source_stock": {**stock, "raw_prompt": "x"},
            "target_stock": stock,
        }
    )
    assert projected["source_stock"] == stock
    assert projected["target_stock"] == stock
    assert project_finding({"type": "proposal_candidate", "sku": "S"}) == {
        "type": "proposal_candidate",
        "sku": "S",
    }
