import asyncpg
from fastapi import APIRouter, Depends, File, UploadFile

from core.dependencies import get_current_user, get_db_pool
from models.timeline_schemas import (
    FrameCreate, FrameUpdate, FrameOut, FrameReorderRequest,
    TrackCreate, TrackUpdate, TrackOut,
    ClipCreate, ClipUpdate, ClipOut,
    LyricCreate, LyricUpdate, LyricOut,
)
from services import timeline_service
from routers._common import (
    map_err, ensure_user, require_section_view,
    require_frame_view, require_track_view, require_clip_view, require_lyric_view,
)

router = APIRouter(tags=["Timeline"])


# ── frames (nested ใต้ section) ────────────────────────────────────

@router.get("/sections/{section_id}/frames", response_model=list[FrameOut])
async def list_frames(section_id: int, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    await require_section_view(pool, ensure_user(user_ctx), section_id, "VIEW_STUNTS")
    return await timeline_service.list_frames(pool, section_id)


@router.post("/sections/{section_id}/frames", response_model=FrameOut)
async def create_frame(section_id: int, req: FrameCreate, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    try:
        return await timeline_service.create_frame(pool, uid, section_id, req.model_dump())
    except Exception as e:
        raise map_err(e)


@router.patch("/sections/{section_id}/frames/reorder", response_model=dict)
async def reorder_frames(section_id: int, req: FrameReorderRequest, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    try:
        await timeline_service.reorder_frames(pool, uid, section_id, req.order)
        return {"status": "ok"}
    except Exception as e:
        raise map_err(e)


@router.post("/sections/{section_id}/frames/import")
async def import_frames(section_id: int, file: UploadFile = File(...), user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    content = await file.read()
    try:
        return await timeline_service.import_frames(pool, uid, section_id, content, file.filename or "frames.csv")
    except Exception as e:
        raise map_err(e)


@router.get("/frames/{frame_id}", response_model=FrameOut)
async def get_frame(frame_id: int, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    await require_frame_view(pool, ensure_user(user_ctx), frame_id, "VIEW_STUNTS")
    try:
        return await timeline_service.get_frame(pool, frame_id)
    except Exception as e:
        raise map_err(e)


@router.patch("/frames/{frame_id}", response_model=FrameOut)
async def update_frame(frame_id: int, req: FrameUpdate, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    try:
        return await timeline_service.update_frame(pool, uid, frame_id, req.model_dump(exclude_unset=True))
    except Exception as e:
        raise map_err(e)


@router.delete("/frames/{frame_id}", response_model=dict)
async def delete_frame(frame_id: int, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    try:
        await timeline_service.delete_frame(pool, uid, frame_id)
        return {"status": "ok"}
    except Exception as e:
        raise map_err(e)


# ── action tracks (nested ใต้ section) ─────────────────────────────

@router.get("/sections/{section_id}/tracks", response_model=list[TrackOut])
async def list_tracks(section_id: int, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    await require_section_view(pool, ensure_user(user_ctx), section_id, "VIEW_STUNTS")
    return await timeline_service.list_tracks(pool, section_id)


@router.post("/sections/{section_id}/tracks", response_model=TrackOut)
async def create_track(section_id: int, req: TrackCreate, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    try:
        return await timeline_service.create_track(pool, uid, section_id, req.model_dump())
    except Exception as e:
        raise map_err(e)


@router.patch("/tracks/{track_id}", response_model=TrackOut)
async def update_track(track_id: int, req: TrackUpdate, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    try:
        return await timeline_service.update_track(pool, uid, track_id, req.model_dump(exclude_unset=True))
    except Exception as e:
        raise map_err(e)


@router.delete("/tracks/{track_id}", response_model=dict)
async def delete_track(track_id: int, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    try:
        await timeline_service.delete_track(pool, uid, track_id)
        return {"status": "ok"}
    except Exception as e:
        raise map_err(e)


# ── action clips (nested ใต้ track) ────────────────────────────────

@router.get("/tracks/{track_id}/clips", response_model=list[ClipOut])
async def list_clips(track_id: int, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    await require_track_view(pool, ensure_user(user_ctx), track_id, "VIEW_STUNTS")
    return await timeline_service.list_clips(pool, track_id)


@router.post("/tracks/{track_id}/clips", response_model=ClipOut)
async def create_clip(track_id: int, req: ClipCreate, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    try:
        return await timeline_service.create_clip(pool, uid, track_id, req.model_dump())
    except Exception as e:
        raise map_err(e)


@router.patch("/clips/{clip_id}", response_model=ClipOut)
async def update_clip(clip_id: int, req: ClipUpdate, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    try:
        return await timeline_service.update_clip(pool, uid, clip_id, req.model_dump(exclude_unset=True))
    except Exception as e:
        raise map_err(e)


@router.delete("/clips/{clip_id}", response_model=dict)
async def delete_clip(clip_id: int, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    try:
        await timeline_service.delete_clip(pool, uid, clip_id)
        return {"status": "ok"}
    except Exception as e:
        raise map_err(e)


# ── lyric clips (nested ใต้ section) ───────────────────────────────

@router.get("/sections/{section_id}/lyrics", response_model=list[LyricOut])
async def list_lyrics(section_id: int, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    await require_section_view(pool, ensure_user(user_ctx), section_id, "VIEW_STUNTS")
    return await timeline_service.list_lyrics(pool, section_id)


@router.post("/sections/{section_id}/lyrics", response_model=LyricOut)
async def create_lyric(section_id: int, req: LyricCreate, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    try:
        return await timeline_service.create_lyric(pool, uid, section_id, req.model_dump())
    except Exception as e:
        raise map_err(e)


@router.patch("/lyrics/{lyric_id}", response_model=LyricOut)
async def update_lyric(lyric_id: int, req: LyricUpdate, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    try:
        return await timeline_service.update_lyric(pool, uid, lyric_id, req.model_dump(exclude_unset=True))
    except Exception as e:
        raise map_err(e)


@router.delete("/lyrics/{lyric_id}", response_model=dict)
async def delete_lyric(lyric_id: int, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    try:
        await timeline_service.delete_lyric(pool, uid, lyric_id)
        return {"status": "ok"}
    except Exception as e:
        raise map_err(e)
