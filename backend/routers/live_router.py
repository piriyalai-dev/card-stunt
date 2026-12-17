import asyncpg
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field, StrictBool
from typing import Optional

from core.dependencies import get_current_user, get_db_pool
from services import live_service
from routers._common import map_err, ensure_user

router = APIRouter(prefix="/events", tags=["Live"])


class AdvanceRequest(BaseModel):
    action: str = Field(..., pattern="^(next|prev|goto)$")
    stunt_id: Optional[int] = None


class ViewerLockRequest(BaseModel):
    locked: StrictBool


class LiveControlResponse(BaseModel):
    event_id: int
    slug: str
    current_stunt_id: int | None
    current_index: int | None
    total: int
    published_version: int
    is_active: bool
    viewer_locked: bool
    live_seq: int
    stunt_ids: list[int]


@router.get("/{event_id}/live", response_model=LiveControlResponse)
async def get_live(event_id: int, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    try:
        return await live_service.get_live_state_for_control(pool, uid, event_id)
    except Exception as e:
        raise map_err(e)


@router.post("/{event_id}/live/advance", response_model=LiveControlResponse)
async def advance(event_id: int, req: AdvanceRequest, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    try:
        return await live_service.advance(pool, uid, event_id, req.action, req.stunt_id)
    except Exception as e:
        raise map_err(e)


@router.put("/{event_id}/live/viewer-lock", response_model=LiveControlResponse)
async def set_viewer_lock(
    event_id: int, req: ViewerLockRequest,
    user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool),
):
    uid = ensure_user(user_ctx)
    try:
        return await live_service.set_viewer_lock(pool, uid, event_id, req.locked)
    except Exception as e:
        raise map_err(e)
