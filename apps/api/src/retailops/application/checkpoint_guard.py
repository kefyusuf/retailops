"""Graph-version compatibility for durable checkpoints (M3.3).

A checkpoint written by an incompatible graph version must never be resumed
silently: the run fails closed instead (MEMORY-SPECIFICATION recovery rule).
"""

from typing import Any

CURRENT_GRAPH_VERSION = "graph-v1"


def assert_checkpoint_compatible(values: Any, expected_version: str) -> None:
    actual = values.get("graph_version") if isinstance(values, dict) else None
    if actual != expected_version:
        raise ValueError(
            f"incompatible graph version: checkpoint={actual!r} expected={expected_version!r}"
        )
