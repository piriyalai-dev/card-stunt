"""Business logic สำหรับระบบซ้อมแสตนเชียร์ — raw asyncpg, ไม่มี ORM."""

import json
from contextlib import asynccontextmanager
from uuid import uuid4

import asyncpg

from core.logger import AuditLogger
from core.stand.errors import conflict, forbidden, invalid, not_found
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
from models.stand.rehearsal_schemas import (
    Assignment,
    Equipment,
    GreenFiles,
    KitEdit,
    RosterBulkImport,
    Sheet,
    SongEdit,
    SongOrder,
    SwapSeatsRequest,
)
from services.stand._common import parse_jsonb


@asynccontextmanager
async def _workspace(
    pool: asyncpg.Pool,
    actor_id: int,
    layout_id: int,
    permission: str,
    action: str | None = None,
):
    async with pool.acquire() as conn, conn.transaction():
        row = await conn.fetchrow(
            """
            SELECT l.* FROM stand.layouts l
            JOIN stand.projects p ON p.id = l.project_id
            WHERE l.id = $1 AND l.deleted_at IS NULL AND p.deleted_at IS NULL
            FOR update OF l
            """,
            layout_id,
        )
        if not row:
            raise not_found("LAYOUT")
        await require_project_permission(conn, actor_id, row["project_id"], permission)
        layout = dict(row)
        layout["blocked_seats"] = parse_jsonb(layout["blocked_seats"])
        kit = Equipment.model_validate(parse_jsonb(layout["equipment"]))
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


async def _song_row(conn: asyncpg.Connection, layout_id: int, song_id: int):
    row = await conn.fetchrow(
        "SELECT * FROM stand.songs WHERE layout_id = $1 AND id = $2 AND deleted_at IS NULL",
        layout_id,
        song_id,
    )
    if not row:
        raise not_found("SONG")
    return row


async def _read_sheet(conn: asyncpg.Connection, row) -> Sheet:
    frames = await conn.fetch(
        "SELECT * FROM stand.frames WHERE song_id = $1 AND deleted_at IS NULL ORDER BY order_index, id",
        row["id"],
    )
    lyrics = await conn.fetch(
        "SELECT text FROM stand.lyric_lines WHERE song_id = $1 ORDER BY line_no",
        row["id"],
    )
    return Sheet(
        title=row["title"],
        bpm=row["bpm"],
        meter=row["time_signature"],
        lyrics=[x["text"] for x in lyrics],
        cues=[
            {
                "signal": f["cue"] or f["name"] or "คิว",
                "kind": f["signal_type"] if f["signal_type"] != "count" else "นับ",
                "movement_confirmed": f["movement_confirmed"],
                "line": f["lyric_line"],
                "highlight": f["lyric_highlight"] or "",
                "beats": f["beats"] or row["default_beats"],
                "moves": parse_jsonb(f["instructions"]),
                "targets": parse_jsonb(f["targets"]),
            }
            for f in frames
        ],
    )


async def _write_sheet(conn: asyncpg.Connection, song_id: int, sheet: Sheet) -> None:
    await conn.execute("DELETE FROM stand.lyric_lines WHERE song_id = $1", song_id)
    if sheet.lyrics:
        await conn.executemany(
            "INSERT INTO stand.lyric_lines(song_id, line_no, text) VALUES($1, $2, $3)",
            [(song_id, i, line) for i, line in enumerate(sheet.lyrics, 1)],
        )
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
    async with _workspace(pool, actor_id, layout_id, "STAND_VIEW") as (conn, row, kit):
        songs_rows = await conn.fetch(
            """
            SELECT id, title, version, overview_enabled,
                   release IS NOT NULL AS published,
                   COALESCE((release->>'published_version')::int, 0) AS published_version
            FROM stand.songs
            WHERE layout_id = $1 AND deleted_at IS NULL
            ORDER BY order_index, id
            """,
            layout_id,
        )
        songs = [
            {
                "id": s["id"],
                "title": s["title"],
                "version": s["version"],
                "overview_enabled": s["overview_enabled"],
                "published": s["published"],
                "has_unpublished_changes": bool(
                    s["published"]
                    and s["published_version"]
                    and s["published_version"] != s["version"]
                ),
            }
            for s in songs_rows
        ]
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
        return {
            "equipment": kit,
            "version": row["equipment_version"],
            "songs": songs,
            "roster": [dict(r) for r in roster_rows],
            "zones": zones,
        }


