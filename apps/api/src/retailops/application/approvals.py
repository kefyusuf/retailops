"""Transfer proposal + approval gate (M4.1, TOOL-CONTRACT write protocol).

Proposals bind an immutable canonical payload by SHA-256 (EVIDENCE-CONTRACT
canonical JSON). Approval requires a distinct in-scope regional manager,
matches the digest exactly, happens before expiry, and is written once via
CAS. Approval atomically returns the run to PENDING with a new dispatch
generation (the resume path); rejection is terminal. No write execution
exists yet — M4.2 adds the executor behind this gate.
"""

import uuid
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from retailops.application.canonical import digest_payload
from retailops.application.findings import FINDING_SOURCE_TYPE, project_finding
from retailops.application.principal import Principal
from retailops.infrastructure.app_models import (
    ApprovalRow,
    DispatchJobRow,
    EvidenceRow,
    ProposalRow,
    RunRow,
)
from retailops.policies.rules import PolicyRuleConfig

StoreRegionResolver = Callable[[str], str | None]
Decision = Literal["APPROVED", "REJECTED"]


class ApprovalError(Exception):
    def __init__(self, status_code: int, code: str, detail: str) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.code = code
        self.detail = detail


class ProposalPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[1] = 1
    sku: str = Field(min_length=1, max_length=128)
    source_store_id: str = Field(min_length=1, max_length=128)
    target_store_id: str = Field(min_length=1, max_length=128)
    quantity: int = Field(ge=1, le=50)
    source_inventory_version: int = Field(ge=1)
    target_inventory_version: int = Field(ge=1)
    policy_version: str = Field(min_length=1, max_length=128)

    def canonical_dict(self) -> dict[str, Any]:
        return self.model_dump(mode="json")

    def digest(self) -> str:
        return digest_payload(self.canonical_dict())


@dataclass(frozen=True, slots=True)
class ProposalRecord:
    proposal_id: str
    run_id: str
    proposer_id: str
    payload_hash: str
    payload: ProposalPayload
    status: str
    expires_at: datetime


@dataclass(frozen=True, slots=True)
class DecisionRecord:
    proposal_id: str
    decision: str
    payload_hash: str
    approver_id: str
    decided_at: datetime
    run_id: str
    dispatch_generation: int | None = None


def _resolve_regions(
    payload: ProposalPayload, resolver: StoreRegionResolver
) -> tuple[str, str]:
    source_region = resolver(payload.source_store_id)
    target_region = resolver(payload.target_store_id)
    if source_region is None or target_region is None:
        raise ApprovalError(404, "NOT_FOUND", "source or target store not found")
    return source_region, target_region


def _require_scope(principal: Principal, regions: tuple[str, str]) -> None:
    if not all(principal.allows_region(region) for region in regions):
        raise ApprovalError(
            403, "FORBIDDEN_SCOPE", "stores are outside the actor's regions"
        )


def create_proposal(
    session: Session,
    *,
    run_id: str,
    proposer: Principal,
    payload: ProposalPayload,
    store_region_resolver: StoreRegionResolver,
    citations: Sequence[Any],
    now: datetime,
    rules: PolicyRuleConfig | None = None,
) -> ProposalRecord:
    """Create a PENDING proposal (flush only; caller owns the transaction)."""
    active_rules = rules or PolicyRuleConfig()
    if payload.source_store_id == payload.target_store_id:
        raise ApprovalError(422, "VALIDATION_ERROR", "source and target must differ")
    if not citations:
        raise ApprovalError(422, "NO_EVIDENCE", "policy citations are required")
    regions = _resolve_regions(payload, store_region_resolver)
    _require_scope(proposer, regions)
    if regions[0] != regions[1]:
        raise ApprovalError(422, "CROSS_REGION", "transfer stores must share a region")
    if session.get(RunRow, run_id) is None:
        raise ApprovalError(404, "NOT_FOUND", f"run {run_id} not found")

    expires_at = now + timedelta(minutes=active_rules.approval_expiry_minutes)
    digest = payload.digest()
    proposal_id = f"prop_{uuid.uuid4().hex}"
    row = ProposalRow(
        proposal_id=proposal_id,
        run_id=run_id,
        proposer_id=proposer.user_id,
        payload=payload.canonical_dict(),
        payload_hash=digest,
        policy_version=payload.policy_version,
        status="PENDING",
        expires_at=expires_at,
    )
    session.add(row)
    session.flush()
    session.add(
        ApprovalRow(
            approval_id=f"appr_{uuid.uuid4().hex}",
            proposal_id=proposal_id,
            payload_hash=digest,
            expires_at=expires_at,
        )
    )
    session.flush()
    return ProposalRecord(
        proposal_id=proposal_id,
        run_id=run_id,
        proposer_id=proposer.user_id,
        payload_hash=digest,
        payload=payload,
        status="PENDING",
        expires_at=expires_at,
    )


