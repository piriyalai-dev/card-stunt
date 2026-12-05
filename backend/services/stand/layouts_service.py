import json

import asyncpg

from core.logger import AuditLogger
from core.stand.errors import conflict, invalid, not_found
from core.stand.rbac import require_project_permission
from services.stand._common import (
    acquire_layout_write_lock,
    authorize_project_write,
    bump_project_version,
    get_project_row,
    parse_jsonb,
    timeline_has_out_of_bounds,
    timeline_uses_seats,
    timeline_uses_zone,
)

LAYOUT_COLS = (
    "id, project_id, name, rows, cols, row_direction, col_direction,"
    " row_label_style, col_label_style, row_label_prefix, col_label_prefix,"
    " seat_aspect_ratio, blocked_seats, order_index, created_at, updated_at"
)

ZONE_COLS = (
    "id, layout_id, name, cells, color_hex, order_index, created_at, updated_at"
)

_LAYOUT_DEFAULTS = {
    "row_direction": "bottom_to_top",
    "col_direction": "left_to_right",
    "row_label_style": "numeric",
    "col_label_style": "alpha",
    "row_label_prefix": "",
    "col_label_prefix": "",
    "seat_aspect_ratio": 1.0,
    "order_index": 0,
}

_LAYOUT_UPDATE_FIELDS = (
    "name",
    "row_direction",
    "col_direction",
    "row_label_style",
    "col_label_style",
    "row_label_prefix",
    "col_label_prefix",
    "seat_aspect_ratio",
    "order_index",
)


def _layout_out(row) -> dict:
    data = dict(row)
    data["blocked_seats"] = parse_jsonb(data.get("blocked_seats"))
    return data


async def _get_layout(conn: asyncpg.Connection, layout_id: int) -> dict:
    row = await conn.fetchrow(
        f"SELECT {LAYOUT_COLS} FROM stand.layouts"
        " WHERE id = $1 AND deleted_at IS NULL",
        int(layout_id),
    )
    if not row:
        raise not_found("LAYOUT")
    return _layout_out(row)


def _seat_dicts(raw) -> list[dict]:
    result = []
    for item in parse_jsonb(raw):
        if isinstance(item, dict):
            result.append({"row": int(item["row"]), "col": int(item["col"])})
        elif isinstance(item, (list, tuple)) and len(item) == 2:
            result.append({"row": int(item[0]), "col": int(item[1])})
    return result


def _validate_cells(
    raw, rows: int, cols: int, code: str, label: str
) -> list[dict]:
    seen: set[tuple[int, int]] = set()
    result: list[dict] = []
    for seat in _seat_dicts(raw):
        row, col = seat["row"], seat["col"]
        if row < 0 or row >= rows or col < 0 or col >= cols:
            raise invalid(code, f"{label} ({row}, {col}) อยู่นอกผัง {rows}×{cols}")
        if (row, col) in seen:
            raise invalid(code, f"{label} ({row}, {col}) ซ้ำ")
        seen.add((row, col))
        result.append(seat)
    return result


def _blocked_set(blocked_seats) -> set[tuple[int, int]]:
    return {(seat["row"], seat["col"]) for seat in _seat_dicts(blocked_seats)}


async def list_layouts(
    pool: asyncpg.Pool, user_id: int, project_id: int
) -> list[dict]:
    async with pool.acquire() as conn:
        await get_project_row(conn, project_id)
        await require_project_permission(conn, user_id, project_id, "STAND_VIEW")
        rows = await conn.fetch(
            f"SELECT {LAYOUT_COLS} FROM stand.layouts"
            " WHERE project_id = $1 AND deleted_at IS NULL"
            " ORDER BY order_index, id",
            int(project_id),
        )
        return [_layout_out(r) for r in rows]


