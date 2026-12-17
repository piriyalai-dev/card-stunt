import json
from uuid import uuid4

import asyncpg

from core import media
from core.exceptions import ConflictError, NotFoundError, ValidationError, ForbiddenError
from core.live_state_cache import live_state_cache
from core.logger import AuditLogger
from services.field_runs_service import lock_content
from services import release_service
from core.rbac import require_permission, require_event_permission, get_user_role, get_role_info

EVENT_COLUMNS = (
    "id, slug, name, description, event_date, status,"
    " version, published_version, public_access_enabled, watermark_enabled, viewer_locked,"
    " viewer_access_start, viewer_access_end, showcase_enabled, palette_a_id, palette_b_id,"
    " live_stunt_id, live_is_active, created_at, updated_at"
)


async def _bump_version(conn: asyncpg.Connection, event_id: int) -> int:
    """bump events.version (ใน transaction เดียวกับ mutation) — ขับ cache/ETag."""
    return await conn.fetchval(
        "UPDATE events SET version = version + 1, updated_at = NOW() WHERE id = $1 RETURNING version",
        event_id,
    )


def _slugify(name: str) -> str:
    import re
    s = name.strip().lower()
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return s or "event"


async def _gen_slug(conn: asyncpg.Connection, base: str) -> str:
    slug = base
    n = 2
    while await conn.fetchval("SELECT 1 FROM events WHERE slug = $1", slug):
        slug = f"{base}-{n}"
        n += 1
    return slug


async def list_events(pool: asyncpg.Pool, user_id: int | None = None) -> list:
    async with pool.acquire() as conn:
        if user_id is None:
            rows = await conn.fetch(
                f"SELECT {EVENT_COLUMNS} FROM events WHERE deleted_at IS NULL AND project_mode = 'card_stunt' ORDER BY id DESC"
            )
            return [dict(r) for r in rows]

        # RBAC ตาม role: admin/super/designer/staff → เห็นทุกงาน · student → 403
        from core.config import settings
        is_super = bool(settings.SUPER_ADMIN_ID and int(user_id) == int(settings.SUPER_ADMIN_ID))
        role = await get_user_role(conn, user_id)
        if role is None:
            raise ForbiddenError("Access Denied: ไม่พบผู้ใช้")
        if is_super or get_role_info(role)["is_admin"] or role in ("designer", "staff"):
            rows = await conn.fetch(
                f"SELECT {EVENT_COLUMNS} FROM events WHERE deleted_at IS NULL AND project_mode = 'card_stunt' ORDER BY id DESC"
            )
        else:
            raise ForbiddenError("Access Denied: นักเรียนเข้าถึงส่วนจัดการไม่ได้")
        return [dict(r) for r in rows]


async def get_event(pool: asyncpg.Pool, event_id: int):
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            f"SELECT {EVENT_COLUMNS} FROM events"
            " WHERE id = $1 AND deleted_at IS NULL AND project_mode = 'card_stunt'", event_id,
        )
        if not row:
            raise NotFoundError("ไม่พบ event")
        return dict(row)


async def create_event(pool: asyncpg.Pool, actor_id: int, data: dict):
    async with pool.acquire() as conn:
        async with conn.transaction():
            await require_permission(conn, actor_id, "MANAGE_EVENTS")
            slug = data.get("slug") or await _gen_slug(conn, _slugify(data["name"]))
            try:
                eid = await conn.fetchval(
                    "INSERT INTO events (slug, name, description, event_date, project_mode, created_by, updated_by)"
                    " VALUES ($1, $2, $3, $4, 'card_stunt', $5, $5) RETURNING id",
                    slug, data["name"], data.get("description"), data.get("event_date"),
                    actor_id,
                )
            except asyncpg.UniqueViolationError:
                raise ConflictError("slug นี้ถูกใช้แล้ว")
            await AuditLogger("events").log(
                conn, "CREATE_EVENT", str(actor_id), "web",
                user_id=actor_id, entity_type="event", entity_id=str(eid),
                new_values={"slug": slug, "name": data["name"]},
            )
            return dict(await conn.fetchrow(
                f"SELECT {EVENT_COLUMNS} FROM events WHERE id = $1", eid,
            ))


