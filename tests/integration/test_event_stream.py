"""The run event stream ends, resumes and re-checks access (issue #66)."""

import pytest
import test_durable_dispatch as dispatch
from fastapi.testclient import TestClient
from retailops.api import runs
from retailops.api.app import create_app
from retailops.application.dispatch import append_event
from retailops.infrastructure.app_models import RunRow, UserRow

pytestmark = pytest.mark.integration
db = dispatch.db


class StillPolling(Exception):
    """The stream kept polling although it should have ended."""


def _client(db, **options) -> TestClient:
    return TestClient(
        create_app(
            dispatch._settings(), session_factory=db, publish_dispatch=False, **options
        )
    )


def _run(db, status: str) -> str:
    with db() as session:
        run_id = dispatch._make_run(session)
        append_event(session, run_id, "RUN_STARTED", {"status": "RUNNING"})
        append_event(session, run_id, "APPROVAL_REQUESTED", {"proposal_id": "p"})
        session.get(RunRow, run_id).status = status
        session.commit()
    return run_id


def _on_poll(monkeypatch, action=None, *, limit: int = 3) -> None:
    """Replace the wait between polls, so an endless stream fails the test."""
    calls = []

    def sleep(_seconds: float) -> None:
        calls.append(1)
        if len(calls) > limit:
            raise StillPolling
        if action is not None and len(calls) == 1:
            action()

    monkeypatch.setattr(runs.time, "sleep", sleep)


@pytest.mark.parametrize("status", ["COMPLETED", "FAILED", "REJECTED", "CANCELLED"])
def test_stream_of_a_finished_run_replays_and_ends(db, monkeypatch, status) -> None:
    run_id = _run(db, status)
    client = _client(db)
    _on_poll(monkeypatch)
    body = client.get(
        f"/runs/{run_id}/events", headers=dispatch._login(client, "analyst-ist")
    ).text
    assert "id: 1\n" in body and "id: 2\n" in body
    # Tells the client not to reconnect. It has no id: it is not a run event.
    assert body.endswith(f'\n\nevent: STREAM_END\ndata: {{"status": "{status}"}}\n\n')


def test_open_stream_ends_when_the_run_is_rejected(db, monkeypatch) -> None:
    run_id = _run(db, "WAITING_FOR_APPROVAL")
    client = _client(db)

    def reject() -> None:
        with db() as session:
            session.get(RunRow, run_id).status = "REJECTED"
            session.commit()

    _on_poll(monkeypatch, reject)
    body = client.get(
        f"/runs/{run_id}/events", headers=dispatch._login(client, "analyst-ist")
    ).text
    assert '"status": "REJECTED"' in body


def test_last_event_id_resumes_after_that_event(db) -> None:
    run_id = _run(db, "COMPLETED")
    client = _client(db)
    headers = dispatch._login(client, "analyst-ist")

    def read(query: str, last_event_id: str) -> str:
        return client.get(
            f"/runs/{run_id}/events{query}",
            headers={**headers, "Last-Event-ID": last_event_id},
        ).text

    assert "id: 1\n" not in read("", "1")
    assert "id: 2\n" in read("", "1")
    # A browser reconnects to the same URL, so the header is the newer position.
    assert "id: 1\n" not in read("?cursor=0", "1")
    invalid = client.get(
        f"/runs/{run_id}/events", headers={**headers, "Last-Event-ID": "abc"}
    )
    assert invalid.status_code == 422


def test_stream_stops_when_the_caller_loses_access(db, monkeypatch) -> None:
    run_id = _run(db, "WAITING_FOR_APPROVAL")
    client = _client(db)
    headers = dispatch._login(client, "analyst-ist")
    client.app.state.sse_access_check_seconds = 0

    def deactivate_and_add_event() -> None:
        with db() as session:
            session.get(UserRow, "analyst-ist").active = False
            append_event(session, run_id, "RUN_COMPLETED", {"status": "COMPLETED"})
            session.commit()

    _on_poll(monkeypatch, deactivate_and_add_event)
    body = client.get(f"/runs/{run_id}/events", headers=headers).text
    assert "APPROVAL_REQUESTED" in body
    assert "RUN_COMPLETED" not in body and "STREAM_END" not in body


def test_waiting_stream_holds_no_database_connection(db, monkeypatch) -> None:
    run_id = _run(db, "WAITING_FOR_APPROVAL")
    client = _client(db)
    headers = dispatch._login(client, "analyst-ist")
    pool = db.kw["bind"].pool
    held = []

    def measure_and_finish() -> None:
        held.append(pool.checkedout())
        with db() as session:
            session.get(RunRow, run_id).status = "CANCELLED"
            session.commit()

    _on_poll(monkeypatch, measure_and_finish)
    client.get(f"/runs/{run_id}/events", headers=headers)
    assert held == [0]
