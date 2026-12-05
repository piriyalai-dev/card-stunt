import asyncpg

from core.logger import AuditLogger
from core.stand.errors import conflict, not_found
from core.stand.rbac import require_project_permission
from services.stand._common import (
    authorize_project_write,
    bump_project_version,
    get_project_row,
)

ACTION_COLS = (
    "id, project_id, name, icon, description, order_index, created_at, updated_at"
)

_UPDATE_FIELDS = ("name", "icon", "description", "order_index")


async def _get_action(conn: asyncpg.Connection, action_id: int) -> dict:
    row = await conn.fetchrow(
        f"SELECT {ACTION_COLS} FROM stand.actions"
        " WHERE id = $1 AND deleted_at IS NULL",
        int(action_id),
    )
    if not row:
        raise not_found("ACTION")
    return dict(row)


async def list_actions(
    pool: asyncpg.Pool, user_id: int, project_id: int
) -> list[dict]:
    async with pool.acquire() as conn:
        await get_project_row(conn, project_id)
        await require_project_permission(conn, user_id, project_id, "STAND_VIEW")
        rows = await conn.fetch(
            f"SELECT {ACTION_COLS} FROM stand.actions"
            " WHERE project_id = $1 AND deleted_at IS NULL"
            " ORDER BY order_index, id",
            int(project_id),
        )
        return [dict(r) for r in rows]


async def create_action(
    pool: asyncpg.Pool, actor_id: int, project_id: int, data: dict
) -> dict:
    async with pool.acquire() as conn:
        async with conn.transaction():
            await authorize_project_write(conn, actor_id, project_id, "STAND_DESIGN")

            try:
                action_id = await conn.fetchval(
                    "INSERT INTO stand.actions (project_id, name, icon, description, order_index)"
                    " VALUES ($1,$2,$3,$4,$5) RETURNING id",
                    int(project_id),
                    data["name"],
                    data.get("icon"),
                    data.get("description"),
                    int(data.get("order_index", 0)),
                )
            except asyncpg.UniqueViolationError:
                raise conflict("ERR-STAND-ACTION-NAME-TAKEN", "ชื่อท่าทางซ้ำ")

            await AuditLogger("stand.actions").log(
                conn,
                "STAND_CREATE_ACTION",
                str(actor_id),
                "web",
                user_id=int(actor_id),
                entity_type="stand.action",
                entity_id=str(action_id),
                new_values={"project_id": project_id, "name": data["name"]},
            )
            await bump_project_version(conn, project_id)
            return await _get_action(conn, action_id)


async def update_action(
    pool: asyncpg.Pool, actor_id: int, action_id: int, data: dict
) -> dict:
    async with pool.acquire() as conn:
        async with conn.transaction():
            initial = await _get_action(conn, action_id)
            project_id = initial["project_id"]
            await authorize_project_write(conn, actor_id, project_id, "STAND_DESIGN")
            action = await _get_action(conn, action_id)
            if action["project_id"] != project_id:
                raise not_found("ACTION")

            fields = [f for f in _UPDATE_FIELDS if f in data]
            if fields:
                sets = [f"{field} = ${index + 2}" for index, field in enumerate(fields)]
                sets.append("updated_at = NOW()")
                try:
                    await conn.execute(
                        f"UPDATE stand.actions SET {', '.join(sets)} WHERE id = $1",
                        int(action_id),
                        *[data[field] for field in fields],
                    )
                except asyncpg.UniqueViolationError:
                    raise conflict("ERR-STAND-ACTION-NAME-TAKEN", "ชื่อท่าทางซ้ำ")

            await AuditLogger("stand.actions").log(
                conn,
                "STAND_UPDATE_ACTION",
                str(actor_id),
                "web",
                user_id=int(actor_id),
                entity_type="stand.action",
                entity_id=str(action_id),
                old_values={f: action.get(f) for f in fields},
                new_values={f: data.get(f) for f in fields},
            )
            if fields:
                await bump_project_version(conn, project_id)
            return await _get_action(conn, action_id)


async def delete_action(
    pool: asyncpg.Pool, actor_id: int, action_id: int
) -> None:
    async with pool.acquire() as conn:
        async with conn.transaction():
            initial = await _get_action(conn, action_id)
            project_id = initial["project_id"]
            await authorize_project_write(conn, actor_id, project_id, "STAND_DESIGN")
            action = await _get_action(conn, action_id)
            if action["project_id"] != project_id:
                raise not_found("ACTION")

            in_use = await conn.fetchval(
                "SELECT 1 FROM stand.action_clips WHERE action_id = $1 LIMIT 1",
                int(action_id),
            )
            if in_use:
                raise conflict(
                    "ERR-STAND-ACTION-IN-USE", "ท่าทางนี้ถูกใช้ในคลิปอยู่ — ลบไม่ได้"
                )

            await conn.execute(
                "UPDATE stand.actions SET deleted_at = NOW(), updated_at = NOW()"
                " WHERE id = $1",
                int(action_id),
            )
            await AuditLogger("stand.actions").log(
                conn,
                "STAND_DELETE_ACTION",
                str(actor_id),
                "web",
                user_id=int(actor_id),
                entity_type="stand.action",
                entity_id=str(action_id),
            )
            await bump_project_version(conn, project_id)