async def update_event(pool: asyncpg.Pool, actor_id: int, event_id: int, data: dict):
    async with pool.acquire() as conn:
        async with conn.transaction():
            await require_event_permission(conn, actor_id, event_id, "MANAGE_EVENTS")
            row = await conn.fetchrow(
                "SELECT id FROM events"
                " WHERE id = $1 AND deleted_at IS NULL AND project_mode = 'card_stunt'",
                event_id,
            )
            if not row:
                raise NotFoundError("ไม่พบ event")
            # palette A/B ต้องเป็นของ event นี้ (หรือ global)
            for pid in (data.get("palette_a_id"), data.get("palette_b_id")):
                if pid is not None:
                    ok = await conn.fetchval(
                        "SELECT 1 FROM palettes WHERE id = $1 AND (event_id = $2 OR event_id IS NULL) AND deleted_at IS NULL",
                        pid, event_id,
                    )
                    if not ok:
                        raise ValidationError("palette ไม่อยู่ใน event นี้")

            # dict ของ col → SQL expression (กัน assign คอลัมน์ซ้ำ: clear window แล้วตั้งค่าใหม่)
            assignments: dict[str, str] = {}
            params = []
            for col in ("name", "description", "event_date", "status",
                        "public_access_enabled", "palette_a_id", "palette_b_id",
                        "watermark_enabled", "viewer_locked"):
                if data.get(col) is not None:
                    params.append(data[col])
                    assignments[col] = f"${len(params)}"
            if data.get("clear_access_window"):
                assignments["viewer_access_start"] = "NULL"
                assignments["viewer_access_end"] = "NULL"
            for col in ("viewer_access_start", "viewer_access_end"):
                if data.get(col) is not None:
                    params.append(data[col])
                    assignments[col] = f"${len(params)}"
            if data.get("slug"):
                params.append(data["slug"])
                assignments["slug"] = f"${len(params)}"
            if assignments:
                await _bump_version(conn, event_id)
                params.append(event_id)
                sets = [f"{col} = {expr}" for col, expr in assignments.items()]
                await conn.execute(
                    f"UPDATE events SET {', '.join(sets)} WHERE id = ${len(params)}", *params,
                )
            await AuditLogger("events").log(
                conn, "UPDATE_EVENT", str(actor_id), "web",
                user_id=actor_id, entity_type="event", entity_id=str(event_id),
                old_values={"id": event_id}, new_values=data,
            )
            return dict(await conn.fetchrow(
                f"SELECT {EVENT_COLUMNS} FROM events WHERE id = $1", event_id,
            ))


async def delete_event(pool: asyncpg.Pool, actor_id: int, event_id: int):
    """soft delete event + soft-cascade children (DB CASCADE ใช้กับ hard delete เท่านั้น)."""
    async with pool.acquire() as conn:
        async with conn.transaction():
            await require_event_permission(conn, actor_id, event_id, "MANAGE_EVENTS")
            row = await conn.fetchrow(
                "SELECT id FROM events"
                " WHERE id = $1 AND deleted_at IS NULL AND project_mode = 'card_stunt'",
                event_id,
            )
            if not row:
                raise NotFoundError("ไม่พบ event")
            await conn.execute("UPDATE stunts SET deleted_at = NOW() WHERE event_id = $1 AND deleted_at IS NULL", event_id)
            await conn.execute("UPDATE seat_rosters SET deleted_at = NOW() WHERE event_id = $1 AND deleted_at IS NULL", event_id)
            await conn.execute("UPDATE stands SET deleted_at = NOW() WHERE event_id = $1 AND deleted_at IS NULL", event_id)
            await conn.execute("UPDATE palettes SET deleted_at = NOW() WHERE event_id = $1 AND deleted_at IS NULL", event_id)
            # live_queue ไม่มี soft-delete → hard delete
            await conn.execute("DELETE FROM live_queue WHERE event_id = $1", event_id)
            await conn.execute("UPDATE events SET deleted_at = NOW() WHERE id = $1", event_id)
            await AuditLogger("events").log(
                conn, "DELETE_EVENT", str(actor_id), "web",
                user_id=actor_id, entity_type="event", entity_id=str(event_id),
            )


