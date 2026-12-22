"""Provider composition from Settings.

Generation and embeddings compose independently (issue #49):
``get_provider`` builds the generation provider from ``llm_provider``;
``get_embedding_provider`` builds the embedding provider from
``embedding_provider`` (falling back to ``llm_provider`` when unset, so
single-provider setups behave exactly as before).
"""

from retailops.config import Settings
from retailops.providers.base import ProviderError
from retailops.providers.deepseek_provider import DeepSeekProvider
from retailops.providers.fake import FakeProvider
from retailops.providers.openai_provider import OpenAIProvider

ProviderName = str


def _build(name: ProviderName, settings: Settings) -> FakeProvider | OpenAIProvider:
    if name == "fake":
        return FakeProvider(responses=[])
    if name == "ollama":
        return OpenAIProvider(
            model=settings.ollama_model,
            embedding_model=settings.ollama_embedding_model,
            api_key="ollama",
            base_url=settings.ollama_base_url,
            provider_name="ollama",
        )
    api_key = (
        settings.openai_api_key.get_secret_value() if settings.openai_api_key else None
    )
    if not api_key:
        raise ProviderError(
            "PROVIDER_NOT_CONFIGURED",
            "RETAILOPS_OPENAI_API_KEY is required for the openai provider",
        )
    return OpenAIProvider(
        model=settings.llm_model,
        embedding_model=settings.embedding_model,
        api_key=api_key,
        base_url=settings.openai_base_url,
    )


def get_provider(
    settings: Settings,
) -> FakeProvider | OpenAIProvider | DeepSeekProvider:
    """Generation provider (planner/executor surface)."""
    if settings.llm_provider == "deepseek":
        key = settings.deepseek_api_key
        if key is None or not key.get_secret_value():
            raise ProviderError(
                "PROVIDER_NOT_CONFIGURED",
                "RETAILOPS_DEEPSEEK_API_KEY is required for the deepseek provider",
            )
        return DeepSeekProvider(
            model=settings.deepseek_model,
            api_key=key.get_secret_value(),
            base_url=settings.deepseek_base_url,
        )
    return _build(settings.llm_provider, settings)


def get_embedding_provider(settings: Settings) -> FakeProvider | OpenAIProvider:
    """Embedding provider (ingestion/retrieval surface)."""
    return _build(settings.embedding_provider or settings.llm_provider, settings)