async def create_layout(
    pool: asyncpg.Pool, actor_id: int, project_id: int, data: dict
) -> dict:
    async with pool.acquire() as conn:
        async with conn.transaction():
            await authorize_project_write(conn, actor_id, project_id, "STAND_DESIGN")

            rows, cols = int(data["rows"]), int(data["cols"])
            if rows * cols > 10000:
                raise invalid("ERR-STAND-LAYOUT-INVALID", "ผังใหญ่เกิน 10,000 ช่อง")

            values = {**_LAYOUT_DEFAULTS, **data}
            try:
                layout_id = await conn.fetchval(
                    """
                    INSERT INTO stand.layouts
                        (project_id, name, rows, cols, row_direction, col_direction,
                         row_label_style, col_label_style, row_label_prefix,
                         col_label_prefix, seat_aspect_ratio, order_index)
                    VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12)
                    RETURNING id
                    """,
                    int(project_id),
                    values["name"],
                    rows,
                    cols,
                    values["row_direction"],
                    values["col_direction"],
                    values["row_label_style"],
                    values["col_label_style"],
                    values["row_label_prefix"],
                    values["col_label_prefix"],
                    float(values["seat_aspect_ratio"]),
                    int(values["order_index"]),
                )
            except asyncpg.UniqueViolationError:
                raise conflict(
                    "ERR-STAND-LAYOUT-NAME-TAKEN", "ชื่อผังซ้ำในโปรเจกต์นี้"
                )

            await AuditLogger("stand.layouts").log(
                conn,
                "STAND_CREATE_LAYOUT",
                str(actor_id),
                "web",
                user_id=int(actor_id),
                entity_type="stand.layout",
                entity_id=str(layout_id),
                new_values={"name": values["name"], "rows": rows, "cols": cols},
            )
            await bump_project_version(conn, project_id)
            return await _get_layout(conn, layout_id)


async def get_layout(pool: asyncpg.Pool, user_id: int, layout_id: int) -> dict:
    async with pool.acquire() as conn:
        layout = await _get_layout(conn, layout_id)
        await require_project_permission(
            conn, user_id, layout["project_id"], "STAND_VIEW"
        )
        return layout


async def update_layout(
    pool: asyncpg.Pool, actor_id: int, layout_id: int, data: dict
) -> dict:
    async with pool.acquire() as conn:
        async with conn.transaction():
            project, layout = await acquire_layout_write_lock(
                conn, actor_id, layout_id, "STAND_DESIGN"
            )
            project_id = project["id"]

            fields = [f for f in _LAYOUT_UPDATE_FIELDS if f in data]
            if fields:
                sets = [f"{field} = ${index + 2}" for index, field in enumerate(fields)]
                sets.append("updated_at = NOW()")
                try:
                    await conn.execute(
                        f"UPDATE stand.layouts SET {', '.join(sets)} WHERE id = $1",
                        int(layout_id),
                        *[data[field] for field in fields],
                    )
                except asyncpg.UniqueViolationError:
                    raise conflict(
                        "ERR-STAND-LAYOUT-NAME-TAKEN", "ชื่อผังซ้ำในโปรเจกต์นี้"
                    )

            await AuditLogger("stand.layouts").log(
                conn,
                "STAND_UPDATE_LAYOUT",
                str(actor_id),
                "web",
                user_id=int(actor_id),
                entity_type="stand.layout",
                entity_id=str(layout_id),
                old_values={f: layout.get(f) for f in fields},
                new_values={f: data.get(f) for f in fields},
            )
            if fields:
                await conn.execute(
                    "UPDATE stand.layouts SET zones_version = zones_version + 1, updated_at = NOW()"
                    " WHERE id = $1",
                    layout_id,
                )
                await bump_project_version(conn, project_id)
            return await _get_layout(conn, layout_id)


