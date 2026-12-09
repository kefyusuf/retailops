"""OpenAI reference adapter (generation + embeddings, separate surfaces).

Uses the SDK's structured-output parsing (`responses.parse` with a Pydantic
schema). The client is injectable for tests; no network call happens unless
``generate``/``embed`` is invoked by composition code with a real client.
"""

import json
import time
from typing import Any

import openai
from pydantic import ValidationError

from retailops.providers.base import (
    EmbeddingResult,
    GenerationRequest,
    GenerationResult,
    ProviderError,
    ProviderOutputError,
    Usage,
)


class OpenAIProvider:
    def __init__(
        self,
        *,
        client: Any = None,
        model: str = "gpt-4.1-mini",
        embedding_model: str = "text-embedding-3-small",
        api_key: str | None = None,
        base_url: str | None = None,
    ) -> None:
        self.model = model
        self.embedding_model = embedding_model
        if client is None:
            try:
                client = openai.OpenAI(api_key=api_key, base_url=base_url)
            except Exception as exc:
                raise ProviderError(
                    "PROVIDER_NOT_CONFIGURED", f"OpenAI client unavailable: {exc}"
                ) from exc
        self._client = client

    def generate(self, request: GenerationRequest) -> GenerationResult:
        started = time.perf_counter()
        messages: list[dict[str, str]] = []
        if request.system_prompt:
            messages.append({"role": "system", "content": request.system_prompt})
        messages.append({"role": "user", "content": request.user_prompt})
        try:
            response = self._client.responses.parse(
                model=self.model,
                input=messages,
                text_format=request.schema,
            )
        except openai.RateLimitError as exc:
            raise ProviderError("RATE_LIMITED", str(exc), retryable=True) from exc
        except (openai.APIConnectionError, openai.APITimeoutError) as exc:
            raise ProviderError(
                "UPSTREAM_UNAVAILABLE", str(exc), retryable=True
            ) from exc
        except openai.APIStatusError as exc:
            retryable = exc.status_code == 429 or exc.status_code >= 500
            raise ProviderError(
                "UPSTREAM_ERROR",
                f"OpenAI status {exc.status_code}",
                retryable=retryable,
            ) from exc
        except openai.OpenAIError as exc:
            raise ProviderError("PROVIDER_ERROR", str(exc), retryable=False) from exc

        parsed = getattr(response, "output_parsed", None) or getattr(
            response, "parsed", None
        )
        raw_text = getattr(response, "output_text", None)
        if parsed is None:
            try:
                parsed = request.schema.model_validate(json.loads(raw_text or ""))
            except (ValueError, ValidationError) as exc:
                raise ProviderOutputError(
                    f"model output failed schema {request.schema.__name__}",
                    raw=raw_text,
                ) from exc
            raw_text = raw_text or parsed.model_dump_json()
        elif not isinstance(parsed, request.schema):
            try:
                parsed = request.schema.model_validate(parsed)
            except ValidationError as exc:
                raise ProviderOutputError(
                    f"model output failed schema {request.schema.__name__}",
                    raw=parsed,
                ) from exc

        usage_obj = getattr(response, "usage", None)
        usage = (
            Usage(
                input_tokens=getattr(usage_obj, "input_tokens", None),
                output_tokens=getattr(usage_obj, "output_tokens", None),
            )
            if usage_obj is not None
            else None
        )
        return GenerationResult(
            parsed=parsed,
            model_id=str(getattr(response, "model", None) or self.model),
            provider="openai",
            usage=usage,
            latency_ms=int((time.perf_counter() - started) * 1000),
            raw_text=raw_text,
        )

    def embed(self, texts: list[str]) -> EmbeddingResult:
        try:
            response = self._client.embeddings.create(
                model=self.embedding_model, input=texts
            )
        except openai.RateLimitError as exc:
            raise ProviderError("RATE_LIMITED", str(exc), retryable=True) from exc
        except openai.OpenAIError as exc:
            raise ProviderError("PROVIDER_ERROR", str(exc), retryable=False) from exc
        items = sorted(response.data, key=lambda d: d.index)
        vectors = [[float(v) for v in item.embedding] for item in items]
        return EmbeddingResult(
            vectors=vectors,
            model_id=str(getattr(response, "model", None) or self.embedding_model),
            provider="openai",
            dimensions=len(vectors[0]) if vectors else 0,
        )
