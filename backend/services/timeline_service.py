"""
Timeline service — frames + action tracks/clips + lyric clips + compile/resolve.

โครงสร้าง: section → frames (สี/อุปกรณ์) + tracks→clips (ท่าทาง) + lyric_clips
.compile = คำนวณ start_ms จากบีต · .seat_cues = resolve คำสั่งเฉพาะที่นั่ง (พร้อม mirror มุมนักเรียน)
"""
import json

import asyncpg

from core.cheering import compute_frame_timings, seat_count, validate_seat_grid
from core.exceptions import NotFoundError, ValidationError
from core.logger import AuditLogger
from core.rbac import require_event_permission

FRAME_COLS = (
    "id, section_id, order_index, code, name, cue, insight, beats, lyric_line,"
    " lyric_highlight, grid_data, grid_l, grid_r, notes, created_at, updated_at"
)


def _json(v):
    return json.loads(v) if isinstance(v, str) else v


def _frame_out(row) -> dict:
    d = dict(row)
    for col in ("grid_data", "grid_l", "grid_r"):
        d[col] = _json(d.get(col))
    return d


async def _section_ctx(conn, section_id: int):
    row = await conn.fetchrow(
        "SELECT s.id, s.event_id, s.stand_id, s.slot_mode, s.bpm, s.default_beats, s.status,"
        " s.code, s.title, s.kind, st.rows, st.cols, st.zones, e.project_mode"
        " FROM sections s JOIN stands st ON st.id = s.stand_id"
        " JOIN events e ON e.id = s.event_id"
        " WHERE s.id = $1 AND s.deleted_at IS NULL",
        section_id,
    )
    if not row:
        raise NotFoundError("ไม่พบ section")
    if row["project_mode"] != "cheering_stand":
        raise ValidationError("ฟีเจอร์นี้ใช้ได้เฉพาะโหมดแสตนเชียร์ (cheering_stand)")
    return row


async def _bump(conn, ctx) -> None:
    """bump events.version ให้ viewer/ETag เห็นการเปลี่ยนแปลง."""
    from services.events_service import _bump_version
    await _bump_version(conn, ctx["event_id"])


async def _allowed_prop_ids(conn, event_id: int) -> set:
    rows = await conn.fetch("SELECT id FROM props WHERE event_id = $1 AND deleted_at IS NULL", event_id)
    return {r["id"] for r in rows}


async def _validate_frame_grids(conn, ctx, data: dict) -> dict:
    size = seat_count(ctx["rows"], ctx["cols"])
    allowed = await _allowed_prop_ids(conn, ctx["event_id"])
    out = {"grid_data": None, "grid_l": None, "grid_r": None}
    if ctx["slot_mode"] == "dual":
        if data.get("grid_l") is not None:
            out["grid_l"] = validate_seat_grid(data["grid_l"], size, allowed)
        if data.get("grid_r") is not None:
            out["grid_r"] = validate_seat_grid(data["grid_r"], size, allowed)
    else:
        if data.get("grid_data") is not None:
            out["grid_data"] = validate_seat_grid(data["grid_data"], size, allowed)
    return out


# ── frames ─────────────────────────────────────────────────────────

async def list_frames(pool: asyncpg.Pool, section_id: int) -> list:
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            f"SELECT {FRAME_COLS} FROM frames WHERE section_id = $1 AND deleted_at IS NULL"
            " ORDER BY order_index, id", section_id,
        )
        return [_frame_out(r) for r in rows]


async def get_frame(pool: asyncpg.Pool, frame_id: int) -> dict:
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            f"SELECT {FRAME_COLS} FROM frames WHERE id = $1 AND deleted_at IS NULL", frame_id,
        )
        if not row:
            raise NotFoundError("ไม่พบเฟรม")
        return _frame_out(row)


