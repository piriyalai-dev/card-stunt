import asyncpg
from fastapi import APIRouter, Depends, File, UploadFile

from core.dependencies import get_current_user, get_db_pool
from models.section_schemas import SectionUpdate, SectionOut
from services import sections_service
from routers._common import map_err, ensure_user, require_section_view

router = APIRouter(prefix="/sections", tags=["Sections"])


@router.get("/{section_id}", response_model=SectionOut)
async def get_section(section_id: int, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    await require_section_view(pool, uid, section_id, "VIEW_STUNTS")
    try:
        return await sections_service.get_section(pool, section_id)
    except Exception as e:
        raise map_err(e)


@router.patch("/{section_id}", response_model=SectionOut)
async def update_section(section_id: int, req: SectionUpdate, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    try:
        return await sections_service.update_section(pool, uid, section_id, req.model_dump(exclude_unset=True))
    except Exception as e:
        raise map_err(e)


@router.delete("/{section_id}", response_model=dict)
async def delete_section(section_id: int, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    try:
        await sections_service.delete_section(pool, uid, section_id)
        return {"status": "ok"}
    except Exception as e:
        raise map_err(e)


@router.post("/{section_id}/audio", response_model=SectionOut)
async def upload_audio(section_id: int, file: UploadFile = File(...), user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    content = await file.read()
    try:
        return await sections_service.upload_audio(pool, uid, section_id, content, file.filename or "audio.mp3")
    except Exception as e:
        raise map_err(e)


@router.get("/{section_id}/audio-url")
async def audio_url(section_id: int, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    await require_section_view(pool, uid, section_id, "VIEW_STUNTS")
    try:
        return await sections_service.audio_url(pool, section_id)
    except Exception as e:
        raise map_err(e)
