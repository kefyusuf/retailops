# Work unit evidence — M6.2 (copy of planning/EVIDENCE-TEMPLATE.md, filled)

- Work unit / milestone: M6.2 — End-to-end and deployment (M6)
- Owner / acceptance decision: **Accepted under the owner's standing directive of
  2026-12-09.** Issue #34, branch `m6.2-e2e-deployment`, RED then GREEN commits, PR merge.
- Base commit: `95b22b0` (M6.1 merge).
- Approved contracts: DEPLOYMENT (Compose profiles, pinning, loopback, explicit
  migrations, make targets), TEST-STRATEGY (Playwright E2E, scans, SBOM).
- Scope:
  - Compose `web` service (Node 24 build → nginx 1.29, digest-pinned; SPA
    fallback + same-origin API proxy with per-request DNS resolution and SSE
    buffering-off) on loopback :8080; telemetry profile from M5.1 retained.
  - `Makefile`: bootstrap/up/migrate/seed/test/demo/down (verified by executing
    the identical command sequence locally; `make` itself is unavailable in
    this Windows shell — noted honestly below).
  - Playwright E2E (`apps/web/e2e/demo.spec.ts`): UC-03 approval completion,
    manager rejection terminal, SSE reconnect with dedupe.
  - CI: new `web` (typecheck/lint/unit), `e2e` (Compose bootstrap + Playwright
    Chromium with trace upload), and `scan` (pip-audit strict on a filtered
    export, Trivy HIGH/CRITICAL ignore-unfixed on api+web images, SPDX SBOM
    artifact) jobs; all actions SHA-pinned, permissions read-only.
  - Production bug found by E2E: concurrent `saver.setup()` calls from forked
    Celery children deadlocked on `CREATE INDEX CONCURRENTLY` while sibling
    sessions held snapshots. Fixed properly: checkpoint tables are now created
    by Alembic migration 0008 (saver's own DDL, non-concurrent indexes at
    migration time on empty tables), worker validates migration completeness
    under an advisory lock and fails fast instead of running DDL at runtime,
    worker concurrency=1, mock-erp dependency added to worker startup.
- RED: Playwright spec failed before web service/config existed.
- GREEN local evidence:
  - Fresh stack: `docker compose down -v` → `up -d --build` (all services incl.
    web healthy), `alembic upgrade head` (0008 applied), corpus seed
    `ingested=17 failed=0`, users seeded.
  - Playwright: **3 passed** (UC-03 approve completes, rejection terminal,
    SSE reconnect after dropped connection with no duplicate events).
  - pip-audit (export-filtered, strict): **No known vulnerabilities found**
    (after urllib3/certifi/msgpack upgrades in the lockfile).
  - Trivy (HIGH,CRITICAL, ignore-unfixed): api image **clean** exit 0
    (remaining base-OS findings have no fixes — disposition recorded below);
    web image **clean** exit 0 after `apk upgrade`.
  - SBOM local: Syft SPDX for retailops-api = 188 packages (CI uploads the
    artifact per run; the 3.5 MB file itself is git-ignored, not committed).
  - Full suites: deterministic 109 passed, integration 65 passed,
    web unit 5 passed, typecheck/lint clean.

| Gate | Exact command | Exit code | Actual result/count | PASS/FAIL/BLOCKED/N/A | Evidence path |
|---|---|---|---|---|---|
| RED | `npx playwright test` before web service/config | 1 | tests fail (no web/playwright setup) | PASS (RED) | RED commit |
| Fresh bootstrap | `docker compose down -v && docker compose up -d --build` + migrate/seed execs | 0 | all services healthy; 0008 applied; ingested=17; seeded 7 users | PASS | `compose.yaml`, `Makefile` |
| Playwright E2E | `cd apps/web && npx playwright test` (against Compose :8080) | 0 | 3 passed | PASS | `apps/web/e2e/demo.spec.ts` |
| Web CI-equivalent gates | `npm run typecheck && npm run lint && npm test` | 0 | clean; 5 passed | PASS | `apps/web/` |
| pip-audit | `uv export --frozen --no-dev --no-hashes ... && uv run pip-audit --requirement ... --strict` | 0 | No known vulnerabilities found | PASS | CI scan job |
| Trivy images | `docker run ghcr.io/aquasecurity/trivy image --severity HIGH,CRITICAL --ignore-unfixed --exit-code 1 retailops-{api,web}` | 0 | both clean (fixable findings resolved; unfixable base-OS CVEs ignored by policy, listed in evidence history) | PASS | CI scan job |
| SBOM | Syft SPDX generation (local + CI artifact) | 0 | 188 packages (api image) | PASS | CI artifact `retailops-sbom` |
| Python suites | deterministic 109 passed; integration 65 passed; mypy/ruff/validator | 0 | clean | PASS | — |

### Failed attempts preserved

1. First E2E run: full-page `page.goto` after login lost the in-memory token
   (by-design re-login on reload) — spec now navigates via SPA links.
2. Worker tasks hung on concurrent `CREATE INDEX CONCURRENTLY` from saver
   `setup()` across forked children (verified in pg_stat_activity); the
   migration-owned schema + advisory-lock completeness check above is the fix,
   and the invalid index left by the deadlock was dropped during diagnosis.
3. RunsView detail status went stale after SSE terminal events in the browser
   (fixed: refresh on RUN_COMPLETED/RUN_FAILED/APPROVAL_REQUESTED).
4. nginx returned 502 after api-only recreation (startup-cached DNS) — fixed
   with per-request resolver configuration.
5. `make` is not installed in this Windows shell (`make: command not found`);
   Makefile targets were executed as their literal command sequences locally
   and run unchanged in CI/e2e bootstrap steps (ubuntu has make).
6. Trivy initially flagged vendored pip/setuptools copies in the runtime
   image; runtime now removes pip/setuptools/wheel entirely (verified imports
   still healthy) and apt/apk upgrades are applied at build time.

## Self-review

- **Correctness:** E2E exercises the real stack end-to-end (browser → nginx →
  API → dispatch → Redis → Celery worker → mock ERP → approval → executor →
  SSE), including the reconnect path with a forced mid-stream abort.
- **Security disposition:** pip-audit clean; Trivy clean under
  ignore-unfixed — remaining base-OS advisories without fixes (bookworm
  gzip/libacl1/sqlite3/systemd/ncurses at scan time) are accepted for the
  loopback demo and tracked by the scan job on every push (new fixable
  findings will fail CI). Images are digest-pinned; runtime pip removal
  shrinks attack surface.
- **Alternatives:** nginx SPA+proxy over `vite preview` (production-shaped,
  SSE-safe); migration-owned checkpoint DDL over runtime saver setup
  (deterministic deploys, no startup DDL races).
- **Unverified claims:** CI e2e/scan jobs execute on GitHub runners (first
  PR run of this branch is the proof — check the PR checks before merge);
  `make` convenience on this Windows host (works on Linux/macOS/CI by
  construction, executed equivalently here).

## Owner review

- Decision: **accepted under standing directive (2026-12-09)**; M6.2 VERIFIED at merge.
- Next: M6.3 (release candidate tag, final report refresh, docs/runbook/demo
  script, clean-checkout verification) under the same directive/workflow.
