"""🎤 Cheering live — สตาฟเลือก section/frame ระหว่างซ้อม → broadcast ให้ viewer (SSE)."""
import asyncpg

from core.cheering import assert_cheering_event
from core.exceptions import NotFoundError, ValidationError
from core.live_stream import hub
from core.rbac import require_event_permission


def _payload(section_id, frame_index, is_active, published_version) -> dict:
    return {
        "mode": "cheering",
        "section_id": section_id,
        "frame_index": frame_index,
        "is_active": is_active,
        "published_version": published_version,
    }


async def set_state(pool: asyncpg.Pool, actor_id: int, event_id: int,
                    section_id, frame_index: int, is_active: bool) -> dict:
    async with pool.acquire() as conn:
        async with conn.transaction():
            await require_event_permission(conn, actor_id, event_id, "CONTROL_LIVE")
            await assert_cheering_event(conn, event_id)
            if section_id is not None:
                ok = await conn.fetchval(
                    "SELECT 1 FROM sections WHERE id = $1 AND event_id = $2 AND deleted_at IS NULL",
                    section_id, event_id,
                )
                if not ok:
                    raise ValidationError("section ไม่อยู่ใน event นี้")
            await conn.execute(
                "INSERT INTO cheering_live (event_id, section_id, frame_index, is_active, updated_by, updated_at)"
                " VALUES ($1,$2,$3,$4,$5,NOW())"
                " ON CONFLICT (event_id) DO UPDATE SET section_id = EXCLUDED.section_id,"
                " frame_index = EXCLUDED.frame_index, is_active = EXCLUDED.is_active,"
                " updated_by = EXCLUDED.updated_by, updated_at = NOW()",
                event_id, section_id, max(0, int(frame_index)), is_active, actor_id,
            )
            pv = await conn.fetchval("SELECT published_version FROM events WHERE id = $1", event_id)
    payload = _payload(section_id, max(0, int(frame_index)), is_active, pv)
    await hub.publish(event_id, payload)
    return payload


async def get_state(conn: asyncpg.Connection, event_id: int) -> dict:
    pv = await conn.fetchval("SELECT published_version FROM events WHERE id = $1", event_id)
    if pv is None:
        raise NotFoundError("ไม่พบ event")
    row = await conn.fetchrow(
        "SELECT section_id, frame_index, is_active FROM cheering_live WHERE event_id = $1", event_id,
    )
    if not row:
        return _payload(None, 0, False, pv)
    return _payload(row["section_id"], row["frame_index"], row["is_active"], pv)


async def get_state_for_event(pool: asyncpg.Pool, event_id: int) -> dict:
    async with pool.acquire() as conn:
        return await get_state(conn, event_id)
