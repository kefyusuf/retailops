"""Every component reports the released version (issue #70)."""

import json
import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCES = ROOT / "apps"


def _literal(path: str, pattern: str) -> str:
    match = re.search(pattern, (ROOT / path).read_text(encoding="utf-8"))
    assert match, path
    return match.group(1)


def test_all_components_and_release_notes_share_one_version() -> None:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    package = json.loads((SOURCES / "web/package.json").read_text(encoding="utf-8"))
    lock = json.loads((SOURCES / "web/package-lock.json").read_text(encoding="utf-8"))
    fastapi_version = r'FastAPI\([^)]*version="([^"]+)"'

    versions = {
        "pyproject": project["project"]["version"],
        "api": _literal("apps/api/src/retailops/api/app.py", fastapi_version),
        "mock_erp": _literal("apps/mock_erp/src/mock_erp/app.py", fastapi_version),
        "telemetry": _literal(
            "apps/api/src/retailops/infrastructure/telemetry.py",
            r'"service\.version": "([^"]+)"',
        ),
        "web": package["version"],
        "web_lock": lock["version"],
        "web_lock_root": lock["packages"][""]["version"],
        "release_notes": _literal("docs/RELEASE.md", r"# Release v(\S+)"),
        "readme": _literal("README.md", r"\*\*Status:\*\* \*\*v([^*]+)\*\*"),
    }

    assert len(set(versions.values())) == 1, versions
