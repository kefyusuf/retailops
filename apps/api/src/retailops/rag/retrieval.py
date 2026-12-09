"""Hybrid retrieval: PostgreSQL FTS + exact cosine, reciprocal rank fusion.

ACL (regions + role) and ACTIVE/profile filters are applied in SQL before
ranking and re-verified after retrieval. Exact vector search first (small
corpus, ADR-003); FTS uses the english config for non-Turkish documents and
the turkish config for Turkish ones. RRF k=60 with chunk_id tie-break.
"""

import re
from dataclasses import dataclass
from typing import Any

from sqlalchemy import and_, cast, func, or_, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Session, sessionmaker

from retailops.application.principal import Principal
from retailops.infrastructure.app_models import (
    ChunkRow,
    DocumentRevisionRow,
    DocumentRow,
)
from retailops.rag.ingestion import EmbeddingProfile

RRF_K = 60
CANDIDATE_LIMIT = 20


@dataclass(frozen=True, slots=True)
class Citation:
    document_id: str
    policy_key: str
    revision: int
    chunk_id: str
    heading_path: str
    anchor: str
    excerpt: str
    content_sha256: str
    score: float
    rank: int


@dataclass(frozen=True, slots=True)
class RetrievalResult:
    citations: list[Citation]
    abstained: bool
    abstain_reason: str | None = None


@dataclass(frozen=True, slots=True)
class RecallReport:
    recall_at_5: float
    measured_queries: int
    per_query: dict[str, float]


def _acl_matches(principal: Principal, regions: list[str], roles: list[str]) -> bool:
    if principal.role == "admin":
        return True
    return bool(set(regions) & set(principal.regions)) and principal.role in roles


