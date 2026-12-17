"""ตัวช่วยร่วมของ routers — map domain exception → HTTP + ดึง user_id."""
import asyncpg
from fastapi import HTTPException

from core.exceptions import (
    NotFoundError, ForbiddenError, ValidationError, ConflictError,
    ServiceUnavailableError, PayloadTooLargeError, RateLimitError,
)
from core.rbac import require_event_permission, require_permission


def map_err(e: Exception) -> HTTPException:
    if isinstance(e, asyncpg.RaiseError) and e.message == "PIXEL_FIELD_LOCKED":
        return HTTPException(status_code=409, detail={
            "code": "FIELD_RUN_LOCKED", "message": "งานนี้ยังไม่อนุญาตให้แก้ไข กรุณาตรวจรอบสนามอีกครั้ง",
        })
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
