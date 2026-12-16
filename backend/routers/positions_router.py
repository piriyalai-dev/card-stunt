"""📍 ตำแหน่ง/ฝ่าย — global CRUD + ผูกคนราย event + export Excel + swap สำรอง↔ขึ้นนั่ง"""
from urllib.parse import quote

import asyncpg
from fastapi import APIRouter, Depends, Query, Response

from core.dependencies import get_current_user, get_db_pool
from models.position_schemas import (
    EventPositionOut, PositionCreate, PositionExportRequest, PositionMemberAdd,
    PositionMemberOut, PositionOut, PositionStateOut, PositionSwapRequest,
    PositionUpdate, StudentPositionsUpdate,
)
from routers._common import ensure_user, map_err
from services import positions_service

router = APIRouter(prefix="/positions", tags=["Positions"])
event_router = APIRouter(prefix="/events/{event_id}/positions", tags=["Event Positions"])
student_router = APIRouter(prefix="/events/{event_id}/students", tags=["Event Students"])

_XLSX_MEDIA = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


# ── global positions CRUD ───────────────────────────────────────────

@router.get("", response_model=list[EventPositionOut])
async def list_positions(
    user_ctx: dict = Depends(get_current_user),
    pool: asyncpg.Pool = Depends(get_db_pool),
):
    uid = ensure_user(user_ctx)
    try:
        return await positions_service.list_positions(pool, uid)
    except Exception as e:
        raise map_err(e)


@router.post("", response_model=PositionOut, status_code=201)
async def create_position(
    req: PositionCreate,
    user_ctx: dict = Depends(get_current_user),
    pool: asyncpg.Pool = Depends(get_db_pool),
):
    uid = ensure_user(user_ctx)
    try:
        return await positions_service.create_position(pool, uid, req.model_dump(exclude_unset=True))
    except Exception as e:
        raise map_err(e)


@router.patch("/{position_id}", response_model=PositionOut)
async def update_position(
    position_id: int,
    req: PositionUpdate,
    user_ctx: dict = Depends(get_current_user),
    pool: asyncpg.Pool = Depends(get_db_pool),
):
    uid = ensure_user(user_ctx)
    try:
        return await positions_service.update_position(
            pool, uid, position_id, req.model_dump(exclude_unset=True),
        )
    except Exception as e:
        raise map_err(e)


@router.delete("/{position_id}", response_model=dict)
async def delete_position(
    position_id: int,
    user_ctx: dict = Depends(get_current_user),
    pool: asyncpg.Pool = Depends(get_db_pool),
):
    uid = ensure_user(user_ctx)
    try:
        await positions_service.delete_position(pool, uid, position_id)
        return {"status": "ok"}
    except Exception as e:
        raise map_err(e)


# ── positions ผูกกับ event ──────────────────────────────────────────

@event_router.get("", response_model=list[EventPositionOut])
async def list_event_positions(
    event_id: int,
    user_ctx: dict = Depends(get_current_user),
    pool: asyncpg.Pool = Depends(get_db_pool),
):
    uid = ensure_user(user_ctx)
    try:
        return await positions_service.list_positions(pool, uid, event_id)
    except Exception as e:
        raise map_err(e)


@event_router.get("/state", response_model=PositionStateOut)
async def get_event_position_state(
    event_id: int,
    user_ctx: dict = Depends(get_current_user),
    pool: asyncpg.Pool = Depends(get_db_pool),
):
    uid = ensure_user(user_ctx)
    try:
        return await positions_service.get_state(pool, uid, event_id)
    except Exception as e:
        raise map_err(e)


@event_router.post("/swap", response_model=dict)
async def swap_reserve_seated(
    event_id: int,
    req: PositionSwapRequest,
    user_ctx: dict = Depends(get_current_user),
    pool: asyncpg.Pool = Depends(get_db_pool),
):
    uid = ensure_user(user_ctx)
    try:
        return await positions_service.swap_reserve_seated(
            pool, uid, event_id, req.seated_user_id, req.reserve_user_id,
        )
    except Exception as e:
        raise map_err(e)