def _load_proposal(session: Session, proposal_id: str) -> ProposalRow:
    row = session.get(ProposalRow, proposal_id)
    if row is None:
        raise ApprovalError(404, "NOT_FOUND", "proposal not found")
    return row


def decide_proposal(
    session: Session,
    *,
    proposal_id: str,
    approver: Principal,
    decision: Decision,
    expected_digest: str,
    store_region_resolver: StoreRegionResolver,
    now: datetime,
) -> DecisionRecord:
    """Single CAS decision. Approval resumes the run via a new dispatch
    generation; rejection is terminal. Flush only (caller commits), except
    the expiry path which commits its own marking before raising."""
    proposal = _load_proposal(session, proposal_id)
    if approver.role != "manager":
        raise ApprovalError(403, "FORBIDDEN_ROLE", "only a regional manager may decide")
    if approver.user_id == proposal.proposer_id:
        raise ApprovalError(
            403, "SELF_APPROVAL", "proposer cannot approve their own proposal"
        )
    payload = ProposalPayload.model_validate(proposal.payload)
    _require_scope(approver, _resolve_regions(payload, store_region_resolver))

    if proposal.status == "PENDING" and now >= proposal.expires_at:
        session.execute(
            update(ProposalRow)
            .where(
                ProposalRow.proposal_id == proposal_id, ProposalRow.status == "PENDING"
            )
            .values(status="EXPIRED")
        )
        session.execute(
            update(RunRow)
            .where(RunRow.run_id == proposal.run_id)
            .values(
                status="FAILED",
                outcome="expired",
                state_version=RunRow.state_version + 1,
            )
        )
        session.commit()
        raise ApprovalError(409, "PROPOSAL_EXPIRED", "proposal has expired")
    if proposal.status != "PENDING":
        raise ApprovalError(
            409, "CONFLICT", f"proposal already decided: {proposal.status}"
        )
    if expected_digest != proposal.payload_hash:
        raise ApprovalError(
            409, "DIGEST_MISMATCH", "payload_hash does not match the proposal"
        )

    approval_result: Any = session.execute(
        update(ApprovalRow)
        .where(ApprovalRow.proposal_id == proposal_id, ApprovalRow.decision.is_(None))
        .values(decision=decision, approver_id=approver.user_id, decided_at=now)
    )
    if approval_result.rowcount != 1:
        session.rollback()
        raise ApprovalError(
            409, "CONFLICT", "proposal was already decided concurrently"
        )
    proposal_result: Any = session.execute(
        update(ProposalRow)
        .where(ProposalRow.proposal_id == proposal_id, ProposalRow.status == "PENDING")
        .values(status=decision)
    )
    if proposal_result.rowcount != 1:
        session.rollback()
        raise ApprovalError(409, "CONFLICT", "proposal changed concurrently")

    run = session.get(RunRow, proposal.run_id)
    generation: int | None = None
    if run is not None:
        if decision == "APPROVED":
            run.status = "PENDING"
            run.state_version += 1
            max_generation = int(
                session.scalar(
                    select(func.coalesce(func.max(DispatchJobRow.generation), 0)).where(
                        DispatchJobRow.run_id == proposal.run_id
                    )
                )
                or 0
            )
            job = DispatchJobRow(
                job_id=f"job_{uuid.uuid4().hex}",
                run_id=proposal.run_id,
                generation=max_generation + 1,
                status="PENDING",
                fence=0,
            )
            session.add(job)
            generation = job.generation
        else:
            run.status = "REJECTED"
            run.outcome = "rejected"
            run.state_version += 1
    session.flush()
    return DecisionRecord(
        proposal_id=proposal_id,
        decision=decision,
        payload_hash=proposal.payload_hash,
        approver_id=approver.user_id,
        decided_at=now,
        run_id=proposal.run_id,
        dispatch_generation=generation,
    )


