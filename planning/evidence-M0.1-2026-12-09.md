# Work unit evidence — M0.1 (copy of planning/EVIDENCE-TEMPLATE.md, filled)

- Work unit / milestone: M0.1 — Ratify architecture and dependency matrix (M0 Foundation)
- Owner / acceptance decision: **Owner ratified 2026-12-09** (decisions D-1…D-6 in
  [COMPATIBILITY-MATRIX](../docs/COMPATIBILITY-MATRIX.md) §8; see Owner review below).
- Base commit, tested tree, final commit: **no commit — BLOCKED by owner decision.**
  At inventory the workspace was not a git repository (`git status` → fatal, exit 128;
  78 files, planning-only). On 2026-12-09 the owner directed repo name `retailops` with
  LICENSE/visibility deferred; local `git init` was then run (exit 0, empty repository,
  all files untracked). No commit was created, so no commit/tree identity exists yet.
  No AI attribution applies: no commit was created.
- Approved contracts/ADR versions: PRD, ARCHITECTURE, ROADMAP, THREAT-MODEL, REFERENCES
  and specifications as present in the v0.1 planning baseline (2026-12-07); ADR-001…009
  all PROPOSED (owner ratification is the M0.1 gate itself); ledger
  `planning/work-units.json`: 21 units, all NOT_STARTED, M0.1 first with no dependency.
- Scope and changed paths: created `docs/COMPATIBILITY-MATRIX.md` and this file.
  After owner ratification (2026-12-09), additionally: ADR-001…009 and `docs/adr/README.md`
  status lines changed PROPOSED → ACCEPTED (conditional, see C-07); matrix status/decisions
  updated; `planning/work-units.json` M0.1 entry set to VERIFIED with this evidence and
  `owner_acceptance: 2026-12-09`; `scripts/validate_plan.py` ledger assertion updated to
  encode the accepted state with evidence-file existence (no other assertions changed);
  local `git init` performed (no commit). No PRD, ARCHITECTURE, contract, fixture or
  specification content was changed. No M0.2+ work (no code, lockfile, Compose, CI,
  migrations, agents, tools, RAG, UI) was started.
- RED test or documented precondition, expected failure and actual output:
  Documentation/bootstrap precondition per AGENTS.md protocol step 3 — no RED test is
  claimed. Preconditions recorded instead: (a) `python scripts/validate_plan.py` PASS
  (exit 0) before any edit; (b) inventory showing no compatibility matrix, `pyproject.toml`,
  `uv.lock`, `package.json`, `compose.yaml`, `Makefile`, `LICENSE` or `.env.example`
  exists (all absent, exit 2 from `ls`); (c) `git status` fails (exit 128) — commit
  identity is genuinely absent, not hidden.
- GREEN targeted results: see gate table. Compatibility was proven from publisher
  metadata plus a successful out-of-repo `uv pip compile` resolution for Python 3.13
  (exit 0), and cross-checked for 3.14 (resolver exit 0, vendor classifier absent).
- Regression, integration, security and other required gates: no runtime exists, so
  integration/e2e/live-model gates are BLOCKED/N/A for M0.1 by design (they belong to
  M0.2+); the only executable regression available is `scripts/validate_plan.py`,
  re-run after edits. Fake/mock/live distinction: all evidence here is *metadata and
  resolver* evidence — no fake-provider, mock-ERP or live-model behaviour is claimed.

