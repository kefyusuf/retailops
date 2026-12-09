#!/usr/bin/env python3
"""Static planning-package checks; does not verify runtime or model behavior."""

import json
import re
from collections import Counter
from pathlib import Path

root = Path(__file__).resolve().parents[1]
ledger = json.loads((root / "planning/work-units.json").read_text())
assert len(ledger) == 21 and len({u["id"] for u in ledger}) == 21
for i, unit in enumerate(ledger):
    assert unit["depends_on"] == (ledger[i - 1]["id"] if i else None)
    if unit["status"] == "VERIFIED":
        # VERIFIED only with owner acceptance recorded and evidence files present.
        assert unit["owner_acceptance"]
        assert unit["evidence"] and all((root / p).is_file() for p in unit["evidence"])
    else:
        assert (
            unit["status"] == "NOT_STARTED"
            and not unit["evidence"]
            and unit["owner_acceptance"] is None
        )
    assert (root / f"docs/roadmap/{unit['id']}.md").is_file()
assert len(list((root / "docs/adr").glob("ADR-*.md"))) == 9
cases = [
    json.loads(line)
    for line in (root / "evaluations/cases.jsonl").read_text().splitlines()
]
assert len(cases) == len({c["id"] for c in cases}) == 60
assert Counter(c["category"] for c in cases) == dict(
    normal=20, rag=15, security=10, recovery=10, ambiguous=5
)
assert Counter(c["split"] for c in cases) == dict(development=20, holdout=40)
assert all(c["status"] == "DESIGNED_NOT_EXECUTED" for c in cases)


def repo_files(pattern: str) -> list[Path]:
    # Generated tool directories (.venv, .git, caches) are not planning-package files.
    excluded = {
        ".venv",
        ".git",
        "node_modules",
        "__pycache__",
        ".mypy_cache",
        ".ruff_cache",
        ".pytest_cache",
    }
    return [f for f in root.rglob(pattern) if excluded.isdisjoint(f.parts)]


for f in repo_files("*.json"):
    json.loads(f.read_text(encoding="utf-8"))
for f in repo_files("*.md"):
    for link in re.findall(r"\[[^\]]+\]\(([^)]+)\)", f.read_text(encoding="utf-8")):
        if "://" not in link and not link.startswith("#"):
            assert (f.parent / link.split("#")[0]).exists(), (str(f), link)
rows = json.loads((root / "fixtures/retail/sales.json").read_text())
assert len(rows) == 112
assert len({(x["store_id"], x["sku"], x["business_date"]) for x in rows}) == 112
current = [
    x
    for x in rows
    if x["store_id"] == "IST-001"
    and x["sku"] == "SKU-1042"
    and x["business_date"] >= "2026-11-30"
]
assert sum(x["units"] for x in current) == 28
assert sum(x["net_sales_minor"] for x in current) == 280000
assert (7 * 4 - 2) == min(100 - 28, 7 * 4 - 2, 50) == 26
print(
    "PASS: static plan integrity; 21 work units, 9 ADRs, 60 case designs, JSON/link integrity and golden fixture checks. Runtime NOT IMPLEMENTED; evaluation NOT EXECUTED."
)