async def resize_layout(
    pool: asyncpg.Pool, actor_id: int, layout_id: int, rows: int, cols: int
) -> dict:
    async with pool.acquire() as conn:
        async with conn.transaction():
            project, layout = await acquire_layout_write_lock(
                conn, actor_id, layout_id, "STAND_DESIGN"
            )
            project_id = project["id"]
            equipment_seats = parse_jsonb(layout.get("equipment"), {}).get("seats", {})
            layout["blocked_seats"] = parse_jsonb(layout.get("blocked_seats"))

            rows, cols = int(rows), int(cols)
            if rows * cols > 10000:
                raise invalid("ERR-STAND-LAYOUT-INVALID", "ผังใหญ่เกิน 10,000 ช่อง")

            for key, holdings in equipment_seats.items():
                row, col = map(int, key.split(","))
                if holdings and (row >= rows or col >= cols):
                    raise conflict("ERR-STAND-LAYOUT-RESIZE", "กรุณาย้ายอุปกรณ์จากที่นั่งนอกขนาดใหม่ก่อน")

            blocked_out = [
                seat
                for seat in _seat_dicts(layout["blocked_seats"])
                if seat["row"] >= rows or seat["col"] >= cols
            ]
            if blocked_out:
                raise conflict(
                    "ERR-STAND-LAYOUT-RESIZE", "มีที่นั่งบล็อกอยู่นอกขนาดใหม่"
                )

            zones = await conn.fetch(
                "SELECT id, name, cells FROM stand.zones WHERE layout_id = $1",
                int(layout_id),
            )
            for zone in zones:
                if any(
                    seat["row"] >= rows or seat["col"] >= cols
                    for seat in _seat_dicts(zone["cells"])
                ):
                    raise conflict(
                        "ERR-STAND-LAYOUT-RESIZE",
                        f"โซน '{zone['name']}' มีช่องอยู่นอกขนาดใหม่",
                    )

            seat_out = await conn.fetchval(
                "SELECT 1 FROM stand.seat_assignments"
                " WHERE layout_id = $1 AND valid_to IS NULL"
                " AND (row_index >= $2 OR col_index >= $3) LIMIT 1",
                int(layout_id),
                rows,
                cols,
            )
            if seat_out:
                raise conflict(
                    "ERR-STAND-LAYOUT-RESIZE", "มีคนนั่งอยู่นอกขนาดใหม่"
                )

            frames_exist = await conn.fetchval(
                """
                SELECT 1
                  FROM stand.songs s
                  JOIN stand.frames f ON f.song_id = s.id
                 WHERE s.layout_id = $1
                   AND s.deleted_at IS NULL AND f.deleted_at IS NULL
                 LIMIT 1
                """,
                int(layout_id),
            )
            if frames_exist:
                raise conflict(
                    "ERR-STAND-LAYOUT-RESIZE", "มีเฟรมที่อ้างผังนี้อยู่ — เปลี่ยนขนาดไม่ได้"
                )
            if await timeline_has_out_of_bounds(conn, int(layout_id), rows, cols):
                raise conflict(
                    "ERR-STAND-LAYOUT-RESIZE", "มีไทม์ไลน์เพลงอ้างที่นั่งนอกขนาดใหม่ — เปลี่ยนขนาดไม่ได้"
                )

            await conn.execute(
                "UPDATE stand.layouts SET rows = $2, cols = $3, updated_at = NOW()"
                " WHERE id = $1",
                int(layout_id),
                rows,
                cols,
            )
            await AuditLogger("stand.layouts").log(
                conn,
                "STAND_RESIZE_LAYOUT",
                str(actor_id),
                "web",
                user_id=int(actor_id),
                entity_type="stand.layout",
                entity_id=str(layout_id),
                old_values={"rows": layout["rows"], "cols": layout["cols"]},
                new_values={"rows": rows, "cols": cols},
            )
            await bump_project_version(conn, project_id)
            return await _get_layout(conn, layout_id)


