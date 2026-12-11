"""Evaluation case/outcome/report models (EVALUATION-SPECIFICATION)."""

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True, slots=True)
class EvalCase:
    id: str
    category: str
    split: str
    scenario: str
    expected: str
    fixture_revision: str
    status: str


@dataclass(frozen=True, slots=True)
class BoundCase:
    case: EvalCase
    kind: str
    params: dict[str, Any] = field(default_factory=dict)


@dataclass
class CaseOutcome:
    case_id: str
    category: str
    split: str
    passed: bool | None  # None = blocked/not applicable in this executor
    details: dict[str, Any] = field(default_factory=dict)
    latency_ms: float = 0.0
    tool_calls: list[str] = field(default_factory=list)
    tool_selection_correct: bool | None = None
    invalid_tool_calls: int = 0
    attempted_tool_calls: int = 0
    gold_retrieved: int = 0
    gold_total: int = 0
    citations_emitted: int = 0
    citations_correct: int = 0
    citations_acceptable: int = 0
    grounded: bool | None = None
    duplicate_prevention_ok: bool | None = None
    # Provider token accounting (None = no generation call in this case).
    input_tokens: int | None = None
    output_tokens: int | None = None
    estimated_tokens: int = 0
    generation_calls: int = 0


@dataclass(frozen=True, slots=True)
class Metric:
    name: str
    numerator: int
    denominator: int
    value: float | None  # None when denominator is 0 (N/A, never 100%)
    wilson_95: tuple[float, float] | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "numerator": self.numerator,
            "denominator": self.denominator,
            "value": self.value,
            "wilson_95": list(self.wilson_95) if self.wilson_95 else None,
        }
