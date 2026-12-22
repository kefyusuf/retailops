"""Durable dispatch: run+dispatch transaction, lease/fencing, reconciler.

PostgreSQL is the source of truth; the broker publish happens after commit and
may be duplicated (worker claim CAS makes duplicate delivery safe). A stale
worker's fence no longer matches, so it cannot renew, complete, or overwrite
newer state.
"""

import uuid
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from retailops.application.canonical import digest_payload
from retailops.infrastructure.app_models import (
    DispatchJobRow,
    EvidenceRow,
    RunEventRow,
    RunRow,
)

Publisher = Callable[[str, int], bool]


def create_dispatch_for_run(session: Session, run: RunRow) -> DispatchJobRow:
    """Add the generation-1 dispatch row inside the caller's transaction."""
    job = DispatchJobRow(
        job_id=f"job_{uuid.uuid4().hex}",
        run_id=run.run_id,
        generation=1,
        status="PENDING",
        fence=0,
    )
    session.add(job)
    session.flush()
    return job


def publish_dispatch(
    session: Session, job: DispatchJobRow, publisher: Publisher, *, now: datetime
) -> bool:
    """Publish outside the run-creation transaction; mark published on success."""
    try:
        published = publisher(job.run_id, job.generation)
    except Exception:
        return False
    if not published:
        return False
    session.execute(
        update(DispatchJobRow)
        .where(DispatchJobRow.job_id == job.job_id)
        .values(published_at=now)
    )
    session.commit()
    return True


def claim_dispatch(
    session: Session,
    job_id: str,
    *,
    worker_id: str,
    lease_seconds: int,
    now: datetime,
) -> int | None:
    """CAS-claim a dispatch; returns the new fence or None if not claimable."""
    job = session.get(DispatchJobRow, job_id)
    if job is None or job.status not in {"PENDING", "RUNNING"}:
        return None
    if (
        job.lease_until is not None
        and job.lease_until > now
        and job.lease_owner != worker_id
    ):
        return None
    expected = job.fence
    result: Any = session.execute(
        update(DispatchJobRow)
        .where(DispatchJobRow.job_id == job_id, DispatchJobRow.fence == expected)
        .values(
            lease_owner=worker_id,
            lease_until=now + timedelta(seconds=lease_seconds),
            fence=expected + 1,
            status="RUNNING",
        )
    )
    session.commit()
    return expected + 1 if result.rowcount == 1 else None


def renew_dispatch_lease(
    session: Session,
    job_id: str,
    *,
    worker_id: str,
    fence: int,
    lease_seconds: int,
    now: datetime,
) -> bool:
    result: Any = session.execute(
        update(DispatchJobRow)
        .where(
            DispatchJobRow.job_id == job_id,
            DispatchJobRow.lease_owner == worker_id,
            DispatchJobRow.fence == fence,
            DispatchJobRow.lease_until > now,
        )
        .values(lease_until=now + timedelta(seconds=lease_seconds))
    )
    session.commit()
    return bool(result.rowcount == 1)


def complete_dispatch(
    session: Session,
    job_id: str,
    *,
    worker_id: str,
    fence: int,
    now: datetime,
) -> bool:
    """Mark COMPLETED under fence ownership (commits the caller's transaction)."""
    result: Any = session.execute(
        update(DispatchJobRow)
        .where(
            DispatchJobRow.job_id == job_id,
            DispatchJobRow.lease_owner == worker_id,
            DispatchJobRow.fence == fence,
        )
        .values(
            status="COMPLETED", lease_owner=None, lease_until=None, published_at=now
        )
    )
    committed = bool(result.rowcount == 1)
    session.commit()
    return committed


def append_event(
    session: Session, run_id: str, event_type: str, payload: dict[str, Any]
) -> RunEventRow:
    """Append with the next per-run sequence under a run-row lock (no commit)."""
    session.execute(
        select(RunRow.run_id).where(RunRow.run_id == run_id).with_for_update()
    ).first()
    next_sequence = (
        int(
            session.scalar(
                select(func.coalesce(func.max(RunEventRow.sequence), 0)).where(
                    RunEventRow.run_id == run_id
                )
            )
            or 0
        )
        + 1
    )
    event = RunEventRow(
        run_id=run_id, sequence=next_sequence, event_type=event_type, payload=payload
    )
    session.add(event)
    session.flush()
    return event


def _hashable(value: Any) -> Any:
    """Float-safe copy for evidence content hashing (approval digests stay strict)."""
    if isinstance(value, float):
        return str(value)
    if isinstance(value, dict):
        return {k: _hashable(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_hashable(v) for v in value]
    return value


def record_evidence(
    session: Session,
    *,
    run_id: str,
    source_type: str,
    source_id: str,
    payload: dict[str, Any],
    scope: list[str],
    observed_at: datetime,
    locator: str | None = None,
    evidence_id: str | None = None,
) -> EvidenceRow:
    row = EvidenceRow(
        evidence_id=evidence_id or f"ev_{uuid.uuid4().hex}",
        run_id=run_id,
        source_type=source_type,
        source_id=source_id,
        content_sha256=digest_payload(_hashable(payload)),
        scope=scope,
        locator=locator or f"{source_type}:{source_id}",
        payload=payload,
        observed_at=observed_at,
    )
    session.add(row)
    session.flush()
    return row


def reconcile_dispatches(
    session: Session, publisher: Publisher, *, now: datetime
) -> int:
    """Republish unpublished or stale-leased dispatches (duplicate publish is
    safe: worker claim CAS + fence makes re-delivery a no-op)."""
    jobs = list(
        session.scalars(
            select(DispatchJobRow).where(
                DispatchJobRow.status != "COMPLETED",
                (DispatchJobRow.published_at.is_(None))
                | (DispatchJobRow.lease_until.is_(None))
                | (DispatchJobRow.lease_until < now),
            )
        ).all()
    )
    published = 0
    for job in jobs:
        try:
            ok = publisher(job.run_id, job.generation)
        except Exception:
            ok = False
        if ok:
            job.published_at = now
            published += 1
    session.commit()
    return published
