"""DeepSeek adapter: real SDK over a mock HTTP transport (no network)."""

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import openai
import pytest
import yaml
from pydantic import SecretStr, ValidationError
from retailops.application.budget import RunBudget
from retailops.application.planning import AgentPlan, Planner
from retailops.config import Settings
from retailops.providers.base import (
    GenerationRequest,
    ProviderError,
    ProviderOutputError,
)
from retailops.providers.deepseek_provider import DeepSeekProvider
from retailops.providers.factory import get_embedding_provider, get_provider
from retailops.providers.fake import FakeProvider

KEY = "unit-test-deepseek-key"
PLAN = json.dumps(
    {"schema_version": 1, "intent": "inventory", "route": "inventory", "summary": "s"}
)
ROOT = Path(__file__).resolve().parents[2]


def _completion(content: str | None, finish_reason: str = "stop") -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "id": "c1",
            "object": "chat.completion",
            "created": 1,
            "model": "deepseek-flash",
            "choices": [
                {
                    "index": 0,
                    "finish_reason": finish_reason,
                    "message": {"role": "assistant", "content": content},
                }
            ],
            "usage": {"prompt_tokens": 21, "completion_tokens": 9, "total_tokens": 30},
        },
    )


def _provider(
    handler: Callable[[httpx.Request], httpx.Response],
) -> DeepSeekProvider:
    client = openai.OpenAI(
        api_key=KEY,
        base_url="https://api.deepseek.com",
        max_retries=0,
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )
    return DeepSeekProvider(client=client, model="deepseek-flash")


def _request() -> GenerationRequest:
    return GenerationRequest(
        purpose="supervisor",
        user_prompt="Inventory risk for SKU-1042 at IST-001",
        system_prompt="You plan retail operations.",
        schema=AgentPlan,
        max_output_tokens=256,
    )


def _settings(**overrides: Any) -> Settings:
    values: dict[str, Any] = {
        "environment": "test",
        "llm_provider": "deepseek",
        "embedding_provider": "fake",
        "deepseek_api_key": SecretStr(KEY),
    }
    return Settings(**(values | overrides))


def test_request_uses_json_object_with_the_schema_in_the_prompt() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return _completion(PLAN)

    result = _provider(handler).generate(_request())

    assert str(seen[0].url) == "https://api.deepseek.com/chat/completions"
    body = json.loads(seen[0].content)
    assert body["model"] == "deepseek-flash"
    assert body["response_format"] == {"type": "json_object"}
    assert body["thinking"] == {"type": "disabled"}
    assert body["temperature"] == 0
    assert body["max_tokens"] == 256
    system, user = body["messages"]
    assert system["role"] == "system"
    assert system["content"].startswith("You plan retail operations.")
    assert "JSON" in system["content"]
    assert json.dumps(AgentPlan.model_json_schema()) in system["content"]
    assert user == {"role": "user", "content": _request().user_prompt}

    assert isinstance(result.parsed, AgentPlan)
    assert result.parsed.route == "inventory"
    assert (result.provider, result.model_id) == ("deepseek", "deepseek-flash")
    assert result.usage is not None
    assert (result.usage.input_tokens, result.usage.output_tokens) == (21, 9)


@pytest.mark.parametrize(
    ("content", "finish_reason"),
    [
        (None, "stop"),
        ("   ", "stop"),
        ("not json", "stop"),
        ('{"intent": "inventory"}', "stop"),
        ('{"intent": "inven', "length"),
    ],
)
def test_unusable_answers_are_output_errors(
    content: str | None, finish_reason: str
) -> None:
    provider = _provider(lambda _: _completion(content, finish_reason))
    with pytest.raises(ProviderOutputError):
        provider.generate(_request())


def test_planner_repairs_once_after_a_blank_answer() -> None:
    answers = iter([_completion("  "), _completion(PLAN)])
    outcome = Planner(
        provider=_provider(lambda _: next(answers)), budget=RunBudget()
    ).plan("Inventory risk for SKU-1042 at IST-001")
    assert outcome.repaired is True
    assert outcome.plan.route == "inventory"


@pytest.mark.parametrize(
    ("status", "retryable"),
    [(400, False), (401, False), (402, False), (404, False), (429, True), (503, True)],
)
def test_http_errors_are_mapped_without_the_key(status: int, retryable: bool) -> None:
    provider = _provider(
        lambda _: httpx.Response(status, json={"error": {"message": f"bad key {KEY}"}})
    )
    with pytest.raises(ProviderError) as excinfo:
        provider.generate(_request())
    assert not isinstance(excinfo.value, ProviderOutputError)
    assert excinfo.value.retryable is retryable
    assert KEY not in str(excinfo.value)
    assert KEY not in excinfo.value.detail


def test_factory_builds_deepseek_from_its_own_settings() -> None:
    provider = get_provider(_settings(deepseek_model="deepseek-v4-pro"))
    assert isinstance(provider, DeepSeekProvider)
    assert provider.model == "deepseek-v4-pro"
    assert isinstance(get_embedding_provider(_settings()), FakeProvider)


@pytest.mark.parametrize("key", [None, SecretStr("")])
def test_missing_key_is_a_clear_configuration_error(key: SecretStr | None) -> None:
    with pytest.raises(ProviderError) as excinfo:
        get_provider(_settings(deepseek_api_key=key))
    assert excinfo.value.code == "PROVIDER_NOT_CONFIGURED"
    assert "RETAILOPS_DEEPSEEK_API_KEY" in str(excinfo.value)


def test_key_is_not_rendered_in_settings() -> None:
    assert KEY not in repr(_settings())


def test_deepseek_needs_a_separate_embedding_provider() -> None:
    with pytest.raises(ValidationError, match="RETAILOPS_EMBEDDING_PROVIDER"):
        _settings(embedding_provider=None)
    with pytest.raises(ValidationError):
        _settings(embedding_provider="deepseek")


def test_live_evaluation_accepts_deepseek_with_a_key_only() -> None:
    from retailops.evaluations.report import live_provider_config

    eligible, model_id, _, cost_is_zero = live_provider_config(_settings())
    assert (eligible, model_id, cost_is_zero) == (True, "deepseek-flash", False)
    assert live_provider_config(_settings(deepseek_api_key=None))[0] is False


def test_compose_can_select_deepseek_and_gives_the_key_to_the_worker_only() -> None:
    services = yaml.safe_load((ROOT / "compose.yaml").read_text(encoding="utf-8"))[
        "services"
    ]
    worker = services["worker"]["environment"]
    assert worker["RETAILOPS_LLM_PROVIDER"] == "${RETAILOPS_LLM_PROVIDER:-fake}"
    assert worker["RETAILOPS_DEEPSEEK_API_KEY"] == "${RETAILOPS_DEEPSEEK_API_KEY:-}"
    embedding = "${RETAILOPS_EMBEDDING_PROVIDER:-fake}"
    assert worker["RETAILOPS_EMBEDDING_PROVIDER"] == embedding
    # Ingestion (api) and retrieval (worker) must use the same embeddings.
    assert services["api"]["environment"]["RETAILOPS_EMBEDDING_PROVIDER"] == embedding
    for name, service in services.items():
        if name != "worker":
            assert "RETAILOPS_DEEPSEEK_API_KEY" not in (
                service.get("environment") or {}
            )
