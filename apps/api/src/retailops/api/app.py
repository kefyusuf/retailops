"""Application factory.

Run with the uvicorn factory form so configuration is validated at startup and
tests can inject explicit settings::

    uv run uvicorn retailops.api.app:create_app --factory \\
        --host 127.0.0.1 --port 8000
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from retailops.api.health import router as health_router
from retailops.config import Settings


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    yield


def create_app(settings: Settings | None = None) -> FastAPI:
    resolved = settings if settings is not None else Settings()
    app = FastAPI(title="RetailOps AI", version="0.1.0", lifespan=lifespan)
    app.state.settings = resolved
    app.include_router(health_router)
    return app
