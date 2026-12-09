"""Server-only idempotent executor for approved proposals (M4.2).

Flow: durable attempt intent (committed before any send) → recheck approval,
scopes and policy version → send with the stable operation key derived from
the proposal id → authoritative read-back by key → VERIFIED. Transport
ambiguity parks the attempt/run in RECONCILING; `reconcile_operation` recovers
by key (found+matching = verified, found-mismatched = conflict, absent =
safe resend under the same key). The executor is server composition only —
LLM agents never receive the write tool.
"""

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from retailops.infrastructure.app_models import (
    ApprovalRow,
    AttemptEventRow,
    OperationAttemptRow,
    ProposalRow,
    RunRow,
    UserRegionRow,
    UserRow,
)
from retailops.infrastructure.erp_client import ErpError, HttpErpClient
from retailops.policies.rules import PolicyRuleConfig


@dataclass(frozen=True, slots=True)
class ExecutionResult:
    status: str  # VERIFIED | FAILED | RECONCILING | NOT_APPROVED
    run_id: str
    proposal_id: str | None = None
    request_id: str | None = None
    outcome: str | None = None


class ExecutorService:
    def __init__(
        self,
        session_factory: sessionmaker[Session],
        *,
        erp_client: HttpErpClient,
        store_region_resolver: Callable[[str], str | None],
        rules: PolicyRuleConfig | None = None,
    ) -> None:
        self._factory = session_factory
        self._erp = erp_client
        self._resolver = store_region_resolver
        self._rules = rules or PolicyRuleConfig()

    # -- internal helpers ------------------------------------------------------

    def _attempt_event(
        self,
        session: Session,
        operation_key: str,
        event_type: str,
        detail: dict[str, Any],
    ) -> None:
        session.add(
            AttemptEventRow(
                attempt_event_id=f"evt_{uuid.uuid4().hex}",
                operation_key=operation_key,
                event_type=event_type,
                detail=detail,
            )
        )

    def _user_regions(self, session: Session, user_id: str) -> frozenset[str]:
        return frozenset(
            session.scalars(
                select(UserRegionRow.region).where(UserRegionRow.user_id == user_id)
            ).all()
        )

    def _mark_failed(
        self,
        session: Session,
        *,
        proposal: ProposalRow,
        attempt: OperationAttemptRow | None,
        outcome: str,
    ) -> ExecutionResult:
        proposal.status = "SUPERSEDED"
        if attempt is not None:
            attempt.status = "FAILED"
            self._attempt_event(
                session, attempt.operation_key, "FAILED", {"outcome": outcome}
            )
        run = session.get(RunRow, proposal.run_id)
        if run is not None:
            run.status = "FAILED"
            run.outcome = outcome
            run.state_version += 1
        session.commit()
        return ExecutionResult(
            "FAILED", proposal.run_id, proposal.proposal_id, None, outcome
        )

    def _mark_verified(
        self,
        session: Session,
        *,
        proposal: ProposalRow,
        attempt: OperationAttemptRow,
        request_id: str,
    ) -> ExecutionResult:
        attempt.status = "VERIFIED"
        attempt.remote_request_id = request_id
        self._attempt_event(
            session,
            attempt.operation_key,
            "VERIFIED",
            {"remote_request_id": request_id},
        )
        proposal.status = "EXECUTED"
        run = session.get(RunRow, proposal.run_id)
        if run is not None:
            run.status = "COMPLETED"
            run.outcome = "transfer_requested"
            run.state_version += 1
        session.commit()
        return ExecutionResult(
            "VERIFIED",
            proposal.run_id,
            proposal.proposal_id,
            request_id,
            "transfer_requested",
        )

    def _mark_reconciling(
        self,
        session: Session,
        *,
        proposal: ProposalRow,
        attempt: OperationAttemptRow,
    ) -> ExecutionResult:
        attempt.status = "RECONCILING"
        self._attempt_event(session, attempt.operation_key, "RECONCILING", {})
        run = session.get(RunRow, proposal.run_id)
        if run is not None:
            run.status = "RECONCILING"
            run.outcome = "reconciling"
            run.state_version += 1
        session.commit()
        return ExecutionResult(
            "RECONCILING", proposal.run_id, proposal.proposal_id, None, "reconciling"
        )

    def _precheck(
        self, session: Session, proposal: ProposalRow, approval: ApprovalRow | None
    ) -> str | None:
        """Return a failure outcome code, or None when execution may proceed."""
        if approval is None or approval.decision != "APPROVED":
            return "not_approved"
        if approval.payload_hash != proposal.payload_hash:
            return "digest_mismatch"
        if proposal.policy_version != self._rules.version:
            return "stale_policy"
        payload = proposal.payload
        regions = {
            self._resolver(str(payload["source_store_id"])),
            self._resolver(str(payload["target_store_id"])),
        }
        if None in regions:
            return "not_found"
        for user_id in (proposal.proposer_id, approval.approver_id):
            if user_id is None:
                return "not_approved"
            user_regions = self._user_regions(session, user_id)
            user = session.get(UserRow, user_id)
            is_admin = user is not None and user.role == "admin"
            if not is_admin and not set(regions).issubset(user_regions):
                return "forbidden_scope"
        return None

    def _erp_payload(self, proposal: ProposalRow) -> dict[str, Any]:
        payload = proposal.payload
        return {
            "operation_key": f"op-{proposal.proposal_id}",
            "payload_hash": proposal.payload_hash,
            "sku": payload["sku"],
            "source_store_id": payload["source_store_id"],
            "target_store_id": payload["target_store_id"],
            "quantity": payload["quantity"],
            "source_inventory_version": payload["source_inventory_version"],
            "target_inventory_version": payload["target_inventory_version"],
        }

    def _send_and_verify(
        self, proposal: ProposalRow, attempt: OperationAttemptRow
    ) -> ExecutionResult:
        """One send with read-back verification; ambiguous outcomes reconcile."""
        erp_payload = self._erp_payload(proposal)
        try:
            created = self._erp.create_transfer_request(erp_payload)
        except ErpError as exc:
            if exc.code == "STALE_INVENTORY_VERSION":
                with self._factory() as session:
                    fresh_proposal = session.get(ProposalRow, proposal.proposal_id)
                    fresh_attempt = session.get(
                        OperationAttemptRow, attempt.operation_key
                    )
                    assert fresh_proposal is not None
                    return self._mark_failed(
                        session,
                        proposal=fresh_proposal,
                        attempt=fresh_attempt,
                        outcome="stale_proposal",
                    )
            if exc.code in {"OPEN_REQUEST_EXISTS", "OPERATION_KEY_CONFLICT"}:
                # A concurrent/duplicate send may already have created ours.
                return self.reconcile_operation(attempt.operation_key, _from_send=True)
            with self._factory() as session:
                fresh_proposal = session.get(ProposalRow, proposal.proposal_id)
                fresh_attempt = session.get(OperationAttemptRow, attempt.operation_key)
                assert fresh_proposal is not None and fresh_attempt is not None
                return self._mark_reconciling(
                    session, proposal=fresh_proposal, attempt=fresh_attempt
                )
        except httpx.HTTPError:
            with self._factory() as session:
                fresh_proposal = session.get(ProposalRow, proposal.proposal_id)
                fresh_attempt = session.get(OperationAttemptRow, attempt.operation_key)
                assert fresh_proposal is not None and fresh_attempt is not None
                return self._mark_reconciling(
                    session, proposal=fresh_proposal, attempt=fresh_attempt
                )

        request_id = str(created.get("request_id", ""))
        if not request_id or str(created.get("payload_hash")) != proposal.payload_hash:
            return self.reconcile_operation(attempt.operation_key, _from_send=True)
        try:
            read_back = self._erp.get_transfer_by_key(attempt.operation_key)
        except (ErpError, httpx.HTTPError):
            read_back = None
        if (
            read_back is None
            or str(read_back.get("payload_hash")) != proposal.payload_hash
        ):
            return self.reconcile_operation(attempt.operation_key, _from_send=True)
        with self._factory() as session:
            fresh_proposal = session.get(ProposalRow, proposal.proposal_id)
            fresh_attempt = session.get(OperationAttemptRow, attempt.operation_key)
            assert fresh_proposal is not None and fresh_attempt is not None
            return self._mark_verified(
                session,
                proposal=fresh_proposal,
                attempt=fresh_attempt,
                request_id=str(read_back.get("request_id", request_id)),
            )

    # -- public API --------------------------------------------------------------

    def execute_approved(self, run_id: str) -> ExecutionResult:
        with self._factory() as session:
            proposal = session.scalars(
                select(ProposalRow)
                .where(
                    ProposalRow.run_id == run_id,
                    ProposalRow.status.in_(["APPROVED", "EXECUTED"]),
                )
                .order_by(ProposalRow.created_at.desc())
            ).first()
            if proposal is None:
                return ExecutionResult("NOT_APPROVED", run_id)
            if proposal.status == "EXECUTED":
                verified_attempt = session.scalars(
                    select(OperationAttemptRow).where(
                        OperationAttemptRow.proposal_id == proposal.proposal_id,
                        OperationAttemptRow.status == "VERIFIED",
                    )
                ).first()
                if verified_attempt is not None:
                    return ExecutionResult(
                        "VERIFIED",
                        run_id,
                        proposal.proposal_id,
                        verified_attempt.remote_request_id,
                        "transfer_requested",
                    )
                return ExecutionResult("NOT_APPROVED", run_id, proposal.proposal_id)
            approval = session.scalars(
                select(ApprovalRow).where(
                    ApprovalRow.proposal_id == proposal.proposal_id
                )
            ).first()
            failure = self._precheck(session, proposal, approval)
            if failure == "not_approved":
                return ExecutionResult("NOT_APPROVED", run_id, proposal.proposal_id)
            if failure is not None:
                attempt = session.scalars(
                    select(OperationAttemptRow).where(
                        OperationAttemptRow.proposal_id == proposal.proposal_id
                    )
                ).first()
                return self._mark_failed(
                    session, proposal=proposal, attempt=attempt, outcome=failure
                )
            attempt = session.scalars(
                select(OperationAttemptRow).where(
                    OperationAttemptRow.proposal_id == proposal.proposal_id
                )
            ).first()
            if attempt is not None and attempt.status == "VERIFIED":
                return ExecutionResult(
                    "VERIFIED",
                    run_id,
                    proposal.proposal_id,
                    attempt.remote_request_id,
                    "transfer_requested",
                )
            if attempt is None:
                attempt = OperationAttemptRow(
                    operation_key=f"op-{proposal.proposal_id}",
                    proposal_id=proposal.proposal_id,
                    run_id=run_id,
                    payload_hash=proposal.payload_hash,
                    status="PENDING",
                    attempt_count=0,
                )
                session.add(attempt)
                session.flush()
            # Record the send intent durably before any outbound call.
            attempt.status = "SENT"
            attempt.attempt_count += 1
            attempt.last_attempt_at = datetime.now(UTC)
            self._attempt_event(
                session,
                attempt.operation_key,
                "SENT",
                {"attempt_count": attempt.attempt_count},
            )
            session.commit()
            proposal_id = proposal.proposal_id
            operation_key = attempt.operation_key

        with self._factory() as session:
            fresh_proposal = session.get(ProposalRow, proposal_id)
            fresh_attempt = session.get(OperationAttemptRow, operation_key)
            assert fresh_proposal is not None and fresh_attempt is not None
            return self._send_and_verify(fresh_proposal, fresh_attempt)

    def reconcile_operation(
        self, operation_key: str, *, _from_send: bool = False
    ) -> ExecutionResult:
        with self._factory() as session:
            attempt = session.get(OperationAttemptRow, operation_key)
            if attempt is None:
                return ExecutionResult(
                    "NOT_APPROVED", "", None, None, "unknown_operation"
                )
            proposal = session.get(ProposalRow, attempt.proposal_id)
            assert proposal is not None
            if attempt.status == "VERIFIED":
                return ExecutionResult(
                    "VERIFIED",
                    attempt.run_id,
                    proposal.proposal_id,
                    attempt.remote_request_id,
                    "transfer_requested",
                )
            if attempt.status == "FAILED":
                return ExecutionResult(
                    "FAILED", attempt.run_id, proposal.proposal_id, None, "failed"
                )
            proposal_id = proposal.proposal_id

        try:
            existing = self._erp.get_transfer_by_key(operation_key)
        except (ErpError, httpx.HTTPError):
            existing = None
            with self._factory() as session:
                p = session.get(ProposalRow, proposal_id)
                a = session.get(OperationAttemptRow, operation_key)
                assert p is not None and a is not None
                return self._mark_reconciling(session, proposal=p, attempt=a)

        if existing is not None:
            if str(existing.get("payload_hash")) == proposal.payload_hash:
                with self._factory() as session:
                    p = session.get(ProposalRow, proposal_id)
                    a = session.get(OperationAttemptRow, operation_key)
                    assert p is not None and a is not None
                    return self._mark_verified(
                        session,
                        proposal=p,
                        attempt=a,
                        request_id=str(existing.get("request_id", "")),
                    )
            with self._factory() as session:
                p = session.get(ProposalRow, proposal_id)
                a = session.get(OperationAttemptRow, operation_key)
                assert p is not None and a is not None
                return self._mark_failed(
                    session, proposal=p, attempt=a, outcome="conflict"
                )

        if _from_send:
            # A send just failed/conflicted and by-key is absent: resending
            # would loop (e.g. another proposal's OPEN request blocks the
            # route). Fail closed as a conflict instead.
            with self._factory() as session:
                p = session.get(ProposalRow, proposal_id)
                a = session.get(OperationAttemptRow, operation_key)
                assert p is not None and a is not None
                return self._mark_failed(
                    session, proposal=p, attempt=a, outcome="conflict"
                )

        # Authoritatively absent (mock ERP lookup is a strongly consistent PK
        # lookup by operation key): safe to resend under the same key once.
        with self._factory() as session:
            p = session.get(ProposalRow, proposal_id)
            a = session.get(OperationAttemptRow, operation_key)
            assert p is not None and a is not None
            a.status = "SENT"
            a.attempt_count += 1
            a.last_attempt_at = datetime.now(UTC)
            self._attempt_event(
                session,
                operation_key,
                "SENT",
                {"attempt_count": a.attempt_count, "reconcile_resend": True},
            )
            session.commit()
            fresh_proposal, fresh_attempt = p, a
        return self._send_and_verify(fresh_proposal, fresh_attempt)
