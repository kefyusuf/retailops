"""Opt-in local Ollama smoke (M6.2 follow-up). Never runs in deterministic CI.

Requires a running Ollama server with the configured models pulled, e.g.::

    ollama pull qwen3:8b && ollama pull nomic-embed-text
    RETAILOPS_LLM_PROVIDER=ollama uv run pytest -m live tests/live/test_ollama_live.py -q

Skips cleanly when the server or models are unavailable.
"""

import os

import httpx
import pytest
from retailops.application.planning import AgentPlan
from retailops.config import Settings
from retailops.providers.base import GenerationRequest
from retailops.providers.factory import get_provider

pytestmark = pytest.mark.live


def _ollama_ready(model: str) -> bool:
    try:
        response = httpx.get(
            os.getenv(
                "RETAILOPS_OLLAMA_BASE_URL", "http://127.0.0.1:11434/v1"
            ).removesuffix("/v1")
            + "/api/tags",
            timeout=5,
        )
        names = {m["name"] for m in response.json().get("models", [])}
    except Exception:
        return False
    return model in names or f"{model}:latest" in names


def test_ollama_structured_plan_and_embedding_smoke() -> None:
    settings = Settings(
        environment="test",
        llm_provider="ollama",
        ollama_model=os.getenv("RETAILOPS_OLLAMA_MODEL", "qwen3:8b"),
        ollama_embedding_model=os.getenv(
            "RETAILOPS_OLLAMA_EMBEDDING_MODEL", "nomic-embed-text"
        ),
        ollama_base_url=os.getenv(
            "RETAILOPS_OLLAMA_BASE_URL", "http://127.0.0.1:11434/v1"
        ),
    )
    if not _ollama_ready(settings.ollama_model):
        pytest.skip("ollama server/model not available (opt-in live test)")

    provider = get_provider(settings)
    result = provider.generate(
        GenerationRequest(
            purpose="supervisor",
            user_prompt="Inventory risk for SKU-1042 at IST-001",
            schema=AgentPlan,
        )
    )
    assert isinstance(result.parsed, AgentPlan)
    assert result.provider == "ollama"

    embedded = provider.embed(["transfer policy fifty units"])
    assert embedded.dimensions == 768
    assert embedded.provider == "ollama"
