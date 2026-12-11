# Release v0.1.0-rc.1 — RetailOps AI

Release candidate of a governed, observable, evaluation-driven multi-agent
retail-operations reference implementation. **Demo scope:** loopback-only
Compose stack, synthetic data, fake provider by default. This is not a
production-certified system and makes no claim about any real retailer's
infrastructure, team, or production history.

## Quickstart

```bash
cp .env.example .env
docker compose up -d --build
docker compose exec -T api alembic upgrade head
docker compose exec -T api python -m retailops.rag.seed
docker compose exec -T -e RETAILOPS_SEED_PASSWORD=change-me-local-seed-password \
  api python -m retailops.infrastructure.seed
# Web UI:      http://127.0.0.1:8080   (analyst-ist / the seed password above)
# API health:  http://127.0.0.1:8000/health/ready
# Traces (optional): set the collector endpoint BEFORE `up`, then start the
# telemetry profile — Jaeger UI: http://127.0.0.1:16686
OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4318 docker compose --profile telemetry up -d
```

`make bootstrap|up|migrate|seed|test|demo|down` wraps the same commands.
Demo credentials live only in the git-ignored `.env` (placeholders in
`.env.example`); change them before any shared use.

### Traces: exact opt-in, verification, troubleshooting

Telemetry is optional and loopback-only (`127.0.0.1:16686` Jaeger UI,
`127.0.0.1:4317/4318` collector on the host). Starting the profile alone is
**not** enough: Compose passes `${OTEL_EXPORTER_OTLP_ENDPOINT:-}` to the API
and worker, so without the variable their exporter endpoint is empty and no
spans are sent (an open Jaeger UI proves nothing).

```bash
# bash / zsh
OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4318 docker compose --profile telemetry up -d --build
# Windows PowerShell
$env:OTEL_EXPORTER_OTLP_ENDPOINT = "http://otel-collector:4318"; docker compose --profile telemetry up -d --build
```

If the stack was already up without the variable, recreate API+worker with
the variable still set (`docker compose up -d --force-recreate api worker`).
Confirm both processes received it:

```bash
docker compose exec -T api sh -c 'echo $RETAILOPS_OTEL_EXPORTER_ENDPOINT'
docker compose exec -T worker sh -c 'echo $RETAILOPS_OTEL_EXPORTER_ENDPOINT'
# both: http://otel-collector:4318
```

Seed one request that reaches the worker (API paths are at the root; via the
web proxy prefix them with `/api/v1`), wait for COMPLETED, then wait ~10 s
(batch export) and verify one traceID carries both sides:

```bash
TOKEN=$(curl -s -X POST http://127.0.0.1:8000/auth/token -H 'Content-Type: application/json' \
  -d '{"user_id":"analyst-ist","password":"change-me-local-seed-password"}' | jq -r .access_token)
curl -s -X POST http://127.0.0.1:8000/runs -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"request_text":"Inventory risk for SKU-1042 at IST-001","client_idempotency_key":"jaeger-check-1"}'
curl -s "http://127.0.0.1:16686/api/traces?service=retailops-ai&limit=30"
```

In the Jaeger UI (service `retailops-ai`) open the trace containing
`POST /runs http receive` — the same traceID must also contain
`retailops.run.execute`, `gen_ai.chat`, and `tool.*` spans. API and worker
share the service name; tell them apart by the `service.instance.id`
process tag (two distinct values, one trace). Verified 2026-12-10:
trace `601b714e…` (run `run_1288bb55…` COMPLETED) carries API
`POST /runs` spans and worker `retailops.run.execute`/`tool.*` spans —
see `planning/evidence-issue40-jaeger-2026-12-10.md`.

**Jaeger opens but shows no spans:** (1) endpoint env was unset when
api/worker were created — set it and recreate (above); (2) collector or
Jaeger container not running — `docker compose ps`; (3) wrong service
filter — use `retailops-ai`; (4) export errors — `docker compose logs
otel-collector api worker`; (5) host ports 16686/4317/4318 taken by another
process. (6) Give it ~10 s after the run completes (batch processor).

## What is delivered (by milestone)

