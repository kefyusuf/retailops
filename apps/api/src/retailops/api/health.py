"""Health endpoints (docs/specifications/API-CONTRACT.md).

``/health/live`` reports process liveness only, with no sensitive information.
``/health/ready`` reports readiness of essential dependencies: configuration
(validated at startup) and PostgreSQL reachability (M0.3). It returns 503 when
the database is not configured or unreachable — readiness is never faked.
Deeper dependency checks (broker, ERP) arrive with their milestones.
"""

from typing import Literal

import psycopg
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from retailops.config import Settings

router = APIRouter(tags=["health"])

DATABASE_CONNECT_TIMEOUT_SECONDS = 2


class HealthLiveResponse(BaseModel):
    status: Literal["ok"]


class HealthReadyResponse(BaseModel):
    status: Literal["ready", "not_ready"]
    checks: dict[str, str]


def check_database(settings: Settings) -> str:
    """Return "ok", "not_configured" or "unavailable" for the PostgreSQL check."""
    if settings.database_url is None:
        return "not_configured"
    url = settings.database_url.get_secret_value().replace(
        "postgresql+psycopg://", "postgresql://", 1
    )
    try:
        with psycopg.connect(
            url, connect_timeout=DATABASE_CONNECT_TIMEOUT_SECONDS
        ) as conn:
            conn.execute("SELECT 1").fetchone()
    except psycopg.Error:
        return "unavailable"
    return "ok"


@router.get("/health/live", response_model=HealthLiveResponse)
def health_live() -> HealthLiveResponse:
    return HealthLiveResponse(status="ok")


@router.get("/health/ready", response_model=HealthReadyResponse)
def health_ready(request: Request) -> HealthReadyResponse | JSONResponse:
    settings: Settings = request.app.state.settings
    database = check_database(settings)
    checks = {"config": "ok", "database": database}
    if database != "ok":
        body = HealthReadyResponse(status="not_ready", checks=checks)
        return JSONResponse(status_code=503, content=body.model_dump())
    return HealthReadyResponse(status="ready", checks=checks)