async def duplicate_event(pool: asyncpg.Pool, actor_id: int, event_id: int, data: dict):
    """ลอก event + stands + palettes(+colors) + stunts(+grids) ใน transaction เดียว — ไม่ลอก live/revisions."""
    async with pool.acquire() as conn:
        async with conn.transaction():
            await require_event_permission(conn, actor_id, event_id, "MANAGE_EVENTS")
            src = await conn.fetchrow(
                "SELECT id FROM events"
                " WHERE id = $1 AND deleted_at IS NULL AND project_mode = 'card_stunt'",
                event_id,
            )
            if not src:
                raise NotFoundError("ไม่พบ event")
            slug = data.get("slug") or await _gen_slug(conn, _slugify(data["name"]))
            try:
                new_id = await conn.fetchval(
                    "INSERT INTO events (slug, name, description, event_date, project_mode, created_by, updated_by)"
                    " VALUES ($1, $2, $3, $4, 'card_stunt', $5, $5) RETURNING id",
                    slug, data["name"], None, None, actor_id,
                )
            except asyncpg.UniqueViolationError:
                raise ConflictError("slug นี้ถูกใช้แล้ว")

            # stands
            stand_map = {}
            for s in await conn.fetch(
                "SELECT id, name, rows, cols, sub_rows, sub_cols, seat_aspect_ratio, row_direction,"
                " col_direction, row_label_style, col_label_style, row_label_prefix, col_label_prefix,"
                " blocked_seats, zones FROM stands WHERE event_id = $1 AND deleted_at IS NULL ORDER BY id",
                event_id,
            ):
                sid = await conn.fetchval(
                    "INSERT INTO stands (event_id, name, rows, cols, sub_rows, sub_cols,"
                    " seat_aspect_ratio, row_direction, col_direction, row_label_style, col_label_style,"
                    " row_label_prefix, col_label_prefix, blocked_seats, zones)"
                    " VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14,$15) RETURNING id",
                    new_id, s["name"], s["rows"], s["cols"], s["sub_rows"], s["sub_cols"],
                    s["seat_aspect_ratio"], s["row_direction"], s["col_direction"],
                    s["row_label_style"], s["col_label_style"], s["row_label_prefix"],
                    s["col_label_prefix"], s["blocked_seats"], s["zones"],
                )
                stand_map[s["id"]] = sid

            # palettes + colors
            palette_map = {}
            for p in await conn.fetch(
                "SELECT id, name, description, is_default FROM palettes"
                " WHERE event_id = $1 AND deleted_at IS NULL ORDER BY id", event_id,
            ):
                pid = await conn.fetchval(
                    "INSERT INTO palettes (event_id, name, description, is_default, created_by)"
                    " VALUES ($1,$2,$3,$4,$5) RETURNING id",
                    new_id, p["name"], p["description"], p["is_default"], actor_id,
                )
                palette_map[p["id"]] = pid
                for c in await conn.fetch(
                    "SELECT code, name_th, hex, text_color, order_index FROM palette_colors"
                    " WHERE palette_id = $1 AND deleted_at IS NULL ORDER BY order_index, id", p["id"],
                ):
                    await conn.execute(
                        "INSERT INTO palette_colors (palette_id, code, name_th, hex, text_color, order_index)"
                        " VALUES ($1,$2,$3,$4,$5,$6)",
                        pid, c["code"], c["name_th"], c["hex"], c["text_color"], c["order_index"],
                    )

            # event palette A/B (remap ผ่าน palette_map)
            src_ev = await conn.fetchrow(
                "SELECT palette_a_id, palette_b_id FROM events WHERE id = $1", event_id,
            )
            await conn.execute(
                "UPDATE events SET palette_a_id = $1, palette_b_id = $2 WHERE id = $3",
                palette_map.get(src_ev["palette_a_id"]), palette_map.get(src_ev["palette_b_id"]), new_id,
            )

            # stunts (side + grid เดียว)
            stunt_map = {}
            for st in await conn.fetch(
                "SELECT id, stand_id, side, code, title, section, notes, order_index,"
                " grid_width, grid_height, grid_data, owner_name FROM stunts"
                " WHERE event_id = $1 AND deleted_at IS NULL ORDER BY order_index, id", event_id,
            ):
                sid = await conn.fetchval(
                    "INSERT INTO stunts (event_id, stand_id, side, code, title,"
                    " section, notes, order_index, grid_width, grid_height, grid_data,"
                    " created_by, updated_by, owner_name)"
                    " VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$12,$13) RETURNING id",
                    new_id, stand_map.get(st["stand_id"]), st["side"], st["code"], st["title"], st["section"],
                    st["notes"], st["order_index"], st["grid_width"], st["grid_height"],
                    st["grid_data"], actor_id, st["owner_name"],
                )
                stunt_map[st["id"]] = sid

            # rosters — copy ข้ามงาน (student_code ใช้ค่าเดิม · ไม่มี access_code แล้ว)
            for r in await conn.fetch(
                "SELECT stand_id, row_index, col_index, row_label, seat_label, student_code, student_name, note"
                " FROM seat_rosters WHERE event_id = $1 AND deleted_at IS NULL ORDER BY id", event_id,
            ):
                await conn.execute(
                    "INSERT INTO seat_rosters (event_id, stand_id, row_index, col_index, row_label,"
                    " seat_label, student_code, student_name, note)"
                    " VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9)",
                    new_id, stand_map.get(r["stand_id"]), r["row_index"], r["col_index"], r["row_label"],
                    r["seat_label"], r["student_code"], r["student_name"], r["note"],
                )

            # position assignments — positions เป็น global ⇒ copy position_id ตรง ๆ
            await conn.execute(
                "INSERT INTO position_assignments (event_id, position_id, pirivoice_user_id,"
                " student_code, student_name, nickname, classroom, note)"
                " SELECT $1, position_id, pirivoice_user_id, student_code, student_name,"
                " nickname, classroom, note FROM position_assignments"
                " WHERE event_id = $2 AND deleted_at IS NULL",
                new_id, event_id,
            )

            # live_queue (remap stunt_id)
            for q in await conn.fetch(
                "SELECT position, stunt_id FROM live_queue WHERE event_id = $1 ORDER BY position", event_id,
            ):
                if q["stunt_id"] in stunt_map:
                    await conn.execute(
                        "INSERT INTO live_queue (event_id, position, stunt_id) VALUES ($1,$2,$3)",
                        new_id, q["position"], stunt_map[q["stunt_id"]],
                    )

            # ── cheering content: props → actions → sections → frames → tracks → clips → lyrics ──
            prop_map = {}
            for p in await conn.fetch(
                "SELECT id, name, short, color_hex, icon, kind, is_default, order_index FROM props"
                " WHERE event_id = $1 AND deleted_at IS NULL ORDER BY order_index, id", event_id,
            ):
                pid = await conn.fetchval(
                    "INSERT INTO props (event_id, name, short, color_hex, icon, kind, is_default, order_index)"
                    " VALUES ($1,$2,$3,$4,$5,$6,$7,$8) RETURNING id",
                    new_id, p["name"], p["short"], p["color_hex"], p["icon"], p["kind"],
                    p["is_default"], p["order_index"],
                )
                prop_map[p["id"]] = pid

            action_map = {}
            for a in await conn.fetch(
                "SELECT id, name, icon, description, order_index FROM actions"
                " WHERE event_id = $1 AND deleted_at IS NULL ORDER BY order_index, id", event_id,
            ):
                aid = await conn.fetchval(
                    "INSERT INTO actions (event_id, name, icon, description, order_index)"
                    " VALUES ($1,$2,$3,$4,$5) RETURNING id",
                    new_id, a["name"], a["icon"], a["description"], a["order_index"],
                )
                action_map[a["id"]] = aid

            section_map = {}
            for s in await conn.fetch(
                "SELECT id, stand_id, order_index, kind, code, title, status, bpm, default_beats,"
                " time_signature, slot_mode, notes FROM sections"
                " WHERE event_id = $1 AND deleted_at IS NULL ORDER BY order_index, id", event_id,
            ):
                new_stand = stand_map.get(s["stand_id"])
                if new_stand is None:
                    continue
                sec_id = await conn.fetchval(
                    "INSERT INTO sections (event_id, stand_id, order_index, kind, code, title, status,"
                    " bpm, default_beats, time_signature, slot_mode, audio_path, notes,"
                    " created_by, updated_by)"
                    " VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14,$14) RETURNING id",
                    new_id, new_stand, s["order_index"], s["kind"], s["code"], s["title"], s["status"],
                    s["bpm"], s["default_beats"], s["time_signature"], s["slot_mode"], None,
                    s["notes"], actor_id,
                )
                section_map[s["id"]] = sec_id

            def _remap_grid(v):
                if v is None:
                    return None
                data = json.loads(v) if isinstance(v, str) else v
                return json.dumps([prop_map.get(x) for x in data])

            for f in await conn.fetch(
                "SELECT id, section_id, order_index, code, name, cue, insight, beats, lyric_line,"
                " lyric_highlight, grid_data, grid_l, grid_r, notes FROM frames"
                " WHERE section_id IN (SELECT id FROM sections WHERE event_id = $1 AND deleted_at IS NULL)"
                " AND deleted_at IS NULL ORDER BY section_id, order_index, id", event_id,
            ):
                if f["section_id"] not in section_map:
                    continue
                await conn.execute(
                    "INSERT INTO frames (section_id, order_index, code, name, cue, insight, beats,"
                    " lyric_line, lyric_highlight, grid_data, grid_l, grid_r, notes)"
                    " VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10::jsonb,$11::jsonb,$12::jsonb,$13)",
                    section_map[f["section_id"]], f["order_index"], f["code"], f["name"], f["cue"],
                    f["insight"], f["beats"], f["lyric_line"], f["lyric_highlight"],
                    _remap_grid(f["grid_data"]), _remap_grid(f["grid_l"]), _remap_grid(f["grid_r"]),
                    f["notes"],
                )

            track_map = {}
            for t in await conn.fetch(
                "SELECT t.id, t.section_id, t.name, t.order_index FROM action_tracks t"
                " JOIN sections s ON s.id = t.section_id WHERE s.event_id = $1 AND s.deleted_at IS NULL"
                " ORDER BY t.section_id, t.order_index, t.id", event_id,
            ):
                if t["section_id"] not in section_map:
                    continue
                tid = await conn.fetchval(
                    "INSERT INTO action_tracks (section_id, name, order_index) VALUES ($1,$2,$3) RETURNING id",
                    section_map[t["section_id"]], t["name"], t["order_index"],
                )
                track_map[t["id"]] = tid

            for c in await conn.fetch(
                "SELECT c.id, c.track_id, c.action_id, c.target_type, c.target, c.start_ms, c.duration_ms"
                " FROM action_clips c JOIN action_tracks t ON t.id = c.track_id"
                " JOIN sections s ON s.id = t.section_id WHERE s.event_id = $1 AND s.deleted_at IS NULL"
                " ORDER BY c.id", event_id,
            ):
                if c["track_id"] not in track_map or c["action_id"] not in action_map:
                    continue
                target = c["target"] if isinstance(c["target"], str) else json.dumps(c["target"] or {})
                await conn.execute(
                    "INSERT INTO action_clips (track_id, action_id, target_type, target, start_ms, duration_ms)"
                    " VALUES ($1,$2,$3,$4::jsonb,$5,$6)",
                    track_map[c["track_id"]], action_map[c["action_id"]], c["target_type"],
                    target, c["start_ms"], c["duration_ms"],
                )

            for ly in await conn.fetch(
                "SELECT l.section_id, l.start_ms, l.duration_ms, l.text, l.kind, l.order_index"
                " FROM lyric_clips l JOIN sections s ON s.id = l.section_id"
                " WHERE s.event_id = $1 AND s.deleted_at IS NULL ORDER BY l.start_ms, l.order_index, l.id",
                event_id,
            ):
                if ly["section_id"] not in section_map:
                    continue
                await conn.execute(
                    "INSERT INTO lyric_clips (section_id, start_ms, duration_ms, text, kind, order_index)"
                    " VALUES ($1,$2,$3,$4,$5,$6)",
                    section_map[ly["section_id"]], ly["start_ms"], ly["duration_ms"],
                    ly["text"], ly["kind"], ly["order_index"],
                )

            await AuditLogger("events").log(
                conn, "DUPLICATE_EVENT", str(actor_id), "web",
                user_id=actor_id, entity_type="event", entity_id=str(new_id),
                new_values={"slug": slug, "name": data["name"], "from": event_id},
            )
            return dict(await conn.fetchrow(f"SELECT {EVENT_COLUMNS} FROM events WHERE id = $1", new_id))