async def set_blocked_seats(
    pool: asyncpg.Pool, actor_id: int, layout_id: int, seats
) -> dict:
    async with pool.acquire() as conn:
        async with conn.transaction():
            project, layout = await acquire_layout_write_lock(
                conn, actor_id, layout_id, "STAND_DESIGN"
            )
            project_id = project["id"]
            equipment_seats = parse_jsonb(layout.get("equipment"), {}).get("seats", {})
            layout["blocked_seats"] = parse_jsonb(layout.get("blocked_seats"))

            clean = _validate_cells(
                seats,
                int(layout["rows"]),
                int(layout["cols"]),
                "ERR-STAND-LAYOUT-INVALID",
                "ที่นั่งบล็อก",
            )
            new_keys = {f"{s['row']},{s['col']}" for s in clean} - {
                f"{s['row']},{s['col']}" for s in layout["blocked_seats"]
            }
            if new_keys:
                in_use = any(equipment_seats.get(key) for key in new_keys) or await conn.fetchval("""
                    SELECT EXISTS (SELECT 1 FROM stand.seat_assignments
                        WHERE layout_id=$1 AND valid_to IS NULL
                        AND (row_index::text || ',' || col_index::text)=ANY($2::text[]))
                    OR EXISTS (SELECT 1 FROM stand.frames f JOIN stand.songs s ON s.id=f.song_id
                        WHERE s.layout_id=$1 AND s.deleted_at IS NULL AND f.deleted_at IS NULL
                        AND (f.instructions ?| $2::text[] OR f.targets ?| $2::text[]))
                """, int(layout_id), list(new_keys))
                if in_use or await timeline_uses_seats(conn, int(layout_id), new_keys):
                    raise conflict("ERR-STAND-LAYOUT-BLOCKED", "กรุณาย้ายคน อุปกรณ์ และคิวก่อนปิดที่นั่ง")
            await conn.execute(
                "UPDATE stand.layouts SET blocked_seats = $2::jsonb, updated_at = NOW()"
                " WHERE id = $1",
                int(layout_id),
                json.dumps(clean),
            )
            await AuditLogger("stand.layouts").log(
                conn,
                "STAND_SET_BLOCKED_SEATS",
                str(actor_id),
                "web",
                user_id=int(actor_id),
                entity_type="stand.layout",
                entity_id=str(layout_id),
                new_values={"count": len(clean)},
            )
            await bump_project_version(conn, project_id)
            return await _get_layout(conn, layout_id)


async def delete_layout(pool: asyncpg.Pool, actor_id: int, layout_id: int) -> None:
    async with pool.acquire() as conn:
        async with conn.transaction():
            project, _layout = await acquire_layout_write_lock(
                conn, actor_id, layout_id, "STAND_DESIGN"
            )
            project_id = project["id"]

            in_use = await conn.fetchval(
                "SELECT 1 FROM stand.songs"
                " WHERE layout_id = $1 AND deleted_at IS NULL LIMIT 1",
                int(layout_id),
            ) or await conn.fetchval(
                "SELECT 1 FROM stand.seat_assignments"
                " WHERE layout_id = $1 AND valid_to IS NULL LIMIT 1",
                int(layout_id),
            )
            if in_use:
                raise conflict(
                    "ERR-STAND-LAYOUT-IN-USE",
                    "ผังนี้ถูกใช้โดยเพลงหรือที่นั่งอยู่ — ลบไม่ได้",
                )

            await conn.execute(
                "UPDATE stand.layouts SET deleted_at = NOW(), updated_at = NOW()"
                " WHERE id = $1",
                int(layout_id),
            )
            await AuditLogger("stand.layouts").log(
                conn,
                "STAND_DELETE_LAYOUT",
                str(actor_id),
                "web",
                user_id=int(actor_id),
                entity_type="stand.layout",
                entity_id=str(layout_id),
            )
            await bump_project_version(conn, project_id)


# ── zones ──────────────────────────────────────────────────────────


