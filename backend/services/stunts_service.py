import io
import json

import asyncpg
from PIL import Image

from core import cache, media
from core.config import settings
from core.exceptions import ConflictError, ForbiddenError, NotFoundError, ValidationError
from core.activity import note_activity
from core.logger import AuditLogger
from core.ratelimit import check_rate_limit
from services.field_runs_service import lock_content
from core.rbac import has_any_field_grant, is_pilot_event, require_event_permission

STUNT_COLS = (
    "id, event_id, stand_id, side, code, title, section, notes, order_index,"
    " status, is_main, grid_width, grid_height, reference_image_path, reference_transform, thumbnail_path,"
    " created_at, updated_at"
)

_STUNT_SELECT = (
    "s.id, s.event_id, s.stand_id, s.side, s.code, s.title, s.section, s.notes,"
    " s.owner_name, s.created_by, s.updated_by,"
    " COALESCE(NULLIF(BTRIM(cu.display_name), ''), cu.username) AS created_by_name,"
    " COALESCE(NULLIF(BTRIM(uu.display_name), ''), uu.username) AS updated_by_name,"
    " s.order_index, s.status, s.is_main, s.grid_width, s.grid_height,"
    " s.reference_image_path, s.reference_transform, s.thumbnail_path,"
    " s.created_at, s.updated_at,"
    " COALESCE(jsonb_array_length(CASE WHEN jsonb_typeof(s.grid_data) = 'array' THEN s.grid_data ELSE '[]'::jsonb END), 0) > 0 AS has_grid,"
    " (SELECT COUNT(*) FROM stunt_real_photos rp WHERE rp.stunt_id = s.id AND rp.deleted_at IS NULL)::int AS real_photo_count,"
    " e.version AS event_version"
)
_STUNT_FROM = (
    " FROM stunts s JOIN events e ON e.id = s.event_id"
    " LEFT JOIN users cu ON cu.id = s.created_by"
    " LEFT JOIN users uu ON uu.id = s.updated_by"
)


def _json(v):
    return json.loads(v) if isinstance(v, str) else v


def _out(d):
    """parse JSONB + สร้าง signed preview_url เมื่อฉากมี grid_data."""
    rt = d.get("reference_transform")
    if isinstance(rt, str):
        d["reference_transform"] = json.loads(rt)
    ev = d.pop("event_version", 0) or 0
    has_grid = bool(d.get("has_grid"))
    d["has_grid"] = has_grid
    if has_grid and d.get("id") and d.get("updated_at"):
        ver = f"{int(d['updated_at'].timestamp() * 1000)}-{ev}"
        d["preview_url"] = media.signed_stunt_preview_url(d["id"], ver)
    else:
        d["preview_url"] = None
    return d


async def _fetch_stunt(conn: asyncpg.Connection, stunt_id: int, require_alive: bool = False):
    extra = " AND s.deleted_at IS NULL" if require_alive else ""
    return await conn.fetchrow(
        f"SELECT {_STUNT_SELECT}{_STUNT_FROM}"
        f" WHERE s.id = $1{extra}",
        stunt_id,
    )


async def _pilot_stunt_read_mode(conn: asyncpg.Connection, actor_id: int, event_id: int) -> str:
    """Return 'all' or 'published' for whole-stand stunt reads on pilot events."""
    await require_event_permission(conn, actor_id, event_id, "VIEW_STUNTS")
    if not await is_pilot_event(conn, event_id):
        return "all"
    if await has_any_field_grant(conn, actor_id, event_id, ("draft.read", "publish")):
        return "all"
    if await has_any_field_grant(conn, actor_id, event_id, ("seat.read", "conductor")):
        return "published"
    raise ForbiddenError("ไม่มีสิทธิ์สนามสำหรับอ่านฉากของงานนี้")


async def list_stunts(pool: asyncpg.Pool, event_id: int, *, actor_id: int | None = None) -> list:
    async with pool.acquire() as conn, conn.transaction(isolation="repeatable_read", readonly=True):
        status_filter = ""
        if actor_id is not None:
            mode = await _pilot_stunt_read_mode(conn, actor_id, event_id)
            if mode == "published":
                status_filter = " AND s.status = 'published'"
        rows = await conn.fetch(
            f"SELECT {_STUNT_SELECT}{_STUNT_FROM}"
            f" WHERE s.event_id = $1 AND s.deleted_at IS NULL{status_filter} ORDER BY s.order_index, s.id",
            event_id,
        )
        return [_out(dict(r)) for r in rows]