| Gate | Exact command | Exit code | Actual result/count | PASS/FAIL/BLOCKED/N/A | Evidence path |
|---|---|---|---|---|---|
| Precondition: static plan integrity (before edits) | `python scripts/validate_plan.py` | 0 | `PASS: static plan integrity; 21 work units, 9 ADRs, 60 case designs... Runtime NOT IMPLEMENTED; evaluation NOT EXECUTED.` | PASS | terminal output; script at `scripts/validate_plan.py` |
| Inventory: repo shape, absent runtime files | `find . -type f \| sort`, `ls pyproject.toml uv.lock package.json compose.yaml Makefile LICENSE .env.example` | 0 / 2 | 78 files; only `docs/contracts/fixtures/evaluations/planning/scripts` trees; all listed runtime files absent | PASS (precondition) | [COMPATIBILITY-MATRIX](../docs/COMPATIBILITY-MATRIX.md) §6 C-08 |
| Local toolchain versions | `python --version`, `uv --version`, `node --version`, `docker --version`, `docker compose version` | 0 | Python 3.13.15; uv 0.13.5; Node v26.8.2; Docker 29.10.1; Compose v5.8.1 | PASS | matrix §1, §4 |
| Official Python package metadata (versions, requires_python, licenses/classifiers) | `python` urllib script over `https://pypi.org/pypi/<pkg>/json` for fastapi, pydantic, sqlalchemy, alembic, langgraph, langgraph-checkpoint-postgres, celery, redis, psycopg, pytest, ruff, mypy, testcontainers, openai, opentelemetry-api/-sdk, uvicorn, httpx | 0 | Versions/licenses/`requires_python` as tabulated in matrix §1 (e.g. langgraph 1.3.0 MIT, psycopg 3.3.10 LGPL-3.0-only, celery 5.7.0 BSD-3-Clause) | PASS | matrix §1 |
| Resolver proof, Python 3.13 | `uv pip compile --python-version 3.13 <temp requirements> -o <temp compiled>` (temp dir outside repo) | 0 | Coherent set resolved incl. langgraph==1.3.0, langgraph-checkpoint-postgres==3.2.1, fastapi==0.166.0, pydantic==2.14.4, sqlalchemy==2.1.10, celery==5.7.0, psycopg==3.3.10 | PASS | matrix §1; reproducible from commands in §1 |
| Resolver check, Python 3.14 (alternative evaluated) | `uv pip compile --python-version 3.14 <temp requirements> -o <temp compiled>` | 0 | Resolves, but langgraph publishes no 3.14 classifier (only ≤3.13) → resolver-compatible, vendor-unclaimed | PASS with caveat | matrix §1, §7 |
| Frontend registry metadata | `python` urllib script over `https://registry.npmjs.org/<pkg>/latest` for vue, vite, typescript, @vitejs/plugin-vue, vue-tsc, pinia, vue-router | 0 | vue 3.5.47 MIT; vite 8.4.2 (node ^20.19.0 \|\| >=22.12.0); typescript 7.0.2 Apache-2.0; vue-tsc 3.4.1 peer typescript>=5.0.0 | PASS | matrix §4 |
| Lifecycle / support windows | webfetch `nodejs Release schedule.json`, `postgresql.org/support/versioning/`, `devguide.python.org/versions/` | 0 | Node 20 EOL 2026-04-30, 24 LTS to 2028-04-30; PG18 supported to 2030-11-14 (19 released 2026-11-19); Python 3.13 security-only EOL 2029-10, 3.10 EOL 2026-10-01 | PASS | matrix §1, §3, §4 |
| Container image availability (pgvector/redis/jaeger) | Docker Hub registry API (`hub.docker.com/v2/repositories/.../tags`) + pgvector GitHub README/LICENSE | 0 | `pgvector/pgvector:1.0.0-pg18` exists (2026-12-08, amd64+arm64); `redis:8.8.6` current; jaeger all-in-one latest explicit 1.76.0 | PASS (metadata only; pull/run is M0.3) | matrix §3 |
| Server/client license split (Redis) | fetch `redis/redis LICENSE.txt`, `redis/redis-py LICENSE` | 0 | Server >=8 tri-license RSALv2/SSPLv1/AGPLv3; redis-py client MIT | PASS (finding recorded as C-06/D-3) | matrix §3, §6 |
| Framework conventions (LangGraph checkpoint + fault tolerance) | Context7 query-docs on official LangGraph docs (`/websites/langchain_oss_python_langgraph`): PostgresSaver `setup()`, AsyncPostgresSaver, at-least-once node replay | 0 | Docs confirm ARCHITECTURE/ADR-007 assumptions; `setup()` required once; retries re-run whole nodes | PASS | matrix §2 |
| Regression after edits: static plan integrity | `python scripts/validate_plan.py` | 0 | Re-run after creating the two M0.1 files; link/JSON/ledger assertions still hold (ledger untouched, all NOT_STARTED) | PASS | terminal output (this record) |
| Commit/tree identity | `git status` (at inventory) → `git init` (after D-4) | 128 → 0 | Initially `fatal: not a git repository`; local empty repo initialised 2026-12-09 (repo name `retailops`), all files untracked, **no commit created** | BLOCKED (commit identity; by owner deferral) | matrix §6 C-01, §8 D-4 |
| Repo LICENSE / visibility | `ls LICENSE` | 2 | Absent; owner explicitly deferred the choice on 2026-12-09 (repo name `retailops` recorded meanwhile) | BLOCKED (deferred by owner) | matrix §6 C-02, §8 D-4 |
| Owner ratification of stack incl. Redis (D-1…D-3, D-5, D-6) | owner decisions recorded 2026-12-09 | — | Stack accepted; PostgreSQL 18 confirmed; Redis 8.x pinned (demo scope, SBOM, Valkey re-evaluation condition); ADR-001…009 accepted conditional on M5 measurable validation (C-07); all risks assigned to Owner | PASS | matrix §8, §9; ADR status lines |
| Ledger + validator update for ratified state | `python scripts/validate_plan.py` (after edits) | 0 | M0.1 VERIFIED with evidence files present; remaining 20 units still NOT_STARTED; all other pre-existing assertions unchanged | PASS | this record; `scripts/validate_plan.py` |
| Integration (Postgres/pgvector, Redis/Celery, checkpoint restart) | — | — | No implementation exists; belongs to M0.2/M0.3 and later | BLOCKED (by design, M0.1 docs-only) | matrix §10 |
| Live-model / evaluation execution | — | — | No provider, harness or credentials in scope for M0.1; opt-in from M2/M5 | N/A | PRD FR-07, ROADMAP |

