"""
📱 Student Viewer — ดึงโพยที่นั่งของตัวเอง (login บังคับ · ไม่รับ row/col/student_code จาก client)

แทนที่ `public/*` เดิม — ตอนนี้ผูกกับ identity ของ user (pirivoice_user_id หรือ student_code)
⇒ นักเรียนเห็นเฉพาะที่นั่งตัวเองใน event ที่มีชื่ออยู่ใน `seat_rosters` เท่านั้น
"""
import json
from datetime import datetime, timezone

import asyncpg

from core.exceptions import ForbiddenError, NotFoundError
from core.grid import StandGeometry, is_blocked, seat_labels, extract_plate
from core.logger import AuditLogger
from services import timeline_service


# ── identity matching ──────────────────────────────────────────────

async def _user_identity(conn: asyncpg.Connection, user_id: int):
    """(pirivoice_user_id, student_code) ของ user — 403 ถ้าไม่มีทั้งคู่ (ยังไม่ได้ผูก/import)."""
    row = await conn.fetchrow(
        "SELECT pirivoice_user_id, student_code FROM users WHERE id = $1 AND deleted_at IS NULL",
        int(user_id),
    )
    if not row:
        raise ForbiddenError("NOT_IN_ROSTER")
    sc = (row["student_code"] or "").strip() if row["student_code"] else None
    return row["pirivoice_user_id"], sc


def _match_condition():
    """SQL เงื่อนไขจับคู่ roster กับ user — pirivoice_user_id ตรง หรือ student_code ตรง."""
    return (
        " (($1::int IS NOT NULL AND r.pirivoice_user_id = $1)"
        "  OR ($2::text IS NOT NULL AND r.student_code = $2))"
    )


async def _assert_in_roster(conn, event_id, pvid, sc) -> None:
    ok = await conn.fetchval(
        f"SELECT 1 FROM seat_rosters r WHERE r.event_id = $3 AND r.deleted_at IS NULL"
        f" AND {_match_condition()} LIMIT 1",
        pvid, sc, event_id,
    )
    if not ok:
        raise ForbiddenError("NOT_IN_ROSTER")


# ── helpers (ย้ายจาก public_service เดิม) ───────────────────────────

async def _get_public_event(conn: asyncpg.Connection, slug: str):
    row = await conn.fetchrow(
        "SELECT * FROM events WHERE slug = $1 AND deleted_at IS NULL", slug,
    )
    if not row:
        raise NotFoundError("ไม่พบ event")
    if not row["public_access_enabled"] or row["published_version"] <= 0:
        raise NotFoundError("event ยังไม่เผยแพร่")
    return row


async def assert_viewer_window(conn, ev, user_id: int, *, audit: bool = True) -> None:
    """ล็อก kill switch + หน้าต่างเวลา (Phase 5.2) — raise ForbiddenError พร้อมรหัสเหตุผล.

    รหัส: VIEWER_LOCKED (kill switch) · VIEWER_NOT_OPEN (ยังไม่ถึงเวลา) · VIEWER_CLOSED (หมดเวลา)
    """
    now = datetime.now(timezone.utc)
    reason = None
    if ev["viewer_locked"]:
        reason = "VIEWER_LOCKED"
    elif ev["viewer_access_start"] is not None and now < ev["viewer_access_start"]:
        reason = "VIEWER_NOT_OPEN"
    elif ev["viewer_access_end"] is not None and now > ev["viewer_access_end"]:
        reason = "VIEWER_CLOSED"
    if reason is None:
        return
    if audit:
        await AuditLogger("viewer").log(
            conn, "VIEW_DENIED", str(user_id), "web",
            user_id=user_id, entity_type="event", entity_id=str(ev["id"]),
            status="error", error_detail=reason,
        )
    raise ForbiddenError(reason)


def _watermark_payload(ev, row_label: str, seat_label: str, roster) -> dict:
    """ลายน้ำไดนามิก (Phase 5.1) — client เรนเดอร์ซ้ำพร้อมเวลาปัจจุบันของเครื่องผู้ชม."""
    return {
        "enabled": bool(ev["watermark_enabled"]),
        "seat_label": f"{row_label}{seat_label}",
        "student_code": roster["student_code"],
        "student_name": roster["student_name"],
    }


