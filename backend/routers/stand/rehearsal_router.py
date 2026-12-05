"""Thin FastAPI router สำหรับระบบซ้อมแสตนเชียร์และหน้าทบทวนนักเรียน."""

from typing import Annotated

import asyncpg
from fastapi import APIRouter, Depends, Response

from core.dependencies import get_current_user, get_db_pool
from models.stand.rehearsal_schemas import (
    Assignment,
    GreenFiles,
    KitEdit,
    RosterBulkImport,
    SongEdit,
    SongOrder,
    SwapSeatsRequest,
)
from routers.stand._common import ensure_user, stand_map_err
from services.stand import rehearsal_service

router = APIRouter(tags=["Stand Rehearsal"])
Pool = Annotated[asyncpg.Pool, Depends(get_db_pool)]
User = Annotated[dict, Depends(get_current_user)]


@router.get("/layouts/{layout}/rehearsal")
async def dashboard(layout: int, pool: Pool, user: User):
    uid = ensure_user(user)
    try:
        return await rehearsal_service.get_dashboard(pool, uid, layout)
    except Exception as exc:
        raise stand_map_err(exc) from exc


@router.put("/layouts/{layout}/equipment")
async def save_kit(layout: int, edit: KitEdit, pool: Pool, user: User):
    uid = ensure_user(user)
    try:
        return await rehearsal_service.save_equipment(pool, uid, layout, edit)
    except Exception as exc:
        raise stand_map_err(exc) from exc


@router.get("/layouts/{layout}/songs/{song}")
async def get_song(layout: int, song: int, pool: Pool, user: User):
    uid = ensure_user(user)
    try:
        return await rehearsal_service.get_song(pool, uid, layout, song)
    except Exception as exc:
        raise stand_map_err(exc) from exc


@router.get("/layouts/{layout}/songs/{song}/seat-preview")
async def preview(layout: int, song: int, seat: str, pool: Pool, user: User):
    uid = ensure_user(user)
    try:
        return await rehearsal_service.get_seat_preview(pool, uid, layout, song, seat)
    except Exception as exc:
        raise stand_map_err(exc) from exc


@router.put("/layouts/{layout}/songs/{song}")
async def update_song(layout: int, song: int, edit: SongEdit, pool: Pool, user: User):
    uid = ensure_user(user)
    try:
        return await rehearsal_service.save_song(pool, uid, layout, song, edit)
    except Exception as exc:
        raise stand_map_err(exc) from exc


@router.post("/layouts/{layout}/songs/{song}/publish")
async def publish(layout: int, song: int, version: int, pool: Pool, user: User):
    uid = ensure_user(user)
    try:
        return await rehearsal_service.publish_song(pool, uid, layout, song, version)
    except Exception as exc:
        raise stand_map_err(exc) from exc


@router.put("/layouts/{layout}/songs/{song}/overview")
async def overview_access(layout: int, song: int, enabled: bool, pool: Pool, user: User):
    uid = ensure_user(user)
    try:
        return await rehearsal_service.set_overview_access(pool, uid, layout, song, enabled)
    except Exception as exc:
        raise stand_map_err(exc) from exc


@router.put("/layouts/{layout}/assignment")
async def assign(layout: int, edit: Assignment, pool: Pool, user: User):
    uid = ensure_user(user)
    try:
        return await rehearsal_service.assign_seat(pool, uid, layout, edit)
    except Exception as exc:
        raise stand_map_err(exc) from exc


@router.delete("/layouts/{layout}/assignment")
async def unassign(layout: int, seat: str, pool: Pool, user: User):
    uid = ensure_user(user)
    try:
        return await rehearsal_service.unassign_seat(pool, uid, layout, seat)
    except Exception as exc:
        raise stand_map_err(exc) from exc


@router.post("/layouts/{layout}/swap-seats")
async def swap_seats(layout: int, req: SwapSeatsRequest, pool: Pool, user: User):
    uid = ensure_user(user)
    try:
        return await rehearsal_service.swap_seats(pool, uid, layout, req)
    except Exception as exc:
        raise stand_map_err(exc) from exc


@router.post("/layouts/{layout}/roster-import")
async def bulk_import_roster(layout: int, payload: RosterBulkImport, pool: Pool, user: User):
    uid = ensure_user(user)
    try:
        return await rehearsal_service.bulk_import_roster(pool, uid, layout, payload)
    except Exception as exc:
        raise stand_map_err(exc) from exc


@router.get("/review/{slug}")
@router.get("/review/{slug}/{song}")
async def review(
    slug: str,
    response: Response,
    pool: Pool,
    user: User,
    song: int | None = None,
    overview: bool = False,
):
    response.headers["Cache-Control"] = "private, no-store"
    uid = ensure_user(user)
    try:
        return await rehearsal_service.get_student_review(pool, uid, slug, song, overview)
    except Exception as exc:
        raise stand_map_err(exc) from exc


@router.post("/layouts/{layout}/import-green")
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
        return await rehearsal_service.import_green_bundle(
            pool, uid, layout, files, commit=commit, pilot=pilot
        )
    except Exception as exc:
        raise stand_map_err(exc) from exc


@router.put("/layouts/{layout}/song-order")
async def order_songs(layout: int, order: SongOrder, pool: Pool, user: User):
    uid = ensure_user(user)
    try:
        return await rehearsal_service.reorder_songs(pool, uid, layout, order)
    except Exception as exc:
        raise stand_map_err(exc) from exc
