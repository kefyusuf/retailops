# RetailOps AI

[![CI](https://github.com/kefyusuf/retailops/actions/workflows/ci.yml/badge.svg)](https://github.com/kefyusuf/retailops/actions/workflows/ci.yml)
[![CodeQL](https://github.com/kefyusuf/retailops/actions/workflows/codeql.yml/badge.svg)](https://github.com/kefyusuf/retailops/actions/workflows/codeql.yml)
[![Release](https://img.shields.io/github/v/release/kefyusuf/retailops)](https://github.com/kefyusuf/retailops/releases/latest)
[![License: MIT](https://img.shields.io/github/license/kefyusuf/retailops)](LICENSE)

A store is about to run out of a product and another store has plenty. RetailOps AI
finds the gap, suggests a transfer with the stock and sales figures behind it, and
sends the request to the ERP only after a manager approves it.

It is a reference implementation of an agent system that may act, but only within
limits: the model chooses the route, code calculates the numbers, and a person
decides on every write.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/transfer-waiting-dark.png">
  <img alt="A run that waits for approval. It suggests moving 26 units of SKU-1042 from the South store to the North store and shows the stock of both stores now and after the move." src="docs/images/transfer-waiting-light.png">
</picture>

**Status:** **v0.4.0**. This is a demo for one machine. All data is synthetic, the
ERP is a simulated service, and the default model provider is a deterministic fake.
See [what it does not do](#limits).

## What it does

| Request | Result |
|---|---|
| `Inventory risk for SKU-1042 at IST-001` | Shows the units in stock and how many days they last. Read-only. |
| `Sales decline investigation for SKU-1042 at IST-001` | Compares two weeks of sales and marks the explanation as a hypothesis, not a cause. Read-only. |
| `Transfer SKU-1042 from IST-002 to IST-001` | Checks policy, suggests a quantity and waits for a regional manager. After approval it creates one request in the ERP and reads it back. |

Every finding links to the stored query or policy text that supports it. The transfer
request does not move stock by itself.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/approval-dark.png">
  <img alt="The approval screen of the manager, with the stock of both stores, the requester, the deadline and the buttons Approve transfer and Reject transfer." src="docs/images/approval-light.png">
</picture>

## Quickstart

You need Docker with Compose. No API key is needed.

```bash
git clone https://github.com/kefyusuf/retailops.git
cd retailops
cp .env.example .env
docker compose up -d --build
docker compose exec -T api alembic upgrade head
docker compose exec -T api python -m retailops.rag.seed
docker compose exec -T -e RETAILOPS_SEED_PASSWORD=change-me-local-seed-password api python -m retailops.infrastructure.seed
```

Open http://127.0.0.1:8080 and sign in as `analyst-ist` with the password from the
last command. Send the transfer request from the table above, then sign in as
`manager-ist` with the same password to approve it.

`make demo` runs the same steps. To remove the demo and its data, run
`docker compose down -v`.

<details>
<summary>Traces with OpenTelemetry and Jaeger (optional)</summary>

```bash
OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4318 docker compose --profile telemetry up -d
```

Jaeger is at http://127.0.0.1:16686. The PowerShell command and troubleshooting are in
the [release notes](docs/RELEASE.md#traces-exact-opt-in-verification-troubleshooting).

</details>

## Architecture

```mermaid
flowchart TB
  user(["Analyst or regional manager"])
  subgraph system["RetailOps AI"]
    web["Web UI<br/>Vue 3, nginx"]
    api["API<br/>FastAPI"]
    worker["Worker<br/>Celery, LangGraph"]
    queue[["Queue<br/>Redis"]]
    db[("Database<br/>PostgreSQL, pgvector")]
  end
  erp["Mock ERP<br/>separate service and database"]
  llm["Model provider<br/>fake by default; Ollama, vLLM,<br/>OpenAI or DeepSeek"]

  user --> web
  web -->|REST, event stream| api
  api -->|runs, approvals| db
  api -->|run id| queue
  queue --> worker
  worker -->|state, evidence, policy search| db
  worker -->|choose route| llm
  worker -->|read stock and sales,<br/>create approved request| erp
```

PostgreSQL holds the truth about runs, approvals and evidence. Redis only carries run
ids, so a lost message does not lose a run. More detail:
[architecture](docs/ARCHITECTURE.md) and [data model](docs/specifications/DATA-MODEL.md).

### How a transfer is approved and sent

```mermaid
sequenceDiagram
  actor Analyst
  actor Manager
  participant API
  participant Worker
  participant ERP as Mock ERP
  Analyst->>API: Request a transfer
  API->>Worker: Run id (through the queue)
  Worker->>ERP: Read stock and sales
  Worker->>Worker: Check policy, calculate quantity
  Worker-->>Manager: Proposal with digest and deadline
  Manager->>API: Approve this digest
  API->>Worker: Run id
  Worker->>Worker: Recheck approval, scope and policy
  Worker->>ERP: Create request with a stable key
  Worker->>ERP: Read the request back
  Worker-->>Analyst: Completed, with request number
```

If the ERP call times out, the worker does not guess. It marks the run as reconciling,
and a reconcile step looks the request up by its key.

## Design decisions

| Decision | Reason | Details |
|---|---|---|
| Code calculates, the model only routes | A wrong route is visible and testable; an invented stock figure is not. | [ADR-005](docs/adr/ADR-005.md) |
| A different person approves each write | The approval is bound to a digest of the exact payload and expires. A changed payload fails. | [ADR-006](docs/adr/ADR-006.md) |
| Assume messages arrive more than once | Worker leases, fencing tokens and a stable operation key lead to one ERP request, also after a crash. | [ADR-007](docs/adr/ADR-007.md) |
| Access is checked in the tools, not in the prompt | The region of a user limits queries, policy search and event streams. The model cannot widen it. | [Tool contract](docs/specifications/TOOL-CONTRACT.md) |
| PostgreSQL also stores vectors | One database is enough for a small set of policy documents. | [ADR-003](docs/adr/ADR-003.md) |
| Measure against a simpler design | A single-agent baseline runs on the same cases. | [ADR-008](docs/adr/ADR-008.md) |

Twelve threats, such as prompt injection and approval replay, are
[mapped to the tests that cover them](docs/security/THREAT-TEST-MAP.md).

## Measured results

Measured for v0.4.0 on 2026-12-23
([report](evaluations/reports/2026-12-23-v0.4.0/report.md)):

| What | Result |
|---|---|
| Quality gates, fake provider | 10 of 10 pass; 3 repeats give identical results |
| Automated tests | 175 deterministic, 92 with a real PostgreSQL, 96 web unit, 9 in a browser |
| Restore from backup | Row counts match |
| Load smoke, 2 users for 30 s | 159 requests, 0 failures |

The gates show that routing, access rules, citations and recovery behave as designed.
They do **not** show how good a live model is, and the load smoke is not a capacity
claim.

A live model was measured once, on a small set: `qwen3:8b` on a local GPU completed
[12 of 12 cases](evaluations/reports/2026-12-10-local/) in one repeat. The single-agent
baseline also passed all 16 cases that apply to it, so this project does **not** claim
that several agents are better than one.

## Limits

- It is not a production system. There is no TLS, single sign-on or high availability.
- The ERP is a simulated service, and a transfer request never moves stock.
- Reconciling an unclear ERP result is a function that tests and operators call, not a
  background service.
- Policy documents can be text or Markdown, not PDF.
- orjson, an indirect dependency, has advisories without a fixed release
  ([#51](https://github.com/kefyusuf/retailops/issues/51)).

The full list is in the [release notes](docs/RELEASE.md#limitations-by-design--not-oversights).

## Stack

| Layer | Technology |
|---|---|
| Backend | Python 3.13, FastAPI, Pydantic 2, SQLAlchemy 2, Alembic |
| Agents and search | LangGraph, PostgreSQL 18 with pgvector and full-text search |
| Background work | Celery, Redis |
| Frontend | Vue 3, TypeScript, Vite |
| Quality | pytest, mypy, Ruff, Vitest, Playwright, axe |
| Operations | Docker Compose, OpenTelemetry, Jaeger, GitHub Actions, Trivy, SBOM |

Model setup: [local models](docs/LOCAL-MODELS.md) and [DeepSeek](docs/DEEPSEEK.md).

## Repository

| Path | Content |
|---|---|
| `apps/api` | API, worker, agents, tools and policy search |
| `apps/web` | Web UI |
| `apps/mock_erp` | Simulated ERP |
| `contracts`, `migrations`, `fixtures` | JSON schemas, database migrations, synthetic data |
| `evaluations` | 60 test cases, measured reports and benchmarks |
| [`docs`](docs/README.md) | Architecture, decisions, contracts and guides |
| `planning` | Work records with the evidence for each change |

To run the tests or change the code, see [CONTRIBUTING.md](CONTRIBUTING.md). Report
security problems as described in [SECURITY.md](SECURITY.md).

## Related project

[RetailAgent AI](https://github.com/kefyusuf/retailagent-ai) is a backend project about
deterministic transfer planning with several donor stores. The
[planner comparison](docs/TRANSFER-PLANNER-COMPARISON.md) shows where the rules of the
two projects agree and differ.
