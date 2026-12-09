"""Evaluations endpoint: serve the latest measured report (M6.1).

Returns a subset of the M5.3 combined report (gates, live status, baseline,
load, restore drill, latency). No report on disk → 404 problem. The report
is data produced by the harness — this endpoint never computes metrics.
"""

import json
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request

from retailops.api.dependencies import get_principal
from retailops.api.problems import ApiProblem
from retailops.application.principal import Principal

router = APIRouter(tags=["evaluations"])


def load_latest_report(report_dir: Path) -> dict[str, Any] | None:
    candidates = sorted(report_dir.glob("*/report.json"), key=lambda p: p.parent.name)
    if not candidates:
        return None
    latest = candidates[-1]
    try:
        raw = json.loads(latest.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(raw, dict):
        return None
    fake = raw.get("fake") if isinstance(raw.get("fake"), dict) else {}
    return {
        "report_date": latest.parent.name,
        "measurement_kind": raw.get("measurement_kind"),
        "gates": raw.get("gates", []),
        "live": raw.get("live", {}),
        "baseline": raw.get("baseline", {}),
        "load": raw.get("load"),
        "restore_drill": raw.get("restore_drill"),
        "latency_ms": fake.get("latency_ms", {}) if isinstance(fake, dict) else {},
        "case_count": fake.get("case_count") if isinstance(fake, dict) else None,
    }


@router.get("/evaluations")
def get_evaluations(
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> dict[str, Any]:
    del principal  # any authenticated principal may read the measured report
    report_dir = Path(request.app.state.settings.evaluations_report_dir)
    report = load_latest_report(report_dir)
    if report is None:
        raise ApiProblem(
            404, "NOT_FOUND", "Not Found", "no evaluation report available"
        )
    return report
