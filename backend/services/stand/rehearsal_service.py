"""Business logic สำหรับระบบซ้อมแสตนเชียร์, Studio v1, Live Sync และ Student Review — raw asyncpg."""

from __future__ import annotations

import json
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Literal
from uuid import uuid4

import asyncpg

from core.config import settings
from core.logger import AuditLogger
from core.stand.errors import StandError, conflict, forbidden, invalid, not_found
from core.stand.green_import import parse_files
from core.stand.rbac import require_project_permission
from core.stand.rehearsal import (
    resolve,
    seat_equipment_summary,
    seat_keys,
    seat_label,
    seat_sheet,
    suggest_target_matches,
    validate_kit,
)
from core.stand.rollout import is_valid_uuid4
from core.stand.timeline_compiler import (
    MAX_LYRIC_LINE_CHARS,
    MAX_LYRIC_LINES,
    MAX_RELEASE_BYTES,
    MAX_SAVED_PATTERNS,
    compile_timeline,
    hydrate_legacy_sheet_to_timeline,
    project_compiled_to_sheet,
    validate_timeline_limits,
    validate_timeline_references,
)
from core.stand.timing import compute_frame_timings
from models.stand.rehearsal_schemas import (
    Assignment,
    Equipment,
    GreenFiles,
    KitEdit,
    LiveHeartbeatRequest,
    LiveUpdateRequest,
    PatternsEdit,
    RestoreSongRequest,
    RosterBulkImport,
    Sheet,
    SongEdit,
    SongMetaPatch,
    SongOrder,
    SwapSeatsRequest,
)
from models.stand.timeline_schemas import CompiledIssue, SavedPattern, TimelineSourceDoc
from services.stand._common import (
    acquire_layout_write_lock,
    authorize_extra_project_permission,
    parse_jsonb,
)


def _iso_utc(dt: datetime | None) -> str:
    if dt is None:
        return ""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat()


def _normalize_iso_utc(raw: str | None) -> str:
    if not raw:
        return ""
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc).isoformat()
    except ValueError:
        return raw


def _assert_v1_writes_enabled() -> None:
    if not settings.STAND_STUDIO_V1_WRITES_ENABLED:
        raise StandError(
            "ERR-STAND-V1-WRITES-DISABLED",
            "ฟีเจอร์เขียนข้อมูล Studio 031 ยังไม่เปิดใช้งาน (อยู่ในช่วง Expand rollout)",
            503,
        )


def _is_timeline_v1(raw_meta) -> bool:
    meta = parse_jsonb(raw_meta, {})
    return isinstance(meta, dict) and meta.get("schema_version") == 1


def _layout_meta_snapshot(layout: dict) -> dict:
    return {
        "rows": int(layout["rows"]),
        "cols": int(layout["cols"]),
        "row_direction": layout["row_direction"],
        "col_direction": layout["col_direction"],
        "row_label_style": layout["row_label_style"],
        "col_label_style": layout["col_label_style"],
        "row_label_prefix": layout["row_label_prefix"],
        "col_label_prefix": layout["col_label_prefix"],
        "blocked_seats": list(layout["blocked_seats"]),
    }


def _release_layout_meta_with_fallback(release: dict, live_layout: dict) -> dict:
    """อ่าน layout_meta จาก release หรือ fallback สำหรับ 030 release (DATA-MODEL §6.1)."""
    if isinstance(release.get("layout_meta"), dict):
        return release["layout_meta"]
    return {
        "rows": int(release.get("rows", live_layout["rows"])),
        "cols": int(release.get("cols", live_layout["cols"])),
        "row_direction": release.get("row_direction", live_layout["row_direction"]),
        "col_direction": release.get("col_direction", live_layout["col_direction"]),
        "row_label_style": live_layout["row_label_style"],
        "col_label_style": live_layout["col_label_style"],
        "row_label_prefix": live_layout["row_label_prefix"],
        "col_label_prefix": live_layout["col_label_prefix"],
        "blocked_seats": None,  # unknown สำหรับ 030 release (ไม่เดาจาก live layout)
    }


def _has_unpublished_changes(song_row: dict, layout: dict) -> bool:
    """Conservative dirty detection (DATA-MODEL §6.1)."""
    rel = parse_jsonb(song_row.get("release"), None)
    if not isinstance(rel, dict) or not rel:
        return False
    pub_ver = rel.get("published_version")
    eq_ver = rel.get("equipment_version")
    zones_ver = rel.get("zones_version")
    layout_upd = rel.get("layout_updated_at")
    if pub_ver is None or eq_ver is None or zones_ver is None or not layout_upd:
        return True
    return (
        int(pub_ver) != int(song_row["version"])
        or int(eq_ver) != int(layout["equipment_version"])
        or int(zones_ver) != int(layout["zones_version"])
        or _normalize_iso_utc(str(layout_upd)) != _iso_utc(layout["updated_at"])
    )