async def _audit_view(conn, action: str, user_id: int, event_id: int, detail: str = "-") -> None:
    await AuditLogger("viewer").log(
        conn, action, str(user_id), "web",
        user_id=user_id, entity_type="event", entity_id=str(event_id), error_detail=detail,
    )


def _jsonb(v):
    return json.loads(v) if isinstance(v, str) else (v or [])


async def _load_event_palettes(conn, event_id) -> list:
    """โหลด palette A/B ของ event พร้อมสี — ต้องแนบมากับ my-seat ไม่งั้น render plate ไม่ได้ออฟไลน์."""
    ev = await conn.fetchrow("SELECT palette_a_id, palette_b_id FROM events WHERE id = $1", event_id)
    ids = []
    for pid in (ev["palette_a_id"], ev["palette_b_id"]):
        if pid and pid not in ids:
            ids.append(pid)
    palettes = []
    for pid in ids:
        p = await conn.fetchrow("SELECT id, name FROM palettes WHERE id = $1 AND deleted_at IS NULL", pid)
        if not p:
            continue
        colors = [
            {"id": c["id"], "code": c["code"], "name_th": c["name_th"],
             "hex": c["hex"], "text_color": c["text_color"]}
            for c in await conn.fetch(
                "SELECT id, code, name_th, hex, text_color FROM palette_colors"
                " WHERE palette_id = $1 AND deleted_at IS NULL ORDER BY order_index, id", p["id"],
            )
        ]
        palettes.append({"id": p["id"], "name": p["name"], "colors": colors})
    return palettes


async def _build_seat(conn, ev, stand, g, r0, c0, roster) -> dict:
    rl, sl = seat_labels(r0, c0, g, stand["row_label_style"], stand["col_label_style"],
                         stand["row_label_prefix"], stand["col_label_prefix"])
    student = {"student_code": roster["student_code"], "student_name": roster["student_name"]}

    palettes = await _load_event_palettes(conn, ev["id"])

    stunts = []
    # ⚠️ ต้องกรอง stand_id — งานที่มีหลายแสตน แต่ละแสตนมีฉากของตัวเอง
    for s in await conn.fetch(
        "SELECT id, code, title, notes, side, grid_width, grid_height, grid_data FROM stunts"
        " WHERE event_id = $1 AND stand_id = $2 AND deleted_at IS NULL AND status = 'published'"
        " ORDER BY order_index, id",
        ev["id"], stand["id"],
    ):
        grid = _jsonb(s["grid_data"])
        plate = extract_plate(grid, g, r0, c0) if len(grid) == s["grid_width"] * s["grid_height"] else None
        stunts.append({
            "id": s["id"], "code": s["code"], "title": s["title"], "notes": s["notes"],
            "side": s["side"], "plate": plate,
        })

    return {
        "slug": ev["slug"], "name": ev["name"],
        "event_date": ev["event_date"].isoformat() if ev["event_date"] else None,
        "published_version": ev["published_version"],
        "stand_id": stand["id"], "row_index": r0, "col_index": c0,
        "row_label": rl, "seat_label": sl, "student": student,
        "palettes": palettes, "stunts": stunts,
    }


# ── viewer endpoints ───────────────────────────────────────────────

async def my_events(pool: asyncpg.Pool, user_id: int) -> list:
    """ทุกงานที่มีชื่อของ user ใน roster — คืน `is_open` บอกว่างานนั้นเปิดให้ผู้ชมหรือยัง

    ⚠️ **ไม่กรองงานที่ยังไม่เผยแพร่ออก** — ไม่งั้นนักเรียนที่เพิ่งนำเข้ารายชื่อจะเห็น
       "ไม่มีรายชื่อ" ทั้งที่ชื่ออยู่แล้ว (แยกไม่ออกจาก "ไม่มีชื่อจริง") ⇒ คืนมาแต่ติดธง
       `is_open=false` ให้หน้าเว็บบอกว่า "รอผู้ดูแลเผยแพร่" แทน
       · ความปลอดภัย: เห็นเฉพาะงานที่ *ตัวเองมีชื่อใน roster* — ไม่เปิดเผยงานอื่น
    """
    async with pool.acquire() as conn:
        pvid, sc = await _user_identity(conn, user_id)
        rows = await conn.fetch(
            f"""
            SELECT DISTINCT ON (e.id) e.slug, e.name, e.event_date,
                   e.public_access_enabled, e.published_version,
                   e.viewer_locked, e.viewer_access_start, e.viewer_access_end,
                   r.row_label, r.seat_label
            FROM seat_rosters r
            JOIN events e ON e.id = r.event_id
            WHERE r.deleted_at IS NULL
              AND e.deleted_at IS NULL AND e.status != 'archived'
              AND {_match_condition()}
            ORDER BY e.id, r.id
            """,
            pvid, sc,
        )
    now = datetime.now(timezone.utc)

    def _window_open(r) -> bool:
        start, end = r["viewer_access_start"], r["viewer_access_end"]
        return (start is None or now >= start) and (end is None or now <= end)

    return [
        {
            "slug": r["slug"],
            "name": r["name"],
            "event_date": r["event_date"].isoformat() if r["event_date"] else None,
            "row_label": r["row_label"],
            "seat_label": r["seat_label"],
            "is_open": bool(
                r["public_access_enabled"] and r["published_version"] > 0
                and not r["viewer_locked"] and _window_open(r)
            ),
        }
        for r in rows
    ]


