"""Versioned deterministic transfer rules.

Document text never modifies this configuration: rules come from reviewed
code/config (PRD business rules), while retrieved documents supply cited
evidence. Conflicting numeric limits across citations force abstention.
"""

import re
from dataclasses import dataclass
from typing import Any

_UNITS_RE = re.compile(r"(\d+)\s*units?")


@dataclass(frozen=True, slots=True)
class PolicyRuleConfig:
    version: str = "rules-v1"
    reserve_days: int = 7
    min_retained_units: int = 5
    max_quantity: int = 50
    approval_expiry_minutes: int = 30
    decline_threshold_percent: int = 20


@dataclass(frozen=True, slots=True)
class RuleDecision:
    decision: str  # eligible_for_approval | not_eligible | abstain
    abstained: bool
    reason_codes: tuple[str, ...]
    rule_version: str


def _excerpt(citation: Any) -> str:
    if isinstance(citation, dict):
        return str(citation.get("excerpt", ""))
    return str(getattr(citation, "excerpt", ""))


def _numeric_limits(citations: Any) -> set[int]:
    values: set[int] = set()
    for citation in citations:
        for match in _UNITS_RE.finditer(_excerpt(citation).lower()):
            values.add(int(match.group(1)))
    return values


def detect_numeric_conflict(citations: Any) -> bool:
    return len(_numeric_limits(citations)) > 1


def evaluate_transfer_rules(
    *,
    suggested_quantity: int | None,
    citations: Any,
    rules: PolicyRuleConfig,
) -> RuleDecision:
    citations = list(citations)
    if not citations:
        return RuleDecision("abstain", True, ("no_evidence",), rules.version)
    if detect_numeric_conflict(citations):
        return RuleDecision("abstain", True, ("conflicting_evidence",), rules.version)
    if suggested_quantity is None:
        return RuleDecision(
            "not_eligible", False, ("no_recommendation",), rules.version
        )
    if suggested_quantity > rules.max_quantity:
        return RuleDecision(
            "not_eligible", False, ("quantity_over_limit",), rules.version
        )
    if suggested_quantity <= 0:
        return RuleDecision(
            "not_eligible", False, ("non_positive_quantity",), rules.version
        )
    return RuleDecision("eligible_for_approval", False, (), rules.version)