async def create_frame(pool: asyncpg.Pool, actor_id: int, section_id: int, data: dict) -> dict:
    async with pool.acquire() as conn:
        async with conn.transaction():
            ctx = await _section_ctx(conn, section_id)
            await require_event_permission(conn, actor_id, ctx["event_id"], "MANAGE_SECTIONS")
            grids = await _validate_frame_grids(conn, ctx, data)
            fid = await conn.fetchval(
                "INSERT INTO frames (section_id, order_index, code, name, cue, insight, beats,"
                " lyric_line, lyric_highlight, grid_data, grid_l, grid_r, notes)"
                " VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10::jsonb,$11::jsonb,$12::jsonb,$13) RETURNING id",
                section_id, data.get("order_index", 0), data.get("code"), data.get("name"),
                data.get("cue"), data.get("insight"), data.get("beats"), data.get("lyric_line"),
                data.get("lyric_highlight"),
                json.dumps(grids["grid_data"]) if grids["grid_data"] is not None else None,
                json.dumps(grids["grid_l"]) if grids["grid_l"] is not None else None,
                json.dumps(grids["grid_r"]) if grids["grid_r"] is not None else None,
                data.get("notes"),
            )
            await AuditLogger("timeline").log(
                conn, "CREATE_FRAME", str(actor_id), "web",
                user_id=actor_id, entity_type="frame", entity_id=str(fid),
                new_values={"section_id": section_id},
            )
            await _bump(conn, ctx)
            return _frame_out(await conn.fetchrow(f"SELECT {FRAME_COLS} FROM frames WHERE id = $1", fid))


async def update_frame(pool: asyncpg.Pool, actor_id: int, frame_id: int, data: dict) -> dict:
    async with pool.acquire() as conn:
        async with conn.transaction():
            row = await conn.fetchrow(
                "SELECT id, section_id FROM frames WHERE id = $1 AND deleted_at IS NULL", frame_id,
            )
            if not row:
                raise NotFoundError("ไม่พบเฟรม")
            ctx = await _section_ctx(conn, row["section_id"])
            await require_event_permission(conn, actor_id, ctx["event_id"], "MANAGE_SECTIONS")
            sets, params = [], []
            for col in ("order_index", "code", "name", "cue", "insight", "beats",
                        "lyric_line", "lyric_highlight", "notes"):
                if col in data and data[col] is not None:
                    params.append(data[col])
                    sets.append(f"{col} = ${len(params)}")
            # grids: ตรวจตาม slot_mode (ส่งเฉพาะตัวที่ส่งมา)
            grid_data = {k: v for k, v in data.items() if k in ("grid_data", "grid_l", "grid_r") and v is not None}
            if grid_data:
                grids = await _validate_frame_grids(conn, ctx, grid_data)
                for col in ("grid_data", "grid_l", "grid_r"):
                    if col in grid_data:
                        params.append(json.dumps(grids[col]))
                        sets.append(f"{col} = ${len(params)}::jsonb")
            if sets:
                sets.append("updated_at = NOW()")
                params.append(frame_id)
                await conn.execute(f"UPDATE frames SET {', '.join(sets)} WHERE id = ${len(params)}", *params)
            await AuditLogger("timeline").log(
                conn, "UPDATE_FRAME", str(actor_id), "web",
                user_id=actor_id, entity_type="frame", entity_id=str(frame_id),
            )
            await _bump(conn, ctx)
            return _frame_out(await conn.fetchrow(f"SELECT {FRAME_COLS} FROM frames WHERE id = $1", frame_id))


async def delete_frame(pool: asyncpg.Pool, actor_id: int, frame_id: int) -> None:
    async with pool.acquire() as conn:
        async with conn.transaction():
            row = await conn.fetchrow(
                "SELECT id, section_id FROM frames WHERE id = $1 AND deleted_at IS NULL", frame_id,
            )
            if not row:
                raise NotFoundError("ไม่พบเฟรม")
            ctx = await _section_ctx(conn, row["section_id"])
            await require_event_permission(conn, actor_id, ctx["event_id"], "MANAGE_SECTIONS")
            await conn.execute("UPDATE frames SET deleted_at = NOW() WHERE id = $1", frame_id)
            await _bump(conn, ctx)


