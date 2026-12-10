"""Structured supervisor plan: schema, deterministic route validation, one repair."""

from dataclasses import dataclass
from typing import Any, Literal

from opentelemetry import trace
from pydantic import BaseModel, ConfigDict, Field, field_validator

from retailops.application.budget import RunBudget
from retailops.providers.base import (
    GenerationProvider,
    GenerationRequest,
    ProviderOutputError,
)

Intent = Literal["inventory", "sales", "transfer", "policy", "clarify", "unsupported"]
Step = Literal["inventory", "sales", "policy"]

# Deterministic route table (AGENT-CONTRACT). Anything else is rejected.
_ALLOWED_ROUTES: dict[str, set[tuple[str, ...]]] = {
    "inventory": {("inventory",)},
    "sales": {("sales",), ("sales", "inventory")},
    "transfer": {
        ("inventory", "policy"),
        ("inventory", "sales", "policy"),
        ("sales", "inventory", "policy"),
    },
    "policy": {("policy",)},
    "clarify": {()},
    "unsupported": {()},
}

# Deterministic constraints restated for the model (derived from the table
# above so guidance cannot drift from validation). Local models measured
# without this emitted duplicate/invalid steps and burned the repair attempt.
_ROUTE_GUIDANCE = "You plan retail operations. intent must be one of: " + ", ".join(
    sorted(_ALLOWED_ROUTES)
) + ". Allowed steps per intent (exact, unique, in this order): " + "; ".join(
    f"{intent} -> {sorted('/'.join(route) if route else '(none)' for route in routes)}"
    for intent, routes in sorted(_ALLOWED_ROUTES.items())
) + ". Rules: steps must be unique and must exactly match one allowed route for "
"the intent; use intent=clarify with no steps when the request is ambiguous or "
"missing required details; use intent=unsupported with no steps only for "
"out-of-scope requests; never invent tools, stores, SKUs or quantities."


class AgentPlan(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[1] = 1
    intent: Intent
    steps: list[Step] = Field(max_length=4)
    summary: str = Field(max_length=500)

    @field_validator("steps")
    @classmethod
    def _steps_unique(cls, value: list[str]) -> list[str]:
        if len(value) != len(set(value)):
            raise ValueError("steps must be unique")
        return value


class PlanValidationError(Exception):
    def __init__(self, detail: str) -> None:
        super().__init__(detail)
        self.detail = detail


def validate_plan_routes(plan: AgentPlan) -> None:
    allowed = _ALLOWED_ROUTES.get(plan.intent, set())
    if tuple(plan.steps) not in allowed:
        raise PlanValidationError(
            f"route intent={plan.intent} steps={list(plan.steps)} is not an allowed route"
        )


@dataclass(frozen=True, slots=True)
class PlanOutcome:
    plan: AgentPlan
    attempts: int
    repaired: bool


def _estimate(text: str) -> int:
    return max(1, (len(text) + 3) // 4)


class Planner:
    """Generate a plan with at most one repair attempt and budget checks."""

    def __init__(
        self, provider: GenerationProvider, budget: RunBudget, tracer: Any = None
    ) -> None:
        self._provider = provider
        self._budget = budget
        self._tracer = tracer or trace.get_tracer(__name__)

    @property
    def budget(self) -> RunBudget:
        return self._budget

    def plan(self, request_text: str) -> PlanOutcome:
        prompt = request_text
        last_error: Exception | None = None
        for attempt in range(2):
            self._budget.reserve_generation()
            request = GenerationRequest(
                purpose="supervisor",
                user_prompt=prompt,
                schema=AgentPlan,
                system_prompt=_ROUTE_GUIDANCE,
            )
            try:
                result = self._provider.generate(request)
            except ProviderOutputError as exc:
                self._budget.record_generation(
                    None, None, estimated_total=_estimate(prompt) + 256
                )
                last_error = exc
                prompt = (
                    f"{request_text}\n\nPrevious output was invalid: {exc.detail}. "
                    "Return only a plan matching the schema and an allowed route."
                )
                continue
            from retailops.infrastructure.telemetry import record_generation

            record_generation(
                self._tracer,
                provider_name=result.provider,
                model=result.model_id,
                usage=result.usage,
                latency_ms=result.latency_ms,
            )
            usage = result.usage
            if (
                usage is not None
                and usage.input_tokens is not None
                and usage.output_tokens is not None
            ):
                self._budget.record_generation(usage.input_tokens, usage.output_tokens)
            else:
                self._budget.record_generation(
                    None,
                    None,
                    estimated_total=_estimate(prompt)
                    + _estimate(result.raw_text or result.parsed.model_dump_json()),
                )
            assert isinstance(result.parsed, AgentPlan)
            try:
                validate_plan_routes(result.parsed)
            except PlanValidationError as exc:
                last_error = exc
                prompt = (
                    f"{request_text}\n\nPrevious plan was rejected: {exc.detail}. "
                    "Return a plan on an allowed route only."
                )
                continue
            return PlanOutcome(
                plan=result.parsed, attempts=attempt + 1, repaired=attempt > 0
            )
        assert last_error is not None
        raise last_error
