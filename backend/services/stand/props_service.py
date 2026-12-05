import json

import asyncpg

from core.logger import AuditLogger
from core.stand.errors import conflict, invalid, not_found
from core.stand.grid import content_hash
from core.stand.rbac import require_project_permission
from services.stand._common import (
    authorize_project_write,
    bump_project_version,
    get_project_row,
)

PROP_COLS = (
    "id, project_id, name, short, color_hex, icon, kind, hold_type,"
    " is_default, order_index, created_at, updated_at"
)

_UPDATE_FIELDS = (
    "name",
    "short",
    "color_hex",
    "icon",
    "kind",
    "hold_type",
    "is_default",
    "order_index",
)

_USAGE_SQL = """
    SELECT
      (SELECT COUNT(*) FROM stand.frames
        WHERE deleted_at IS NULL AND (
          (grid_data IS NOT NULL AND grid_data @> jsonb_build_array($1::int))
          OR (grid_l IS NOT NULL AND grid_l @> jsonb_build_array($1::int))
          OR (grid_r IS NOT NULL AND grid_r @> jsonb_build_array($1::int))
        ))
      +
      (SELECT COUNT(*) FROM stand.patterns
        WHERE deleted_at IS NULL AND (
          (grid_data IS NOT NULL AND grid_data @> jsonb_build_array($1::int))
          OR (grid_l IS NOT NULL AND grid_l @> jsonb_build_array($1::int))
          OR (grid_r IS NOT NULL AND grid_r @> jsonb_build_array($1::int))
        )) AS usage_count
"""


async def _get_prop(conn: asyncpg.Connection, prop_id: int) -> dict:
    row = await conn.fetchrow(
        f"SELECT {PROP_COLS} FROM stand.props WHERE id = $1 AND deleted_at IS NULL",
        int(prop_id),
    )
    if not row:
        raise not_found("PROP")
    return dict(row)


async def _clear_default(
    conn: asyncpg.Connection, project_id: int, except_id: int | None = None
) -> None:
    if except_id is None:
        await conn.execute(
            "UPDATE stand.props SET is_default = FALSE"
            " WHERE project_id = $1 AND deleted_at IS NULL",
            int(project_id),
        )
    else:
        await conn.execute(
            "UPDATE stand.props SET is_default = FALSE"
            " WHERE project_id = $1 AND deleted_at IS NULL AND id <> $2",
            int(project_id),
            int(except_id),
        )


async def list_props(
    pool: asyncpg.Pool, user_id: int, project_id: int
) -> list[dict]:
    async with pool.acquire() as conn:
        await get_project_row(conn, project_id)
        await require_project_permission(conn, user_id, project_id, "STAND_VIEW")
        rows = await conn.fetch(
            f"SELECT {PROP_COLS} FROM stand.props"
            " WHERE project_id = $1 AND deleted_at IS NULL"
            " ORDER BY order_index, id",
            int(project_id),
        )
        return [dict(r) for r in rows]


async def create_prop(
    pool: asyncpg.Pool, actor_id: int, project_id: int, data: dict
) -> dict:
    async with pool.acquire() as conn:
        async with conn.transaction():
            await authorize_project_write(conn, actor_id, project_id, "STAND_DESIGN")

            is_default = bool(data.get("is_default", False))
            if is_default:
                await _clear_default(conn, project_id)

            try:
                prop_id = await conn.fetchval(
                    """
                    INSERT INTO stand.props
                        (project_id, name, short, color_hex, icon, kind,
                         hold_type, is_default, order_index)
                    VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9)
                    RETURNING id
                    """,
                    int(project_id),
                    data["name"],
                    data.get("short"),
                    data.get("color_hex"),
                    data.get("icon"),
                    data.get("kind", "other"),
                    data.get("hold_type", "single"),
                    is_default,
                    int(data.get("order_index", 0)),
                )
            except asyncpg.UniqueViolationError:
                raise conflict("ERR-STAND-PROP-NAME-TAKEN", "ชื่ออุปกรณ์ซ้ำ")

            await AuditLogger("stand.props").log(
                conn,
                "STAND_CREATE_PROP",
                str(actor_id),
                "web",
                user_id=int(actor_id),
                entity_type="stand.prop",
                entity_id=str(prop_id),
                new_values={"project_id": project_id, "name": data["name"]},
            )
            await bump_project_version(conn, project_id)
            return await _get_prop(conn, prop_id)