async def _get_zone(conn: asyncpg.Connection, zone_id: int) -> dict:
    row = await conn.fetchrow(
        f"""
        SELECT z.id, z.layout_id, z.name, z.cells, z.color_hex, z.order_index,
               z.created_at, z.updated_at,
               l.project_id, l.rows, l.cols, l.blocked_seats
          FROM stand.zones z
          JOIN stand.layouts l ON l.id = z.layout_id
         WHERE z.id = $1 AND l.deleted_at IS NULL
        """,
        int(zone_id),
    )
    if not row:
        raise not_found("ZONE")
    data = dict(row)
    data["cells"] = parse_jsonb(data.get("cells"))
    data["blocked_seats"] = parse_jsonb(data.get("blocked_seats"))
    return data


def _zone_out(row) -> dict:
    data = dict(row)
    data["cells"] = parse_jsonb(data.get("cells"))
    return data


async def list_zones(
    pool: asyncpg.Pool, user_id: int, layout_id: int
) -> list[dict]:
    async with pool.acquire() as conn:
        layout = await _get_layout(conn, layout_id)
        await require_project_permission(
            conn, user_id, layout["project_id"], "STAND_VIEW"
        )
        rows = await conn.fetch(
            f"SELECT {ZONE_COLS} FROM stand.zones WHERE layout_id = $1"
            " ORDER BY order_index, id",
            int(layout_id),
        )
        return [_zone_out(r) for r in rows]


def _validate_zone_cells(zone: dict, cells) -> list[dict]:
    clean = _validate_cells(
        cells,
        int(zone["rows"]),
        int(zone["cols"]),
        "ERR-STAND-ZONE-INVALID",
        "ช่องโซน",
    )
    blocked = _blocked_set(zone["blocked_seats"])
    for seat in clean:
        if (seat["row"], seat["col"]) in blocked:
            raise invalid(
                "ERR-STAND-ZONE-INVALID",
                f"ช่อง ({seat['row']}, {seat['col']}) เป็นที่นั่งบล็อก",
            )
    return clean


async def create_zone(
    pool: asyncpg.Pool, actor_id: int, layout_id: int, data: dict
) -> dict:
    async with pool.acquire() as conn:
        async with conn.transaction():
            project, layout = await acquire_layout_write_lock(
                conn, actor_id, layout_id, "STAND_DESIGN"
            )
            project_id = project["id"]
            layout["blocked_seats"] = parse_jsonb(layout.get("blocked_seats"))

            clean = _validate_zone_cells(layout, data.get("cells", []))
            try:
                zone_id = await conn.fetchval(
                    "INSERT INTO stand.zones (layout_id, name, cells, color_hex, order_index)"
                    " VALUES ($1,$2,$3::jsonb,$4,$5) RETURNING id",
                    int(layout_id),
                    data["name"],
                    json.dumps(clean),
                    data.get("color_hex"),
                    int(data.get("order_index", 0)),
                )
            except asyncpg.UniqueViolationError:
                raise conflict("ERR-STAND-ZONE-NAME-TAKEN", "ชื่อโซนซ้ำในผังนี้")

            await conn.execute(
                "UPDATE stand.layouts SET zones_version = zones_version + 1, updated_at = NOW()"
                " WHERE id = $1",
                int(layout_id),
            )

            await AuditLogger("stand.layouts").log(
                conn,
                "STAND_CREATE_ZONE",
                str(actor_id),
                "web",
                user_id=int(actor_id),
                entity_type="stand.zone",
                entity_id=str(zone_id),
                new_values={"layout_id": layout_id, "name": data["name"]},
            )
            await bump_project_version(conn, project_id)
            row = await conn.fetchrow(
                f"SELECT {ZONE_COLS} FROM stand.zones WHERE id = $1", zone_id
            )
            return _zone_out(row)


