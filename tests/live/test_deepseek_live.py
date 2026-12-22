"""Opt-in DeepSeek smoke (metered). Never runs in deterministic CI.

Set RETAILOPS_DEEPSEEK_API_KEY, then::

    uv run pytest -m live tests/live/test_deepseek_live.py -q -s
"""

import os

import pytest
from pydantic import SecretStr
from retailops.application.budget import RunBudget
from retailops.application.planning import Planner
from retailops.config import Settings
from retailops.providers.factory import get_provider

pytestmark = pytest.mark.live


def test_deepseek_live_plans_on_allowed_routes() -> None:
    api_key = os.getenv("RETAILOPS_DEEPSEEK_API_KEY")
    if not api_key:
        pytest.skip("RETAILOPS_DEEPSEEK_API_KEY not set (live tests are opt-in)")

    settings = Settings(
        environment="test",
        llm_provider="deepseek",
        embedding_provider="fake",
        deepseek_api_key=SecretStr(api_key),
    )
    budget = RunBudget()
    planner = Planner(provider=get_provider(settings), budget=budget)
    for text, intent in (
        ("Inventory risk for SKU-1042 at IST-001", "inventory"),
        ("Sales decline investigation for SKU-1042 at IST-001", "sales"),
        ("Transfer SKU-1042 from IST-002 to IST-001", "transfer"),
    ):
        assert planner.plan(text).plan.intent == intent
    print(
        f"\nmodel={settings.deepseek_model} calls={budget.generation_calls_used} "
        f"input_tokens={budget.input_tokens_used} "
        f"output_tokens={budget.output_tokens_used}"
    )
