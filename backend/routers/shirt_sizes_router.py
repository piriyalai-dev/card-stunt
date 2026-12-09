"""👕 ไซส์เสื้อ — catalog ชุดไซส์/ไซส์ + ไซส์รายคนราย event + สรุป"""
from fastapi import APIRouter, Depends, Query
import asyncpg

from core.dependencies import get_current_user, get_db_pool
from models.shirt_size_schemas import (
    EventShirtSizeSettingsUpdate,
    EventShirtSizeStateOut,
    ShirtSizeCreate,
    ShirtSizeOut,
    ShirtSizeSetCreate,
    ShirtSizeSetOut,
    ShirtSizeSetUpdate,
    ShirtSizeSummaryOut,
    ShirtSizeUpdate,
    StudentShirtSizeUpdate,
)
from routers._common import ensure_user, map_err
from services import shirt_sizes_service

router = APIRouter(prefix="/shirt-size-sets", tags=["Shirt Size Sets"])
size_router = APIRouter(prefix="/shirt-sizes", tags=["Shirt Sizes"])
event_router = APIRouter(
    prefix="/events/{event_id}/shirt-sizes", tags=["Event Shirt Sizes"],
)


# ── catalog: sets ──────────────────────────────────────────────────

@router.get("", response_model=list[ShirtSizeSetOut])
async def list_sets(
    user_ctx: dict = Depends(get_current_user),
    pool: asyncpg.Pool = Depends(get_db_pool),
):
    uid = ensure_user(user_ctx)
    try:
        return await shirt_sizes_service.list_sets(pool, uid)
    except Exception as e:
        raise map_err(e)


@router.post("", response_model=ShirtSizeSetOut, status_code=201)
async def create_set(
    req: ShirtSizeSetCreate,
    user_ctx: dict = Depends(get_current_user),
    pool: asyncpg.Pool = Depends(get_db_pool),
):
    uid = ensure_user(user_ctx)
    try:
        return await shirt_sizes_service.create_set(
            pool, uid, req.model_dump(exclude_unset=True),
        )
    except Exception as e:
        raise map_err(e)


@router.patch("/{set_id}", response_model=ShirtSizeSetOut)
async def update_set(
    set_id: int,
    req: ShirtSizeSetUpdate,
    user_ctx: dict = Depends(get_current_user),
    pool: asyncpg.Pool = Depends(get_db_pool),
):
    uid = ensure_user(user_ctx)
    try:
        return await shirt_sizes_service.update_set(
            pool, uid, set_id, req.model_dump(exclude_unset=True),
        )
    except Exception as e:
        raise map_err(e)


@router.delete("/{set_id}", response_model=dict)
async def delete_set(
    set_id: int,
    user_ctx: dict = Depends(get_current_user),
    pool: asyncpg.Pool = Depends(get_db_pool),
):
    uid = ensure_user(user_ctx)
    try:
        await shirt_sizes_service.delete_set(pool, uid, set_id)
        return {"status": "ok"}
    except Exception as e:
        raise map_err(e)


# ── catalog: sizes ─────────────────────────────────────────────────

@router.post("/{set_id}/sizes", response_model=ShirtSizeOut, status_code=201)
async def create_size(
    set_id: int,
    req: ShirtSizeCreate,
    user_ctx: dict = Depends(get_current_user),
    pool: asyncpg.Pool = Depends(get_db_pool),
):
    uid = ensure_user(user_ctx)
    try:
        return await shirt_sizes_service.create_size(
            pool, uid, set_id, req.model_dump(exclude_unset=True),
        )
    except Exception as e:
        raise map_err(e)


@size_router.patch("/{size_id}", response_model=ShirtSizeOut)
async def update_size(
    size_id: int,
    req: ShirtSizeUpdate,
    user_ctx: dict = Depends(get_current_user),
    pool: asyncpg.Pool = Depends(get_db_pool),
):
    uid = ensure_user(user_ctx)
    try:
        return await shirt_sizes_service.update_size(
            pool, uid, size_id, req.model_dump(exclude_unset=True),
        )
    except Exception as e:
        raise map_err(e)


@size_router.delete("/{size_id}", response_model=dict)
async def delete_size(
    size_id: int,
    user_ctx: dict = Depends(get_current_user),
    pool: asyncpg.Pool = Depends(get_db_pool),
):
    uid = ensure_user(user_ctx)
    try:
        await shirt_sizes_service.delete_size(pool, uid, size_id)
        return {"status": "ok"}
    except Exception as e:
        raise map_err(e)


# ── event-scoped ───────────────────────────────────────────────────

@event_router.get("", response_model=EventShirtSizeStateOut)
async def get_event_state(
    event_id: int,
    user_ctx: dict = Depends(get_current_user),
    pool: asyncpg.Pool = Depends(get_db_pool),
):
    uid = ensure_user(user_ctx)
    try:
        return await shirt_sizes_service.get_event_state(pool, uid, event_id)
    except Exception as e:
        raise map_err(e)


@event_router.put("/settings", response_model=EventShirtSizeStateOut)
async def update_event_settings(
    event_id: int,
    req: EventShirtSizeSettingsUpdate,
    user_ctx: dict = Depends(get_current_user),
    pool: asyncpg.Pool = Depends(get_db_pool),
):
    uid = ensure_user(user_ctx)
    try:
        return await shirt_sizes_service.update_event_settings(
            pool, uid, event_id, req.set_id, req.clear_existing,
        )
    except Exception as e:
        raise map_err(e)


@event_router.put("/entry", response_model=dict)
async def set_student_size(
    event_id: int,
    req: StudentShirtSizeUpdate,
    user_ctx: dict = Depends(get_current_user),
    pool: asyncpg.Pool = Depends(get_db_pool),
):
    uid = ensure_user(user_ctx)
    try:
        return await shirt_sizes_service.set_student_size(
            pool, uid, event_id, req.model_dump(),
        )
    except Exception as e:
        raise map_err(e)


@event_router.get("/summary", response_model=ShirtSizeSummaryOut)
async def get_summary(
    event_id: int,
    level: str = Query(..., min_length=1, max_length=50),
    user_ctx: dict = Depends(get_current_user),
    pool: asyncpg.Pool = Depends(get_db_pool),
):
    uid = ensure_user(user_ctx)
    try:
        return await shirt_sizes_service.get_summary(pool, uid, event_id, level)
    except Exception as e:
        raise map_err(e)
