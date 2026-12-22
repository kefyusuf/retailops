"""Evidence records for tool results (EVIDENCE-CONTRACT, issue #68).

The record is built while the graph runs and stored by the worker in the same
transaction as the findings, under the id that the gateway gave the result.
It is JSON-safe because it is part of the checkpointed graph state.
"""

from typing import Any

from retailops.application.principal import Principal
from retailops.infrastructure.redaction import redact
from retailops.tools.gateway import ToolResult

POLICY_SEARCH = "search_company_policies"
# Scope markers for actors whose access is not a list of regions.
SCOPE_ALL = "*"
SCOPE_NONE = "none"

# References only: the excerpt is document text and the score is a float.
_CITATION_FIELDS = (
    "document_id",
    "policy_key",
    "revision",
    "chunk_id",
    "heading_path",
    "anchor",
    "content_sha256",
    "rank",
)


def record_scope(principal: Principal) -> list[str]:
    if principal.regions:
        return sorted(principal.regions)
    return [SCOPE_ALL if principal.is_admin else SCOPE_NONE]


def _data_as_of(result: ToolResult) -> str | None:
    """Time of the oldest stock row, or the last business day of a sales window.

    Policy search has none: the document revisions identify its data.
    """
    data = result.data
    if data is None:
        return None
    if result.tool == "get_store_inventory":
        return min((str(row["as_of"]) for row in data["rows"]), default=None)
    if result.tool == "get_sales_metrics":
        return min((str(store["end_date"]) for store in data["stores"]), default=None)
    if result.tool == "compare_store_sales":
        return str(result.arguments["current_end"])
    if result.tool == "calculate_stock_transfer":
        return str(data["window_end"])
    return None


def tool_evidence(result: ToolResult) -> dict[str, Any]:
    """Sanitized record of one tool call; a failure keeps its code only."""
    is_policy = result.tool == POLICY_SEARCH
    arguments, data = result.arguments, result.data
    if is_policy:
        # The query is the user's request, which the run already stores.
        arguments = {k: v for k, v in arguments.items() if k != "query"}
        if data is not None:
            data = {
                **data,
                "citations": [
                    {key: citation[key] for key in _CITATION_FIELDS}
                    for citation in data["citations"]
                ],
            }
    source_type = "rag" if is_policy else "tool"
    return {
        "evidence_id": result.evidence_id,
        "source_type": source_type,
        "source_id": result.tool,
        "locator": f"{source_type}:{result.tool}@v{result.tool_version}",
        "observed_at": result.observed_at.isoformat(),
        "payload": redact(
            {
                "tool_version": result.tool_version,
                "argument_digest": result.argument_digest,
                "result_code": "OK" if result.ok else result.error_code,
                "data_as_of": _data_as_of(result),
                "arguments": arguments,
                "result": data,
            }
        ),
    }
