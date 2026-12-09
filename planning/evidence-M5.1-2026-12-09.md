# Work unit evidence — M5.1 (copy of planning/EVIDENCE-TEMPLATE.md, filled)

- Work unit / milestone: M5.1 — Telemetry and operational metrics (M5)
- Owner / acceptance decision: **Accepted under the owner's standing directive of
  2026-12-09.** Issue #26, branch `m5.1-telemetry`, RED then GREEN commits, PR merge.
- Base commit: `b14b213` (M4.3 merge).
- Approved contracts: ADR-009 (OTel traces, redaction, no raw prompts),
  REFERENCES (pin semconv revision, document stability), RUNBOOK correlation ids.
- Scope: `infrastructure/telemetry.py` (provider config with semconv resource
  attribute, sanitize_attributes, generation spans with unknown-usage handling,
  run/tool/generation metrics instruments, traceparent inject/extract);
  FastAPI per-app instrumentation; gateway tool spans; planner generation spans;
  worker run span; Celery publisher injects traceparent headers, task extracts
  and runs inside the remote context, global tracing set up in worker process;
  settings `OTEL_*`; Compose `telemetry` profile (Jaeger 1.76.0 + collector
  0.166.0, digest-pinned, loopback ports) with collector config forwarding to Jaeger.
  Pinned semconv version at access: **0.67b1** (recorded as resource attribute
  `retailops.semconv_version` on every provider).
- RED: telemetry unit suite failed at collection (module absent), exit 2.
- GREEN: 6 telemetry unit tests passed (generation span attrs + unknown usage,
  usage attrs, attribute sanitisation, inject/extract roundtrip, metrics sample
  with InMemoryMetricReader, global-tracer fallback). Compose smoke with the
  telemetry profile: Jaeger `/api/services` lists `retailops-ai`; a POST /runs
  produced ONE trace (92a2295e…) containing `POST /runs`, `retailops.run.execute`,
  `tool.get_store_inventory`, `tool.get_sales_metrics`, and `gen_ai.chat` spans —
  proving queue propagation end to end. First worker task took ~38s (saver
  setup + first evidence reads on a cold stack); recorded, not hidden.

| Gate | Exact command | Exit code | Actual result/count | PASS/FAIL/BLOCKED/N/A | Evidence path |
|---|---|---|---|---|---|
| RED | `uv run pytest tests/unit/test_telemetry.py -q` | 2 | collection error (telemetry absent) | PASS (RED) | RED commit |
| Telemetry unit | same after implementation | 0 | 6 passed | PASS | `tests/unit/test_telemetry.py` |
| Deterministic suite | `uv run pytest -m "not live and not integration and not e2e" -q` | 0 | see final gate run | PASS | — |
| Types/lint | mypy strict; ruff check/format | 0 | clean in final gate run | PASS | — |
| Compose trace smoke | `OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4318 docker compose --profile telemetry up -d --build`; POST /runs; Jaeger `/api/traces?service=retailops-ai` | 0 | single trace spanning API→queue→worker→tools→generation | PASS | `compose.yaml`, `infra/telemetry/otel-collector.yaml` |

### Failed attempts preserved

1. Composition smoke initially failed only because the seed password used in
   the shell differed from the seeded one (`x` vs the documented placeholder) —
   operator error in the smoke script, not product code; corrected and rerun.
2. A per-task `MeterProvider` creation was replaced with a process-level meter
   (periodic readers must not be created per task); metrics recording failures
   are swallowed so telemetry can never fail execution (tested path).

## Self-review

- **Correctness:** usage-known=false when provider usage is missing (never
  fabricated); prompt text is never accepted into span attributes
  (`prompt_secret` parameter is deliberately unused); attributes pass through
  redaction. Trace linkage is proven in Jaeger, not just in-memory.
- **Boundary:** telemetry is additive — no business logic depends on it; when no
  endpoint is configured, providers are no-op local (core Compose profile runs
  unchanged: endpoint env defaults empty).
- **Alternatives:** per-app FastAPI instrumentation with explicit providers
  (chosen over global-only so tests isolate exporters); HTTP OTLP exporter over
  gRPC (smaller dependency surface; collector accepts both).
- **Unverified claims:** metric export to Jaeger (Jaeger stores traces; metrics
  go to the collector's OTLP exporter — no metrics backend in the demo profile,
  recorded honestly); span behaviour under sustained load (M5.3 load profile).

## Owner review

- Decision: **accepted under standing directive (2026-12-09)**; M5.1 VERIFIED at merge.
- Next: M5.2 (evaluation harness + baseline) under the same directive/workflow.
