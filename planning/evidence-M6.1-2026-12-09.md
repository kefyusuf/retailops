# Work unit evidence — M6.1 (copy of planning/EVIDENCE-TEMPLATE.md, filled)

- Work unit / milestone: M6.1 — Operational frontend (M6)
- Owner / acceptance decision: **Accepted under the owner's standing directive of
  2026-12-09.** Issue #32, branch `m6.1-operational-frontend`, RED then GREEN commits, PR merge.
- Base commit: `8e74c91` (M5.3 merge).
- Approved contracts: API-CONTRACT (screens, SSE over fetch, in-memory token,
  no localStorage), PRD (six lightweight screens, no charting/SSO scope),
  ADR-001 (Vue 3/TypeScript/Vite in the monorepo).
- Scope: `apps/web` Vite + Vue 3 + TS app — six screens (overview, workspace,
  runs with SSE detail, approvals, knowledge, evaluations) + login; Pinia auth
  store (memory-only token, role/regions from token response); typed API client
  with RFC 9457 problem mapping; SSE client (fetch streaming, cursor reconnect,
  dedupe by sequence, backoff). Backend additions: `GET /evaluations` serving
  the latest measured report subset; token response now includes
  user_id/role/regions (additive).
- Toolchain note: npm resolved TypeScript **6.0.3** (not 7.x) alongside
  vue-tsc 3.4.1/Vite 8.4.2/Vitest 5.1.2 — typecheck passes; the TS7 question
  from M0.1 is recorded, not forced.
- RED: three frontend test files failed (missing modules/views), exit 1.
- GREEN: typecheck PASS, lint PASS (eslint flat config, vue-tsc parser for SFCs),
  unit tests **5 passed** (SSE reconnect+dedupe with cursor assertion,
  approvals role-hiding, manager approve with bound digest, 409 conflict alert,
  runs error alert), production build PASS (dist ~113 kB JS / 43 kB gzip).
  Backend: evaluations loader unit tests 2 passed; existing auth tests unaffected.

| Gate | Exact command | Exit code | Actual result/count | PASS/FAIL/BLOCKED/N/A | Evidence path |
|---|---|---|---|---|---|
| RED | `npm --prefix apps/web test` (before src implementation) | 1 | 3 test files failed (modules absent) | PASS (RED) | RED commit |
| Typecheck | `npm --prefix apps/web run typecheck` | 0 | vue-tsc clean (TS 6.0.3) | PASS | `apps/web/tsconfig.json` |
| Lint | `npm --prefix apps/web run lint` | 0 | eslint clean (after --fix formatting) | PASS | `apps/web/eslint.config.js` |
| Unit tests | `npm --prefix apps/web test` | 0 | 5 passed (3 files) | PASS | `apps/web/src/**/*.test.ts` |
| Build | `npm --prefix apps/web run build` | 0 | dist built (~113 kB JS) | PASS | `apps/web/dist` (ignored) |
| Backend loader unit | `uv run pytest tests/unit/test_evaluations_endpoint.py -q` | 0 | 2 passed | PASS | `tests/unit/test_evaluations_endpoint.py` |
| Deterministic suite | `uv run pytest -m "not live and not integration and not e2e" -q` | 0 | see final gate run | PASS | — |

### Failed attempts preserved

1. ESLint initially could not parse `<script setup lang="ts">` — flat config now
   routes .vue files through the TypeScript parser.
2. Component tests initially mocked the API client without an `ApiError` class,
   so `instanceof` checks threw instead of rendering the detail — mocks now
   provide the real error shape (and the conflict test throws a real ApiError).
3. Earlier M0.1-flagged TS7/vue-tsc risk did not materialise because npm
   resolved TypeScript 6.0.3 with vue-tsc 3.4.1; recorded as toolchain fact.

## Self-review

- **Correctness:** every screen is wired to the scoped backend endpoints
  (health, runs CRUD+SSe, approvals, documents, evaluations, auth); the
  evaluations screen renders the *measured* M5.3 report including its BLOCKED
  live section and the citation FAIL — no fake metrics.
- **Security:** token lives only in Pinia memory (reload → login per contract);
  role hiding is UX only — approvals API still enforces manager+scope server-side
  (proven in M4.1 tests); errors surface problem-detail messages without stacks.
- **Alternatives:** fetch-streaming SSE over EventSource (required for bearer
  auth headers, per API-CONTRACT); hand-written minimal CSS over a UI framework
  (keeps the operational, non-marketing surface and bundle small).
- **Unverified claims:** browser behaviour against the real stack (Playwright
  E2E is M6.2); token expiry UX mid-session (401 surfaces through the normal
  error paths; a global expiry redirect is future polish, recorded).

## Owner review

- Decision: **accepted under standing directive (2026-12-09)**; M6.1 VERIFIED at merge.
- Next: M6.2 (Compose web/telemetry already present, Makefile, Playwright E2E,
  dependency/image scans and SBOM) under the same directive/workflow.
