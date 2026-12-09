"""Fake provider determinism (M2.1 RED)."""

import pytest
from pydantic import BaseModel

from retailops.providers.base import GenerationRequest
from retailops.providers.fake import FakeProvider


class _Out(BaseModel):
    value: int


def test_fake_provider_returns_scripted_validated_output() -> None:
    provider = FakeProvider(responses=[{"value": 3}])
    result = provider.generate(
        GenerationRequest(purpose="supervisor", user_prompt="plan", schema=_Out)
    )
    assert isinstance(result.parsed, _Out)
    assert result.parsed.value == 3
    assert result.model_id == "fake-model-1"
    assert result.usage is not None and result.usage.input_tokens > 0
    assert provider.calls == 1


def test_fake_provider_invalid_scripted_output_raises() -> None:
    from retailops.providers.base import ProviderOutputError

    provider = FakeProvider(responses=[{"wrong": 1}])
    with pytest.raises(ProviderOutputError):
        provider.generate(
            GenerationRequest(purpose="supervisor", user_prompt="plan", schema=_Out)
        )


def test_fake_provider_exhausted_queue_raises() -> None:
    from retailops.providers.base import ProviderError

    provider = FakeProvider(responses=[])
    with pytest.raises(ProviderError):
        provider.generate(
            GenerationRequest(purpose="supervisor", user_prompt="plan", schema=_Out)
        )


def test_fake_embedding_deterministic_and_normalised() -> None:
    provider = FakeProvider(responses=[], embedding_dimensions=8)
    first = provider.embed(["transfer policy"])
    second = provider.embed(["transfer policy"])
    other = provider.embed(["sales decline"])
    assert first.vectors == second.vectors
    assert first.vectors != other.vectors
    assert len(first.vectors[0]) == 8
    norm = sum(v * v for v in first.vectors[0]) ** 0.5
    assert norm == pytest.approx(1.0)
    assert first.dimensions == 8
