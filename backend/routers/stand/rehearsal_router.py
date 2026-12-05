"""Thin FastAPI router สำหรับระบบซ้อมแสตนเชียร์, Studio v1, Live Sync และ Student Review."""

from __future__ import annotations

import json
from typing import Annotated, Literal

import asyncpg
from fastapi import APIRouter, Depends, Request, Response
from fastapi.exceptions import RequestValidationError
from pydantic import ValidationError

from core.config import settings
from core.dependencies import get_current_user, get_db_pool
from core.exceptions import PayloadTooLargeError
from models.stand.rehearsal_schemas import (
    AssignOut,
    Assignment,
    DashboardOut,
    GreenFiles,
    GreenImportOut,
    KitEdit,
    LiveHeartbeatOut,
    LiveHeartbeatRequest,
    LiveStateOut,
    LiveUpdateRequest,
    OverviewToggleOut,
    PatternsEdit,
    PatternsOut,
    PublishedReleaseOut,
    PublishOut,
    RestoreSongRequest,
    RosterBulkImport,
    RosterImportOut,
    RowSheetOut,
    SeatPreviewOut,
    SongDeleteOut,
    SongEdit,
    SongMetaOut,
    SongMetaPatch,
    SongOrder,
    SongOrderOut,
    SongReadOut,
    SongRestoreOut,
    SongSaveOut,
    SongTrashItemOut,
    StudentLivePollMapOut,
    StudentLivePollStateOut,
    StudentOverviewOut,
    StudentReviewHomeOut,
    StudentReviewSheetOut,
    SwapHistoryPageOut,
    SwapSeatsOut,
    SwapSeatsRequest,
    UnassignOut,
)
from routers.stand._common import check_stand_rate_limit, ensure_user, stand_map_err
from services.stand import rehearsal_service

router = APIRouter(tags=["Stand Rehearsal"])
Pool = Annotated[asyncpg.Pool, Depends(get_db_pool)]
User = Annotated[dict, Depends(get_current_user)]


@router.get("/layouts/{layout}/rehearsal", response_model=DashboardOut)
async def dashboard(layout: int, pool: Pool, user: User):
    uid = ensure_user(user)
    try:
        return await rehearsal_service.get_dashboard(pool, uid, layout)
    except Exception as exc:
        raise stand_map_err(exc) from exc


@router.put("/layouts/{layout}/equipment", response_model=int)
async def save_kit(layout: int, edit: KitEdit, pool: Pool, user: User):
    uid = ensure_user(user)
    try:
        await check_stand_rate_limit("mut", uid, layout, 60)
        return await rehearsal_service.save_equipment(pool, uid, layout, edit)
    except Exception as exc:
        raise stand_map_err(exc) from exc


# ⚠️ ลงทะเบียน /songs/trash ก่อน /songs/{song:int} เสมอ (API-SPEC §4.14)
@router.get("/layouts/{layout}/songs/trash", response_model=list[SongTrashItemOut])
async def list_trashed_songs(layout: int, pool: Pool, user: User):
    uid = ensure_user(user)
    try:
        return await rehearsal_service.list_trashed_songs(pool, uid, layout)
    except Exception as exc:
        raise stand_map_err(exc) from exc


@router.get("/layouts/{layout}/songs/{song:int}", response_model=SongReadOut)
async def get_song(layout: int, song: int, pool: Pool, user: User):
    uid = ensure_user(user)
    try:
        return await rehearsal_service.get_song(pool, uid, layout, song)
    except Exception as exc:
        raise stand_map_err(exc) from exc


@router.get("/layouts/{layout}/songs/{song:int}/release", response_model=PublishedReleaseOut)
async def get_song_release(
    layout: int, song: int, response: Response, pool: Pool, user: User
):
    response.headers["Cache-Control"] = "private, no-store"
    uid = ensure_user(user)
    try:
        return await rehearsal_service.get_published_release(pool, uid, layout, song)
    except Exception as exc:
        raise stand_map_err(exc) from exc