async def my_seat(pool: asyncpg.Pool, user_id: int, slug: str):
    """โพยที่นั่งของ user ใน event นี้ — คืน (seat, published_version) · 403 NOT_IN_ROSTER ถ้าไม่มีชื่อ."""
    async with pool.acquire() as conn:
        pvid, sc = await _user_identity(conn, user_id)
        ev = await _get_public_event(conn, slug)
        await assert_viewer_window(conn, ev, user_id)
        roster = await conn.fetchrow(
            f"SELECT stand_id, row_index, col_index, student_code, student_name FROM seat_rosters r"
            f" WHERE r.event_id = $3 AND r.deleted_at IS NULL AND {_match_condition()}"
            f" ORDER BY r.id LIMIT 1",
            pvid, sc, ev["id"],
        )
        if not roster:
            raise ForbiddenError("NOT_IN_ROSTER")
        stand = await conn.fetchrow(
            "SELECT * FROM stands WHERE id = $1 AND event_id = $2 AND deleted_at IS NULL",
            roster["stand_id"], ev["id"],
        )
        if not stand:
            raise NotFoundError("ไม่พบ stand ของที่นั่งนี้")
        g = StandGeometry(rows=stand["rows"], cols=stand["cols"], sub_rows=stand["sub_rows"],
                          sub_cols=stand["sub_cols"], row_direction=stand["row_direction"],
                          col_direction=stand["col_direction"])
        r0, c0 = roster["row_index"], roster["col_index"]
        if is_blocked(r0, c0, _jsonb(stand["blocked_seats"])):
            raise NotFoundError("ที่นั่งนี้เป็นช่องปิด")
        seat = await _build_seat(conn, ev, stand, g, r0, c0, roster)
        seat["watermark"] = _watermark_payload(ev, seat["row_label"], seat["seat_label"], roster)
        await _audit_view(conn, "VIEW_SEAT", user_id, ev["id"])
        return seat, ev["published_version"]


async def version(pool: asyncpg.Pool, user_id: int, slug: str) -> dict:
    """published_version ของ event — ตรวจว่าอยู่ใน roster ก่อน (เล็ก < 100 bytes)."""
    async with pool.acquire() as conn:
        pvid, sc = await _user_identity(conn, user_id)
        ev = await _get_public_event(conn, slug)
        await assert_viewer_window(conn, ev, user_id, audit=False)
        await _assert_in_roster(conn, ev["id"], pvid, sc)
        return {
            "published_version": ev["published_version"],
            "updated_at": ev["updated_at"].isoformat(),
        }


async def event_id_for_member(pool: asyncpg.Pool, user_id: int, slug: str) -> int:
    """event_id ถ้า user อยู่ใน roster ของงาน — ใช้เป็น gate ของ SSE live."""
    async with pool.acquire() as conn:
        pvid, sc = await _user_identity(conn, user_id)
        ev = await _get_public_event(conn, slug)
        await assert_viewer_window(conn, ev, user_id)
        await _assert_in_roster(conn, ev["id"], pvid, sc)
        return ev["id"]