async def reorder_frames(pool: asyncpg.Pool, actor_id: int, section_id: int, order: list) -> None:
    async with pool.acquire() as conn:
        async with conn.transaction():
            ctx = await _section_ctx(conn, section_id)
            await require_event_permission(conn, actor_id, ctx["event_id"], "MANAGE_SECTIONS")
            existing = {
                r["id"] for r in await conn.fetch(
                    "SELECT id FROM frames WHERE section_id = $1 AND deleted_at IS NULL", section_id,
                )
            }
            if set(order) != existing:
                raise ValidationError("order ต้องครอบคลุมทุกเฟรมใน section นี้แบบไม่ซ้ำ")
            for i, fid in enumerate(order):
                await conn.execute("UPDATE frames SET order_index = $1, updated_at = NOW() WHERE id = $2", i, fid)
            await _bump(conn, ctx)


async def import_frames(pool: asyncpg.Pool, actor_id: int, section_id: int, content: bytes, filename: str) -> dict:
    """นำเข้าเฟรมจาก CSV (คอลัมน์ name/code/beats — รองรับหัวภาษาไทย ชื่อ/รหัส/บีต)."""
    import csv
    import io

    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ValidationError("ไฟล์ CSV ต้องเป็น UTF-8")
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise ValidationError("ไฟล์ CSV ว่างหรือไม่มีหัวตาราง")
    existing = await list_frames(pool, section_id)
    base = len(existing)
    inserted = 0
    errors: list[str] = []
    for i, row in enumerate(reader):
        name = (row.get("name") or row.get("ชื่อ") or "").strip()
        code = (row.get("code") or row.get("รหัส") or "").strip() or None
        beats_raw = (row.get("beats") or row.get("บีต") or "").strip()
        beats = int(beats_raw) if beats_raw.isdigit() else None
        if not name and not code:
            errors.append(f"แถว {i + 2}: ไม่มีชื่อ/รหัส")
            continue
        try:
            await create_frame(pool, actor_id, section_id, {
                "name": name or None, "code": code, "beats": beats, "order_index": base + inserted,
            })
            inserted += 1
        except Exception as e:  # noqa: BLE001
            errors.append(f"แถว {i + 2}: {e}")
    return {"inserted": inserted, "errors": errors}


# ── action tracks + clips ──────────────────────────────────────────

async def list_tracks(pool: asyncpg.Pool, section_id: int) -> list:
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            "SELECT id, section_id, name, order_index FROM action_tracks"
            " WHERE section_id = $1 ORDER BY order_index, id", section_id,
        )
        return [dict(r) for r in rows]


async def create_track(pool: asyncpg.Pool, actor_id: int, section_id: int, data: dict) -> dict:
    async with pool.acquire() as conn:
        async with conn.transaction():
            ctx = await _section_ctx(conn, section_id)
            await require_event_permission(conn, actor_id, ctx["event_id"], "MANAGE_SECTIONS")
            tid = await conn.fetchval(
                "INSERT INTO action_tracks (section_id, name, order_index) VALUES ($1,$2,$3) RETURNING id",
                section_id, data["name"], data.get("order_index", 0),
            )
            await _bump(conn, ctx)
            return dict(await conn.fetchrow(
                "SELECT id, section_id, name, order_index FROM action_tracks WHERE id = $1", tid,
            ))


