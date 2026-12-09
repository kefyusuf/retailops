"""Database smoke (M0.3): PostgreSQL reachable + pgvector extension functional.

Requires a migrated database. Set TEST_DATABASE_URL (or RETAILOPS_DATABASE_URL), e.g.::

    docker compose up -d postgres
    docker compose exec -T api alembic upgrade head
    TEST_DATABASE_URL=postgresql://retailops:<password>@127.0.0.1:5432/retailops \\
        uv run pytest -m integration

Without a URL the test is skipped (recorded BLOCKED in evidence, never counted PASS).
"""

import os

import psycopg
import pytest

pytestmark = pytest.mark.integration


def _database_url() -> str:
    url = os.getenv("TEST_DATABASE_URL") or os.getenv("RETAILOPS_DATABASE_URL") or ""
    return url.replace("postgresql+psycopg://", "postgresql://", 1)


def test_postgres_and_pgvector_extension_smoke() -> None:
    url = _database_url()
    if not url:
        # In CI (GitHub sets CI=true) a missing URL is a broken job, not a skip:
        # the integration job must never pass by skipping its only test.
        if os.getenv("CI"):
            pytest.fail("TEST_DATABASE_URL/RETAILOPS_DATABASE_URL not set in CI")
        pytest.skip(
            "TEST_DATABASE_URL not set (run docker compose up + alembic upgrade head first)"
        )

    with psycopg.connect(url, connect_timeout=5) as conn:
        assert conn.execute("SELECT 1").fetchone()[0] == 1

        extension = conn.execute(
            "SELECT 1 FROM pg_extension WHERE extname = 'vector'"
        ).fetchone()
        assert extension is not None, (
            "pgvector extension missing (run alembic upgrade head)"
        )

        distance = conn.execute(
            "SELECT '[1,2,3]'::vector <=> '[1,2,3]'::vector"
        ).fetchone()[0]
        assert distance == 0.0
