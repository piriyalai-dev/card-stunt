import asyncpg

from core.cheering import assert_cheering_event
from core.exceptions import ConflictError, NotFoundError, ValidationError
from core.logger import AuditLogger
from core.rbac import require_event_permission
from services.events_service import _bump_version

PROP_COLS = (
    "id, event_id, name, short, color_hex, icon, kind, is_default, order_index,"
    " created_at, updated_at"
)


async def list_props(pool: asyncpg.Pool, event_id: int) -> list:
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            f"SELECT {PROP_COLS} FROM props WHERE event_id = $1 AND deleted_at IS NULL"
            " ORDER BY order_index, id", event_id,
        )
        return [dict(r) for r in rows]


async def get_prop(pool: asyncpg.Pool, prop_id: int) -> dict:
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            f"SELECT {PROP_COLS} FROM props WHERE id = $1 AND deleted_at IS NULL", prop_id,
        )
        if not row:
            raise NotFoundError("ไม่พบอุปกรณ์")
        return dict(row)


async def _clear_default(conn: asyncpg.Connection, event_id: int, except_id=None) -> None:
    if except_id is None:
        await conn.execute(
            "UPDATE props SET is_default = FALSE WHERE event_id = $1 AND deleted_at IS NULL", event_id,
        )
    else:
        await conn.execute(
            "UPDATE props SET is_default = FALSE WHERE event_id = $1 AND deleted_at IS NULL AND id <> $2",
            event_id, except_id,
        )


async def create_prop(pool: asyncpg.Pool, actor_id: int, event_id: int, data: dict) -> dict:
    async with pool.acquire() as conn:
        async with conn.transaction():
            await require_event_permission(conn, actor_id, event_id, "MANAGE_PROPS")
            await assert_cheering_event(conn, event_id)
            if data.get("is_default"):
                await _clear_default(conn, event_id)
            try:
                pid = await conn.fetchval(
                    "INSERT INTO props (event_id, name, short, color_hex, icon, kind, is_default, order_index)"
                    " VALUES ($1,$2,$3,$4,$5,$6,$7,$8) RETURNING id",
                    event_id, data["name"], data.get("short"), data.get("color_hex"),
                    data.get("icon"), data["kind"], data.get("is_default", False),
                    data.get("order_index", 0),
                )
            except asyncpg.UniqueViolationError:
                raise ConflictError("ชื่ออุปกรณ์ซ้ำใน event นี้")
            await AuditLogger("props").log(
                conn, "CREATE_PROP", str(actor_id), "web",
                user_id=actor_id, entity_type="prop", entity_id=str(pid),
                new_values={"event_id": event_id, "name": data["name"]},
            )
            await _bump_version(conn, event_id)
            return dict(await conn.fetchrow(f"SELECT {PROP_COLS} FROM props WHERE id = $1", pid))


async def update_prop(pool: asyncpg.Pool, actor_id: int, prop_id: int, data: dict) -> dict:
    async with pool.acquire() as conn:
        async with conn.transaction():
            row = await conn.fetchrow(
                "SELECT id, event_id FROM props WHERE id = $1 AND deleted_at IS NULL", prop_id,
            )
            if not row:
                raise NotFoundError("ไม่พบอุปกรณ์")
            await require_event_permission(conn, actor_id, row["event_id"], "MANAGE_PROPS")
            await assert_cheering_event(conn, row["event_id"])
            if data.get("is_default"):
                await _clear_default(conn, row["event_id"], except_id=prop_id)
            sets, params = [], []
            for col in ("name", "short", "color_hex", "icon", "kind", "is_default", "order_index"):
                if data.get(col) is not None:
                    params.append(data[col])
                    sets.append(f"{col} = ${len(params)}")
            if sets:
                sets.append("updated_at = NOW()")
                params.append(prop_id)
                try:
                    await conn.execute(f"UPDATE props SET {', '.join(sets)} WHERE id = ${len(params)}", *params)
                except asyncpg.UniqueViolationError:
                    raise ConflictError("ชื่ออุปกรณ์ซ้ำใน event นี้")
            await AuditLogger("props").log(
                conn, "UPDATE_PROP", str(actor_id), "web",
                user_id=actor_id, entity_type="prop", entity_id=str(prop_id),
                new_values=data,
            )
            await _bump_version(conn, row["event_id"])
            return dict(await conn.fetchrow(f"SELECT {PROP_COLS} FROM props WHERE id = $1", prop_id))