class RetrievalService:
    def __init__(
        self,
        session_factory: sessionmaker[Session],
        *,
        embedding_provider: Any,
        profile: EmbeddingProfile,
        use_vector: bool = True,
    ) -> None:
        self._factory = session_factory
        self._embeddings = embedding_provider
        self._profile = profile
        # Fake/hash embeddings carry no semantics; compositions disable the
        # vector branch for them instead of letting noise outrank FTS.
        self._use_vector = use_vector

    def _acl_condition(self, principal: Principal) -> Any:
        if principal.role == "admin":
            return DocumentRevisionRow.status == "ACTIVE"
        # JSONB has no && overlap operator; express region ACL as any-of contains.
        # NB: cast() a Python list (JSONB bind processor dumps it) — casting a
        # pre-dumped JSON string double-encodes and matches nothing.
        region_conditions = [
            DocumentRevisionRow.regions.op("@>")(cast([region], JSONB))
            for region in sorted(principal.regions)
        ]
        roles_json = cast([principal.role], JSONB)
        region_match = or_(*region_conditions) if region_conditions else func.false()
        return and_(region_match, DocumentRevisionRow.roles.op("@>")(roles_json))

    def search(
        self, principal: Principal, query: str, *, top_k: int = 5
    ) -> RetrievalResult:
        if not query.strip():
            return RetrievalResult([], True, "empty_query")
        query_vector: list[float] = []
        if self._use_vector:
            embedding = self._embeddings.embed([query])
            if not embedding.vectors:
                return RetrievalResult([], True, "embedding_unavailable")
            query_vector = embedding.vectors[0]
        if (
            self._use_vector
            and self._profile.dimensions is not None
            and len(query_vector) != self._profile.dimensions
        ):
            raise RuntimeError("query embedding dimensions do not match profile")

        with self._factory() as session:
            base = (
                select(
                    ChunkRow,
                    DocumentRevisionRow.revision,
                    DocumentRevisionRow.regions,
                    DocumentRevisionRow.roles,
                    DocumentRow.policy_key,
                    DocumentRow.language,
                )
                .join(
                    DocumentRevisionRow,
                    (DocumentRevisionRow.document_id == ChunkRow.document_id)
                    & (DocumentRevisionRow.revision == ChunkRow.revision),
                )
                .join(DocumentRow, DocumentRow.document_id == ChunkRow.document_id)
                .where(
                    DocumentRevisionRow.status == "ACTIVE",
                    ChunkRow.embedding_profile_id == self._profile.profile_id,
                    self._acl_condition(principal),
                )
            )

            vector_rows = (
                list(
                    session.execute(
                        base.order_by(
                            ChunkRow.embedding.cosine_distance(query_vector)
                        ).limit(CANDIDATE_LIMIT)
                    ).all()
                )
                if self._use_vector
                else []
            )

            # FTS with OR term semantics: natural questions spread terms across
            # chunks, so AND semantics (plainto/websearch defaults) miss evidence.
            # Candidates are re-ranked client-side by matched-term count.
            terms = list(dict.fromkeys(re.findall(r"[^\W_]+", query.lower())))
            fts_candidates: list[Any] = []
            for language_condition, config_name in (
                (DocumentRow.language != "tr", "english"),
                (DocumentRow.language == "tr", "turkish"),
            ):
                if not terms:
                    break
                tsvector = func.to_tsvector(config_name, ChunkRow.text)
                term_match = or_(
                    *(
                        tsvector.op("@@")(func.plainto_tsquery(config_name, term))
                        for term in terms
                    )
                )
                fts_candidates.extend(
                    session.execute(base.where(language_condition, term_match)).all()
                )

            def _matched_terms(row: Any) -> int:
                tokens = set(re.findall(r"[^\W_]+", row[0].text.lower()))

                def _hits(term: str) -> bool:
                    # Prefix relation covers inflection (transferi/transfer,
                    # declines/decline) without a stemmer.
                    return any(
                        token == term
                        or (len(term) >= 4 and token.startswith(term))
                        or (len(token) >= 4 and term.startswith(token))
                        for token in tokens
                    )

                return sum(1 for term in terms if _hits(term))

            fts_rows = sorted(
                fts_candidates,
                key=lambda r: (-_matched_terms(r), r[0].chunk_id),
            )[:CANDIDATE_LIMIT]

            # Precision guard: chunks matching fewer than 2 query terms (when
            # the query has at least 2) are tangential noise, not evidence.
            _threshold = 2 if len(terms) >= 2 else 1
            fts_rows = [r for r in fts_rows if _matched_terms(r) >= _threshold]
            vector_rows = [r for r in vector_rows if _matched_terms(r) >= _threshold]

            if not fts_rows:
                # Lexical grounding is required evidence in this design: vector
                # nearest neighbours alone (possibly unrelated) never suffice.
                return RetrievalResult([], True, "no_evidence")

            scores: dict[str, float] = {}
            chunks_by_id: dict[str, Any] = {}
            for source_rows in (vector_rows, fts_rows):
                for rank, row in enumerate(source_rows, start=1):
                    chunk = row[0]
                    scores[chunk.chunk_id] = scores.get(chunk.chunk_id, 0.0) + 1.0 / (
                        RRF_K + rank
                    )
                    chunks_by_id[chunk.chunk_id] = row

            ordered_ids = sorted(scores, key=lambda cid: (-scores[cid], cid))[:top_k]
            citations: list[Citation] = []
            for cid in ordered_ids:
                row = chunks_by_id[cid]
                chunk, revision, regions, roles, policy_key = (
                    row[0],
                    row[1],
                    row[2],
                    row[3],
                    row[4],
                )
                if not _acl_matches(principal, list(regions), list(roles)):
                    continue  # post-retrieval ACL re-verification
                citations.append(
                    Citation(
                        document_id=chunk.document_id,
                        policy_key=str(policy_key),
                        revision=int(revision),
                        chunk_id=chunk.chunk_id,
                        heading_path=chunk.heading_path,
                        anchor=chunk.anchor,
                        excerpt=chunk.text[:500],
                        content_sha256=chunk.content_sha256,
                        score=scores[cid],
                        rank=len(citations) + 1,
                    )
                )

        if not citations:
            return RetrievalResult([], True, "no_evidence")
        return RetrievalResult(citations, False, None)


def measure_recall_at_5(
    retrieval: RetrievalService,
    labeled: list[tuple[str, Principal, set[str]]],
    *,
    top_k: int = 5,
) -> RecallReport:
    """Document-level Recall@k over labeled (query, principal, gold_doc_ids)."""
    per_query: dict[str, float] = {}
    for query, principal, gold in labeled:
        result = retrieval.search(principal, query, top_k=top_k)
        retrieved = {c.document_id for c in result.citations}
        per_query[query] = (len(gold & retrieved) / len(gold)) if gold else 0.0
    overall = sum(per_query.values()) / len(per_query) if per_query else 0.0
    return RecallReport(overall, len(per_query), per_query)
