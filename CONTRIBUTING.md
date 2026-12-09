# Contributing
Read AGENTS.md and the current authorized work unit. Keep changes small and traceable; link tests and evidence; request explicit approval for scope/contract changes. No AI attribution. Code formatting, typed contracts and test gates are defined in M0. Licensing and public contribution terms require owner decision before public release.

## Local development (Python 3.13 + uv)

Prerequisites: Python 3.13 (see `.python-version`) and uv. Copy `.env.example` to `.env`
only for local overrides; never commit secrets.

```bash
uv sync --locked
uv run ruff check .
uv run ruff format --check .
uv run mypy apps/api/src
uv run pytest -m "not live and not integration and not e2e"
uv run uvicorn retailops.api.app:create_app --factory --host 127.0.0.1 --port 8000
```

The server exposes `GET /health/live` and `GET /health/ready` (M0.2 scope). Live-model,
integration and e2e tests are opt-in markers and are not part of the deterministic gate
above. Run `uv run ruff format apps/api/src tests` to format code before committing.

## Local stack: Compose (M0.3)

Requires Docker. Copy the example environment first (the real `.env` stays git-ignored):

```bash
cp .env.example .env
docker compose up -d --build
curl http://127.0.0.1:8000/health/ready
docker compose exec -T api alembic upgrade head
TEST_DATABASE_URL=postgresql://retailops:change-me-local-demo-only@127.0.0.1:5432/retailops uv run pytest -m integration -q
docker compose down -v
```

Migrations are applied explicitly with `alembic upgrade head` (never auto-run by every
replica). PostgreSQL 18 images require the `pgdata` volume at `/var/lib/postgresql`.

## Branch, issue and PR workflow (per work unit, owner-approved 2026-12-09)

Work proceeds one work unit at a time (see `docs/roadmap/`); milestones are groupings
with a separate owner GO decision after their last work unit is merged.

- **Issue:** one issue per work unit, titled `<WU-ID> — <title>`, with the roadmap
  acceptance gate as its checklist and a link to the evidence record.
- **Branch:** `<wu-id>-<short-slug>` (e.g. `m1.1-retail-domain`) from `main`.
- **Commits:** RED tests and GREEN implementation in separate commits whose messages
  carry the work-unit ID; never add AI attribution or co-author trailers. The branch
  history is the TDD log — do not squash it away.
- **Pull request:** opened against `main` using the fields in
  `planning/REVIEW-TEMPLATE.md` (scope, alternatives, risks, exact gate commands and
  results, rollback, limitations). CI (deterministic checks, plus database integration
  where applicable) must pass on the PR head.
- **Acceptance:** the repository owner reviews and merges (merge commit, no squash).
  Only then is the work unit recorded `VERIFIED` in `planning/work-units.json`.
- M0.1–M0.3 predate this workflow and are imported into git history as-is; do not
  fabricate backdated per-unit history for them.
