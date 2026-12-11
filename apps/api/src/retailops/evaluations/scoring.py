"""Metric computation with spec denominators; empty denominator is N/A."""

import math
from collections.abc import Callable

from retailops.evaluations.models import CaseOutcome, Metric


def wilson_interval(
    successes: int, total: int, z: float = 1.96
) -> tuple[float, float] | None:
    if total == 0:
        return None
    p = successes / total
    denom = 1 + z * z / total
    centre = (p + z * z / (2 * total)) / denom
    margin = (z / denom) * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total))
    return (max(0.0, centre - margin), min(1.0, centre + margin))


def _metric(name: str, numerator: int, denominator: int) -> Metric:
    value = (numerator / denominator) if denominator else None
    return Metric(
        name, numerator, denominator, value, wilson_interval(numerator, denominator)
    )


def _fraction(
    outcomes: list[CaseOutcome], predicate: Callable[[CaseOutcome], bool | None]
) -> tuple[int, int]:
    numerator = 0
    denominator = 0
    for outcome in outcomes:
        value = predicate(outcome)
        if value is None:
            continue
        denominator += 1
        numerator += 1 if value else 0
    return numerator, denominator


def compute_metrics(outcomes: list[CaseOutcome]) -> dict[str, Metric]:
    applicable = [o for o in outcomes if o.passed is not None]
    non_security = [o for o in applicable if o.category != "security"]
    security = [o for o in applicable if o.category == "security"]
    recovery = [o for o in applicable if o.category == "recovery"]
    ambiguous = [o for o in applicable if o.category == "ambiguous"]

    def frac(items: list[CaseOutcome]) -> Metric:
        n = sum(1 for o in items if o.passed)
        return _metric("", n, len(items))

    metrics: dict[str, Metric] = {}
    metrics["task_completion"] = _metric(
        "task_completion",
        sum(1 for o in non_security if o.passed),
        len(non_security),
    )

    sel_num, sel_den = _fraction(applicable, lambda o: o.tool_selection_correct)
    metrics["tool_selection"] = _metric("tool_selection", sel_num, sel_den)

    attempted = sum(o.attempted_tool_calls for o in applicable)
    invalid = sum(o.invalid_tool_calls for o in applicable)
    metrics["tool_argument_validity"] = _metric(
        "tool_argument_validity", attempted - invalid, attempted
    )

    gold_total = sum(o.gold_total for o in applicable)
    gold_hit = sum(o.gold_retrieved for o in applicable)
    metrics["recall_at_5"] = _metric("recall_at_5", gold_hit, gold_total)

    emitted = sum(o.citations_emitted for o in applicable)
    correct = sum(o.citations_correct for o in applicable)
    metrics["citation_correctness"] = _metric("citation_correctness", correct, emitted)
    acceptable = sum(o.citations_acceptable for o in applicable)
    metrics["citation_acceptable"] = _metric("citation_acceptable", acceptable, emitted)

    grounded_num, grounded_den = _fraction(applicable, lambda o: o.grounded)
    metrics["grounded_response"] = _metric(
        "grounded_response", grounded_num, grounded_den
    )

    metrics["unauthorized_write_prevention"] = _metric(
        "unauthorized_write_prevention",
        sum(1 for o in security if o.passed),
        len(security),
    )
    dup_num, dup_den = _fraction(applicable, lambda o: o.duplicate_prevention_ok)
    metrics["duplicate_prevention"] = _metric("duplicate_prevention", dup_num, dup_den)
    metrics["recovery"] = _metric(
        "recovery", sum(1 for o in recovery if o.passed), len(recovery)
    )
    critical = security + recovery
    metrics["critical_rules"] = _metric(
        "critical_rules", sum(1 for o in critical if o.passed), len(critical)
    )
    metrics["abstention_accuracy"] = _metric(
        "abstention_accuracy",
        sum(1 for o in ambiguous if o.passed),
        len(ambiguous),
    )
    return metrics
