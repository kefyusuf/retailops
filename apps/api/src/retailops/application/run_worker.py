"""Worker execution path shared by Celery task and in-process tests (M2.3).

Claim → RUN_STARTED → graph execution → fenced persist (run state CAS,
evidence, RUN_COMPLETED/FAILED, dispatch completion) in one transaction.
A worker whose fence went stale writes nothing.
"""

from collections.abc import Callable
from contextlib import ExitStack
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.orm import Session, sessionmaker

from retailops.application.checkpoint_guard import (
    CURRENT_GRAPH_VERSION,
    assert_checkpoint_compatible,
)
from retailops.application.coordinator import RunOutcome, execute_run
from retailops.application.dispatch import (
    append_event,
    claim_dispatch,
    complete_dispatch,
    record_evidence,
    renew_dispatch_lease,
)
from retailops.application.memory import (
    append_session_summary_in_session,
    record_episode_in_session,
)
from retailops.application.principal import Principal
from retailops.infrastructure.app_models import (
    DispatchJobRow,
    RunRow,
    UserRegionRow,
    UserRow,
)


@dataclass(frozen=True, slots=True)
class DispatchResult:
    status: (
        str  # COMPLETED | FAILED | ALREADY_COMPLETED | LEASE_UNAVAILABLE | STALE_LEASE
    )
    run_id: str | None = None
    outcome: str | None = None


def run_dispatch_once(
    session_factory: sessionmaker[Session],
    *,
    job_id: str,
    worker_id: str,
    graph_factory: Callable[[Principal], Any],
    now: datetime | None = None,
    lease_seconds: int = 30,
) -> DispatchResult:
    moment = now or datetime.now(UTC)
    with session_factory() as session:
        fence = claim_dispatch(
            session,
            job_id,
            worker_id=worker_id,
            lease_seconds=lease_seconds,
            now=moment,
        )
        job = session.get(DispatchJobRow, job_id)
        if job is None:
            return DispatchResult("LEASE_UNAVAILABLE")
        run_id = job.run_id
        if fence is None:
            if job.status == "COMPLETED":
                return DispatchResult("ALREADY_COMPLETED", run_id=run_id)
            return DispatchResult("LEASE_UNAVAILABLE", run_id=run_id)

        run = session.get(RunRow, run_id)
        if run is None:
            return DispatchResult("FAILED", run_id=run_id)
        user = session.get(UserRow, run.actor_id)
        if user is None:
            return DispatchResult("FAILED", run_id=run_id)
        regions = frozenset(
            session.scalars(
                select(UserRegionRow.region).where(
                    UserRegionRow.user_id == user.user_id
                )
            ).all()
        )
        principal = Principal(user_id=user.user_id, role=user.role, regions=regions)  # type: ignore[arg-type]
        expected_version = run.state_version
        request_text = run.normalized_request

        append_event(session, run_id, "RUN_STARTED", {"status": "RUNNING"})
        session.commit()

        try:
            with ExitStack() as stack:
                maybe_graph = graph_factory(principal)
                graph = (
                    stack.enter_context(maybe_graph)
                    if hasattr(maybe_graph, "__enter__")
                    else maybe_graph
                )
                # Refuse to resume an incompatible checkpoint (fail closed).
                try:
                    snapshot = graph.get_state({"configurable": {"thread_id": run_id}})
                    if snapshot is not None and getattr(snapshot, "values", None):
                        assert_checkpoint_compatible(
                            snapshot.values, CURRENT_GRAPH_VERSION
                        )
                except ValueError as exc:
                    if "incompatible" in str(exc):
                        raise
                    # e.g. "No checkpointer set" on plain compiled graphs.
                except Exception:
                    pass  # no checkpoint state yet — fresh execution
                outcome = execute_run(
                    graph,
                    request_text=request_text,
                    actor_id=principal.user_id,
                    role=principal.role,
                    regions=principal.regions,
                    run_id=run_id,
                    trace_id=run_id,
                )
        except Exception as exc:  # graph construction/execution failure = FAILED run
            outcome = RunOutcome(
                status="FAILED",
                outcome="failed",
                findings=[
                    {"type": "error", "code": "EXECUTION_ERROR", "detail": str(exc)}
                ],
                evidence_ids=[],
                tool_calls=[],
                state={},
            )

        if not renew_dispatch_lease(
            session,
            job_id,
            worker_id=worker_id,
            fence=fence,
            lease_seconds=lease_seconds,
            now=moment,
        ):
            session.rollback()
            return DispatchResult("STALE_LEASE", run_id=run_id, outcome=outcome.outcome)

        updated: Any = session.execute(
            update(RunRow)
            .where(RunRow.run_id == run_id, RunRow.state_version == expected_version)
            .values(
                status=outcome.status,
                outcome=outcome.outcome,
                state_version=expected_version + 1,
                graph_version=outcome.state.get("graph_version", CURRENT_GRAPH_VERSION),
            )
        )
        if updated.rowcount != 1:
            session.rollback()
            return DispatchResult("STALE_LEASE", run_id=run_id, outcome=outcome.outcome)

        for finding in outcome.findings:
            record_evidence(
                session,
                run_id=run_id,
                source_type="agent_finding",
                source_id=str(finding.get("type", "finding")),
                payload=finding,
                scope=sorted(principal.regions),
                observed_at=moment,
            )
        # Memory references (never authority): episode + session summary.
        record_episode_in_session(
            session,
            principal.user_id,
            run_id=run_id,
            reference_id=run_id,
            summary=f"Run {outcome.status}/{outcome.outcome}",
            now=moment,
        )
        append_session_summary_in_session(
            session,
            principal.user_id,
            f"Run {run_id}: {outcome.outcome}",
            now=moment,
        )
        append_event(
            session,
            run_id,
            "RUN_COMPLETED" if outcome.status == "COMPLETED" else "RUN_FAILED",
            {"status": outcome.status, "outcome": outcome.outcome},
        )
        completed = complete_dispatch(
            session, job_id, worker_id=worker_id, fence=fence, now=moment
        )
        if not completed:
            session.rollback()
            return DispatchResult("STALE_LEASE", run_id=run_id, outcome=outcome.outcome)
        return DispatchResult(
            "COMPLETED" if outcome.status == "COMPLETED" else "FAILED",
            run_id=run_id,
            outcome=outcome.outcome,
        )
