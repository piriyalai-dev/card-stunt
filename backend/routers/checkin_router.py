"""Real check-in routes.

Every handler passes the authenticated session user id to the service. The
service checks the round snapshot, scope and version inside a transaction.
"""
from uuid import UUID, uuid4

import asyncpg
from fastapi import APIRouter, Depends, Response

from core.dependencies import get_current_user, get_db_pool
from core.rbac import require_event_permission
from models.checkin_schemas import (
    CheckinRoundCreate,
    CheckinScopeGrant,
    CoverageAssignCommand,
    CoverageTransitionCommand,
    OwnerReturnCommand,
    RoomResultCommand,
    RoomRosterSyncOut,
    SeatResultCommand,
    SkipCheckinCommand,
    SubmissionCommand,
)
from routers._common import ensure_user, map_err
from services.checkin import room_roster, service, snapshot

router = APIRouter(prefix="/events/{event_id}/checkin", tags=["Check-in"])


async def _require_staff(pool, uid: int, event_id: int, perm: str = "VIEW_ROSTERS") -> None:
    async with pool.acquire() as conn:
        await require_event_permission(conn, uid, event_id, perm)


async def _require_event_exists(conn, event_id: int) -> None:
    if not await conn.fetchval("SELECT 1 FROM events WHERE id=$1 AND deleted_at IS NULL", event_id):
        from core.exceptions import NotFoundError
        raise NotFoundError("ไม่พบงาน")


@router.get("/rounds")
async def list_rounds(
    event_id: int, response: Response,
    user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool),
):
    response.headers["Cache-Control"] = "private, no-store"
    uid = ensure_user(user_ctx)
    try:
        await _require_staff(pool, uid, event_id)
        return await service.list_rounds(pool, uid, event_id)
    except Exception as e:
        raise map_err(e)


@router.post("/rounds", status_code=201)
async def create_round(
    event_id: int, req: CheckinRoundCreate,
    user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool),
):
    uid = ensure_user(user_ctx)
    try:
        await _require_staff(pool, uid, event_id, "CONTROL_LIVE")
        async with pool.acquire() as conn:
            await _require_event_exists(conn, event_id)
            snap = await snapshot.build_snapshot(conn, event_id)
            by_pv, by_code = await snapshot.user_map(conn) if snap["people"] else ({}, {})
        students = await room_roster.load_room_students(person["room"] for person in snap["people"])
        additions = room_roster.additional_people(snap["people"], students, by_pv, by_code)
        room_roster.apply_student_numbers(snap["people"], students, by_pv, by_code)
        snap["people"].extend(additions)
        async with pool.acquire() as conn, conn.transaction():
            await _require_event_exists(conn, event_id)
            field_run_id = snap["field_run_id"]
            period_key = req.period_key or (
                f"run:{field_run_id}" if field_run_id else f"round:{uuid4()}"
            )
            round_id = await service.create_round(
                conn, uid, event_id, req.name, period_key,
                snap["seats"], snap["people"],
                meta=snap["meta"], field_run_id=field_run_id, mode=req.mode,
            )
        return {"id": round_id, "name": req.name.strip(), "warnings": snap["warnings"]}
    except Exception as e:
        raise map_err(e)


@router.post("/rounds/{round_id}/sync-room-roster", response_model=RoomRosterSyncOut)
async def sync_room_roster(
    event_id: int, round_id: int,
    user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool),
):
    try:
        uid = ensure_user(user_ctx)
        await _require_staff(pool, uid, event_id, "CONTROL_LIVE")
        return await service.sync_round_room_roster(pool, uid, event_id, round_id)
    except Exception as e:
        raise map_err(e)


@router.get("/rounds/{round_id}")
async def get_round(
    event_id: int, round_id: int, response: Response,
    user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool),
):
    response.headers["Cache-Control"] = "private, no-store"
    uid = ensure_user(user_ctx)
    try:
        await _require_staff(pool, uid, event_id)
        return await service.get_round_detail(pool, uid, event_id, round_id)
    except Exception as e:
        raise map_err(e)