async def media_urls(pool: asyncpg.Pool, stunt_id: int, *, actor_id: int | None = None) -> dict:
    """Signed URL ของ reference image + thumbnail (หมดอายุตาม MEDIA_SIGNED_TTL_SECONDS)."""
    async with pool.acquire() as conn, conn.transaction(isolation="repeatable_read", readonly=True):
        row = await conn.fetchrow(
            "SELECT event_id, status, reference_image_path, thumbnail_path FROM stunts"
            " WHERE id = $1 AND deleted_at IS NULL", stunt_id,
        )
        if not row:
            raise NotFoundError("ไม่พบ stunt")
        if actor_id is not None:
            mode = await _pilot_stunt_read_mode(conn, actor_id, row["event_id"])
            if mode == "published" and row["status"] != "published":
                raise ForbiddenError("ไม่มีสิทธิ์สนามสำหรับอ่านฉากร่างของงานนี้")
    return {
        "reference_url": media.signed_url(row["reference_image_path"]),
        "thumbnail_url": media.signed_url(row["thumbnail_path"]),
    }


async def get_stunt(pool: asyncpg.Pool, stunt_id: int, *, actor_id: int | None = None):
    async with pool.acquire() as conn, conn.transaction(isolation="repeatable_read", readonly=True):
        row = await _fetch_stunt(conn, stunt_id, require_alive=True)
        if not row:
            raise NotFoundError("ไม่พบ stunt")
        if actor_id is not None:
            mode = await _pilot_stunt_read_mode(conn, actor_id, row["event_id"])
            if mode == "published" and row["status"] != "published":
                raise ForbiddenError("ไม่มีสิทธิ์สนามสำหรับอ่านฉากร่างของงานนี้")
        return _out(dict(row))


_CODE_PREFIX = "CODE_"


async def _next_stunt_code(conn: asyncpg.Connection, event_id: int) -> str:
    """คำนวณรหัสฉากถัดไป (CODE_01..CODE_99, CODE_100) ภายใต้ transaction lock ต่อ event"""
    await conn.execute("SELECT pg_advisory_xact_lock(73001, $1)", event_id)
    rows = await conn.fetch(
        "SELECT code FROM stunts"
        " WHERE event_id = $1 AND deleted_at IS NULL AND code ~ '^CODE_[0-9]+$'",
        event_id,
    )
    max_num = max((int(row["code"].split("_", 1)[1]) for row in rows), default=0)
    return f"{_CODE_PREFIX}{max_num + 1:02d}"


async def create_stunt(pool: asyncpg.Pool, actor_id: int, event_id: int, data: dict) -> dict:
    async with pool.acquire() as conn:
        async with conn.transaction():
            await require_event_permission(conn, actor_id, event_id, "MANAGE_STUNTS")
            await lock_content(conn, event_id)
            stand_id = data.get("stand_id")
            if not stand_id:
                stand_id = await conn.fetchval(
                    "SELECT id FROM stands WHERE event_id = $1 AND deleted_at IS NULL ORDER BY id LIMIT 1",
                    event_id,
                )
                if not stand_id:
                    raise ValidationError("ต้องสร้าง stand ก่อน")
            stand = await conn.fetchrow(
                "SELECT rows, cols, sub_rows, sub_cols FROM stands WHERE id = $1 AND event_id = $2 AND deleted_at IS NULL",
                stand_id, event_id,
            )
            if not stand:
                raise ValidationError("stand ไม่อยู่ใน event นี้")
            gw = stand["cols"] * stand["sub_cols"]
            gh = stand["rows"] * stand["sub_rows"]

            side = data.get("side") or "A"
            if side not in ("A", "B"):
                raise ValidationError("side ต้องเป็น A หรือ B")

            code = (data.get("code") or "").strip()
            if not code:
                code = await _next_stunt_code(conn, event_id)

            try:
                sid = await conn.fetchval(
                    "INSERT INTO stunts (event_id, stand_id, side, code, title,"
                    " section, notes, order_index, is_main, grid_width, grid_height, created_by, updated_by, owner_name)"
                    " VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$12,$13) RETURNING id",
                    event_id, stand_id, side, code, data["title"],
                    data.get("section"), data.get("notes"),
                    data.get("order_index", 0), data.get("is_main", False), gw, gh, actor_id,
                    (data.get("owner_name") or "").strip() or None,
                )
            except asyncpg.UniqueViolationError:
                raise ConflictError("code ซ้ำใน event นี้")

            await AuditLogger("stunts").log(
                conn, "CREATE_STUNT", str(actor_id), "web",
                user_id=actor_id, entity_type="stunt", entity_id=str(sid),
                new_values={"event_id": event_id, "code": code},
            )
            note_activity(f'สร้างภาพแปรอักษร {data.get("title") or code} ในงาน #{event_id}')
            return _out(dict(await _fetch_stunt(conn, sid)))


