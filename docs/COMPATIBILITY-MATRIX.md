# Compatibility and license matrix — M0.1

- **Access date:** 2026-12-09
- **Status:** RATIFIED by owner 2026-12-09 (M0.1 acceptance), with decisions D-1…D-6
  recorded in §8. Ratification is conditional on measurable per-ADR validation criteria
  being recorded against milestone evidence by M5 (C-07). Nothing in this matrix
  silently changed the approved baseline; the owner decisions in §8 are the only changes.
- **Scope:** M0.1 only (see [M0.1](roadmap/M0.1.md)). No code, lockfile, image pin or
  infrastructure is created by this document. "Latest at access" is evidence, **not** a pin:
  M0.2 must resolve and lock a coherent set with `uv` and record the locked versions.
- **Method:** official registries and publisher documentation only — PyPI JSON API
  (`https://pypi.org/pypi/<package>/json`), npm registry, Docker Hub registry API,
  python.org devguide, nodejs.org release schedule, postgresql.org versioning page,
  publisher GitHub repositories, and Context7-served LangGraph official docs
  (accessed 2026-12-09). Licensing notes are factual summaries of publisher metadata,
  not legal advice.

## 1. Python runtime and packages (PyPI, latest published at access)

Baseline requires Python 3.13 ([README](../README.md) planned stack). Python 3.13 is in
its security-only phase (EOL 2029-10, PEP 719); 3.14 is in bugfix phase; 3.15 entered
bugfix phase 2026-10-09; 3.10 reached end-of-life 2026-10-01
([python.org devguide versions](https://devguide.python.org/versions/)).

| Package | Latest at access | `requires_python` | License (publisher metadata) | Explicitly classified for 3.13? |
|---|---|---|---|---|
| fastapi | 0.166.0 (2026-12-09) | >=3.11 | MIT | yes (3.11–3.15) |
| pydantic | 2.14.4 | >=3.10 | MIT | yes |
| sqlalchemy | 2.1.10 | >=3.11 | MIT | yes (2.x line as planned) |
| alembic | 1.20.1 | >=3.10 (requires SQLAlchemy>=2.0) | MIT | yes |
| langgraph | 1.3.0 (2026-12-08) | >=3.11, pydantic>=2.7.4 | MIT | **yes — but only up to 3.13** (no 3.14/3.15 classifier) |
| langgraph-checkpoint-postgres | 3.2.1 | >=3.10 | MIT | no classifiers published; requires langgraph-checkpoint >=4.3.0,<5.0.0 and psycopg>=3.2.0 |
| celery | 5.7.0 | >=3.10 | BSD-3-Clause | yes (up to 3.14) |
| redis (client) | 8.2.0 | >=3.11 | MIT | yes (3.11–3.15) |
| psycopg [.binary,.pool] | 3.3.10 | >=3.10 | **LGPL-3.0-only** | yes |
| pytest | 9.2.0 | >=3.10 | MIT | yes |
| ruff | 0.17.6 | >=3.7 | MIT | yes |
| mypy | 2.4.1 | >=3.10 | MIT | yes |
| testcontainers | 4.15.0 | >=3.10 | Apache-2.0 | yes (up to 3.14) |
| openai (reference adapter only) | 3.66.0 | >=3.10 | Apache-2.0 | yes (up to 3.14) |
| uvicorn | 0.56.0 | >=3.11 | BSD-3-Clause | yes |
| httpx | 0.29.0 | >=3.10 | BSD-3-Clause | yes (up to 3.14) |
| opentelemetry-api / -sdk | 1.46.1 | >=3.10 | Apache-2.0 | yes; SDK pins semantic-conventions 0.67b1 (pre-1.0) |

Resolver proof (outside the repository, 2026-12-09): `uv pip compile --python-version 3.13`
over the package set above exited 0 and resolved, among others, fastapi==0.166.0,
pydantic==2.14.4 (pydantic-core==2.50.5), sqlalchemy==2.1.10, alembic==1.20.1,
langgraph==1.3.0, langgraph-checkpoint==4.3.2, langgraph-checkpoint-postgres==3.2.1,
psycopg==3.3.10 (+psycopg-binary, psycopg-pool==3.3.4), celery==5.7.0, redis==8.2.0,
pytest==9.2.0, ruff==0.17.6, mypy==2.4.1, testcontainers==4.15.0, openai==3.66.0,
opentelemetry-sdk==1.46.1, uvicorn==0.56.0, httpx==0.29.0. The same compile for
`--python-version 3.14` also exited 0 — `requires_python` allows 3.14 — but LangGraph
does not publish a 3.14 support classifier, so 3.14 is *resolver-compatible yet
vendor-unclaimed*. This is the concrete reason the 3.13 baseline is retained (see §7).

Freshness caution: fastapi 0.166.0 was published 2026-12-09 and langgraph 1.3.0 on
2026-12-08 — the day of / day before access. M0.2 must not assume same-week releases are
regression-free; lock, then prove with the M0.2 health/config tests, stepping back a
patch if needed.

Local toolchain at access: `python` 3.13.15 (uv also offers 3.13.17), `uv` 0.13.5
(latest upstream 0.13.13, 2026-12-04). No `pyproject.toml`/`uv.lock` exists yet — expected,
M0.2 owns them; the exact `uv` version must be pinned in CI, not floated.

## 2. Framework conventions verified against official docs

- **LangGraph persistence:** `PostgresSaver` / `AsyncPostgresSaver` from
  `langgraph-checkpoint-postgres`; `setup()` must be called once to create/checkpoint
  tables; `thread_id` in graph config maps one-to-one to a run (matches DATA-MODEL).
  Node execution is **at-least-once**: a retry or resume re-runs a node from its start,
  so replay-safe nodes and stable idempotency keys derived from durable state are
  required. This confirms ARCHITECTURE/ADR-007 assumptions verbatim
  ([LangGraph persistence](https://docs.langchain.com/oss/python/langgraph/persistence),
  [fault tolerance](https://docs.langchain.com/oss/python/langgraph/fault-tolerance)).
- **FastAPI/Pydantic 2:** current FastAPI requires pydantic>=2.9.0; Pydantic remains
  v2 (2.14.4, pydantic-core pinned exactly by Pydantic). Strict/tool contracts in
  TOOL-CONTRACT should use `model_config` strict + `extra="forbid"` idiomatically in M1.
- **SQLAlchemy 2 / Alembic:** Alembic 1.20.1 requires SQLAlchemy>=2.0. One driver
  (psycopg 3, sync + async DBAPI split) can serve SQLAlchemy async, Alembic sync
  migrations, and the LangGraph Postgres checkpointer — avoiding a second driver
  (asyncpg 0.32.0, Apache-2.0, exists as an alternative; dual-driver complexity rejected
  for MVP, §7).
- **Celery/Redis:** architecture treats Redis strictly as broker and PostgreSQL as
  truth (durable dispatch row + reconciler), which is the correct posture for
  at-least-once broker delivery. No change proposed.
- **OpenTelemetry:** SDK 1.46.1 pins `opentelemetry-semantic-conventions==0.67b1`;
  GenAI conventions remain pre-1.0. ADR-009/REFERENCES already require pinning the
  convention revision and recording stability — retain, and do not build application
  semantics on unstable GenAI fields.

## 3. Infrastructure images and services (Docker Hub / publisher pages)

| Component | Current evidence at access | License | Notes |
|---|---|---|---|
| PostgreSQL 18 | 18.x supported until 2030-11-14; current minor 18.7 ([versioning](https://www.postgresql.org/support/versioning/)). PostgreSQL 19 was released 2026-11-19. | PostgreSQL License (permissive, BSD-like) | Baseline PG18 retained; see §7 trade-off vs PG19. |
| pgvector | v1.0.0 (current tag series); Docker tags `1.0.0-pg18`, `1.0.0-pg18-trixie`, `pg18` updated 2026-12-08, linux/amd64+arm64; supports PostgreSQL 15+ ([pgvector](https://github.com/pgvector/pgvector)) | PostgreSQL License | 1.0 enables HNSW iterative scans by default — irrelevant to the planned exact-search-first design, noted for M3. Pin by digest in M0.3, do not pull floating tags. |
| Redis server | `redis:8.8.6` series (2026-12-08) | **Tri-license RSALv2 / SSPLv1 / AGPLv3 for Redis >=8** (redis-py *client* is MIT — different artifact) | **Decided D-3 (2026-12-09): Redis 8.x pinned, demo scope**, digest-pinned in M0.3, SBOM-recorded; Valkey re-evaluation condition before redistribution/service use. See §7. |
| Jaeger | Docker Hub `jaegertracing/all-in-one` latest explicit tag 1.76.0 (2025-12-03) | Apache-2.0 | Telemetry profile only (DEPLOYMENT). OTel Collector may supersede all-in-one; decide in M0.3/M5.1, not here. |
| Docker / Compose (local) | Docker 29.10.1, Compose v5.8.1 present locally | Apache-2.0 (Docker Engine) | No images were pulled for this matrix (M0.3 owns Compose); existing local images belong to other projects and are not evidence for this one. |

## 4. Frontend (npm registry, latest at access)

| Package | Latest at access | Engine / peer constraint | License |
|---|---|---|---|
| vue | 3.5.47 | — | MIT |
| vite | 8.4.2 | node `^20.19.0 \|\| >=22.12.0` | MIT |
| @vitejs/plugin-vue | 6.1.1 | node `^20.19.0 \|\| >=22.12.0` | MIT |
| typescript | 7.0.2 | node >=16.20.0 | Apache-2.0 |
| vue-tsc | 3.4.1 | peer typescript >=5.0.0 | MIT |

Node lifecycle ([release schedule](https://github.com/nodejs/Release/blob/main/schedule.json)):
Node 20 reached end-of-life 2026-04-30 — Vite 8's `^20.19.0` engine range must not be read
as licence to run EOL Node. Node 22 LTS ends 2027-04-30; **Node 24 LTS (Krypton) ends
2028-04-30**; Node 26 LTS (Lithium, LTS since 2026-10-28) ends 2029-04-30.
Local Node is v26.8.2 — valid LTS, but it is **not** the recommended CI pin (§7 proposes
24 LTS as the proven middle; ecosystem lag is the same argument as Python 3.14).
TypeScript 7.0.2 is a new major; `vue-tsc` peer range admits it textually, but actual
The web UI bundles the Schibsted Grotesk font (`@fontsource-variable/schibsted-grotesk`
5.3.1, SIL Open Font License 1.1), so it loads nothing from other hosts. `@axe-core/playwright`
4.14.1 (MPL-2.0) runs the accessibility checks and is a development dependency only.

Vue SFC type-check compatibility is unproven until the frontend scaffold (M6.1) and must
be verified there, falling back to the latest proven 5.x/6.x line if needed.
Pinia/vue-router exist (MIT) but no frontend state/routing decision is recorded in the
baseline — that choice belongs to M6.1, not M0.1.

## 5. Industry-standard references (status)

Already registered in [REFERENCES](REFERENCES.md) and consistent with the specs:
RFC 9457 problem details (API-CONTRACT errors), JSON Schema 2020-12 (contracts/*.schema.json
carry the 2020-12 `$schema`), OWASP Agentic Applications 2026 as guidance only
(THREAT-MODEL, not a certification claim), OpenTelemetry semantic conventions with pinned
revision, GitHub Actions least-privilege + SHA pinning guidance (applies at M0.3; no
workflows exist yet). No standard was found to conflict with the planned stack.

## 6. Inconsistency and discrepancy register

| ID | Finding | Evidence | Disposition |
|---|---|---|---|
| C-01 | Repository was not a git repository at inventory; no commit/tree identity existed. | `git status` → fatal, exit 128 at inventory; after owner decision, `git init` exit 0 (2026-12-09) | Local git initialised under repo name `retailops` (D-4); **no commit created yet** and visibility undecided. Commit-identity gate remains BLOCKED until owner directs a first commit — never recorded as PASS. |
| C-02 | No `LICENSE` file; owner has not chosen repo license/visibility. | START-HERE/CONTRIBUTING state this explicitly; `ls LICENSE` absent | Owner deferred the license decision (D-4, 2026-12-09): repo name `retailops` recorded, LICENSE/visibility later. Agent must not silently assign one. |
| C-03 | `scripts/validate_plan.py` originally asserted every work unit is `NOT_STARTED` with empty evidence — a pre-execution snapshot assumption. | validator source + `planning/work-units.json` (21 units, all NOT_STARTED at inventory) | **Resolved on ratification (2026-12-09):** ledger M0.1 set to VERIFIED with evidence paths; the one validator assertion was updated to require VERIFIED + owner acceptance + existing evidence files for M0.1 (all other assertions unchanged, validator re-run PASS). |
| C-04 | Node version is pinned nowhere in the baseline, while local Node (26.8.2) differs from the proposed CI pin (24 LTS). | §4 | Proposal in §7; pin `.nvmrc`/CI in M0.2/M6.1 as applicable. |
| C-05 | PostgreSQL baseline says 18 while 19 is now released and current. | postgresql.org versioning page | Not an incompatibility — a choice. Trade-off §7, decision D-2. |
| C-06 | Redis server >=8 license changed to RSALv2/SSPLv1/AGPLv3 tri-license; baseline documents do not mention server licensing (only `redis` client is MIT). | redis/redis LICENSE.txt | Owner decision D-3 with alternatives §7. |
| C-07 | ADR-001…009 share identical boilerplate Context/Validation sections; per-decision validation criteria are generic ("verify gates"). | docs/adr/*.md | Ratifying as-is risks rubber-stamping. Proposal: ratify with the §8 conditions or amend in a follow-up owner-approved pass; do not silently rewrite ADRs in M0.1. |
| C-08 | TEST-STRATEGY target commands (`uv sync --locked`, `mypy apps/api/src`, pytest markers) reference files that do not exist yet. | tree inventory: no `pyproject.toml`, `apps/`, `compose.yaml`, `Makefile`, `.github/` | Expected pre-M0.2 state, already labelled "target commands" in docs. Not drift to fix in M0.1. |
| C-09 | Roadmap compresses M0 (3 work units) into 2 days while also claiming M2.3 (durable dispatch + leases + fencing + SSE) as one day inside a 21-day aggressive target. PRD already discloses the estimate is "not a delivery promise". | ROADMAP.md, PRD.md Release | Retained as schedule risk R-06; recommend owner re-baseline after M0.2/M2.3 evidence, not silent scope cuts. |
| C-10 | No frontend package pins exist, and TypeScript 7 / vue-tsc compatibility is textual only. | §4 | Verify at M6.1 scaffold; M0.1 records the risk (R-05). |

No disagreement was found between PRD business rules (integer kuruş, UTC storage,
Europe/Istanbul business dates, coverage/transfer formulas) and TOOL/DATA/EVIDENCE/
VERIFICATION contracts; they are mutually consistent.

## 7. Alternatives evaluated (recommendations are proposals, baseline unchanged)

| Choice | Baseline (retain?) | Alternatives considered | Trade-off | Recommendation |
|---|---|---|---|---|
| Python 3.13 | **Retain** | 3.14 (resolver OK, LangGraph unclaimed, security-only soon for 3.13 is acceptable — EOL 2029-10) / 3.12 (older, EOL 2028-10, no benefit) | 3.13 is the newest version *every* key package explicitly classifies as supported. | Pin `3.13.x` in M0.2 via uv; revisit at M6. |
| PostgreSQL 18 + pgvector 1.0.0 | **Retain** | PG19 (3 weeks old at access, new-major risk) / PG17 (less current) | PG18.7 is supported to 2030, pgvector `1.0.0-pg18` image exists and current. | Stay PG18; digest-pin in M0.3; revisit PG19 at release. |
| Broker: Celery + Redis server | Retain Celery + **Redis 8.x pinned, demo scope (D-3 decided 2026-12-09)** | Redis 7.2 (BSD-3, older line, patch risk) / Valkey (BSD fork of pre-transition Redis; Celery/kombu compatibility plausible but unproven here) / arq or dramatiq instead of Celery | Valkey avoids source-available licensing but adds an unproven broker-compat proof obligation in M2.3/M0.3. Redis 8 is fine for a local demo but problematic if images are redistributed/offered as a service — that future case triggers the recorded Valkey re-evaluation condition. | **Decided (D-3): Redis 8.8.x-series pinned by digest in M0.3**, license recorded in SBOM; re-evaluate Valkey before any redistribution/service offering. |
| DB driver: psycopg 3 | **Retain** (LGPL-3.0-only) | asyncpg (Apache-2.0) for app + psycopg still required by checkpointer | LGPL obligations are manageable for an unmodified dependency but must be recorded in SBOM/release notes (T10). Dual drivers double dialect/migration surface. | Single psycopg driver; record LGPL in SBOM at M6. |
| Orchestration: LangGraph | **Retain** (ADR-002) | Custom state machine (less framework risk, more hand-rolled checkpoint/replay bugs) / CrewAI, AutoGen (weaker fit to bounded-graph + durable checkpoint requirements) | LangGraph 1.3 docs confirm needed semantics; baseline comparison in M5 guards the multi-agent hypothesis. | Ratify ADR-002 with pinned graph/checkpoint versions. |
| Node: 24 LTS | **Adopt as proposal** | 22 LTS (ends 2027-04, shorter runway) / 26 LTS local (just entered LTS 2026-10-28, ecosystem lag) | 24 balances runway (2028-04) and ecosystem maturity; satisfies Vite 8 engines. | Pin Node 24 LTS in CI/frontend tooling; note local 26.8.2 difference (C-04). |
| Package manager: uv | **Retain** | Poetry / pip-tools | uv is already the documented target, resolves the full set today, one lockfile for app+tools. | Pin uv version in CI (M0.2/M0.3); local 0.13.5 vs latest 0.13.13 noted. |
| Execution architecture: PG durable dispatch + Celery + leases/fencing | **Retain** (ADR-007, FR-05/06) | Synchronous API execution / Redis-only jobs | Simplest alternatives cannot satisfy the crash matrix (TEST-STRATEGY) or at-least-once reconciliation. Cost is real complexity concentrated in M2.3 (R-06). | Retain; owner accepts schedule risk or explicitly descopes FR-06 via superseding ADR — agent must not descope silently. |

Unnecessary-complexity check: mock ERP as a separate service, dispatcher/reconciler,
OTel/Jaeger profile and pgvector are each tied to a stated requirement/threat
(remote failure boundary, lost-dispatch T11, observability FR-08, RAG FR-03) and gated
incrementally by milestone. No additional service, framework or abstraction is proposed
by M0.1. Conversely, the lease/fencing/dispatcher trio is the single largest complexity
risk and is flagged rather than minimised away.

## 8. Owner decisions (recorded 2026-12-09)

- **D-1 Ratify stack — ACCEPTED:** Python 3.13.x, uv, FastAPI, Pydantic 2, SQLAlchemy 2,
  Alembic, LangGraph 1.x + `langgraph-checkpoint-postgres`, PostgreSQL 18 + pgvector 1.0.0,
  Celery, Vue 3/TypeScript/Vite on Node 24 LTS, pytest/Ruff/mypy/Testcontainers,
  OpenTelemetry/Jaeger — with exact pins locked in M0.2/M0.3, not taken from §1/§4
  "latest at access" values.
- **D-2 PostgreSQL major — 18 CONFIRMED** (recommended option), over newly released 19.
- **D-3 Redis server license posture — Redis 8.x PINNED (demo scope) CONFIRMED:**
  pinned 8.8.x-series image by digest in M0.3, server license recorded in the SBOM.
  Rationale: official Celery/kombu broker path with no unproven compatibility gate in
  this project. Condition recorded: if the project later redistributes images or offers
  Redis as a service, migration to Valkey (BSD) must be evaluated before that release.
  Alternatives rejected for now: Valkey (license-clean but broker compatibility unproven
  here, proof gate in M0.3 either way) and Redis 7.2 (older line, patch risk).
- **D-4 Repository identity — PARTIALLY DECIDED:** repo name `retailops`; local
  `git init` performed 2026-12-09 (exit 0); LICENSE and visibility explicitly deferred
  by owner. No commit created yet; commit-identity gate stays BLOCKED until the owner
  directs a first commit. No AI attribution is added to any commit.
- **D-5 ADR ratification — ACCEPTED WITH CONDITION:** ADR-001…009 accepted because the
  M0.1 review found no conflict with industry standards (RFC 9457, JSON Schema 2020-12,
  OWASP Agentic guidance, pinned OTel conventions) or the project plan; condition:
  measurable per-ADR validation criteria recorded against milestone evidence by M5
  (C-07). ADR statuses and `planning/work-units.json` updated accordingly (M0.1 VERIFIED).
- **D-6 Risk ownership — ALL RISKS ASSIGNED TO THE OWNER** (2026-12-09), see §9.

## 9. Risk register (M0)

| ID | Risk | Likelihood / impact | Owner (role) | Mitigation / gate |
|---|---|---|---|---|
| R-01 | Same-week pins (fastapi 0.166.0, langgraph 1.3.0) regress | Medium / Medium | Owner (assigned 2026-12-09) | M0.2 lock + health tests; step back a patch on failure; never float latest in CI. |
| R-02 | Redis 8 tri-license conflicts with future redistribution/SaaS intent | Low (demo) / High (if redistributed) | Owner (assigned 2026-12-09) | D-3 before M0.3 Compose; SBOM records server license separately from client. |
| R-03 | psycopg LGPL-3.0-only obligations missed at release | Low / Medium | Owner (assigned 2026-12-09) | Record in SBOM + release notes at M6 (T10); legal review before any commercial distribution. |
| R-04 | LangGraph 1.x checkpoint schema churn breaks resume across upgrades | Medium / High | Owner (assigned 2026-12-09) | Pin versions; MEMORY-SPEC requires graph/schema versioning and BLOCKED (not silent resume) on incompatibility; test in M3.3. |
| R-05 | TypeScript 7 / vue-tsc / Vite 8 incompatibility discovered late (M6.1) | Medium / Low | Owner (assigned 2026-12-09) | Proof at frontend scaffold; fall back to proven TS line; frontend is last milestone so blast radius is contained. |
| R-06 | M2.3 durable dispatch (lease+fencing+reconciler+SSE) exceeds 1-day allocation; 21-day plan slips | High / Medium | Owner (assigned 2026-12-09) | Re-baseline after M0.2 evidence; protect FR-06/crash-matrix scope — descope only via superseding ADR. |
| R-07 | OTel GenAI semantic conventions (0.67b1-era) change under the app | Medium / Low | Owner (assigned 2026-12-09) | Pin convention revision; keep GenAI fields additive/optional; record version in evidence (ADR-009). |
| R-08 | Windows-local vs Linux-CI drift (Node 26 vs 24, Python patch, uvloop/win32 extras, Celery worker on Windows) | Medium / Medium | Owner (assigned 2026-12-09) | Explicit pins (.python-version, Node pin, uv pin); run worker in container; CI is Linux truth for gates. |
| R-09 | No git/License delays attribution of evidence and public release | High (until D-4) / Low | Owner (assigned 2026-12-09) | D-4 in M0.1 review; evidence records use dates + file inventory until a tree exists. |

## 10. Non-claims

This matrix proves metadata compatibility and resolver installability on 2026-12-09.
It does **not** prove runtime behaviour: no application code, migrations, Compose stack,
CI run, model call or evaluation exists yet (README status accurate). Image pull/run
proof, lockfile reproducibility and framework behaviour tests belong to M0.2/M0.3 and
later gates, and must be recorded separately — not inferred from this document.
