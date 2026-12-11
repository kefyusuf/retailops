"""Idempotent document ingestion + atomic authorized activation (M3.1).

Embeddings are computed before any row is written: a partial embedding
failure therefore leaves no revision and no chunks behind. Activation is
admin-only, atomic (previous ACTIVE retires in the same transaction), and a
stale revision can never displace a newer ACTIVE revision.
"""

import hashlib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from retailops.application.principal import Principal
from retailops.infrastructure.app_models import (
    ChunkRow,
    DocumentRevisionRow,
    DocumentRow,
)
from retailops.rag.chunking import chunk_sections
from retailops.rag.manifest import ManifestEntry
from retailops.rag.parser import parse_document

PARSER_VERSION = "1"
CHUNKER_VERSION = "1"


class ConflictError(Exception):
    pass


class StaleRevisionError(Exception):
    pass


class IncompleteDocumentError(Exception):
    pass


@dataclass(frozen=True, slots=True)
class EmbeddingProfile:
    profile_id: str
    model_id: str
    dimensions: int | None


@dataclass(frozen=True, slots=True)
class IngestResult:
    document_id: str
    revision: int
    status: str
    chunk_count: int
    deduplicated: bool
    content_sha256: str


@dataclass(frozen=True, slots=True)
class ManifestReport:
    ingested: int
    failed: int
    failures: tuple[str, ...]


def default_profile(settings: Any) -> EmbeddingProfile:
    """Embedding profile for the configured provider (fake dims are fixed)."""
    provider = getattr(settings, "embedding_provider", None) or getattr(
        settings, "llm_provider", "fake"
    )
    if provider == "fake":
        return EmbeddingProfile("fake-153", "fake-embedding-1", 153)
    if provider == "ollama":
        model = str(getattr(settings, "ollama_embedding_model", "nomic-embed-text"))
        dimensions = 768 if model.startswith("nomic-embed-text") else None
        return EmbeddingProfile(f"ollama:{model}", model, dimensions)
    model = str(getattr(settings, "embedding_model", "text-embedding-3-small"))
    return EmbeddingProfile(f"openai:{model}", model, None)