async def update_prop(
    pool: asyncpg.Pool, actor_id: int, prop_id: int, data: dict
) -> dict:
    async with pool.acquire() as conn:
        async with conn.transaction():
            initial = await _get_prop(conn, prop_id)
            project_id = initial["project_id"]
            await authorize_project_write(conn, actor_id, project_id, "STAND_DESIGN")
            prop = await _get_prop(conn, prop_id)
            if prop["project_id"] != project_id:
                raise not_found("PROP")

            if data.get("is_default"):
                await _clear_default(conn, project_id, except_id=prop_id)

            fields = [f for f in _UPDATE_FIELDS if f in data]
            if fields:
                sets = [f"{field} = ${index + 2}" for index, field in enumerate(fields)]
                sets.append("updated_at = NOW()")
                try:
                    await conn.execute(
                        f"UPDATE stand.props SET {', '.join(sets)} WHERE id = $1",
                        int(prop_id),
                        *[data[field] for field in fields],
                    )
                except asyncpg.UniqueViolationError:
                    raise conflict("ERR-STAND-PROP-NAME-TAKEN", "ชื่ออุปกรณ์ซ้ำ")

            await AuditLogger("stand.props").log(
                conn,
                "STAND_UPDATE_PROP",
                str(actor_id),
                "web",
                user_id=int(actor_id),
                entity_type="stand.prop",
                entity_id=str(prop_id),
                old_values={f: prop.get(f) for f in fields},
                new_values={f: data.get(f) for f in fields},
            )
            if fields:
                await bump_project_version(conn, project_id)
            return await _get_prop(conn, prop_id)


async def _replace_in_column(
    conn: asyncpg.Connection,
    table: str,
    column: str,
    old_id: int,
    new_id: int,
) -> None:
    await conn.execute(
        f"""
        UPDATE stand.{table}
           SET {column} = (
               SELECT jsonb_agg(
                          CASE WHEN elem = to_jsonb($1::int)
                               THEN to_jsonb($2::int) ELSE elem END
                          ORDER BY ord)
                 FROM jsonb_array_elements({column}) WITH ORDINALITY AS t(elem, ord)
           )
         WHERE {column} IS NOT NULL
           AND {column} @> jsonb_build_array($1::int)
        """,
        int(old_id),
        int(new_id),
    )


def _json_value(value):
    """asyncpg คืน JSONB เป็น str — แปลงก่อนคำนวณ hash."""
    if isinstance(value, str):
        try:
            return json.loads(value)
        except Exception:
            return value
    return value


async def _refresh_frame_hashes(conn: asyncpg.Connection, frame_ids) -> None:
    for frame_id in frame_ids:
        row = await conn.fetchrow(
            "SELECT grid_data, grid_l, grid_r FROM stand.frames WHERE id = $1",
            int(frame_id),
        )
        if not row:
            continue
        grid_data = _json_value(row["grid_data"])
        grid_l = _json_value(row["grid_l"])
        grid_r = _json_value(row["grid_r"])
        if grid_data is not None:
            value = content_hash(grid_data)
        elif grid_l is not None or grid_r is not None:
            value = content_hash({"l": grid_l, "r": grid_r})
        else:
            value = None
        await conn.execute(
            "UPDATE stand.frames SET grid_hash = $2 WHERE id = $1",
            int(frame_id),
            value,
        )


