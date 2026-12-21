"""GET /evaluations report loader (M6.1 RED)."""

import json

from retailops.api.evaluations import load_latest_report


def test_load_latest_report_picks_newest_and_extracts_subset(tmp_path) -> None:
    older = tmp_path / "2026-01-01"
    newer = tmp_path / "2026-12-09"
    older.mkdir()
    newer.mkdir()
    (older / "report.json").write_text(json.dumps({"gates": []}), encoding="utf-8")
    payload = {
        "measurement_kind": "fake",
        "gates": [
            {"name": "recovery", "threshold": 1.0, "actual": 1.0, "status": "PASS"}
        ],
        "live": {"status": "BLOCKED", "reason": "no key"},
        "baseline": {"applicable": 16, "passed": 16},
        "load": {"requests": 169, "failures": 0},
        "restore_drill": {"verified": True},
        "fake": {"latency_ms": {"p50": 10, "p95": 100}, "case_count": 60},
    }
    (newer / "report.json").write_text(json.dumps(payload), encoding="utf-8")

    result = load_latest_report(tmp_path)

    assert result is not None
    assert result["report_date"] == "2026-12-09"
    assert result["gates"][0]["name"] == "recovery"
    assert result["live"]["status"] == "BLOCKED"
    assert result["latency_ms"]["p95"] == 100


def test_load_latest_report_none_when_empty(tmp_path) -> None:
    assert load_latest_report(tmp_path) is None


def test_load_latest_report_orders_same_day_reports_by_generation_time(
    tmp_path,
) -> None:
    # Directory suffixes do not follow time: "mixed" sorts after "authority".
    for name, generated_at in (
        ("2026-12-11-authority", "2026-12-11T01:24:51+00:00"),
        ("2026-12-11-mixed", "2026-12-11T00:40:03+00:00"),
    ):
        (tmp_path / name).mkdir()
        (tmp_path / name / "report.json").write_text(
            json.dumps({"generated_at": generated_at, "gates": []}), encoding="utf-8"
        )

    result = load_latest_report(tmp_path)

    assert result is not None
    assert result["report_date"] == "2026-12-11-authority"


def test_load_latest_report_skips_unreadable_reports(tmp_path) -> None:
    for name, content in (
        ("2026-12-09", json.dumps({"generated_at": "2026-12-09T00:00:00+00:00"})),
        ("2026-12-10", "{not json"),
    ):
        (tmp_path / name).mkdir()
        (tmp_path / name / "report.json").write_text(content, encoding="utf-8")

    result = load_latest_report(tmp_path)

    assert result is not None
    assert result["report_date"] == "2026-12-09"