@router.get("/layouts/{layout}/songs/{song:int}/seat-preview", response_model=SeatPreviewOut)
async def preview(
    layout: int,
    song: int,
    seat: str,
    pool: Pool,
    user: User,
    source: Literal["draft", "published"] = "draft",
):
    uid = ensure_user(user)
    try:
        return await rehearsal_service.get_seat_preview(pool, uid, layout, song, seat, source=source)
    except Exception as exc:
        raise stand_map_err(exc) from exc


@router.put("/layouts/{layout}/songs/{song:int}", response_model=SongSaveOut)
async def update_song(layout: int, song: int, request: Request, pool: Pool, user: User):
    uid = ensure_user(user)
    try:
        await check_stand_rate_limit("mut", uid, layout, 60)
        raw = await request.body()
        try:
            payload = json.loads(raw)
        except ValueError as exc:
            raise RequestValidationError(
                [{"loc": ("body",), "msg": "JSON ไม่ถูกต้อง", "type": "json_invalid"}]
            ) from exc
        # API-SPEC §1: Shared PUT รับถึง legacy ceiling แต่บังคับ 2 MiB ก่อน compile เมื่อ timeline != null
        if (
            isinstance(payload, dict)
            and payload.get("timeline") is not None
            and len(raw) > settings.STAND_NLE_MAX_BODY_BYTES
        ):
            raise PayloadTooLargeError(
                f"ขนาดข้อมูลไทม์ไลน์เกินเพดาน {settings.STAND_NLE_MAX_BODY_BYTES // (1024 * 1024)} MiB"
            )
        try:
            edit = SongEdit.model_validate(payload)
        except ValidationError as exc:
            raise RequestValidationError(exc.errors()) from exc
        return await rehearsal_service.save_song(pool, uid, layout, song, edit)
    except RequestValidationError:
        raise
    except Exception as exc:
        raise stand_map_err(exc) from exc


@router.patch("/layouts/{layout}/songs/{song:int}/meta", response_model=SongMetaOut)
async def patch_song_meta(
    layout: int, song: int, patch: SongMetaPatch, pool: Pool, user: User
):
    uid = ensure_user(user)
    try:
        await check_stand_rate_limit("mut", uid, layout, 60)
        return await rehearsal_service.patch_song_meta(pool, uid, layout, song, patch)
    except Exception as exc:
        raise stand_map_err(exc) from exc


@router.delete("/layouts/{layout}/songs/{song:int}", response_model=SongDeleteOut)
async def delete_song(
    layout: int, song: int, version: int, pool: Pool, user: User
):
    uid = ensure_user(user)
    try:
        await check_stand_rate_limit("mut", uid, layout, 60)
        return await rehearsal_service.delete_song(pool, uid, layout, song, version)
    except Exception as exc:
        raise stand_map_err(exc) from exc


@router.post("/layouts/{layout}/songs/{song:int}/restore", response_model=SongRestoreOut)
async def restore_song(
    layout: int, song: int, req: RestoreSongRequest, pool: Pool, user: User
):
    uid = ensure_user(user)
    try:
        await check_stand_rate_limit("mut", uid, layout, 60)
        return await rehearsal_service.restore_song(pool, uid, layout, song, req)
    except Exception as exc:
        raise stand_map_err(exc) from exc


@router.post("/layouts/{layout}/songs/{song:int}/publish", response_model=PublishOut)
async def publish(
    layout: int,
    song: int,
    version: int,
    pool: Pool,
    user: User,
    equipment_version: int | None = None,
    zones_version: int | None = None,
    layout_updated_at: str | None = None,
):
    uid = ensure_user(user)
    try:
        await check_stand_rate_limit("mut", uid, layout, 60)
        return await rehearsal_service.publish_song(
            pool,
            uid,
            layout,
            song,
            version,
            equipment_version=equipment_version,
            zones_version=zones_version,
            layout_updated_at=layout_updated_at,
        )
    except Exception as exc:
        raise stand_map_err(exc) from exc