class ReleaseConflict(ConflictError):
    def __init__(self, current: dict):
        super().__init__("ข้อมูลเผยแพร่หรือสถานะรอบสนามเปลี่ยน กรุณาตรวจใหม่")
        self.current = current


def _effective_field_state(*, field_state, field_revision, field_release_id,
                           field_queue_revision, published_version, run) -> str:
    if (run is not None) != (field_state == "open") or (
        run is not None and (
            run["revision"] != field_revision
            or run["release_id"] != field_release_id
            or run["queue_revision"] != field_queue_revision
            or run["published_version"] != published_version
        )
    ):
        return "unknown"
    return field_state


def _review_revision_value(snapshot, *, field_state, field_revision, queue_revision,
                           published_version, event_version, field_release_id):
    return release_service.review_revision(
        content_hash=snapshot["content_hash"],
        field_state=field_state,
        field_revision=field_revision,
        queue_revision=queue_revision,
        published_version=published_version,
        event_version=event_version,
        release_id=str(field_release_id) if field_release_id else None,
    )


async def review_publish(pool: asyncpg.Pool, actor_id: int, event_id: int) -> dict:
    """Read one consistent projection of publish_event. This is not a write authorization."""
    async with pool.acquire() as conn, conn.transaction(isolation="repeatable_read", readonly=True):
        for permission in ("PUBLISH_STUNTS", "VIEW_EVENTS", "VIEW_STUNTS", "CONTROL_LIVE"):
            await require_event_permission(conn, actor_id, event_id, permission)
        event = await conn.fetchrow("""
            SELECT id AS event_id, name, now() AS as_of, version, published_version, field_state,
                   field_revision, field_release_id, field_queue_revision,
                   public_access_enabled, viewer_locked, live_viewer_locked,
                   viewer_access_start, viewer_access_end, palette_a_id, palette_b_id
            FROM events WHERE id = $1 AND deleted_at IS NULL AND project_mode = 'card_stunt'
        """, event_id)
        if event is None:
            raise NotFoundError("ไม่พบ event")
        run = await conn.fetchrow("""
            SELECT revision, release_id, queue_revision, published_version
            FROM field_runs WHERE event_id = $1 AND ended_at IS NULL AND deleted_at IS NULL
        """, event_id)

        palettes = await conn.fetch("""
            SELECT side, p.name, count(c.id)::int AS color_count
            FROM (VALUES ('A', $2::int), ('B', $3::int)) AS sides(side, palette_id)
            LEFT JOIN palettes p ON p.id = sides.palette_id AND p.deleted_at IS NULL
                AND (p.event_id = $1 OR p.event_id IS NULL)
            LEFT JOIN palette_colors c ON c.palette_id = p.id AND c.deleted_at IS NULL
            GROUP BY side, p.name ORDER BY side
        """, event_id, event["palette_a_id"], event["palette_b_id"])

        # Count raw slots: a queue with a missing head is not an empty queue.
        queue_count = await conn.fetchval("SELECT count(*) FROM live_queue WHERE event_id = $1", event_id)
        scenes = []
        queued = 0
        async for row in conn.cursor("""
            WITH slots AS (
                SELECT stunt_id, row_number() OVER (ORDER BY position) AS queue_number
                FROM live_queue WHERE event_id = $1
            )
            SELECT s.id, s.code, s.title, s.side, s.status, s.stand_id, t.name AS stand_name,
                   s.updated_at, q.queue_number,
                   CASE WHEN jsonb_typeof(s.grid_data) = 'array'
                        THEN jsonb_array_length(s.grid_data) > 0 ELSE false END AS has_grid
            FROM stunts s
            LEFT JOIN stands t ON t.id = s.stand_id AND t.event_id = s.event_id AND t.deleted_at IS NULL
            LEFT JOIN slots q ON q.stunt_id = s.id
            WHERE s.event_id = $1 AND s.deleted_at IS NULL
            ORDER BY s.order_index, s.id
        """, event_id, prefetch=100):
            scene = dict(row)
            if not queue_count:
                scene["queue_number"] = len(scenes) + 1
            elif scene["queue_number"] is not None and scene["stand_name"] is not None:
                queued += 1
            updated = scene.pop("updated_at")
            scene["preview_url"] = None
            if scene.pop("has_grid") and scene["stand_name"] is not None:
                version = f"{int(updated.timestamp() * 1000)}-{event['version']}"
                scene["preview_url"] = media.signed_stunt_preview_url(scene["id"], version)
            scenes.append(scene)

        snapshot = await release_service.build_snapshot(conn, event_id)
        baseline = await release_service.latest_manifest(conn, event_id)

    result = dict(event)
    result.pop("palette_a_id")
    result.pop("palette_b_id")
    field_revision = result.pop("field_revision")
    field_release_id = result.pop("field_release_id")
    field_queue_revision = result.pop("field_queue_revision")
    result["field_state"] = _effective_field_state(
        field_state=result["field_state"],
        field_revision=field_revision,
        field_release_id=field_release_id,
        field_queue_revision=field_queue_revision,
        published_version=result["published_version"],
        run=run,
    )
    version = result.pop("version")
    comparison_available, differences = release_service.compare_manifest(baseline, snapshot)
    return {
        **result,
        "projected_version": version if scenes and all(s["stand_name"] is not None for s in scenes) else None,
        "queue_source": "existing" if queue_count else "library",
        "queue_count": queue_count or len(scenes),
        "invalid_queue_count": queue_count - queued if queue_count else sum(s["stand_name"] is None for s in scenes),
        "palettes": [dict(p) for p in palettes],
        "scenes": scenes,
        "snapshot_digest": snapshot["content_hash"],
        "review_revision": _review_revision_value(
            snapshot,
            field_state=result["field_state"],
            field_revision=field_revision,
            queue_revision=field_queue_revision,
            published_version=result["published_version"],
            event_version=version,
            field_release_id=field_release_id,
        ),
        "baseline_release_id": baseline["release_id"] if baseline else None,
        "comparison_available": comparison_available,
        "differences": differences,
    }


