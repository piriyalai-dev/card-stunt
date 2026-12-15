import asyncpg
from fastapi import APIRouter, Depends, Query, Response

from core.dependencies import get_current_user, get_db_pool
from models.attendance_schemas import AttendanceDetail, AttendanceNetworkHistory, AttendanceRound, AttendanceRounds
from routers._common import ensure_user, map_err
from services import attendance_service

router = APIRouter(prefix="/events/{event_id}/attendance", tags=["Attendance"])


@router.get("/rounds", response_model=AttendanceRounds)
async def list_rounds(
    event_id: int, response: Response, before: int | None = Query(None, gt=0),
    user: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool),
) -> dict:
    response.headers["Cache-Control"] = "private, no-store"
    try:
        return await attendance_service.list_rounds(pool, ensure_user(user), event_id, before)
    except Exception as exc:
        raise map_err(exc)


@router.post("/rounds", status_code=201, response_model=AttendanceRound)
async def start_round(
    event_id: int, user: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool),
) -> dict:
    try:
        return await attendance_service.start_round(pool, ensure_user(user), event_id)
    except Exception as exc:
        raise map_err(exc)


@router.post("/rounds/{round_id}/stop", response_model=AttendanceRound)
async def stop_round(
    event_id: int, round_id: int,
    user: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool),
) -> dict:
    try:
        return await attendance_service.stop_round(pool, ensure_user(user), event_id, round_id)
    except Exception as exc:
        raise map_err(exc)


@router.get("/rounds/{round_id}", response_model=AttendanceDetail)
async def round_detail(
    event_id: int, round_id: int, response: Response,
    user: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool),
) -> dict:
    response.headers["Cache-Control"] = "private, no-store"
    try:
        return await attendance_service.round_detail(pool, ensure_user(user), event_id, round_id)
    except Exception as exc:
        raise map_err(exc)


# Deletion returns no response body.
@router.delete("/rounds/{round_id}", status_code=204)
async def delete_round(
    event_id: int, round_id: int,
    user: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool),
) -> Response:
    try:
        await attendance_service.delete_round(pool, ensure_user(user), event_id, round_id)
    except Exception as exc:
        raise map_err(exc)
    return Response(status_code=204)


# Binary Excel download.
@router.get("/rounds/{round_id}/export", response_class=Response)
async def export_round(
    event_id: int, round_id: int,
    user: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool),
) -> Response:
    try:
        content = await attendance_service.export_round(pool, ensure_user(user), event_id, round_id)
    except Exception as exc:
        raise map_err(exc)
    return Response(
        content, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Cache-Control": "private, no-store",
            "Content-Disposition": f'attachment; filename="attendance-{event_id}-round-{round_id}.xlsx"',
        },
    )


@router.get("/rounds/{round_id}/members/{roster_id}/network", response_model=AttendanceNetworkHistory)
async def network_history(
    event_id: int, round_id: int, roster_id: int, response: Response, before: int | None = Query(None, gt=0),
    user: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool),
) -> dict:
    response.headers["Cache-Control"] = "private, no-store"
    try:
        return await attendance_service.network_history(pool, ensure_user(user), event_id, round_id, roster_id, before)
    except Exception as exc:
        raise map_err(exc)
