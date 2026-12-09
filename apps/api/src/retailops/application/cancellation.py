"""Run cancellation before any irreversible write dispatch (M4.3).

Allowed from PENDING / WAITING_FOR_APPROVAL when no write attempt has been
sent and no worker holds an active lease. Cancelling is idempotent, cascades
pending dispatches to CANCELLED and pending proposals to SUPERSEDED, all via
state-version CAS in the caller's transaction (flush only).
"""

from datetime import datetime
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from retailops.application.principal import Principal
from retailops.infrastructure.app_models import (
    DispatchJobRow,
    OperationAttemptRow,
    ProposalRow,
    RunRow,
)


class CancellationError(Exception):
    def __init__(self, status_code: int, code: str, detail: str) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.code = code
        self.detail = detail


def cancel_run(
    session: Session, run_id: str, principal: Principal, *, now: datetime
) -> RunRow:
    run = session.get(RunRow, run_id)
    if run is None or (not principal.is_admin and run.actor_id != principal.user_id):
        raise CancellationError(404, "NOT_FOUND", "run not found")
    if run.status == "CANCELLED":
        return run
    if run.status not in {"PENDING", "WAITING_FOR_APPROVAL"}:
        raise CancellationError(
            409, "CONFLICT", f"run in status {run.status} cannot be cancelled"
        )

    attempts = session.scalars(
        select(OperationAttemptRow).where(OperationAttemptRow.run_id == run_id)
    ).all()
    if any(
        a.attempt_count > 0 or a.status in {"SENT", "VERIFIED", "RECONCILING"}
        for a in attempts
    ):
        raise CancellationError(409, "CONFLICT", "write dispatch already started")
    active_leases = session.scalars(
        select(DispatchJobRow).where(
            DispatchJobRow.run_id == run_id,
            DispatchJobRow.status == "RUNNING",
            DispatchJobRow.lease_until.is_not(None),
        )
    ).all()
    if any(
        job.lease_until is not None and job.lease_until > now for job in active_leases
    ):
        # A claimed worker may be executing; refusing is the safe answer.
        raise CancellationError(409, "CONFLICT", "run execution is in progress")

    result: Any = session.execute(
        update(RunRow)
        .where(
            RunRow.run_id == run_id,
            RunRow.state_version == run.state_version,
            RunRow.status.in_(["PENDING", "WAITING_FOR_APPROVAL"]),
        )
        .values(
            status="CANCELLED", outcome="cancelled", state_version=run.state_version + 1
        )
    )
    if result.rowcount != 1:
        raise CancellationError(409, "CONFLICT", "run changed concurrently")
    session.execute(
        update(DispatchJobRow)
        .where(DispatchJobRow.run_id == run_id, DispatchJobRow.status == "PENDING")
        .values(status="CANCELLED")
    )
    session.execute(
        update(ProposalRow)
        .where(ProposalRow.run_id == run_id, ProposalRow.status == "PENDING")
        .values(status="SUPERSEDED")
    )
    session.flush()
    session.refresh(run)
    return run