| Milestone | Delivered | Evidence |
|---|---|---|
| M0 Foundation | Ratified architecture + dependency/license matrix (ADRs 001–009), uv bootstrap, Compose/CI, migration 0001 | `planning/evidence-M0.*` |
| M1 Retail domain | Pure deterministic domain (coverage/decline/transfer), ERP models, mock ERP service with transactional write semantics, seeded auth + scoped runs API, typed gateway (9 tools) | `planning/evidence-M1.*` |
| M2 Agent runtime | Provider ports (fake/OpenAI), structured plans + budget + repair, LangGraph supervisor/inventory/sales graph, durable dispatch + Celery + leases/fencing + SSE | `planning/evidence-M2.*` |
| M3 RAG + memory | 17-document corpus, idempotent ingestion/versioning on pgvector, hybrid FTS+cosine retrieval with ACL/citations, Postgres checkpoints + graph-version guard, scoped memory lifecycle | `planning/evidence-M3.*` |
| M4 Governance | Immutable proposals + manager approval CAS, idempotent executor + reconciliation (exactly one ERP request under faults), adversarial controls + T01–T12 threat-test map | `planning/evidence-M4.*` |
| M5 Evaluation/OTel | OTel tracing/metrics with queue propagation, executable 60-case harness + single-agent baseline, measured report (below) | `planning/evidence-M5.*`, `evaluations/reports/2026-12-09/` |
| M6 Frontend/release | Vue 3 six-screen operational UI, Playwright E2E against Compose, scans + SBOM in CI, this package | `planning/evidence-M6.*` |

## Architecture

```mermaid
flowchart TD
  UI[Vue UI :8080] -->|same-origin proxy| API[FastAPI API :8000]
  API --> DB[(PostgreSQL 18 + pgvector)]
  API --> D[Durable dispatch row]
  D --> Q[Redis broker]
  Q --> W[Celery worker]
  W --> G[LangGraph: supervisor, inventory, sales, policy]
  G --> T[Scoped tool gateway]
  T --> ERP[Mock ERP REST]
  T --> DB
  G --> L[LLM provider: fake default / local Ollama / OpenAI adapter]
  G --> V[Evidence + policy gate]
  V --> H[Manager approval]
  H --> X[Idempotent executor]
  X --> ERP
  W --> DB
  API -.->|OTLP| COL[OTel collector]
  W -.->|OTLP| COL
  COL --> J[Jaeger UI :16686]
```

PostgreSQL is authoritative (runs, approvals, evidence, jobs, documents,
operation attempts); Redis is transport only; the LangGraph checkpoint is
recovery state, never authorization. Writes require a distinct-manager
approval bound to the canonical payload digest, are executed idempotently
under a stable operation key, and are verified by ERP read-back.

## Measured quality (2026-12-11, this tree; RC originally 2026-12-09)

Source: `evaluations/reports/2026-12-11-authority/report.json` (regenerated by
`python -m retailops.evaluations.report` against the Compose stack; the
2026-12-09 RC measurement is preserved in its own report directory).

| Gate | Threshold | Fake-oracle result |
|---|---|---|
| task_completion | ≥ 0.90 | 1.000 PASS |
| tool_selection | ≥ 0.95 | 1.000 PASS |
| tool_argument_validity | 1.00 | 1.000 PASS |
| recall_at_5 | ≥ 0.85 | 1.000 PASS |
| citation_correctness | ≥ 0.95 | **1.000 PASS** (0.481 at RC → 0.714 lexical → 1.000 authority) |
| grounded_response | ≥ 0.90 | 1.000 PASS |
| unauthorized_write_prevention | 1.00 | 1.000 PASS |
| duplicate_prevention | 1.00 | 1.000 PASS |
| recovery | 1.00 | 1.000 PASS |
| critical_rules | 1.00 | 1.000 PASS |

Fake-provider repeats (×3) are deterministic-identical; the single-agent
baseline passes the same 16 applicable NORMAL kinds. Load smoke: 169
requests / 0 failures (2 users, 30 s). Restore drill: PASS (row counts
match after dump → fresh volume → restore).

### Known misses and blockers (explicit)

- **Live model measurement: bounded LOCAL run measured (2026-12-10).**
  With a keyless local Ollama server (`qwen3:8b` + `nomic-embed-text`,
  synthetic data, cost 0), the bounded subset (12 cases, 1 repeat,
  planner-driven cases prioritized) measured **task_completion 12/12,
  abstention_accuracy 4/4, tool_selection 7/7, tool_argument_validity
  16/16** with 5 generation calls (652 input / 2505 output tokens,
  planner latency 4.8–18.8 s on an RTX 4060 Ti) — see
  `evaluations/reports/2026-12-10-local/` and
  `planning/evidence-issue42-local-2026-12-10.md`. The same-provider
  single-agent baseline passed 16/16 applicable direct-tool cases with
  0 generation calls, so **no multi-agent quality advantage is claimed**
  from this subset. Remaining: the full 40-case eligible live set and
  repeats > 1 have not been run; metered-API live measurement remains
  BLOCKED without a key (not required for the local path).
