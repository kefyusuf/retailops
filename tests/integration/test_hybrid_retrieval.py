"""Hybrid retrieval (FTS + cosine RRF) on real PostgreSQL/pgvector (M3.2 RED)."""

import os
from pathlib import Path

import pytest
from retailops.application.principal import Principal
from retailops.infrastructure.app_models import AppBase
from retailops.providers.fake import FakeProvider
from retailops.rag.ingestion import EmbeddingProfile, IngestionService
from retailops.rag.manifest import load_manifest
from retailops.rag.retrieval import RetrievalService, measure_recall_at_5
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

pytestmark = pytest.mark.integration

SCHEMA = "retrieval_test_schema"
ROOT = Path(__file__).resolve().parents[2]
ADMIN = Principal(user_id="admin", role="admin", regions=frozenset({"IST", "ANK"}))
IST_ANALYST = Principal(
    user_id="analyst-ist", role="analyst", regions=frozenset({"IST"})
)
ANK_ANALYST = Principal(
    user_id="analyst-ank", role="analyst", regions=frozenset({"ANK"})
)
PROFILE = EmbeddingProfile(
    profile_id="fake-8", model_id="fake-embedding-1", dimensions=8
)


@pytest.fixture(scope="module")
def corpus():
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
    provider = FakeProvider(responses=[], embedding_dimensions=8)
    ingestion = IngestionService(factory, embedding_provider=provider, profile=PROFILE)
    manifest = load_manifest(ROOT / "fixtures" / "documents" / "manifest.json")
    report = ingestion.ingest_manifest(
        ADMIN, manifest, base_dir=ROOT / "fixtures" / "documents"
    )
    assert report.failed == 0, report.failures
    retrieval = RetrievalService(factory, embedding_provider=provider, profile=PROFILE)
    yield factory, ingestion, retrieval
    with admin.begin() as conn:
        conn.execute(text(f"DROP SCHEMA IF EXISTS {SCHEMA} CASCADE"))
    scoped.dispose()
    admin.dispose()


def test_seeded_query_returns_citation(corpus) -> None:
    _, _, retrieval = corpus
    result = retrieval.search(IST_ANALYST, "transfer fifty units same region", top_k=5)
    assert not result.abstained
    assert result.citations
    top = result.citations[0]
    assert top.document_id in {"POL-TRANSFER", "POL-TRANSFER-LIMITS"}
    assert top.revision == 1
    assert top.chunk_id and top.anchor.startswith("L")
    assert top.content_sha256


def test_tangential_chunks_filtered_gold_retained(corpus) -> None:
    # Issue #41 regression: POL-TRANSFER-LIMITS / POL-RESERVE share query
    # vocabulary but their chunks rank lower (ts_rank) and scatter terms
    # across sentences; only the gold eligibility chunk must be cited.
    _, _, retrieval = corpus
    result = retrieval.search(IST_ANALYST, "transfer limit 50 units", top_k=5)
    assert not result.abstained
    doc_ids = {c.document_id for c in result.citations}
    assert doc_ids == {"POL-TRANSFER"}, result.citations


def test_demo_style_transfer_query_not_abstained(corpus) -> None:
    # Regression (Playwright UC-03): natural demo text has many entity
    # tokens absent from policy chunks ("SKU-1042", "IST-002"...). An
    # absolute majority-coverage bar filtered the gold chunk -> policy
    # abstention -> no proposal was ever created.
    _, _, retrieval = corpus
    result = retrieval.search(
        IST_ANALYST, "Transfer SKU-1042 from IST-002 to IST-001", top_k=5
    )
    assert not result.abstained, result.abstain_reason
    assert "POL-TRANSFER" in {c.document_id for c in result.citations}


def test_authority_tie_band_prefers_canonical_document(corpus) -> None:
    # Issue #41 authority rule: within the relevance tie band, the
    # canonical document for the inferred topic wins; tangential
    # restatements from supporting docs are dropped.
    _, _, retrieval = corpus
    reserve_case = retrieval.search(
        IST_ANALYST, "stock transfer source reserve seven days", top_k=5
    )
    assert not reserve_case.abstained
    assert {c.document_id for c in reserve_case.citations} == {"POL-TRANSFER"}
    sales_case = retrieval.search(
        IST_ANALYST, "compare equal complete periods sales", top_k=5
    )
    assert not sales_case.abstained
    assert {c.document_id for c in sales_case.citations} == {"POL-SALES"}


def test_turkish_query_matches_turkish_document(corpus) -> None:
    _, _, retrieval = corpus
    result = retrieval.search(IST_ANALYST, "depo transferi kaynak magaza", top_k=5)
    doc_ids = {c.document_id for c in result.citations}
    assert "POL-DEPO-TR" in doc_ids


def test_cross_scope_retrieval_abstains(corpus) -> None:
    _, _, retrieval = corpus
    # POL-COUNT is IST-only; an ANK analyst must not retrieve it.
    result = retrieval.search(ANK_ANALYST, "inventory counting cycle counts", top_k=5)
    assert "POL-COUNT" not in {c.document_id for c in result.citations}
    # Role scope: POL-AUDIT roles are admin/auditor/manager — analyst gets nothing from it.
    audit = retrieval.search(IST_ANALYST, "audit evidence retention", top_k=5)
    assert "POL-AUDIT" not in {c.document_id for c in audit.citations}


def test_recall_at_5_baseline(corpus) -> None:
    _, _, retrieval = corpus
    labeled = [
        ("transfer fifty units same region", IST_ANALYST, {"POL-TRANSFER"}),
        ("inventory counting cycle counts", IST_ANALYST, {"POL-COUNT"}),
        ("depo transferi", IST_ANALYST, {"POL-DEPO-TR"}),
        ("sales decline twenty percent", IST_ANALYST, {"POL-SALES"}),
        ("integer minor units kurus money", IST_ANALYST, {"POL-CURRENCY"}),
    ]
    report = measure_recall_at_5(retrieval, labeled, top_k=5)
    assert report.measured_queries == len(labeled)
    assert report.recall_at_5 >= 0.8, report.per_query


def test_stale_revision_chunks_never_retrieved(corpus) -> None:
    _, ingestion, retrieval = corpus
    rev1 = b"# Transfer policy\n## Rules\nUnique stale phrase zqxwv never repeated.\n"
    rev2 = b"# Transfer policy\n## Rules\nFresh replacement wording about regions.\n"
    ingestion.ingest(
        ADMIN,
        document_id="POL-TRANSFER",
        policy_key="stock-transfer",
        revision=2,
        content=rev1,
        title="Stock transfer policy",
        language="en",
        regions=["IST", "ANK"],
        roles=["analyst", "manager", "admin"],
        activate=True,
    )
    ingestion.ingest(
        ADMIN,
        document_id="POL-TRANSFER",
        policy_key="stock-transfer",
        revision=3,
        content=rev2,
        title="Stock transfer policy",
        language="en",
        regions=["IST", "ANK"],
        roles=["analyst", "manager", "admin"],
        activate=True,
    )
    result = retrieval.search(IST_ANALYST, "zqxwv stale phrase", top_k=5)
    assert all(
        c.revision == 3 for c in result.citations if c.document_id == "POL-TRANSFER"
    )
    assert not any("zqxwv" in c.excerpt for c in result.citations)


def test_missing_evidence_abstains(corpus) -> None:
    _, _, retrieval = corpus
    result = retrieval.search(IST_ANALYST, "nonexistenttopic zzqqxxyy", top_k=5)
    assert result.abstained is True
    assert result.abstain_reason
