"""Mock ERP HTTP reads used by application adapters (store scope resolution)."""

from collections.abc import Callable

import httpx


def make_store_region_resolver(base_url: str) -> Callable[[str], str | None]:
    """Resolve store_id → region via the mock ERP; None means unknown store.

    Transport/upstream failures raise RuntimeError so callers can surface 503
    rather than guessing scope.
    """

    def resolve(store_id: str) -> str | None:
        try:
            response = httpx.get(
                f"{base_url.rstrip('/')}/erp/stores/{store_id}", timeout=5.0
            )
        except httpx.HTTPError as exc:
            raise RuntimeError("mock ERP unreachable") from exc
        if response.status_code == 404:
            return None
        if response.status_code != 200:
            raise RuntimeError(f"mock ERP returned {response.status_code}")
        region = response.json().get("region")
        return str(region) if isinstance(region, str) else None

    return resolve
