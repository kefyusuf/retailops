"""OpenAI-compatible adapter (generation + embeddings, separate surfaces).

Generation prefers `chat.completions.parse` (structured JSON schema; verified
against Ollama's OpenAI-compatible endpoint, where `responses.parse` does not
enforce the schema) and falls back to `responses.parse` when the chat surface
is absent (404/attribute). The client is injectable for tests; no network call
happens unless generate/embed is invoked by composition code.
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
        provider_name: str = "openai",
    ) -> None:
        self.model = model
        self.embedding_model = embedding_model
        self.provider_name = provider_name
        if client is None:
            try:
                client = openai.OpenAI(api_key=api_key, base_url=base_url)
            except Exception as exc:
                raise ProviderError(
                    "PROVIDER_NOT_CONFIGURED", f"OpenAI client unavailable: {exc}"
                ) from exc
        self._client = client

    @staticmethod
    def _map_error(exc: Exception) -> ProviderError:
        if isinstance(exc, openai.RateLimitError):
            return ProviderError("RATE_LIMITED", str(exc), retryable=True)
        if isinstance(exc, (openai.APIConnectionError, openai.APITimeoutError)):
            return ProviderError("UPSTREAM_UNAVAILABLE", str(exc), retryable=True)
        if isinstance(exc, openai.APIStatusError):
            retryable = exc.status_code == 429 or exc.status_code >= 500
            return ProviderError(
                "UPSTREAM_ERROR",
                f"provider status {exc.status_code}",
                retryable=retryable,
            )
        return ProviderError("PROVIDER_ERROR", str(exc), retryable=False)

    def _generate_chat(
        self, request: GenerationRequest, started: float
    ) -> GenerationResult:
        messages: list[dict[str, str]] = []
        if request.system_prompt:
            messages.append({"role": "system", "content": request.system_prompt})
        messages.append({"role": "user", "content": request.user_prompt})
        try:
            # Temperature pinned at 0: routing is classification-like, and
            # local servers otherwise fall back to generation_config
            # defaults (measured 0.6 on vLLM AWQ) that can degenerate.
            chat_kwargs: dict[str, Any] = {"temperature": 0}
            if request.max_output_tokens is not None:
                chat_kwargs["max_tokens"] = request.max_output_tokens
            response = self._client.chat.completions.parse(
                model=self.model,
                messages=messages,
                response_format=request.schema,
                **chat_kwargs,
            )
        except ValidationError as exc:
            # SDK structured parse surfaces schema failures as pydantic
            # ValidationError (observed with local models); map to
            # ProviderOutputError so the planner repair attempt engages.
            raise ProviderOutputError(
                f"model output failed schema {request.schema.__name__}: {exc.errors()[0]['msg']}",
                raw=None,
            ) from exc
        message = response.choices[0].message
        parsed = getattr(message, "parsed", None)
        raw_text = getattr(message, "content", None)
        if parsed is None:
            try:
                parsed = request.schema.model_validate(json.loads(raw_text or ""))
            except (ValueError, ValidationError) as exc:
                raise ProviderOutputError(
                    f"model output failed schema {request.schema.__name__}",
                    raw=raw_text,
                ) from exc
        usage_obj = getattr(response, "usage", None)
        usage = (
            Usage(
                input_tokens=getattr(usage_obj, "prompt_tokens", None),
                output_tokens=getattr(usage_obj, "completion_tokens", None),
            )
            if usage_obj is not None
            else None
        )
        return GenerationResult(
            parsed=parsed,
            model_id=str(getattr(response, "model", None) or self.model),
            provider=self.provider_name,
            usage=usage,
            latency_ms=int((time.perf_counter() - started) * 1000),
            raw_text=raw_text,
        )

    def _generate_responses(
        self, request: GenerationRequest, started: float
    ) -> GenerationResult:
        messages: list[dict[str, str]] = []
        if request.system_prompt:
            messages.append({"role": "system", "content": request.system_prompt})
        messages.append({"role": "user", "content": request.user_prompt})
        responses_kwargs: dict[str, Any] = {"temperature": 0}
        if request.max_output_tokens is not None:
            responses_kwargs["max_output_tokens"] = request.max_output_tokens
        try:
            response = self._client.responses.parse(
                model=self.model,
                input=messages,
                text_format=request.schema,
                **responses_kwargs,
            )
        except ValidationError as exc:
            raise ProviderOutputError(
                f"model output failed schema {request.schema.__name__}: {exc.errors()[0]['msg']}",
                raw=None,
            ) from exc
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
        elif not isinstance(parsed, request.schema):
            try:
                parsed = request.schema.model_validate(parsed)
            except ValidationError as exc:
                raise ProviderOutputError(
                    f"model output failed schema {request.schema.__name__}", raw=parsed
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
            provider=self.provider_name,
            usage=usage,
            latency_ms=int((time.perf_counter() - started) * 1000),
            raw_text=raw_text,
        )

    def generate(self, request: GenerationRequest) -> GenerationResult:
        started = time.perf_counter()
        try:
            return self._generate_chat(request, started)
        except (AttributeError, openai.NotFoundError):
            pass  # chat surface absent on this endpoint — try responses
        except ProviderOutputError:
            raise
        except openai.LengthFinishReasonError as exc:
            raise ProviderOutputError(
                "model output truncated before completing the schema", raw=None
            ) from exc
        except openai.OpenAIError as exc:
            raise self._map_error(exc) from exc
        try:
            return self._generate_responses(request, started)
        except ProviderOutputError:
            raise
        except openai.LengthFinishReasonError as exc:
            raise ProviderOutputError(
                "model output truncated before completing the schema", raw=None
            ) from exc
        except openai.OpenAIError as exc:
            raise self._map_error(exc) from exc

    def embed(self, texts: list[str]) -> EmbeddingResult:
        try:
            response = self._client.embeddings.create(
                model=self.embedding_model, input=texts
            )
        except openai.OpenAIError as exc:
            raise (
                self._map_error(exc) if not isinstance(exc, ProviderError) else exc
            ) from exc
        items = sorted(response.data, key=lambda d: d.index)
        vectors = [[float(v) for v in item.embedding] for item in items]
        return EmbeddingResult(
            vectors=vectors,
            model_id=str(getattr(response, "model", None) or self.embedding_model),
            provider=self.provider_name,
            dimensions=len(vectors[0]) if vectors else 0,
        )
