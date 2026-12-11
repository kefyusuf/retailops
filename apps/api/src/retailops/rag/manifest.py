"""Synthetic document corpus manifest loader (fixtures/documents/manifest.json)."""

import json
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class ManifestEntry:
    path: str
    document_id: str
    policy_key: str
    revision: int
    title: str
    language: str
    regions: tuple[str, ...]
    roles: tuple[str, ...]
    activate: bool = True
    canonical_for: tuple[str, ...] = ()


def load_manifest(path: Path) -> list[ManifestEntry]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, list):
        raise ValueError("manifest must be a JSON array")
    entries: list[ManifestEntry] = []
    seen: set[str] = set()
    for item in raw:
        if not isinstance(item, dict):
            raise ValueError("manifest entries must be objects")
        entry = ManifestEntry(
            path=str(item["path"]),
            document_id=str(item["document_id"]),
            policy_key=str(item["policy_key"]),
            revision=int(item["revision"]),
            title=str(item["title"]),
            language=str(item["language"]),
            regions=tuple(str(r) for r in item["regions"]),
            roles=tuple(str(r) for r in item["roles"]),
            activate=bool(item.get("activate", True)),
            canonical_for=tuple(str(t) for t in item.get("canonical_for", [])),
        )
        if entry.document_id in seen:
            raise ValueError(f"duplicate document_id in manifest: {entry.document_id}")
        seen.add(entry.document_id)
        entries.append(entry)
    return entries
