"""Authentication endpoints: seeded-user password → expiring bearer token."""

from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from retailops.api.dependencies import get_session
from retailops.api.problems import ApiProblem
from retailops.infrastructure.app_models import UserRow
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


@router.post("/auth/token", response_model=TokenResponse)
def issue_token(
    payload: TokenRequest,
    request: Request,
    session: Annotated[Session, Depends(get_session)],
) -> TokenResponse:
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
    return TokenResponse(access_token=token, expires_at=now + timedelta(minutes=ttl))
