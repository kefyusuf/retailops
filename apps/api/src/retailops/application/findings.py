"""Read-side projection of stored agent findings (issue #65).

Only fields listed here leave the server. Error details can carry provider or
validation text, so an error exposes its code alone; an unknown type exposes
nothing but its name. The evidence references of a finding are not part of its
data: the API returns those that resolve to a record the caller may read.
"""

from collections.abc import Iterable
from datetime import datetime
from typing import Any, Protocol

from retailops.infrastructure.redaction import redact

FINDING_SOURCE_TYPE = "agent_finding"

# The key order is also the display order.
_FIELDS: dict[str, tuple[str, ...]] = {
    "inventory_risk": (
        "store_id",
        "sku",
        "available_units",
        "coverage_days",
        "coverage_status",
    ),
    "sales_decline": (
        "store_id",
        "sku",
        "current_units",
        "previous_units",
        "relative_change",
        "declined",
        "complete",
        "causal_claim",
        "interpretation",
    ),
    "proposal_candidate": (
        "sku",
        "source_store_id",
        "target_store_id",
        "outcome",
        "suggested_quantity",
        "source_excess",
        "target_shortage",
        "reason_codes",
        "window_start",
        "window_end",
        "source_stock",
        "target_stock",
    ),
    "policy_evidence": ("citations",),
    "policy_decision": (
        "decision",
        "abstained",
        "reason_codes",
        "rule_version",
        "citation_ids",
    ),
    "policy_abstention": ("reason",),
    "policy_unavailable": ("detail",),
    "insufficient_evidence": ("detail",),
    "error": ("code",),
}
_TYPE_ORDER = {name: position for position, name in enumerate(_FIELDS)}
_STOCK_FIELDS = (
    "units_now",
    "sold_in_window",
    "units_after",
    "days_now",
    "days_after",
)
_CITATION_FIELDS = (
    "document_id",
    "policy_key",
    "revision",
    "chunk_id",
    "heading_path",
    "anchor",
)


class _Record(Protocol):
    @property
    def evidence_id(self) -> str: ...
    @property
    def source_type(self) -> str: ...
    @property
    def source_id(self) -> str: ...
    @property
    def observed_at(self) -> datetime: ...


def project_finding(payload: dict[str, Any]) -> dict[str, Any]:
    kind = str(payload.get("type", "finding"))
    projected = {key: payload[key] for key in _FIELDS.get(kind, ()) if key in payload}
    if "citations" in projected:
        projected["citations"] = [
            {key: citation[key] for key in _CITATION_FIELDS if key in citation}
            for citation in projected["citations"]
        ]
    for name in ("source_stock", "target_stock"):
        if projected.get(name) is not None:
            projected[name] = {
                key: projected[name][key]
                for key in _STOCK_FIELDS
                if key in projected[name]
            }
    return {"type": kind, **redact(projected)}


def latest_findings[R: _Record](records: Iterable[R]) -> list[R]:
    """Findings of the most recent execution pass.

    An approved run executes twice and stores its findings both times; records
    of one pass share `observed_at`.
    """
    findings = [r for r in records if r.source_type == FINDING_SOURCE_TYPE]
    if not findings:
        return []
    latest = max(r.observed_at for r in findings)
    return sorted(
        (r for r in findings if r.observed_at == latest),
        key=lambda r: (_TYPE_ORDER.get(r.source_id, len(_TYPE_ORDER)), r.evidence_id),
    )
