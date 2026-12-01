import asyncpg
from fastapi import APIRouter, Depends

from core.dependencies import get_current_user, get_db_pool
from models.house_schemas import (
    HouseCreate, HouseUpdate, HouseOut,
    HouseMemberCreate, HouseMemberUpdate, HouseMemberOut,
)
from services import houses_service
from routers._common import map_err, ensure_user

router = APIRouter(prefix="/houses", tags=["Houses"])


@router.get("", response_model=list[HouseOut])
async def list_houses(user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    try:
        return await houses_service.list_houses(pool, uid)
    except Exception as e:
        raise map_err(e)


@router.get("/{house_id}", response_model=HouseOut)
async def get_house(house_id: int, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    try:
        return await houses_service.get_house(pool, uid, house_id)
    except Exception as e:
        raise map_err(e)


@router.post("", response_model=HouseOut)
async def create_house(req: HouseCreate, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    try:
        return await houses_service.create_house(pool, uid, req.model_dump())
    except Exception as e:
        raise map_err(e)


@router.patch("/{house_id}", response_model=HouseOut)
async def update_house(house_id: int, req: HouseUpdate, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    try:
        return await houses_service.update_house(pool, uid, house_id, req.model_dump(exclude_unset=True))
    except Exception as e:
        raise map_err(e)


@router.delete("/{house_id}", response_model=dict)
async def delete_house(house_id: int, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    try:
        await houses_service.delete_house(pool, uid, house_id)
        return {"status": "ok"}
    except Exception as e:
        raise map_err(e)


# ── members ────────────────────────────────────────────────────────

@router.get("/{house_id}/members", response_model=list[HouseMemberOut])
async def list_members(house_id: int, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    try:
        return await houses_service.list_members(pool, uid, house_id)
    except Exception as e:
        raise map_err(e)


@router.post("/{house_id}/members", response_model=HouseMemberOut)
async def add_member(house_id: int, req: HouseMemberCreate, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    try:
        return await houses_service.add_member(pool, uid, house_id, req.model_dump())
    except Exception as e:
        raise map_err(e)


@router.patch("/{house_id}/members/{user_id}", response_model=HouseMemberOut)
async def update_member(house_id: int, user_id: int, req: HouseMemberUpdate, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    try:
        return await houses_service.update_member(pool, uid, house_id, user_id, req.model_dump())
    except Exception as e:
        raise map_err(e)


@router.delete("/{house_id}/members/{user_id}", response_model=dict)
async def remove_member(house_id: int, user_id: int, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    try:
        await houses_service.remove_member(pool, uid, house_id, user_id)
        return {"status": "ok"}
    except Exception as e:
        raise map_err(e)