async def publish_event(pool: asyncpg.Pool, actor_id: int, event_id: int):
    """ตรวจแล้วตั้งทุก stunt เป็น published + bump published_version + reset live."""
    async with pool.acquire() as conn:
        async with conn.transaction():
            await require_event_permission(conn, actor_id, event_id, "PUBLISH_STUNTS")
            await lock_content(conn, event_id, legacy_only=True)
            row = await conn.fetchrow(
                "SELECT id FROM events"
                " WHERE id = $1 AND deleted_at IS NULL AND project_mode = 'card_stunt'",
                event_id,
            )
            if not row:
                raise NotFoundError("ไม่พบ event")
            has_stand = await conn.fetchval(
                "SELECT 1 FROM stands WHERE event_id = $1 AND deleted_at IS NULL LIMIT 1", event_id,
            )
            has_stunt = await conn.fetchval(
                "SELECT 1 FROM stunts WHERE event_id = $1 AND deleted_at IS NULL LIMIT 1", event_id,
            )
            if not has_stand or not has_stunt:
                raise ValidationError("ต้องมี stand และ stunt อย่างน้อยหนึ่งรายการก่อน publish")

            # seed live_queue จาก stunts (ถ้ายังว่าง) — คิวเริ่มต้น = ลำดับ order_index
            queue_empty = not await conn.fetchval(
                "SELECT 1 FROM live_queue WHERE event_id = $1 LIMIT 1", event_id,
            )
            if queue_empty:
                for i, st in enumerate(await conn.fetch(
                    "SELECT id FROM stunts WHERE event_id = $1 AND deleted_at IS NULL ORDER BY order_index, id",
                    event_id,
                )):
                    await conn.execute(
                        "INSERT INTO live_queue (event_id, position, stunt_id) VALUES ($1,$2,$3)",
                        event_id, i, st["id"],
                    )

            first = await conn.fetchval(
                "SELECT stunt_id FROM live_queue WHERE event_id = $1 ORDER BY position LIMIT 1",
                event_id,
            )
            await conn.execute(
                "UPDATE stunts SET status = 'published' WHERE event_id = $1 AND deleted_at IS NULL",
                event_id,
            )
            await conn.execute(
                "UPDATE events SET published_version = version, published_at = NOW(),"
                " public_access_enabled = TRUE,"
                " live_stunt_id = $2, live_is_active = TRUE, live_updated_at = NOW(), live_updated_by = $3,"
                " updated_at = NOW() WHERE id = $1",
                event_id, first, actor_id,
            )
            await _bump_version(conn, event_id)
            await AuditLogger("events").log(
                conn, "PUBLISH_EVENT", str(actor_id), "web",
                user_id=actor_id, entity_type="event", entity_id=str(event_id),
            )
            result = dict(await conn.fetchrow(f"SELECT {EVENT_COLUMNS} FROM events WHERE id = $1", event_id))
    # commit แล้ว — ล้าง cache ให้ snapshot/probe ถัดไปอ่าน authoritative live state ใหม่
    # (publish เปลี่ยน live_stunt_id/live_is_active โดยไม่ publish SSE)
    live_state_cache.invalidate(event_id)
    return result