async def delete_prop(pool: asyncpg.Pool, actor_id: int, prop_id: int, replacement_prop_id=None) -> None:
    """ลบ prop — ถ้าถูกใช้ใน frames ต้องส่ง replacement_prop_id (เขียนทับคล้าย palette delete)."""
    import json
    async with pool.acquire() as conn:
        async with conn.transaction():
            row = await conn.fetchrow(
                "SELECT id, event_id FROM props WHERE id = $1 AND deleted_at IS NULL", prop_id,
            )
            if not row:
                raise NotFoundError("ไม่พบอุปกรณ์")
            await require_event_permission(conn, actor_id, row["event_id"], "MANAGE_PROPS")
            await assert_cheering_event(conn, row["event_id"])
            if replacement_prop_id is not None:
                if int(replacement_prop_id) == int(prop_id):
                    raise ValidationError("replacement ต้องเป็นอุปกรณ์อื่น")
                ok = await conn.fetchval(
                    "SELECT 1 FROM props WHERE id = $1 AND event_id = $2 AND deleted_at IS NULL",
                    int(replacement_prop_id), row["event_id"],
                )
                if not ok:
                    raise ValidationError("replacement ไม่ใช่อุปกรณ์ของ event นี้")
            # เช็คการใช้งานใน frames.grid_data/grid_l/grid_r (ถ้าตาราง frames มีแล้ว)
            has_frames = await conn.fetchval(
                "SELECT to_regclass('public.frames') IS NOT NULL"
            )
            affected = 0
            if has_frames:
                rows = await conn.fetch(
                    "SELECT id, grid_data, grid_l, grid_r FROM frames WHERE section_id IN"
                    " (SELECT id FROM sections WHERE event_id = $1 AND deleted_at IS NULL)"
                    " AND deleted_at IS NULL",
                    row["event_id"],
                )
                def _has(v):
                    data = json.loads(v) if isinstance(v, str) else (v or [])
                    return prop_id in data
                for f in rows:
                    cols = {}
                    for col in ("grid_data", "grid_l", "grid_r"):
                        if _has(f[col]):
                            src = json.loads(f[col]) if isinstance(f[col], str) else f[col]
                            cols[col] = [replacement_prop_id if v == prop_id else v for v in src]
                    if cols:
                        affected += 1
                        if not replacement_prop_id:
                            continue
                        # เขียนทับเฉพาะคอลัมน์ที่ใช้
                        set_sql, params = [], []
                        for col, val in cols.items():
                            params.append(json.dumps(val))
                            set_sql.append(f"{col} = ${len(params)}::jsonb")
                        params.append(f["id"])
                        await conn.execute(
                            f"UPDATE frames SET {', '.join(set_sql)}, updated_at = NOW() WHERE id = ${len(params)}",
                            *params,
                        )
                if affected and not replacement_prop_id:
                    raise ConflictError(
                        f"อุปกรณ์นี้ถูกใช้ใน {affected} เฟรม — ต้องระบุ replacement_prop_id"
                    )
            await conn.execute("UPDATE props SET deleted_at = NOW() WHERE id = $1", prop_id)
            await AuditLogger("props").log(
                conn, "DELETE_PROP", str(actor_id), "web",
                user_id=actor_id, entity_type="prop", entity_id=str(prop_id),
                new_values={"replacement_prop_id": replacement_prop_id, "affected_frames": affected},
            )
            await _bump_version(conn, row["event_id"])


async def reorder_props(pool: asyncpg.Pool, actor_id: int, event_id: int, order: list) -> None:
    async with pool.acquire() as conn:
        async with conn.transaction():
            await require_event_permission(conn, actor_id, event_id, "MANAGE_PROPS")
            await assert_cheering_event(conn, event_id)
            existing = {
                r["id"] for r in await conn.fetch(
                    "SELECT id FROM props WHERE event_id = $1 AND deleted_at IS NULL", event_id,
                )
            }
            if set(order) != existing:
                raise ValidationError("order ต้องครอบคลุมทุกอุปกรณ์ใน event นี้แบบไม่ซ้ำ")
            for i, pid in enumerate(order):
                await conn.execute(
                    "UPDATE props SET order_index = $1, updated_at = NOW() WHERE id = $2", i, pid,
                )
            await AuditLogger("props").log(
                conn, "REORDER_PROPS", str(actor_id), "web",
                user_id=actor_id, entity_type="event", entity_id=str(event_id),
                new_values={"order": order},
            )
            await _bump_version(conn, event_id)