async def _copy_stunt_grid(
    conn: asyncpg.Connection, source: asyncpg.Record, target: asyncpg.Record,
) -> list[int | None] | None:
    grid = _json(source["grid_data"])
    if not grid:
        return None
    width = target["cols"] * target["sub_cols"]
    height = target["rows"] * target["sub_rows"]
    if (source["grid_width"], source["grid_height"]) != (width, height) or (
        source["sub_rows"], source["sub_cols"]
    ) != (target["sub_rows"], target["sub_cols"]):
        raise ValidationError("ขนาดกริดหรือช่องต่อที่นั่งไม่ตรงกัน กรุณาเลือกแสตนขนาดเดียวกับต้นทาง")

    rows = await conn.fetch("""
        SELECT src.id AS source_id, dst.id AS target_id
        FROM palette_colors src
        JOIN palettes sp ON sp.id = src.palette_id AND sp.event_id = $3 AND sp.deleted_at IS NULL
        JOIN palettes dp ON dp.id = $2 AND dp.event_id = $4 AND dp.deleted_at IS NULL
        JOIN palette_colors dst ON dst.palette_id = dp.id AND dst.deleted_at IS NULL
          AND dst.code = src.code AND lower(dst.hex) = lower(src.hex)
        WHERE src.palette_id = $1 AND src.deleted_at IS NULL
    """, source["palette_id"], target["palette_id"], source["event_id"], target["event_id"])
    color_map = {row["source_id"]: row["target_id"] for row in rows}
    if any(color is not None and color not in color_map for color in grid):
        raise ValidationError(f"ชุดสีด้าน {source['side']} ของปลายทางต้องมีรหัสสีและค่าสีตรงกับฉากต้นทาง")
    copied = [color_map[color] if color is not None else None for color in grid]
    _validate(copied, width, height, color_map.values())
    return copied


async def copy_stunt(
    pool: asyncpg.Pool, actor_id: int, event_id: int, *, source_event_id: int,
    source_stunt_id: int, stand_id: int, code: str | None,
) -> dict:
    if source_event_id == event_id:
        raise ValidationError("เลือกฉากจากโครงการอื่น")
    async with pool.acquire() as conn, conn.transaction():
        source_mode = await _pilot_stunt_read_mode(conn, actor_id, source_event_id)
        await require_event_permission(conn, actor_id, event_id, "MANAGE_STUNTS")
        await lock_content(conn, event_id)
        source = await conn.fetchrow("""
            SELECT s.*, st.sub_rows, st.sub_cols,
                   CASE WHEN s.side = 'A' THEN e.palette_a_id ELSE e.palette_b_id END AS palette_id
            FROM stunts s
            JOIN events e ON e.id = s.event_id AND e.deleted_at IS NULL AND e.project_mode = 'card_stunt'
            JOIN stands st ON st.id = s.stand_id AND st.event_id = s.event_id AND st.deleted_at IS NULL
            WHERE s.id = $1 AND s.event_id = $2 AND s.deleted_at IS NULL
            FOR SHARE OF s
        """, source_stunt_id, source_event_id)
        if not source:
            raise NotFoundError("ไม่พบฉากต้นทาง")
        if source_mode == "published" and source["status"] != "published":
            raise ForbiddenError("ไม่มีสิทธิ์สนามสำหรับคัดลอกฉากร่างของงานนี้")
        target = await conn.fetchrow("""
            SELECT st.event_id, st.rows, st.cols, st.sub_rows, st.sub_cols,
                   CASE WHEN $3::text = 'A' THEN e.palette_a_id ELSE e.palette_b_id END AS palette_id
            FROM stands st
            JOIN events e ON e.id = st.event_id AND e.deleted_at IS NULL AND e.project_mode = 'card_stunt'
            WHERE st.id = $1 AND st.event_id = $2 AND st.deleted_at IS NULL
        """, stand_id, event_id, source["side"])
        if not target:
            raise ValidationError("แสตนปลายทางไม่อยู่ในโครงการนี้")
        if not source["reference_image_path"] and not _json(source["grid_data"]):
            raise ValidationError("ฉากต้นทางยังไม่มีรูปหรือตารางสี")
        grid = await _copy_stunt_grid(conn, source, target)
        copy_code = (code or "").strip() or await _next_stunt_code(conn, event_id)
        try:
            sid = await conn.fetchval("""
                INSERT INTO stunts (
                    event_id, stand_id, side, code, title, section, notes, owner_name, order_index,
                    is_main, grid_width, grid_height, grid_data, reference_transform, created_by, updated_by
                )
                SELECT $1,$2,$3,$4,$5,$6,$7,$8,coalesce(max(order_index), -1) + 1,
                       $9,$10,$11,$12::jsonb,$13,$14,$14
                FROM stunts WHERE event_id = $1 AND deleted_at IS NULL
                RETURNING id
            """, event_id, stand_id, source["side"], copy_code, source["title"], source["section"],
                source["notes"], source["owner_name"], source["is_main"], target["cols"] * target["sub_cols"],
                target["rows"] * target["sub_rows"], json.dumps(grid) if grid is not None else None,
                source["reference_transform"], actor_id)
        except asyncpg.UniqueViolationError as e:
            raise ConflictError("รหัสฉากซ้ำในโครงการปลายทาง") from e
        try:
            reference = media.copy_stunt_image(sid, source["reference_image_path"])
            thumbnail = media.copy_stunt_image(sid, source["thumbnail_path"])
            await conn.execute("""
                UPDATE stunts SET reference_image_path = $2, thumbnail_path = $3 WHERE id = $1
            """, sid, reference, thumbnail)
            from services.events_service import _bump_version
            await _bump_version(conn, event_id)
            await AuditLogger("stunts").log(
                conn, "COPY_STUNT", str(actor_id), "web",
                user_id=actor_id, entity_type="stunt", entity_id=str(sid),
                new_values={"event_id": event_id, "code": copy_code,
                            "source_event_id": source_event_id, "source_stunt_id": source_stunt_id},
            )
            return _out(dict(await _fetch_stunt(conn, sid)))
        except BaseException:
            media.delete_stunt_files(sid)
            raise