async def update_track(pool: asyncpg.Pool, actor_id: int, track_id: int, data: dict) -> dict:
    async with pool.acquire() as conn:
        async with conn.transaction():
            row = await conn.fetchrow("SELECT section_id FROM action_tracks WHERE id = $1", track_id)
            if not row:
                raise NotFoundError("ไม่พบแทร็กท่า")
            ctx = await _section_ctx(conn, row["section_id"])
            await require_event_permission(conn, actor_id, ctx["event_id"], "MANAGE_SECTIONS")
            sets, params = [], []
            for col in ("name", "order_index"):
                if data.get(col) is not None:
                    params.append(data[col])
                    sets.append(f"{col} = ${len(params)}")
            if sets:
                sets.append("updated_at = NOW()")
                params.append(track_id)
                await conn.execute(f"UPDATE action_tracks SET {', '.join(sets)} WHERE id = ${len(params)}", *params)
            await _bump(conn, ctx)
            return dict(await conn.fetchrow(
                "SELECT id, section_id, name, order_index FROM action_tracks WHERE id = $1", track_id,
            ))


async def delete_track(pool: asyncpg.Pool, actor_id: int, track_id: int) -> None:
    async with pool.acquire() as conn:
        async with conn.transaction():
            row = await conn.fetchrow("SELECT section_id FROM action_tracks WHERE id = $1", track_id)
            if not row:
                raise NotFoundError("ไม่พบแทร็กท่า")
            ctx = await _section_ctx(conn, row["section_id"])
            await require_event_permission(conn, actor_id, ctx["event_id"], "MANAGE_SECTIONS")
            await conn.execute("DELETE FROM action_tracks WHERE id = $1", track_id)
            await _bump(conn, ctx)


def _normalize_target(ctx, target_type: str, target) -> dict:
    target = target or {}
    if target_type == "global":
        return {}
    if target_type == "zone":
        name = (target.get("zone") or "").strip()
        zones = _json(ctx["zones"]) or []
        if not any(z.get("name") == name for z in zones):
            raise ValidationError(f"ไม่พบโซน '{name}' ในแสตน")
        return {"zone": name}
    # individual
    seats = target.get("seats") or []
    norm = []
    for s in seats:
        r = s.get("row", s.get("r"))
        c = s.get("col", s.get("c"))
        if r is None or c is None:
            raise ValidationError("target individual ต้องมี seats [{row,col}]")
        if not (0 <= int(r) < ctx["rows"] and 0 <= int(c) < ctx["cols"]):
            raise ValidationError(f"ที่นั่ง ({r},{c}) อยู่นอกแสตน")
        norm.append({"row": int(r), "col": int(c)})
    if not norm:
        raise ValidationError("target individual ต้องมีอย่างน้อย 1 ที่นั่ง")
    return {"seats": norm}


async def _track_ctx(conn, track_id: int):
    row = await conn.fetchrow(
        "SELECT t.section_id, s.event_id, s.stand_id, st.rows, st.cols, st.zones, e.project_mode"
        " FROM action_tracks t JOIN sections s ON s.id = t.section_id"
        " JOIN stands st ON st.id = s.stand_id"
        " JOIN events e ON e.id = s.event_id WHERE t.id = $1",
        track_id,
    )
    if not row:
        raise NotFoundError("ไม่พบแทร็กท่า")
    if row["project_mode"] != "cheering_stand":
        raise ValidationError("ฟีเจอร์นี้ใช้ได้เฉพาะโหมดแสตนเชียร์ (cheering_stand)")
    return row


async def list_clips(pool: asyncpg.Pool, track_id: int) -> list:
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            "SELECT id, track_id, action_id, target_type, target, start_ms, duration_ms"
            " FROM action_clips WHERE track_id = $1 ORDER BY start_ms, id", track_id,
        )
        return [{**dict(r), "target": _json(r["target"]) or {}} for r in rows]


