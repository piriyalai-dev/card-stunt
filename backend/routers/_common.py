"""ตัวช่วยร่วมของ routers — map domain exception → HTTP + ดึง user_id."""
import asyncpg
from fastapi import HTTPException

from core.exceptions import (
    NotFoundError, ForbiddenError, ValidationError, ConflictError,
    ServiceUnavailableError, PayloadTooLargeError, RateLimitError,
)
from core.rbac import require_event_permission, require_permission


def map_err(e: Exception) -> HTTPException:
    if isinstance(e, NotFoundError):
        return HTTPException(status_code=404, detail=str(e))
    if isinstance(e, ForbiddenError):
        return HTTPException(status_code=403, detail=str(e))
    if isinstance(e, (ValidationError,)):
        return HTTPException(status_code=400, detail=str(e))
    if isinstance(e, ConflictError):
        return HTTPException(status_code=409, detail=str(e))
    if isinstance(e, PayloadTooLargeError):
        return HTTPException(status_code=413, detail=str(e))
    if isinstance(e, RateLimitError):
        return HTTPException(status_code=429, detail=str(e))
    if isinstance(e, ServiceUnavailableError):
        return HTTPException(status_code=503, detail=str(e))
    return HTTPException(status_code=500, detail=f"เกิดข้อผิดพลาด: {e}")


def ensure_user(user_ctx: dict) -> int:
    """ดึง user_id หรือ raise 401 — internal read ทั้งหมดใช้ตัวนี้."""
    uid = user_ctx.get("user_id")
    if not uid:
        raise HTTPException(status_code=401, detail="ต้องเข้าสู่ระบบ")
    return int(uid)


async def require_event_view(pool: asyncpg.Pool, user_id: int, event_id: int, perm: str) -> None:
    """เช็กสิทธิ์อ่านแบบ per-event (GET ฝั่ง admin/studio) — student/ไม่ใช่ member → 403."""
    async with pool.acquire() as conn:
        try:
            await require_event_permission(conn, user_id, event_id, perm)
        except ForbiddenError as e:
            raise HTTPException(status_code=403, detail=str(e))


async def require_stunt_view(pool: asyncpg.Pool, user_id: int, stunt_id: int, perm: str) -> None:
    """resolve event_id จาก stunt แล้วเช็กสิทธิ์อ่าน."""
    async with pool.acquire() as conn:
        event_id = await conn.fetchval(
            "SELECT event_id FROM stunts WHERE id = $1 AND deleted_at IS NULL", stunt_id,
        )
        if event_id is None:
            raise HTTPException(status_code=404, detail="ไม่พบ stunt")
        try:
            await require_event_permission(conn, user_id, event_id, perm)
        except ForbiddenError as e:
            raise HTTPException(status_code=403, detail=str(e))


async def require_roster_view(pool: asyncpg.Pool, user_id: int, roster_id: int, perm: str) -> None:
    """resolve event_id จาก roster แล้วเช็กสิทธิ์อ่าน."""
    async with pool.acquire() as conn:
        event_id = await conn.fetchval(
            "SELECT event_id FROM seat_rosters WHERE id = $1 AND deleted_at IS NULL", roster_id,
        )
        if event_id is None:
            raise HTTPException(status_code=404, detail="ไม่พบ roster")
        try:
            await require_event_permission(conn, user_id, event_id, perm)
        except ForbiddenError as e:
            raise HTTPException(status_code=403, detail=str(e))


async def require_stand_view(pool: asyncpg.Pool, user_id: int, stand_id: int, perm: str) -> None:
    """resolve event_id จาก stand แล้วเช็กสิทธิ์อ่าน."""
    async with pool.acquire() as conn:
        event_id = await conn.fetchval(
            "SELECT event_id FROM stands WHERE id = $1 AND deleted_at IS NULL", stand_id,
        )
        if event_id is None:
            raise HTTPException(status_code=404, detail="ไม่พบ stand")
        try:
            await require_event_permission(conn, user_id, event_id, perm)
        except ForbiddenError as e:
            raise HTTPException(status_code=403, detail=str(e))


async def _resolve_event(pool, sql: str, ident: int, not_found: str) -> int:
    async with pool.acquire() as conn:
        event_id = await conn.fetchval(sql, ident)
        if event_id is None:
            raise HTTPException(status_code=404, detail=not_found)
        return event_id