async def save_equipment(
    pool: asyncpg.Pool, actor_id: int, layout_id: int, edit: KitEdit
) -> int:
    async with _workspace(
        pool, actor_id, layout_id, "STAND_REHEARSAL_EDIT", "STAND_EQUIPMENT"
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
    async with _workspace(pool, actor_id, layout_id, "STAND_VIEW") as (conn, row, kit):
        record = await _song_row(conn, layout_id, song_id)
        sheet = await _read_sheet(conn, record)
        seats = seat_keys(row)
        frames, issues = resolve(sheet, kit, seats)
        suggestions = suggest_target_matches(sheet, kit, seats)
        return {
            "sheet": sheet,
            "version": record["version"],
            "issues": issues,
            "frames": frames,
            "suggestions": suggestions,
        }


async def get_seat_preview(
    pool: asyncpg.Pool, actor_id: int, layout_id: int, song_id: int, seat: str
) -> dict:
    async with _workspace(pool, actor_id, layout_id, "STAND_VIEW") as (conn, row, kit):
        if seat not in seat_keys(row):
            raise invalid("ERR-STAND-SEAT-INVALID", "เลือกที่นั่งในผัง")
        sheet = await _read_sheet(conn, await _song_row(conn, layout_id, song_id))
        return seat_sheet(
            {"sheet": sheet.model_dump()},
            seat,
            equipment=seat_equipment_summary(kit, seat),
        )


async def save_song(
    pool: asyncpg.Pool, actor_id: int, layout_id: int, song_id: int, edit: SongEdit
) -> dict:
    async with _workspace(
        pool, actor_id, layout_id, "STAND_REHEARSAL_EDIT", "STAND_EDIT_SONG"
    ) as (conn, row, kit):
        seats = seat_keys(row)
        frames, issues = resolve(edit.sheet, kit, seats)
        suggestions = suggest_target_matches(edit.sheet, kit, seats)
        if song_id:
            record = await _song_row(conn, layout_id, song_id)
            if record["version"] != edit.version:
                raise conflict(
                    "ERR-STAND-VERSION-CONFLICT", "เพลงถูกแก้ไขแล้ว กรุณาโหลดใหม่"
                )
            version = await conn.fetchval(
                """
                UPDATE stand.songs
                SET title = $2, bpm = $3, time_signature = $4,
                    version = version + 1, updated_at = now()
                WHERE id = $1
                RETURNING version
                """,
                song_id,
                edit.sheet.title,
                edit.sheet.bpm,
                edit.sheet.meter,
            )
        else:
            code = (edit.creation_key or uuid4()).hex
            existing = await conn.fetchrow(
                "SELECT * FROM stand.songs WHERE project_id = $1 AND code = $2",
                row["project_id"],
                code,
            )
            if existing:
                if (
                    existing["layout_id"] != layout_id
                    or await _read_sheet(conn, existing) != edit.sheet
                ):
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
                }
            song_id = await conn.fetchval(
                """
                INSERT INTO stand.songs(
                    project_id, layout_id, code, title, bpm, time_signature, created_by
                )
                VALUES($1, $2, $3, $4, $5, $6, $7)
                RETURNING id
                """,
                row["project_id"],
                layout_id,
                code,
                edit.sheet.title,
                edit.sheet.bpm,
                edit.sheet.meter,
                actor_id,
            )
            version = 1
        await _write_sheet(conn, song_id, edit.sheet)
        return {
            "id": song_id,
            "version": version,
            "issues": issues,
            "frames": frames,
            "suggestions": suggestions,
        }


async def publish_song(
    pool: asyncpg.Pool, actor_id: int, layout_id: int, song_id: int, version: int
) -> dict:
    async with _workspace(
        pool, actor_id, layout_id, "STAND_REHEARSAL_EDIT", "STAND_PUBLISH"
    ) as (conn, row, kit):
        record = await _song_row(conn, layout_id, song_id)
        if version != record["version"]:
            raise conflict("ERR-STAND-VERSION-CONFLICT", "กรุณาโหลดฉบับล่าสุด")
        sheet = await _read_sheet(conn, record)
        frames, issues = resolve(sheet, kit, seat_keys(row))
        if issues or not sheet.cues:
            raise invalid("ERR-STAND-PUBLISH-BLOCKED", (issues or ["กรุณาเพิ่มคิว"])[0])
        release = {
            "published_version": version,
            "sheet": sheet.model_dump(),
            "frames": frames,
            "rows": row["rows"],
            "cols": row["cols"],
            "row_direction": row["row_direction"],
            "col_direction": row["col_direction"],
            "equipment": kit.model_dump(),
        }
        await conn.execute(
            "UPDATE stand.songs SET release = $2, status = 'published', updated_at = now() WHERE id = $1",
            song_id,
            json.dumps(release),
        )
        return {"published": True}