async def create_clip(pool: asyncpg.Pool, actor_id: int, track_id: int, data: dict) -> dict:
    async with pool.acquire() as conn:
        async with conn.transaction():
            ctx = await _track_ctx(conn, track_id)
            await require_event_permission(conn, actor_id, ctx["event_id"], "MANAGE_SECTIONS")
            ok = await conn.fetchval(
                "SELECT 1 FROM actions WHERE id = $1 AND event_id = $2 AND deleted_at IS NULL",
                data["action_id"], ctx["event_id"],
            )
            if not ok:
                raise ValidationError("action ไม่อยู่ใน event นี้")
            target = _normalize_target(ctx, data["target_type"], data.get("target"))
            cid = await conn.fetchval(
                "INSERT INTO action_clips (track_id, action_id, target_type, target, start_ms, duration_ms)"
                " VALUES ($1,$2,$3,$4::jsonb,$5,$6) RETURNING id",
                track_id, data["action_id"], data["target_type"], json.dumps(target),
                data["start_ms"], data["duration_ms"],
            )
            await _bump(conn, ctx)
            r = await conn.fetchrow(
                "SELECT id, track_id, action_id, target_type, target, start_ms, duration_ms"
                " FROM action_clips WHERE id = $1", cid,
            )
            return {**dict(r), "target": _json(r["target"]) or {}}


async def update_clip(pool: asyncpg.Pool, actor_id: int, clip_id: int, data: dict) -> dict:
    async with pool.acquire() as conn:
        async with conn.transaction():
            row = await conn.fetchrow("SELECT track_id FROM action_clips WHERE id = $1", clip_id)
            if not row:
                raise NotFoundError("ไม่พบคลิปท่า")
            ctx = await _track_ctx(conn, row["track_id"])
            await require_event_permission(conn, actor_id, ctx["event_id"], "MANAGE_SECTIONS")
            sets, params = [], []
            if data.get("action_id") is not None:
                ok = await conn.fetchval(
                    "SELECT 1 FROM actions WHERE id = $1 AND event_id = $2 AND deleted_at IS NULL",
                    data["action_id"], ctx["event_id"],
                )
                if not ok:
                    raise ValidationError("action ไม่อยู่ใน event นี้")
                params.append(data["action_id"])
                sets.append(f"action_id = ${len(params)}")
            if data.get("target_type") is not None or data.get("target") is not None:
                tt = data.get("target_type")
                if tt is None:
                    tt = await conn.fetchval("SELECT target_type FROM action_clips WHERE id = $1", clip_id)
                target = _normalize_target(ctx, tt, data.get("target", {}))
                params.append(tt)
                sets.append(f"target_type = ${len(params)}")
                params.append(json.dumps(target))
                sets.append(f"target = ${len(params)}::jsonb")
            for col in ("start_ms", "duration_ms"):
                if data.get(col) is not None:
                    params.append(data[col])
                    sets.append(f"{col} = ${len(params)}")
            if sets:
                sets.append("updated_at = NOW()")
                params.append(clip_id)
                await conn.execute(f"UPDATE action_clips SET {', '.join(sets)} WHERE id = ${len(params)}", *params)
            await _bump(conn, ctx)
            r = await conn.fetchrow(
                "SELECT id, track_id, action_id, target_type, target, start_ms, duration_ms"
                " FROM action_clips WHERE id = $1", clip_id,
            )
            return {**dict(r), "target": _json(r["target"]) or {}}


async def delete_clip(pool: asyncpg.Pool, actor_id: int, clip_id: int) -> None:
    async with pool.acquire() as conn:
        async with conn.transaction():
            row = await conn.fetchrow("SELECT track_id FROM action_clips WHERE id = $1", clip_id)
            if not row:
                raise NotFoundError("ไม่พบคลิปท่า")
            ctx = await _track_ctx(conn, row["track_id"])
            await require_event_permission(conn, actor_id, ctx["event_id"], "MANAGE_SECTIONS")
            await conn.execute("DELETE FROM action_clips WHERE id = $1", clip_id)
            await _bump(conn, ctx)


# ── lyric clips ────────────────────────────────────────────────────

async def list_lyrics(pool: asyncpg.Pool, section_id: int) -> list:
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            "SELECT id, section_id, text, kind, start_ms, duration_ms, order_index"
            " FROM lyric_clips WHERE section_id = $1 ORDER BY start_ms, order_index, id", section_id,
        )
        return [dict(r) for r in rows]


