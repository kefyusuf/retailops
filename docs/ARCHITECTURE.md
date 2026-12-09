# Architecture
## Context
Vue UI -> FastAPI API -> application services -> LangGraph runtime (worker) -> tool gateway -> mock ERP REST adapter. Policy retrieval -> PostgreSQL FTS + pgvector. LLM gateway -> reference provider/fake. PostgreSQL is authoritative for runs, approvals, evidence, jobs, document versions and request reconciliation. Redis is a broker, not business truth. Jaeger receives OpenTelemetry traces. API and worker are two process roles of one codebase; mock ERP is a separate small fixture service to exercise remote failure boundaries.

```mermaid
flowchart TD
  UI[Vue UI] --> API[FastAPI API]
  API --> DB[(PostgreSQL)]
  API --> D[Durable dispatch]
  D --> Q[Redis broker]
  Q --> W[Celery worker]
  W --> G[LangGraph]
  G --> S[Supervisor]
  S --> I[Inventory agent]
  S --> A[Sales agent]
  S --> P[Policy agent]
  I --> T[Scoped tool gateway]
  A --> T
  P --> T
  T --> ERP[Mock ERP REST]
  T --> DB
  G --> L[LLM adapter]
  G --> V[Evidence and policy gate]
  V --> H[Approval state]
  H --> X[Idempotent executor]
  X --> ERP
  W --> DB
  API --> O[OTel / Jaeger]
  W --> O
```

## Boundaries and dependencies
`domain`: business entities, value objects, deterministic calculations, no FastAPI/LangGraph/SQLAlchemy imports. `application`: use cases, ports, policy authorization, run coordinator; depends on domain. `agents`, `orchestration`, `rag`, `tools`, `providers`: adapters and orchestration implementing application ports; no direct agent-to-ERP or unrestricted DB access. `infrastructure`: ORM, checkpoint storage, job dispatch, ERP transport and telemetry. `api`: routing, DTO mapping and auth dependencies. Composition root wires concrete adapters. Avoid an interface per trivial function; use ports only at external or substitution boundaries.

## Process and consistency
POST run stores run + durable dispatch row in one DB transaction; dispatcher publishes run ID to Celery (duplicate publish acceptable). Periodic reconciliation republishes unclaimed/stale eligible dispatch rows. Worker acquires per-run lease with fencing token; stale workers cannot update run or commit a new operation. Lease renewal and concurrency tests required. DB transaction boundaries cover local writes only; never hold a DB transaction open across model/ERP calls. Persist a stable operation key before outbound write. ERP deduplicates key + payload hash and exposes read-back; on ambiguous outcome reconcile, never invent success or retry with a new key. If reconciliation unavailable, remain RECONCILING, escalate on budget expiry. Manual operators cannot bypass policy gates. LangGraph checkpoint is recovery state, not authoritative authorization or approval state. Resume reloads server-side approval and business preconditions. Persist events with monotonic per-run sequence and authorize SSE replay.

## Proposed repository target (implemented incrementally)
`apps/api/src/retailops/{api,domain,application,agents,orchestration,tools,rag,memory,policies,providers,integrations,observability,infrastructure}`; `apps/web`; `apps/mock_erp`; `tests/{unit,integration,contract,e2e,security}`; `migrations`; `infra/{docker,telemetry}`; `.github/workflows`; `compose.yaml`; `pyproject.toml`; `uv.lock`; `Makefile`. Do not create empty modules merely to match the diagram.

## Design trade-offs
Use deterministic service calculations rather than LLM arithmetic. Use explicit graph routes, not free conversation. Compare against a single-agent tool-enabled baseline on the same fixtures and budget; multi-agent is a hypothesis, not an automatic improvement. Postgres + exact vector search first (small corpus); add approximate index only after measured need. Separate provider interface for generation and embeddings; do not assume OpenAI-compatible APIs share semantics.

See [logical data model](specifications/DATA-MODEL.md) for ownership, integrity constraints and transaction boundaries.
