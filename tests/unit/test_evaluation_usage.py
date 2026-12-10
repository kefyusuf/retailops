"""Live token accounting: executor capture + runner aggregation (issue #42)."""

from pathlib import Path

from retailops.domain.fixtures import load_fixtures
from retailops.evaluations.binder import bind_case, load_cases
from retailops.evaluations.executors import InProcessExecutor
from retailops.evaluations.models import CaseOutcome
from retailops.evaluations.runner import run_evaluation
from retailops.providers.fake import FakeProvider

ROOT = Path(__file__).resolve().parents[2]


class _StubExecutor:
    def execute(self, bound):
        return CaseOutcome(
            case_id=bound.case.id,
            category=bound.case.category,
            split=bound.case.split,
            passed=True,
            input_tokens=100,
            output_tokens=25,
            estimated_tokens=7,
            generation_calls=2,
        )


def test_runner_aggregates_usage_and_reports_per_case() -> None:
    cases = load_cases(ROOT / "evaluations" / "cases.jsonl")[:2]
    report = run_evaluation(
        cases, _StubExecutor(), run_kind="live", model_id="qwen3:8b"
    )
    payload = report.as_dict()
    assert payload["usage"]["input_tokens"] == 200
    assert payload["usage"]["output_tokens"] == 50
    assert payload["usage"]["estimated_tokens"] == 14
    assert payload["usage"]["generation_calls"] == 4
    assert payload["cases"][0]["input_tokens"] == 100
    assert payload["cases"][0]["output_tokens"] == 25


def test_executor_captures_planner_tokens_for_graph_cases_only() -> None:
    dataset = load_fixtures(ROOT / "fixtures" / "retail")
    executor = InProcessExecutor(dataset, provider=FakeProvider(responses=[]))
    cases = {c.id: c for c in load_cases(ROOT / "evaluations" / "cases.jsonl")}
    bound_by_kind = {}
    for case in cases.values():
        bound_by_kind.setdefault(bind_case(case).kind, bind_case(case))

    graph_outcome = executor.execute(bound_by_kind["decline_investigate"])
    assert graph_outcome.generation_calls >= 1
    assert (graph_outcome.input_tokens or 0) > 0
    assert (graph_outcome.output_tokens or 0) > 0

    direct_outcome = executor.execute(bound_by_kind["coverage"])
    assert direct_outcome.generation_calls == 0
    assert direct_outcome.input_tokens in (None, 0)