@router.post("/rounds/{round_id}/open")
async def open_round(
    event_id: int, round_id: int,
    user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool),
):
    uid = ensure_user(user_ctx)
    try:
        await _require_staff(pool, uid, event_id, "CONTROL_LIVE")
        async with pool.acquire() as conn, conn.transaction():
            await service.open_round(conn, uid, event_id, round_id)
        return {"ok": True}
    except Exception as e:
        raise map_err(e)


@router.post("/rounds/{round_id}/skip-checkin")
async def skip_checkin(
    event_id: int, round_id: int, req: SkipCheckinCommand,
    user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool),
):
    uid = ensure_user(user_ctx)
    try:
        await _require_staff(pool, uid, event_id, "CONTROL_LIVE")
        async with pool.acquire() as conn, conn.transaction():
            await service.skip_checkin(conn, uid, event_id, round_id, req.request_id)
        return {"ok": True}
    except Exception as e:
        raise map_err(e)


@router.post("/rounds/{round_id}/release")
async def release_round(
    event_id: int, round_id: int,
    user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool),
):
    uid = ensure_user(user_ctx)
    try:
        await _require_staff(pool, uid, event_id, "CONTROL_LIVE")
        async with pool.acquire() as conn, conn.transaction():
            await service.release_round(conn, uid, event_id, round_id)
        return {"ok": True}
    except Exception as e:
        raise map_err(e)


@router.post("/rounds/{round_id}/close")
async def close_round(
    event_id: int, round_id: int,
    user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool),
):
    uid = ensure_user(user_ctx)
    try:
        await _require_staff(pool, uid, event_id, "CONTROL_LIVE")
        async with pool.acquire() as conn, conn.transaction():
            await service.close_round(conn, uid, event_id, round_id)
        return {"ok": True}
    except Exception as e:
        raise map_err(e)


@router.delete("/rounds/{round_id}")
async def delete_round(
    event_id: int, round_id: int,
    user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool),
):
    uid = ensure_user(user_ctx)
    try:
        await _require_staff(pool, uid, event_id, "CONTROL_LIVE")
        async with pool.acquire() as conn, conn.transaction():
            await service.delete_round(conn, uid, event_id, round_id)
        return {"ok": True}
    except Exception as e:
        raise map_err(e)


@router.post("/rounds/{round_id}/scopes", status_code=201)
async def grant_scope(
    event_id: int, round_id: int, req: CheckinScopeGrant,
    user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool),
):
    uid = ensure_user(user_ctx)
    try:
        await _require_staff(pool, uid, event_id)
        async with pool.acquire() as conn, conn.transaction():
            await service.grant_scope(
                conn, uid, event_id, round_id, req.user_id, req.kind,
                req.scope_key, req.can_release,
            )
        return {"ok": True}
    except Exception as e:
        raise map_err(e)


@router.get("/rounds/{round_id}/scopes")
async def list_scopes(
    event_id: int, round_id: int, response: Response,
    user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool),
):
    response.headers["Cache-Control"] = "private, no-store"
    uid = ensure_user(user_ctx)
    try:
        await _require_staff(pool, uid, event_id)
        async with pool.acquire() as conn:
            return await service.list_scopes(conn, uid, event_id, round_id)
    except Exception as e:
        raise map_err(e)


@router.delete("/rounds/{round_id}/scopes")
async def revoke_scope(
    event_id: int, round_id: int, user_id: int, kind: str, scope_key: str = "",
    user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool),
):
    uid = ensure_user(user_ctx)
    try:
        await _require_staff(pool, uid, event_id)
        async with pool.acquire() as conn, conn.transaction():
            await service.revoke_scope(conn, uid, event_id, round_id, user_id, kind, scope_key)
        return {"ok": True}
    except Exception as e:
        raise map_err(e)


