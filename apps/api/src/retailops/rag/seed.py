"""Seed the synthetic policy corpus (explicit CLI, M3.1).

Usage::

    uv run python -m retailops.rag.seed

Reads RETAILOPS_DATABASE_URL and fixtures/documents/manifest.json; the acting
principal is a synthetic admin (seeding is an operator action, not a request).
"""

import os
import sys
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from retailops.application.principal import Principal
from retailops.config import Settings
from retailops.infrastructure.app_models import AppBase
from retailops.providers.factory import get_embedding_provider
from retailops.rag.ingestion import IngestionService, default_profile
from retailops.rag.manifest import load_manifest


def main() -> int:
    settings = Settings()
    if settings.database_url is None:
        print("RETAILOPS_DATABASE_URL is not set", file=sys.stderr)
        return 2
    base_dir = Path(os.getenv("RETAILOPS_DOCUMENTS_DIR", "fixtures/documents"))
    entries = load_manifest(base_dir / "manifest.json")
    url = settings.database_url.get_secret_value().replace(
        "postgresql://", "postgresql+psycopg://", 1
    )
    engine = create_engine(url, pool_pre_ping=True)
    AppBase.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    provider = get_embedding_provider(settings)
    service = IngestionService(
        factory, embedding_provider=provider, profile=default_profile(settings)
    )
    actor = Principal(
        user_id="system-seed", role="admin", regions=frozenset({"IST", "ANK"})
    )
    report = service.ingest_manifest(actor, entries, base_dir=base_dir)
    print(f"ingested={report.ingested} failed={report.failed}")
    for failure in report.failures:
        print(f"FAILED {failure}", file=sys.stderr)
    return 0 if report.failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
