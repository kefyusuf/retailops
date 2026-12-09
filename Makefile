SHELL := /bin/bash
.PHONY: bootstrap up migrate seed test demo down

bootstrap:
	@test -f .env || cp .env.example .env
	docker compose build

up:
	docker compose up -d --build

migrate:
	docker compose exec -T api alembic upgrade head

seed:
	docker compose exec -T api python -m retailops.rag.seed
	docker compose exec -T -e RETAILOPS_SEED_PASSWORD=$${RETAILOPS_SEED_PASSWORD:-change-me-local-seed-password} api python -m retailops.infrastructure.seed

test:
	uv sync --locked
	uv run ruff check .
	uv run ruff format --check .
	uv run mypy apps/api/src apps/mock_erp/src
	uv run pytest -m "not live and not integration and not e2e" -q
	npm --prefix apps/web ci
	npm --prefix apps/web run typecheck
	npm --prefix apps/web run lint
	npm --prefix apps/web test

demo: bootstrap up migrate seed
	@echo "RetailOps AI demo: http://127.0.0.1:8080 (web) http://127.0.0.1:8000/health/ready (api)"

down:
	docker compose down -v