async def update_stunt(pool: asyncpg.Pool, actor_id: int, stunt_id: int, data: dict) -> dict:
    async with pool.acquire() as conn:
        async with conn.transaction():
            row = await _fetch_stunt(conn, stunt_id, require_alive=True)
            if not row:
                raise NotFoundError("ไม่พบ stunt")
            await require_event_permission(conn, actor_id, row["event_id"], "MANAGE_STUNTS")
            await lock_content(conn, row["event_id"])
            sets, params = [], []
            for col in ("code", "title", "section", "notes", "order_index", "status", "side", "is_main"):
                if data.get(col) is not None:
                    val = data[col].strip() if col == "code" else data[col]
                    if col == "code" and not val:
                        raise ValidationError("รหัสฉากต้องไม่ว่าง")
                    params.append(val)
                    sets.append(f"{col} = ${len(params)}")
            if "owner_name" in data:
                params.append((data["owner_name"] or "").strip() or None)
                sets.append(f"owner_name = ${len(params)}")
            if data.get("reference_transform") is not None:
                params.append(json.dumps(data["reference_transform"]))
                sets.append(f"reference_transform = ${len(params)}::jsonb")
            if sets:
                from services.events_service import _bump_version
                await _bump_version(conn, row["event_id"])
                sets.append("updated_by = $" + str(len(params) + 1))
                params.append(actor_id)
                sets.append("updated_at = NOW()")
                params.append(stunt_id)
                try:
                    await conn.execute(f"UPDATE stunts SET {', '.join(sets)} WHERE id = ${len(params)}", *params)
                except asyncpg.UniqueViolationError:
                    raise ConflictError("code ซ้ำใน event นี้")
            await AuditLogger("stunts").log(
                conn, "UPDATE_STUNT", str(actor_id), "web",
                user_id=actor_id, entity_type="stunt", entity_id=str(stunt_id),
                old_values={"id": stunt_id}, new_values=data,
            )
            row = await conn.fetchrow("SELECT title, code FROM stunts WHERE id = $1", stunt_id)
            label = (row["title"] or row["code"]) if row else stunt_id
            note_activity(f'แก้ไขภาพแปรอักษร {label}')
            return _out(dict(await _fetch_stunt(conn, stunt_id)))


async def delete_stunt(pool: asyncpg.Pool, actor_id: int, stunt_id: int) -> None:
    async with pool.acquire() as conn:
        async with conn.transaction():
            row = await conn.fetchrow(
                "SELECT id, event_id FROM stunts WHERE id = $1 AND deleted_at IS NULL", stunt_id,
            )
            if not row:
                raise NotFoundError("ไม่พบ stunt")
            await require_event_permission(conn, actor_id, row["event_id"], "MANAGE_STUNTS")
            await lock_content(conn, row["event_id"])
            from services.events_service import _bump_version
            await _bump_version(conn, row["event_id"])
            await conn.execute("UPDATE stunts SET deleted_at = NOW() WHERE id = $1", stunt_id)
            await AuditLogger("stunts").log(
                conn, "DELETE_STUNT", str(actor_id), "web",
                user_id=actor_id, entity_type="stunt", entity_id=str(stunt_id),
            )

    # ลบไฟล์ media (reference/thumb) หลัง commit — best-effort กัน orphan บนดิสก์
    media.delete_stunt_files(stunt_id)


