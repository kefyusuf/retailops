"""Rules for the local Compose stack that a config check does not catch."""

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]


def test_postgres_does_not_run_as_pid_1() -> None:
    # Issue #93: a health check that times out leaves its pg_isready to PID 1. If
    # that is PostgreSQL, it takes the exit for a crash and restarts the database.
    services = yaml.safe_load((ROOT / "compose.yaml").read_text(encoding="utf-8"))[
        "services"
    ]
    assert services["postgres"].get("init") is True


def test_every_core_service_comes_back_after_a_docker_restart() -> None:
    # Services behind a profile are optional and started by hand.
    services = yaml.safe_load((ROOT / "compose.yaml").read_text(encoding="utf-8"))[
        "services"
    ]
    core = {name: s for name, s in services.items() if "profiles" not in s}
    assert "web" in core
    for name, service in core.items():
        assert service.get("restart") == "unless-stopped", name
