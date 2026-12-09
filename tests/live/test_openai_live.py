"""Opt-in live provider smoke (M2.1). Never runs in deterministic CI.

Run explicitly with a real key::

    RETAILOPS_OPENAI_API_KEY=... uv run pytest -m live -q
"""

import os

import pytest
from retailops.application.planning import AgentPlan
from retailops.providers.base import GenerationRequest
from retailops.providers.openai_provider import OpenAIProvider

pytestmark = pytest.mark.live


def test_openai_live_structured_plan_smoke() -> None:
    api_key = os.getenv("RETAILOPS_OPENAI_API_KEY")
    if not api_key:
        pytest.skip("RETAILOPS_OPENAI_API_KEY not set (live tests are opt-in)")

    provider = OpenAIProvider(
        model=os.getenv("RETAILOPS_LLM_MODEL", "gpt-4.1-mini"),
        api_key=api_key,
        base_url=os.getenv("RETAILOPS_OPENAI_BASE_URL") or None,
    )
    result = provider.generate(
        GenerationRequest(
            purpose="supervisor",
            user_prompt="Inventory risk for SKU-1042 at store IST-001",
            schema=AgentPlan,
        )
    )
    assert isinstance(result.parsed, AgentPlan)
    assert result.model_id
