import asyncpg

from core.exceptions import NotFoundError, ValidationError
from core.logger import AuditLogger
from core.live_stream import hub
from services.field_runs_service import lock_content
from core.rbac import require_event_permission


_LIVE_FIELDS = (
    "id, slug, live_stunt_id, live_is_active, live_viewer_locked, published_version, live_seq"
)


async def get_live_state_for_control(pool: asyncpg.Pool, actor_id: int, event_id: int) -> dict:
    """เหมือน `get_live_state` แต่บังคับสิทธิ์ CONTROL_LIVE แบบ per-event (สำหรับหน้า admin)"""
    async with pool.acquire() as conn:
        await require_event_permission(conn, actor_id, event_id, "CONTROL_LIVE")
    return await get_live_state(pool, event_id)


async def get_live_state(pool: asyncpg.Pool, event_id: int) -> dict:
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            f"SELECT {_LIVE_FIELDS} FROM events"
            " WHERE id = $1 AND deleted_at IS NULL", event_id,
        )
        if not row:
            raise NotFoundError("ไม่พบ event")
        return await _state(conn, row)


def _viewer_payload(s: dict) -> dict:
    """payload ที่ PUBLISH ลง Redis สำหรับนักเรียน — ตัด stunt_ids/event_id/slug (ไม่เปิดเผยโครงคิว)."""
    return {
        "current_stunt_id": s["current_stunt_id"],
        "current_index": s["current_index"],
        "total": s["total"],
        "published_version": s["published_version"],
        "is_active": s["is_active"],
        "viewer_locked": s["viewer_locked"],
        "live_seq": s.get("live_seq", 0),
    }


async def get_live_state_viewer(pool: asyncpg.Pool, event_id: int) -> dict:
    """live state สำหรับนักเรียน — payload เดียวกับที่ PUBLISH ลง Redis."""
    s = await get_live_state(pool, event_id)
    return _viewer_payload(s)


async def _state(conn: asyncpg.Connection, event_row: asyncpg.Record) -> dict:
    # คิวแสดง = live_queue (ไม่ใช่ order_index ของคลังฉาก)
    stunts = await conn.fetch(
        "SELECT s.id FROM live_queue q JOIN stunts s ON s.id = q.stunt_id"
        " WHERE q.event_id = $1 AND s.deleted_at IS NULL AND s.status = 'published'"
        " ORDER BY q.position",
        event_row["id"],
    )
    ids = [s["id"] for s in stunts]
    idx = ids.index(event_row["live_stunt_id"]) if event_row["live_stunt_id"] in ids else None
    return {
        "event_id": event_row["id"],
        "slug": event_row["slug"],
        "current_stunt_id": event_row["live_stunt_id"],
        "current_index": idx,
        "total": len(ids),
        "published_version": event_row["published_version"],
        "is_active": event_row["live_is_active"],
        "viewer_locked": event_row["live_viewer_locked"],
        "live_seq": event_row["live_seq"],
        "stunt_ids": ids,
    }


async def advance(pool: asyncpg.Pool, actor_id: int, event_id: int, action: str, stunt_id: int | None = None) -> dict:
    """next/prev/goto — เฉพาะ stunt ที่ published เท่านั้น · update live + PUBLISH ลง Redis."""
    async with pool.acquire() as conn:
        async with conn.transaction():
            await require_event_permission(conn, actor_id, event_id, "CONTROL_LIVE")
            await lock_content(conn, event_id, legacy_only=True)
            row = await conn.fetchrow(
                "SELECT live_stunt_id FROM events WHERE id = $1 AND deleted_at IS NULL FOR UPDATE", event_id,
            )
            if not row:
                raise NotFoundError("ไม่พบ event")
            ids = [
                s["id"] for s in await conn.fetch(
                    "SELECT s.id FROM live_queue q JOIN stunts s ON s.id = q.stunt_id"
                    " WHERE q.event_id = $1 AND s.deleted_at IS NULL AND s.status = 'published'"
                    " ORDER BY q.position", event_id,
                )
            ]
            if not ids:
                raise ValidationError("ยังไม่มี stunt ที่ published")

            current = row["live_stunt_id"]
            if action == "goto":
                if stunt_id not in ids:
                    raise ValidationError("stunt ไม่ได้อยู่ในคิว published")
                nxt = stunt_id
            elif action == "next":
                idx = ids.index(current) if current in ids else -1
                nxt = ids[(idx + 1) % len(ids)]
            elif action == "prev":
                idx = ids.index(current) if current in ids else 0
                nxt = ids[(idx - 1) % len(ids)]
            else:
                raise ValidationError("action ต้องเป็น next/prev/goto")

            await conn.execute(
                "UPDATE events SET live_stunt_id = $1, live_is_active = TRUE, live_updated_at = NOW(),"
                " live_updated_by = $2, updated_at = NOW() WHERE id = $3",
                nxt, actor_id, event_id,
            )
            await AuditLogger("live").log(
                conn, "ADVANCE_LIVE", str(actor_id), "web",
                user_id=actor_id, entity_type="event", entity_id=str(event_id),
                new_values={"action": action, "to_stunt": nxt},
            )
            fresh = await conn.fetchrow(
                f"SELECT {_LIVE_FIELDS} FROM events"
                " WHERE id = $1", event_id,
            )
            state = await _state(conn, fresh)

    # PUBLISH หลัง commit — payload สำหรับนักเรียน (ตัดโครงคิว)
    await hub.publish(event_id, _viewer_payload(state))
    return state


async def set_viewer_lock(pool: asyncpg.Pool, actor_id: int, event_id: int, locked: bool) -> dict:
    async with pool.acquire() as conn:
        async with conn.transaction():
            await require_event_permission(conn, actor_id, event_id, "CONTROL_LIVE")
            await lock_content(conn, event_id, legacy_only=True)
            row = await conn.fetchrow(
                f"SELECT {_LIVE_FIELDS} FROM events WHERE id = $1 AND deleted_at IS NULL FOR UPDATE",
                event_id,
            )
            if row is None:
                raise NotFoundError("ไม่พบ event")
            state = await _state(conn, row)
            if locked and (not state["is_active"] or state["current_index"] is None):
                raise ValidationError("เลือกแสดงฉากสดก่อนล็อกหน้าจอผู้ชม")
            if state["viewer_locked"] != locked:
                fresh = await conn.fetchrow(
                    "UPDATE events SET live_viewer_locked = $1, live_updated_at = NOW(),"
                    f" live_updated_by = $2, updated_at = NOW() WHERE id = $3 RETURNING {_LIVE_FIELDS}",
                    locked, actor_id, event_id,
                )
                await AuditLogger("live").log(
                    conn, "SET_LIVE_VIEWER_LOCK", str(actor_id), "web",
                    user_id=actor_id, entity_type="event", entity_id=str(event_id),
                    old_values={"viewer_locked": state["viewer_locked"]},
                    new_values={"viewer_locked": locked},
                )
                state = await _state(conn, fresh)

    await hub.publish(event_id, _viewer_payload(state))
    return state
