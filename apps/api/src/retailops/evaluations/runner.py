"""Evaluation runner: execute bound cases, time them, score with spec metrics."""

import hashlib
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Protocol

from retailops.evaluations.binder import bind_case
from retailops.evaluations.models import CaseOutcome, EvalCase, Metric
from retailops.evaluations.scoring import compute_metrics


class CaseExecutor(Protocol):
    def execute(self, bound: Any) -> CaseOutcome: ...


@dataclass(frozen=True, slots=True)
class EvaluationReport:
    run_kind: str  # fake | live
    model_id: str
    fixture_revision: str
    generated_at: str
    outcomes: list[CaseOutcome] = field(default_factory=list)
    metrics: dict[str, Metric] = field(default_factory=dict)
    prompt_hash: str | None = None
    cost_estimate: float | None = None
    cost_unknown: bool = True

    def as_dict(self) -> dict[str, Any]:
        latencies = sorted(o.latency_ms for o in self.outcomes)

        def percentile(p: float) -> float | None:
            if not latencies:
                return None
            index = min(len(latencies) - 1, int(round(p * (len(latencies) - 1))))
            return round(float(latencies[index]), 3)

        usage = {
            "input_tokens": sum(o.input_tokens or 0 for o in self.outcomes),
            "output_tokens": sum(o.output_tokens or 0 for o in self.outcomes),
            "estimated_tokens": sum(o.estimated_tokens for o in self.outcomes),
            "generation_calls": sum(o.generation_calls for o in self.outcomes),
            "cases_with_unknown_usage": sum(
                1
                for o in self.outcomes
                if o.generation_calls > 0 and o.input_tokens is None
            ),
        }
        return {
            "run_kind": self.run_kind,
            "model_id": self.model_id,
            "fixture_revision": self.fixture_revision,
            "generated_at": self.generated_at,
            "prompt_hash": self.prompt_hash,
            "cost_estimate": self.cost_estimate,
            "cost_unknown": self.cost_unknown,
            "usage": usage,
            "latency_ms": {"p50": percentile(0.5), "p95": percentile(0.95)},
            "metrics": {
                name: metric.as_dict() for name, metric in self.metrics.items()
            },
            "cases": [
                {
                    "id": o.case_id,
                    "category": o.category,
                    "split": o.split,
                    "passed": o.passed,
                    "latency_ms": o.latency_ms,
                    "input_tokens": o.input_tokens,
                    "output_tokens": o.output_tokens,
                    "estimated_tokens": o.estimated_tokens,
                    "generation_calls": o.generation_calls,
                    "tool_calls": o.tool_calls,
                    "details": o.details,
                }
                for o in self.outcomes
            ],
        }


def run_evaluation(
    cases: list[EvalCase],
    executor: CaseExecutor,
    *,
    run_kind: str = "fake",
    model_id: str = "fake-model-1",
    prompt_hash: str | None = None,
    fixture_revision: str = "seed-v1",
) -> EvaluationReport:
    outcomes: list[CaseOutcome] = []
    for case in cases:
        bound = bind_case(case)
        started = time.perf_counter()
        try:
            outcome = executor.execute(bound)
        except Exception as exc:  # one bad case must not kill the whole report
            outcome = CaseOutcome(
                case_id=case.id,
                category=case.category,
                split=case.split,
                passed=False,
                details={"exception": f"{type(exc).__name__}: {exc}"},
            )
        outcome.latency_ms = round((time.perf_counter() - started) * 1000, 3)
        outcomes.append(outcome)
    return EvaluationReport(
        run_kind=run_kind,
        model_id=model_id,
        fixture_revision=fixture_revision,
        generated_at=datetime.now(UTC).isoformat(),
        outcomes=outcomes,
        metrics=compute_metrics(outcomes),
        prompt_hash=prompt_hash or hashlib.sha256(model_id.encode()).hexdigest()[:16],
        cost_estimate=0.0 if run_kind == "fake" else None,
        cost_unknown=run_kind != "fake",
    )
