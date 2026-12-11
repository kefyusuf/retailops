"""Citation precision selection helpers (issue #41 RED, deterministic)."""

from retailops.rag.authority import infer_topics
from retailops.rag.retrieval import (
    ScoredChunk,
    matched_term_count,
    precision_threshold,
    select_precise_citations,
    sentence_max_matched,
)


def test_matched_term_count_prefix_semantics() -> None:
    terms = ["transfer", "limit", "50", "units"]
    assert matched_term_count("Transfer limit is 50 units per request.", terms) == 4
    assert matched_term_count("Unrelated banking text.", terms) == 0
    # Prefix relation is intentional (transferable ~ transfer).
    assert matched_term_count("transferable quantity", terms) == 1


def test_sentence_max_matched_prefers_co_located_terms() -> None:
    terms = ["compare", "equal", "complete", "periods", "sales"]
    colocated = "Compare equal complete periods in store local time. Flag declines."
    scattered = "Compare floors daily. Equal shares matter. Complete audits help sales."
    assert sentence_max_matched(colocated, terms) == 4
    assert sentence_max_matched(scattered, terms) == 2
    # Same total coverage, different co-location: precisely what the
    # sentence-max feature adds over raw matched-term counting.
    assert matched_term_count(colocated, terms) == matched_term_count(scattered, terms)


def test_precision_threshold_majority_rule() -> None:
    # Floor semantics (regression fix): coverage is relative to the best
    # candidate in select_precise_citations, not an absolute majority.
    assert precision_threshold(0) == 1
    assert precision_threshold(1) == 1
    assert precision_threshold(2) == 2
    assert precision_threshold(4) == 2
    assert precision_threshold(5) == 2
    assert precision_threshold(6) == 2
    assert precision_threshold(8) == 2


def test_selection_drops_tangential_low_rank_and_scattered() -> None:
    gold = ScoredChunk(chunk_id="GOLD", matched=4, sentence_max=3, fts_rank=0.7)
    tangential_rank = ScoredChunk(
        chunk_id="TANG-RANK", matched=3, sentence_max=2, fts_rank=0.3
    )
    tangential_scatter = ScoredChunk(
        chunk_id="TANG-SCATTER", matched=3, sentence_max=1, fts_rank=0.65
    )
    selected = select_precise_citations(
        [gold, tangential_rank, tangential_scatter], term_count=4
    )
    assert [c.chunk_id for c in selected] == ["GOLD"]


def test_selection_keeps_tied_gold_and_tangential_honestly() -> None:
    # Genuinely tied chunks (same sentence/rank profile) are kept: precision
    # selection must not invent distinctions the evidence does not support.
    gold = ScoredChunk(chunk_id="GOLD", matched=5, sentence_max=4, fts_rank=0.5)
    tie = ScoredChunk(chunk_id="TIE", matched=5, sentence_max=4, fts_rank=0.5)
    selected = select_precise_citations([gold, tie], term_count=5)
    assert [c.chunk_id for c in selected] == ["GOLD", "TIE"]


def test_selection_below_majority_pool_is_empty() -> None:
    weak = ScoredChunk(chunk_id="WEAK", matched=1, sentence_max=1, fts_rank=0.9)
    assert select_precise_citations([weak], term_count=6) == []


def test_infer_topics_picks_best_scoring_topic() -> None:
    assert infer_topics(
        ["stock", "transfer", "source", "reserve", "seven", "days"]
    ) == {"transfer-eligibility"}
    assert infer_topics(["approval", "expires", "30", "minutes", "manager"]) == {
        "approval-expiry"
    }
    assert infer_topics(["compare", "equal", "complete", "periods", "sales"]) == {
        "sales-reporting"
    }
    assert infer_topics(["manager", "distinct", "proposer", "approver"]) == {
        "approval-separation"
    }
    assert infer_topics(["transfer", "sku", "1042", "from", "ist", "002"]) == {
        "transfer-eligibility"
    }
    assert infer_topics(["quantum", "flux"]) == set()


def test_authority_tie_band_drops_tangential_keeps_canonical() -> None:
    gold = ScoredChunk(
        chunk_id="G",
        document_id="POL-TRANSFER",
        matched=5,
        sentence_max=3,
        fts_rank=0.9,
        canonical=True,
    )
    tang = ScoredChunk(
        chunk_id="T",
        document_id="POL-RESERVE",
        matched=6,
        sentence_max=3,
        fts_rank=0.8,
        canonical=False,
    )
    selected = select_precise_citations([tang, gold], term_count=6)
    assert [c.chunk_id for c in selected] == ["G"]


def test_authority_never_drops_last_or_without_canonical() -> None:
    tang = ScoredChunk(
        chunk_id="T",
        document_id="POL-RESERVE",
        matched=6,
        sentence_max=3,
        fts_rank=0.9,
        canonical=False,
    )
    assert [c.chunk_id for c in select_precise_citations([tang], term_count=6)] == ["T"]
    unmarked = ScoredChunk(
        chunk_id="U", document_id="POL-RESERVE", matched=6, sentence_max=3, fts_rank=0.9
    )
    assert [c.chunk_id for c in select_precise_citations([unmarked], term_count=6)] == [
        "U"
    ]


def test_selection_relative_coverage_keeps_best_available() -> None:
    # Natural demo queries carry entity tokens absent from chunks; the
    # best available chunk (matched=2 of 8 terms) must survive when it
    # is the strongest evidence, or policy retrieval abstains outright.
    best = ScoredChunk(chunk_id="BEST", matched=2, sentence_max=2, fts_rank=0.3)
    selected = select_precise_citations([best], term_count=8)
    assert [c.chunk_id for c in selected] == ["BEST"]
    # But matched=2 is tangential when a chunk matching 6 exists.
    strong = ScoredChunk(chunk_id="STRONG", matched=6, sentence_max=3, fts_rank=0.9)
    selected = select_precise_citations([best, strong], term_count=8)
    assert [c.chunk_id for c in selected] == ["STRONG"]