async def reorder_stunts(pool: asyncpg.Pool, actor_id: int, event_id: int, order: list) -> None:
    async with pool.acquire() as conn:
        async with conn.transaction():
            await require_event_permission(conn, actor_id, event_id, "MANAGE_STUNTS")
            await lock_content(conn, event_id)
            existing = {
                r["id"] for r in await conn.fetch(
                    "SELECT id FROM stunts WHERE event_id = $1 AND deleted_at IS NULL", event_id,
                )
            }
            if set(order) != existing:
                raise ValidationError("order ต้องครอบคลุมทุก stunt ใน event นี้แบบไม่ซ้ำ")
            for i, sid in enumerate(order):
                await conn.execute(
                    "UPDATE stunts SET order_index = $1, updated_at = NOW(), updated_by = $2 WHERE id = $3",
                    i, actor_id, sid,
                )
            await AuditLogger("stunts").log(
                conn, "REORDER_STUNTS", str(actor_id), "web",
                user_id=actor_id, entity_type="event", entity_id=str(event_id),
                new_values={"order": order},
            )


async def update_grid(pool: asyncpg.Pool, actor_id: int, stunt_id: int, data: dict) -> dict:
    """ตรวจ + บันทึก grid ใหม่ + snapshot revision (ใน transaction เดียว)."""
    async with pool.acquire() as conn:
        async with conn.transaction():
            # fetch พร้อม grid_data เดิม (STUNT_COLS ไม่มี grid_data — ต้องดึงแยกสำหรับ snapshot)
            row = await conn.fetchrow(
                "SELECT id, event_id, side, grid_width, grid_height, grid_data"
                " FROM stunts WHERE id = $1 AND deleted_at IS NULL", stunt_id,
            )
            if not row:
                raise NotFoundError("ไม่พบ stunt")
            await require_event_permission(conn, actor_id, row["event_id"], "MANAGE_STUNTS")
            await lock_content(conn, row["event_id"])

            # palette มาจาก event ตาม side ของฉาก (ชุดสีระดับงาน)
            if row["side"] == "A":
                palette_id = await conn.fetchval(
                    "SELECT palette_a_id FROM events WHERE id = $1", row["event_id"],
                )
            else:
                palette_id = await conn.fetchval(
                    "SELECT palette_b_id FROM events WHERE id = $1", row["event_id"],
                )
            allowed = await _color_ids(conn, palette_id)

            grid = data.get("grid_data")
            if grid is None:
                raise ValidationError("ต้องระบุ grid_data")
            _validate(grid, row["grid_width"], row["grid_height"], allowed)

            from services.events_service import _bump_version
            await _bump_version(conn, row["event_id"])

            await conn.execute(
                "UPDATE stunts SET grid_data = $1::jsonb, updated_at = NOW(), updated_by = $2 WHERE id = $3",
                json.dumps(grid), actor_id, stunt_id,
            )
            # grid ถูกแก้ → ต้อง re-publish ⇒ status กลับ ready
            await conn.execute(
                "UPDATE stunts SET status = 'ready' WHERE id = $1 AND status = 'published'", stunt_id,
            )

            await _snapshot_revision(conn, stunt_id, actor_id, data.get("note"), row)

            await AuditLogger("stunts").log(
                conn, "UPDATE_GRID", str(actor_id), "web",
                user_id=actor_id, entity_type="stunt", entity_id=str(stunt_id),
                new_values={"grid_width": row["grid_width"], "grid_height": row["grid_height"]},
            )
            return _out(dict(await _fetch_stunt(conn, stunt_id)))


async def get_grid(pool: asyncpg.Pool, stunt_id: int, *, actor_id: int | None = None) -> dict:
    """อ่าน grid เต็มสำหรับ Pixel Studio — `StuntOut` ตั้งใจไม่พก payload 1MB มาทุก list."""
    async with pool.acquire() as conn, conn.transaction(isolation="repeatable_read", readonly=True):
        row = await conn.fetchrow(
            "SELECT event_id, status, grid_width, grid_height, grid_data FROM stunts"
            " WHERE id = $1 AND deleted_at IS NULL", stunt_id,
        )
        if not row:
            raise NotFoundError("ไม่พบ stunt")
        if actor_id is not None:
            mode = await _pilot_stunt_read_mode(conn, actor_id, row["event_id"])
            if mode == "published" and row["status"] != "published":
                raise ForbiddenError("ไม่มีสิทธิ์สนามสำหรับอ่านฉากร่างของงานนี้")
        # ยังไม่เคยบันทึก → คืน array ว่าง (frontend จะสร้าง grid เปล่าตามขนาด)
        return {
            "grid_width": row["grid_width"],
            "grid_height": row["grid_height"],
            "grid_data": _json(row["grid_data"]) or [],
        }


def _validate(grid, w, h, allowed):
    if grid is None:
        return
    if not isinstance(grid, list):
        raise ValidationError("grid_data ต้องเป็น array")
    if len(grid) != w * h:
        raise ValidationError(f"grid ยาว {len(grid)} แต่ควรเป็น {w * h}")
    allowed = set(allowed or [])
    for v in grid:
        if v is not None and int(v) not in allowed:
            raise ValidationError(f"grid มีสี {v} ที่ไม่อยู่ใน palette")


