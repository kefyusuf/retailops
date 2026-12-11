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
from retailops.rag.authority import infer_topics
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


@dataclass(frozen=True, slots=True)
class ScoredChunk:
    """Per-chunk relevance features used by precision selection (issue #41)."""

    chunk_id: str
    matched: int
    sentence_max: int
    fts_rank: float | None = None
    document_id: str = ""
    canonical: bool = False


def _term_in_tokens(term: str, tokens: set[str]) -> bool:
    return any(
        token == term
        or (len(term) >= 4 and token.startswith(term))
        or (len(token) >= 4 and term.startswith(token))
        for token in tokens
    )


def matched_term_count(text: str, terms: list[str]) -> int:
    tokens = set(re.findall(r"[^\W_]+", text.lower()))
    return sum(1 for term in terms if _term_in_tokens(term, tokens))


def sentence_max_matched(text: str, terms: list[str]) -> int:
    """Max distinct query terms co-located in one sentence/line of the chunk."""
    if not terms:
        return 0
    sentences = re.split(r"(?<=[.!?])\s+|\n+", text)
    return max((matched_term_count(s, terms) for s in sentences), default=0)


def precision_threshold(term_count: int) -> int:
    """Floor evidence bar: at least 2 matched terms (1 for 1-term queries).

    Coverage beyond the floor is RELATIVE to the best candidate (see
    select_precise_citations): an absolute majority-of-terms bar breaks
    natural queries whose entity tokens (SKU/store ids) never appear in
    policy chunks — measured regression: demo transfer queries abstained
    outright, so no proposal was ever created (Playwright UC-03).
    """
    return 1 if term_count <= 1 else 2


def select_precise_citations(
    candidates: list[ScoredChunk], *, term_count: int
) -> list[ScoredChunk]:
    """Drop tangential chunks: coverage far below the best candidate
    (relative bar: best_matched - 2), terms scattered across sentences
    (vs the best candidate), or FTS rank far below the best candidate.
    Genuinely tied chunks are kept — selection never invents
    distinctions the evidence does not support."""
    floor = precision_threshold(term_count)
    pool = [c for c in candidates if c.matched >= floor]
    if not pool:
        return []
    coverage_bar = max(floor, max(c.matched for c in pool) - 2)
    pool = [c for c in pool if c.matched >= coverage_bar]
    if not pool:
        return []
    best_sentence = max(c.sentence_max for c in pool)
    ranks = [c.fts_rank for c in pool if c.fts_rank is not None]
    best_rank = max(ranks) if ranks else 0.0
    kept = [
        c
        for c in pool
        if c.sentence_max >= best_sentence - 1
        and (c.fts_rank is None or best_rank == 0.0 or c.fts_rank >= 0.6 * best_rank)
    ]
    # Authority tie-band (issue #41, approved draft): when a canonical
    # document for the inferred topic is among the kept set, supporting
    # documents that merely tie it on relevance are dropped. Canonical
    # citations are never dropped; with no canonical candidate this is
    # a no-op.
    canonicals = [c for c in kept if c.canonical]
    if canonicals:
        best_canon_sentence = max(c.sentence_max for c in canonicals)
        canon_ranks = [c.fts_rank for c in canonicals if c.fts_rank is not None]
        best_canon_rank = max(canon_ranks) if canon_ranks else None
        filtered = [
            c
            for c in kept
            if c.canonical
            or c.sentence_max > best_canon_sentence
            or (
                best_canon_rank is not None
                and c.fts_rank is not None
                and c.fts_rank < 0.85 * best_canon_rank
            )
        ]
        if filtered:
            kept = filtered
    return kept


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
            fts_rank_by_chunk: dict[str, float] = {}
            for language_condition, config_name in (
                (DocumentRow.language != "tr", "english"),
                (DocumentRow.language == "tr", "turkish"),
            ):
                if not terms:
                    break
                tsvector = func.to_tsvector(config_name, ChunkRow.text)
                tsquery_expr: Any = func.plainto_tsquery(config_name, terms[0])
                for term in terms[1:]:
                    tsquery_expr = tsquery_expr.op("||")(
                        func.plainto_tsquery(config_name, term)
                    )
                term_match = tsvector.op("@@")(tsquery_expr)
                # Proximity-aware FTS ranking (ts_rank_cd) instead of raw
                # matched-term counts: gold chunks that co-locate query terms
                # outrank chunks that merely mention them scattered.
                rank_expr = func.ts_rank_cd(tsvector, tsquery_expr).label("fts_rank")
                rows = session.execute(
                    base.add_columns(rank_expr)
                    .where(language_condition, term_match)
                    .order_by(rank_expr.desc(), ChunkRow.chunk_id.asc())
                ).all()
                for row in rows:
                    fts_candidates.append(row)
                    fts_rank_by_chunk[row[0].chunk_id] = float(row[6])

            fts_candidates.sort(
                key=lambda r: (
                    -fts_rank_by_chunk.get(r[0].chunk_id, 0.0),
                    r[0].chunk_id,
                )
            )
            fts_rows = fts_candidates[:CANDIDATE_LIMIT]

            # Precision guard (floor): chunks must match at least 2 query
            # terms (1 for single-term queries); stronger coverage is
            # enforced relatively during citation selection below.
            _threshold = precision_threshold(len(terms))
            fts_rows = [
                r
                for r in fts_rows
                if matched_term_count(r[0].text, terms) >= _threshold
            ]
            vector_rows = [
                r
                for r in vector_rows
                if matched_term_count(r[0].text, terms) >= _threshold
            ]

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
            # Authority (issue #41): canonical documents for the inferred
            # topic win relevance ties against supporting restatements.
            inferred = infer_topics(terms)
            canonical_doc_ids: set[str] = set()
            if inferred:
                for doc_id, topics in session.execute(
                    select(DocumentRow.document_id, DocumentRow.canonical_for)
                ).all():
                    if set(topics or []) & inferred:
                        canonical_doc_ids.add(str(doc_id))
            # Citation precision selection (issue #41): within the fused
            # top-k, drop chunks whose terms are scattered or whose FTS rank
            # is far below the best candidate. Ties are kept honestly.
            scored = [
                ScoredChunk(
                    chunk_id=cid,
                    matched=matched_term_count(chunks_by_id[cid][0].text, terms),
                    sentence_max=sentence_max_matched(chunks_by_id[cid][0].text, terms),
                    fts_rank=fts_rank_by_chunk.get(cid),
                    document_id=chunks_by_id[cid][0].document_id,
                    canonical=chunks_by_id[cid][0].document_id in canonical_doc_ids,
                )
                for cid in ordered_ids
            ]
            ordered_ids = [
                c.chunk_id
                for c in select_precise_citations(scored, term_count=len(terms))
            ]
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
