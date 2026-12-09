"""Configuration validation tests: invalid config must be rejected (M0.2 RED/GREEN)."""

import pytest
from pydantic import ValidationError
from retailops.config import Settings


def test_defaults_are_local_demo_values() -> None:
    settings = Settings()

    assert settings.environment == "local"
    assert settings.host == "127.0.0.1"
    assert settings.port == 8000


def test_environment_from_env_var(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RETAILOPS_ENVIRONMENT", "test")
    monkeypatch.setenv("RETAILOPS_PORT", "9000")

    settings = Settings()

    assert settings.environment == "test"
    assert settings.port == 9000


@pytest.mark.parametrize(
    ("kwargs", "field"),
    [
        ({"environment": "staging"}, "environment"),
        ({"port": 0}, "port"),
        ({"port": 70000}, "port"),
        ({"log_level": "VERBOSE"}, "log_level"),
        ({"host": ""}, "host"),
    ],
)
def test_invalid_config_rejected(kwargs: dict[str, object], field: str) -> None:
    with pytest.raises(ValidationError) as excinfo:
        Settings(**kwargs)  # type: ignore[arg-type]

    assert field in {error["loc"][0] for error in excinfo.value.errors()}


def test_non_integer_port_env_var_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RETAILOPS_PORT", "not-a-port")

    with pytest.raises(ValidationError):
        Settings()
