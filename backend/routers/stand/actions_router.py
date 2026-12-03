import asyncpg
from fastapi import APIRouter, Depends

from core.dependencies import get_current_user, get_db_pool
from models.stand.catalog_schemas import (
    ActionCreate,
    ActionOut,
    ActionUpdate,
)
from routers.stand._common import ensure_user, stand_map_err
from services.stand import actions_service

router = APIRouter(tags=["Stand Actions"])


@router.get("/projects/{project_id}/actions", response_model=list[ActionOut])
async def list_actions(
    project_id: int,
    user_ctx: dict = Depends(get_current_user),
    pool: asyncpg.Pool = Depends(get_db_pool),
):
    uid = ensure_user(user_ctx)
    try:
        return await actions_service.list_actions(pool, uid, project_id)
    except Exception as error:
        raise stand_map_err(error)


@router.post(
    "/projects/{project_id}/actions", response_model=ActionOut, status_code=201
)
async def create_action(
    project_id: int,
    req: ActionCreate,
    user_ctx: dict = Depends(get_current_user),
    pool: asyncpg.Pool = Depends(get_db_pool),
):
    uid = ensure_user(user_ctx)
    try:
        return await actions_service.create_action(
            pool, uid, project_id, req.model_dump()
        )
    except Exception as error:
        raise stand_map_err(error)


@router.patch("/actions/{action_id}", response_model=ActionOut)
async def update_action(
    action_id: int,
    req: ActionUpdate,
    user_ctx: dict = Depends(get_current_user),
    pool: asyncpg.Pool = Depends(get_db_pool),
):
    uid = ensure_user(user_ctx)
    try:
        return await actions_service.update_action(
            pool, uid, action_id, req.model_dump(exclude_unset=True)
        )
    except Exception as error:
        raise stand_map_err(error)


@router.delete("/actions/{action_id}", response_model=dict)
async def delete_action(
    action_id: int,
    user_ctx: dict = Depends(get_current_user),
    pool: asyncpg.Pool = Depends(get_db_pool),
):
    uid = ensure_user(user_ctx)
    try:
        await actions_service.delete_action(pool, uid, action_id)
        return {"status": "ok"}
    except Exception as error:
        raise stand_map_err(error)
