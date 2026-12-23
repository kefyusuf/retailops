"""Scoped run resources (API-CONTRACT skeleton; execution arrives in M2).

Authorization is server-side on every path: the principal comes from the
database-backed token check, store filters are resolved to regions and checked
against the principal, and out-of-scope reads answer 404 (no existence leak).
"""

import base64
import json
import time
import uuid
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, Query, Request
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from retailops.api.dependencies import get_principal, get_session
from retailops.api.problems import ApiProblem
from retailops.application.cancellation import CancellationError, cancel_run
from retailops.application.canonical import digest_payload
from retailops.application.dispatch import create_dispatch_for_run, publish_dispatch
from retailops.application.evidence import SCOPE_NONE
from retailops.application.findings import (
    FINDING_SOURCE_TYPE,
    latest_findings,
    project_finding,
)
from retailops.application.principal import Principal
from retailops.infrastructure.app_models import (
    ApprovalRow,
    EvidenceRow,
    OperationAttemptRow,
    ProposalRow,
    RunEventRow,
    RunRow,
)
from retailops.infrastructure.redaction import redact_text

router = APIRouter(tags=["runs"])

# No further events follow in these states.
_TERMINAL_STATUSES = frozenset({"COMPLETED", "FAILED", "REJECTED", "CANCELLED"})

StoreRegionResolver = Callable[[str], str | None]


class RunCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    request_text: str = Field(min_length=1, max_length=2000)
    client_idempotency_key: str = Field(min_length=8, max_length=128)
    store_filter: list[str] | None = Field(default=None, max_length=10)


class RunResponse(BaseModel):
    run_id: str
    status: str
    outcome: str | None
    request_text: str
    request_digest: str | None
    created_at: datetime


class FindingResponse(BaseModel):
    evidence_id: str
    type: str
    # True when the finding carries an interpretation that is not established.
    hypothesis: bool
    data: dict[str, Any]
    # Records of the same run that this finding is based on.
    evidence_ids: list[str]


class ProposalDecision(BaseModel):
    decision: str
    approver_id: str
    decided_at: datetime


class TransferRef(BaseModel):
    status: str
    # Set only after the ERP request was read back and matched.
    request_id: str | None


class ProposalRef(BaseModel):
    proposal_id: str
    status: str
    expires_at: datetime
    decision: ProposalDecision | None
    transfer: TransferRef | None


class RunDetailResponse(RunResponse):
    findings: list[FindingResponse]
    proposals: list[ProposalRef]


class EvidenceResponse(BaseModel):
    schema_version: int
    evidence_id: str
    run_id: str
    source_type: str
    source_id: str
    observed_at: datetime
    # Digest of the stored record, not of the sanitized payload below.
    content_sha256: str
    scope: list[str]
    locator: str
    payload: dict[str, Any]


class EvidenceListResponse(BaseModel):
    items: list[EvidenceResponse]


class RunListResponse(BaseModel):
    items: list[RunResponse]
    next_cursor: str | None


def _to_response(row: RunRow) -> RunResponse:
    return RunResponse(
        run_id=row.run_id,
        status=row.status,
        outcome=row.outcome,
        request_text=redact_text(row.normalized_request),
        request_digest=row.request_digest,
        created_at=row.created_at,
    )


def _readable_run(session: Session, run_id: str, principal: Principal) -> RunRow:
    row = session.get(RunRow, run_id)
    if row is None or (not principal.is_admin and row.actor_id != principal.user_id):
        raise ApiProblem(404, "NOT_FOUND", "Not Found", "run not found")
    return row


def _evidence_rows(session: Session, run_id: str) -> list[EvidenceRow]:
    return list(
        session.scalars(
            select(EvidenceRow)
            .where(EvidenceRow.run_id == run_id)
            .order_by(EvidenceRow.observed_at, EvidenceRow.evidence_id)
        ).all()
    )


def _in_scope(row: EvidenceRow, principal: Principal) -> bool:
    """Regions are reloaded per request, so a lost region hides old records."""
    return row.scope == [SCOPE_NONE] or all(
        principal.allows_region(region) for region in row.scope
    )


def _to_finding(row: EvidenceRow, readable_ids: set[str]) -> FindingResponse:
    data = project_finding(row.payload)
    return FindingResponse(
        evidence_id=row.evidence_id,
        type=data.pop("type"),
        hypothesis=data.get("causal_claim") is False,
        data=data,
        evidence_ids=[
            reference
            for reference in row.payload.get("evidence_ids", [])
            if reference in readable_ids
        ],
    )


def _to_proposal_ref(
    proposal: ProposalRow,
    approval: ApprovalRow | None,
    attempt: OperationAttemptRow | None,
) -> ProposalRef:
    decision = None
    if (
        approval is not None
        and approval.decision is not None
        and approval.approver_id is not None
        and approval.decided_at is not None
    ):
        decision = ProposalDecision(
            decision=approval.decision,
            approver_id=approval.approver_id,
            decided_at=approval.decided_at.astimezone(UTC),
        )
    transfer = None
    if attempt is not None:
        transfer = TransferRef(
            status=attempt.status, request_id=attempt.remote_request_id
        )
    return ProposalRef(
        proposal_id=proposal.proposal_id,
        status=proposal.status,
        expires_at=proposal.expires_at.astimezone(UTC),
        decision=decision,
        transfer=transfer,
    )


