# DRAFT — Source authority map for citation selection (issue #41)

**Status: PROPOSAL — requires owner approval before any implementation.**
Nothing in this document is active behavior. It exists so the owner can
approve/edit/reject the authority assignments as governance data.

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
   sentence-max AND FTS rank ≥ 0.9 × canonical's best rank
   (vector-only candidates: sentence tie only).
4. Safety invariants: never drop the last citation; never drop a
   canonical document's citations; no-op when no canonical document
   is selected or no topic is inferred.

Simulated effect on frozen eval (mapping as above, binder topics):
RAG-01 drops POL-RESERVE, RAG-04 drops POL-APPROVAL, RAG-06 drops
POL-SALES-ANOMALY + POL-DATA-QUALITY → precision 10/10 = 1.00,
recall 1.0, all other gates unchanged. This simulation is a
*proposal consequence*, not a measurement — it must be re-measured
after implementation on the frozen corpus.

## Graded relevance (measurement companion, TREC-style)

Re-label eval expectations in tiers: canonical chunk = 2 (gold),
supporting chunk from a supporting doc for that topic = 1,
tangential = 0. Report both strict-gold precision (today's 0.714,
never hidden) and acceptable-tier precision (≥1). Gate proposal:
acceptable-tier ≥0.95 with strict-gold reported as secondary —
**owner decision**. Until approved, the ≥0.95 gate stays attached to
the strict metric and FAIL is reported explicitly (current behavior).

## What approval means

Approving this draft = agreeing the canonical/supporting assignments
above (with edits) become versioned manifest metadata
(`canonical_for: [topics]` per document) and the keyword topic table
becomes reviewed config. Rejecting = #41 remains a documented
residual miss at 0.714; no code changes follow from this draft.
