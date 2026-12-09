"""Provider-neutral generation/embedding contracts.

Providers validate structured output against the caller's schema and raise
``ProviderOutputError`` for invalid model output (eligible for one planner
repair) vs ``ProviderError`` for transport/config failures.
"""

from dataclasses import dataclass
from typing import Protocol

from pydantic import BaseModel


@dataclass(frozen=True, slots=True)
class Usage:
    input_tokens: int | None
    output_tokens: int | None


@dataclass(frozen=True, slots=True)
class GenerationRequest:
    purpose: str
    user_prompt: str
    schema: type[BaseModel]
    system_prompt: str | None = None
    max_output_tokens: int | None = None


@dataclass(frozen=True, slots=True)
class GenerationResult:
    parsed: BaseModel
    model_id: str
    provider: str
    usage: Usage | None
    latency_ms: int
    raw_text: str | None = None


@dataclass(frozen=True, slots=True)
class EmbeddingResult:
    vectors: list[list[float]]
    model_id: str
    provider: str
    dimensions: int


class ProviderError(Exception):
    def __init__(self, code: str, detail: str = "", *, retryable: bool = False) -> None:
        super().__init__(detail or code)
        self.code = code
        self.detail = detail
        self.retryable = retryable


class ProviderOutputError(ProviderError):
    """Model output failed schema validation; planner may repair once."""

    def __init__(self, detail: str, *, raw: object = None) -> None:
        super().__init__("INVALID_MODEL_OUTPUT", detail, retryable=False)
        self.raw = raw


class GenerationProvider(Protocol):
    def generate(self, request: GenerationRequest) -> GenerationResult: ...


class EmbeddingProvider(Protocol):
    def embed(self, texts: list[str]) -> EmbeddingResult: ...