async def create_lyric(pool: asyncpg.Pool, actor_id: int, section_id: int, data: dict) -> dict:
    async with pool.acquire() as conn:
        async with conn.transaction():
            ctx = await _section_ctx(conn, section_id)
            await require_event_permission(conn, actor_id, ctx["event_id"], "MANAGE_SECTIONS")
            lid = await conn.fetchval(
                "INSERT INTO lyric_clips (section_id, text, kind, start_ms, duration_ms, order_index)"
                " VALUES ($1,$2,$3,$4,$5,$6) RETURNING id",
                section_id, data["text"], data["kind"], data["start_ms"], data["duration_ms"],
                data.get("order_index", 0),
            )
            await _bump(conn, ctx)
            return dict(await conn.fetchrow(
                "SELECT id, section_id, text, kind, start_ms, duration_ms, order_index"
                " FROM lyric_clips WHERE id = $1", lid,
            ))


async def update_lyric(pool: asyncpg.Pool, actor_id: int, lyric_id: int, data: dict) -> dict:
    async with pool.acquire() as conn:
        async with conn.transaction():
            row = await conn.fetchrow("SELECT section_id FROM lyric_clips WHERE id = $1", lyric_id)
            if not row:
                raise NotFoundError("ไม่พบคำร้อง")
            ctx = await _section_ctx(conn, row["section_id"])
            await require_event_permission(conn, actor_id, ctx["event_id"], "MANAGE_SECTIONS")
            sets, params = [], []
            for col in ("text", "kind", "start_ms", "duration_ms", "order_index"):
                if data.get(col) is not None:
                    params.append(data[col])
                    sets.append(f"{col} = ${len(params)}")
            if sets:
                sets.append("updated_at = NOW()")
                params.append(lyric_id)
                await conn.execute(f"UPDATE lyric_clips SET {', '.join(sets)} WHERE id = ${len(params)}", *params)
            await _bump(conn, ctx)
            return dict(await conn.fetchrow(
                "SELECT id, section_id, text, kind, start_ms, duration_ms, order_index"
                " FROM lyric_clips WHERE id = $1", lyric_id,
            ))


async def delete_lyric(pool: asyncpg.Pool, actor_id: int, lyric_id: int) -> None:
    async with pool.acquire() as conn:
        async with conn.transaction():
            row = await conn.fetchrow("SELECT section_id FROM lyric_clips WHERE id = $1", lyric_id)
            if not row:
                raise NotFoundError("ไม่พบคำร้อง")
            ctx = await _section_ctx(conn, row["section_id"])
            await require_event_permission(conn, actor_id, ctx["event_id"], "MANAGE_SECTIONS")
            await conn.execute("DELETE FROM lyric_clips WHERE id = $1", lyric_id)
            await _bump(conn, ctx)


# ── compile + resolve ──────────────────────────────────────────────

