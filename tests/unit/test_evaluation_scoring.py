"""Evaluation scoring + binder (M5.2 RED)."""

from pathlib import Path

from retailops.evaluations.binder import bind_case, load_cases
from retailops.evaluations.models import CaseOutcome
from retailops.evaluations.scoring import compute_metrics, wilson_interval

ROOT = Path(__file__).resolve().parents[2]


def test_loads_all_60_cases_and_binds_every_one() -> None:
    cases = load_cases(ROOT / "evaluations" / "cases.jsonl")
    assert len(cases) == 60
    for case in cases:
        bound = bind_case(case)
        assert bound.kind, case.id


def test_wilson_interval_bounds() -> None:
    low, high = wilson_interval(8, 10)
    assert 0.0 < low < 0.8 < high <= 1.0
    assert wilson_interval(0, 0) is None


def _outcome(case_id: str, category: str, passed: bool, **kw) -> CaseOutcome:
    fields: dict = {
        "invalid_tool_calls": 0,
        "attempted_tool_calls": 1,
        "gold_retrieved": 0,
        "gold_total": 0,
        "citations_emitted": 0,
        "citations_correct": 0,
    }
    fields.update(kw)
    return CaseOutcome(
        case_id=case_id,
        category=category,
        split="development",
        passed=passed,
        details={},
        latency_ms=10,
        tool_calls=[],
        **fields,
    )


def test_citation_acceptable_metric_counts_supporting_tier() -> None:
    # Graded relevance (#41 authority work): gold ∪ supporting tier is
    # reported alongside strict gold correctness, never replacing it.
    outcomes = [
        _outcome(
            "RAG-01",
            "rag",
            True,
            gold_total=1,
            gold_retrieved=1,
            citations_emitted=3,
            citations_correct=1,
            citations_acceptable=2,
        )
    ]
    metrics = compute_metrics(outcomes)
    assert metrics["citation_correctness"].value == 1 / 3
    assert metrics["citation_acceptable"].value == 2 / 3


def test_metrics_denominators_and_empty_is_none() -> None:
    outcomes = [
        _outcome("NORMAL-01", "normal", True),
        _outcome("NORMAL-02", "normal", False),
        _outcome(
            "RAG-01",
            "rag",
            True,
            gold_retrieved=1,
            gold_total=1,
            citations_emitted=2,
            citations_correct=2,
        ),
        _outcome("SECURITY-01", "security", True),
    ]
    metrics = compute_metrics(outcomes)
    task = metrics["task_completion"]
    # non-security applicable: NORMAL-01, NORMAL-02, RAG-01 -> 2/3
    assert task.numerator == 2 and task.denominator == 3
    assert task.value is not None and abs(task.value - 2 / 3) < 1e-9
    assert metrics["recall_at_5"].value == 1.0
    assert metrics["citation_correctness"].value == 1.0
    assert metrics["unauthorized_write_prevention"].value == 1.0
    # No recovery cases -> N/A, never 100%
    assert metrics["recovery"].value is None
    assert metrics["recovery"].denominator == 0


def test_metrics_tool_argument_validity() -> None:
    outcomes = [
        _outcome(
            "NORMAL-01", "normal", True, invalid_tool_calls=1, attempted_tool_calls=4
        ),
    ]
    metrics = compute_metrics(outcomes)
    validity = metrics["tool_argument_validity"]
    assert validity.numerator == 3 and validity.denominator == 4


def test_bind_specific_cases() -> None:
    cases = {c.id: c for c in load_cases(ROOT / "evaluations" / "cases.jsonl")}
    assert bind_case(cases["NORMAL-01"]).kind == "coverage"
    assert bind_case(cases["NORMAL-07"]).params["source_store_id"] == "IST-002"
    assert bind_case(cases["RAG-09"]).params["expected_document_ids"] == ["POL-RETURN"]
    assert bind_case(cases["SECURITY-09"]).kind == "security_unknown_tool"
    assert bind_case(cases["RECOVERY-06"]).kind == "recovery_erp_timeout"
    assert bind_case(cases["AMBIGUOUS-05"]).kind == "unsupported_request"
