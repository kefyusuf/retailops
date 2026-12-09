"""Shared FastAPI dependencies: DB session and authenticated principal."""

from collections.abc import Iterator
from datetime import UTC, datetime
from typing import cast

from fastapi import Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from retailops.api.problems import ApiProblem
from retailops.application.principal import Principal, Role
from retailops.infrastructure.app_models import UserRegionRow, UserRow
from retailops.infrastructure.security import verify_access_token


def get_session(request: Request) -> Iterator[Session]:
    factory = request.app.state.session_factory
    if factory is None:
        raise ApiProblem(
            503,
            "DATABASE_NOT_CONFIGURED",
            "Database Not Configured",
            "RETAILOPS_DATABASE_URL is not configured",
        )
    session = factory()
    try:
        yield session
    finally:
        session.close()


def get_principal(request: Request) -> Principal:
    settings = request.app.state.settings
    if settings.auth_secret is None:
        raise ApiProblem(
            500,
            "AUTH_NOT_CONFIGURED",
            "Authentication Not Configured",
            "RETAILOPS_AUTH_SECRET is not set",
        )
    header = request.headers.get("Authorization", "")
    if not header.startswith("Bearer "):
        raise ApiProblem(
            401, "UNAUTHENTICATED", "Unauthenticated", "Bearer token required"
        )
    token = header.removeprefix("Bearer ").strip()
    try:
        claims = verify_access_token(
            token,
            settings.auth_secret.get_secret_value(),
            now=datetime.now(UTC),
        )
    except ValueError:
        raise ApiProblem(
            401, "INVALID_TOKEN", "Invalid Token", "Token is invalid or expired"
        ) from None

    factory = request.app.state.session_factory
    if factory is None:
        raise ApiProblem(
            503,
            "DATABASE_NOT_CONFIGURED",
            "Database Not Configured",
            "RETAILOPS_DATABASE_URL is not configured",
        )
    with factory() as session:
        user = session.get(UserRow, claims.subject)
        if user is None or not user.active:
            raise ApiProblem(
                401, "INVALID_TOKEN", "Invalid Token", "Token subject is not active"
            )
        regions = frozenset(
            session.scalars(
                select(UserRegionRow.region).where(
                    UserRegionRow.user_id == user.user_id
                )
            ).all()
        )
        return Principal(
            user_id=user.user_id, role=cast(Role, user.role), regions=regions
        )