@event_router.post("/export")
async def export_positions_xlsx(
    event_id: int,
    req: PositionExportRequest,
    user_ctx: dict = Depends(get_current_user),
    pool: asyncpg.Pool = Depends(get_db_pool),
):
    """สร้าง Excel (ชีตสรุป + ชีตต่อห้อง) — ดาวน์โหลดตรง ไม่ผ่าน ARQ"""
    uid = ensure_user(user_ctx)
    try:
        content, filename, ascii_name = await positions_service.export_positions(
            pool, uid, event_id, req.level, req.fields,
        )
    except Exception as e:
        raise map_err(e)
    headers = {
        "Content-Disposition": (
            f'attachment; filename="{ascii_name}"; '
            f"filename*=UTF-8''{quote(filename)}"
        ),
    }
    return Response(content=content, media_type=_XLSX_MEDIA, headers=headers)


@event_router.post("/export-seat-checklist")
async def export_seat_checklist_xlsx(
    event_id: int,
    stand_id: int = Query(gt=0),
    user_ctx: dict = Depends(get_current_user),
    pool: asyncpg.Pool = Depends(get_db_pool),
) -> Response:
    """ดาวน์โหลดใบเช็กชื่อ Excel แยกชีตตามหลักของแสตน"""
    uid = ensure_user(user_ctx)
    try:
        content = await positions_service.export_seat_checklist(pool, uid, event_id, stand_id)
    except Exception as e:
        raise map_err(e)
    return Response(
        content=content,
        media_type=_XLSX_MEDIA,
        headers={"Content-Disposition": f'attachment; filename="seat-checklist-{stand_id}.xlsx"'},
    )


@event_router.get("/{position_id}/members", response_model=list[PositionMemberOut])
async def list_position_members(
    event_id: int,
    position_id: int,
    q: str | None = Query(None),
    user_ctx: dict = Depends(get_current_user),
    pool: asyncpg.Pool = Depends(get_db_pool),
):
    uid = ensure_user(user_ctx)
    try:
        return await positions_service.list_members(pool, uid, event_id, position_id, q)
    except Exception as e:
        raise map_err(e)


@event_router.post("/{position_id}/members", response_model=PositionMemberOut, status_code=201)
async def add_position_member(
    event_id: int,
    position_id: int,
    req: PositionMemberAdd,
    user_ctx: dict = Depends(get_current_user),
    pool: asyncpg.Pool = Depends(get_db_pool),
):
    uid = ensure_user(user_ctx)
    try:
        return await positions_service.add_member(
            pool, uid, event_id, position_id, req.pirivoice_user_id,
        )
    except Exception as e:
        raise map_err(e)


@event_router.delete("/{position_id}/members/{pirivoice_user_id}", response_model=dict)
async def remove_position_member(
    event_id: int,
    position_id: int,
    pirivoice_user_id: int,
    user_ctx: dict = Depends(get_current_user),
    pool: asyncpg.Pool = Depends(get_db_pool),
):
    uid = ensure_user(user_ctx)
    try:
        await positions_service.remove_member(
            pool, uid, event_id, position_id, pirivoice_user_id,
        )
        return {"status": "ok"}
    except Exception as e:
        raise map_err(e)


# ── bulk set ต่อคน (หน้าห้อง) ──────────────────────────────────────

@student_router.put("/{pirivoice_user_id}/positions", response_model=dict)
async def set_student_positions(
    event_id: int,
    pirivoice_user_id: int,
    req: StudentPositionsUpdate,
    user_ctx: dict = Depends(get_current_user),
    pool: asyncpg.Pool = Depends(get_db_pool),
):
    uid = ensure_user(user_ctx)
    try:
        return await positions_service.set_student_positions(
            pool, uid, event_id, pirivoice_user_id, req.position_ids,
        )
    except Exception as e:
        raise map_err(e)
