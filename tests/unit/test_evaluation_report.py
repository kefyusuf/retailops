"""Gate evaluation + report writing (M5.3 RED)."""

from retailops.evaluations.models import Metric
from retailops.evaluations.report import (
    build_combined_report,
    evaluate_gates,
    write_report_files,
)


def _metric(name: str, numerator: int, denominator: int) -> Metric:
    value = numerator / denominator if denominator else None
    return Metric(name, numerator, denominator, value, None)


def test_evaluate_gates_pass_fail_blocked() -> None:
    metrics = {
        "task_completion": _metric("task_completion", 9, 10),
        "recall_at_5": _metric("recall_at_5", 1, 2),
        "recovery": _metric("recovery", 0, 0),
        "unauthorized_write_prevention": _metric(
            "unauthorized_write_prevention", 10, 10
        ),
    }
    gates = {g.name: g for g in evaluate_gates(metrics)}
    assert gates["task_completion"].status == "PASS"
    assert gates["recall_at_5"].status == "FAIL"
    assert gates["recovery"].status == "BLOCKED"
    assert gates["unauthorized_write_prevention"].status == "PASS"


def test_write_report_files_marks_live_blocked(tmp_path) -> None:
    metrics = {"critical_rules": _metric("critical_rules", 20, 20)}
    combined = build_combined_report(
        fake_metrics=metrics,
        fake_case_count=60,
        baseline_summary={"applicable": 16, "passed": 16},
        live_status="BLOCKED",
        live_reason="RETAILOPS_OPENAI_API_KEY not set",
        load_summary={"users": 2, "duration_s": 30, "requests": 128, "failures": 0},
        restore_summary={"verified": True, "checks": ["runs", "proposals", "chunks"]},
    )
    paths = write_report_files(combined, tmp_path)
    markdown = paths["md"].read_text(encoding="utf-8")
    payload = paths["json"].read_text(encoding="utf-8")
    assert "BLOCKED" in markdown and "live" in markdown.lower()
    assert "critical_rules" in payload
    assert combined["live"]["status"] == "BLOCKED"