async def _release_by_request(conn, event_id: int, request_id):
    return await conn.fetchrow("""
        SELECT release_id, event_id, published_version, content_hash, review_revision,
               created_by, created_at
        FROM release_manifests
        WHERE event_id = $1 AND request_id = $2
    """, event_id, request_id)


def _release_result(row) -> dict:
    return {
        "release_id": str(row["release_id"]),
        "event_id": row["event_id"],
        "published_version": row["published_version"],
        "content_hash": row["content_hash"],
        "published_at": row["created_at"],
    }


async def _release_conflict(conn, event, run) -> ReleaseConflict:
    snapshot = await release_service.build_snapshot(conn, event["id"])
    state = _effective_field_state(
        field_state=event["field_state"],
        field_revision=event["field_revision"],
        field_release_id=event["field_release_id"],
        field_queue_revision=event["field_queue_revision"],
        published_version=event["published_version"],
        run=run,
    )
    return ReleaseConflict({
        "event_id": event["id"],
        "state": state,
        "review_revision": _review_revision_value(
            snapshot,
            field_state=state,
            field_revision=event["field_revision"],
            queue_revision=event["field_queue_revision"],
            published_version=event["published_version"],
            event_version=event["version"],
            field_release_id=event["field_release_id"],
        ),
        "snapshot_digest": snapshot["content_hash"],
        "published_version": event["published_version"],
        "field_revision": event["field_revision"],
        "queue_revision": event["field_queue_revision"],
        "event_version": event["version"],
    })