async def _color_ids(conn, palette_id):
    if not palette_id:
        return []
    return [
        r["id"] for r in await conn.fetch(
            "SELECT id FROM palette_colors WHERE palette_id = $1 AND deleted_at IS NULL", palette_id,
        )
    ]


async def _snapshot_revision(conn, stunt_id, actor_id, note, row):
    next_no = await conn.fetchval(
        "SELECT COALESCE(MAX(revision_no), 0) + 1 FROM stunt_revisions WHERE stunt_id = $1", stunt_id,
    )
    await conn.execute(
        "INSERT INTO stunt_revisions (stunt_id, revision_no, grid_width, grid_height, grid_data, note, created_by)"
        " VALUES ($1,$2,$3,$4,$5,$6,$7)",
        stunt_id, next_no, row["grid_width"], row["grid_height"],
        row["grid_data"], note, actor_id,
    )
    # prune เก็บแค่ REVISION_RETENTION ล่าสุด
    await conn.execute(
        "DELETE FROM stunt_revisions WHERE stunt_id = $1 AND revision_no <= ("
        " SELECT COALESCE(MAX(revision_no), 0) - $2 FROM stunt_revisions WHERE stunt_id = $1"
        ")",
        stunt_id, settings.REVISION_RETENTION,
    )


async def list_revisions(pool: asyncpg.Pool, stunt_id: int, *, actor_id: int | None = None) -> list:
    async with pool.acquire() as conn, conn.transaction(isolation="repeatable_read", readonly=True):
        if actor_id is not None:
            event_id = await conn.fetchval(
                "SELECT event_id FROM stunts WHERE id = $1 AND deleted_at IS NULL", stunt_id,
            )
            if event_id is None:
                raise NotFoundError("ไม่พบ stunt")
            mode = await _pilot_stunt_read_mode(conn, actor_id, event_id)
            if mode != "all":
                raise ForbiddenError("ไม่มีสิทธิ์สนามสำหรับอ่านประวัติฉากร่างของงานนี้")
        rows = await conn.fetch(
            "SELECT id, revision_no, grid_width, grid_height, note, created_by, created_at"
            " FROM stunt_revisions WHERE stunt_id = $1 ORDER BY revision_no DESC",
            stunt_id,
        )
        return [dict(r) for r in rows]


async def restore_revision(pool: asyncpg.Pool, actor_id: int, stunt_id: int, revision_id: int) -> dict:
    async with pool.acquire() as conn:
        async with conn.transaction():
            # fetch พร้อม grid_data เดิม (STUNT_COLS ไม่มี grid_data — ต้องดึงแยกสำหรับ snapshot)
            stunt = await conn.fetchrow(
                "SELECT id, event_id, side, grid_width, grid_height, grid_data"
                " FROM stunts WHERE id = $1 AND deleted_at IS NULL", stunt_id,
            )
            if not stunt:
                raise NotFoundError("ไม่พบ stunt")
            await require_event_permission(conn, actor_id, stunt["event_id"], "MANAGE_REVISIONS")
            await lock_content(conn, stunt["event_id"])
            rev = await conn.fetchrow(
                "SELECT * FROM stunt_revisions WHERE id = $1 AND stunt_id = $2", revision_id, stunt_id,
            )
            if not rev:
                raise NotFoundError("ไม่พบ revision")
            from services.events_service import _bump_version
            await _bump_version(conn, stunt["event_id"])
            await conn.execute(
                "UPDATE stunts SET grid_width = $1, grid_height = $2, grid_data = $3,"
                " status = 'ready', updated_at = NOW(), updated_by = $4 WHERE id = $5",
                rev["grid_width"], rev["grid_height"], rev["grid_data"], actor_id, stunt_id,
            )
            await _snapshot_revision(conn, stunt_id, actor_id, f"restore revision {rev['revision_no']}", stunt)
            await AuditLogger("stunts").log(
                conn, "RESTORE_REVISION", str(actor_id), "web",
                user_id=actor_id, entity_type="stunt", entity_id=str(stunt_id),
                new_values={"revision_id": revision_id, "revision_no": rev["revision_no"]},
            )
            return _out(dict(await _fetch_stunt(conn, stunt_id)))


async def upload_reference(pool: asyncpg.Pool, actor_id: int, stunt_id: int, content: bytes, filename: str) -> dict:
    await check_rate_limit(
        [f"pixelstand:ratelimit:upload:user:{actor_id}"],
        settings.BULK_OP_RATE_LIMIT_MAX, settings.BULK_OP_RATE_LIMIT_WINDOW_SECONDS,
    )
    stunt = await get_stunt(pool, stunt_id)
    async with pool.acquire() as conn:
        async with conn.transaction():
            await require_event_permission(conn, actor_id, stunt["event_id"], "MANAGE_STUNTS")
            await lock_content(conn, stunt["event_id"])
            paths = await media.save_reference(stunt_id, content, filename)
            from services.events_service import _bump_version
            await _bump_version(conn, stunt["event_id"])
            await conn.execute(
                "UPDATE stunts SET reference_image_path = $1, thumbnail_path = $2, updated_at = NOW(), updated_by = $3 WHERE id = $4",
                paths["reference_image_path"], paths["thumbnail_path"], actor_id, stunt_id,
            )
            await AuditLogger("stunts").log(
                conn, "UPLOAD_REFERENCE", str(actor_id), "web",
                user_id=actor_id, entity_type="stunt", entity_id=str(stunt_id),
            )
            return _out(dict(await _fetch_stunt(conn, stunt_id)))


