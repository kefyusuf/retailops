"""Plan validator, budget and one-repair planner (M2.1 RED)."""

import pytest

from retailops.application.budget import BudgetExceeded, RunBudget
from retailops.application.planning import (
    AgentPlan,
    PlanValidationError,
    Planner,
    validate_plan_routes,
)
from retailops.providers.base import GenerationRequest, ProviderOutputError
from retailops.providers.fake import FakeProvider


def test_allowed_routes() -> None:
    validate_plan_routes(AgentPlan(intent="inventory", steps=["inventory"]))
    validate_plan_routes(AgentPlan(intent="sales", steps=["sales", "inventory"]))
    validate_plan_routes(
        AgentPlan(intent="transfer", steps=["inventory", "sales", "policy"])
    )
    validate_plan_routes(AgentPlan(intent="policy", steps=["policy"]))
    validate_plan_routes(AgentPlan(intent="clarify", steps=[]))


@pytest.mark.parametrize(
    "plan",
    [
        AgentPlan(intent="inventory", steps=["sales"]),
        AgentPlan(intent="inventory", steps=["inventory", "policy"]),
        AgentPlan(intent="policy", steps=["inventory"]),
        AgentPlan(intent="sales", steps=["policy"]),
        AgentPlan(intent="transfer", steps=["sales"]),
    ],
)
def test_unsupported_routes_rejected(plan: AgentPlan) -> None:
    with pytest.raises(PlanValidationError):
        validate_plan_routes(plan)


def test_duplicate_steps_rejected_by_schema() -> None:
    with pytest.raises(ValueError):
        AgentPlan(intent="sales", steps=["sales", "sales"])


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
            {"schema_version": 1, "intent": "nope", "steps": [], "summary": "bad"},
            {"schema_version": 1, "intent": "inventory", "steps": ["inventory"], "summary": "check stock"},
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
            {"schema_version": 1, "intent": "inventory", "steps": ["policy"], "summary": "wrong route"},
            {"schema_version": 1, "intent": "inventory", "steps": ["inventory"], "summary": "fixed"},
        ]
    )
    outcome = Planner(provider=provider, budget=RunBudget()).plan("risk?")
    assert outcome.repaired is True
    assert outcome.plan.steps == ["inventory"]


def test_planner_fails_after_one_repair() -> None:
    provider = FakeProvider(
        responses=[
            {"schema_version": 1, "intent": "nope", "steps": [], "summary": "bad"},
            {"schema_version": 1, "intent": "alsono", "steps": [], "summary": "bad2"},
        ]
    )
    with pytest.raises((ProviderOutputError, PlanValidationError)):
        Planner(provider=provider, budget=RunBudget()).plan("risk?")


def test_planner_respects_budget_before_calling_provider() -> None:
    provider = FakeProvider(responses=[{"schema_version": 1, "intent": "inventory", "steps": ["inventory"], "summary": "x"}])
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
