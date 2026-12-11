# RetailOps AI
A production-oriented reference implementation for governed, observable, evaluation-driven multi-agent retail operations.

**Status:** Release candidate **v0.1.0-rc.1** (2026-12-09) — all 21 work
units (M0–M6) implemented and VERIFIED with evidence in `planning/`.
`main` has since merged post-RC follow-ups (local-inference waves, split
provider composition, source-authority citations; see RELEASE.md).
Loopback demo only; not a production-certified system and not a representation
of any real retailer's internal infrastructure. See [RELEASE.md](docs/RELEASE.md)
for the measured quality gates (all deterministic gates PASS,
including citation_correctness 1.000)
and the bounded local-model live measurement.

## Related project

RetailOps is the end-to-end demo for agent orchestration, evidence-backed
recommendations, manager approval, and transfer request verification.
[RetailAgent AI](https://github.com/kefyusuf/retailagent-ai) is the companion
backend project for deterministic transfer planning and simulated ERP
execution. See the [nine-scenario planner comparison](docs/TRANSFER-PLANNER-COMPARISON.md)
for where the rules agree and differ.

## Quickstart

```bash
cp .env.example .env
docker compose up -d --build
docker compose exec -T api alembic upgrade head
docker compose exec -T api python -m retailops.rag.seed
docker compose exec -T -e RETAILOPS_SEED_PASSWORD=change-me-local-seed-password \
  api python -m retailops.infrastructure.seed
# Web UI http://127.0.0.1:8080 · API http://127.0.0.1:8000/health/ready
# Traces (optional; endpoint env must be set BEFORE up):
OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4318 docker compose --profile telemetry up -d
# Jaeger UI http://127.0.0.1:16686 — verification + troubleshooting in RELEASE.md
```

Or `make demo` (bootstrap + up + migrate + seed). Quality gates:
`make test` (Python deterministic suite + web typecheck/lint/unit).

## Product demonstration
- UC-01: inventory risk and transfer recommendation (read-only).
- UC-02: sales decline investigation with evidence and uncertainty.
- UC-03: policy-aware transfer request, manager approval, execution and verification. This creates a request, not a physical stock movement.

## Stack

| Layer | Tech |
|---|---|
| Backend | Python 3.13 · FastAPI · Pydantic 2 · SQLAlchemy 2 · Alembic |
| Agents / RAG | LangGraph (+ Postgres checkpointer) · PostgreSQL 18 + pgvector |
| Async runtime | Celery · Redis |
| Frontend | Vue 3 · TypeScript · Vite |
| Quality / ops | pytest · Ruff · mypy · Playwright · OpenTelemetry/Jaeger · GitHub Actions |

Pins: `uv.lock` (Python), `apps/web/package-lock.json` (web), digest-pinned
images in `compose.yaml`. Compatibility/licenses:
[docs/COMPATIBILITY-MATRIX.md](docs/COMPATIBILITY-MATRIX.md).

**Models:** fake provider by default (deterministic, CI-safe).
Local paths, measured: **Ollama** (default) or **vLLM** (Docker/WSL2,
config-only) — see [docs/LOCAL-MODELS.md](docs/LOCAL-MODELS.md) and
[docs/LOCAL-INFERENCE-RESEARCH.md](docs/LOCAL-INFERENCE-RESEARCH.md).

## Layout
- `apps/api/src/retailops/`: domain, application, agents, orchestration-adjacent tools, RAG, policies, providers, infrastructure, API.
- `apps/mock_erp/`: separate mock ERP fixture service (own database).
- `apps/web/`: Vue operational frontend (six screens + login).
- `migrations/`: Alembic chain 0001–0009 (incl. LangGraph checkpoint tables, document authority).
- `docs/`: PRD, architecture, ADRs, contracts, threat model, local-model and authority docs, release notes.
- `fixtures/`: deterministic seed dataset (retail + 17 policy documents).
- `evaluations/`: executable 60-case harness, measured reports under `reports/`, inference benchmarks under `bench/`.
- `planning/`: work-unit ledger (all VERIFIED) and per-unit evidence records.
- `infra/`: Docker/nginx/OTel-collector config. `compose.yaml`, `Makefile`, `.github/workflows/ci.yml`.

Run `python scripts/validate_plan.py` for the static plan-integrity check.
