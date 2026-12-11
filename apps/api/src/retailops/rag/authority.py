"""Source-authority topics for citation selection (issue #41, approved draft).

Governance data, versioned in code + corpus manifest: each topic maps
to keyword signals; documents declare canonical topics via
``canonical_for`` in the corpus manifest (persisted on ingestion).
Within a relevance tie band, canonical documents win over supporting
documents that merely restate the same rule. See
``docs/AUTHORITY-MAP-DRAFT.md`` (approved 2026-12-11).
"""

# Order matters: earlier topics win score ties. Specific topics first.
TOPIC_KEYWORDS: dict[str, frozenset[str]] = {
    "sales-anomaly-method": frozenset({"anomaly", "hypotheses", "hypothesis"}),
    "approval-expiry": frozenset({"expires", "expiry", "expire", "expired", "minutes"}),
    "approval-separation": frozenset(
        {"distinct", "proposer", "approver", "separation"}
    ),
    "transfer-limits": frozenset({"limit", "limits", "maximum", "cap"}),
    "transfer-eligibility": frozenset(
        {"transfer", "source", "target", "seven", "coverage", "region", "eligible"}
    ),
    "sales-reporting": frozenset(
        {
            "sales",
            "compare",
            "decline",
            "baseline",
            "periods",
            "flag",
            "threshold",
            "percent",
            "equal",
            "complete",
        }
    ),
    "reserve-rule": frozenset({"reserve"}),
    "inventory-count": frozenset({"inventory", "counting", "count", "cycle", "counts"}),
    "returns-tr": frozenset({"iade", "işlemleri"}),
    "returns-en": frozenset({"return", "returns", "refund"}),
    "currency": frozenset({"currency", "kurus", "minor", "money"}),
    "timezone": frozenset({"timezone", "boundaries"}),
    "scope-access": frozenset({"scope", "access", "denied", "denials"}),
    "audit-evidence": frozenset({"audit", "evidence", "retention"}),
    "untrusted-content": frozenset(
        {"injection", "untrusted", "ignore", "instructions", "hierarchy"}
    ),
    "escalation": frozenset({"escalation", "uncertain", "stale"}),
    "depo-transfer-tr": frozenset(
        {"depo", "transferi", "kaynak", "magaza", "mağaza", "yetki", "uygunluk"}
    ),
    "data-quality": frozenset({"missing", "incomplete", "completeness", "quality"}),
}


def infer_topics(terms: list[str]) -> set[str]:
    """Single best-scoring topic for the query terms (empty if no signal)."""
    term_set = set(terms)
    best_topic: str | None = None
    best_score = 0
    for topic, keywords in TOPIC_KEYWORDS.items():
        score = len(term_set & keywords)
        if score > best_score:
            best_topic = topic
            best_score = score
    return {best_topic} if best_topic is not None and best_score > 0 else set()