@router.put("/layouts/{layout}/songs/{song:int}/overview", response_model=OverviewToggleOut)
async def overview_access(layout: int, song: int, enabled: bool, pool: Pool, user: User):
    uid = ensure_user(user)
    try:
        await check_stand_rate_limit("mut", uid, layout, 60)
        return await rehearsal_service.set_overview_access(pool, uid, layout, song, enabled)
    except Exception as exc:
        raise stand_map_err(exc) from exc


@router.get("/layouts/{layout}/row-sheet", response_model=RowSheetOut)
async def row_sheet(
    layout: int,
    pool: Pool,
    user: User,
    source: Literal["published", "draft"] = "published",
):
    uid = ensure_user(user)
    try:
        return await rehearsal_service.get_row_sheet(pool, uid, layout, source=source)
    except Exception as exc:
        raise stand_map_err(exc) from exc


@router.get("/layouts/{layout}/patterns", response_model=PatternsOut)
async def get_patterns(layout: int, pool: Pool, user: User):
    uid = ensure_user(user)
    try:
        return await rehearsal_service.get_patterns(pool, uid, layout)
    except Exception as exc:
        raise stand_map_err(exc) from exc


@router.put("/layouts/{layout}/patterns", response_model=PatternsOut)
async def save_patterns(layout: int, edit: PatternsEdit, pool: Pool, user: User):
    uid = ensure_user(user)
    try:
        await check_stand_rate_limit("mut", uid, layout, 60)
        return await rehearsal_service.save_patterns(pool, uid, layout, edit)
    except Exception as exc:
        raise stand_map_err(exc) from exc


@router.get("/layouts/{layout}/live", response_model=LiveStateOut)
async def get_live(layout: int, response: Response, pool: Pool, user: User):
    response.headers["Cache-Control"] = "private, no-store"
    uid = ensure_user(user)
    try:
        return await rehearsal_service.get_live_state(pool, uid, layout)
    except Exception as exc:
        raise stand_map_err(exc) from exc


@router.put("/layouts/{layout}/live", response_model=LiveStateOut)
async def update_live(layout: int, req: LiveUpdateRequest, pool: Pool, user: User):
    uid = ensure_user(user)
    try:
        await check_stand_rate_limit("live_conductor", uid, layout, 180)
        return await rehearsal_service.put_live_state(pool, uid, layout, req)
    except Exception as exc:
        raise stand_map_err(exc) from exc


@router.post("/layouts/{layout}/live/heartbeat", response_model=LiveHeartbeatOut)
async def live_heartbeat(layout: int, req: LiveHeartbeatRequest, pool: Pool, user: User):
    uid = ensure_user(user)
    try:
        await check_stand_rate_limit("live_conductor", uid, layout, 180)
        return await rehearsal_service.post_live_heartbeat(pool, uid, layout, req)
    except Exception as exc:
        raise stand_map_err(exc) from exc


@router.put("/layouts/{layout}/assignment", response_model=AssignOut)
async def assign(layout: int, edit: Assignment, pool: Pool, user: User):
    uid = ensure_user(user)
    try:
        await check_stand_rate_limit("mut", uid, layout, 60)
        return await rehearsal_service.assign_seat(pool, uid, layout, edit)
    except Exception as exc:
        raise stand_map_err(exc) from exc


@router.delete("/layouts/{layout}/assignment", response_model=UnassignOut)
async def unassign(layout: int, seat: str, pool: Pool, user: User):
    uid = ensure_user(user)
    try:
        await check_stand_rate_limit("mut", uid, layout, 60)
        return await rehearsal_service.unassign_seat(pool, uid, layout, seat)
    except Exception as exc:
        raise stand_map_err(exc) from exc


