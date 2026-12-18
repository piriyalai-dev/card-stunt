import asyncpg

from core.exceptions import NotFoundError, ValidationError
from core.logger import AuditLogger
from core.live_stream import hub
from core import field_stream
from services.field_runs_service import lock_content
from services import dispatch_queue, field_dispatch_service
from core.rbac import require_live_control


_LIVE_FIELDS = (
    "id, slug, live_stunt_id, live_is_active, live_viewer_locked, published_version,"
    " live_seq, field_state"
)


async def get_live_state_for_control(pool: asyncpg.Pool, actor_id: int, event_id: int) -> dict:
    """เหมือน `get_live_state` แต่บังคับสิทธิ์ CONTROL_LIVE แบบ per-event (สำหรับหน้า admin)"""
    async with pool.acquire() as conn, conn.transaction(isolation="repeatable_read", readonly=True):
        await require_live_control(conn, actor_id, event_id)
        return await _read_state(conn, event_id)


async def get_live_state(pool: asyncpg.Pool, event_id: int) -> dict:
    async with pool.acquire() as conn, conn.transaction(isolation="repeatable_read", readonly=True):
        return await _read_state(conn, event_id)


async def _read_state(conn: asyncpg.Connection, event_id: int) -> dict:
    row = await conn.fetchrow(
        f"SELECT {_LIVE_FIELDS} FROM events"
        " WHERE id = $1 AND deleted_at IS NULL AND project_mode='card_stunt'", event_id,
    )
    if not row:
        raise NotFoundError("ไม่พบ event")
    return await _state(conn, row)


def _viewer_payload(s: dict) -> dict:
    """payload ที่ PUBLISH ลง Redis สำหรับนักเรียน — ตัด stunt_ids/event_id/slug (ไม่เปิดเผยโครงคิว)."""
    payload = {
        "current_stunt_id": s["current_stunt_id"],
        "current_index": s["current_index"],
        "total": s["total"],
        "published_version": s["published_version"],
        "is_active": s["is_active"],
        "viewer_locked": s["viewer_locked"],
        "live_seq": s.get("live_seq", 0),
    }
    # Pilot context only — never names, members or queue internals.
    # Explicit nulls for pilot events let reconnecting/closed clients clear stale dispatch state.
    if s.get("field_state") not in (None, "legacy"):
        for key in ("run", "dispatch", "run_revision", "release", "ordinal", "next"):
            payload[key] = s.get(key)
    return payload


async def get_live_state_viewer(pool: asyncpg.Pool, event_id: int) -> dict:
    """live state สำหรับนักเรียน — payload เดียวกับที่ PUBLISH ลง Redis."""
    s = await get_live_state(pool, event_id)
    return _viewer_payload(s)


async def _state(conn: asyncpg.Connection, event_row: asyncpg.Record) -> dict:
    # คิวแสดง = live_queue (ไม่ใช่ order_index ของคลังฉาก)
    ids = await dispatch_queue.dispatchable_ids(conn, event_row["id"])
    idx = ids.index(event_row["live_stunt_id"]) if event_row["live_stunt_id"] in ids else None
    field_state = event_row["field_state"] if "field_state" in event_row.keys() else "legacy"
    run = None
    dispatch = None
    if field_state != "legacy":
        run = await conn.fetchrow("""
            SELECT run_id, revision, release_id FROM field_runs
            WHERE event_id=$1 AND ended_at IS NULL AND deleted_at IS NULL
        """, event_row["id"])
        if run is not None:
            dispatch = await conn.fetchrow("""
                SELECT dispatch_id, ordinal, stunt_id, release_id, run_revision
                FROM dispatches
                WHERE event_id=$1 AND run_id=$2 AND closed_at IS NULL AND deleted_at IS NULL
            """, event_row["id"], run["run_id"])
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
        "field_state": field_state,
        "run": str(run["run_id"]) if run is not None else None,
        "dispatch": str(dispatch["dispatch_id"]) if dispatch is not None else None,
        "run_revision": int(dispatch["run_revision"]) if dispatch is not None else (
            int(run["revision"]) if run is not None else None
        ),
        "release": str(dispatch["release_id"] if dispatch is not None else run["release_id"])
        if (dispatch is not None or run is not None) else None,
        "ordinal": int(dispatch["ordinal"]) if dispatch is not None else None,
        "next": ids[idx + 1] if (dispatch is not None and idx is not None
                                and idx + 1 < len(ids)) else None,
    }


async def advance(
    pool: asyncpg.Pool, actor_id: int, event_id: int, action: str, stunt_id: int | None = None,
    *, request_id=None, expected_dispatch=None, expected_dispatch_provided: bool = False,
    expected_seq: int | None = None, queue_rev: int | None = None, release_id=None,
    target: int | None = None, restart: bool = False,
) -> dict:
    """next/prev/goto — pilot events use guarded dispatch creation; legacy stays unchanged."""
    publish = True
    dirty = False
    async with pool.acquire() as conn:
        async with conn.transaction():
            row0 = await conn.fetchrow(
                "SELECT field_state FROM events WHERE id = $1 AND deleted_at IS NULL"
                " AND project_mode = 'card_stunt'", event_id,
            )
            if not row0:
                raise NotFoundError("ไม่พบ event")
            if row0["field_state"] != "legacy":
                outcome = await field_dispatch_service.advance_in_tx(
                    conn, actor_id, event_id, action=action, stunt_id=stunt_id, target=target,
                    request_id=request_id, expected_dispatch=expected_dispatch,
                    expected_dispatch_provided=expected_dispatch_provided,
                    expected_seq=expected_seq, queue_rev=queue_rev, release_id=release_id,
                    restart=restart,
                )
                state = outcome["response"]
                publish = outcome["publish"]
                dirty = outcome["dirty"]
            else:
                await require_live_control(conn, actor_id, event_id, write=True)
                await lock_content(conn, event_id, legacy_only=True)
                row = await conn.fetchrow(
                    "SELECT live_stunt_id FROM events WHERE id = $1 AND deleted_at IS NULL FOR UPDATE", event_id,
                )
                if not row:
                    raise NotFoundError("ไม่พบ event")
                ids = await dispatch_queue.dispatchable_ids(conn, event_id)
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
    if publish:
        await hub.publish(event_id, _viewer_payload(state))
        if dirty:
            await field_stream.publish_dirty(event_id)
    return state


async def set_viewer_lock(pool: asyncpg.Pool, actor_id: int, event_id: int, locked: bool) -> dict:
    async with pool.acquire() as conn:
        async with conn.transaction():
            await require_live_control(conn, actor_id, event_id, write=True)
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
