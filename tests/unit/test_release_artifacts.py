"""Release artifact completeness (M6.3 RED)."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_release_doc_exists_and_states_blockers() -> None:
    release = ROOT / "docs" / "RELEASE.md"
    assert release.is_file()
    text = release.read_text(encoding="utf-8")
    assert "BLOCKED" in text  # live measurement blocker recorded honestly
    assert "citation_correctness" in text  # known miss recorded, not hidden
    assert "v0.1.0-rc.1" in text


def test_jaeger_demo_documents_collector_endpoint_and_verification() -> None:
    # Issue #40: starting the telemetry profile alone leaves the exporter
    # endpoint empty; the docs must give the exact opt-in endpoint command,
    # a span-verification step, and no-spans troubleshooting.
    release = (ROOT / "docs" / "RELEASE.md").read_text(encoding="utf-8")
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    env_example = (ROOT / ".env.example").read_text(encoding="utf-8")
    assert "OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4318" in release
    assert "OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4318" in readme
    assert "OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4318" in env_example
    assert "16686/api/traces" in release  # span verification via Jaeger API
    assert "no spans" in release.lower()  # troubleshooting section


def test_all_work_units_verified_with_evidence_files() -> None:
    ledger = json.loads(
        (ROOT / "planning" / "work-units.json").read_text(encoding="utf-8")
    )
    assert len(ledger) == 21
    for unit in ledger:
        assert unit["status"] == "VERIFIED", unit["id"]
        assert unit["evidence"], unit["id"]
        for rel in unit["evidence"]:
            assert (ROOT / rel).is_file(), rel


def test_api_image_ships_the_evaluation_reports() -> None:
    # GET /evaluations reads them from the image; without the copy the
    # Evaluations screen is empty in the Compose demo.
    dockerfile = (ROOT / "apps" / "api" / "Dockerfile").read_text(encoding="utf-8")
    assert "COPY evaluations/reports ./evaluations/reports" in dockerfile
