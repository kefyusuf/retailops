# syntax=docker/dockerfile:1
# RetailOps AI API image (M0.3). Multi-stage uv build; runtime runs unprivileged.
FROM python:3.13.15-slim-bookworm@sha256:2325bb286ec344af3e5898cc224b5844e2707ac6e26b1632516fd3edc84a5e26 AS builder
COPY --from=ghcr.io/astral-sh/uv:0.13.13@sha256:b22461f453ec935bce4a4c3f81f6a0b108868936a28d19ba268187a561bb27af /uv /uvx /bin/

WORKDIR /app
COPY pyproject.toml uv.lock .python-version README.md ./
COPY apps/api/src ./apps/api/src
COPY migrations ./migrations
COPY alembic.ini ./
RUN uv sync --locked --no-dev --no-editable

FROM python:3.13.15-slim-bookworm@sha256:2325bb286ec344af3e5898cc224b5844e2707ac6e26b1632516fd3edc84a5e26
RUN groupadd --system appuser && useradd --system --gid appuser appuser
# Remove build-time-only pip/setuptools/wheel (incl. vendored deps) from runtime.
RUN apt-get update && apt-get upgrade -y && rm -rf /var/lib/apt/lists/*
RUN python -m pip uninstall -y setuptools wheel pip

WORKDIR /app
COPY --from=builder /app /app
COPY fixtures ./fixtures
COPY evaluations/reports ./evaluations/reports
RUN chown -R appuser:appuser /app

ENV PYTHONUNBUFFERED=1 PATH=/app/.venv/bin:$PATH
USER appuser
EXPOSE 8000
CMD ["uvicorn", "retailops.api.app:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]