async def my_cues(pool: asyncpg.Pool, user_id: int, slug: str) -> dict:
    """คิวเฉพาะที่นั่ง (โหมดแสตนเชียร์) — ส่งข้อมูลเฉพาะที่นั่งของ user เท่านั้น (seat-scoped).

    - ต้องเป็นสมาชิก roster ของ event · event ต้องเป็น cheering_stand
    - รวมเฉพาะ section ที่ status='published' (progressive unlock)
    - ต่อ section: frames ที่ผ่านการ resolve สำหรับที่นั่งนี้ (mirror มุมนักเรียน) + actions + lyrics
    """
    async with pool.acquire() as conn:
        pvid, sc = await _user_identity(conn, user_id)
        ev = await conn.fetchrow("SELECT * FROM events WHERE slug = $1 AND deleted_at IS NULL", slug)
        if not ev:
            raise NotFoundError("ไม่พบ event")
        if ev["project_mode"] != "cheering_stand":
            raise NotFoundError("งานนี้ไม่ใช่โหมดแสตนเชียร์")
        await assert_viewer_window(conn, ev, user_id)
        roster = await conn.fetchrow(
            f"SELECT stand_id, row_index, col_index, student_code, student_name FROM seat_rosters r"
            f" WHERE r.event_id = $3 AND r.deleted_at IS NULL AND {_match_condition()}"
            f" ORDER BY r.id LIMIT 1",
            pvid, sc, ev["id"],
        )
        if not roster:
            raise ForbiddenError("NOT_IN_ROSTER")
        stand = await conn.fetchrow(
            "SELECT * FROM stands WHERE id = $1 AND event_id = $2 AND deleted_at IS NULL",
            roster["stand_id"], ev["id"],
        )
        if not stand:
            raise NotFoundError("ไม่พบ stand ของที่นั่งนี้")
        r0, c0 = roster["row_index"], roster["col_index"]
        if is_blocked(r0, c0, _jsonb(stand["blocked_seats"])):
            raise NotFoundError("ที่นั่งนี้เป็นช่องปิด")
        g = StandGeometry(rows=stand["rows"], cols=stand["cols"], sub_rows=stand["sub_rows"],
                          sub_cols=stand["sub_cols"], row_direction=stand["row_direction"],
                          col_direction=stand["col_direction"])
        rl, sl = seat_labels(r0, c0, g, stand["row_label_style"], stand["col_label_style"],
                             stand["row_label_prefix"], stand["col_label_prefix"])

        sections_out = []
        secs = await conn.fetch(
            "SELECT id FROM sections WHERE event_id = $1 AND stand_id = $2"
            " AND status = 'published' AND deleted_at IS NULL ORDER BY order_index, id",
            ev["id"], stand["id"],
        )
        for s in secs:
            ctx = await timeline_service._section_ctx(conn, s["id"])
            compiled = await timeline_service.compile_section(conn, ctx)
            cues = timeline_service.seat_cues(ctx, compiled, r0, c0)
            # neighbor context (เพื่อนซ้าย/ขวา) — แสดงสีอ้างอิงตอนซ้อมบนแสตนจริง
            cols = ctx["cols"]
            left = timeline_service.seat_cues(ctx, compiled, r0, c0 - 1)["frames"] if c0 > 0 else None
            right = (timeline_service.seat_cues(ctx, compiled, r0, c0 + 1)["frames"]
                     if c0 + 1 < cols else None)

            def _rep(fr):
                return fr.get("prop") if "prop" in fr else fr.get("prop_student_left")

            for i, f in enumerate(cues["frames"]):
                f["neighbor_left"] = _rep(left[i]) if left and i < len(left) else None
                f["neighbor_right"] = _rep(right[i]) if right and i < len(right) else None
            sections_out.append({
                "id": s["id"], "code": ctx["code"], "title": ctx["title"], "kind": ctx["kind"],
                "slot_mode": ctx["slot_mode"], "bpm": ctx["bpm"],
                "default_beats": ctx["default_beats"],
                "frames": cues["frames"], "props_used": cues["props_used"],
            })

        await _audit_view(conn, "VIEW_CUES", user_id, ev["id"])
        return {
            "slug": ev["slug"], "name": ev["name"],
            "published_version": ev["published_version"],
            "row_index": r0, "col_index": c0, "row_label": rl, "seat_label": sl,
            "student": {"student_code": roster["student_code"], "student_name": roster["student_name"]},
            "watermark": _watermark_payload(ev, rl, sl, roster),
            "sections": sections_out,
        }
