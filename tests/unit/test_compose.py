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
