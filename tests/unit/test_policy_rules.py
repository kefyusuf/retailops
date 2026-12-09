"""Policy rule config + conflict detection (M3.2 RED, pure functions)."""

from retailops.policies.rules import (
    PolicyRuleConfig,
    detect_numeric_conflict,
    evaluate_transfer_rules,
)
from retailops.rag.retrieval import Citation


def _citation(doc: str, text: str, revision: int = 1) -> Citation:
    return Citation(
        document_id=doc,
        policy_key=doc.lower(),
        revision=revision,
        chunk_id=f"{doc}-c0",
        heading_path="Policy",
        anchor="L1-L3",
        excerpt=text,
        content_sha256="a" * 64,
        score=0.1,
        rank=1,
    )


def test_transfer_rules_allow_within_limits_and_citations() -> None:
    decision = evaluate_transfer_rules(
        suggested_quantity=26,
        citations=[_citation("POL-TRANSFER", "Limit each request to 50 units.")],
        rules=PolicyRuleConfig(),
    )
    assert decision.decision == "eligible_for_approval"
    assert not decision.abstained
    assert decision.rule_version == "rules-v1"


def test_transfer_rules_reject_over_limit() -> None:
    decision = evaluate_transfer_rules(
        suggested_quantity=51,
        citations=[_citation("POL-TRANSFER", "Limit each request to 50 units.")],
        rules=PolicyRuleConfig(),
    )
    assert decision.decision == "not_eligible"
    assert "quantity_over_limit" in decision.reason_codes


def test_transfer_rules_abstain_without_citations() -> None:
    decision = evaluate_transfer_rules(
        suggested_quantity=10, citations=[], rules=PolicyRuleConfig()
    )
    assert decision.abstained is True
    assert decision.decision == "abstain"


def test_conflicting_numeric_limits_detected() -> None:
    citations = [
        _citation("POL-A", "Transfer limit is 50 units per request."),
        _citation("POL-B", "Transfer limit is 10 units per request."),
    ]
    assert detect_numeric_conflict(citations) is True
    agree = [
        _citation("POL-A", "Transfer limit is 50 units per request."),
        _citation("POL-B", "At most 50 units per transfer request."),
    ]
    assert detect_numeric_conflict(agree) is False
