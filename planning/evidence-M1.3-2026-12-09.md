# Work unit evidence — M1.3 (copy of planning/EVIDENCE-TEMPLATE.md, filled)

- Work unit / milestone: M1.3 — Typed tool gateway (M1, final M1 unit)
- Owner / acceptance decision: **Accepted under the owner's standing directive of
  2026-12-09** (continuous completion; M1 GO recorded by the same directive).
  Issue #5, branch `m1.3-tool-gateway`, RED commit then GREEN commit, PR merge.
- Base commit, tested tree, final commit: base `96abf1c` (M1.2 merge).
- Approved contracts/ADR versions: TOOL-CONTRACT (9 tools, error codes, caps,
  timeouts), EVIDENCE-CONTRACT (canonical digest), AGENT-CONTRACT (allowlist table).
- Scope and changed paths: created `retailops/tools/{gateway,contracts,errors}.py`;
  rewrote `retailops/infrastructure/erp_client.py` as typed `HttpErpClient`
  (store resolver now built on it); tests `tests/unit/test_tool_gateway.py`,
  `tests/unit/test_erp_client.py`; this file. `search_company_policies` returns the
  typed UPSTREAM_UNAVAILABLE until M3.2; `create_transfer_request` is registered
  but TOOL_DISABLED at runtime until M4 (isolated adapter directly tested).
- RED: both test files failed at collection (modules absent), exit 2, committed first.
- GREEN: gateway contract tests 14 passed (all nine tools exercised: success,
  unknown tool, invalid arguments, allowlist, cross-scope 401-equivalent
  UNAUTHORIZED, oversized cap, ERP timeout mapping, policy unavailable, write
  disabled, transfer-status not-found-as-data, golden transfer quantity 26,
  sales decline comparison); ERP adapter tests 3 passed (create/dedupe/conflict).

| Gate | Exact command | Exit code | Actual result/count | PASS/FAIL/BLOCKED/N/A | Evidence path |
|---|---|---|---|---|---|
| RED | `uv run pytest tests/unit/test_tool_gateway.py tests/unit/test_erp_client.py -q` | 2 | ImportError collection (gateway/client absent) | PASS (RED) | RED commit |
| Gateway contracts | same command after implementation | 0 | 17 passed total | PASS | `tests/unit/test_tool_gateway.py`, `test_erp_client.py` |
| Deterministic suite | `uv run pytest -m "not live and not integration and not e2e" -q` | 0 | see run output (all unit suites) | PASS | — |
| Types/lint/format | `uv run mypy apps/api/src`; `uv run ruff check .`; `uv run ruff format --check .` | 0 | strict clean (26 files), lint/format clean | PASS | — |
| Static plan | `python scripts/validate_plan.py` | 0 | PASS | PASS | — |

### Failed attempts preserved

1. Pydantic `strict=True` on argument models rejected ISO date strings (model JSON
   always supplies strings) → sales/compare tools failed INVALID_ARGUMENT.
   Schema strictness kept (extra=forbid + bounds), scalar parsing normalised.
2. Oversized-result test initially used duplicate inventory rows, which the
   handler's by-store map collapses — redesigned around a >32KiB product payload;
   the gateway byte/row caps themselves were correct throughout.

## Self-review

- **Correctness:** scope is checked from server-side ExecutionContext against ERP
  region data on every scoped tool; unknown stores → NOT_FOUND, out-of-scope →
  UNAUTHORIZED. `calculate_stock_transfer` composes ERP reads + pure domain rule
  (golden 26 reproduced through the gateway). Windows are store-local complete
  days; missing days short-circuit to insufficient-evidence outcomes downstream.
- **Boundary:** static registry only; write tool unreachable in runtime
  composition (`allow_write_tools=False` default, flipped only by server
  composition in M4); policy search honestly unavailable until M3.2 rather than
  faked. No agentg code consumes the gateway yet (M2).
- **Error taxonomy:** contract codes reused; UNKNOWN_TOOL/TOOL_DISABLED/
  RESULT_TOO_LARGE are the only gateway-local additions (recorded here).
  `httpx` timeouts map to TIMEOUT(retryable), transport failures to
  UPSTREAM_UNAVAILABLE(retryable), ERP problems preserved by code.
- **Evidence readiness:** every result (success or failure) carries evidence_id,
  canonical argument digest (floats rejected), observed_at from injectable clock,
  latency; persistence into the evidence store arrives with run execution in M2.
- **Alternatives:** sync `httpx.Client` (chosen: sync endpoints/worker design,
  one driver family) vs async client (deferred unless M2 graph needs async I/O);
  MockTransport contract tests vs ASGI transport (chosen: deterministic, no
  deprecated ASGITransport; real-DB behaviour of the ERP server itself is proven
  in M1.2 contract tests).
- **Unverified claims:** gateway against the live Compose ERP over real HTTP is
  proven indirectly (M1.2 server + adapter mapping tests); end-to-end gateway→ERP
  HTTP is exercised in M2/M6 smoke. Policy search semantics are M3.2.

## Owner review

- Decision: **accepted under standing directive (2026-12-09)**; M1.3 VERIFIED in
  ledger in this branch. **M1 GO** recorded by the same directive.
- Next: M2.1 (provider + structured plan) under the same directive/workflow.
