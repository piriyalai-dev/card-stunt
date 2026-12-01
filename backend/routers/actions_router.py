import asyncpg
from fastapi import APIRouter, Depends

from core.dependencies import get_current_user, get_db_pool
from models.action_schemas import ActionUpdate, ActionOut
from services import actions_service
from routers._common import map_err, ensure_user, require_action_view

router = APIRouter(prefix="/actions", tags=["Actions"])


@router.get("/{action_id}", response_model=ActionOut)
async def get_action(action_id: int, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    await require_action_view(pool, uid, action_id, "VIEW_STUNTS")
    try:
        return await actions_service.get_action(pool, action_id)
    except Exception as e:
        raise map_err(e)


@router.patch("/{action_id}", response_model=ActionOut)
async def update_action(action_id: int, req: ActionUpdate, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    try:
        return await actions_service.update_action(pool, uid, action_id, req.model_dump(exclude_unset=True))
    except Exception as e:
        raise map_err(e)


@router.delete("/{action_id}", response_model=dict)
async def delete_action(action_id: int, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    try:
        await actions_service.delete_action(pool, uid, action_id)
        return {"status": "ok"}
    except Exception as e:
        raise map_err(e)