async def update_zone(
    pool: asyncpg.Pool, actor_id: int, zone_id: int, data: dict
) -> dict:
    async with pool.acquire() as conn:
        async with conn.transaction():
            initial = await _get_zone(conn, zone_id)
            layout_id = int(initial["layout_id"])
            project, _layout = await acquire_layout_write_lock(
                conn, actor_id, layout_id, "STAND_DESIGN"
            )
            project_id = project["id"]
            zone = await _get_zone(conn, zone_id)
            if int(zone["layout_id"]) != layout_id:
                raise not_found("ZONE")

            fields: list[str] = []
            params: list = []
            if "name" in data:
                fields.append("name")
                params.append(data["name"])
            if "cells" in data:
                clean = _validate_zone_cells(zone, data["cells"])
                fields.append("cells")
                params.append(json.dumps(clean))
            if "color_hex" in data:
                fields.append("color_hex")
                params.append(data["color_hex"])
            if "order_index" in data:
                fields.append("order_index")
                params.append(int(data["order_index"]))

            if fields:
                sets = []
                for index, field in enumerate(fields):
                    placeholder = f"${index + 2}"
                    if field == "cells":
                        placeholder += "::jsonb"
                    sets.append(f"{field} = {placeholder}")
                sets.append("updated_at = NOW()")
                try:
                    await conn.execute(
                        f"UPDATE stand.zones SET {', '.join(sets)} WHERE id = $1",
                        int(zone_id),
                        *params,
                    )
                except asyncpg.UniqueViolationError:
                    raise conflict("ERR-STAND-ZONE-NAME-TAKEN", "ชื่อโซนซ้ำในผังนี้")

            await AuditLogger("stand.layouts").log(
                conn,
                "STAND_UPDATE_ZONE",
                str(actor_id),
                "web",
                user_id=int(actor_id),
                entity_type="stand.zone",
                entity_id=str(zone_id),
            )
            if fields:
                await conn.execute(
                    "UPDATE stand.layouts SET zones_version = zones_version + 1, updated_at = NOW()"
                    " WHERE id = $1",
                    layout_id,
                )
                await bump_project_version(conn, project_id)
            row = await conn.fetchrow(
                f"SELECT {ZONE_COLS} FROM stand.zones WHERE id = $1", zone_id
            )
            return _zone_out(row)


async def delete_zone(pool: asyncpg.Pool, actor_id: int, zone_id: int) -> None:
    async with pool.acquire() as conn:
        async with conn.transaction():
            initial = await _get_zone(conn, zone_id)
            layout_id = int(initial["layout_id"])
            project, _layout = await acquire_layout_write_lock(
                conn, actor_id, layout_id, "STAND_DESIGN"
            )
            project_id = project["id"]
            zone = await _get_zone(conn, zone_id)
            if int(zone["layout_id"]) != layout_id:
                raise not_found("ZONE")

            in_use = await conn.fetchval(
                "SELECT 1 FROM stand.action_clips"
                " WHERE target_type = 'zone' AND target->>'zone_id' = $1 LIMIT 1",
                str(zone_id),
            ) or await timeline_uses_zone(conn, layout_id, int(zone_id))
            if in_use:
                raise conflict(
                    "ERR-STAND-ZONE-IN-USE", "โซนนี้ถูกใช้ในคลิปท่าทางหรือไทม์ไลน์เพลงอยู่ — ลบไม่ได้"
                )

            await conn.execute("DELETE FROM stand.zones WHERE id = $1", int(zone_id))
            await conn.execute(
                "UPDATE stand.layouts SET zones_version = zones_version + 1, updated_at = NOW()"
                " WHERE id = $1",
                layout_id,
            )
            await AuditLogger("stand.layouts").log(
                conn,
                "STAND_DELETE_ZONE",
                str(actor_id),
                "web",
                user_id=int(actor_id),
                entity_type="stand.zone",
                entity_id=str(zone_id),
            )
            await bump_project_version(conn, project_id)