@router.post("/rounds/{round_id}/results/room")
async def record_room_result(
    event_id: int, round_id: int, req: RoomResultCommand,
    user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool),
):
    uid = ensure_user(user_ctx)
    try:
        await _require_staff(pool, uid, event_id)
        async with pool.acquire() as conn, conn.transaction():
            revision = await service.record_room_result(
                conn, uid, event_id, round_id, req.person_key, req.status,
                req.activity, req.expected_revision, req.request_id, req.reason,
                offline_replay=req.offline_replay,
            )
        return {"revision": revision}
    except Exception as e:
        raise map_err(e)


@router.post("/rounds/{round_id}/results/seat")
async def record_seat_result(
    event_id: int, round_id: int, req: SeatResultCommand,
    user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool),
):
    uid = ensure_user(user_ctx)
    try:
        await _require_staff(pool, uid, event_id)
        async with pool.acquire() as conn, conn.transaction():
            revision = await service.record_seat_result(
                conn, uid, event_id, round_id, req.seat_key, req.result,
                req.expected_revision, req.request_id, req.reason,
                offline_replay=req.offline_replay,
            )
        return {"revision": revision}
    except Exception as e:
        raise map_err(e)


@router.post("/rounds/{round_id}/submissions")
async def submit_scope(
    event_id: int, round_id: int, req: SubmissionCommand,
    user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool),
):
    uid = ensure_user(user_ctx)
    try:
        await _require_staff(pool, uid, event_id)
        async with pool.acquire() as conn, conn.transaction():
            return await service.submit_scope(
                conn, uid, event_id, round_id, req.kind, req.scope_key,
                req.action, req.request_id,
            )
    except Exception as e:
        raise map_err(e)


@router.post("/rounds/{round_id}/coverages", status_code=201)
async def assign_coverage(
    event_id: int, round_id: int, req: CoverageAssignCommand,
    user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool),
):
    uid = ensure_user(user_ctx)
    try:
        await _require_staff(pool, uid, event_id)
        async with pool.acquire() as conn, conn.transaction():
            cid = await service.assign_coverage(
                conn, uid, event_id, round_id, req.seat_key, req.substitute_key,
                req.expected_version, req.request_id,
            )
        return {"id": str(cid)}
    except Exception as e:
        raise map_err(e)


@router.post("/rounds/{round_id}/coverages/{coverage_id}/transition")
async def transition_coverage(
    event_id: int, round_id: int, coverage_id: UUID, req: CoverageTransitionCommand,
    user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool),
):
    uid = ensure_user(user_ctx)
    try:
        await _require_staff(pool, uid, event_id)
        async with pool.acquire() as conn, conn.transaction():
            await service.transition_coverage(
                conn, uid, event_id, round_id, coverage_id, req.action,
                req.expected_version, req.request_id, req.reason,
            )
        return {"ok": True}
    except Exception as e:
        raise map_err(e)


@router.post("/rounds/{round_id}/return-owner")
async def return_owner(
    event_id: int, round_id: int, req: OwnerReturnCommand,
    user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool),
):
    uid = ensure_user(user_ctx)
    try:
        await _require_staff(pool, uid, event_id)
        async with pool.acquire() as conn, conn.transaction():
            revision = await service.return_owner(
                conn, uid, event_id, round_id, req.seat_key,
                req.expected_revision, req.expected_version, req.request_id, req.reason,
            )
        return {"revision": revision}
    except Exception as e:
        raise map_err(e)


@router.get("/rounds/{round_id}/summary")
async def summary(
    event_id: int, round_id: int, response: Response,
    user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool),
):
    response.headers["Cache-Control"] = "private, no-store"
    uid = ensure_user(user_ctx)
    try:
        await _require_staff(pool, uid, event_id)
        async with pool.acquire() as conn:
            return await service.get_summary(conn, uid, event_id, round_id)
    except Exception as e:
        raise map_err(e)
