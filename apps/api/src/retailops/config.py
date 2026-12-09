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
