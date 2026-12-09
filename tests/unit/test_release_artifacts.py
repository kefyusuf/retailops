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