async def publish_release(pool: asyncpg.Pool, actor_id: int, event_id: int, *,
                          request_id, expected_review_revision: str) -> dict:
    """Publish a reviewed snapshot only while the pilot event is closed."""
    async with pool.acquire() as conn:
        async with conn.transaction():
            await require_event_permission(conn, actor_id, event_id, "PUBLISH_STUNTS")
            prior = await _release_by_request(conn, event_id, request_id)
            if prior is not None:
                event = await conn.fetchrow("""
                    SELECT id, version, published_version, field_state, field_revision,
                           field_release_id, field_queue_revision
                    FROM events WHERE id=$1 AND deleted_at IS NULL AND project_mode='card_stunt'
                """, event_id)
                if event is None:
                    raise NotFoundError("ไม่พบ event")
                run = await conn.fetchrow("""
                    SELECT revision, release_id, queue_revision, published_version
                    FROM field_runs WHERE event_id=$1 AND ended_at IS NULL AND deleted_at IS NULL
                """, event_id)
                if prior["created_by"] != actor_id or prior["review_revision"] != expected_review_revision:
                    raise await _release_conflict(conn, event, run)
                return _release_result(prior)

            await lock_content(conn, event_id)
            event = await conn.fetchrow("""
                SELECT id, version, published_version, field_state, field_revision,
                       field_release_id, field_queue_revision
                FROM events WHERE id=$1 AND deleted_at IS NULL AND project_mode='card_stunt'
            """, event_id)
            if event is None:
                raise NotFoundError("ไม่พบ event")

            prior = await _release_by_request(conn, event_id, request_id)
            if prior is not None:
                run = await conn.fetchrow("""
                    SELECT revision, release_id, queue_revision, published_version
                    FROM field_runs WHERE event_id=$1 AND ended_at IS NULL AND deleted_at IS NULL
                """, event_id)
                if prior["created_by"] != actor_id or prior["review_revision"] != expected_review_revision:
                    raise await _release_conflict(conn, event, run)
                return _release_result(prior)

            run = await conn.fetchrow("""
                SELECT revision, release_id, queue_revision, published_version
                FROM field_runs WHERE event_id=$1 AND ended_at IS NULL AND deleted_at IS NULL
            """, event_id)
            if event["field_state"] != "closed" or run is not None:
                raise await _release_conflict(conn, event, run)

            snapshot = await release_service.build_snapshot(conn, event_id)
            current_revision = _review_revision_value(
                snapshot,
                field_state="closed",
                field_revision=event["field_revision"],
                queue_revision=event["field_queue_revision"],
                published_version=event["published_version"],
                event_version=event["version"],
                field_release_id=event["field_release_id"],
            )
            if current_revision != expected_review_revision:
                raise await _release_conflict(conn, event, run)

            scene_ids = {item["stunt_id"] for item in snapshot["items"]}
            stand_ids = set(snapshot["stand_ids"])
            if (not scene_ids or not stand_ids
                    or any(item["stand_id"] not in stand_ids for item in snapshot["items"])):
                raise ValidationError("ต้องมีแสตนและฉากที่สมบูรณ์ก่อนเผยแพร่")
            if not snapshot["queue"] or any(entry["stunt_id"] not in scene_ids for entry in snapshot["queue"]):
                raise ValidationError("ชุดคิวมีฉากที่เผยแพร่ไม่ได้")

            release_id = uuid4()
            next_published_version = event["version"]
            await conn.execute("""
                INSERT INTO release_manifests (
                    release_id, event_id, published_version, content_hash, items, queue,
                    settings, stand_geometry_hash, palette_hash, request_id, review_revision, created_by
                ) VALUES ($1,$2,$3,$4,$5::jsonb,$6::jsonb,$7::jsonb,$8,$9,$10,$11,$12)
            """, release_id, event_id, next_published_version, snapshot["content_hash"],
                json.dumps(snapshot["items"], ensure_ascii=False),
                json.dumps(snapshot["queue"], ensure_ascii=False),
                json.dumps(snapshot["settings"], ensure_ascii=False),
                snapshot["stand_geometry_hash"], snapshot["palette_hash"],
                request_id, expected_review_revision, actor_id)

            # The database triggers only allow this guarded path inside this transaction.
            await conn.execute(
                "SELECT set_config('pixel.guarded_publish', $1, true)", str(event_id),
            )

            queue_empty = not await conn.fetchval(
                "SELECT 1 FROM live_queue WHERE event_id = $1 LIMIT 1", event_id,
            )
            if queue_empty:
                for i, stunt in enumerate(await conn.fetch(
                    "SELECT id FROM stunts WHERE event_id = $1 AND deleted_at IS NULL"
                    " ORDER BY order_index, id", event_id,
                )):
                    await conn.execute(
                        "INSERT INTO live_queue (event_id, position, stunt_id) VALUES ($1,$2,$3)",
                        event_id, i, stunt["id"],
                    )
            first = await conn.fetchval(
                "SELECT stunt_id FROM live_queue WHERE event_id = $1 ORDER BY position LIMIT 1",
                event_id,
            )
            await conn.execute(
                "UPDATE stunts SET status = 'published'"
                " WHERE event_id = $1 AND deleted_at IS NULL", event_id,
            )
            await conn.execute("""
                UPDATE events SET published_version=$2, published_at=NOW(),
                    public_access_enabled=TRUE, live_stunt_id=$3, live_is_active=TRUE,
                    live_updated_at=NOW(), live_updated_by=$4, field_release_id=$5,
                    updated_at=NOW()
                WHERE id=$1
            """, event_id, next_published_version, first, actor_id, release_id)
            await _bump_version(conn, event_id)
            await AuditLogger("events").log(
                conn, "PUBLISH_RELEASE", str(actor_id), "web",
                user_id=actor_id, entity_type="event", entity_id=str(event_id),
                new_values={
                    "release_id": str(release_id),
                    "request_id": str(request_id),
                    "review_revision": expected_review_revision,
                    "published_version": next_published_version,
                    "content_hash": snapshot["content_hash"],
                },
            )
            row = await conn.fetchrow("""
                SELECT release_id, event_id, published_version, content_hash, created_at
                FROM release_manifests WHERE release_id=$1
            """, release_id)
            result = _release_result(row)
    live_state_cache.invalidate(event_id)
    return result
