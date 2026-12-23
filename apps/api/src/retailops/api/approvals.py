"""Approval queue + decision endpoints (manager-only, digest-bound)."""

from dataclasses import asdict
from datetime import UTC, date, datetime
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
    ProposalRecord,
    decide_proposal,
    expire_proposals,
    get_proposal_record,
    list_pending_proposals,
    proposal_stock,
)
from retailops.application.dispatch import publish_dispatch
from retailops.application.principal import Principal
from retailops.infrastructure.app_models import DispatchJobRow, ProposalRow
from retailops.tools.contracts import StoreStockResult

router = APIRouter(tags=["approvals"])


class ProposalStock(BaseModel):
    source: StoreStockResult
    target: StoreStockResult
    # Last business day of the sales window.
    sales_until: date


class ProposalResponse(BaseModel):
    proposal_id: str
    run_id: str
    proposer_id: str
    payload: ProposalPayload
    payload_hash: str
    status: str
    expires_at: datetime
    # Context for the decision; not part of the signed payload.
    stock: ProposalStock | None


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


def _to_responses(
    session: Session, records: list[ProposalRecord]
) -> list[ProposalResponse]:
    """Only for records that the caller may read."""
    stock = proposal_stock(session, records)
    return [
        ProposalResponse(
            proposal_id=record.proposal_id,
            run_id=record.run_id,
            proposer_id=record.proposer_id,
            payload=record.payload,
            payload_hash=record.payload_hash,
            status=record.status,
            expires_at=record.expires_at,
            stock=(
                ProposalStock.model_validate(stock[record.proposal_id])
                if record.proposal_id in stock
                else None
            ),
        )
        for record in records
    ]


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
            return _to_responses(session, records)
        expire_proposals(session, now=now)
        session.commit()
    except ApprovalError as exc:
        session.rollback()
        raise _convert(exc) from exc
    rows = session.scalars(
        select(ProposalRow).order_by(ProposalRow.created_at.desc()).limit(100)
    ).all()
    visible: list[ProposalRecord] = []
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
        visible.append(record)
    return _to_responses(session, visible)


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
        return _to_responses(session, [record])[0]
    resolver = request.app.state.store_region_resolver
    regions = {
        resolver(record.payload.source_store_id),
        resolver(record.payload.target_store_id),
    }
    if principal.role == "manager" and all(
        r is not None and principal.allows_region(r) for r in regions
    ):
        return _to_responses(session, [record])[0]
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
