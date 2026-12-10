"""Structured supervisor plan: schema, deterministic route validation, one repair."""

from dataclasses import dataclass
from typing import Any, Literal

from opentelemetry import trace
from pydantic import BaseModel, ConfigDict, Field

from retailops.application.budget import RunBudget
from retailops.providers.base import (
    GenerationProvider,
    GenerationRequest,
    ProviderOutputError,
)

Intent = Literal["inventory", "sales", "transfer", "policy", "clarify", "unsupported"]
Step = Literal["inventory", "sales", "policy"]
# Route-enum output structure (issue #46, measured waves 1-2): the model
# emits exactly one route code; steps are derived deterministically.
# A free steps[] array cannot be grammar-constrained for uniqueness
# (engines ignore uniqueItems) and small models pad it with duplicates.
Route = Literal[
    "inventory",
    "sales",
    "sales_inventory",
    "transfer_inventory_policy",
    "transfer_inventory_sales_policy",
    "transfer_sales_inventory_policy",
    "policy",
    "none",
]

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


def _route_code(intent: str, steps: tuple[str, ...]) -> str:
    if not steps:
        return "none"
    if intent == "transfer":
        return "transfer_" + "_".join(steps)
    return "_".join(steps)


# Derived from the route table so codes/steps/intent cannot drift apart.
_ROUTE_STEPS: dict[str, tuple[str, ...]] = {}
_ROUTE_INTENT: dict[str, str] = {}
for _intent, _routes in _ALLOWED_ROUTES.items():
    for _steps in _routes:
        _code = _route_code(_intent, _steps)
        _ROUTE_STEPS[_code] = _steps
        if _steps:
            _ROUTE_INTENT[_code] = _intent
del _intent, _routes, _steps, _code

# Deterministic constraints restated for the model (derived above).
_ROUTE_GUIDANCE = (
    "You plan retail operations. Choose intent and exactly one route code. "
    "Routes: "
    + "; ".join(
        f"{code} (intent={_ROUTE_INTENT[code]}, steps={'>'.join(_ROUTE_STEPS[code])})"
        for code in sorted(_ROUTE_INTENT)
    )
    + "; none (no steps, intent=clarify or unsupported). "
    "Use route=none with intent=clarify when the request is ambiguous or "
    "missing required details; route=none with intent=unsupported only for "
    "out-of-scope requests. Never invent tools, stores, SKUs or quantities."
)


class AgentPlan(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[1] = 1
    intent: Intent
    route: Route
    summary: str = Field(max_length=500)

    @property
    def steps(self) -> list[Step]:
        """Deterministic step list derived from the emitted route code."""
        return list(_ROUTE_STEPS[self.route])  # type: ignore[arg-type]


class PlanValidationError(Exception):
    def __init__(self, detail: str) -> None:
        super().__init__(detail)
        self.detail = detail


def validate_plan_routes(plan: AgentPlan) -> None:
    if plan.route == "none":
        if plan.intent not in ("clarify", "unsupported"):
            raise PlanValidationError(
                f"route intent={plan.intent} route=none is not an allowed route "
                "(route none requires intent clarify or unsupported)"
            )
        return
    expected = _ROUTE_INTENT.get(plan.route)
    if expected is None or plan.intent != expected:
        raise PlanValidationError(
            f"route intent={plan.intent} route={plan.route} is not an allowed route "
            f"(route {plan.route} requires intent={expected})"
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
                # Route-enum output is ~60 tokens; 1024 leaves thinking
                # headroom while bounding degenerate generations.
                max_output_tokens=1024,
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
