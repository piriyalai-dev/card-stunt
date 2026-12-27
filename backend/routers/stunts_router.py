from typing import Optional

import asyncpg
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile

from core import media
from core.dependencies import get_current_user, get_db_pool
from core.exceptions import ForbiddenError, NotFoundError, ValidationError
from models.stunt_schemas import StuntUpdate, StuntOut, GridUpdate, GridOut, RevisionOut, StuntStats, RealPhotoOut
from services import stunts_service
from routers._common import map_err, ensure_user

router = APIRouter(prefix="/stunts", tags=["Stunts"])


@router.get("/{stunt_id}/preview")
async def preview_stunt(
    stunt_id: int,
    v: str = Query(""),
    exp: int = Query(...),
    sig: str = Query(...),
    pool: asyncpg.Pool = Depends(get_db_pool),
):
    """เสิร์ฟภาพพรีวิวพิกเซล PNG ผ่าน signed URL (`<img>` ไม่ต้องแนบ Bearer)."""
    try:
        media.verify_stunt_preview_sig(stunt_id, exp, sig)
    except ValidationError as e:
        raise HTTPException(status_code=403, detail=str(e))
    try:
        png = await stunts_service.render_grid_preview_png(pool, stunt_id, v or None)
    except Exception as e:
        raise map_err(e)
    if png is None:
        raise HTTPException(status_code=404, detail="ยังไม่มีพิกเซลที่วาดในฉากนี้")
    return Response(
        content=png,
        media_type="image/png",
        headers={"Cache-Control": "private, max-age=300"},
    )


@router.get("/{stunt_id}", response_model=StuntOut)
async def get_stunt(stunt_id: int, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    try:
        return await stunts_service.get_stunt(pool, stunt_id, actor_id=uid)
    except Exception as e:
        raise map_err(e)


@router.patch("/{stunt_id}", response_model=StuntOut)
async def update_stunt(stunt_id: int, req: StuntUpdate, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    try:
        return await stunts_service.update_stunt(pool, uid, stunt_id, req.model_dump(exclude_unset=True))
    except Exception as e:
        raise map_err(e)


@router.delete("/{stunt_id}", response_model=dict)
async def delete_stunt(stunt_id: int, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    try:
        await stunts_service.delete_stunt(pool, uid, stunt_id)
        return {"status": "ok"}
    except Exception as e:
        raise map_err(e)


@router.get("/{stunt_id}/media-urls", response_model=dict)
async def media_urls(stunt_id: int, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    try:
        return await stunts_service.media_urls(pool, stunt_id, actor_id=uid)
    except Exception as e:
        raise map_err(e)


@router.get("/{stunt_id}/grid", response_model=GridOut)
async def get_grid(stunt_id: int, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    try:
        return await stunts_service.get_grid(pool, stunt_id, actor_id=uid)
    except Exception as e:
        raise map_err(e)


@router.put("/{stunt_id}/grid", response_model=StuntOut)
async def update_grid(stunt_id: int, req: GridUpdate, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    try:
        return await stunts_service.update_grid(pool, uid, stunt_id, req.model_dump())
    except Exception as e:
        raise map_err(e)


@router.get("/{stunt_id}/revisions", response_model=list[RevisionOut])
async def list_revisions(stunt_id: int, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    try:
        return await stunts_service.list_revisions(pool, stunt_id, actor_id=uid)
    except Exception as e:
        raise map_err(e)


@router.post("/{stunt_id}/revisions/{revision_id}/restore", response_model=StuntOut)
async def restore_revision(stunt_id: int, revision_id: int, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    try:
        return await stunts_service.restore_revision(pool, uid, stunt_id, revision_id)
    except Exception as e:
        raise map_err(e)


@router.post("/{stunt_id}/reference-image", response_model=StuntOut)
async def upload_reference(stunt_id: int, file: UploadFile = File(...), user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    content = await file.read()
    try:
        return await stunts_service.upload_reference(pool, uid, stunt_id, content, file.filename or "image.png")
    except Exception as e:
        raise map_err(e)


@router.get("/{stunt_id}/real-photos", response_model=list[RealPhotoOut])
async def list_real_photos(stunt_id: int, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    try:
        return await stunts_service.list_real_photos(pool, stunt_id, actor_id=uid)
    except Exception as e:
        raise map_err(e)


@router.post("/{stunt_id}/real-photos", response_model=RealPhotoOut)
async def upload_real_photo(
    stunt_id: int,
    file: UploadFile = File(...),
    caption: Optional[str] = Form(None),
    user_ctx: dict = Depends(get_current_user),
    pool: asyncpg.Pool = Depends(get_db_pool),
):
    uid = ensure_user(user_ctx)
    content = await file.read()
    try:
        return await stunts_service.upload_real_photo(
            pool, uid, stunt_id, content, file.filename or "image.png", caption=caption,
        )
    except Exception as e:
        raise map_err(e)


@router.delete("/{stunt_id}/real-photos/{photo_id}", response_model=dict)
async def delete_real_photo(
    stunt_id: int,
    photo_id: int,
    user_ctx: dict = Depends(get_current_user),
    pool: asyncpg.Pool = Depends(get_db_pool),
):
    uid = ensure_user(user_ctx)
    try:
        await stunts_service.delete_real_photo(pool, uid, stunt_id, photo_id)
        return {"status": "ok"}
    except Exception as e:
        raise map_err(e)


@router.get("/{stunt_id}/stats", response_model=StuntStats)
async def stats(stunt_id: int, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    try:
        return await stunts_service.stats(pool, stunt_id, actor_id=uid)
    except Exception as e:
        raise map_err(e)
