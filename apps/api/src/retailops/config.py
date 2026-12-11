"""Runtime configuration.

Validated at startup via pydantic-settings (framework-native FastAPI/Pydantic v2
pattern). Invalid values raise ``ValidationError`` before the app serves traffic;
the process must fail closed rather than start with unsafe configuration.
"""

from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

Environment = Literal["local", "test"]
LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]


class Settings(BaseSettings):
    """Environment-driven settings (prefix ``RETAILOPS_``)."""

    model_config = SettingsConfigDict(env_prefix="RETAILOPS_")

    environment: Environment = "local"
    host: str = Field(default="127.0.0.1", min_length=1)
    port: int = Field(default=8000, ge=1, le=65535)
    log_level: LogLevel = "INFO"
    # PostgreSQL URL (postgresql+psycopg://...). SecretStr so it is never rendered
    # into logs/reprs. Unset in unit contexts: /health/ready then reports 503.
    database_url: SecretStr | None = None
    # Bearer-token HMAC secret (required whenever auth endpoints are used).
    auth_secret: SecretStr | None = None
    token_ttl_minutes: int = Field(default=60, ge=1, le=1440)
    # Mock ERP base URL for server-side store/region resolution and tool reads.
    mock_erp_url: str = "http://127.0.0.1:8010"
    # LLM provider composition (fake is deterministic and keyless; openai is the
    # measured reference adapter). Model names are deployment config, not code.
    llm_provider: Literal["fake", "openai", "ollama"] = "fake"
    # Embedding composition is independent (issue #49): None follows
    # llm_provider; set explicitly for mixed setups (e.g. vLLM generation
    # via OpenAI-compatible endpoint + Ollama nomic embeddings).
    embedding_provider: Literal["fake", "openai", "ollama"] | None = None
    llm_model: str = "gpt-4.1-mini"
    embedding_model: str = "text-embedding-3-small"
    openai_api_key: SecretStr | None = None
    openai_base_url: str | None = None
    # Local Ollama (OpenAI-compatible endpoint; keyless by design).
    ollama_base_url: str = "http://127.0.0.1:11434/v1"
    ollama_model: str = "qwen3:8b"
    ollama_embedding_model: str = "nomic-embed-text"
    # Celery broker (Redis). Broker is transport only; PostgreSQL remains truth.
    redis_url: str = "redis://127.0.0.1:6379/0"
    # OpenTelemetry export (empty = no-op local providers; see telemetry profile).
    otel_exporter_endpoint: str | None = None
    otel_service_name: str = "retailops-ai"
    otel_console_exporter: bool = False
    evaluations_report_dir: str = "evaluations/reports"