async def compile_section(conn, ctx) -> dict:
    """รวมเฟรม (พร้อมเวลา) + clips + lyrics + maps (actions/props) ของ section."""
    frames = [
        _frame_out(r) for r in await conn.fetch(
            f"SELECT {FRAME_COLS} FROM frames WHERE section_id = $1 AND deleted_at IS NULL"
            " ORDER BY order_index, id", ctx["id"],
        )
    ]
    timed = compute_frame_timings(ctx["bpm"], ctx["default_beats"], frames)
    clips = [
        {**dict(r), "target": _json(r["target"]) or {}}
        for r in await conn.fetch(
            "SELECT c.id, c.track_id, c.action_id, c.target_type, c.target, c.start_ms, c.duration_ms"
            " FROM action_clips c JOIN action_tracks t ON t.id = c.track_id"
            " WHERE t.section_id = $1 ORDER BY c.start_ms, c.id", ctx["id"],
        )
    ]
    lyrics = [
        dict(r) for r in await conn.fetch(
            "SELECT id, section_id, text, kind, start_ms, duration_ms, order_index"
            " FROM lyric_clips WHERE section_id = $1 ORDER BY start_ms, order_index, id", ctx["id"],
        )
    ]
    actions = {
        r["id"]: r["name"] for r in await conn.fetch(
            "SELECT id, name FROM actions WHERE event_id = $1 AND deleted_at IS NULL", ctx["event_id"],
        )
    }
    props = {
        r["id"]: {"id": r["id"], "name": r["name"], "short": r["short"], "color_hex": r["color_hex"]}
        for r in await conn.fetch(
            "SELECT id, name, short, color_hex FROM props WHERE event_id = $1 AND deleted_at IS NULL",
            ctx["event_id"],
        )
    }
    return {"timed_frames": timed, "clips": clips, "lyrics": lyrics, "actions": actions, "props": props}


def _overlaps(clip, start_ms: int, end_ms: int) -> bool:
    return clip["start_ms"] < end_ms and (clip["start_ms"] + clip["duration_ms"]) > start_ms


def _target_includes(target_type: str, target: dict, seat_row: int, seat_col: int, zones_by_name: dict) -> bool:
    if target_type == "global":
        return True
    if target_type == "zone":
        cells = zones_by_name.get(target.get("zone"), [])
        return any(int(c.get("row")) == seat_row and int(c.get("col")) == seat_col for c in cells)
    if target_type == "individual":
        return any(int(s.get("row")) == seat_row and int(s.get("col")) == seat_col
                   for s in target.get("seats", []))
    return False


def seat_cues(ctx, compiled: dict, seat_row: int, seat_col: int) -> dict:
    """resolve คำสั่งเฉพาะที่นั่ง (mirror เป็นมุมนักเรียน) — คืน frames + props_used + lyrics."""
    cols = ctx["cols"]
    idx = seat_row * cols + seat_col
    zones = _json(ctx["zones"]) or []
    zones_by_name = {z.get("name"): z.get("cells", []) for z in zones}
    props = compiled["props"]
    actions = compiled["actions"]
    clips = compiled["clips"]
    out_frames = []
    props_used = set()
    for f in compiled["timed_frames"]:
        end_ms = f["start_ms"] + f["duration_ms"]
        cue = {
            "code": f.get("code"), "name": f.get("name"), "cue": f.get("cue"),
            "beats": f["beats"], "start_ms": f["start_ms"], "duration_ms": f["duration_ms"],
        }
        if f.get("grid_data") is not None:
            pid = f["grid_data"][idx] if idx < len(f["grid_data"]) else None
            cue["prop"] = pid
            if pid is not None:
                props_used.add(pid)
        else:
            gl = f.get("grid_l") or []
            gr = f.get("grid_r") or []
            jl = gl[idx] if idx < len(gl) else None   # judge-left = student-right
            jr = gr[idx] if idx < len(gr) else None   # judge-right = student-left
            cue["prop_student_left"] = jr
            cue["prop_student_right"] = jl
            for pid in (jl, jr):
                if pid is not None:
                    props_used.add(pid)
        active = []
        for c in clips:
            if _overlaps(c, f["start_ms"], end_ms) and _target_includes(
                c["target_type"], c["target"], seat_row, seat_col, zones_by_name
            ):
                name = actions.get(c["action_id"])
                if name:
                    active.append(name)
        cue["actions"] = active
        active_lyrics = [
            ly["text"] for ly in compiled["lyrics"]
            if ly["start_ms"] < end_ms and (ly["start_ms"] + ly["duration_ms"]) > f["start_ms"] and ly["text"]
        ]
        cue["lyrics"] = active_lyrics
        out_frames.append(cue)
    return {
        "frames": out_frames,
        "props_used": [props[pid] for pid in sorted(props_used) if pid in props],
    }
