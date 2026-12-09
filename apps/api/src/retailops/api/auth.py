"""Authentication endpoints: seeded-user password → expiring bearer token."""

from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from retailops.api.dependencies import get_session
from retailops.api.problems import ApiProblem, problem_body
from retailops.infrastructure.app_models import UserRegionRow, UserRow
from retailops.infrastructure.security import create_access_token, verify_password

router = APIRouter(tags=["auth"])


class TokenRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    user_id: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=256)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_at: datetime
    user_id: str
    role: str
    regions: list[str]


@router.post("/auth/token", response_model=TokenResponse)
def issue_token(
    payload: TokenRequest,
    request: Request,
    session: Annotated[Session, Depends(get_session)],
) -> TokenResponse:
    limiter = request.app.state.rate_limiter
    client_host = request.client.host if request.client else "unknown"
    if not limiter.allow(f"{payload.user_id}:{client_host}"):
        problem = ApiProblem(
            429, "RATE_LIMITED", "Rate Limited", "too many authentication attempts"
        )
        return JSONResponse(  # type: ignore[return-value]
            status_code=429,
            content=problem_body(request, problem),
            media_type="application/problem+json",
            headers={"Retry-After": "60"},
        )
    settings = request.app.state.settings
    if settings.auth_secret is None:
        raise ApiProblem(
            500,
            "AUTH_NOT_CONFIGURED",
            "Authentication Not Configured",
            "RETAILOPS_AUTH_SECRET is not set",
        )
    user = session.get(UserRow, payload.user_id)
    # Identical failure for unknown user and wrong password (no user enumeration).
    if (
        user is None
        or not user.active
        or not verify_password(payload.password, user.password_hash)
    ):
        raise ApiProblem(
            401,
            "INVALID_CREDENTIALS",
            "Invalid Credentials",
            "Invalid user_id or password",
        )
    now = datetime.now(UTC)
    ttl = settings.token_ttl_minutes
    token = create_access_token(
        subject=user.user_id,
        secret=settings.auth_secret.get_secret_value(),
        now=now,
        ttl_minutes=ttl,
    )
    regions = list(
        session.scalars(
            select(UserRegionRow.region).where(UserRegionRow.user_id == user.user_id)
        ).all()
    )
    return TokenResponse(
        access_token=token,
        expires_at=now + timedelta(minutes=ttl),
        user_id=user.user_id,
        role=user.role,
        regions=regions,
    )