def _encode_cursor(row: RunRow) -> str:
    payload = json.dumps(
        {"created_at": row.created_at.isoformat(), "run_id": row.run_id},
        separators=(",", ":"),
    ).encode()
    return base64.urlsafe_b64encode(payload).decode()


def _decode_cursor(cursor: str) -> tuple[datetime, str]:
    try:
        data = json.loads(base64.urlsafe_b64decode(cursor))
        return datetime.fromisoformat(data["created_at"]), str(data["run_id"])
    except (ValueError, KeyError, TypeError) as exc:
        raise ApiProblem(
            422, "VALIDATION_ERROR", "Validation Error", "Invalid cursor"
        ) from exc


@router.post("/runs", response_model=RunResponse, status_code=202)
def create_run(
    payload: RunCreateRequest,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
    session: Annotated[Session, Depends(get_session)],
) -> RunResponse | JSONResponse:
    normalized = " ".join(payload.request_text.split())
    if not normalized:
        raise ApiProblem(
            422,
            "VALIDATION_ERROR",
            "Validation Error",
            "request_text must not be blank",
        )

    if payload.store_filter:
        resolver: StoreRegionResolver = request.app.state.store_region_resolver
        for store_id in payload.store_filter:
            try:
                region = resolver(store_id)
            except ApiProblem:
                raise
            except Exception as exc:
                raise ApiProblem(
                    503,
                    "UPSTREAM_UNAVAILABLE",
                    "Upstream Unavailable",
                    "store scope could not be verified",
                ) from exc
            if region is None:
                raise ApiProblem(
                    422,
                    "VALIDATION_ERROR",
                    "Validation Error",
                    f"unknown store in store_filter: {store_id}",
                )
            if not principal.allows_region(region):
                raise ApiProblem(
                    403,
                    "FORBIDDEN_SCOPE",
                    "Forbidden Scope",
                    f"store {store_id} is outside the actor's regions",
                )

    digest = digest_payload(
        {
            "actor_id": principal.user_id,
            "request_text": normalized,
            "store_filter": sorted(payload.store_filter or []),
        }
    )
    existing = session.scalars(
        select(RunRow).where(
            RunRow.actor_id == principal.user_id,
            RunRow.client_idempotency_key == payload.client_idempotency_key,
        )
    ).first()
    if existing is not None:
        if existing.request_digest != digest:
            raise ApiProblem(
                409,
                "IDEMPOTENCY_CONFLICT",
                "Idempotency Conflict",
                "client_idempotency_key already used with a different payload",
            )
        # Idempotent replay: same key + same payload returns the existing run (200).
        return JSONResponse(
            status_code=200, content=_to_response(existing).model_dump(mode="json")
        )

    row = RunRow(
        run_id=f"run_{uuid.uuid4().hex}",
        actor_id=principal.user_id,
        status="PENDING",
        normalized_request=normalized,
        client_idempotency_key=payload.client_idempotency_key,
        request_digest=digest,
        state_version=1,
    )
    session.add(row)
    session.flush()
    job = create_dispatch_for_run(session, row)
    session.commit()
    session.refresh(row)
    # Publish after commit; failure leaves the row for the reconciler (202 stands).
    publisher = request.app.state.dispatch_publisher
    if publisher is not None:
        publish_dispatch(session, job, publisher, now=datetime.now(UTC))
        session.refresh(row)
    return _to_response(row)


@router.get("/runs", response_model=RunListResponse)
def list_runs(
    principal: Annotated[Principal, Depends(get_principal)],
    session: Annotated[Session, Depends(get_session)],
    limit: int = Query(default=20, ge=1, le=100),
    cursor: str | None = None,
) -> RunListResponse:
    stmt = select(RunRow).order_by(RunRow.created_at.desc(), RunRow.run_id.desc())
    if not principal.is_admin:
        stmt = stmt.where(RunRow.actor_id == principal.user_id)
    if cursor is not None:
        created_at, run_id = _decode_cursor(cursor)
        stmt = stmt.where(
            (RunRow.created_at < created_at)
            | ((RunRow.created_at == created_at) & (RunRow.run_id < run_id))
        )
    rows = list(session.scalars(stmt.limit(limit + 1)).all())
    next_cursor = _encode_cursor(rows[limit - 1]) if len(rows) > limit else None
    return RunListResponse(
        items=[_to_response(r) for r in rows[:limit]], next_cursor=next_cursor
    )


