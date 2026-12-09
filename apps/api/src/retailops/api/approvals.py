"""Approval queue + decision endpoints (manager-only, digest-bound)."""

from dataclasses import asdict
from datetime import UTC, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from retailops.api.dependencies import get_principal, get_session
from retailops.api.problems import ApiProblem
from retailops.application.approvals import (
    ApprovalError,
    ProposalPayload,
    decide_proposal,
    expire_proposals,
    get_proposal_record,
    list_pending_proposals,
)
from retailops.application.dispatch import publish_dispatch
from retailops.application.principal import Principal
from retailops.infrastructure.app_models import DispatchJobRow, ProposalRow

router = APIRouter(tags=["approvals"])


class ProposalResponse(BaseModel):
    proposal_id: str
    run_id: str
    proposer_id: str
    payload: ProposalPayload
    payload_hash: str
    status: str
    expires_at: datetime


class DecisionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    decision: Literal["APPROVED", "REJECTED"]
    payload_hash: str = Field(pattern=r"^[0-9a-f]{64}$")


class DecisionResponse(BaseModel):
    proposal_id: str
    decision: str
    payload_hash: str
    approver_id: str
    decided_at: datetime
    run_id: str
    dispatch_generation: int | None = None


def _to_response(record) -> ProposalResponse:  # type: ignore[no-untyped-def]
    return ProposalResponse(
        proposal_id=record.proposal_id,
        run_id=record.run_id,
        proposer_id=record.proposer_id,
        payload=record.payload,
        payload_hash=record.payload_hash,
        status=record.status,
        expires_at=record.expires_at,
    )


def _convert(exc: ApprovalError) -> ApiProblem:
    return ApiProblem(
        exc.status_code, exc.code, exc.code.title().replace("_", " "), exc.detail
    )


@router.get("/approvals", response_model=list[ProposalResponse])
def list_approvals(
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
    session: Annotated[Session, Depends(get_session)],
    pending: bool = Query(default=False),
) -> list[ProposalResponse]:
    if principal.role != "manager":
        raise ApiProblem(
            403,
            "FORBIDDEN_ROLE",
            "Forbidden Role",
            "only a regional manager may list approvals",
        )
    resolver = request.app.state.store_region_resolver
    now = datetime.now(UTC)
    try:
        if pending:
            records = list_pending_proposals(
                session, principal, store_region_resolver=resolver, now=now
            )
            session.commit()
            return [_to_response(r) for r in records]
        expire_proposals(session, now=now)
        session.commit()
    except ApprovalError as exc:
        session.rollback()
        raise _convert(exc) from exc
    rows = session.scalars(
        select(ProposalRow).order_by(ProposalRow.created_at.desc()).limit(100)
    ).all()
    visible: list[ProposalResponse] = []
    for row in rows:
        record = get_proposal_record(session, row.proposal_id)
        if record is None:
            continue
        regions = {
            resolver(record.payload.source_store_id),
            resolver(record.payload.target_store_id),
        }
        if not all(r is not None and principal.allows_region(r) for r in regions):
            continue
        visible.append(_to_response(record))
    return visible


@router.get("/approvals/{proposal_id}", response_model=ProposalResponse)
def get_approval(
    proposal_id: str,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
    session: Annotated[Session, Depends(get_session)],
) -> ProposalResponse:
    record = get_proposal_record(session, proposal_id)
    if record is None:
        raise ApiProblem(404, "NOT_FOUND", "Not Found", "proposal not found")
    if principal.is_admin or principal.user_id == record.proposer_id:
        return _to_response(record)
    resolver = request.app.state.store_region_resolver
    regions = {
        resolver(record.payload.source_store_id),
        resolver(record.payload.target_store_id),
    }
    if principal.role == "manager" and all(
        r is not None and principal.allows_region(r) for r in regions
    ):
        return _to_response(record)
    raise ApiProblem(404, "NOT_FOUND", "Not Found", "proposal not found")


@router.post("/approvals/{proposal_id}/decision", response_model=DecisionResponse)
def decide_approval(
    proposal_id: str,
    payload: DecisionRequest,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
    session: Annotated[Session, Depends(get_session)],
) -> DecisionResponse:
    resolver = request.app.state.store_region_resolver
    try:
        record = decide_proposal(
            session,
            proposal_id=proposal_id,
            approver=principal,
            decision=payload.decision,
            expected_digest=payload.payload_hash,
            store_region_resolver=resolver,
            now=datetime.now(UTC),
        )
    except ApprovalError as exc:
        session.rollback()
        raise _convert(exc) from exc
    session.commit()

    if record.decision == "APPROVED" and record.dispatch_generation is not None:
        publisher = request.app.state.dispatch_publisher
        if publisher is not None:
            job = session.scalars(
                select(DispatchJobRow).where(
                    DispatchJobRow.run_id == record.run_id,
                    DispatchJobRow.generation == record.dispatch_generation,
                )
            ).first()
            if job is not None:
                publish_dispatch(session, job, publisher, now=datetime.now(UTC))
    return DecisionResponse(**asdict(record))
