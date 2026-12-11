"""OpenAI-compatible adapter mapping tests with a stub client (chat-first, no network)."""

from types import SimpleNamespace

import pytest
from pydantic import BaseModel
from retailops.providers.base import GenerationRequest, ProviderError
from retailops.providers.openai_provider import OpenAIProvider


class _Out(BaseModel):
    value: int


def _http_error(status: int, kind: str):
    import httpx
    import openai

    response = httpx.Response(
        status,
        request=httpx.Request("POST", "https://api.example/v1/chat/completions"),
        json={"error": {"message": kind}},
    )
    if kind == "rate_limit":
        return openai.RateLimitError("rate limited", response=response, body=None)
    return openai.NotFoundError("not found", response=response, body=None)


class _StubChatCompletions:
    def __init__(self, mode: str) -> None:
        self.mode = mode
        self.calls = 0
        self.last_kwargs: dict = {}

    def parse(self, **kwargs):
        self.calls += 1
        self.last_kwargs = kwargs
        if self.mode == "invalid_output":
            from pydantic import ValidationError

            try:
                _Out.model_validate({"value": "not-an-int"})
            except ValidationError as exc:
                raise exc
        if self.mode == "rate_limit":
            raise _http_error(429, "rate_limit")
        if self.mode == "chat_404":
            raise _http_error(404, "not_found")
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(parsed=_Out(value=7)))],
            model="gpt-test",
            usage=SimpleNamespace(
                prompt_tokens=11, completion_tokens=4, total_tokens=15
            ),
        )


class _StubResponses:
    def __init__(self, mode: str) -> None:
        self.mode = mode
        self.calls = 0

    def parse(self, **kwargs):
        self.calls += 1
        return SimpleNamespace(
            output_parsed=_Out(value=9),
            model="gpt-test",
            usage=SimpleNamespace(input_tokens=3, output_tokens=2, total_tokens=5),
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
        self.chat = SimpleNamespace(completions=_StubChatCompletions(mode))
        self.responses = _StubResponses(mode)
        self.embeddings = _StubEmbeddings()


def test_chat_adapter_maps_parsed_and_usage() -> None:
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


def test_chat_404_falls_back_to_responses() -> None:
    client = _StubClient("chat_404")
    provider = OpenAIProvider(
        client=client, model="gpt-test", embedding_model="embed-test"
    )
    result = provider.generate(
        GenerationRequest(purpose="supervisor", user_prompt="plan", schema=_Out)
    )
    assert result.parsed.value == 9
    assert client.chat.completions.calls == 1
    assert client.responses.calls == 1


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


def test_factory_ollama_is_keyless_local_provider() -> None:
    from retailops.config import Settings
    from retailops.providers.factory import get_provider

    provider = get_provider(Settings(environment="test", llm_provider="ollama"))
    assert provider.provider_name == "ollama"
    assert provider.model == "qwen3:8b"
    assert provider.embedding_model == "nomic-embed-text"


def test_adapter_sends_zero_temperature_and_output_cap() -> None:
    # Deterministic routing: temperature must be pinned (a local server's
    # generation_config default of 0.6 was measured degenerating into an
    # 8192-token loop on vLLM), and the caller's output cap must be wired.
    client = _StubClient()
    provider = OpenAIProvider(
        client=client, model="gpt-test", embedding_model="embed-test"
    )
    provider.generate(
        GenerationRequest(
            purpose="supervisor",
            user_prompt="plan",
            schema=_Out,
            max_output_tokens=256,
        )
    )
    kwargs = client.chat.completions.last_kwargs
    assert kwargs.get("temperature") == 0
    assert kwargs.get("max_tokens") == 256


def test_chat_schema_validation_error_becomes_provider_output_error() -> None:
    # Ollama/local models can emit schema-invalid structured output; the SDK
    # surfaces pydantic ValidationError from parse(). The adapter must map it
    # to ProviderOutputError so the planner's single repair attempt engages.
    from retailops.providers.base import ProviderOutputError

    provider = OpenAIProvider(
        client=_StubClient("invalid_output"),
        model="gpt-test",
        embedding_model="embed-test",
    )
    with pytest.raises(ProviderOutputError):
        provider.generate(
            GenerationRequest(purpose="supervisor", user_prompt="plan", schema=_Out)
        )


def test_factory_split_generation_openai_embeddings_ollama() -> None:
    # Issue #49: generation and embeddings compose independently — e.g.
    # vLLM (OpenAI-compatible) for planning + Ollama nomic for embeddings.
    from pydantic import SecretStr

    from retailops.config import Settings
    from retailops.providers.factory import get_embedding_provider, get_provider

    settings = Settings(
        environment="test",
        llm_provider="openai",
        openai_api_key=SecretStr("dummy-local"),
        openai_base_url="http://127.0.0.1:8002/v1",
        llm_model="Qwen/Qwen3-8B-AWQ",
        embedding_provider="ollama",
    )
    generation = get_provider(settings)
    assert generation.provider_name == "openai"
    assert generation.model == "Qwen/Qwen3-8B-AWQ"
    embedding = get_embedding_provider(settings)
    assert embedding.provider_name == "ollama"
    assert embedding.embedding_model == "nomic-embed-text"


def test_factory_embedding_provider_defaults_follow_generation() -> None:
    from retailops.config import Settings
    from retailops.providers.factory import get_embedding_provider
    from retailops.providers.fake import FakeProvider

    assert isinstance(
        get_embedding_provider(Settings(environment="test")), FakeProvider
    )
    ollama_embedding = get_embedding_provider(
        Settings(environment="test", llm_provider="ollama")
    )
    assert ollama_embedding.provider_name == "ollama"


def test_default_profile_split_uses_embedding_provider() -> None:
    from pydantic import SecretStr

    from retailops.config import Settings
    from retailops.rag.ingestion import default_profile

    split = default_profile(
        Settings(
            environment="test",
            llm_provider="openai",
            openai_api_key=SecretStr("dummy-local"),
            embedding_provider="ollama",
        )
    )
    assert split.profile_id == "ollama:nomic-embed-text"
    assert split.dimensions == 768
    default = default_profile(Settings(environment="test"))
    assert default.profile_id == "fake-153"


def test_openai_adapter_rate_limit_is_retryable_provider_error() -> None:
    provider = OpenAIProvider(
        client=_StubClient("rate_limit"), model="gpt-test", embedding_model="embed-test"
    )
    with pytest.raises(ProviderError) as excinfo:
        provider.generate(
            GenerationRequest(purpose="supervisor", user_prompt="plan", schema=_Out)
        )
    assert excinfo.value.retryable is True