@router.get("/runs/{run_id}", response_model=RunDetailResponse)
def get_run(
    run_id: str,
    principal: Annotated[Principal, Depends(get_principal)],
    session: Annotated[Session, Depends(get_session)],
) -> RunDetailResponse:
    row = _readable_run(session, run_id, principal)
    records = _evidence_rows(session, run_id)
    readable_ids = {r.evidence_id for r in records if _in_scope(r, principal)}
    proposals = session.execute(
        select(ProposalRow, ApprovalRow, OperationAttemptRow)
        .outerjoin(ApprovalRow, ApprovalRow.proposal_id == ProposalRow.proposal_id)
        .outerjoin(
            OperationAttemptRow,
            OperationAttemptRow.proposal_id == ProposalRow.proposal_id,
        )
        .where(ProposalRow.run_id == run_id)
        .order_by(ProposalRow.created_at.desc(), ProposalRow.proposal_id)
    ).all()
    return RunDetailResponse(
        **_to_response(row).model_dump(),
        findings=[
            _to_finding(record, readable_ids)
            for record in latest_findings(records)
            if record.evidence_id in readable_ids
        ],
        proposals=[_to_proposal_ref(p, a, t) for p, a, t in proposals],
    )


@router.get("/runs/{run_id}/evidence", response_model=EvidenceListResponse)
def get_run_evidence(
    run_id: str,
    principal: Annotated[Principal, Depends(get_principal)],
    session: Annotated[Session, Depends(get_session)],
) -> EvidenceListResponse:
    """Every stored record of the run, oldest first, with sanitized payloads."""
    _readable_run(session, run_id, principal)
    return EvidenceListResponse(
        items=[
            EvidenceResponse(
                schema_version=record.schema_version,
                evidence_id=record.evidence_id,
                run_id=record.run_id,
                source_type=record.source_type,
                source_id=record.source_id,
                observed_at=record.observed_at,
                content_sha256=record.content_sha256,
                scope=record.scope,
                locator=record.locator,
                payload=(
                    project_finding(record.payload)
                    if record.source_type == FINDING_SOURCE_TYPE
                    else record.payload  # sanitized before it was stored
                ),
            )
            for record in _evidence_rows(session, run_id)
            if _in_scope(record, principal)
        ]
    )


@router.get("/runs/{run_id}/events")
def stream_run_events(
    run_id: str,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
    session: Annotated[Session, Depends(get_session)],
    cursor: int = Query(default=0, ge=0),
    last_event_id: Annotated[int | None, Header(ge=0)] = None,
) -> StreamingResponse:
    """Authenticated SSE replay + follow (API-CONTRACT).

    Events replay after `Last-Event-ID`, or else after `cursor` (sequence). The
    stream then polls until the run is terminal and no events remain, and closes
    with a STREAM_END frame so that the client does not reconnect.

    Access is checked at the start (404 out-of-scope, no existence leak) and
    again periodically; the stream closes without STREAM_END when it is lost.
    """
    _readable_run(session, run_id, principal)
    # The dependency stays open until the response ends; free its connection.
    session.close()

    factory = request.app.state.session_factory
    poll_seconds = float(request.app.state.sse_poll_seconds)
    access_check_seconds = float(request.app.state.sse_access_check_seconds)

    def has_access() -> bool:
        try:
            current = get_principal(request)
            with factory() as access_session:
                _readable_run(access_session, run_id, current)
        except ApiProblem:
            return False
        return True

    def generate() -> Iterator[str]:
        last = cursor if last_event_id is None else last_event_id
        checked_at = time.monotonic()
        while True:
            if time.monotonic() - checked_at >= access_check_seconds:
                if not has_access():
                    return
                checked_at = time.monotonic()
            with factory() as poll_session:
                # Status first: an event committed with the final status is then
                # always seen before the stream ends.
                status = poll_session.scalar(
                    select(RunRow.status).where(RunRow.run_id == run_id)
                )
                events = list(
                    poll_session.scalars(
                        select(RunEventRow)
                        .where(
                            RunEventRow.run_id == run_id,
                            RunEventRow.sequence > last,
                        )
                        .order_by(RunEventRow.sequence)
                        .limit(100)
                    ).all()
                )
            for event in events:
                last = event.sequence
                data = json.dumps(event.payload, ensure_ascii=False, default=str)
                yield f"id: {event.sequence}\nevent: {event.event_type}\ndata: {data}\n\n"
            if status in _TERMINAL_STATUSES and not events:
                yield f"event: STREAM_END\ndata: {json.dumps({'status': status})}\n\n"
                return
            if not events:
                time.sleep(poll_seconds)

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={"X-Accel-Buffering": "no"},
    )


@router.post("/runs/{run_id}/cancel", response_model=RunResponse)
def cancel_run_endpoint(
    run_id: str,
    principal: Annotated[Principal, Depends(get_principal)],
    session: Annotated[Session, Depends(get_session)],
) -> RunResponse:
    """Cancel before any write dispatch (M4.3); idempotent when already cancelled."""
    try:
        row = cancel_run(session, run_id, principal, now=datetime.now(UTC))
    except CancellationError as exc:
        session.rollback()
        raise ApiProblem(
            exc.status_code, exc.code, exc.code.title().replace("_", " "), exc.detail
        ) from exc
    session.commit()
    session.refresh(row)
    return _to_response(row)