def _real_photo_out(row) -> dict:
    d = dict(row)
    image_path = d.pop("image_path", None)
    thumb_path = d.pop("thumbnail_path", None)
    d["image_url"] = media.signed_url(image_path) or ""
    d["thumbnail_url"] = media.signed_url(thumb_path)
    return d


_REAL_PHOTO_SELECT = (
    "p.id, p.stunt_id, p.event_id, p.image_path, p.thumbnail_path, p.caption,"
    " p.uploaded_by, COALESCE(NULLIF(BTRIM(u.display_name), ''), u.username) AS uploaded_by_name,"
    " p.created_at"
)


async def list_real_photos(pool: asyncpg.Pool, stunt_id: int, *, actor_id: int | None = None) -> list[dict]:
    async with pool.acquire() as conn, conn.transaction(isolation="repeatable_read", readonly=True):
        stunt = await conn.fetchrow(
            "SELECT event_id, status FROM stunts WHERE id = $1 AND deleted_at IS NULL",
            stunt_id,
        )
        if not stunt:
            raise NotFoundError("ไม่พบ stunt")
        if actor_id is not None:
            mode = await _pilot_stunt_read_mode(conn, actor_id, stunt["event_id"])
            if mode == "published" and stunt["status"] != "published":
                raise ForbiddenError("ไม่มีสิทธิ์สนามสำหรับอ่านฉากร่างของงานนี้")
        rows = await conn.fetch(
            f"SELECT {_REAL_PHOTO_SELECT} FROM stunt_real_photos p"
            " LEFT JOIN users u ON u.id = p.uploaded_by"
            " WHERE p.stunt_id = $1 AND p.deleted_at IS NULL"
            " ORDER BY p.created_at DESC, p.id DESC",
            stunt_id,
        )
        return [_real_photo_out(r) for r in rows]


MAX_REAL_PHOTOS_PER_STUNT = 20


async def upload_real_photo(
    pool: asyncpg.Pool,
    actor_id: int,
    stunt_id: int,
    content: bytes,
    filename: str,
    caption: str | None = None,
) -> dict:
    await check_rate_limit(
        [f"pixelstand:ratelimit:upload:user:{actor_id}"],
        settings.BULK_OP_RATE_LIMIT_MAX, settings.BULK_OP_RATE_LIMIT_WINDOW_SECONDS,
    )
    clean_caption = (caption or "").strip()[:200] or None
    stunt = await get_stunt(pool, stunt_id)
    async with pool.acquire() as conn:
        async with conn.transaction():
            await require_event_permission(conn, actor_id, stunt["event_id"], "MANAGE_STUNTS")
            await conn.execute(
                "SELECT id FROM stunts WHERE id = $1 AND deleted_at IS NULL FOR UPDATE",
                stunt_id,
            )
            current_count = await conn.fetchval(
                "SELECT COUNT(*) FROM stunt_real_photos WHERE stunt_id = $1 AND deleted_at IS NULL",
                stunt_id,
            )
            if current_count >= MAX_REAL_PHOTOS_PER_STUNT:
                raise ValidationError(f"อัปโหลดรูปจริงได้ไม่เกิน {MAX_REAL_PHOTOS_PER_STUNT} รูปต่อฉาก")
            paths = await media.save_real_photo(stunt_id, content, filename)
            photo_id = await conn.fetchval(
                "INSERT INTO stunt_real_photos (event_id, stunt_id, image_path, thumbnail_path, caption, uploaded_by)"
                " VALUES ($1, $2, $3, $4, $5, $6) RETURNING id",
                stunt["event_id"], stunt_id, paths["image_path"], paths["thumbnail_path"], clean_caption, actor_id,
            )
            await AuditLogger("stunts").log(
                conn, "UPLOAD_REAL_PHOTO", str(actor_id), "web",
                user_id=actor_id, entity_type="stunt", entity_id=str(stunt_id),
                new_values={"photo_id": photo_id},
            )
            row = await conn.fetchrow(
                f"SELECT {_REAL_PHOTO_SELECT} FROM stunt_real_photos p"
                " LEFT JOIN users u ON u.id = p.uploaded_by"
                " WHERE p.id = $1",
                photo_id,
            )
            return _real_photo_out(row)


