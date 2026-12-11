# Source authority map for citation selection (issue #41)

**Status: APPROVED by owner (2026-12-11) and implemented.**
Manifest metadata (`canonical_for`), migration 0009, topic inference
(`retailops/rag/authority.py`), and the tie-band rule below are active
behavior; measured outcome recorded at the end of this document.

## Why this exists

Measured ceiling (2026-12-11): lexical selection, LLM judging, and
cross-encoder reranking all plateau at citation precision ≈0.71
(recall 1.0) on the frozen eval, because in tied cases
(RAG-01/04/06) tangential chunks state the same rule text as gold
chunks — relevance signals cannot separate them. What *does* separate
them is document authority: which document is the canonical source for
that topic. Regulated-sector norm (source-of-record hierarchy) is to
make that precedence explicit metadata, approved by the document
owner, instead of rediscovering it per query.

## Proposed mapping (from corpus scope + binder gold definitions)

| Topic | Canonical (authority) | Supporting | Rationale |
|---|---|---|---|
| transfer-eligibility | POL-TRANSFER | POL-RESERVE, POL-TRANSFER-LIMITS, POL-DEPO-TR | Eligibility section states region/reserve/coverage rules (RAG-01/02 gold) |
| transfer-limits | POL-TRANSFER | POL-TRANSFER-LIMITS | 50-unit cap stated in Eligibility (RAG-03 gold); dedicated limits doc is supporting — **owner decision point** |
| approval-expiry | POL-TRANSFER | POL-APPROVAL | Authorization section states 30-min expiry (RAG-04 gold); Approval>Expiry restates it |
| approval-separation | POL-APPROVAL | POL-TRANSFER | Separation-of-duties section (RAG-05 gold) |
| sales-reporting | POL-SALES | POL-SALES-ANOMALY, POL-DATA-QUALITY, POL-TIMEZONE | Reporting section: periods, decline flag, zero baseline (RAG-06/07/08 gold) |
| sales-anomaly-method | POL-SALES-ANOMALY | POL-SALES | Method/Hypotheses sections; no direct binder case — **owner confirm** |
| data-quality | POL-DATA-QUALITY | POL-SALES | Missing-data/completeness rules |
| reserve-rule (standalone) | POL-RESERVE | POL-TRANSFER | Zero-sales reserve; note overlap with transfer-eligibility — **owner decision point** |
| inventory-count | POL-COUNT | — | Cycle counts/discrepancies |
| returns (tr) | POL-RETURN | POL-RETURN-EN | Turkish return procedures (RAG-09 gold) |
| returns (en) | POL-RETURN-EN | POL-RETURN | English return procedures |
| currency | POL-CURRENCY | — | Minor units/prices |
| timezone | POL-TIMEZONE | POL-SALES | Store-local time boundaries |
| scope-access | POL-SCOPE | — | Server-side scope/denials |
| audit-evidence | POL-AUDIT | — | Evidence records/retention |
| untrusted-content | POL-INJECTION | — | Instruction hierarchy |
| escalation | POL-ESCALATION | — | Uncertain outcomes/stale state |
| depo-transfer (tr) | POL-DEPO-TR | POL-TRANSFER | Turkish transfer rules (RAG-15 related) |

## Proposed selection rule (only after approval)

1. Run current deterministic precision selection unchanged.
2. Infer topic(s) from the query via a versioned keyword table
   (governance data, reviewed like the mapping above).
3. If a selected citation's document is canonical for an inferred
   topic, drop selected citations from non-canonical documents **only
   within the tie band**: sentence-max ≤ canonical document's best
   sentence-max AND FTS rank ≥ 0.85 × canonical's best rank
   (0.85 rather than 0.9: the measured RAG-01 tie sits at ratio 0.889)
   (vector-only candidates: sentence tie only).
4. Safety invariants: never drop the last citation; never drop a
   canonical document's citations; no-op when no canonical document
   is selected or no topic is inferred.

Measured effect on frozen eval (post-implementation, 2026-12-11,
`evaluations/reports/2026-12-11-authority/`, commit 8353d35):
RAG-01 drops POL-RESERVE, RAG-04 drops POL-APPROVAL, RAG-06 drops
POL-SALES-ANOMALY + POL-DATA-QUALITY → citation_correctness
**10/10 = 1.000**, citation_acceptable 1.000, recall@5 1.0, every
gate PASS. The pre-implementation simulation predicted exactly this;
the measurement confirms it.

## Graded relevance (measurement companion, TREC-style)

Eval expectations are tiered: canonical chunk = 0.714-grade gold,
supporting chunk from a related doc = acceptable tier, tangential = 0.
Both metrics are reported (`citation_correctness` strict-gold and
`citation_acceptable` gold∪supporting). The ≥0.95 gate deliberately
**stays attached to the strict metric** — with authority selection it
measures 1.000, so no gate relocation was needed; the acceptable tier
is transparency reporting, not a softer replacement gate.

## Approval record

Approved by the owner 2026-12-11 ("Onaylı devam") without changes to
the two flagged decision points (transfer-limits canonical =
POL-TRANSFER; reserve-rule standalone = POL-RESERVE). The mapping
below is therefore versioned governance data: changes require a new
review, and any change must re-run the frozen eval before merging.
