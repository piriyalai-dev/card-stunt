import asyncpg
from fastapi import APIRouter, Depends

from core.dependencies import get_current_user, get_db_pool
from models.stand.layout_schemas import (
    BlockedSeatsUpdate,
    LayoutCreate,
    LayoutOut,
    LayoutResize,
    LayoutUpdate,
    ZoneCreate,
    ZoneOut,
    ZoneUpdate,
)
from routers.stand._common import ensure_user, stand_map_err
from services.stand import layouts_service

router = APIRouter(tags=["Stand Layouts"])


@router.get("/projects/{project_id}/layouts", response_model=list[LayoutOut])
async def list_layouts(
    project_id: int,
    user_ctx: dict = Depends(get_current_user),
    pool: asyncpg.Pool = Depends(get_db_pool),
):
    uid = ensure_user(user_ctx)
    try:
        return await layouts_service.list_layouts(pool, uid, project_id)
    except Exception as error:
        raise stand_map_err(error)


@router.post(
    "/projects/{project_id}/layouts", response_model=LayoutOut, status_code=201
)
async def create_layout(
    project_id: int,
    req: LayoutCreate,
    user_ctx: dict = Depends(get_current_user),
    pool: asyncpg.Pool = Depends(get_db_pool),
):
    uid = ensure_user(user_ctx)
    try:
        return await layouts_service.create_layout(
            pool, uid, project_id, req.model_dump(exclude_unset=True)
        )
    except Exception as error:
        raise stand_map_err(error)


@router.get("/layouts/{layout_id}", response_model=LayoutOut)
async def get_layout(
    layout_id: int,
    user_ctx: dict = Depends(get_current_user),
    pool: asyncpg.Pool = Depends(get_db_pool),
):
    uid = ensure_user(user_ctx)
    try:
        return await layouts_service.get_layout(pool, uid, layout_id)
    except Exception as error:
        raise stand_map_err(error)


@router.patch("/layouts/{layout_id}", response_model=LayoutOut)
async def update_layout(
    layout_id: int,
    req: LayoutUpdate,
    user_ctx: dict = Depends(get_current_user),
    pool: asyncpg.Pool = Depends(get_db_pool),
):
    uid = ensure_user(user_ctx)
    try:
        return await layouts_service.update_layout(
            pool, uid, layout_id, req.model_dump(exclude_unset=True)
        )
    except Exception as error:
        raise stand_map_err(error)


@router.post("/layouts/{layout_id}/resize", response_model=LayoutOut)
async def resize_layout(
    layout_id: int,
    req: LayoutResize,
    user_ctx: dict = Depends(get_current_user),
    pool: asyncpg.Pool = Depends(get_db_pool),
):
    uid = ensure_user(user_ctx)
    try:
        return await layouts_service.resize_layout(
            pool, uid, layout_id, req.rows, req.cols
        )
    except Exception as error:
        raise stand_map_err(error)


@router.patch("/layouts/{layout_id}/blocked-seats", response_model=LayoutOut)
async def set_blocked_seats(
    layout_id: int,
    req: BlockedSeatsUpdate,
    user_ctx: dict = Depends(get_current_user),
    pool: asyncpg.Pool = Depends(get_db_pool),
):
    uid = ensure_user(user_ctx)
    try:
        return await layouts_service.set_blocked_seats(
            pool, uid, layout_id, [seat.model_dump() for seat in req.seats]
        )
    except Exception as error:
        raise stand_map_err(error)


@router.delete("/layouts/{layout_id}", response_model=dict)
async def delete_layout(
    layout_id: int,
    user_ctx: dict = Depends(get_current_user),
    pool: asyncpg.Pool = Depends(get_db_pool),
):
    uid = ensure_user(user_ctx)
    try:
        await layouts_service.delete_layout(pool, uid, layout_id)
        return {"status": "ok"}
    except Exception as error:
        raise stand_map_err(error)


@router.get("/layouts/{layout_id}/zones", response_model=list[ZoneOut])
async def list_zones(
    layout_id: int,
    user_ctx: dict = Depends(get_current_user),
    pool: asyncpg.Pool = Depends(get_db_pool),
):
    uid = ensure_user(user_ctx)
    try:
        return await layouts_service.list_zones(pool, uid, layout_id)
    except Exception as error:
        raise stand_map_err(error)


@router.post(
    "/layouts/{layout_id}/zones", response_model=ZoneOut, status_code=201
)
async def create_zone(
    layout_id: int,
    req: ZoneCreate,
    user_ctx: dict = Depends(get_current_user),
    pool: asyncpg.Pool = Depends(get_db_pool),
):
    uid = ensure_user(user_ctx)
    try:
        return await layouts_service.create_zone(
            pool,
            uid,
            layout_id,
            req.model_dump(exclude_unset=True),
        )
    except Exception as error:
        raise stand_map_err(error)


@router.patch("/zones/{zone_id}", response_model=ZoneOut)
async def update_zone(
    zone_id: int,
    req: ZoneUpdate,
    user_ctx: dict = Depends(get_current_user),
    pool: asyncpg.Pool = Depends(get_db_pool),
):
    uid = ensure_user(user_ctx)
    try:
        return await layouts_service.update_zone(
            pool, uid, zone_id, req.model_dump(exclude_unset=True)
        )
    except Exception as error:
        raise stand_map_err(error)


@router.delete("/zones/{zone_id}", response_model=dict)
async def delete_zone(
    zone_id: int,
    user_ctx: dict = Depends(get_current_user),
    pool: asyncpg.Pool = Depends(get_db_pool),
):
    uid = ensure_user(user_ctx)
    try:
        await layouts_service.delete_zone(pool, uid, zone_id)
        return {"status": "ok"}
    except Exception as error:
        raise stand_map_err(error)
