# RetailOps AI
A production-oriented reference design for governed, observable, evaluation-driven multi-agent retail operations.

**Status:** Planning baseline v0.1 (2026-12-07). No runtime application, installed dependencies, migrations, CI executions, benchmarks or model evaluation results are included. All milestones are NOT_STARTED. This is not a production-certified system or a representation of LC Waikiki's internal infrastructure.

## Start here
1. Read [AGENTS.md](AGENTS.md), [PRD](docs/PRD.md), [Architecture](docs/ARCHITECTURE.md), and [Roadmap](docs/ROADMAP.md).
2. Review the proposed ADRs, contracts and [reference register](docs/REFERENCES.md). Verify official version compatibility in M0.
3. Start **M0.1 only**, using [START-HERE.md](START-HERE.md). Do not preimplement later work units.
4. Record actual evidence in the execution ledger and obtain owner approval for each milestone.

## Product demonstration
- UC-01: inventory risk and transfer recommendation (read-only).
- UC-02: sales decline investigation with evidence and uncertainty.
- UC-03: policy-aware transfer request, manager approval, execution and verification. This creates a request, not a physical stock movement.

## Planned stack
Python 3.13, uv, FastAPI, Pydantic 2, SQLAlchemy 2, Alembic, LangGraph, PostgreSQL 18 + pgvector, Celery/Redis, Vue 3/TypeScript/Vite, OpenTelemetry/Jaeger, pytest, Ruff, mypy, Testcontainers, GitHub Actions. Exact compatible versions and licenses are M0 deliverables. OpenAI SDK reference adapter; fake provider mandatory for CI, local Ollama optional after core release.

## Deliverable layout
- `docs/`: product, architecture, ADRs, contracts, security, evaluation, operational and leadership plans.
- `docs/roadmap/`: 21 sequential work units with tests, gates and dependencies.
- `contracts/`: draft JSON Schema 2020-12 envelopes; not yet bound to runtime.
- `fixtures/`: small deterministic reference dataset and draft synthetic policies.
- `evaluations/`: 60 case designs; evaluator implementation is M5 work.
- `planning/`: work ledger, evidence template and review templates.
- `scripts/validate_plan.py`: static package integrity check (not application verification).

Run `python scripts/validate_plan.py` to validate the plan files. Runtime commands listed in documentation are target commands, not currently available.
