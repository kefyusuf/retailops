"""OpenAI reference adapter mapping tests with a stub client (M2.1 RED, no network)."""

from types import SimpleNamespace

import pytest
from pydantic import BaseModel
from retailops.providers.base import GenerationRequest, ProviderError
from retailops.providers.openai_provider import OpenAIProvider


class _Out(BaseModel):
    value: int


class _StubResponses:
    def __init__(self, mode: str) -> None:
        self.mode = mode
        self.calls = 0

    def parse(self, **kwargs):
        self.calls += 1
        if self.mode == "rate_limit":
            import httpx
            import openai

            http_response = httpx.Response(
                429,
                request=httpx.Request("POST", "https://api.openai.com/v1/responses"),
                json={"error": {"message": "rate limited"}},
            )
            raise openai.RateLimitError(
                "rate limited", response=http_response, body=None
            )
        return SimpleNamespace(
            parsed=_Out(value=7),
            model="gpt-test",
            usage=SimpleNamespace(input_tokens=11, output_tokens=4, total_tokens=15),
        )


class _StubEmbeddings:
    def create(self, **kwargs):
        return SimpleNamespace(
            data=[
                SimpleNamespace(index=0, embedding=[0.0, 1.0]),
                SimpleNamespace(index=1, embedding=[1.0, 0.0]),
            ],
            model="embed-test",
        )


class _StubClient:
    def __init__(self, mode: str = "ok") -> None:
        self.responses = _StubResponses(mode)
        self.embeddings = _StubEmbeddings()


def test_openai_adapter_maps_parsed_and_usage() -> None:
    provider = OpenAIProvider(
        client=_StubClient(), model="gpt-test", embedding_model="embed-test"
    )
    result = provider.generate(
        GenerationRequest(purpose="supervisor", user_prompt="plan", schema=_Out)
    )
    assert result.parsed.value == 7
    assert result.model_id == "gpt-test"
    assert result.usage is not None
    assert result.usage.input_tokens == 11
    assert result.usage.output_tokens == 4


def test_openai_adapter_embedding_maps_vectors() -> None:
    provider = OpenAIProvider(
        client=_StubClient(), model="gpt-test", embedding_model="embed-test"
    )
    result = provider.embed(["a", "b"])
    assert result.vectors == [[0.0, 1.0], [1.0, 0.0]]
    assert result.dimensions == 2


def test_factory_fake_default_and_openai_requires_key() -> None:
    from retailops.config import Settings
    from retailops.providers.factory import get_provider
    from retailops.providers.fake import FakeProvider

    assert isinstance(get_provider(Settings(environment="test")), FakeProvider)
    with pytest.raises(ProviderError):
        get_provider(Settings(environment="test", llm_provider="openai"))


def test_openai_adapter_rate_limit_is_retryable_provider_error() -> None:
    provider = OpenAIProvider(
        client=_StubClient("rate_limit"), model="gpt-test", embedding_model="embed-test"
    )
    with pytest.raises(ProviderError) as excinfo:
        provider.generate(
            GenerationRequest(purpose="supervisor", user_prompt="plan", schema=_Out)
        )
    assert excinfo.value.retryable is True
