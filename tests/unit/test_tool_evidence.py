"""Tool results become sanitized evidence records (issue #68)."""

import json
from datetime import UTC, datetime

from retailops.application.evidence import record_scope, tool_evidence
from retailops.application.principal import Principal
from retailops.tools.gateway import ToolResult

NOW = datetime(2026, 12, 9, 12, 0, tzinfo=UTC)


def _result(tool: str, arguments: dict, data: dict | None, **over) -> ToolResult:
    fields = {
        "tool": tool,
        "tool_version": "1",
        "ok": data is not None,
        "data": data,
        "error_code": None,
        "error_detail": None,
        "retryable": False,
        "evidence_id": "ev_1",
        "arguments": arguments,
        "argument_digest": "b" * 64,
        "observed_at": NOW,
        "latency_ms": 1,
    }
    return ToolResult(**{**fields, **over})


def test_inventory_evidence_keeps_the_query_and_the_oldest_data_time() -> None:
    rows = [
        {"store_id": "IST-001", "as_of": "2026-12-07T09:00:00Z"},
        {"store_id": "IST-002", "as_of": "2026-12-06T09:00:00Z"},
    ]
    arguments = {"store_ids": ["IST-001", "IST-002"], "sku": "SKU-1042"}
    record = tool_evidence(_result("get_store_inventory", arguments, {"rows": rows}))
    assert record["evidence_id"] == "ev_1"
    assert (record["source_type"], record["source_id"]) == (
        "tool",
        "get_store_inventory",
    )
    assert record["observed_at"] == NOW.isoformat()
    assert record["payload"] == {
        "tool_version": "1",
        "argument_digest": "b" * 64,
        "result_code": "OK",
        "data_as_of": "2026-12-06T09:00:00Z",
        "arguments": arguments,
        "result": {"rows": rows},
    }
    json.dumps(record)  # part of the checkpointed graph state


def test_sales_and_transfer_evidence_state_the_last_business_day_covered() -> None:
    cases = [
        ("get_sales_metrics", {}, {"stores": [{"end_date": "2026-12-06"}]}),
        ("compare_store_sales", {"current_end": "2026-12-06"}, {"stores": []}),
        ("calculate_stock_transfer", {}, {"window_end": "2026-12-06"}),
    ]
    for tool, arguments, data in cases:
        payload = tool_evidence(_result(tool, arguments, data))["payload"]
        assert payload["data_as_of"] == "2026-12-06", tool


def test_failed_call_keeps_the_code_but_not_the_detail() -> None:
    record = tool_evidence(
        _result(
            "get_store_inventory",
            {"store_ids": ["IST-001"], "sku": "SKU-1042"},
            None,
            error_code="NOT_FOUND",
            error_detail="raw upstream text",
        )
    )
    assert record["payload"]["result_code"] == "NOT_FOUND"
    assert record["payload"]["result"] is None
    assert record["payload"]["data_as_of"] is None
    assert "raw upstream text" not in json.dumps(record)


def test_policy_evidence_holds_references_without_text_or_floats() -> None:
    citation = {
        "document_id": "POL-TRANSFER",
        "policy_key": "stock-transfer",
        "revision": 1,
        "chunk_id": "c1",
        "heading_path": "Policy",
        "anchor": "L3-L5",
        "content_sha256": "a" * 64,
        "rank": 1,
    }
    record = tool_evidence(
        _result(
            "search_company_policies",
            {"query": "free text of the user", "top_k": 5},
            {
                "citations": [{**citation, "excerpt": "document text", "score": 0.5}],
                "abstained": False,
                "abstain_reason": None,
            },
        )
    )
    assert record["source_type"] == "rag"
    assert record["payload"]["arguments"] == {"top_k": 5}
    assert record["payload"]["result"]["citations"] == [citation]
    assert "document text" not in json.dumps(record)


def test_scope_is_never_empty() -> None:
    def scope(role, *regions):
        return record_scope(Principal("u", role, frozenset(regions)))

    assert scope("analyst", "IST", "ANK") == ["ANK", "IST"]
    assert scope("admin") == ["*"]
    assert scope("analyst") == ["none"]
