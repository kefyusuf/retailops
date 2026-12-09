"""Threat-to-test mapping completeness (M4.3 RED, T01-T12)."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_threat_map_covers_all_threats_and_files_exist() -> None:
    text = (ROOT / "docs/security/THREAT-TEST-MAP.md").read_text(encoding="utf-8")
    for number in range(1, 13):
        assert f"T{number:02d}" in text, f"missing T{number:02d}"
    for token in text.split():
        if token.startswith("tests/") and token.endswith(".py"):
            assert (ROOT / token).exists(), token
