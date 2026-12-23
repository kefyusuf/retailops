"""Store names for display, limited to the regions of the caller.

Names are ERP text. They go to the UI only and never into agent state.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel

from retailops.api.dependencies import get_principal
from retailops.api.problems import ApiProblem
from retailops.application.principal import Principal

router = APIRouter(tags=["stores"])


class StoreResponse(BaseModel):
    store_id: str
    name: str


@router.get("/stores", response_model=list[StoreResponse])
def list_stores(
    request: Request, principal: Annotated[Principal, Depends(get_principal)]
) -> list[StoreResponse]:
    try:
        stores = request.app.state.store_directory()
    except RuntimeError as exc:
        raise ApiProblem(
            503,
            "UPSTREAM_UNAVAILABLE",
            "Upstream Unavailable",
            "store names are unavailable",
        ) from exc
    return [
        StoreResponse(store_id=str(s["store_id"]), name=str(s["name"]))
        for s in stores
        if principal.allows_region(str(s["region"]))
    ]
