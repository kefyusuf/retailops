"""Document ingestion/versioning on real PostgreSQL+pgvector (M3.1 RED)."""

import os
from pathlib import Path

import pytest
from retailops.application.principal import Principal
from retailops.domain.fixtures import load_fixtures
from retailops.infrastructure.app_models import AppBase, ChunkRow, DocumentRevisionRow
from retailops.providers.base import EmbeddingResult
from retailops.providers.fake import FakeProvider
from retailops.rag.ingestion import (
    ConflictError,
    EmbeddingProfile,
    IngestionService,
    StaleRevisionError,
)
from retailops.rag.manifest import load_manifest
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import sessionmaker

pytestmark = pytest.mark.integration

SCHEMA = "documents_test_schema"
ROOT = Path(__file__).resolve().parents[2]
ADMIN = Principal(user_id="admin", role="admin", regions=frozenset({"IST", "ANK"}))
ANALYST = Principal(user_id="analyst-ist", role="analyst", regions=frozenset({"IST"}))
PROFILE = EmbeddingProfile(
    profile_id="fake-8", model_id="fake-embedding-1", dimensions=8
)
DOC = b"# Transfer policy\n## Rules\nSame region only. Fifty units maximum.\n"


class FailingEmbeddingProvider:
    def embed(self, texts: list[str]) -> EmbeddingResult:
        raise RuntimeError("embedding endpoint exploded halfway")

    def generate(self, request):  # pragma: no cover - unused
        raise NotImplementedError


@pytest.fixture()
def env():
    url = os.getenv("TEST_DATABASE_URL") or os.getenv("RETAILOPS_DATABASE_URL") or ""
    if not url:
        if os.getenv("CI"):
            pytest.fail("TEST_DATABASE_URL/RETAILOPS_DATABASE_URL not set in CI")
        pytest.skip("TEST_DATABASE_URL not set")
    url = url.replace("postgresql://", "postgresql+psycopg://", 1)
    admin = create_engine(url)
    with admin.begin() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        conn.execute(text(f"DROP SCHEMA IF EXISTS {SCHEMA} CASCADE"))
        conn.execute(text(f"CREATE SCHEMA {SCHEMA}"))
    scoped = create_engine(
        url, connect_args={"options": f"-csearch_path={SCHEMA},public"}
    )
    AppBase.metadata.create_all(scoped, checkfirst=False)
    factory = sessionmaker(bind=scoped, expire_on_commit=False)
    yield factory
    with admin.begin() as conn:
        conn.execute(text(f"DROP SCHEMA IF EXISTS {SCHEMA} CASCADE"))
    scoped.dispose()
    admin.dispose()


def service(factory, provider=None) -> IngestionService:
    return IngestionService(
        factory,
        embedding_provider=provider
        or FakeProvider(responses=[], embedding_dimensions=8),
        profile=PROFILE,
    )


def _ingest(
    svc: IngestionService,
    data: bytes = DOC,
    *,
    revision: int = 1,
    activate: bool = False,
):
    return svc.ingest(
        ADMIN,
        document_id="POL-TRANSFER",
        policy_key="stock-transfer",
        revision=revision,
        content=data,
        title="Stock transfer policy",
        language="en",
        regions=["IST", "ANK"],
        roles=["analyst", "manager", "admin"],
        activate=activate,
    )


def test_ingest_and_activate(env) -> None:
    svc = service(env)
    result = _ingest(svc, activate=True)
    assert result.chunk_count >= 1
    assert result.status == "ACTIVE"
    assert not result.deduplicated

    with env() as session:
        chunks = session.scalars(select(ChunkRow)).all()
        assert chunks and len(chunks[0].embedding) == 8
        revision = session.get(DocumentRevisionRow, ("POL-TRANSFER", 1))
        assert revision is not None and revision.status == "ACTIVE"


def test_duplicate_ingest_deduplicated_and_conflict_on_changed_content(env) -> None:
    svc = service(env)
    _ingest(svc)
    again = _ingest(svc)
    assert again.deduplicated is True

    with pytest.raises(ConflictError):
        _ingest(svc, data=b"# Transfer policy\n## Rules\nChanged rules.\n")


