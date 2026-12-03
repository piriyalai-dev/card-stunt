import asyncpg
from fastapi import APIRouter, Depends

from core.dependencies import get_current_user, get_db_pool
from models.stand.catalog_schemas import PropCreate, PropDelete, PropOut, PropUpdate
from routers.stand._common import ensure_user, stand_map_err
from services.stand import props_service

router = APIRouter(tags=["Stand Props"])


@router.get("/projects/{project_id}/props", response_model=list[PropOut])
async def list_props(
    project_id: int,
    user_ctx: dict = Depends(get_current_user),
    pool: asyncpg.Pool = Depends(get_db_pool),
):
    uid = ensure_user(user_ctx)
    try:
        return await props_service.list_props(pool, uid, project_id)
    except Exception as error:
        raise stand_map_err(error)


@router.post(
    "/projects/{project_id}/props", response_model=PropOut, status_code=201
)
async def create_prop(
    project_id: int,
    req: PropCreate,
    user_ctx: dict = Depends(get_current_user),
    pool: asyncpg.Pool = Depends(get_db_pool),
):
    uid = ensure_user(user_ctx)
    try:
        return await props_service.create_prop(
            pool, uid, project_id, req.model_dump()
        )
    except Exception as error:
        raise stand_map_err(error)


@router.patch("/props/{prop_id}", response_model=PropOut)
async def update_prop(
    prop_id: int,
    req: PropUpdate,
    user_ctx: dict = Depends(get_current_user),
    pool: asyncpg.Pool = Depends(get_db_pool),
):
    uid = ensure_user(user_ctx)
    try:
        return await props_service.update_prop(
            pool, uid, prop_id, req.model_dump(exclude_unset=True)
        )
    except Exception as error:
        raise stand_map_err(error)


@router.delete("/props/{prop_id}", response_model=dict)
async def delete_prop(
    prop_id: int,
    req: PropDelete = PropDelete(),
    user_ctx: dict = Depends(get_current_user),
    pool: asyncpg.Pool = Depends(get_db_pool),
):
    uid = ensure_user(user_ctx)
    try:
        await props_service.delete_prop(
            pool, uid, prop_id, req.replacement_prop_id
        )
        return {"status": "ok"}
    except Exception as error:
        raise stand_map_err(error)
