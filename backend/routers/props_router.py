import asyncpg
from fastapi import APIRouter, Depends

from core.dependencies import get_current_user, get_db_pool
from models.prop_schemas import PropUpdate, PropOut
from pydantic import BaseModel
from typing import Optional
from services import props_service
from routers._common import map_err, ensure_user, require_prop_view

router = APIRouter(prefix="/props", tags=["Props"])


class PropDelete(BaseModel):
    replacement_prop_id: Optional[int] = None


@router.get("/{prop_id}", response_model=PropOut)
async def get_prop(prop_id: int, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    await require_prop_view(pool, uid, prop_id, "VIEW_STUNTS")
    try:
        return await props_service.get_prop(pool, prop_id)
    except Exception as e:
        raise map_err(e)


@router.patch("/{prop_id}", response_model=PropOut)
async def update_prop(prop_id: int, req: PropUpdate, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    try:
        return await props_service.update_prop(pool, uid, prop_id, req.model_dump(exclude_unset=True))
    except Exception as e:
        raise map_err(e)


@router.delete("/{prop_id}", response_model=dict)
async def delete_prop(prop_id: int, req: PropDelete, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    try:
        await props_service.delete_prop(pool, uid, prop_id, req.replacement_prop_id)
        return {"status": "ok"}
    except Exception as e:
        raise map_err(e)