async def _refresh_pattern_hashes(conn: asyncpg.Connection, pattern_ids) -> None:
    for pattern_id in pattern_ids:
        row = await conn.fetchrow(
            "SELECT slot_mode, grid_data, grid_l, grid_r FROM stand.patterns"
            " WHERE id = $1",
            int(pattern_id),
        )
        if not row:
            continue
        if row["slot_mode"] == "single":
            value = content_hash(_json_value(row["grid_data"]))
        else:
            value = content_hash(
                {"l": _json_value(row["grid_l"]), "r": _json_value(row["grid_r"])}
            )
        await conn.execute(
            "UPDATE stand.patterns SET content_hash = $2 WHERE id = $1",
            int(pattern_id),
            value,
        )


async def delete_prop(
    pool: asyncpg.Pool,
    actor_id: int,
    prop_id: int,
    replacement_prop_id: int | None = None,
) -> None:
    async with pool.acquire() as conn:
        async with conn.transaction():
            initial = await _get_prop(conn, prop_id)
            project_id = initial["project_id"]
            await authorize_project_write(conn, actor_id, project_id, "STAND_DESIGN")
            prop = await _get_prop(conn, prop_id)
            if prop["project_id"] != project_id:
                raise not_found("PROP")

            usage = await conn.fetchval(_USAGE_SQL, int(prop_id))
            if usage and not replacement_prop_id:
                raise conflict(
                    "ERR-STAND-PROP-IN-USE",
                    "อุปกรณ์นี้ถูกใช้อยู่ — ต้องส่ง replacement_prop_id",
                )

            if usage and replacement_prop_id:
                replacement = await _get_prop(conn, int(replacement_prop_id))
                if replacement["project_id"] != project_id:
                    raise invalid(
                        "ERR-STAND-PROP-INVALID", "ตัวแทนต้องอยู่ในโปรเจกต์เดียวกัน"
                    )
                if replacement["id"] == prop_id:
                    raise invalid(
                        "ERR-STAND-PROP-INVALID", "ตัวแทนต้องไม่ใช่อุปกรณ์ตัวเดิม"
                    )

                frame_ids = [
                    r["id"]
                    for r in await conn.fetch(
                        "SELECT id FROM stand.frames WHERE deleted_at IS NULL AND ("
                        " (grid_data IS NOT NULL AND grid_data @> jsonb_build_array($1::int))"
                        " OR (grid_l IS NOT NULL AND grid_l @> jsonb_build_array($1::int))"
                        " OR (grid_r IS NOT NULL AND grid_r @> jsonb_build_array($1::int)))",
                        int(prop_id),
                    )
                ]
                pattern_ids = [
                    r["id"]
                    for r in await conn.fetch(
                        "SELECT id FROM stand.patterns WHERE deleted_at IS NULL AND ("
                        " (grid_data IS NOT NULL AND grid_data @> jsonb_build_array($1::int))"
                        " OR (grid_l IS NOT NULL AND grid_l @> jsonb_build_array($1::int))"
                        " OR (grid_r IS NOT NULL AND grid_r @> jsonb_build_array($1::int)))",
                        int(prop_id),
                    )
                ]

                for table, columns, ids in (
                    ("frames", ("grid_data", "grid_l", "grid_r"), frame_ids),
                    ("patterns", ("grid_data", "grid_l", "grid_r"), pattern_ids),
                ):
                    for column in columns:
                        await _replace_in_column(
                            conn, table, column, int(prop_id), int(replacement_prop_id)
                        )

                await _refresh_frame_hashes(conn, frame_ids)
                await _refresh_pattern_hashes(conn, pattern_ids)

            await conn.execute(
                "UPDATE stand.props SET deleted_at = NOW(), updated_at = NOW()"
                " WHERE id = $1",
                int(prop_id),
            )
            await AuditLogger("stand.props").log(
                conn,
                "STAND_DELETE_PROP",
                str(actor_id),
                "web",
                user_id=int(actor_id),
                entity_type="stand.prop",
                entity_id=str(prop_id),
                old_values={
                    "name": prop["name"],
                    "replacement_prop_id": replacement_prop_id,
                },
            )
            await bump_project_version(conn, project_id)
