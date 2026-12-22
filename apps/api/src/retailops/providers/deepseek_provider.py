"""DeepSeek adapter (generation only, opt-in).

DeepSeek speaks the OpenAI chat protocol but documents only the ``text`` and
``json_object`` response formats, so the schema travels in the prompt and the
answer is validated here. DeepSeek lists no embeddings endpoint.
"""

import json
import time
from typing import Any

import openai
from pydantic import ValidationError

from retailops.providers.base import (
    GenerationRequest,
    GenerationResult,
    ProviderError,
    ProviderOutputError,
    Usage,
)

# The SDK default is 10 minutes; a run may take 120 s in total.
REQUEST_TIMEOUT_SECONDS = 30.0


class DeepSeekProvider:
    provider_name = "deepseek"

    def __init__(
        self,
        *,
        model: str,
        client: Any = None,
        api_key: str | None = None,
        base_url: str | None = None,
    ) -> None:
        self.model = model
        self._client = client or openai.OpenAI(
            api_key=api_key,
            base_url=base_url,
            timeout=REQUEST_TIMEOUT_SECONDS,
            max_retries=1,
        )

    def generate(self, request: GenerationRequest) -> GenerationResult:
        started = time.perf_counter()
        instruction = (
            "Answer with one JSON object that matches this JSON schema, "
            f"and nothing else: {json.dumps(request.schema.model_json_schema())}"
        )
        system = "\n\n".join(filter(None, [request.system_prompt, instruction]))
        kwargs: dict[str, Any] = {}
        if request.max_output_tokens is not None:
            kwargs["max_tokens"] = request.max_output_tokens
        try:
            response = self._client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": request.user_prompt},
                ],
                response_format={"type": "json_object"},
                temperature=0,
                # Thinking is on by default, is billed as output and would eat
                # the output cap; planning is a short classification.
                extra_body={"thinking": {"type": "disabled"}},
                **kwargs,
            )
        except openai.APIStatusError as exc:
            # The response body is left out: it can echo request details.
            raise ProviderError(
                "RATE_LIMITED" if exc.status_code == 429 else "UPSTREAM_ERROR",
                f"deepseek status {exc.status_code}",
                retryable=exc.status_code == 429 or exc.status_code >= 500,
            ) from exc
        except openai.APIConnectionError as exc:
            raise ProviderError(
                "UPSTREAM_UNAVAILABLE", "deepseek is unreachable", retryable=True
            ) from exc
        except openai.OpenAIError as exc:
            raise ProviderError("PROVIDER_ERROR", type(exc).__name__) from exc

        choice = response.choices[0]
        raw_text = choice.message.content
        if choice.finish_reason == "length":
            raise ProviderOutputError(
                "model output truncated before completing the schema", raw=raw_text
            )
        # DeepSeek can return blank content instead of invalid JSON.
        if not (raw_text or "").strip():
            raise ProviderOutputError("model output was empty", raw=raw_text)
        try:
            parsed = request.schema.model_validate_json(raw_text)
        except ValidationError as exc:
            error = exc.errors()[0]
            where = ".".join(str(part) for part in error["loc"])
            raise ProviderOutputError(
                f"model output failed schema {request.schema.__name__}: "
                f"{where} {error['msg']}",
                raw=raw_text,
            ) from exc
        usage = response.usage
        return GenerationResult(
            parsed=parsed,
            model_id=response.model or self.model,
            provider=self.provider_name,
            usage=Usage(usage.prompt_tokens, usage.completion_tokens)
            if usage is not None
            else None,
            latency_ms=int((time.perf_counter() - started) * 1000),
            raw_text=raw_text,
        )