def test_partial_embedding_failure_leaves_no_rows(env) -> None:
    svc = service(env, provider=FailingEmbeddingProvider())  # type: ignore[arg-type]
    with pytest.raises(RuntimeError):
        _ingest(svc)
    with env() as session:
        assert session.scalars(select(DocumentRevisionRow)).all() == []
        assert session.scalars(select(ChunkRow)).all() == []


def test_invalid_format_rejected(env) -> None:
    svc = service(env)
    with pytest.raises(Exception) as excinfo:
        _ingest(svc, data=b"\xff\xfe\x80bad")
    assert excinfo.type.__name__ == "InvalidDocumentError"


def test_stale_revision_cannot_displace_newer_active(env) -> None:
    svc = service(env)
    _ingest(svc, revision=1, activate=True)
    rev2 = b"# Transfer policy\n## Rules\nSame region only. Revised limits.\n"
    _ingest(svc, data=rev2, revision=2, activate=True)
    with pytest.raises(StaleRevisionError):
        svc.activate(ADMIN, "POL-TRANSFER", 1)
    with env() as session:
        active = session.scalars(
            select(DocumentRevisionRow).where(DocumentRevisionRow.status == "ACTIVE")
        ).all()
        assert [r.revision for r in active] == [2]


def test_non_admin_activation_denied(env) -> None:
    svc = service(env)
    _ingest(svc)
    with pytest.raises(PermissionError):
        svc.activate(ANALYST, "POL-TRANSFER", 1)


def test_documents_api_upload_and_scoped_listing(env) -> None:
    from fastapi.testclient import TestClient
    from retailops.api.app import create_app
    from retailops.config import Settings as AppSettings
    from retailops.infrastructure.seed import seed_users

    with env() as session:
        seed_users(
            session, load_fixtures(ROOT / "fixtures" / "retail").users, "pw-test"
        )
        session.commit()
    app = create_app(
        AppSettings(environment="test", auth_secret="test-secret"),
        session_factory=env,
        publish_dispatch=False,
    )
    client = TestClient(app)
    admin_token = client.post(
        "/auth/token", json={"user_id": "admin", "password": "pw-test"}
    ).json()["access_token"]
    analyst_token = client.post(
        "/auth/token", json={"user_id": "analyst-ank", "password": "pw-test"}
    ).json()["access_token"]

    uploaded = client.post(
        "/documents",
        headers={"Authorization": f"Bearer {admin_token}"},
        files={"file": ("transfer.md", DOC, "text/markdown")},
        data={
            "document_id": "POL-TRANSFER",
            "policy_key": "stock-transfer",
            "revision": "1",
            "title": "Stock transfer policy",
            "language": "en",
            "regions": "IST,ANK",
            "roles": "analyst,manager,admin",
            "activate": "true",
        },
    )
    assert uploaded.status_code == 202, uploaded.text
    assert uploaded.json()["status"] == "ACTIVE"

    forbidden = client.post(
        "/documents",
        headers={"Authorization": f"Bearer {analyst_token}"},
        files={"file": ("transfer.md", DOC, "text/markdown")},
        data={
            "document_id": "POL-TRANSFER",
            "policy_key": "stock-transfer",
            "revision": "1",
            "title": "Stock transfer policy",
        },
    )
    assert forbidden.status_code == 403

    listed = client.get(
        "/documents", headers={"Authorization": f"Bearer {analyst_token}"}
    )
    assert listed.status_code == 200
    assert [d["document_id"] for d in listed.json()] == ["POL-TRANSFER"]


def test_corpus_manifest_ingests_all_documents(env) -> None:
    manifest = load_manifest(ROOT / "fixtures" / "documents" / "manifest.json")
    assert 15 <= len(manifest) <= 25

    svc = service(env)
    report = svc.ingest_manifest(
        ADMIN, manifest, base_dir=ROOT / "fixtures" / "documents"
    )
    assert report.ingested == len(manifest)
    assert report.failed == 0

    with env() as session:
        active = session.scalars(
            select(DocumentRevisionRow).where(DocumentRevisionRow.status == "ACTIVE")
        ).all()
        assert len(active) == len(manifest)
        chunks = session.scalars(select(ChunkRow)).all()
        assert len(chunks) >= len(manifest)