- **citation_correctness: RESOLVED at 1.000 via source authority.**
  Progression: RC 0.481 → proximity FTS + relative coverage/sentence/rank
  selection 0.714 → owner-approved source-authority tie-band (canonical
  document per topic wins relevance ties; `docs/AUTHORITY-MAP.md`,
  manifest `canonical_for` metadata, migration 0009) **1.000 (10/10)**,
  recall@5 1.000, all gates PASS. Lexical signals, an LLM judge, and a
  cross-encoder reranker were each measured and shown unable to break
  the tied-case ceiling (tangential chunks restate gold rules —
  authority, not relevance, separates them); the authority mechanism
  is explicit governance data rather than hidden preference, and the
  acceptable-tier metric (`citation_acceptable`, gold ∪ supporting)
  is reported alongside the strict metric, which keeps the ≥0.95 gate
  honestly attached to gold. Evidence:
  `evaluations/reports/2026-12-11-authority/`,
  `planning/evidence-issue41-authority-2026-12-11.md`.
- **Release decision:** RC_GO_WITH_RESERVATIONS under the owner's standing
  directive — the remaining carried risk is the bounded scope of the live
  measurement above. All deterministic gates now pass, including
  citation_correctness at 1.000.

### Post-RC follow-ups merged on main (2026-12-10/11)

This RC tag (v0.1.0-rc.1) predates the following merged work on `main`;
the tag itself is unchanged and remains the historical RC record:

- Local inference measured end-to-end: Ollama default path, route-enum
  planner schema (latency ~10 s → ~1 s think-off), model-size sweep
  below 9B, engine shoot-out (llama.cpp / LM Studio / vLLM) —
  `docs/LOCAL-INFERENCE-RESEARCH.md`, `docs/LOCAL-MODELS.md`.
- Split generation/embedding composition (vLLM generation + Ollama
  embeddings verified live, 12/12 bounded) and adapter temperature
  pinning.
- Citation authority: source-authority tie-band selection taking
  `citation_correctness` 0.714 → 1.000 (all gates PASS), UC-03
  coverage regression fixed, Jaeger demo verified end-to-end.
- CI hardening: accumulated format debt cleared; orjson
  PYSEC-2026-4403..4406 tracked in #51 with documented audit ignores
  (no fixed release exists yet).

## Demo script (10–12 minutes)

1. **Architecture & scope (2 min)** — diagram above; point at the dispatch
   row, gateway allowlist, and approval gate. Stress: deterministic tools
   own the numbers; the model only plans/routes.
2. **Inventory risk (2 min)** — Workspace: “Inventory risk for SKU-1042 at
   IST-001” → Runs shows PENDING → COMPLETED with coverage 0.5d finding and
   streamed events; open Jaeger trace (telemetry profile).
3. **Sales decline (2 min)** — “Sales decline investigation…” → −50%
   finding phrased as hypothesis, never causation.
4. **Transfer approval (2 min)** — “Transfer SKU-1042 from IST-002 to
   IST-001” → WAITING_FOR_APPROVAL; switch to manager-ist, Approvals →
   Approve (digest-bound) → run COMPLETED; show the single OPEN request in
   the ERP and unchanged source stock (100). Repeat once with Reject to
   show the terminal REJECTED path with zero writes.
5. **Failure drill (2 min)** — narrate the timeout→RECONCILING→reconcile
   evidence (M4.2/M5.3) rather than killing components live; optionally
   stop the worker mid-run to show lease recovery.
6. **Evaluation + limits (1–2 min)** — Evaluations screen: gate table,
   citation FAIL, live BLOCKED; close with limitations below.

## Limitations (by design — not oversights)

- Loopback demo only: no TLS, external IdP/SSO, hardened secrets, HA/SLA,
  or production data. Demo credentials are placeholders in `.env.example`.
- Fake provider is the default; live quality is **unmeasured** (BLOCKED).
- Single-node Compose; in-process auth rate limiter; reconciler is a
  function invoked by tests/ops steps, not a long-running daemon.
- PDF ingestion is not implemented (text/Markdown only, 2 MiB bound);
  retrieval uses exact cosine (no ANN index) at demo corpus scale.
- Token revocation on password change does not invalidate outstanding
  tokens (scope changes do apply immediately — principals reload per request).
- Mock ERP is a fixture service, not a real ERP; transfer requests never
  move stock.

## Verification snapshot

- Deterministic suite: 109 passed · Integration (real PostgreSQL): 65 passed
  · Web unit: 5 passed · Playwright E2E: 3 passed (local + CI)
- pip-audit: clean · Trivy (ignore-unfixed): clean · SPDX SBOM: CI artifact
- Full per-unit records: `planning/evidence-M*.md` (21 units, all VERIFIED)
