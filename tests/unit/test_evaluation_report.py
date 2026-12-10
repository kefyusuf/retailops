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


def test_live_provider_config_ollama_is_keyless_eligible() -> None:
    from retailops.config import Settings
    from retailops.evaluations.report import live_provider_config

    eligible, model_id, _reason, cost_zero = live_provider_config(
        Settings(environment="test", llm_provider="ollama")
    )
    assert eligible is True
    assert model_id == "qwen3:8b"
    assert cost_zero is True

    eligible_openai, _m, _r, cost_zero_openai = live_provider_config(
        Settings(environment="test", llm_provider="openai")
    )
    assert eligible_openai is False  # key required
    assert cost_zero_openai is False

    eligible_fake, _m2, _r2, _c2 = live_provider_config(
        Settings(environment="test", llm_provider="fake")
    )
    assert eligible_fake is False


def test_bounded_live_cases_prioritize_planner_cases() -> None:
    from pathlib import Path

    from retailops.evaluations.binder import load_cases
    from retailops.evaluations.report import bounded_live_cases

    root = Path(__file__).resolve().parents[2]
    cases = load_cases(root / "evaluations" / "cases.jsonl")
    subset = bounded_live_cases(cases, 8)
    ids = [c.id for c in subset]
    assert len(ids) == 8
    # Planner-driven cases must survive the cap (bounded local evidence).
    assert "NORMAL-20" in ids
    assert any(i.startswith("AMBIGUOUS-") for i in ids)


def test_combined_report_carries_live_usage_and_commit(tmp_path) -> None:
    combined = build_combined_report(
        fake_metrics={"critical_rules": _metric("critical_rules", 20, 20)},
        fake_case_count=60,
        baseline_summary={"applicable": 16, "passed": 16},
        live_status="MEASURED",
        live_reason="ollama qwen3:8b",
        live_usage={
            "input_tokens": 1200,
            "output_tokens": 300,
            "estimated_tokens": 0,
            "generation_calls": 9,
        },
        live_case_ids=["NORMAL-01"],
        live_cases=[{"id": "NORMAL-01", "passed": True, "input_tokens": 10}],
        evaluated_commit="abc123",
    )
    paths = write_report_files(combined, tmp_path)
    markdown = paths["md"].read_text(encoding="utf-8")
    payload = paths["json"].read_text(encoding="utf-8")
    assert combined["live"]["usage"]["input_tokens"] == 1200
    assert combined["live"]["case_ids"] == ["NORMAL-01"]
    assert combined["live"]["cases"][0]["id"] == "NORMAL-01"
    assert "NORMAL-01: passed=True" in markdown
    assert combined["evaluated_commit"] == "abc123"
    assert "1200" in markdown and "abc123" in markdown
    assert '{"input_tokens": 1200' in payload or '"input_tokens": 1200' in payload