class IngestionService:
    def __init__(
        self,
        session_factory: sessionmaker[Session],
        *,
        embedding_provider: Any,
        profile: EmbeddingProfile,
    ) -> None:
        self._factory = session_factory
        self._embeddings = embedding_provider
        self._profile = profile

    @staticmethod
    def _require_admin(actor: Principal) -> None:
        if actor.role != "admin":
            raise PermissionError("only admin may ingest or activate policy documents")

    def ingest(
        self,
        actor: Principal,
        *,
        document_id: str,
        policy_key: str,
        revision: int,
        content: bytes,
        title: str,
        language: str,
        regions: list[str] | tuple[str, ...],
        roles: list[str] | tuple[str, ...],
        activate: bool = False,
        canonical_for: list[str] | tuple[str, ...] = (),
    ) -> IngestResult:
        self._require_admin(actor)
        parsed = parse_document(content)
        chunks = chunk_sections(parsed.sections)
        if not chunks:
            raise IncompleteDocumentError("document produced no chunks")
        digest = hashlib.sha256(content).hexdigest()

        with self._factory() as session:
            existing = session.get(DocumentRevisionRow, (document_id, revision))
            if existing is not None:
                if existing.content_sha256 != digest:
                    raise ConflictError(
                        f"revision {revision} of {document_id} already exists with different content"
                    )
                count = int(
                    session.scalar(
                        select(func.count())
                        .select_from(ChunkRow)
                        .where(
                            ChunkRow.document_id == document_id,
                            ChunkRow.revision == revision,
                        )
                    )
                    or 0
                )
                if activate and existing.status != "ACTIVE":
                    self._activate_in_session(session, document_id, revision)
                    session.commit()
                    existing = session.get(DocumentRevisionRow, (document_id, revision))
                    assert existing is not None
                return IngestResult(
                    document_id,
                    revision,
                    existing.status,
                    count,
                    True,
                    digest,
                )
            document = session.get(DocumentRow, document_id)
            if document is not None and document.policy_key != policy_key:
                raise ConflictError(
                    f"document {document_id} already registered with policy_key {document.policy_key}"
                )

        # Stored/embedded chunk text carries its heading path (searchable context).
        stored_texts = [
            f"{chunk.heading_path}\n{chunk.text}" if chunk.heading_path else chunk.text
            for chunk in chunks
        ]
        # Embeddings before any write: partial failure leaves nothing behind.
        embedding_result = self._embeddings.embed(stored_texts)
        if len(embedding_result.vectors) != len(chunks):
            raise RuntimeError("embedding provider returned wrong vector count")
        if self._profile.dimensions is not None:
            for vector in embedding_result.vectors:
                if len(vector) != self._profile.dimensions:
                    raise RuntimeError("embedding dimensions do not match profile")

        with self._factory() as session:
            existing_doc = session.get(DocumentRow, document_id)
            if existing_doc is None:
                session.add(
                    DocumentRow(
                        document_id=document_id,
                        policy_key=policy_key,
                        title=title,
                        language=language,
                        canonical_for=list(canonical_for),
                    )
                )
            elif canonical_for:
                existing_doc.canonical_for = list(canonical_for)
            session.flush()
            revision_row = DocumentRevisionRow(
                document_id=document_id,
                revision=revision,
                status="DRAFT",
                content_sha256=digest,
                parser_version=PARSER_VERSION,
                chunker_version=CHUNKER_VERSION,
                embedding_profile_id=self._profile.profile_id,
                regions=list(regions),
                roles=list(roles),
            )
            session.add(revision_row)
            session.flush()
            for ordinal, (chunk, vector, stored_text) in enumerate(
                zip(chunks, embedding_result.vectors, stored_texts, strict=True)
            ):
                session.add(
                    ChunkRow(
                        chunk_id=f"{document_id}-r{revision}-c{ordinal}",
                        document_id=document_id,
                        revision=revision,
                        ordinal=ordinal,
                        heading_path=chunk.heading_path,
                        anchor=chunk.anchor,
                        text=stored_text,
                        content_sha256=hashlib.sha256(stored_text.encode()).hexdigest(),
                        token_estimate=chunk.token_estimate,
                        embedding_profile_id=self._profile.profile_id,
                        embedding=[float(v) for v in vector],
                    )
                )
            session.flush()
            status = "DRAFT"
            if activate:
                self._activate_in_session(session, document_id, revision)
                status = "ACTIVE"
            session.commit()
        return IngestResult(document_id, revision, status, len(chunks), False, digest)

    def activate(self, actor: Principal, document_id: str, revision: int) -> None:
        self._require_admin(actor)
        with self._factory() as session:
            self._activate_in_session(session, document_id, revision)
            session.commit()

    def _activate_in_session(
        self, session: Session, document_id: str, revision: int
    ) -> None:
        target = session.get(DocumentRevisionRow, (document_id, revision))
        if target is None:
            raise LookupError(f"revision {revision} of {document_id} not found")
        chunk_count = int(
            session.scalar(
                select(func.count())
                .select_from(ChunkRow)
                .where(
                    ChunkRow.document_id == document_id,
                    ChunkRow.revision == revision,
                )
            )
            or 0
        )
        if chunk_count == 0:
            raise IncompleteDocumentError("revision has no chunks")
        missing_embeddings = int(
            session.scalar(
                select(func.count())
                .select_from(ChunkRow)
                .where(
                    ChunkRow.document_id == document_id,
                    ChunkRow.revision == revision,
                    ChunkRow.embedding.is_(None),
                )
            )
            or 0
        )
        if missing_embeddings:
            raise IncompleteDocumentError("revision has chunks without embeddings")
        current_active = session.scalars(
            select(DocumentRevisionRow).where(
                DocumentRevisionRow.document_id == document_id,
                DocumentRevisionRow.status == "ACTIVE",
            )
        ).first()
        if current_active is not None:
            if current_active.revision == revision:
                return
            if current_active.revision > revision:
                raise StaleRevisionError(
                    f"revision {current_active.revision} is already ACTIVE; "
                    f"stale revision {revision} cannot displace it"
                )
            current_active.status = "RETIRED"
            session.flush()
        target.status = "ACTIVE"
        session.flush()

    def ingest_manifest(
        self, actor: Principal, entries: list[ManifestEntry], *, base_dir: Path
    ) -> ManifestReport:
        ingested = 0
        failures: list[str] = []
        for entry in entries:
            try:
                content = (base_dir / entry.path).read_bytes()
                self.ingest(
                    actor,
                    document_id=entry.document_id,
                    policy_key=entry.policy_key,
                    revision=entry.revision,
                    content=content,
                    title=entry.title,
                    language=entry.language,
                    regions=list(entry.regions),
                    roles=list(entry.roles),
                    activate=entry.activate,
                    canonical_for=list(entry.canonical_for),
                )
                ingested += 1
            except Exception as exc:
                failures.append(f"{entry.document_id}: {exc}")
        return ManifestReport(ingested, len(failures), tuple(failures))