## Self-review

- **Correctness:** every version/license claim traces to PyPI/npm/Docker Hub/publisher
  metadata fetched 2026-12-09 or to the named publisher pages; the resolver proof was
  executed, not asserted. Known limit: "latest at access" ages immediately — the matrix
  says so and M0.2 must lock.
- **Boundary and scope:** initially two new files only and the ledger deliberately
  untouched (C-03), because updating it before owner acceptance would falsely imply
  VERIFIED. After the owner's explicit ratification on 2026-12-09, the ledger and ADR
  statuses were updated to the accepted state and the one validator assertion encoding
  the pre-execution snapshot was updated to require VERIFIED-plus-evidence-existence
  for M0.1 (stricter, not weaker; all other assertions unchanged). Still no M0.2 work
  started (no code/lockfile/Compose/CI), no commit created.
- **Idiomatic usage:** matrix follows existing doc conventions (tables, dated status,
  relative links) and the evidence template exactly; no new tooling or abstraction added.
- **Error paths:** ambiguous/unsupported items are recorded as BLOCKED or as caveated
  PASS-with-caveat (3.14, TS7/vue-tsc), never upgraded to PASS. 404s encountered
  (pgvector GitHub `releases/latest`, postgres LICENSE path) were worked around via
  tags/README and the postgresql.org licence page respectively, and do not affect claims.
- **Auth/security:** no credentials, secrets or real data touched; no network calls
  beyond public registries/docs. Supply-chain posture (lockfile, digest/SHA pinning,
  SBOM) is recorded as M0.2/M0.3/M6 obligations (T10), not claimed as done.
- **Migration/rollback:** none — documentation-only change set; rollback is deleting the
  two new files. No schema or contract change.
- **Observability:** OTel convention pinning (0.67b1) and GenAI stability risk recorded
  (R-07); no telemetry implemented or claimed.
- **Test adequacy:** for a documentation work unit, `validate_plan.py` (links, JSON,
  ledger, fixture goldens) plus executed resolver compiles are the proportionate gates;
  runtime/integration tests cannot exist before M0.2 and are honestly BLOCKED/N/A.
- **Dependency/security risks:** same-week vendor releases (R-01), Redis tri-license
  (R-02), psycopg LGPL (R-03), LangGraph checkpoint churn (R-04) — all in the risk
  register with owner roles and gates. Alternatives and trade-offs: matrix §7
  (Python 3.13 vs 3.14/3.12; PG18 vs 19; Redis 8 vs 7.2 vs Valkey; psycopg vs asyncpg;
  LangGraph vs custom state machine/frameworks; Node 24 vs 22/26; uv vs Poetry;
  durable-dispatch architecture vs sync/Redis-only).
- **Unverified claims and blockers:** image pull/run (M0.3), lockfile reproducibility
  (M0.2), TS7/vue-tsc behaviour (M6.1), Valkey/Celery compatibility (only if D-3 selects
  it), git/License identity (D-4), named risk owners (D-6).

## Owner review

- Proposed status (agent, before decision): M0.1 deliverables complete; conditional PASS
  subject to owner decisions D-1…D-6.
- **Explicit owner decision: ACCEPTED, 2026-12-09.** D-1 stack accepted as proposed;
  D-2 PostgreSQL 18 (recommended option) confirmed; D-3 Redis 8.x pinned for demo scope
  confirmed after agent recommendation (SBOM recording + Valkey re-evaluation condition
  before any redistribution/service offering); D-4 repo name `retailops`, local git
  initialised, LICENSE/visibility deferred by owner, no commit yet; D-5 ADR-001…009
  accepted conditionally (standards/plan compliance verified in M0.1; measurable
  per-ADR validation criteria to be recorded by M5, C-07); D-6 all risks R-01…R-09
  assigned to the Owner.
- Resulting status: **M0.1 VERIFIED** (supporting evidence this record + the matrix;
  owner acceptance recorded in `planning/work-units.json`). Open items carried forward,
  not blockers to M0.1 closure: first commit + LICENSE/visibility (D-4 remainder),
  Redis digest pinning and SBOM entry (M0.3/M6), per-ADR measurable validation (by M5).
- Unresolved risks: R-01…R-09 (matrix §9), all owned by the Owner.
- Next work unit: M0.2 — **not started**. Per roadmap sequencing, M0.2 requires an
  explicit owner GO beyond M0.1 ratification; none was given in the 2026-12-09 decisions.