def _is_live_stale(live_row: dict | None, now: datetime) -> bool:
    if not live_row or not live_row.get("is_active"):
        return False
    ref = live_row.get("heartbeat_at") or live_row.get("updated_at")
    if ref is None:
        return False
    if ref.tzinfo is None:
        ref = ref.replace(tzinfo=timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    return (now - ref).total_seconds() > settings.STAND_LIVE_STALE_SECONDS


@asynccontextmanager
async def _workspace(
    pool: asyncpg.Pool,
    actor_id: int,
    layout_id: int,
    permission: str,
    action: str | None = None,
    *,
    write: bool = True,
):
    if write:
        async with pool.acquire() as conn, conn.transaction():
            project, layout = await acquire_layout_write_lock(
                conn, actor_id, layout_id, permission
            )
            layout["blocked_seats"] = parse_jsonb(layout["blocked_seats"], [])
            layout["_project"] = project
            kit = Equipment.model_validate(parse_jsonb(layout["equipment"], {}))
            try:
                yield conn, layout, kit
            except ValueError as exc:
                raise invalid("ERR-STAND-REHEARSAL-INVALID", str(exc)) from exc
            if action:
                await AuditLogger("stand.rehearsal").log(
                    conn,
                    action,
                    str(actor_id),
                    "web",
                    user_id=actor_id,
                    entity_type="stand.layout",
                    entity_id=str(layout_id),
                )
    else:
        async with pool.acquire() as conn, conn.transaction(
            isolation="repeatable_read", readonly=True
        ):
            row = await conn.fetchrow(
                """
                SELECT l.*, p.lifecycle AS _project_lifecycle
                FROM stand.layouts l
                JOIN stand.projects p ON p.id = l.project_id
                WHERE l.id = $1 AND l.deleted_at IS NULL AND p.deleted_at IS NULL
                """,
                layout_id,
            )
            if not row:
                raise not_found("LAYOUT")
            await require_project_permission(conn, actor_id, row["project_id"], permission)
            layout = dict(row)
            layout["blocked_seats"] = parse_jsonb(layout["blocked_seats"], [])
            kit = Equipment.model_validate(parse_jsonb(layout["equipment"], {}))
            try:
                yield conn, layout, kit
            except ValueError as exc:
                raise invalid("ERR-STAND-REHEARSAL-INVALID", str(exc)) from exc


async def _song_row(
    conn: asyncpg.Connection,
    layout_id: int,
    song_id: int,
    *,
    for_update: bool = False,
    include_deleted: bool = False,
):
    del_clause = "" if include_deleted else "AND deleted_at IS NULL"
    lock_clause = "FOR UPDATE" if for_update else ""
    row = await conn.fetchrow(
        f"SELECT * FROM stand.songs WHERE layout_id = $1 AND id = $2 {del_clause} {lock_clause}",
        layout_id,
        song_id,
    )
    if not row:
        raise not_found("SONG")
    return row


async def _fetch_zones_map(conn: asyncpg.Connection, layout_id: int) -> dict[int, list]:
    rows = await conn.fetch(
        "SELECT id, cells FROM stand.zones WHERE layout_id = $1 ORDER BY order_index, id",
        layout_id,
    )
    return {int(r["id"]): parse_jsonb(r["cells"], []) for r in rows}


async def _read_lyrics(conn: asyncpg.Connection, song_id: int) -> list[str]:
    rows = await conn.fetch(
        "SELECT text FROM stand.lyric_lines WHERE song_id = $1 ORDER BY line_no",
        song_id,
    )
    return [r["text"] for r in rows]


async def _read_sheet(conn: asyncpg.Connection, row) -> Sheet:
    frames = await conn.fetch(
        "SELECT * FROM stand.frames WHERE song_id = $1 AND deleted_at IS NULL ORDER BY order_index, id",
        row["id"],
    )
    lyrics = await _read_lyrics(conn, row["id"])
    return Sheet(
        title=row["title"],
        bpm=row["bpm"],
        meter=row["time_signature"],
        lyrics=lyrics,
        cues=[
            {
                "signal": f["cue"] or f["name"] or "คิว",
                "kind": f["signal_type"] if f["signal_type"] != "count" else "นับ",
                "movement_confirmed": f["movement_confirmed"],
                "line": f["lyric_line"],
                "highlight": f["lyric_highlight"] or "",
                "beats": f["beats"] or row["default_beats"],
                "moves": parse_jsonb(f["instructions"], {}),
                "targets": parse_jsonb(f["targets"], {}),
            }
            for f in frames
        ],
    )


async def _write_lyrics(conn: asyncpg.Connection, song_id: int, lyrics: list[str]) -> None:
    await conn.execute("DELETE FROM stand.lyric_lines WHERE song_id = $1", song_id)
    if lyrics:
        await conn.executemany(
            "INSERT INTO stand.lyric_lines(song_id, line_no, text) VALUES($1, $2, $3)",
            [(song_id, i, line) for i, line in enumerate(lyrics, 1)],
        )


async def _write_sheet(conn: asyncpg.Connection, song_id: int, sheet: Sheet) -> None:
    await _write_lyrics(conn, song_id, sheet.lyrics)
    await conn.execute("DELETE FROM stand.frames WHERE song_id = $1", song_id)
    if sheet.cues:
        await conn.executemany(
            """
            INSERT INTO stand.frames(
                song_id, order_index, cue, signal_type, beats,
                lyric_line, lyric_highlight, instructions, targets, movement_confirmed
            )
            VALUES($1, $2, $3, $4, $5, $6, $7, $8, $9, $10)
            """,
            [
                (
                    song_id,
                    i,
                    c.signal,
                    c.kind,
                    c.beats,
                    c.line,
                    c.highlight,
                    json.dumps(c.model_dump()["moves"]),
                    json.dumps(c.targets),
                    c.movement_confirmed,
                )
                for i, c in enumerate(sheet.cues)
            ],
        )


async def get_dashboard(pool: asyncpg.Pool, actor_id: int, layout_id: int) -> dict:
    async with _workspace(pool, actor_id, layout_id, "STAND_VIEW", write=False) as (
        conn,
        row,
        kit,
    ):
        songs_rows = await conn.fetch(
            """
            SELECT id, title, show_code, kind, bpm, time_signature, count_in_beats,
                   order_index, version, overview_enabled, release, timeline_meta, updated_at
            FROM stand.songs
            WHERE layout_id = $1 AND deleted_at IS NULL
            ORDER BY order_index, id
            """,
            layout_id,
        )
        songs = []
        for s in songs_rows:
            s_dict = dict(s)
            rel = parse_jsonb(s_dict["release"], None)
            published = isinstance(rel, dict) and bool(rel)
            songs.append(
                {
                    "id": s["id"],
                    "title": s["title"],
                    "version": s["version"],
                    "overview_enabled": s["overview_enabled"],
                    "published": published,
                    "has_unpublished_changes": _has_unpublished_changes(s_dict, row),
                    "show_code": s["show_code"],
                    "bpm": s["bpm"],
                    "meter": s["time_signature"],
                    "count_in_beats": s["count_in_beats"],
                    "kind": s["kind"],
                    "order_index": s["order_index"],
                    "release_id": rel.get("release_id") if published else None,
                    "is_timeline_persisted": _is_timeline_v1(s["timeline_meta"]),
                    "updated_at": s["updated_at"],
                }
            )
        roster_rows = await conn.fetch(
            """
            SELECT r.id, r.fullname, r.nickname, r.student_code, a.row_index, a.col_index
            FROM stand.roster_members r
            JOIN stand.seat_assignments a ON a.roster_member_id = r.id
            WHERE a.layout_id = $1 AND a.valid_to IS NULL AND r.deleted_at IS NULL
            ORDER BY a.row_index, a.col_index
            """,
            layout_id,
        )
        zone_rows = await conn.fetch(
            """
            SELECT id, name, cells, color_hex
            FROM stand.zones
            WHERE layout_id = $1
            ORDER BY order_index, id
            """,
            layout_id,
        )
        zones = [
            {
                "id": z["id"],
                "name": z["name"],
                "cells": parse_jsonb(z["cells"], []),
                "color_hex": z["color_hex"],
            }
            for z in zone_rows
        ]
        eq_ver = int(row["equipment_version"])
        return {
            "equipment": kit,
            "version": eq_ver,
            "equipment_version": eq_ver,
            "zones_version": int(row["zones_version"]),
            "patterns_version": int(row["patterns_version"]),
            "songs": songs,
            "roster": [dict(r) for r in roster_rows],
            "zones": zones,
        }


async def save_equipment(
    pool: asyncpg.Pool, actor_id: int, layout_id: int, edit: KitEdit
) -> int:
    async with _workspace(
        pool, actor_id, layout_id, "STAND_REHEARSAL_EDIT", "STAND_EQUIPMENT", write=True
    ) as (conn, row, _):
        validate_kit(edit.equipment, seat_keys(row))
        if row["equipment_version"] != edit.version:
            raise conflict(
                "ERR-STAND-VERSION-CONFLICT", "อุปกรณ์ถูกแก้จากอีกเครื่อง กรุณาโหลดใหม่"
            )
        return await conn.fetchval(
            """
            UPDATE stand.layouts
            SET equipment = $2, equipment_version = equipment_version + 1, updated_at = now()
            WHERE id = $1
            RETURNING equipment_version
            """,
            layout_id,
            edit.equipment.model_dump_json(),
        )


async def get_song(
    pool: asyncpg.Pool, actor_id: int, layout_id: int, song_id: int
) -> dict:
    async with _workspace(pool, actor_id, layout_id, "STAND_VIEW", write=False) as (
        conn,
        row,
        kit,
    ):
        record = await _song_row(conn, layout_id, song_id)
        seats = seat_keys(row)
        zones_map = await _fetch_zones_map(conn, layout_id)
        layout_upd = _iso_utc(row["updated_at"])
        is_v1 = _is_timeline_v1(record["timeline_meta"])

        if is_v1:
            lyrics = await _read_lyrics(conn, song_id)
            doc = TimelineSourceDoc.model_validate(parse_jsonb(record["timeline_meta"], {}))
            try:
                compiled = compile_timeline(
                    doc,
                    bpm=record["bpm"],
                    meter=record["time_signature"],
                    count_in_beats=record["count_in_beats"],
                    lyrics=lyrics,
                    layout=row,
                    zones_by_id=zones_map,
                    kit=kit,
                )
                sheet = project_compiled_to_sheet(
                    record["title"], record["bpm"], record["time_signature"], lyrics, compiled
                )
                issues = [i.message for i in compiled.issues]
                frames = compiled.frames
                suggestions = suggest_target_matches(sheet, kit, seats)
            except StandError as exc:
                # Draft v1 เกินเพดาน/อ้างอิงผิดหลัง dependency เปลี่ยน -> คืน source + preview ว่าง + structured error
                compiled = None
                sheet = Sheet(
                    title=record["title"],
                    bpm=record["bpm"],
                    meter=record["time_signature"],
                    lyrics=lyrics,
                    cues=[],
                )
                issues = [exc.message]
                frames = []
                suggestions = []
            return {
                "sheet": sheet,
                "version": record["version"],
                "issues": issues,
                "frames": frames,
                "suggestions": suggestions,
                "equipment_version": int(row["equipment_version"]),
                "zones_version": int(row["zones_version"]),
                "layout_updated_at": layout_upd,
                "show_code": record["show_code"],
                "kind": record["kind"],
                "subtitle": record["subtitle"],
                "notes": record["notes"],
                "default_beats": int(record["default_beats"]),
                "count_in_beats": int(record["count_in_beats"]),
                "is_timeline_persisted": True,
                "timeline": doc,
                "compiled": compiled,
                "timeline_upgrade_blocker": None,
            }

        # Legacy song (timeline_meta == {}): คง 030 representation + pure read-time hydration
        sheet = await _read_sheet(conn, record)
        frames, issues = resolve(sheet, kit, seats)
        suggestions = suggest_target_matches(sheet, kit, seats)
        hydrated_doc, blocker = hydrate_legacy_sheet_to_timeline(
            song_id, sheet, kit=kit, default_beats=int(record["default_beats"])
        )
        compiled_proj = None
        if hydrated_doc is not None and blocker is None:
            try:
                compiled_proj = compile_timeline(
                    hydrated_doc,
                    bpm=sheet.bpm,
                    meter=sheet.meter,
                    count_in_beats=int(record["count_in_beats"]),
                    lyrics=sheet.lyrics,
                    layout=row,
                    zones_by_id=zones_map,
                    kit=kit,
                )
            except StandError as exc:
                hydrated_doc = None
                blocker = {"code": exc.code, "message": exc.message}

        return {
            "sheet": sheet,
            "version": record["version"],
            "issues": issues,
            "frames": frames,
            "suggestions": suggestions,
            "equipment_version": int(row["equipment_version"]),
            "zones_version": int(row["zones_version"]),
            "layout_updated_at": layout_upd,
            "show_code": record["show_code"],
            "kind": record["kind"],
            "subtitle": record["subtitle"],
            "notes": record["notes"],
            "default_beats": int(record["default_beats"]),
            "count_in_beats": int(record["count_in_beats"]),
            "is_timeline_persisted": False,
            "timeline": hydrated_doc,
            "compiled": compiled_proj,
            "timeline_upgrade_blocker": blocker,
        }


async def get_seat_preview(
    pool: asyncpg.Pool,
    actor_id: int,
    layout_id: int,
    song_id: int,
    seat: str,
    source: Literal["draft", "published"] = "draft",
) -> dict:
    async with _workspace(pool, actor_id, layout_id, "STAND_VIEW", write=False) as (
        conn,
        row,
        kit,
    ):
        if source == "draft" and seat not in seat_keys(row):
            raise invalid("ERR-STAND-SEAT-INVALID", "เลือกที่นั่งในผัง")
        record = await _song_row(conn, layout_id, song_id)
        if source == "published":
            rel = parse_jsonb(record["release"], None)
            if not isinstance(rel, dict) or not rel:
                raise not_found("SONG")
            release_layout = _release_layout_meta_with_fallback(rel, row)
            release_seats = seat_keys({**release_layout, "blocked_seats": release_layout.get("blocked_seats") or []})
            if seat not in release_seats:
                raise invalid("ERR-STAND-SEAT-INVALID", "เลือกที่นั่งในผัง")
            rel_kit = Equipment.model_validate(rel["equipment"]) if "equipment" in rel else kit
            out = seat_sheet(rel, seat, equipment=seat_equipment_summary(rel_kit, seat))
            out["release_id"] = rel.get("release_id")
            out["count_in_beats"] = int(rel.get("count_in_beats") or 0)
            out["timing_mode"] = rel.get("timing_mode") or "legacy"
            return out

        # source == "draft": v1 compiles fresh from current inputs; legacy reads stored sheet
        if _is_timeline_v1(record["timeline_meta"]):
            lyrics = await _read_lyrics(conn, song_id)
            doc = TimelineSourceDoc.model_validate(parse_jsonb(record["timeline_meta"], {}))
            zones_map = await _fetch_zones_map(conn, layout_id)
            compiled = compile_timeline(
                doc,
                bpm=record["bpm"],
                meter=record["time_signature"],
                count_in_beats=record["count_in_beats"],
                lyrics=lyrics,
                layout=row,
                zones_by_id=zones_map,
                kit=kit,
            )
            sheet = project_compiled_to_sheet(
                record["title"], record["bpm"], record["time_signature"], lyrics, compiled
            )
            out = seat_sheet(
                {"sheet": sheet.model_dump()},
                seat,
                equipment=seat_equipment_summary(kit, seat),
            )
            out["release_id"] = None
            out["count_in_beats"] = int(record["count_in_beats"])
            out["timing_mode"] = "integer_beat_v1"
            return out

        sheet = await _read_sheet(conn, record)
        out = seat_sheet(
            {"sheet": sheet.model_dump()},
            seat,
            equipment=seat_equipment_summary(kit, seat),
        )
        out["release_id"] = None
        out["count_in_beats"] = int(record["count_in_beats"])
        out["timing_mode"] = "legacy"
        return out


async def save_song(
    pool: asyncpg.Pool, actor_id: int, layout_id: int, song_id: int, edit: SongEdit
) -> dict:
    async with _workspace(
        pool, actor_id, layout_id, "STAND_REHEARSAL_EDIT", "STAND_EDIT_SONG", write=True
    ) as (conn, row, kit):
        seats = seat_keys(row)
        is_nle_request = edit.timeline is not None

        if is_nle_request:
            _assert_v1_writes_enabled()
            zones_map = await _fetch_zones_map(conn, layout_id)
            validate_timeline_limits(edit.timeline, edit.sheet.lyrics, kit)
            validate_timeline_references(
                edit.timeline, seats, set(zones_map.keys()), len(edit.sheet.lyrics)
            )
            count_in = (
                int(edit.count_in_beats)
                if edit.count_in_beats is not None
                else 0
            )
            if song_id and edit.count_in_beats is None:
                prev_row = await _song_row(conn, layout_id, song_id, for_update=True)
                count_in = int(prev_row["count_in_beats"])
            compiled = compile_timeline(
                edit.timeline,
                bpm=edit.sheet.bpm,
                meter=edit.sheet.meter,
                count_in_beats=count_in,
                lyrics=edit.sheet.lyrics,
                layout=row,
                zones_by_id=zones_map,
                kit=kit,
            )
            projected_sheet = project_compiled_to_sheet(
                edit.sheet.title, edit.sheet.bpm, edit.sheet.meter, edit.sheet.lyrics, compiled
            )
            frames = compiled.frames
            issues = [i.message for i in compiled.issues]
            suggestions = suggest_target_matches(projected_sheet, kit, seats)
            timeline_json = edit.timeline.model_dump_json()
        else:
            compiled = None
            projected_sheet = edit.sheet
            frames, issues = resolve(edit.sheet, kit, seats)
            suggestions = suggest_target_matches(edit.sheet, kit, seats)
            timeline_json = None
            count_in = edit.count_in_beats

        if song_id:
            record = await _song_row(conn, layout_id, song_id, for_update=True)
            if not is_nle_request and _is_timeline_v1(record["timeline_meta"]):
                raise conflict(
                    "ERR-STAND-TIMELINE-UPGRADED",
                    "เพลงนี้อัปเกรดเป็น Stand Studio v1 แล้ว กรุณาแก้ไขผ่านหน้า Studio",
                )
            if record["version"] != edit.version:
                raise conflict(
                    "ERR-STAND-VERSION-CONFLICT", "เพลงถูกแก้ไขแล้ว กรุณาโหลดใหม่"
                )
            if is_nle_request:
                version = await conn.fetchval(
                    """
                    UPDATE stand.songs
                    SET title = $2, bpm = $3, time_signature = $4,
                        count_in_beats = $5, timeline_meta = $6::jsonb,
                        version = version + 1, updated_by = $7, updated_at = now()
                    WHERE id = $1
                    RETURNING version
                    """,
                    song_id,
                    edit.sheet.title,
                    edit.sheet.bpm,
                    edit.sheet.meter,
                    count_in,
                    timeline_json,
                    actor_id,
                )
            else:
                version = await conn.fetchval(
                    """
                    UPDATE stand.songs
                    SET title = $2, bpm = $3, time_signature = $4,
                        version = version + 1, updated_by = $5, updated_at = now()
                    WHERE id = $1
                    RETURNING version
                    """,
                    song_id,
                    edit.sheet.title,
                    edit.sheet.bpm,
                    edit.sheet.meter,
                    actor_id,
                )
        else:
            code = (edit.creation_key or uuid4()).hex
            existing = await conn.fetchrow(
                "SELECT * FROM stand.songs WHERE project_id = $1 AND code = $2",
                row["project_id"],
                code,
            )
            if existing:
                if existing["deleted_at"] is not None or existing["layout_id"] != layout_id:
                    raise conflict(
                        "ERR-STAND-DUPLICATE-DRAFT",
                        "มีร่างนี้อยู่แล้วหรือถูกลบไปแล้ว กรุณาสร้างใหม่หรือกู้คืนจากถังขยะ",
                    )
                if is_nle_request:
                    if not _is_timeline_v1(existing["timeline_meta"]) or (
                        TimelineSourceDoc.model_validate(parse_jsonb(existing["timeline_meta"], {}))
                        != edit.timeline
                    ):
                        raise conflict(
                            "ERR-STAND-DUPLICATE-DRAFT",
                            "มีร่างนี้อยู่แล้ว กรุณาเปิดจากรายการเพลง",
                        )
                elif await _read_sheet(conn, existing) != edit.sheet:
                    raise conflict(
                        "ERR-STAND-DUPLICATE-DRAFT",
                        "มีร่างนี้อยู่แล้ว กรุณาเปิดจากรายการเพลง",
                    )
                return {
                    "id": existing["id"],
                    "version": existing["version"],
                    "issues": issues,
                    "frames": frames,
                    "suggestions": suggestions,
                    "is_timeline_persisted": _is_timeline_v1(existing["timeline_meta"]),
                    "compiled": compiled,
                }

            song_id = await conn.fetchval(
                """
                INSERT INTO stand.songs(
                    project_id, layout_id, code, title, bpm, time_signature,
                    count_in_beats, timeline_meta, created_by, updated_by
                )
                VALUES($1, $2, $3, $4, $5, $6, $7, $8::jsonb, $9, $9)
                RETURNING id
                """,
                row["project_id"],
                layout_id,
                code,
                edit.sheet.title,
                edit.sheet.bpm,
                edit.sheet.meter,
                int(count_in or 0),
                timeline_json if is_nle_request else "{}",
                actor_id,
            )
            version = 1

        await _write_sheet(conn, song_id, projected_sheet)
        return {
            "id": song_id,
            "version": version,
            "issues": issues,
            "frames": frames,
            "suggestions": suggestions,
            "is_timeline_persisted": is_nle_request,
            "compiled": compiled,
        }


async def patch_song_meta(
    pool: asyncpg.Pool,
    actor_id: int,
    layout_id: int,
    song_id: int,
    patch: SongMetaPatch,
) -> dict:
    """แก้ไข metadata และเนื้อร้องของเพลงพร้อม strict lyric_line_map (TIMELINE-SPEC §6 #5)."""
    async with _workspace(
        pool, actor_id, layout_id, "STAND_REHEARSAL_EDIT", "STAND_PATCH_SONG_META", write=True
    ) as (conn, row, kit):
        record = await _song_row(conn, layout_id, song_id, for_update=True)
        if int(record["version"]) != int(patch.version):
            raise conflict("ERR-STAND-VERSION-CONFLICT", "เพลงถูกแก้ไขแล้ว กรุณาโหลดใหม่")

        is_v1 = _is_timeline_v1(record["timeline_meta"])
        fields_set = patch.model_fields_set
        current_lyrics = await _read_lyrics(conn, song_id)
        new_lyrics = list(patch.lyrics) if "lyrics" in fields_set and patch.lyrics is not None else current_lyrics
        lyrics_changed = "lyrics" in fields_set and patch.lyrics is not None and new_lyrics != current_lyrics

        if is_v1 and (
            len(new_lyrics) > MAX_LYRIC_LINES
            or any(len(line) > MAX_LYRIC_LINE_CHARS for line in new_lyrics)
        ):
            raise invalid(
                "ERR-STAND-TIMELINE-LIMIT-EXCEEDED",
                f"เนื้อร้องเกินเพดาน ({MAX_LYRIC_LINES} บรรทัด / {MAX_LYRIC_LINE_CHARS} ตัวอักษร)",
            )

        doc: TimelineSourceDoc | None = (
            TimelineSourceDoc.model_validate(parse_jsonb(record["timeline_meta"], {}))
            if is_v1
            else None
        )

        # Collect existing 1-based line references
        referenced_lines: set[int] = set()
        if is_v1 and doc is not None:
            for c in doc.main_clips:
                if c.line is not None:
                    referenced_lines.add(int(c.line))
            for lb in doc.lyric_blocks:
                if lb.line_no is not None:
                    referenced_lines.add(int(lb.line_no))
        else:
            ref_rows = await conn.fetch(
                "SELECT DISTINCT lyric_line FROM stand.frames"
                " WHERE song_id = $1 AND deleted_at IS NULL AND lyric_line IS NOT NULL",
                song_id,
            )
            referenced_lines = {int(r["lyric_line"]) for r in ref_rows}

        line_map: dict[int, int | None] | None = None
        if lyrics_changed and referenced_lines:
            if patch.lyric_line_map is None:
                raise invalid(
                    "ERR-STAND-LYRIC-LINE-IN-USE",
                    "มีคิวหรือบล็อกคำร้องอ้างบรรทัดเดิมอยู่ กรุณาส่ง lyric_line_map ให้ครบทุกบรรทัดที่อ้าง",
                )
            line_map = {int(k): v for k, v in patch.lyric_line_map.items()}
            missing = referenced_lines - set(line_map.keys())
            if missing:
                raise invalid(
                    "ERR-STAND-LYRIC-LINE-IN-USE",
                    f"lyric_line_map ขาดบรรทัดที่ถูกอ้างอยู่: {sorted(missing)}",
                )
            used_targets: set[int] = set()
            for old_ln in sorted(referenced_lines):
                target_ln = line_map[old_ln]
                if target_ln is None:
                    if not patch.clear_orphan_line_refs:
                        raise invalid(
                            "ERR-STAND-LYRIC-LINE-IN-USE",
                            f"บรรทัด {old_ln} ถูกอ้างอยู่ — ต้องระบุ clear_orphan_line_refs=true เพื่อล้างการอ้างอิง",
                        )
                    continue
                if target_ln < 1 or target_ln > len(new_lyrics):
                    raise invalid(
                        "ERR-STAND-LYRIC-LINE-IN-USE",
                        f"เลขบรรทัดปลายทาง {target_ln} อยู่นอกช่วง 1..{len(new_lyrics)}",
                    )
                if target_ln in used_targets:
                    raise invalid(
                        "ERR-STAND-LYRIC-LINE-IN-USE",
                        f"ห้าม map สองบรรทัดที่ถูกอ้างไปยังเลขบรรทัดใหม่ซ้ำกัน ({target_ln})",
                    )
                used_targets.add(target_ln)

        # Apply metadata updates
        next_title = patch.title if "title" in fields_set and patch.title is not None else record["title"]
        next_show_code = patch.show_code if "show_code" in fields_set else record["show_code"]
        next_kind = patch.kind if "kind" in fields_set and patch.kind is not None else record["kind"]
        next_subtitle = patch.subtitle if "subtitle" in fields_set else record["subtitle"]
        next_notes = patch.notes if "notes" in fields_set else record["notes"]
        next_bpm = int(patch.bpm) if "bpm" in fields_set and patch.bpm is not None else int(record["bpm"])
        next_meter = patch.meter if "meter" in fields_set and patch.meter is not None else record["time_signature"]
        next_default_beats = (
            int(patch.default_beats)
            if "default_beats" in fields_set and patch.default_beats is not None
            else int(record["default_beats"])
        )
        next_count_in = (
            int(patch.count_in_beats)
            if "count_in_beats" in fields_set and patch.count_in_beats is not None
            else int(record["count_in_beats"])
        )

        # Apply lyric remapping + rewrite derived frames if v1
        next_timeline_json = None
        if is_v1 and doc is not None:
            if line_map is not None:
                for c in doc.main_clips:
                    if c.line is not None and c.line in line_map:
                        c.line = line_map[c.line]
                for lb in doc.lyric_blocks:
                    if lb.line_no is not None and lb.line_no in line_map:
                        lb.line_no = line_map[lb.line_no]
            next_timeline_json = doc.model_dump_json()
            zones_map = await _fetch_zones_map(conn, layout_id)
            compiled = compile_timeline(
                doc,
                bpm=next_bpm,
                meter=next_meter,
                count_in_beats=next_count_in,
                lyrics=new_lyrics,
                layout=row,
                zones_by_id=zones_map,
                kit=kit,
            )
            projected = project_compiled_to_sheet(
                next_title, next_bpm, next_meter, new_lyrics, compiled
            )
            await _write_sheet(conn, song_id, projected)
        else:
            if "lyrics" in fields_set and patch.lyrics is not None:
                await _write_lyrics(conn, song_id, new_lyrics)
            if line_map is not None:
                # Remap atomically via CASE on current lyric_line values
                frame_rows = await conn.fetch(
                    "SELECT id, lyric_line FROM stand.frames WHERE song_id = $1 AND deleted_at IS NULL AND lyric_line IS NOT NULL",
                    song_id,
                )
                updates = [
                    (line_map[int(fr["lyric_line"])], fr["id"])
                    for fr in frame_rows
                    if int(fr["lyric_line"]) in line_map
                ]
                if updates:
                    await conn.executemany(
                        "UPDATE stand.frames SET lyric_line = $1, updated_at = NOW() WHERE id = $2",
                        updates,
                    )

        updated = await conn.fetchrow(
            """
            UPDATE stand.songs
            SET title = $2, show_code = $3, kind = $4, subtitle = $5, notes = $6,
                bpm = $7, time_signature = $8, default_beats = $9, count_in_beats = $10,
                timeline_meta = COALESCE($11::jsonb, timeline_meta),
                version = version + 1, updated_by = $12, updated_at = NOW()
            WHERE id = $1
            RETURNING *
            """,
            song_id,
            next_title,
            next_show_code,
            next_kind,
            next_subtitle,
            next_notes,
            next_bpm,
            next_meter,
            next_default_beats,
            next_count_in,
            next_timeline_json,
            actor_id,
        )
        return {
            "id": updated["id"],
            "version": updated["version"],
            "title": updated["title"],
            "show_code": updated["show_code"],
            "kind": updated["kind"],
            "subtitle": updated["subtitle"],
            "notes": updated["notes"],
            "bpm": updated["bpm"],
            "meter": updated["time_signature"],
            "default_beats": updated["default_beats"],
            "count_in_beats": updated["count_in_beats"],
            "lyrics": new_lyrics,
            "is_timeline_persisted": _is_timeline_v1(updated["timeline_meta"]),
            "updated_at": updated["updated_at"],
        }


async def list_trashed_songs(
    pool: asyncpg.Pool, actor_id: int, layout_id: int
) -> list[dict]:
    async with _workspace(pool, actor_id, layout_id, "STAND_VIEW", write=False) as (
        conn,
        _row,
        _kit,
    ):
        rows = await conn.fetch(
            """
            SELECT id, show_code, title, version, deleted_at, updated_by AS deleted_by
            FROM stand.songs
            WHERE layout_id = $1 AND deleted_at IS NOT NULL
            ORDER BY deleted_at DESC, id DESC
            """,
            layout_id,
        )
        return [dict(r) for r in rows]


async def _clear_live_song(
    conn: asyncpg.Connection, project_id: int, layout_id: int, actor_id: int, song_id: int
) -> None:
    await conn.execute(
        """
        UPDATE stand.live_state
        SET is_active = FALSE, song_id = NULL, release_id = NULL, frame_index = 0,
            heartbeat_at = NULL, seq = seq + 1, updated_by = $3, updated_at = NOW()
        WHERE project_id = $1 AND layout_id = $2 AND song_id = $4
        """,
        project_id,
        layout_id,
        actor_id,
        song_id,
    )


async def delete_song(
    pool: asyncpg.Pool, actor_id: int, layout_id: int, song_id: int, version: int
) -> dict:
    async with _workspace(
        pool, actor_id, layout_id, "STAND_REHEARSAL_EDIT", "STAND_DELETE_SONG", write=True
    ) as (conn, row, _kit):
        record = await _song_row(conn, layout_id, song_id, for_update=True)
        if int(record["version"]) != int(version):
            raise conflict("ERR-STAND-VERSION-CONFLICT", "เพลงถูกแก้ไขแล้ว กรุณาโหลดใหม่")

        new_version = await conn.fetchval(
            """
            UPDATE stand.songs
            SET deleted_at = NOW(), release = NULL, status = 'draft',
                overview_enabled = FALSE, version = version + 1,
                updated_by = $2, updated_at = NOW()
            WHERE id = $1
            RETURNING version
            """,
            song_id,
            actor_id,
        )

        # ปิด live_state ใน transaction เดียวกันหากกำลังรันเพลงนี้อยู่ (ADR-017/018)
        await _clear_live_song(conn, row["project_id"], layout_id, actor_id, song_id)
        return {"deleted": True, "id": song_id, "version": int(new_version)}


async def restore_song(
    pool: asyncpg.Pool,
    actor_id: int,
    layout_id: int,
    song_id: int,
    req: RestoreSongRequest,
) -> dict:
    async with _workspace(
        pool, actor_id, layout_id, "STAND_REHEARSAL_EDIT", "STAND_RESTORE_SONG", write=True
    ) as (conn, row, kit):
        record = await _song_row(
            conn, layout_id, song_id, for_update=True, include_deleted=True
        )
        if record["deleted_at"] is None:
            raise conflict("ERR-STAND-CONFLICT", "เพลงนี้ไม่ได้อยู่ในถังขยะ")
        if int(record["version"]) != int(req.version):
            raise conflict("ERR-STAND-VERSION-CONFLICT", "เวอร์ชันของเพลงในถังขยะไม่ตรง กรุณาโหลดใหม่")

        seats = seat_keys(row)
        if _is_timeline_v1(record["timeline_meta"]):
            lyrics = await _read_lyrics(conn, song_id)
            doc = TimelineSourceDoc.model_validate(parse_jsonb(record["timeline_meta"], {}))
            zones_map = await _fetch_zones_map(conn, layout_id)
            validate_timeline_limits(doc, lyrics, kit)
            validate_timeline_references(doc, seats, set(zones_map.keys()), len(lyrics))
        else:
            sheet = await _read_sheet(conn, record)
            resolve(sheet, kit, seats)

        new_version = await conn.fetchval(
            """
            UPDATE stand.songs
            SET deleted_at = NULL, status = 'draft', release = NULL,
                overview_enabled = FALSE, version = version + 1,
                updated_by = $2, updated_at = NOW()
            WHERE id = $1
            RETURNING version
            """,
            song_id,
            actor_id,
        )
        return {"restored": True, "id": song_id, "version": int(new_version), "status": "draft"}


async def publish_song(
    pool: asyncpg.Pool,
    actor_id: int,
    layout_id: int,
    song_id: int,
    version: int,
    *,
    equipment_version: int | None = None,
    zones_version: int | None = None,
    layout_updated_at: str | None = None,
) -> dict:
    async with _workspace(
        pool, actor_id, layout_id, "STAND_REHEARSAL_EDIT", "STAND_PUBLISH", write=True
    ) as (conn, row, kit):
        record = await _song_row(conn, layout_id, song_id, for_update=True)
        is_v1 = _is_timeline_v1(record["timeline_meta"])

        if is_v1:
            _assert_v1_writes_enabled()
            if equipment_version is None or zones_version is None or not layout_updated_at:
                raise invalid(
                    "ERR-STAND-REHEARSAL-INVALID",
                    "การเผยแพร่เพลง Studio v1 ต้องระบุ equipment_version, zones_version และ layout_updated_at จาก draft ที่ตรวจทานแล้ว",
                )
            if (
                int(version) != int(record["version"])
                or int(equipment_version) != int(row["equipment_version"])
                or int(zones_version) != int(row["zones_version"])
                or _normalize_iso_utc(layout_updated_at) != _iso_utc(row["updated_at"])
            ):
                raise conflict(
                    "ERR-STAND-VERSION-CONFLICT",
                    "ข้อมูลเพลง อุปกรณ์ โซน หรือผังมีการเปลี่ยนแปลงหลังตรวจทาน กรุณาโหลด draft ล่าสุดก่อนเผยแพร่",
                )
        else:
            if int(version) != int(record["version"]):
                raise conflict("ERR-STAND-VERSION-CONFLICT", "กรุณาโหลดฉบับล่าสุด")

        # Single-Release Live Lock (ภายใต้ project -> layout -> live_state/song lock order)
        live_row = await conn.fetchrow(
            """
            SELECT * FROM stand.live_state
            WHERE project_id = $1 AND layout_id = $2
            FOR UPDATE
            """,
            row["project_id"],
            layout_id,
        )
        db_now = await conn.fetchval("SELECT NOW()")
        live_pins_song = live_row and live_row["is_active"] and live_row["song_id"] == song_id
        if live_pins_song and not _is_live_stale(dict(live_row), db_now):
            raise conflict(
                "ERR-STAND-LIVE-SONG-ACTIVE",
                "เพลงนี้กำลังรันซ้อมสดอยู่ กรุณาหยุดหรือสลับเพลงในหน้าคุมซ้อมสดก่อนเผยแพร่ใหม่",
            )

        warnings_out: list[CompiledIssue] = []
        if is_v1:
            lyrics = await _read_lyrics(conn, song_id)
            doc = TimelineSourceDoc.model_validate(parse_jsonb(record["timeline_meta"], {}))
            zones_map = await _fetch_zones_map(conn, layout_id)
            compiled = compile_timeline(
                doc,
                bpm=record["bpm"],
                meter=record["time_signature"],
                count_in_beats=record["count_in_beats"],
                lyrics=lyrics,
                layout=row,
                zones_by_id=zones_map,
                kit=kit,
            )
            if compiled.has_errors or not compiled.cues:
                first_err = next(
                    (i.message for i in compiled.issues if i.severity == "error"),
                    "กรุณาเพิ่มคิว",
                )
                raise invalid("ERR-STAND-PUBLISH-BLOCKED", first_err)
            warnings_out = [i for i in compiled.issues if i.severity == "warning"]
            sheet = project_compiled_to_sheet(
                record["title"], record["bpm"], record["time_signature"], lyrics, compiled
            )
            frames = compiled.frames
            timing_mode = "integer_beat_v1"
        else:
            sheet = await _read_sheet(conn, record)
            frames, issues = resolve(sheet, kit, seat_keys(row))
            if issues or not sheet.cues:
                raise invalid("ERR-STAND-PUBLISH-BLOCKED", (issues or ["กรุณาเพิ่มคิว"])[0])
            timing_mode = "legacy"

        published_at = _iso_utc(db_now)
        release: dict = {
            "published_version": int(version),
            "equipment_version": int(row["equipment_version"]),
            "zones_version": int(row["zones_version"]),
            "layout_updated_at": _iso_utc(row["updated_at"]),
            "published_at": published_at,
            "published_by": actor_id,
            "rows": int(row["rows"]),
            "cols": int(row["cols"]),
            "row_direction": row["row_direction"],
            "col_direction": row["col_direction"],
            "layout_meta": _layout_meta_snapshot(row),
            "show_code": record["show_code"],
            "count_in_beats": int(record["count_in_beats"]),
            "timing_mode": timing_mode,
            "equipment": kit.model_dump(),
            "sheet": sheet.model_dump(),
            "frames": frames,
        }
        release_id: str | None = None
        if settings.STAND_STUDIO_V1_WRITES_ENABLED:
            release_id = str(uuid4())
            release["release_id"] = release_id

        release_json = json.dumps(release, separators=(",", ":"), ensure_ascii=False)
        if is_v1 and len(release_json.encode("utf-8")) > MAX_RELEASE_BYTES:
            raise invalid(
                "ERR-STAND-TIMELINE-LIMIT-EXCEEDED",
                "ขนาด release snapshot เกินเพดาน 4 MiB",
            )

        await conn.execute(
            "UPDATE stand.songs SET release = $2::jsonb, status = 'published', updated_by = $3, updated_at = now() WHERE id = $1",
            song_id,
            release_json,
            actor_id,
        )
        if live_pins_song:
            await _clear_live_song(conn, row["project_id"], layout_id, actor_id, song_id)
        return {"published": True, "release_id": release_id, "warnings": warnings_out}


async def set_overview_access(
    pool: asyncpg.Pool, actor_id: int, layout_id: int, song_id: int, enabled: bool
) -> dict:
    async with _workspace(
        pool, actor_id, layout_id, "STAND_REHEARSAL_EDIT", "STAND_OVERVIEW_ACCESS", write=True
    ) as (conn, _, _kit):
        await _song_row(conn, layout_id, song_id, for_update=True)
        await conn.execute(
            "UPDATE stand.songs SET overview_enabled = $2, updated_by = $3, updated_at = now() WHERE id = $1",
            song_id,
            enabled,
            actor_id,
        )
        return {"enabled": enabled}


async def get_patterns(
    pool: asyncpg.Pool, actor_id: int, layout_id: int
) -> dict:
    async with _workspace(pool, actor_id, layout_id, "STAND_VIEW", write=False) as (
        _conn,
        row,
        _kit,
    ):
        raw = parse_jsonb(row.get("saved_patterns"), [])
        patterns = [SavedPattern.model_validate(p) for p in raw]
        return {
            "patterns": patterns,
            "patterns_version": int(row["patterns_version"]),
        }


async def save_patterns(
    pool: asyncpg.Pool, actor_id: int, layout_id: int, edit: PatternsEdit
) -> dict:
    _assert_v1_writes_enabled()
    async with _workspace(
        pool, actor_id, layout_id, "STAND_REHEARSAL_EDIT", "STAND_PATTERNS", write=True
    ) as (conn, row, _kit):
        if len(edit.patterns) > MAX_SAVED_PATTERNS:
            raise invalid(
                "ERR-STAND-TIMELINE-LIMIT-EXCEEDED",
                f"คลังแพทเทิร์นเกินเพดาน {MAX_SAVED_PATTERNS} รายการต่อผัง",
            )
        if int(row["patterns_version"]) != int(edit.version):
            raise conflict(
                "ERR-STAND-VERSION-CONFLICT", "คลังแพทเทิร์นถูกแก้จากอีกเครื่อง กรุณาโหลดใหม่"
            )
        valid_seats = seat_keys(row)
        seen_ids: set[str] = set()
        for pat in edit.patterns:
            if pat.id in seen_ids:
                raise invalid("ERR-STAND-REHEARSAL-INVALID", f"พบ ID แพทเทิร์นซ้ำ ({pat.id})")
            seen_ids.add(pat.id)
            if (pat.moves.keys() | pat.targets.keys()) - valid_seats:
                raise invalid("ERR-STAND-CLIP-TARGET-INVALID", f"แพทเทิร์น '{pat.name}' มีที่นั่งนอกผังหรือถูกบล็อก")

        new_ver = await conn.fetchval(
            """
            UPDATE stand.layouts
            SET saved_patterns = $2::jsonb, patterns_version = patterns_version + 1, updated_at = NOW()
            WHERE id = $1
            RETURNING patterns_version
            """,
            layout_id,
            json.dumps([p.model_dump() for p in edit.patterns], ensure_ascii=False),
        )
        return {"patterns": edit.patterns, "patterns_version": int(new_ver)}


async def get_swap_history(
    pool: asyncpg.Pool,
    actor_id: int,
    layout_id: int,
    limit: int = 50,
    cursor: int | None = None,
) -> dict:
    limit = max(1, min(int(limit), 200))
    async with _workspace(pool, actor_id, layout_id, "STAND_VIEW", write=False) as (
        conn,
        _row,
        _kit,
    ):
        if cursor is not None:
            batches = await conn.fetch(
                """
                SELECT b.id, b.reason, b.actor_user_id, b.created_at,
                       COALESCE(u.display_name, u.username) AS actor_name
                FROM stand.swap_batches b
                LEFT JOIN public.users u ON u.id = b.actor_user_id
                WHERE b.layout_id = $1 AND b.id < $2
                ORDER BY b.id DESC
                LIMIT $3
                """,
                layout_id,
                int(cursor),
                limit + 1,
            )
        else:
            batches = await conn.fetch(
                """
                SELECT b.id, b.reason, b.actor_user_id, b.created_at,
                       COALESCE(u.display_name, u.username) AS actor_name
                FROM stand.swap_batches b
                LEFT JOIN public.users u ON u.id = b.actor_user_id
                WHERE b.layout_id = $1
                ORDER BY b.id DESC
                LIMIT $2
                """,
                layout_id,
                limit + 1,
            )

        has_more = len(batches) > limit
        page_batches = batches[:limit]
        batch_ids = [int(b["id"]) for b in page_batches]
        moves_by_batch: dict[int, list[dict]] = {bid: [] for bid in batch_ids}

        if batch_ids:
            assigns = await conn.fetch(
                """
                SELECT a.swap_batch_id, a.row_index, a.col_index, a.roster_member_id,
                       r.fullname, r.nickname, r.student_code
                FROM stand.seat_assignments a
                JOIN stand.roster_members r ON r.id = a.roster_member_id
                WHERE a.swap_batch_id = ANY($1::bigint[])
                ORDER BY a.id
                """,
                batch_ids,
            )
            for a in assigns:
                moves_by_batch[int(a["swap_batch_id"])].append(
                    {
                        "roster_member_id": a["roster_member_id"],
                        "fullname": a["fullname"],
                        "nickname": a["nickname"],
                        "student_code": a["student_code"],
                        "to_row": a["row_index"],
                        "to_col": a["col_index"],
                        "to_seat": f"{a['row_index']},{a['col_index']}",
                    }
                )

        items = [
            {
                "batch_id": int(b["id"]),
                "reason": b["reason"],
                "actor_user_id": b["actor_user_id"],
                "actor_name": b["actor_name"],
                "created_at": b["created_at"],
                "moves": moves_by_batch[int(b["id"])],
            }
            for b in page_batches
        ]
        next_cursor = items[-1]["batch_id"] if has_more and items else None
        return {"items": items, "next_cursor": next_cursor}


async def get_row_sheet(
    pool: asyncpg.Pool,
    actor_id: int,
    layout_id: int,
    source: Literal["published", "draft"] = "published",
) -> dict:
    """ใบพิมพ์ A4 3 มุมมอง (API-SPEC §4.14): rows = roster/packing ปัจจุบัน; songs ตาม source."""
    async with _workspace(pool, actor_id, layout_id, "STAND_VIEW", write=False) as (
        conn,
        row,
        kit,
    ):
        db_now = await conn.fetchval("SELECT NOW()")
        live_meta = _layout_meta_snapshot(row)
        blocked_set = {(int(b["row"]), int(b["col"])) for b in row["blocked_seats"]}

        roster_rows = await conn.fetch(
            """
            SELECT a.row_index, a.col_index, r.id, r.fullname, r.nickname, r.student_code
            FROM stand.seat_assignments a
            JOIN stand.roster_members r ON r.id = a.roster_member_id
            WHERE a.layout_id = $1 AND a.valid_to IS NULL AND r.deleted_at IS NULL
            """,
            layout_id,
        )
        member_by_seat = {
            f"{r['row_index']},{r['col_index']}": {
                "id": r["id"],
                "fullname": r["fullname"],
                "nickname": r["nickname"],
                "student_code": r["student_code"],
            }
            for r in roster_rows
        }

        row_order = (
            range(int(row["rows"]) - 1, -1, -1)
            if row["row_direction"] == "bottom_to_top"
            else range(int(row["rows"]))
        )
        col_order = (
            range(int(row["cols"]))
            if row["col_direction"] == "left_to_right"
            else range(int(row["cols"]) - 1, -1, -1)
        )

        rows_out = []
        for r_idx in row_order:
            row_label_str = (
                f"{row['row_label_prefix']}{r_idx + 1}"
                if row["row_label_style"] == "numeric"
                else f"{row['row_label_prefix']}{chr(65 + (r_idx % 26))}"
            )
            seats_in_row = []
            for c_idx in col_order:
                if (r_idx, c_idx) in blocked_set:
                    continue
                skey = f"{r_idx},{c_idx}"
                slabel = seat_label(
                    {
                        "row_index": r_idx,
                        "col_index": c_idx,
                        "row_label_style": row["row_label_style"],
                        "col_label_style": row["col_label_style"],
                        "row_label_prefix": row["row_label_prefix"],
                        "col_label_prefix": row["col_label_prefix"],
                    }
                )
                seats_in_row.append(
                    {
                        "seat_key": skey,
                        "seat_label": slabel,
                        "member": member_by_seat.get(skey),
                        "equipment": seat_equipment_summary(kit, skey),
                    }
                )
            rows_out.append(
                {
                    "row_index": r_idx,
                    "row_label": row_label_str,
                    "seats": seats_in_row,
                }
            )

        zones_map = await _fetch_zones_map(conn, layout_id)
        song_rows = await conn.fetch(
            """
            SELECT * FROM stand.songs
            WHERE layout_id = $1 AND deleted_at IS NULL
            ORDER BY order_index, id
            """,
            layout_id,
        )

        songs_out = []
        for s in song_rows:
            rel = parse_jsonb(s["release"], None)
            has_rel = isinstance(rel, dict) and bool(rel)
            if source == "published":
                if not has_rel:
                    continue
                song_meta = _release_layout_meta_with_fallback(rel, row)
                sheet_dict = rel.get("sheet") or {}
                raw_cues = sheet_dict.get("cues") or []
                frames_list = rel.get("frames") or []
                bpm = int(sheet_dict.get("bpm") or s["bpm"])
                meter = sheet_dict.get("meter") or s["time_signature"]
                count_in = int(rel.get("count_in_beats") or 0)
                t_mode = rel.get("timing_mode") or "legacy"
                if t_mode == "integer_beat_v1":
                    from core.stand.timeline_compiler import beat_to_ms

                    beat_cursor = 0
                    timed_cues = []
                    for ci, cue in enumerate(raw_cues):
                        b = int(cue.get("beats") or 1)
                        sm = beat_to_ms(beat_cursor, bpm)
                        em = beat_to_ms(beat_cursor + b, bpm)
                        beat_cursor += b
                        timed_cues.append((ci, sm, em - sm, b, cue))
                else:
                    timed_raw, _ = compute_frame_timings(
                        [{"beats": c.get("beats")} for c in raw_cues],
                        bpm,
                        int(s["default_beats"]),
                    )
                    timed_cues = [
                        (ci, t["start_ms"], t["duration_ms"], int(cue.get("beats") or s["default_beats"]), cue)
                        for ci, (t, cue) in enumerate(zip(timed_raw, raw_cues))
                    ]
                cues_summary = []
                for ci, sm, dm, b, cue in timed_cues:
                    frame = frames_list[ci] if ci < len(frames_list) else {}
                    row_summary: dict[str, list[str]] = {}
                    for skey, color in frame.items():
                        r_part = skey.split(",", 1)[0]
                        row_summary.setdefault(r_part, [])
                        if color and color not in row_summary[r_part]:
                            row_summary[r_part].append(color)
                    cues_summary.append(
                        {
                            "index": ci,
                            "start_ms": sm,
                            "duration_ms": dm,
                            "beats": b,
                            "kind": cue.get("kind", "นับ"),
                            "signal": cue.get("signal", ""),
                            "line": cue.get("line"),
                            "highlight": cue.get("highlight", ""),
                            "row_summary": row_summary,
                        }
                    )
                songs_out.append(
                    {
                        "song_id": s["id"],
                        "show_code": rel.get("show_code"),
                        "title": sheet_dict.get("title") or s["title"],
                        "bpm": bpm,
                        "meter": meter,
                        "count_in_beats": count_in,
                        "release_id": rel.get("release_id"),
                        "is_published": True,
                        "layout_meta": song_meta,
                        "cues": cues_summary,
                    }
                )
            else:
                # source == "draft"
                if _is_timeline_v1(s["timeline_meta"]):
                    lyrics = await _read_lyrics(conn, s["id"])
                    doc = TimelineSourceDoc.model_validate(parse_jsonb(s["timeline_meta"], {}))
                    compiled = compile_timeline(
                        doc,
                        bpm=s["bpm"],
                        meter=s["time_signature"],
                        count_in_beats=s["count_in_beats"],
                        lyrics=lyrics,
                        layout=row,
                        zones_by_id=zones_map,
                        kit=kit,
                    )
                    cues_summary = []
                    for ci, cue in enumerate(compiled.cues):
                        frame = compiled.frames[ci] if ci < len(compiled.frames) else {}
                        row_summary = {}
                        for skey, color in frame.items():
                            r_part = skey.split(",", 1)[0]
                            row_summary.setdefault(r_part, [])
                            if color and color not in row_summary[r_part]:
                                row_summary[r_part].append(color)
                        cues_summary.append(
                            {
                                "index": ci,
                                "start_ms": cue.start_ms,
                                "duration_ms": cue.duration_ms,
                                "beats": cue.duration_beats,
                                "kind": cue.kind,
                                "signal": cue.signal,
                                "line": cue.line,
                                "highlight": cue.highlight,
                                "row_summary": row_summary,
                            }
                        )
                else:
                    sheet = await _read_sheet(conn, s)
                    frames_list, _ = resolve(sheet, kit, seat_keys(row))
                    timed_raw, _ = compute_frame_timings(
                        [{"beats": c.beats} for c in sheet.cues],
                        sheet.bpm,
                        int(s["default_beats"]),
                    )
                    cues_summary = []
                    for ci, (t, cue) in enumerate(zip(timed_raw, sheet.cues)):
                        frame = frames_list[ci] if ci < len(frames_list) else {}
                        row_summary = {}
                        for skey, color in frame.items():
                            r_part = skey.split(",", 1)[0]
                            row_summary.setdefault(r_part, [])
                            if color and color not in row_summary[r_part]:
                                row_summary[r_part].append(color)
                        cues_summary.append(
                            {
                                "index": ci,
                                "start_ms": t["start_ms"],
                                "duration_ms": t["duration_ms"],
                                "beats": cue.beats,
                                "kind": cue.kind,
                                "signal": cue.signal,
                                "line": cue.line,
                                "highlight": cue.highlight,
                                "row_summary": row_summary,
                            }
                        )
                songs_out.append(
                    {
                        "song_id": s["id"],
                        "show_code": s["show_code"],
                        "title": s["title"],
                        "bpm": s["bpm"],
                        "meter": s["time_signature"],
                        "count_in_beats": int(s["count_in_beats"]),
                        "release_id": rel.get("release_id") if has_rel else None,
                        "is_published": has_rel,
                        "layout_meta": live_meta,
                        "cues": cues_summary,
                    }
                )

        return {
            "layout_meta": live_meta,
            "source": source,
            "generated_at": _iso_utc(db_now),
            "rows": rows_out,
            "songs": songs_out,
        }


# ── Live Sync & Published Release Snapshot (Subphase 1E, API-SPEC §4.9) ──


async def get_published_release(
    pool: asyncpg.Pool, actor_id: int, layout_id: int, song_id: int
) -> dict:
    """Read-only published snapshot pairing one release_id with exact sheet + frames."""
    async with _workspace(pool, actor_id, layout_id, "STAND_VIEW", write=False) as (
        conn,
        row,
        _kit,
    ):
        record = await _song_row(conn, layout_id, song_id)
        rel = parse_jsonb(record["release"], None)
        if not isinstance(rel, dict) or not is_valid_uuid4(rel.get("release_id")):
            raise not_found("SONG")
        return {
            "layout_id": layout_id,
            "song_id": song_id,
            "release_id": rel["release_id"],
            "published_version": int(rel.get("published_version") or record["version"]),
            "layout_meta": _release_layout_meta_with_fallback(rel, row),
            "count_in_beats": int(rel.get("count_in_beats") or 0),
            "timing_mode": rel.get("timing_mode") or "legacy",
            "sheet": rel.get("sheet") or {},
            "frames": rel.get("frames") or [],
        }


async def get_live_state(
    pool: asyncpg.Pool, actor_id: int, layout_id: int
) -> dict:
    async with _workspace(pool, actor_id, layout_id, "STAND_VIEW", write=False) as (
        conn,
        row,
        _kit,
    ):
        db_now = await conn.fetchval("SELECT NOW()")
        live = await conn.fetchrow(
            """
            SELECT ls.*, COALESCE(u.display_name, u.username) AS controller_name
            FROM stand.live_state ls
            LEFT JOIN public.users u ON u.id = ls.updated_by
            WHERE ls.project_id = $1 AND ls.layout_id = $2
            """,
            row["project_id"],
            layout_id,
        )
        if not live:
            return {
                "layout_id": layout_id,
                "is_active": False,
                "is_stale": False,
                "song_id": None,
                "release_id": None,
                "frame_index": 0,
                "mode": "manual",
                "seq": 0,
                "controller_id": None,
                "controller_name": None,
                "heartbeat_at": None,
                "updated_at": None,
            }
        live_d = dict(live)
        return {
            "layout_id": layout_id,
            "is_active": bool(live["is_active"]),
            "is_stale": _is_live_stale(live_d, db_now),
            "song_id": live["song_id"],
            "release_id": live["release_id"],
            "frame_index": int(live["frame_index"]),
            "mode": live["mode"],
            "seq": int(live["seq"]),
            "controller_id": live["updated_by"],
            "controller_name": live["controller_name"],
            "heartbeat_at": live["heartbeat_at"],
            "updated_at": live["updated_at"],
        }


async def put_live_state(
    pool: asyncpg.Pool, actor_id: int, layout_id: int, req: LiveUpdateRequest
) -> dict:
    _assert_v1_writes_enabled()
    async with _workspace(
        pool, actor_id, layout_id, "STAND_LIVE", "STAND_LIVE_UPDATE", write=True
    ) as (conn, row, _kit):
        project_id = int(row["project_id"])
        db_now = await conn.fetchval("SELECT NOW()")
        live = await conn.fetchrow(
            """
            SELECT * FROM stand.live_state
            WHERE project_id = $1 AND layout_id = $2
            FOR UPDATE
            """,
            project_id,
            layout_id,
        )
        current_seq = int(live["seq"]) if live else 0
        if req.expected_seq != current_seq:
            raise conflict(
                "ERR-STAND-LIVE-SEQ-CONFLICT",
                f"ลำดับคำสั่งคุมซ้อมสดไม่ตรง (ปัจจุบัน seq={current_seq}) กรุณาโหลดสถานะล่าสุด",
            )

        if (
            live
            and live["is_active"]
            and not _is_live_stale(dict(live), db_now)
            and live["updated_by"] is not None
            and int(live["updated_by"]) != int(actor_id)
            and not req.takeover
        ):
            raise conflict(
                "ERR-STAND-LIVE-CONTROLLED-BY-OTHER",
                "มีผู้กำกับท่านอื่นกำลังคุมซ้อมสดอยู่ (ยืนยัน takeover=true เพื่อรับช่วงต่อ)",
            )

        if req.is_active:
            if req.song_id is None:
                raise invalid("ERR-STAND-LIVE-INVALID", "ต้องระบุ song_id เมื่อเปิดคุมซ้อมสด")
            if not is_valid_uuid4(req.expected_release_id):
                raise conflict(
                    "ERR-STAND-LIVE-RELEASE-MISMATCH",
                    "ต้องระบุ expected_release_id (UUIDv4) จาก snapshot ที่เผยแพร่แล้ว",
                )
            song_rec = await conn.fetchrow(
                """
                SELECT id, layout_id, release
                FROM stand.songs
                WHERE id = $1 AND project_id = $2 AND deleted_at IS NULL
                FOR SHARE
                """,
                req.song_id,
                project_id,
            )
            if not song_rec or song_rec["layout_id"] != layout_id:
                raise invalid(
                    "ERR-STAND-LIVE-INVALID",
                    "เพลงนี้ไม่ได้ผูกกับผังที่กำลังคุมซ้อมสด",
                )
            rel = parse_jsonb(song_rec["release"], None)
            current_rid = rel.get("release_id") if isinstance(rel, dict) else None
            if not is_valid_uuid4(current_rid) or current_rid != req.expected_release_id:
                raise conflict(
                    "ERR-STAND-LIVE-RELEASE-MISMATCH",
                    "release_id ไม่ตรงกับฉบับเผยแพร่ล่าสุดของเพลง กรุณาโหลด snapshot ใหม่",
                )
            frames = rel.get("frames") or []
            if req.frame_index < 0 or req.frame_index >= len(frames):
                raise invalid(
                    "ERR-STAND-LIVE-INVALID",
                    f"frame_index ({req.frame_index}) อยู่นอกช่วง 0..{max(0, len(frames) - 1)}",
                )
            next_song_id = int(req.song_id)
            next_release_id = current_rid
            next_frame_index = int(req.frame_index)
            next_mode = req.mode
            next_heartbeat = db_now
        else:
            # Stop: expected_release_id must match live row's current release_id (null allowed only when already inactive/empty)
            current_live_rid = live["release_id"] if live else None
            if live and live["is_active"]:
                if not req.expected_release_id or req.expected_release_id != current_live_rid:
                    raise conflict(
                        "ERR-STAND-LIVE-RELEASE-MISMATCH",
                        "expected_release_id ไม่ตรงกับ release ที่กำลังรันอยู่",
                    )
            elif req.expected_release_id is not None and req.expected_release_id != current_live_rid:
                raise conflict(
                    "ERR-STAND-LIVE-RELEASE-MISMATCH",
                    "expected_release_id ไม่ตรงกับสถานะปัจจุบัน",
                )
            next_song_id = None
            next_release_id = None
            next_frame_index = 0
            next_mode = req.mode
            next_heartbeat = None

        updated = await conn.fetchrow(
            """
            INSERT INTO stand.live_state(
                project_id, layout_id, song_id, release_id, frame_index,
                is_active, mode, seq, heartbeat_at, updated_by, updated_at
            )
            VALUES($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, NOW())
            ON CONFLICT(project_id, layout_id)
            DO UPDATE SET
                song_id = EXCLUDED.song_id,
                release_id = EXCLUDED.release_id,
                frame_index = EXCLUDED.frame_index,
                is_active = EXCLUDED.is_active,
                mode = EXCLUDED.mode,
                seq = stand.live_state.seq + 1,
                heartbeat_at = EXCLUDED.heartbeat_at,
                updated_by = EXCLUDED.updated_by,
                updated_at = NOW()
            RETURNING *
            """,
            project_id,
            layout_id,
            next_song_id,
            next_release_id,
            next_frame_index,
            req.is_active,
            next_mode,
            1,
            next_heartbeat,
            actor_id,
        )
        ctrl_name = await conn.fetchval(
            "SELECT COALESCE(display_name, username) FROM public.users WHERE id = $1",
            actor_id,
        )
        return {
            "layout_id": layout_id,
            "is_active": bool(updated["is_active"]),
            "is_stale": False,
            "song_id": updated["song_id"],
            "release_id": updated["release_id"],
            "frame_index": int(updated["frame_index"]),
            "mode": updated["mode"],
            "seq": int(updated["seq"]),
            "controller_id": updated["updated_by"],
            "controller_name": ctrl_name,
            "heartbeat_at": updated["heartbeat_at"],
            "updated_at": updated["updated_at"],
        }


async def post_live_heartbeat(
    pool: asyncpg.Pool, actor_id: int, layout_id: int, req: LiveHeartbeatRequest
) -> dict:
    """ตรวจทั้ง expected_seq และ expected_release_id ใต้ lock โดยไม่เพิ่ม seq (ADR-019)."""
    _assert_v1_writes_enabled()
    async with _workspace(
        pool, actor_id, layout_id, "STAND_LIVE", None, write=True
    ) as (conn, row, _kit):
        project_id = int(row["project_id"])
        live = await conn.fetchrow(
            """
            SELECT * FROM stand.live_state
            WHERE project_id = $1 AND layout_id = $2
            FOR UPDATE
            """,
            project_id,
            layout_id,
        )
        if not live or not live["is_active"]:
            raise conflict("ERR-STAND-LIVE-SEQ-CONFLICT", "ยังไม่ได้เปิดคุมซ้อมสด")
        if live["updated_by"] is None or int(live["updated_by"]) != int(actor_id):
            raise conflict(
                "ERR-STAND-LIVE-CONTROLLED-BY-OTHER",
                "สิทธิ์ผู้กำกับถูกเปลี่ยนไปให้ผู้อื่นแล้ว",
            )
        if int(live["seq"]) != int(req.expected_seq):
            raise conflict(
                "ERR-STAND-LIVE-SEQ-CONFLICT",
                f"expected_seq ({req.expected_seq}) ไม่ตรงกับ seq ปัจจุบัน ({live['seq']})",
            )
        if not live["release_id"] or live["release_id"] != req.expected_release_id:
            raise conflict(
                "ERR-STAND-LIVE-RELEASE-MISMATCH",
                "expected_release_id ไม่ตรงกับ release ที่กำลังรันอยู่",
            )

        song_rid = await conn.fetchval(
            """
            SELECT release->>'release_id'
            FROM stand.songs
            WHERE id = $1 AND layout_id = $2 AND deleted_at IS NULL
            """,
            live["song_id"],
            layout_id,
        )
        if not song_rid or song_rid != req.expected_release_id:
            raise conflict(
                "ERR-STAND-LIVE-RELEASE-MISMATCH",
                "เพลงถูกเผยแพร่ใหม่หรือถูกลบแล้ว กรุณาโหลด snapshot ใหม่",
            )

        hb = await conn.fetchval(
            """
            UPDATE stand.live_state
            SET heartbeat_at = NOW()
            WHERE project_id = $1 AND layout_id = $2
            RETURNING heartbeat_at
            """,
            project_id,
            layout_id,
        )
        return {"ok": True, "seq": int(live["seq"]), "heartbeat_at": hb}


# ── Roster, Assignments & Swaps ──


async def assign_seat(
    pool: asyncpg.Pool, actor_id: int, layout_id: int, edit: Assignment
) -> dict:
    async with _workspace(
        pool, actor_id, layout_id, "STAND_ROSTER", "STAND_ASSIGN", write=True
    ) as (conn, row, _kit):
        if edit.seat not in seat_keys(row) or not edit.name.strip() or not edit.code.strip():
            raise invalid("ERR-STAND-ASSIGN-INVALID", "ตรวจชื่อ รหัสนักเรียน และที่นั่ง")
        r, c = map(int, edit.seat.split(","))
        clean_code = edit.code.strip()
        clean_name = edit.name.strip()
        await conn.execute(
            """
            UPDATE stand.roster_members r SET student_code = $4
            FROM stand.seat_assignments a
            WHERE a.roster_member_id = r.id AND a.layout_id = $1
              AND a.row_index = $2 AND a.col_index = $3 AND a.valid_to IS NULL
              AND r.fullname = $5 AND r.student_code IS NULL AND r.user_id IS NULL
              AND r.deleted_at IS NULL
            """,
            layout_id,
            r,
            c,
            clean_code,
            clean_name,
        )
        member = await conn.fetchval(
            """
            INSERT INTO stand.roster_members(project_id, student_code, fullname, nickname)
            VALUES($1, $2, $3, $3)
            ON CONFLICT(project_id, student_code) WHERE student_code IS NOT NULL AND deleted_at IS NULL
            DO UPDATE SET fullname = excluded.fullname
            RETURNING id
            """,
            row["project_id"],
            clean_code,
            clean_name,
        )
        previous = await conn.fetchrow(
            """
            SELECT row_index, col_index FROM stand.seat_assignments
            WHERE layout_id = $1 AND roster_member_id = $2 AND valid_to IS NULL
            """,
            layout_id,
            member,
        )
        occupant = await conn.fetchval(
            """
            SELECT roster_member_id FROM stand.seat_assignments
            WHERE layout_id = $1 AND row_index = $2 AND col_index = $3 AND valid_to IS NULL
            """,
            layout_id,
            r,
            c,
        )
        if occupant == member:
            return {"assigned": True}
        if occupant and not previous:
            raise conflict("ERR-STAND-SEAT-OCCUPIED", "ที่นั่งมีคนแล้ว กรุณาเลือกที่ว่าง")
        await conn.execute(
            """
            UPDATE stand.seat_assignments
            SET valid_to = GREATEST(clock_timestamp(), valid_from + interval '1 microsecond')
            WHERE layout_id = $1 AND roster_member_id = ANY($2::bigint[]) AND valid_to IS NULL
            """,
            layout_id,
            [v for v in [member, occupant] if v],
        )
        assignments = [(layout_id, member, r, c, actor_id)]
        if occupant and previous:
            assignments.append(
                (layout_id, occupant, previous["row_index"], previous["col_index"], actor_id)
            )
        await conn.executemany(
            """
            INSERT INTO stand.seat_assignments(
                layout_id, roster_member_id, row_index, col_index, assigned_by
            )
            VALUES($1, $2, $3, $4, $5)
            """,
            assignments,
        )
        return {"assigned": True}


async def unassign_seat(
    pool: asyncpg.Pool, actor_id: int, layout_id: int, seat: str
) -> dict:
    async with _workspace(
        pool, actor_id, layout_id, "STAND_ROSTER", "STAND_UNASSIGN", write=True
    ) as (conn, row, _kit):
        if seat not in seat_keys(row):
            raise invalid("ERR-STAND-SEAT-INVALID", "ที่นั่งไม่อยู่ในผัง")
        r, c = map(int, seat.split(","))
        updated = await conn.fetchval(
            """
            UPDATE stand.seat_assignments
            SET valid_to = GREATEST(clock_timestamp(), valid_from + interval '1 microsecond')
            WHERE layout_id = $1 AND row_index = $2 AND col_index = $3 AND valid_to IS NULL
            RETURNING id
            """,
            layout_id,
            r,
            c,
        )
        return {"unassigned": bool(updated)}


async def swap_seats(
    pool: asyncpg.Pool, actor_id: int, layout_id: int, req: SwapSeatsRequest
) -> dict:
    async with _workspace(
        pool, actor_id, layout_id, "STAND_ROSTER", "STAND_SWAP", write=True
    ) as (conn, row, _kit):
        valid_seats = seat_keys(row)
        if req.seat_a not in valid_seats or req.seat_b not in valid_seats:
            raise invalid("ERR-STAND-SEAT-INVALID", "เลือกที่นั่งในผังทั้งสองตำแหน่ง")
        if req.seat_a == req.seat_b:
            raise invalid("ERR-STAND-SWAP-SAME", "กรุณาเลือกที่นั่งสองตำแหน่งที่ต่างกัน")
        ra, ca = map(int, req.seat_a.split(","))
        rb, cb = map(int, req.seat_b.split(","))
        occ_a = await conn.fetchval(
            """
            SELECT roster_member_id FROM stand.seat_assignments
            WHERE layout_id = $1 AND row_index = $2 AND col_index = $3 AND valid_to IS NULL
            """,
            layout_id,
            ra,
            ca,
        )
        occ_b = await conn.fetchval(
            """
            SELECT roster_member_id FROM stand.seat_assignments
            WHERE layout_id = $1 AND row_index = $2 AND col_index = $3 AND valid_to IS NULL
            """,
            layout_id,
            rb,
            cb,
        )
        if not occ_a and not occ_b:
            raise invalid("ERR-STAND-SWAP-EMPTY", "ไม่มีรายชื่อในที่นั่งที่เลือกทั้งสองตำแหน่ง")

        batch_id = await conn.fetchval(
            """
            INSERT INTO stand.swap_batches(project_id, layout_id, reason, actor_user_id)
            VALUES($1, $2, $3, $4)
            RETURNING id
            """,
            row["project_id"],
            layout_id,
            req.reason.strip() or None,
            actor_id,
        )
        member_ids = [m for m in (occ_a, occ_b) if m]
        await conn.execute(
            """
            UPDATE stand.seat_assignments
            SET valid_to = GREATEST(clock_timestamp(), valid_from + interval '1 microsecond')
            WHERE layout_id = $1 AND roster_member_id = ANY($2::bigint[]) AND valid_to IS NULL
            """,
            layout_id,
            member_ids,
        )
        inserts = []
        if occ_a:
            inserts.append((layout_id, occ_a, rb, cb, batch_id, req.reason.strip() or None, actor_id))
        if occ_b:
            inserts.append((layout_id, occ_b, ra, ca, batch_id, req.reason.strip() or None, actor_id))
        await conn.executemany(
            """
            INSERT INTO stand.seat_assignments(
                layout_id, roster_member_id, row_index, col_index,
                swap_batch_id, reason, assigned_by
            )
            VALUES($1, $2, $3, $4, $5, $6, $7)
            """,
            inserts,
        )
        return {"swapped": True, "batch_id": batch_id}


async def bulk_import_roster(
    pool: asyncpg.Pool, actor_id: int, layout_id: int, payload: RosterBulkImport
) -> dict:
    async with _workspace(
        pool, actor_id, layout_id, "STAND_ROSTER", "STAND_ROSTER_IMPORT", write=True
    ) as (conn, row, _kit):
        valid_seats = seat_keys(row)
        imported = 0
        for item in payload.rows:
            if item.seat not in valid_seats or not item.name.strip() or not item.code.strip():
                raise invalid(
                    "ERR-STAND-ROSTER-IMPORT",
                    f"ข้อมูลไม่ถูกต้องที่ตำแหน่ง {item.seat} ({item.code})",
                )
            r, c = map(int, item.seat.split(","))
            clean_code = item.code.strip()
            clean_name = item.name.strip()
            clean_nick = item.nickname.strip() or clean_name
            member = await conn.fetchval(
                """
                INSERT INTO stand.roster_members(project_id, student_code, fullname, nickname)
                VALUES($1, $2, $3, $4)
                ON CONFLICT(project_id, student_code) WHERE student_code IS NOT NULL AND deleted_at IS NULL
                DO UPDATE SET fullname = excluded.fullname, nickname = excluded.nickname
                RETURNING id
                """,
                row["project_id"],
                clean_code,
                clean_name,
                clean_nick,
            )
            await conn.execute(
                """
                UPDATE stand.seat_assignments
                SET valid_to = GREATEST(clock_timestamp(), valid_from + interval '1 microsecond')
                WHERE layout_id = $1 AND valid_to IS NULL
                  AND (roster_member_id = $2 OR (row_index = $3 AND col_index = $4))
                """,
                layout_id,
                member,
                r,
                c,
            )
            await conn.execute(
                """
                INSERT INTO stand.seat_assignments(
                    layout_id, roster_member_id, row_index, col_index, assigned_by
                )
                VALUES($1, $2, $3, $4, $5)
                """,
                layout_id,
                member,
                r,
                c,
                actor_id,
            )
            imported += 1
        return {"imported": imported}


# ── Student Review & Student Live Polling (Subphase 1E, API-SPEC §4.9, §4.14, §5) ──


async def _load_student_review_context(conn: asyncpg.Connection, actor_id: int, slug: str):
    project = await conn.fetchrow(
        """
        SELECT id, name, lifecycle,
               (viewer_access_start IS NULL OR now() >= viewer_access_start)
               AND (viewer_access_end IS NULL OR now() <= viewer_access_end) AS accessible
        FROM stand.projects
        WHERE slug = $1 AND deleted_at IS NULL
        """,
        slug,
    )
    if not project:
        raise not_found("PROJECT")
    if project["lifecycle"] in ("preparation", "lockdown") or not project["accessible"]:
        raise forbidden("งานยังไม่เปิดให้ทบทวน")

    seats = await conn.fetch(
        """
        SELECT a.layout_id, a.row_index, a.col_index,
               l.rows, l.cols, l.row_direction, l.col_direction,
               l.row_label_style, l.col_label_style,
               l.row_label_prefix, l.col_label_prefix,
               l.equipment
        FROM stand.roster_members r
        JOIN public.users u ON u.id = $2 AND u.deleted_at IS NULL
        JOIN stand.seat_assignments a ON a.roster_member_id = r.id AND a.valid_to IS NULL
        JOIN stand.layouts l ON l.id = a.layout_id AND l.project_id = r.project_id AND l.deleted_at IS NULL
        WHERE r.project_id = $1 AND r.deleted_at IS NULL
          AND (r.user_id = u.id OR (r.user_id IS NULL AND r.student_code = u.student_code))
        """,
        project["id"],
        actor_id,
    )
    if not seats:
        raise forbidden("ยังไม่มีที่นั่งในงานนี้")
    return project, seats


async def get_student_review(
    pool: asyncpg.Pool,
    actor_id: int,
    slug: str,
    song_id: int | None = None,
    overview: bool = False,
) -> dict:
    async with pool.acquire() as conn, conn.transaction(
        isolation="repeatable_read", readonly=True
    ):
        project, seats = await _load_student_review_context(conn, actor_id, slug)
        seat_row_by_layout = {int(s["layout_id"]): dict(s) for s in seats}
        by_layout = {int(s["layout_id"]): f'{s["row_index"]},{s["col_index"]}' for s in seats}
        equipment_by_layout = {}
        for s in seats:
            kit = Equipment.model_validate(parse_jsonb(s["equipment"], {}))
            equipment_by_layout[int(s["layout_id"])] = seat_equipment_summary(
                kit, f'{s["row_index"]},{s["col_index"]}'
            )

        if song_id is None:
            songs = await conn.fetch(
                """
                SELECT id, release->'sheet'->>'title' AS title,
                       layout_id, overview_enabled,
                       release->>'release_id' AS release_id
                FROM stand.songs
                WHERE layout_id = ANY($1::bigint[]) AND deleted_at IS NULL AND release IS NOT NULL
                ORDER BY order_index, id
                """,
                list(by_layout),
            )
            return {
                "name": project["name"],
                "seats": {int(s["layout_id"]): seat_label(s) for s in seats},
                "seat_keys": by_layout,
                "equipment": equipment_by_layout,
                "songs": [dict(s) for s in songs],
            }

        record = await conn.fetchrow(
            """
            SELECT layout_id, release, overview_enabled
            FROM stand.songs
            WHERE id = $1 AND layout_id = ANY($2::bigint[])
              AND release IS NOT NULL AND deleted_at IS NULL
            """,
            song_id,
            list(by_layout),
        )
        if not record or (overview and not record["overview_enabled"]):
            raise forbidden("ยังไม่มีสิทธิ์ดู")
        release = parse_jsonb(record["release"], {})
        lid = int(record["layout_id"])
        my_key = by_layout[lid]
        seat_row = seat_row_by_layout[lid]

        if overview:
            # Explicit 8-field allowlist เท่านั้น (API-SPEC §5.2)
            rel_meta = release.get("layout_meta") if isinstance(release.get("layout_meta"), dict) else {}
            return {
                "release_id": release.get("release_id"),
                "published_version": release.get("published_version"),
                "rows": int(rel_meta.get("rows", release.get("rows", seat_row["rows"]))),
                "cols": int(rel_meta.get("cols", release.get("cols", seat_row["cols"]))),
                "row_direction": rel_meta.get("row_direction", release.get("row_direction", seat_row["row_direction"])),
                "col_direction": rel_meta.get("col_direction", release.get("col_direction", seat_row["col_direction"])),
                "frames": release.get("frames") or [],
                "my_seat": my_key,
            }

        # Seat-scoped review with 030 fallback (DATA-MODEL §6.1)
        if "equipment" in release:
            rel_kit = Equipment.model_validate(release["equipment"])
            my_gear = seat_equipment_summary(rel_kit, my_key)
        else:
            my_gear = equipment_by_layout.get(lid, [])

        rel_meta = release.get("layout_meta") if isinstance(release.get("layout_meta"), dict) else None
        if rel_meta:
            s_label = seat_label(
                {
                    "row_index": seat_row["row_index"],
                    "col_index": seat_row["col_index"],
                    "row_label_style": rel_meta.get("row_label_style", seat_row["row_label_style"]),
                    "col_label_style": rel_meta.get("col_label_style", seat_row["col_label_style"]),
                    "row_label_prefix": rel_meta.get("row_label_prefix", seat_row["row_label_prefix"]),
                    "col_label_prefix": rel_meta.get("col_label_prefix", seat_row["col_label_prefix"]),
                }
            )
        else:
            s_label = seat_label(seat_row)

        out = seat_sheet(release, my_key, equipment=my_gear)
        out["release_id"] = release.get("release_id")
        out["layout_id"] = lid
        out["my_seat_key"] = my_key
        out["seat_label"] = s_label
        out["count_in_beats"] = int(release.get("count_in_beats") or 0)
        out["timing_mode"] = release.get("timing_mode") or "legacy"
        return out


async def get_student_live_poll(
    pool: asyncpg.Pool,
    actor_id: int,
    slug: str,
    layout_id: int | None = None,
) -> dict:
    """Layout-scoped student live polling (API-SPEC §4.9, Finding #11)."""
    async with pool.acquire() as conn, conn.transaction(
        isolation="repeatable_read", readonly=True
    ):
        project, seats = await _load_student_review_context(conn, actor_id, slug)
        by_layout = {int(s["layout_id"]): f'{s["row_index"]},{s["col_index"]}' for s in seats}
        db_now = await conn.fetchval("SELECT NOW()")

        if layout_id is not None:
            lid = int(layout_id)
            if lid not in by_layout:
                raise forbidden("คุณไม่มีที่นั่งในผังนี้")
            live = await conn.fetchrow(
                """
                SELECT * FROM stand.live_state
                WHERE project_id = $1 AND layout_id = $2
                """,
                project["id"],
                lid,
            )
            return _format_student_live_row(lid, by_layout[lid], dict(live) if live else None, db_now)

        live_rows = await conn.fetch(
            """
            SELECT * FROM stand.live_state
            WHERE project_id = $1 AND layout_id = ANY($2::bigint[])
            """,
            project["id"],
            list(by_layout),
        )
        live_by_layout = {int(r["layout_id"]): dict(r) for r in live_rows}
        return {
            "layouts": {
                lid: _format_student_live_row(lid, my_key, live_by_layout.get(lid), db_now)
                for lid, my_key in sorted(by_layout.items())
            }
        }


def _format_student_live_row(
    layout_id: int, my_seat_key: str, live: dict | None, now: datetime
) -> dict:
    if not live:
        return {
            "layout_id": layout_id,
            "my_seat_key": my_seat_key,
            "is_active": False,
            "is_stale": False,
            "song_id": None,
            "release_id": None,
            "frame_index": 0,
            "seq": 0,
        }
    return {
        "layout_id": layout_id,
        "my_seat_key": my_seat_key,
        "is_active": bool(live["is_active"]),
        "is_stale": _is_live_stale(live, now),
        "song_id": live["song_id"],
        "release_id": live["release_id"],
        "frame_index": int(live["frame_index"]),
        "seq": int(live["seq"]),
    }


# ── Green Import & Song Reorder ──


async def import_green_bundle(
    pool: asyncpg.Pool,
    actor_id: int,
    layout_id: int,
    files: GreenFiles,
    commit: bool = False,
    pilot: bool = False,
) -> dict:
    async with _workspace(
        pool,
        actor_id,
        layout_id,
        "STAND_REHEARSAL_EDIT",
        "STAND_IMPORT" if commit else None,
        write=commit,
    ) as (conn, row, kit):
        if (row["rows"], row["cols"]) != (10, 15) or row["blocked_seats"]:
            raise invalid(
                "ERR-STAND-IMPORT-GEOMETRY",
                "แสตนเขียวใช้ผัง 10 แถว 15 หลักครบทุกตำแหน่ง",
            )
        try:
            songs, roster = parse_files(files)
            if pilot:
                songs = [entry for entry in songs if entry[0] == "1"]
                if not songs:
                    raise ValueError("ไม่พบเพลงนำร่อง song_id=1")
            for _, _, _, sheet in songs:
                resolve(sheet, kit, seat_keys(row))
        except (ValueError, KeyError, TypeError, IndexError) as exc:
            raise invalid("ERR-STAND-IMPORT-INVALID", f"ตรวจไฟล์แสตนเขียว {exc}") from exc

        if roster:
            if commit:
                await authorize_extra_project_permission(
                    conn, actor_id, row["_project"], "STAND_ROSTER"
                )
            else:
                await require_project_permission(conn, actor_id, row["project_id"], "STAND_ROSTER")

        added = 0
        deleted_collisions: list[dict] = []
        for sid, order, show_code, sheet in songs:
            code = f"green-{layout_id}-{sid}"
            existing = await conn.fetchrow(
                "SELECT id, deleted_at, title, show_code FROM stand.songs WHERE project_id = $1 AND code = $2",
                row["project_id"],
                code,
            )
            if existing:
                if existing["deleted_at"] is not None:
                    deleted_collisions.append(
                        {
                            "song_id": int(existing["id"]),
                            "code": code,
                            "show_code": show_code,
                            "title": existing["title"],
                        }
                    )
                continue
            added += 1
            if commit:
                song = await conn.fetchval(
                    """
                    INSERT INTO stand.songs(
                        project_id, layout_id, code, show_code, title, bpm, order_index, created_by, updated_by
                    )
                    VALUES($1, $2, $3, $4, $5, $6, $7, $8, $8)
                    RETURNING id
                    """,
                    row["project_id"],
                    layout_id,
                    code,
                    show_code,
                    sheet.title,
                    sheet.bpm,
                    order,
                    actor_id,
                )
                await _write_sheet(conn, song, sheet)

        for person, r, c in roster:
            ext = f"green-{layout_id}-{r},{c}"
            if await conn.fetchval(
                """
                SELECT id FROM stand.roster_members
                WHERE project_id = $1 AND external_key = $2 AND deleted_at IS NULL
                """,
                row["project_id"],
                ext,
            ):
                continue
            if await conn.fetchval(
                """
                SELECT id FROM stand.seat_assignments
                WHERE layout_id = $1 AND row_index = $2 AND col_index = $3 AND valid_to IS NULL
                """,
                layout_id,
                r,
                c,
            ):
                raise conflict("ERR-STAND-SEAT-OCCUPIED", f"ที่นั่ง {r},{c} มีผู้ใช้แล้ว")
            if commit:
                member = await conn.fetchval(
                    """
                    INSERT INTO stand.roster_members(
                        project_id, external_key, fullname, nickname, title,
                        first_name, last_name, classroom_code, grade, student_number
                    )
                    VALUES($1, $2, $3, $4, $5, $6, $7, $8, $9, $10)
                    RETURNING id
                    """,
                    row["project_id"],
                    ext,
                    person["fullname"],
                    person["nickname"],
                    person.get("title"),
                    person.get("first_name"),
                    person.get("last_name"),
                    person.get("classroom_code"),
                    person.get("grade"),
                    str(person["student_number"]) if person.get("student_number") else None,
                )
                await conn.execute(
                    """
                    INSERT INTO stand.seat_assignments(
                        layout_id, roster_member_id, row_index, col_index, assigned_by
                    )
                    VALUES($1, $2, $3, $4, $5)
                    """,
                    layout_id,
                    member,
                    r,
                    c,
                    actor_id,
                )
        return {
            "songs": len(songs),
            "new_songs": added,
            "cues": sum(len(s.cues) for _, _, _, s in songs),
            "seats": len(roster),
            "deleted_song_exists": deleted_collisions or None,
        }


async def reorder_songs(
    pool: asyncpg.Pool, actor_id: int, layout_id: int, order: SongOrder
) -> dict:
    async with _workspace(
        pool, actor_id, layout_id, "STAND_REHEARSAL_EDIT", "STAND_ORDER_SONGS", write=True
    ) as (conn, _, _kit):
        current = await conn.fetch(
            "SELECT id FROM stand.songs WHERE layout_id = $1 AND deleted_at IS NULL ORDER BY order_index, id",
            layout_id,
        )
        if [r["id"] for r in current] != order.previous or sorted(order.ids) != sorted(
            order.previous
        ):
            raise conflict("ERR-STAND-ORDER-CONFLICT", "ลำดับเพลงเปลี่ยนแล้ว กรุณาโหลดใหม่")
        await conn.executemany(
            "UPDATE stand.songs SET order_index = $1 WHERE id = $2",
            list(enumerate(order.ids)),
        )
        return {"saved": True}
