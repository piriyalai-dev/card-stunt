import asyncpg

from core.cheering import assert_cheering_event
from core.exceptions import ConflictError, NotFoundError, ValidationError
from core.logger import AuditLogger
from core.rbac import require_event_permission
from services.events_service import _bump_version

ACTION_COLS = "id, event_id, name, icon, description, order_index, created_at, updated_at"


async def list_actions(pool: asyncpg.Pool, event_id: int) -> list:
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            f"SELECT {ACTION_COLS} FROM actions WHERE event_id = $1 AND deleted_at IS NULL"
            " ORDER BY order_index, id", event_id,
        )
        return [dict(r) for r in rows]


async def get_action(pool: asyncpg.Pool, action_id: int) -> dict:
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            f"SELECT {ACTION_COLS} FROM actions WHERE id = $1 AND deleted_at IS NULL", action_id,
        )
        if not row:
            raise NotFoundError("ไม่พบท่าทาง")
        return dict(row)


async def create_action(pool: asyncpg.Pool, actor_id: int, event_id: int, data: dict) -> dict:
    async with pool.acquire() as conn:
        async with conn.transaction():
            await require_event_permission(conn, actor_id, event_id, "MANAGE_ACTIONS")
            await assert_cheering_event(conn, event_id)
            try:
                aid = await conn.fetchval(
                    "INSERT INTO actions (event_id, name, icon, description, order_index)"
                    " VALUES ($1,$2,$3,$4,$5) RETURNING id",
                    event_id, data["name"], data.get("icon"), data.get("description"),
                    data.get("order_index", 0),
                )
            except asyncpg.UniqueViolationError:
                raise ConflictError("ชื่อท่าทางซ้ำใน event นี้")
            await AuditLogger("actions").log(
                conn, "CREATE_ACTION", str(actor_id), "web",
                user_id=actor_id, entity_type="action", entity_id=str(aid),
                new_values={"event_id": event_id, "name": data["name"]},
            )
            await _bump_version(conn, event_id)
            return dict(await conn.fetchrow(f"SELECT {ACTION_COLS} FROM actions WHERE id = $1", aid))


async def update_action(pool: asyncpg.Pool, actor_id: int, action_id: int, data: dict) -> dict:
    async with pool.acquire() as conn:
        async with conn.transaction():
            row = await conn.fetchrow(
                "SELECT id, event_id FROM actions WHERE id = $1 AND deleted_at IS NULL", action_id,
            )
            if not row:
                raise NotFoundError("ไม่พบท่าทาง")
            await require_event_permission(conn, actor_id, row["event_id"], "MANAGE_ACTIONS")
            await assert_cheering_event(conn, row["event_id"])
            sets, params = [], []
            for col in ("name", "icon", "description", "order_index"):
                if data.get(col) is not None:
                    params.append(data[col])
                    sets.append(f"{col} = ${len(params)}")
            if sets:
                sets.append("updated_at = NOW()")
                params.append(action_id)
                try:
                    await conn.execute(f"UPDATE actions SET {', '.join(sets)} WHERE id = ${len(params)}", *params)
                except asyncpg.UniqueViolationError:
                    raise ConflictError("ชื่อท่าทางซ้ำใน event นี้")
            await AuditLogger("actions").log(
                conn, "UPDATE_ACTION", str(actor_id), "web",
                user_id=actor_id, entity_type="action", entity_id=str(action_id),
                new_values=data,
            )
            await _bump_version(conn, row["event_id"])
            return dict(await conn.fetchrow(f"SELECT {ACTION_COLS} FROM actions WHERE id = $1", action_id))


async def delete_action(pool: asyncpg.Pool, actor_id: int, action_id: int) -> None:
    async with pool.acquire() as conn:
        async with conn.transaction():
            row = await conn.fetchrow(
                "SELECT id, event_id FROM actions WHERE id = $1 AND deleted_at IS NULL", action_id,
            )
            if not row:
                raise NotFoundError("ไม่พบท่าทาง")
            await require_event_permission(conn, actor_id, row["event_id"], "MANAGE_ACTIONS")
            await assert_cheering_event(conn, row["event_id"])
            await conn.execute("UPDATE actions SET deleted_at = NOW() WHERE id = $1", action_id)
            await AuditLogger("actions").log(
                conn, "DELETE_ACTION", str(actor_id), "web",
                user_id=actor_id, entity_type="action", entity_id=str(action_id),
            )
            await _bump_version(conn, row["event_id"])


async def reorder_actions(pool: asyncpg.Pool, actor_id: int, event_id: int, order: list) -> None:
    async with pool.acquire() as conn:
        async with conn.transaction():
            await require_event_permission(conn, actor_id, event_id, "MANAGE_ACTIONS")
            await assert_cheering_event(conn, event_id)
            existing = {
                r["id"] for r in await conn.fetch(
                    "SELECT id FROM actions WHERE event_id = $1 AND deleted_at IS NULL", event_id,
                )
            }
            if set(order) != existing:
                raise ValidationError("order ต้องครอบคลุมทุกท่าทางใน event นี้แบบไม่ซ้ำ")
            for i, aid in enumerate(order):
                await conn.execute(
                    "UPDATE actions SET order_index = $1, updated_at = NOW() WHERE id = $2", i, aid,
                )
            await AuditLogger("actions").log(
                conn, "REORDER_ACTIONS", str(actor_id), "web",
                user_id=actor_id, entity_type="event", entity_id=str(event_id),
                new_values={"order": order},
            )
            await _bump_version(conn, event_id)