async def set_overview_access(
    pool: asyncpg.Pool, actor_id: int, layout_id: int, song_id: int, enabled: bool
) -> dict:
    async with _workspace(
        pool, actor_id, layout_id, "STAND_REHEARSAL_EDIT", "STAND_OVERVIEW_ACCESS"
    ) as (conn, _, _kit):
        await _song_row(conn, layout_id, song_id)
        await conn.execute(
            "UPDATE stand.songs SET overview_enabled = $2, updated_at = now() WHERE id = $1",
            song_id,
            enabled,
        )
        return {"enabled": enabled}


async def assign_seat(
    pool: asyncpg.Pool, actor_id: int, layout_id: int, edit: Assignment
) -> dict:
    async with _workspace(
        pool, actor_id, layout_id, "STAND_ROSTER", "STAND_ASSIGN"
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
            DO update SET fullname = excluded.fullname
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
        pool, actor_id, layout_id, "STAND_ROSTER", "STAND_UNASSIGN"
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
        pool, actor_id, layout_id, "STAND_ROSTER", "STAND_SWAP"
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
        pool, actor_id, layout_id, "STAND_ROSTER", "STAND_ROSTER_IMPORT"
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
                DO update SET fullname = excluded.fullname, nickname = excluded.nickname
                RETURNING id
                """,
                row["project_id"],
                clean_code,
                clean_name,
                clean_nick,
            )
            # close existing assignment for this member or seat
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
        by_layout = {s["layout_id"]: f'{s["row_index"]},{s["col_index"]}' for s in seats}
        equipment_by_layout = {}
        for s in seats:
            kit = Equipment.model_validate(parse_jsonb(s["equipment"]))
            equipment_by_layout[s["layout_id"]] = seat_equipment_summary(
                kit, f'{s["row_index"]},{s["col_index"]}'
            )

        if song_id is None:
            songs = await conn.fetch(
                """
                SELECT id, release->'sheet'->>'title' AS title, layout_id, overview_enabled
                FROM stand.songs
                WHERE layout_id = ANY($1::bigint[]) AND deleted_at IS NULL AND release IS NOT NULL
                ORDER BY order_index, id
                """,
                list(by_layout),
            )
            return {
                "name": project["name"],
                "seats": {s["layout_id"]: seat_label(s) for s in seats},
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
        release = parse_jsonb(record["release"])
        my_key = by_layout[record["layout_id"]]
        if overview:
            return {
                k: v
                for k, v in release.items()
                if k not in ("sheet", "equipment")
            } | {"my_seat": my_key}

        # Use release equipment snapshot if available, else current layout equipment
        if "equipment" in release:
            rel_kit = Equipment.model_validate(release["equipment"])
            my_gear = seat_equipment_summary(rel_kit, my_key)
        else:
            my_gear = equipment_by_layout.get(record["layout_id"], [])
        return seat_sheet(release, my_key, equipment=my_gear)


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
            for _, _, sheet in songs:
                resolve(sheet, kit, seat_keys(row))
        except (ValueError, KeyError, TypeError, IndexError) as exc:
            raise invalid("ERR-STAND-IMPORT-INVALID", f"ตรวจไฟล์แสตนเขียว {exc}") from exc

        if roster:
            await require_project_permission(conn, actor_id, row["project_id"], "STAND_ROSTER")

        added = 0
        for sid, order, sheet in songs:
            code = f"green-{layout_id}-{sid}"
            exists = await conn.fetchval(
                "SELECT id FROM stand.songs WHERE project_id = $1 AND code = $2",
                row["project_id"],
                code,
            )
            if exists:
                continue
            added += 1
            if commit:
                song = await conn.fetchval(
                    """
                    INSERT INTO stand.songs(project_id, layout_id, code, title, bpm, order_index)
                    VALUES($1, $2, $3, $4, $5, $6)
                    RETURNING id
                    """,
                    row["project_id"],
                    layout_id,
                    code,
                    sheet.title,
                    sheet.bpm,
                    order,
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
            "cues": sum(len(s.cues) for _, _, s in songs),
            "seats": len(roster),
        }


async def reorder_songs(
    pool: asyncpg.Pool, actor_id: int, layout_id: int, order: SongOrder
) -> dict:
    async with _workspace(
        pool, actor_id, layout_id, "STAND_REHEARSAL_EDIT", "STAND_ORDER_SONGS"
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