async def _check_event(pool, user_id: int, event_id: int, perm: str) -> None:
    async with pool.acquire() as conn:
        try:
            await require_event_permission(conn, user_id, event_id, perm)
        except ForbiddenError as e:
            raise HTTPException(status_code=403, detail=str(e))


async def require_frame_view(pool, user_id: int, frame_id: int, perm: str) -> None:
    eid = await _resolve_event(
        pool, "SELECT s.event_id FROM frames f JOIN sections s ON s.id = f.section_id"
        " WHERE f.id = $1 AND f.deleted_at IS NULL", frame_id, "ไม่พบเฟรม")
    await _check_event(pool, user_id, eid, perm)


async def require_track_view(pool, user_id: int, track_id: int, perm: str) -> None:
    eid = await _resolve_event(
        pool, "SELECT s.event_id FROM action_tracks t JOIN sections s ON s.id = t.section_id"
        " WHERE t.id = $1", track_id, "ไม่พบแทร็กท่า")
    await _check_event(pool, user_id, eid, perm)


async def require_clip_view(pool, user_id: int, clip_id: int, perm: str) -> None:
    eid = await _resolve_event(
        pool, "SELECT s.event_id FROM action_clips c JOIN action_tracks t ON t.id = c.track_id"
        " JOIN sections s ON s.id = t.section_id WHERE c.id = $1", clip_id, "ไม่พบคลิปท่า")
    await _check_event(pool, user_id, eid, perm)


async def require_lyric_view(pool, user_id: int, lyric_id: int, perm: str) -> None:
    eid = await _resolve_event(
        pool, "SELECT s.event_id FROM lyric_clips l JOIN sections s ON s.id = l.section_id"
        " WHERE l.id = $1", lyric_id, "ไม่พบคำร้อง")
    await _check_event(pool, user_id, eid, perm)


async def require_action_view(pool: asyncpg.Pool, user_id: int, action_id: int, perm: str) -> None:
    """resolve event_id จาก action แล้วเช็กสิทธิ์อ่าน."""
    async with pool.acquire() as conn:
        event_id = await conn.fetchval(
            "SELECT event_id FROM actions WHERE id = $1 AND deleted_at IS NULL", action_id,
        )
        if event_id is None:
            raise HTTPException(status_code=404, detail="ไม่พบท่าทาง")
        try:
            await require_event_permission(conn, user_id, event_id, perm)
        except ForbiddenError as e:
            raise HTTPException(status_code=403, detail=str(e))


async def require_prop_view(pool: asyncpg.Pool, user_id: int, prop_id: int, perm: str) -> None:
    """resolve event_id จาก prop แล้วเช็กสิทธิ์อ่าน."""
    async with pool.acquire() as conn:
        event_id = await conn.fetchval(
            "SELECT event_id FROM props WHERE id = $1 AND deleted_at IS NULL", prop_id,
        )
        if event_id is None:
            raise HTTPException(status_code=404, detail="ไม่พบอุปกรณ์")
        try:
            await require_event_permission(conn, user_id, event_id, perm)
        except ForbiddenError as e:
            raise HTTPException(status_code=403, detail=str(e))


async def require_section_view(pool: asyncpg.Pool, user_id: int, section_id: int, perm: str) -> None:
    """resolve event_id จาก section แล้วเช็กสิทธิ์อ่าน."""
    async with pool.acquire() as conn:
        event_id = await conn.fetchval(
            "SELECT event_id FROM sections WHERE id = $1 AND deleted_at IS NULL", section_id,
        )
        if event_id is None:
            raise HTTPException(status_code=404, detail="ไม่พบ section")
        try:
            await require_event_permission(conn, user_id, event_id, perm)
        except ForbiddenError as e:
            raise HTTPException(status_code=403, detail=str(e))


async def require_palette_view(pool: asyncpg.Pool, user_id: int, palette_id: int, perm: str) -> None:
    """resolve event_id จาก palette แล้วเช็กสิทธิ์อ่าน (palette กลาง = role check)."""
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            "SELECT event_id FROM palettes WHERE id = $1 AND deleted_at IS NULL", palette_id,
        )
        if row is None:
            raise HTTPException(status_code=404, detail="ไม่พบ palette")
        try:
            if row["event_id"] is None:
                # palette กลาง (ไม่ผูก event) — non-student ผ่าน (role check)
                await require_permission(conn, user_id, perm)
            else:
                await require_event_permission(conn, user_id, row["event_id"], perm)
        except ForbiddenError as e:
            raise HTTPException(status_code=403, detail=str(e))
