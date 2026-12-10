"""Provider composition from Settings (fake default; OpenAI requires a key)."""

from retailops.config import Settings
from retailops.providers.base import ProviderError
from retailops.providers.fake import FakeProvider
from retailops.providers.openai_provider import OpenAIProvider


def get_provider(settings: Settings) -> FakeProvider | OpenAIProvider:
    if settings.llm_provider == "fake":
        return FakeProvider(responses=[])
    if settings.llm_provider == "ollama":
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