def expire_proposals(session: Session, *, now: datetime) -> int:
    """Expire PENDING proposals past their deadline; waiting runs fail closed."""
    expired_ids = list(
        session.scalars(
            select(ProposalRow.proposal_id).where(
                ProposalRow.status == "PENDING",
                ProposalRow.expires_at <= now,
            )
        ).all()
    )
    if not expired_ids:
        return 0
    run_ids = list(
        session.scalars(
            select(ProposalRow.run_id).where(ProposalRow.proposal_id.in_(expired_ids))
        ).all()
    )
    session.execute(
        update(ProposalRow)
        .where(ProposalRow.proposal_id.in_(expired_ids))
        .values(status="EXPIRED")
    )
    session.execute(
        update(RunRow)
        .where(RunRow.run_id.in_(run_ids), RunRow.status == "WAITING_FOR_APPROVAL")
        .values(
            status="FAILED", outcome="expired", state_version=RunRow.state_version + 1
        )
    )
    session.flush()
    return len(expired_ids)


def get_proposal_record(session: Session, proposal_id: str) -> ProposalRecord | None:
    row = session.get(ProposalRow, proposal_id)
    if row is None:
        return None
    return ProposalRecord(
        proposal_id=row.proposal_id,
        run_id=row.run_id,
        proposer_id=row.proposer_id,
        payload_hash=row.payload_hash,
        payload=ProposalPayload.model_validate(row.payload),
        status=row.status,
        expires_at=row.expires_at,
    )


# Fields that tie a stored suggestion to a proposal: suggestion key, payload key.
_MATCHING_FIELDS = (
    ("sku", "sku"),
    ("source_store_id", "source_store_id"),
    ("target_store_id", "target_store_id"),
    ("suggested_quantity", "quantity"),
    ("source_inventory_version", "source_inventory_version"),
    ("target_inventory_version", "target_inventory_version"),
)


def proposal_stock(
    session: Session, records: Sequence[ProposalRecord]
) -> dict[str, dict[str, Any]]:
    """Stock figures behind each proposal, from the stored transfer suggestion.

    They are context for the decision and not part of the signed payload. The
    caller must already have checked that the actor may read the proposals.
    Proposals without stored figures (v0.3.0 and earlier) are left out.
    """
    by_run: dict[str, list[dict[str, Any]]] = {}
    rows = session.scalars(
        select(EvidenceRow)
        .where(
            EvidenceRow.run_id.in_({r.run_id for r in records}),
            EvidenceRow.source_type == FINDING_SOURCE_TYPE,
            EvidenceRow.source_id == "proposal_candidate",
        )
        .order_by(EvidenceRow.observed_at, EvidenceRow.evidence_id)
    )
    for row in rows:
        by_run.setdefault(row.run_id, []).append(row.payload)

    stock: dict[str, dict[str, Any]] = {}
    for record in records:
        payload = record.payload.canonical_dict()
        for candidate in by_run.get(record.run_id, []):
            if not (candidate.get("source_stock") and candidate.get("target_stock")):
                continue
            if any(candidate.get(c) != payload[p] for c, p in _MATCHING_FIELDS):
                continue
            finding = project_finding(candidate)
            stock[record.proposal_id] = {
                "source": finding["source_stock"],
                "target": finding["target_stock"],
                "sales_until": finding["window_end"],
            }
            break
    return stock


def list_pending_proposals(
    session: Session,
    principal: Principal,
    *,
    store_region_resolver: StoreRegionResolver,
    now: datetime,
) -> list[ProposalRecord]:
    if principal.role != "manager":
        raise ApprovalError(
            403, "FORBIDDEN_ROLE", "only a regional manager may list pending approvals"
        )
    expire_proposals(session, now=now)
    rows = session.scalars(
        select(ProposalRow)
        .where(ProposalRow.status == "PENDING", ProposalRow.expires_at > now)
        .order_by(ProposalRow.created_at, ProposalRow.proposal_id)
    ).all()
    records: list[ProposalRecord] = []
    for row in rows:
        if row.proposer_id == principal.user_id:
            continue
        payload = ProposalPayload.model_validate(row.payload)
        try:
            regions = _resolve_regions(payload, store_region_resolver)
        except ApprovalError:
            continue
        if not all(principal.allows_region(r) for r in regions):
            continue
        records.append(
            ProposalRecord(
                row.proposal_id,
                row.run_id,
                row.proposer_id,
                row.payload_hash,
                payload,
                row.status,
                row.expires_at,
            )
        )
    return records
