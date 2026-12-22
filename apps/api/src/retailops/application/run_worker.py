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

from retailops.application.approvals import (
    ApprovalError,
    ProposalPayload,
    create_proposal,
)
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
from retailops.application.evidence import record_scope
from retailops.application.memory import (
    append_session_summary_in_session,
    record_episode_in_session,
)
from retailops.application.principal import Principal
from retailops.infrastructure.app_models import (
    DispatchJobRow,
    ProposalRow,
    RunRow,
    UserRegionRow,
    UserRow,
)
from retailops.infrastructure.redaction import redact_text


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
    store_region_resolver: Callable[[str], str | None] | None = None,
    executor: Any = None,
    tracer: Any = None,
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
        approved_proposal = session.scalars(
            select(ProposalRow)
            .where(ProposalRow.run_id == run_id, ProposalRow.status == "APPROVED")
            .order_by(ProposalRow.created_at.desc())
        ).first()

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
                from opentelemetry import trace as _trace

                _run_tracer = tracer or _trace.get_tracer(__name__)
                _span = stack.enter_context(
                    _run_tracer.start_as_current_span(
                        "retailops.run.execute",
                        attributes={"retailops.run_id": run_id},
                    )
                )
                outcome = execute_run(
                    graph,
                    request_text=request_text,
                    actor_id=principal.user_id,
                    role=principal.role,
                    regions=principal.regions,
                    run_id=run_id,
                    trace_id=run_id,
                )
                _span.set_attribute("retailops.outcome", outcome.outcome or "")
                _span.set_attribute("retailops.status", outcome.status)
        except Exception as exc:  # graph construction/execution failure = FAILED run
            outcome = RunOutcome(
                status="FAILED",
                outcome="failed",
                findings=[
                    {
                        "type": "error",
                        "code": "EXECUTION_ERROR",
                        "detail": redact_text(str(exc)),
                    }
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

        # Executor path (M4.2): approved resume delegates to the server-only
        # executor, which owns run/proposal/attempt persistence itself.
        executor_handled = False
        final_status = outcome.status
        final_outcome: str | None = outcome.outcome
        waiting_proposal_id: str | None = None
        if approved_proposal is not None and executor is not None:
            execution = executor.execute_approved(run_id)
            executor_handled = True
            if execution.status == "VERIFIED":
                final_status, final_outcome = "COMPLETED", "transfer_requested"
            elif execution.status == "RECONCILING":
                final_status, final_outcome = "RECONCILING", "reconciling"
            else:
                final_status, final_outcome = "FAILED", execution.outcome or "failed"

        # Approval gate (M4.1): first pass creates a proposal and waits;
        # an approved resume revalidates versions and terminates as approved.
        candidate = next(
            (f for f in outcome.findings if f.get("type") == "proposal_candidate"),
            None,
        )
        policy_decision = next(
            (f for f in outcome.findings if f.get("type") == "policy_decision"),
            None,
        )
        if approved_proposal is not None and not executor_handled:
            approved_payload = approved_proposal.payload
            if (
                candidate is None
                or candidate.get("sku") != approved_payload.get("sku")
                or candidate.get("source_store_id")
                != approved_payload.get("source_store_id")
                or candidate.get("target_store_id")
                != approved_payload.get("target_store_id")
                or candidate.get("suggested_quantity")
                != approved_payload.get("quantity")
                or candidate.get("source_inventory_version")
                != approved_payload.get("source_inventory_version")
                or candidate.get("target_inventory_version")
                != approved_payload.get("target_inventory_version")
            ):
                approved_proposal.status = "SUPERSEDED"
                session.flush()
                final_status, final_outcome = "FAILED", "stale_proposal"
            else:
                final_outcome = "approved"
        elif (
            not executor_handled
            and outcome.status == "COMPLETED"
            and candidate is not None
            and policy_decision is not None
            and policy_decision.get("decision") == "eligible_for_approval"
            and store_region_resolver is not None
        ):
            try:
                record = create_proposal(
                    session,
                    run_id=run_id,
                    proposer=principal,
                    payload=ProposalPayload(
                        schema_version=1,
                        sku=str(candidate["sku"]),
                        source_store_id=str(candidate["source_store_id"]),
                        target_store_id=str(candidate["target_store_id"]),
                        quantity=int(candidate["suggested_quantity"]),
                        source_inventory_version=int(
                            candidate["source_inventory_version"]
                        ),
                        target_inventory_version=int(
                            candidate["target_inventory_version"]
                        ),
                        policy_version=str(policy_decision["rule_version"]),
                    ),
                    store_region_resolver=store_region_resolver,
                    citations=list(policy_decision.get("citation_ids") or []),
                    now=moment,
                )
                waiting_proposal_id = record.proposal_id
                final_status, final_outcome = "WAITING_FOR_APPROVAL", None
            except ApprovalError as exc:
                outcome.findings.append(
                    {"type": "error", "code": exc.code, "detail": exc.detail}
                )
                final_status, final_outcome = "FAILED", "failed"

        updated: Any = None
        if not executor_handled:
            updated = session.execute(
                update(RunRow)
                .where(
                    RunRow.run_id == run_id, RunRow.state_version == expected_version
                )
                .values(
                    status=final_status,
                    outcome=final_outcome,
                    state_version=expected_version + 1,
                    graph_version=outcome.state.get(
                        "graph_version", CURRENT_GRAPH_VERSION
                    ),
                )
            )
        if not executor_handled and updated.rowcount != 1:
            session.rollback()
            return DispatchResult("STALE_LEASE", run_id=run_id, outcome=outcome.outcome)

        scope = record_scope(principal)
        for result in outcome.evidence_records:
            record_evidence(
                session,
                run_id=run_id,
                evidence_id=result["evidence_id"],
                source_type=result["source_type"],
                source_id=result["source_id"],
                locator=result["locator"],
                payload=result["payload"],
                scope=scope,
                observed_at=datetime.fromisoformat(result["observed_at"]),
            )
        for finding in outcome.findings:
            record_evidence(
                session,
                run_id=run_id,
                source_type="agent_finding",
                source_id=str(finding.get("type", "finding")),
                payload=finding,
                scope=scope,
                observed_at=moment,
            )
        # Memory references (never authority): episode + session summary.
        # Skipped while waiting for approval (run is not terminal yet).
        if waiting_proposal_id is None and final_status in {"COMPLETED", "FAILED"}:
            record_episode_in_session(
                session,
                principal.user_id,
                run_id=run_id,
                reference_id=run_id,
                summary=f"Run {final_status}/{final_outcome}",
                now=moment,
            )
            append_session_summary_in_session(
                session,
                principal.user_id,
                f"Run {run_id}: {final_outcome}",
                now=moment,
            )
        if waiting_proposal_id is not None:
            append_event(
                session,
                run_id,
                "APPROVAL_REQUESTED",
                {"proposal_id": waiting_proposal_id},
            )
        elif final_status == "RECONCILING":
            append_event(
                session,
                run_id,
                "RUN_RECONCILING",
                {"status": final_status, "outcome": final_outcome},
            )
        else:
            append_event(
                session,
                run_id,
                "RUN_COMPLETED" if final_status == "COMPLETED" else "RUN_FAILED",
                {"status": final_status, "outcome": final_outcome},
            )
        completed = complete_dispatch(
            session, job_id, worker_id=worker_id, fence=fence, now=moment
        )
        if not completed:
            session.rollback()
            return DispatchResult("STALE_LEASE", run_id=run_id, outcome=outcome.outcome)
        return DispatchResult(
            "COMPLETED"
            if final_status in {"COMPLETED", "WAITING_FOR_APPROVAL"}
            else final_status
            if final_status == "RECONCILING"
            else "FAILED",
            run_id=run_id,
            outcome=final_outcome,
        )
