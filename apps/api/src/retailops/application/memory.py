"""Actor-scoped session/episodic memory lifecycle (MEMORY-SPECIFICATION).

Memory is reference data only — never authority, never a source of current
stock/policy truth. Retention defaults (demo, not compliance): sessions 30 days
of inactivity, episodic references 90 days. Purge is explicit and tested.
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session, sessionmaker

from retailops.infrastructure.app_models import EpisodicRefRow, SessionRow

SESSION_RETENTION_DAYS = 30
EPISODIC_RETENTION_DAYS = 90
_MAX_SUMMARY_CHARS = 2000


@dataclass(frozen=True, slots=True)
class EpisodeRecord:
    episodic_id: str
    owner_id: str
    run_id: str | None
    reference_id: str
    summary: str
    created_at: datetime
    expires_at: datetime


def record_episode_in_session(
    session: Session,
    owner_id: str,
    *,
    run_id: str | None,
    reference_id: str,
    summary: str,
    now: datetime,
    ttl_days: int = EPISODIC_RETENTION_DAYS,
    kind: str = "run_outcome",
) -> EpisodicRefRow:
    row = EpisodicRefRow(
        episodic_id=f"ep_{uuid.uuid4().hex}",
        owner_id=owner_id,
        run_id=run_id,
        kind=kind,
        reference_id=reference_id,
        summary=summary[:_MAX_SUMMARY_CHARS],
        created_at=now,
        expires_at=now + timedelta(days=ttl_days),
    )
    session.add(row)
    session.flush()
    return row


def append_session_summary_in_session(
    session: Session, owner_id: str, summary: str, *, now: datetime
) -> SessionRow:
    session_id = f"session-{owner_id}"
    row = session.get(SessionRow, session_id)
    if row is None:
        row = SessionRow(
            session_id=session_id,
            owner_id=owner_id,
            summary=summary[:_MAX_SUMMARY_CHARS],
            created_at=now,
            last_accessed_at=now,
        )
        session.add(row)
    else:
        combined = f"{row.summary} | {summary}" if row.summary else summary
        row.summary = combined[-_MAX_SUMMARY_CHARS:]
        row.last_accessed_at = now
    session.flush()
    return row


class MemoryService:
    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._factory = session_factory

    def record_episode(
        self,
        owner_id: str,
        *,
        run_id: str | None,
        reference_id: str,
        summary: str,
        now: datetime | None = None,
        ttl_days: int = EPISODIC_RETENTION_DAYS,
    ) -> EpisodeRecord:
        moment = now or datetime.now(UTC)
        with self._factory() as session:
            row = record_episode_in_session(
                session,
                owner_id,
                run_id=run_id,
                reference_id=reference_id,
                summary=summary,
                now=moment,
                ttl_days=ttl_days,
            )
            session.commit()
            return EpisodeRecord(
                row.episodic_id,
                row.owner_id,
                row.run_id,
                row.reference_id,
                row.summary,
                row.created_at,
                row.expires_at,
            )

    def list_episodes(
        self, owner_id: str, *, now: datetime | None = None
    ) -> list[EpisodeRecord]:
        moment = now or datetime.now(UTC)
        with self._factory() as session:
            rows = session.scalars(
                select(EpisodicRefRow)
                .where(
                    EpisodicRefRow.owner_id == owner_id,
                    EpisodicRefRow.expires_at > moment,
                )
                .order_by(EpisodicRefRow.created_at, EpisodicRefRow.episodic_id)
            ).all()
            return [
                EpisodeRecord(
                    r.episodic_id,
                    r.owner_id,
                    r.run_id,
                    r.reference_id,
                    r.summary,
                    r.created_at,
                    r.expires_at,
                )
                for r in rows
            ]

    def append_session_summary(
        self, owner_id: str, summary: str, *, now: datetime | None = None
    ) -> None:
        moment = now or datetime.now(UTC)
        with self._factory() as session:
            append_session_summary_in_session(session, owner_id, summary, now=moment)
            session.commit()

    def recall_session_summary(self, owner_id: str) -> str | None:
        with self._factory() as session:
            row = session.get(SessionRow, f"session-{owner_id}")
            if row is None or not row.summary:
                return None
            return row.summary

    def purge_expired(self, *, now: datetime | None = None) -> dict[str, int]:
        """Delete expired episodes and inactive sessions; returns counts."""
        moment = now or datetime.now(UTC)
        session_cutoff = moment - timedelta(days=SESSION_RETENTION_DAYS)
        with self._factory() as session:
            episodes_result: Any = session.execute(
                delete(EpisodicRefRow).where(EpisodicRefRow.expires_at <= moment)
            )
            episodes = int(episodes_result.rowcount or 0)
            sessions_result: Any = session.execute(
                delete(SessionRow).where(SessionRow.last_accessed_at < session_cutoff)
            )
            sessions = int(sessions_result.rowcount or 0)
            session.commit()
        return {"episodes": episodes, "sessions": sessions}
