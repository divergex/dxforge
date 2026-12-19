from typing import Annotated, Any

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query

from dxforge.api.schemas import MeshServiceOut
from dxforge.auth.dependencies import get_current_tenant
from dxforge.config import settings

router = APIRouter(prefix="/mesh", tags=["mesh"], dependencies=[Depends(get_current_tenant)])


@router.get("/discover", response_model=list[MeshServiceOut])
def discover(tag: Annotated[list[str] | None, Query()] = None) -> list[dict[str, Any]]:
    if not settings.mesh_url:
        raise HTTPException(status_code=503, detail="no mesh is configured (FORGE_MESH_URL)")
    try:
        answer = httpx.get(
            f"{settings.mesh_url.rstrip('/')}/discover",
            params=[("tag", value) for value in tag or []],
            timeout=5,
        )
        _ = answer.raise_for_status()
        return answer.json()
    except httpx.HTTPError as error:
        raise HTTPException(status_code=503, detail=f"the mesh is unavailable: {error}") from error
