"""Plan validator, budget and one-repair planner (M2.1 RED)."""

import pytest
from retailops.application.budget import BudgetExceeded, RunBudget
from retailops.application.planning import (
    AgentPlan,
    Planner,
    PlanValidationError,
    validate_plan_routes,
)
from retailops.providers.base import ProviderOutputError
from retailops.providers.fake import FakeProvider


def _plan(intent: str, steps: list[str]) -> AgentPlan:
    # Map a steps tuple to its route code (route-enum schema, issue #46).
    from retailops.application.planning import _ROUTE_STEPS

    code = next(c for c, s in _ROUTE_STEPS.items() if list(s) == steps)
    return AgentPlan(intent=intent, route=code, summary="t")  # type: ignore[arg-type]


def test_allowed_routes() -> None:
    validate_plan_routes(_plan("inventory", steps=["inventory"]))
    validate_plan_routes(_plan("sales", steps=["sales", "inventory"]))
    validate_plan_routes(_plan("transfer", steps=["inventory", "sales", "policy"]))
    validate_plan_routes(_plan("policy", steps=["policy"]))
    validate_plan_routes(_plan("clarify", steps=[]))


@pytest.mark.parametrize(
    "plan",
    [
        _plan("inventory", steps=["sales"]),
        _plan("inventory", steps=["inventory", "policy"]),
        _plan("policy", steps=["inventory"]),
        _plan("sales", steps=["policy"]),
        _plan("transfer", steps=["sales"]),
    ],
)
def test_unsupported_routes_rejected(plan: AgentPlan) -> None:
    with pytest.raises(PlanValidationError):
        validate_plan_routes(plan)


def test_unknown_route_rejected_by_schema() -> None:
    # Duplicate-steps padding is impossible by construction now: the model
    # emits one enum code or the schema rejects the output outright.
    with pytest.raises(ValueError):
        AgentPlan(intent="sales", route="bogus", summary="t")  # type: ignore[arg-type]


def test_budget_generation_cap() -> None:
    budget = RunBudget(max_generation_calls=2)
    budget.reserve_generation()
    budget.record_generation(input_tokens=10, output_tokens=5)
    budget.reserve_generation()
    budget.record_generation(input_tokens=10, output_tokens=5)
    with pytest.raises(BudgetExceeded):
        budget.reserve_generation()


def test_budget_token_cap() -> None:
    budget = RunBudget(max_total_tokens=100)
    budget.reserve_generation()
    budget.record_generation(input_tokens=80, output_tokens=30)
    with pytest.raises(BudgetExceeded):
        budget.reserve_generation()


def test_planner_repairs_invalid_output_once() -> None:
    provider = FakeProvider(
        responses=[
            {"schema_version": 1, "intent": "nope", "route": "none", "summary": "bad"},
            {
                "schema_version": 1,
                "intent": "inventory",
                "route": "inventory",
                "summary": "check stock",
            },
        ]
    )
    planner = Planner(provider=provider, budget=RunBudget())
    outcome = planner.plan("inventory risk for SKU-1042")
    assert outcome.plan.intent == "inventory"
    assert outcome.repaired is True
    assert outcome.attempts == 2
    assert provider.calls == 2


def test_planner_repairs_unsupported_route_once() -> None:
    provider = FakeProvider(
        responses=[
            {
                "schema_version": 1,
                "intent": "inventory",
                "route": "policy",
                "summary": "wrong route",
            },
            {
                "schema_version": 1,
                "intent": "inventory",
                "route": "inventory",
                "summary": "fixed",
            },
        ]
    )
    outcome = Planner(provider=provider, budget=RunBudget()).plan("risk?")
    assert outcome.repaired is True
    assert outcome.plan.steps == ["inventory"]


def test_route_enum_schema_derives_steps() -> None:
    # Route-enum structure (issue #46): one grammar-enforced enum field;
    # steps are derived deterministically, never model-emitted arrays
    # (models pad free arrays with duplicates — measured waves 1-2).
    plan = AgentPlan(intent="sales", route="sales_inventory", summary="t")  # type: ignore[call-arg]
    assert plan.steps == ["sales", "inventory"]
    clarify = AgentPlan(intent="clarify", route="none", summary="t")  # type: ignore[call-arg]
    assert clarify.steps == []
    properties = AgentPlan.model_json_schema()["properties"]
    assert "route" in properties
    assert "steps" not in properties


def test_route_intent_mismatch_rejected() -> None:
    mismatched = AgentPlan(intent="inventory", route="sales", summary="t")  # type: ignore[call-arg]
    with pytest.raises(PlanValidationError):
        validate_plan_routes(mismatched)
    none_with_steps_intent = AgentPlan(intent="inventory", route="none", summary="t")  # type: ignore[call-arg]
    with pytest.raises(PlanValidationError):
        validate_plan_routes(none_with_steps_intent)


def test_planner_sends_route_table_system_prompt() -> None:
    # Local models need the deterministic route constraints in-context;
    # otherwise duplicate/invalid steps burn the single repair attempt.
    provider = FakeProvider(responses=[])
    Planner(provider=provider, budget=RunBudget()).plan("inventory risk?")
    request = provider.requests[0]
    assert request.system_prompt is not None
    assert "route code" in request.system_prompt
    assert "sales_inventory" in request.system_prompt
    assert "route=none" in request.system_prompt
    assert "clarify" in request.system_prompt
    assert "inventory" in request.system_prompt


def test_planner_fails_after_one_repair() -> None:
    provider = FakeProvider(
        responses=[
            {"schema_version": 1, "intent": "nope", "route": "none", "summary": "bad"},
            {
                "schema_version": 1,
                "intent": "alsono",
                "route": "none",
                "summary": "bad2",
            },
        ]
    )
    with pytest.raises((ProviderOutputError, PlanValidationError)):
        Planner(provider=provider, budget=RunBudget()).plan("risk?")


def test_planner_respects_budget_before_calling_provider() -> None:
    provider = FakeProvider(
        responses=[
            {
                "schema_version": 1,
                "intent": "inventory",
                "route": "inventory",
                "summary": "x",
            }
        ]
    )
    budget = RunBudget(max_generation_calls=0)
    with pytest.raises(BudgetExceeded):
        Planner(provider=provider, budget=budget).plan("risk?")
    assert provider.calls == 0


def test_unknown_usage_consumes_conservative_estimate() -> None:
    budget = RunBudget(max_total_tokens=10)
    budget.reserve_generation()
    budget.record_generation(input_tokens=None, output_tokens=None, estimated_total=50)
    assert budget.total_tokens_used >= 50
    with pytest.raises(BudgetExceeded):
        budget.reserve_generation()
