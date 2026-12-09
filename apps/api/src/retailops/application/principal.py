"""Authenticated principal, always derived server-side from the database row.

Model-supplied roles/scopes are never trusted (AGENTS.md): the token proves
identity and expiry only; role and regions are reloaded per request.
"""

from dataclasses import dataclass
from typing import Literal

Role = Literal["analyst", "manager", "admin", "auditor"]


@dataclass(frozen=True, slots=True)
class Principal:
    user_id: str
    role: Role
    regions: frozenset[str]

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"

    def allows_region(self, region: str) -> bool:
        return self.is_admin or region in self.regions
