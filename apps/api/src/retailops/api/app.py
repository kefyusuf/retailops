"""Application factory.

Run with the uvicorn factory form so configuration is validated at startup and
tests can inject explicit settings::

    uv run uvicorn retailops.api.app:create_app --factory \\
        --host 127.0.0.1 --port 8000
"""

import uuid
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from retailops.api.approvals import router as approvals_router
from retailops.api.auth import router as auth_router
from retailops.api.documents import router as documents_router
from retailops.api.evaluations import router as evaluations_router
from retailops.api.health import router as health_router
from retailops.api.problems import ApiProblem, problem_body, problem_response
from retailops.api.runs import router as runs_router
from retailops.api.stores import router as stores_router
from retailops.config import Settings
from retailops.infrastructure.erp_client import (
    make_store_directory,
    make_store_region_resolver,
)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    yield


def create_app(
    settings: Settings | None = None,
    session_factory: Any = None,
    store_region_resolver: Callable[[str], str | None] | None = None,
    store_directory: Callable[[], list[dict[str, Any]]] | None = None,
    dispatch_publisher: Callable[[str, int], bool] | None = None,
    publish_dispatch: bool = True,
    sse_poll_seconds: float = 0.5,
    sse_access_check_seconds: float = 5.0,
    rate_limiter: Any = None,
) -> FastAPI:
    resolved = settings if settings is not None else Settings()
    app = FastAPI(title="RetailOps AI", version="0.4.0", lifespan=lifespan)
    app.state.settings = resolved

    if session_factory is None and resolved.database_url is not None:
        url = resolved.database_url.get_secret_value().replace(
            "postgresql://", "postgresql+psycopg://", 1
        )
        engine = create_engine(url, pool_pre_ping=True)
        session_factory = sessionmaker(bind=engine, expire_on_commit=False)
    app.state.session_factory = session_factory
    app.state.store_region_resolver = (
        store_region_resolver or make_store_region_resolver(resolved.mock_erp_url)
    )
    app.state.store_directory = store_directory or make_store_directory(
        resolved.mock_erp_url
    )
    app.state.sse_poll_seconds = sse_poll_seconds
    app.state.sse_access_check_seconds = sse_access_check_seconds
    from retailops.infrastructure.telemetry import (
        configure_meter,
        configure_tracing,
        instrument_fastapi_app,
        make_meter_provider,
    )

    tracer_provider = configure_tracing(
        service_name=resolved.otel_service_name,
        endpoint=resolved.otel_exporter_endpoint or None,
        console=resolved.otel_console_exporter,
    )
    meter_provider = make_meter_provider(
        endpoint=resolved.otel_exporter_endpoint or None,
        console=resolved.otel_console_exporter,
    )
    app.state.tracer_provider = tracer_provider
    app.state.meter_provider = meter_provider
    app.state.meter = configure_meter(meter_provider)
    instrument_fastapi_app(app, tracer_provider, meter_provider)
    if rate_limiter is None:
        from retailops.application.rate_limit import RateLimiter

        rate_limiter = RateLimiter(limit=5, window_seconds=60)
    app.state.rate_limiter = rate_limiter
    if dispatch_publisher is not None:
        app.state.dispatch_publisher = dispatch_publisher
    elif publish_dispatch:
        from retailops.infrastructure.celery_app import make_publisher

        app.state.dispatch_publisher = make_publisher(resolved)
    else:
        app.state.dispatch_publisher = None

    @app.middleware("http")
    async def correlation_id_middleware(request: Request, call_next: Any) -> Any:
        correlation_id = request.headers.get("X-Correlation-ID") or str(uuid.uuid4())
        request.state.correlation_id = correlation_id
        response = await call_next(request)
        response.headers["X-Correlation-ID"] = correlation_id
        return response

    @app.exception_handler(ApiProblem)
    async def api_problem_handler(request: Request, exc: ApiProblem) -> JSONResponse:
        return problem_response(request, exc)

    @app.exception_handler(RequestValidationError)
    async def validation_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        problem = ApiProblem(
            422, "VALIDATION_ERROR", "Validation Error", "Request validation failed"
        )
        errors = [
            {"loc": [str(part) for part in err["loc"]], "msg": err["msg"]}
            for err in exc.errors()
        ]
        return JSONResponse(
            status_code=422,
            content=problem_body(request, problem, {"errors": errors}),
            media_type="application/problem+json",
        )

    app.include_router(health_router)
    app.include_router(auth_router)
    app.include_router(runs_router)
    app.include_router(documents_router)
    app.include_router(approvals_router)
    app.include_router(evaluations_router)
    app.include_router(stores_router)
    return app