async def delete_real_photo(pool: asyncpg.Pool, actor_id: int, stunt_id: int, photo_id: int) -> None:
    stunt = await get_stunt(pool, stunt_id)
    async with pool.acquire() as conn:
        async with conn.transaction():
            await require_event_permission(conn, actor_id, stunt["event_id"], "MANAGE_STUNTS")
            deleted_id = await conn.fetchval(
                "UPDATE stunt_real_photos SET deleted_at = NOW()"
                " WHERE id = $1 AND stunt_id = $2 AND deleted_at IS NULL RETURNING id",
                photo_id, stunt_id,
            )
            if not deleted_id:
                raise NotFoundError("ไม่พบรูปจริง")
            await AuditLogger("stunts").log(
                conn, "DELETE_REAL_PHOTO", str(actor_id), "web",
                user_id=actor_id, entity_type="stunt", entity_id=str(stunt_id),
                old_values={"photo_id": photo_id},
            )


def _parse_hex_rgb(hex_str: str | None) -> tuple[int, int, int]:
    h = (hex_str or "").strip().lstrip("#")
    if len(h) == 3:
        h = "".join(ch * 2 for ch in h)
    if len(h) != 6:
        return (220, 222, 226)
    try:
        return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))
    except ValueError:
        return (220, 222, 226)


async def render_grid_preview_png(pool: asyncpg.Pool, stunt_id: int, version: str | None = None) -> bytes | None:
    """เรนเดอร์ภาพพรีวิวพิกเซลจริงจาก `grid_data` เป็น PNG (ขยาย nearest-neighbor) + cache ใน Redis."""
    cache_key = f"pixelstand:preview:{int(stunt_id)}:{version}" if version else None
    if cache_key:
        cached = await cache.get_bytes(cache_key)
        if cached:
            return cached

    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            "SELECT event_id, grid_width, grid_height, grid_data FROM stunts"
            " WHERE id = $1 AND deleted_at IS NULL",
            stunt_id,
        )
        if not row:
            raise NotFoundError("ไม่พบ stunt")
        w, h = int(row["grid_width"]), int(row["grid_height"])
        grid = _json(row["grid_data"]) or []
        if w <= 0 or h <= 0 or len(grid) != w * h or all(v is None for v in grid):
            return None

        color_rows = await conn.fetch(
            "SELECT pc.id, pc.hex FROM palette_colors pc"
            " JOIN palettes p ON p.id = pc.palette_id"
            " WHERE p.event_id = $1 AND p.deleted_at IS NULL AND pc.deleted_at IS NULL",
            row["event_id"],
        )

    palette_rgb = {int(c["id"]): _parse_hex_rgb(c["hex"]) for c in color_rows}
    empty_r, empty_g, empty_b = (244, 245, 247)
    buf = bytearray(w * h * 3)
    for i, val in enumerate(grid):
        p = i * 3
        if val is None:
            buf[p], buf[p + 1], buf[p + 2] = empty_r, empty_g, empty_b
        else:
            r, g, b = palette_rgb.get(int(val), (200, 204, 210))
            buf[p], buf[p + 1], buf[p + 2] = r, g, b

    img = Image.frombytes("RGB", (w, h), bytes(buf))
    scale = max(1, min(8, 360 // max(w, h)))
    if scale > 1:
        img = img.resize((w * scale, h * scale), Image.Resampling.NEAREST)

    out = io.BytesIO()
    img.save(out, format="PNG", optimize=True)
    png_bytes = out.getvalue()
    if cache_key:
        await cache.set_bytes(cache_key, png_bytes, ttl=3600)
    return png_bytes


async def stats(pool: asyncpg.Pool, stunt_id: int, *, actor_id: int | None = None) -> dict:
    # ⚠️ ต้องดึง grid_data แยก — `STUNT_COLS` ตั้งใจไม่พก payload 1MB ใน list
    async with pool.acquire() as conn, conn.transaction(isolation="repeatable_read", readonly=True):
        row = await conn.fetchrow(
            "SELECT event_id, status, grid_width, grid_height, grid_data FROM stunts"
            " WHERE id = $1 AND deleted_at IS NULL", stunt_id,
        )
        if not row:
            raise NotFoundError("ไม่พบ stunt")
        if actor_id is not None:
            mode = await _pilot_stunt_read_mode(conn, actor_id, row["event_id"])
            if mode == "published" and row["status"] != "published":
                raise ForbiddenError("ไม่มีสิทธิ์สนามสำหรับอ่านฉากร่างของงานนี้")
    data = _json(row["grid_data"]) or []
    c = {}
    filled = 0
    for v in data:
        if v is not None:
            filled += 1
            c[str(v)] = c.get(str(v), 0) + 1
    total = row["grid_width"] * row["grid_height"]
    return {"total_cells": total, "filled": filled, "color_counts": c}
