"""Deterministic fake provider (mandatory for CI; no network, no randomness).

Scripted responses are consumed in order. An optional handler provides a
deterministic fallback (used by the local demo composition so supervisor
planning works without any live key — routing is keyword-based and clearly
fake, never presented as a model result).
"""

import hashlib
import math
from collections.abc import Callable, Sequence
from typing import Any

from pydantic import BaseModel, ValidationError

from retailops.providers.base import (
    EmbeddingResult,
    GenerationRequest,
    GenerationResult,
    ProviderError,
    ProviderOutputError,
    Usage,
)


def _estimate_tokens(text: str) -> int:
    return max(1, (len(text) + 3) // 4)


def _heuristic_plan(request: GenerationRequest) -> dict[str, Any] | None:
    """Keyword routing for plan-shaped schemas only (fake demo composition)."""
    if "intent" not in request.schema.model_fields:
        return None
    text = request.user_prompt.lower()
    if "policy" in text and "transfer" not in text:
        return {
            "schema_version": 1,
            "intent": "policy",
            "route": "policy",
            "summary": "Policy question (fake routing).",
        }
    if "transfer" in text:
        return {
            "schema_version": 1,
            "intent": "transfer",
            "route": "transfer_inventory_policy",
            "summary": "Transfer assessment (fake routing).",
        }
    if "sales" in text or "decline" in text:
        return {
            "schema_version": 1,
            "intent": "sales",
            "route": "sales",
            "summary": "Sales investigation (fake routing).",
        }
    if "inventory" in text or "stock" in text or "risk" in text:
        return {
            "schema_version": 1,
            "intent": "inventory",
            "route": "inventory",
            "summary": "Inventory risk (fake routing).",
        }
    return {
        "schema_version": 1,
        "intent": "clarify",
        "route": "none",
        "summary": "Unclear request (fake routing).",
    }


class FakeProvider:
    def __init__(
        self,
        responses: Sequence[object] = (),
        *,
        model_id: str = "fake-model-1",
        embedding_dimensions: int = 153,
        embedding_model_id: str = "fake-embedding-1",
        handler: Callable[[GenerationRequest], object | None] | None = None,
    ) -> None:
        self._queue: list[object] = list(responses)
        self._handler = handler or _heuristic_plan
        self.model_id = model_id
        self.embedding_model_id = embedding_model_id
        self.embedding_dimensions = embedding_dimensions
        self.calls = 0
        self.requests: list[GenerationRequest] = []

    def generate(self, request: GenerationRequest) -> GenerationResult:
        self.calls += 1
        self.requests.append(request)
        item: object = None
        if self._queue:
            item = self._queue.pop(0)
        elif self._handler is not None:
            item = self._handler(request)
        if item is None:
            raise ProviderError(
                "FAKE_QUEUE_EXHAUSTED", "fake provider has no scripted response"
            )
        if isinstance(item, Exception):
            raise item
        if isinstance(item, BaseModel):
            parsed = request.schema.model_validate(item.model_dump(mode="json"))
            raw_text = item.model_dump_json()
        else:
            raw_text = str(item)
            try:
                parsed = request.schema.model_validate(item)
            except ValidationError as exc:
                raise ProviderOutputError(
                    f"scripted output failed schema {request.schema.__name__}: {exc.errors()[0]['msg']}",
                    raw=item,
                ) from exc
        return GenerationResult(
            parsed=parsed,
            model_id=self.model_id,
            provider="fake",
            usage=Usage(
                input_tokens=_estimate_tokens(request.user_prompt),
                output_tokens=_estimate_tokens(raw_text),
            ),
            latency_ms=0,
            raw_text=raw_text,
        )

    def embed(self, texts: list[str]) -> EmbeddingResult:
        vectors: list[list[float]] = []
        for text in texts:
            values: list[float] = []
            block = 0
            while len(values) < self.embedding_dimensions:
                digest = hashlib.sha256(f"{text}:{block}".encode()).digest()
                for i in range(0, len(digest) - 1, 2):
                    if len(values) >= self.embedding_dimensions:
                        break
                    raw = int.from_bytes(digest[i : i + 2], "big")
                    values.append(raw / 32768.0 - 1.0)
                block += 1
            norm = math.sqrt(sum(v * v for v in values))
            if norm > 0:
                values = [v / norm for v in values]
            vectors.append(values)
        return EmbeddingResult(
            vectors=vectors,
            model_id=self.embedding_model_id,
            provider="fake",
            dimensions=self.embedding_dimensions,
        )