@router.post("/layouts/{layout}/swap-seats", response_model=SwapSeatsOut)
async def swap_seats(layout: int, req: SwapSeatsRequest, pool: Pool, user: User):
    uid = ensure_user(user)
    try:
        await check_stand_rate_limit("mut", uid, layout, 60)
        return await rehearsal_service.swap_seats(pool, uid, layout, req)
    except Exception as exc:
        raise stand_map_err(exc) from exc


@router.get("/layouts/{layout}/swap-history", response_model=SwapHistoryPageOut)
async def swap_history(
    layout: int,
    pool: Pool,
    user: User,
    limit: int = 50,
    cursor: int | None = None,
):
    uid = ensure_user(user)
    try:
        return await rehearsal_service.get_swap_history(pool, uid, layout, limit=limit, cursor=cursor)
    except Exception as exc:
        raise stand_map_err(exc) from exc


@router.post("/layouts/{layout}/roster-import", response_model=RosterImportOut)
async def bulk_import_roster(layout: int, payload: RosterBulkImport, pool: Pool, user: User):
    uid = ensure_user(user)
    try:
        await check_stand_rate_limit("mut", uid, layout, 60)
        return await rehearsal_service.bulk_import_roster(pool, uid, layout, payload)
    except Exception as exc:
        raise stand_map_err(exc) from exc


# ⚠️ ต้องลงทะเบียน /review/{slug}/live ก่อน /review/{slug}/{song:int} เสมอ (API-SPEC §4.9)
@router.get(
    "/review/{slug}/live",
    response_model=StudentLivePollStateOut | StudentLivePollMapOut,
)
async def review_live(
    slug: str,
    response: Response,
    pool: Pool,
    user: User,
    layout_id: int | None = None,
):
    response.headers["Cache-Control"] = "private, no-store"
    uid = ensure_user(user)
    try:
        await check_stand_rate_limit("live_student", uid, None, 60)
        return await rehearsal_service.get_student_live_poll(pool, uid, slug, layout_id=layout_id)
    except Exception as exc:
        raise stand_map_err(exc) from exc


@router.get("/review/{slug}", response_model=StudentReviewHomeOut)
async def review_home(slug: str, response: Response, pool: Pool, user: User):
    response.headers["Cache-Control"] = "private, no-store"
    uid = ensure_user(user)
    try:
        await check_stand_rate_limit("review_read", uid, None, 120)
        return await rehearsal_service.get_student_review(pool, uid, slug, None, False)
    except Exception as exc:
        raise stand_map_err(exc) from exc


@router.get(
    "/review/{slug}/{song:int}",
    response_model=StudentOverviewOut | StudentReviewSheetOut,
)
async def review_song(
    slug: str,
    song: int,
    response: Response,
    pool: Pool,
    user: User,
    overview: bool = False,
):
    response.headers["Cache-Control"] = "private, no-store"
    uid = ensure_user(user)
    try:
        await check_stand_rate_limit("review_read", uid, None, 120)
        return await rehearsal_service.get_student_review(pool, uid, slug, song, overview)
    except Exception as exc:
        raise stand_map_err(exc) from exc


@router.post(
    "/layouts/{layout}/import-green",
    response_model=GreenImportOut,
    response_model_exclude_none=True,
)
async def green_import(
    layout: int,
    files: GreenFiles,
    pool: Pool,
    user: User,
    commit: bool = False,
    pilot: bool = False,
):
    uid = ensure_user(user)
    try:
        if commit:
            await check_stand_rate_limit("mut", uid, layout, 60)
        return await rehearsal_service.import_green_bundle(
            pool, uid, layout, files, commit=commit, pilot=pilot
        )
    except Exception as exc:
        raise stand_map_err(exc) from exc


@router.put("/layouts/{layout}/song-order", response_model=SongOrderOut)
async def order_songs(layout: int, order: SongOrder, pool: Pool, user: User):
    uid = ensure_user(user)
    try:
        await check_stand_rate_limit("mut", uid, layout, 60)
        return await rehearsal_service.reorder_songs(pool, uid, layout, order)
    except Exception as exc:
        raise stand_map_err(exc) from exc
