"""
📱 Student Viewer — ดึงโพยที่นั่งของตัวเอง (login บังคับ · ไม่รับ row/col/student_code จาก client)

แทนที่ `public/*` เดิม — ตอนนี้ผูกกับ identity ของ user (pirivoice_user_id หรือ student_code)
⇒ นักเรียนเห็นเฉพาะที่นั่งตัวเองใน event ที่มีชื่ออยู่ใน `seat_rosters` เท่านั้น
"""
import json
from datetime import datetime, timezone

import asyncpg

from core import presence
from core.config import settings
from core.exceptions import ForbiddenError, NotFoundError, ValidationError
from core.grid import StandGeometry, is_blocked, seat_labels, extract_plate
from core.logger import AuditLogger
from core.rbac import has_field_grant, require_event_permission, require_field_grant
from services.attendance_service import record_viewer_activity
from services.checkin import access as checkin_access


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


# ── helpers (ย้ายจาก public_service เดิม) ───────────────────────────
async def _get_public_event(conn: asyncpg.Connection, slug: str, *, for_share: bool = False):
    clause = " FOR SHARE" if for_share else ""
    row = await conn.fetchrow(
        "SELECT * FROM events"
        f" WHERE slug = $1 AND deleted_at IS NULL AND project_mode = 'card_stunt'{clause}", slug,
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


async def _build_seat(conn, ev, stand, g, r0, c0, roster, *, include_unpublished: bool = False) -> dict:
    rl, sl = seat_labels(r0, c0, g, stand["row_label_style"], stand["col_label_style"],
                         stand["row_label_prefix"], stand["col_label_prefix"])
    student = (
        {"student_code": roster["student_code"], "student_name": roster["student_name"]}
        if roster else None
    )

    palettes = await _load_event_palettes(conn, ev["id"])

    status_filter = "" if include_unpublished else " AND status = 'published'"
    stunts = []
    # ⚠️ ต้องกรอง stand_id — งานที่มีหลายแสตน แต่ละแสตนมีฉากของตัวเอง
    for s in await conn.fetch(
        "SELECT id, code, title, notes, side, grid_width, grid_height, grid_data FROM stunts"
        f" WHERE event_id = $1 AND stand_id = $2 AND deleted_at IS NULL{status_filter}"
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
            SELECT DISTINCT ON (e.id) e.id AS event_id, e.slug, e.name, e.event_date,
                   e.public_access_enabled, e.published_version,
                   e.viewer_locked, e.viewer_access_start, e.viewer_access_end,
                   r.id, r.stand_id, r.row_index, r.col_index,
                   r.pirivoice_user_id, r.row_label, r.seat_label
            FROM seat_rosters r
            JOIN events e ON e.id = r.event_id
            WHERE r.deleted_at IS NULL
              AND e.deleted_at IS NULL AND e.status != 'archived'
              AND e.project_mode = 'card_stunt'
              AND {_match_condition()}
            ORDER BY e.id, r.id
            """,
            pvid, sc,
        )
        reserve_rows = await conn.fetch(
            """
            SELECT DISTINCT ON (e.id) e.id AS event_id, e.slug, e.name, e.event_date,
                   e.public_access_enabled, e.published_version,
                   e.viewer_locked, e.viewer_access_start, e.viewer_access_end
            FROM position_assignments pa
            JOIN positions p ON p.id = pa.position_id
                AND p.deleted_at IS NULL AND p.system_key = 'reserve'
            JOIN events e ON e.id = pa.event_id
            WHERE pa.deleted_at IS NULL
              AND e.deleted_at IS NULL AND e.status != 'archived'
              AND e.project_mode = 'card_stunt'
              AND (($1::int IS NOT NULL AND pa.pirivoice_user_id = $1)
                   OR ($2::text IS NOT NULL AND pa.student_code = $2))
            ORDER BY e.id, pa.id
            """,
            pvid, sc,
        )
        roster_event_ids = {int(r["event_id"]) for r in rows}
        # Temporary substitute rights are governed by active check-in coverages.
        reserve_out = []
        for r in reserve_rows:
            if int(r["event_id"]) in roster_event_ids:
                continue
            cov = await checkin_access.substitute_active_coverage(
                conn, int(r["event_id"]), int(user_id), pvid,
            )
            reserve_out.append((r, cov))
        owner_covered = {
            int(r["event_id"]): bool(await checkin_access.owner_active_coverage(conn, int(r["event_id"]), r))
            for r in rows
        }
    now = datetime.now(timezone.utc)

    def _window_open(r) -> bool:
        start, end = r["viewer_access_start"], r["viewer_access_end"]
        return (start is None or now >= start) and (end is None or now <= end)

    def _is_open(r) -> bool:
        return bool(
            r["public_access_enabled"] and r["published_version"] > 0
            and not r["viewer_locked"] and _window_open(r)
        )

    events = [
        {
            "slug": r["slug"],
            "name": r["name"],
            "event_date": r["event_date"].isoformat() if r["event_date"] else None,
            "row_label": r["row_label"],
            "seat_label": r["seat_label"],
            "is_open": _is_open(r),
            "role": "owner",
            # True while another person is temporarily covering this seat:
            # the viewer pauses the owner's paper until the seat is returned.
            "substituted": owner_covered.get(int(r["event_id"]), False),
        }
        for r in rows
    ]
    events.extend(
        {
            "slug": r["slug"],
            "name": r["name"],
            "event_date": r["event_date"].isoformat() if r["event_date"] else None,
            "row_label": "",
            "seat_label": cov["label"] if cov else "",
            "is_open": _is_open(r),
            "role": "reserve",
            "reserve_status": "assigned" if cov else "waiting",
        }
        for r, cov in reserve_out
    )
    events.sort(key=lambda e: (e["event_date"] or "", e["slug"]))
    return events


async def _record_viewer_http(
    conn: asyncpg.Connection, event_id: int, user_id: int, roster: asyncpg.Record,
) -> None:
    ident = presence.identity_key(roster["pirivoice_user_id"], roster["student_code"])
    if not ident:
        return
    await record_viewer_activity(conn, event_id, ident, user_id, datetime.now(timezone.utc))
    if settings.PRESENCE_ENABLED:
        try:
            await presence.touch_http(event_id, ident)
        except Exception:  # noqa: BLE001 — evidence เป็นของเสริม
            pass


async def _resolve_viewer_access(conn, ev, user_id: int, pvid, sc) -> dict:
    """Who may view which seat right now.

    * permanent roster owner — unless a temporary substitute currently covers
      that exact seat in an open check-in round;
    * assigned substitute (waiting/confirmed coverage in an open round) — sees
      the covered seat's paper as themselves;
    * reserve without an active assignment — 403 RESERVE_WAITING;
    * former substitute whose round ended / assignment ended — 403
      SUBSTITUTION_ENDED;
    * everyone else — 403 NOT_IN_ROSTER.
    """
    roster = await conn.fetchrow(
        f"SELECT r.id, r.stand_id, r.row_index, r.col_index, r.student_code, r.student_name,"
        f" r.pirivoice_user_id"
        f" FROM seat_rosters r"
        f" WHERE r.event_id = $3 AND r.deleted_at IS NULL AND {_match_condition()}"
        f" ORDER BY r.id LIMIT 1",
        pvid, sc, ev["id"],
    )
    if roster:
        cov = await checkin_access.owner_active_coverage(conn, int(ev["id"]), roster)
        if cov:
            raise ForbiddenError("SEAT_SUBSTITUTED")
        return {
            "roster": roster, "stand_id": roster["stand_id"],
            "row_index": roster["row_index"], "col_index": roster["col_index"],
            "substitution": None,
        }
    cov = await checkin_access.substitute_active_coverage(
        conn, int(ev["id"]), int(user_id), pvid,
    )
    if cov:
        user_row = await conn.fetchrow(
            "SELECT pirivoice_user_id, student_code, display_name FROM users WHERE id = $1",
            int(user_id),
        )
        sub_roster = {
            "pirivoice_user_id": pvid if pvid is not None else (
                user_row["pirivoice_user_id"] if user_row else None
            ),
            "student_code": sc or (user_row["student_code"] if user_row else None),
            "student_name": (user_row["display_name"] if user_row else None) or "ผู้แทนชั่วคราว",
        }
        return {
            "roster": sub_roster, "stand_id": cov["stand_id"],
            "row_index": cov["row_index"], "col_index": cov["col_index"],
            "substitution": cov,
        }
    if await checkin_access.is_event_reserve(conn, int(ev["id"]), pvid, sc):
        # Still a reserve of this event: after a coverage ends (cancel, return,
        # closed round) they go back to the waiting room for the next assignment.
        raise ForbiddenError("RESERVE_WAITING")
    if await checkin_access.substitute_ever_had_coverage(conn, int(ev["id"]), int(user_id), pvid):
        raise ForbiddenError("SUBSTITUTION_ENDED")
    raise ForbiddenError("NOT_IN_ROSTER")


async def my_seat(pool: asyncpg.Pool, user_id: int, slug: str):
    """โพยที่นั่งของ user ใน event นี้ — คืน (seat, published_version).

    ผู้แทนชั่วคราวที่ได้รับมอบหมายในรอบที่เปิดอยู่เห็นโพยของที่นั่งที่ถูกแทน
    ในนามของตัวเอง; เจ้าของที่นั่งถูกพักสิทธิ์เฉพาะตำแหน่งนั้นระหว่างถูกแทน
    """
    async with pool.acquire() as conn:
        pvid, sc = await _user_identity(conn, user_id)
        ev = await _get_public_event(conn, slug)
        await assert_viewer_window(conn, ev, user_id)
        access = await _resolve_viewer_access(conn, ev, user_id, pvid, sc)
        roster = access["roster"]
        stand = await conn.fetchrow(
            "SELECT * FROM stands WHERE id = $1 AND event_id = $2 AND deleted_at IS NULL",
            access["stand_id"], ev["id"],
        )
        if not stand:
            raise NotFoundError("ไม่พบ stand ของที่นั่งนี้")
        g = StandGeometry(rows=stand["rows"], cols=stand["cols"], sub_rows=stand["sub_rows"],
                          sub_cols=stand["sub_cols"], row_direction=stand["row_direction"],
                          col_direction=stand["col_direction"])
        r0, c0 = access["row_index"], access["col_index"]
        if is_blocked(r0, c0, _jsonb(stand["blocked_seats"])):
            raise NotFoundError("ที่นั่งนี้เป็นช่องปิด")
        seat = await _build_seat(conn, ev, stand, g, r0, c0, roster)
        seat["watermark"] = _watermark_payload(ev, seat["row_label"], seat["seat_label"], roster)
        cov = access["substitution"]
        if cov is not None:
            seat["substitution"] = {
                "active": True,
                "status": cov["status"],
                "coverage_id": str(cov["coverage_id"]),
                "round_id": int(cov["round_id"]),
                "period_key": cov["period_key"],
                "label": cov["label"],
            }
            await _audit_view(conn, "VIEW_SEAT_SUBSTITUTE", user_id, ev["id"], cov["label"])
        else:
            await _audit_view(conn, "VIEW_SEAT", user_id, ev["id"])
        await _record_viewer_http(conn, ev["id"], user_id, roster)
        return seat, ev["published_version"]


async def version(pool: asyncpg.Pool, user_id: int, slug: str) -> dict:
    """published_version ของ event — ตรวจสิทธิ์ผู้ชมก่อน (เล็ก < 100 bytes)."""
    async with pool.acquire() as conn:
        pvid, sc = await _user_identity(conn, user_id)
        ev = await _get_public_event(conn, slug)
        await assert_viewer_window(conn, ev, user_id, audit=False)
        access = await _resolve_viewer_access(conn, ev, user_id, pvid, sc)
        await _record_viewer_http(conn, ev["id"], user_id, access["roster"])
        return {
            "published_version": ev["published_version"],
            "updated_at": ev["updated_at"].isoformat(),
        }


async def event_id_for_member(pool: asyncpg.Pool, user_id: int, slug: str) -> int:
    """event_id ถ้า user อยู่ใน roster ของงาน — ใช้เป็น gate ของ SSE live."""
    ctx = await live_presence_context(pool, user_id, slug)
    return int(ctx["event_id"])


async def live_presence_context(pool: asyncpg.Pool, user_id: int, slug: str) -> dict:
    """ข้อมูลระบุตัวตนสำหรับ SSE presence — event + identity + seat ปัจจุบัน.

    ใช้ gate เดียวกับ SSE เดิม (public/window/roster) แต่คืนแถว roster ด้วย
    เพื่อให้ session ผูกกับ identity (ไม่ผูกกับที่นั่ง — ย้ายที่นั่งแล้วตามได้)
    """
    async with pool.acquire() as conn:
        pvid, sc = await _user_identity(conn, user_id)
        ev = await _get_public_event(conn, slug)
        await assert_viewer_window(conn, ev, user_id)
        access = await _resolve_viewer_access(conn, ev, user_id, pvid, sc)
        roster = access["roster"]
        ident = presence.identity_key(roster["pirivoice_user_id"], roster["student_code"])
        if not ident:
            raise ForbiddenError("NOT_IN_ROSTER")
        from services.field_assignments_service import subject_key as _subject_key
        if access["substitution"] is not None:
            # Position notifications (field owned stream) stay keyed to the
            # covered seat's roster so the substitute receives them; presence
            # identity above remains the substitute's own.
            owner_roster = await checkin_access.owner_roster_for_coverage(
                conn, int(ev["id"]), access["substitution"],
            )
            if owner_roster is None:
                raise ForbiddenError("NOT_IN_ROSTER")
            subject = _subject_key(
                owner_roster["pirivoice_user_id"], owner_roster["student_code"],
                owner_roster["id"],
            )
        else:
            subject = _subject_key(
                roster["pirivoice_user_id"], roster["student_code"], roster["id"],
            )
        return {
            "event_id": int(ev["id"]),
            "slug": ev["slug"],
            "user_id": int(user_id),
            "identity": ident,
            "subject_key": subject,
            "stand_id": access["stand_id"],
            "row_index": access["row_index"],
            "col_index": access["col_index"],
            "substitution": access["substitution"] is not None,
        }


async def admin_seat_view(
    pool: asyncpg.Pool,
    actor_id: int,
    event_id: int,
    stand_id: int,
    row_index: int,
    col_index: int,
    *,
    include_unpublished: bool = False,
) -> dict:
    """ดูโพยของที่นั่งใดก็ได้ในแสตนสำหรับ admin/designer/staff (สิทธิ์ VIEW_STUNTS).

    ไม่บังคับ public_access_enabled หรือ viewer_locked และไม่ต้องมีชื่อนักเรียนใน seat_rosters
    """
    async with pool.acquire() as conn, conn.transaction(isolation="repeatable_read", readonly=True):
        await require_event_permission(conn, actor_id, event_id, "VIEW_STUNTS")
        ev = await conn.fetchrow(
            "SELECT * FROM events WHERE id = $1 AND deleted_at IS NULL AND project_mode = 'card_stunt'",
            event_id,
        )
        if not ev:
            raise NotFoundError("ไม่พบ event")
        show_roster = True
        if ev["field_state"] != "legacy":
            target = (stand_id, row_index, col_index)
            await require_field_grant(conn, actor_id, event_id, "seat.read", seat=target)
            if include_unpublished:
                await require_field_grant(conn, actor_id, event_id, "draft.read", seat=target)
            show_roster = await has_field_grant(conn, actor_id, event_id, "roster.read", seat=target)
            if show_roster:
                await require_event_permission(conn, actor_id, event_id, "VIEW_ROSTERS")
        stand = await conn.fetchrow(
            "SELECT * FROM stands WHERE id = $1 AND event_id = $2 AND deleted_at IS NULL",
            stand_id, event_id,
        )
        if not stand:
            raise NotFoundError("ไม่พบ stand")
        g = StandGeometry(
            rows=stand["rows"], cols=stand["cols"],
            sub_rows=stand["sub_rows"], sub_cols=stand["sub_cols"],
            row_direction=stand["row_direction"], col_direction=stand["col_direction"],
        )
        if not (0 <= row_index < g.rows and 0 <= col_index < g.cols):
            raise ValidationError("พิกัดที่นั่งอยู่นอกแสตน")

        roster = await conn.fetchrow(
            "SELECT student_code, student_name FROM seat_rosters"
            " WHERE event_id = $1 AND stand_id = $2 AND row_index = $3 AND col_index = $4"
            " AND deleted_at IS NULL ORDER BY id LIMIT 1",
            event_id, stand_id, row_index, col_index,
        ) if show_roster else None
        if is_blocked(row_index, col_index, _jsonb(stand["blocked_seats"])):
            rl, sl = seat_labels(
                row_index, col_index, g,
                stand["row_label_style"], stand["col_label_style"],
                stand["row_label_prefix"], stand["col_label_prefix"],
            )
            return {
                "slug": ev["slug"],
                "name": ev["name"],
                "event_date": ev["event_date"].isoformat() if ev["event_date"] else None,
                "published_version": ev["published_version"],
                "stand_id": stand["id"],
                "row_index": row_index,
                "col_index": col_index,
                "row_label": rl,
                "seat_label": sl,
                "student": (
                    {"student_code": roster["student_code"], "student_name": roster["student_name"]}
                    if roster else None
                ),
                "palettes": [],
                "stunts": [],
                "is_blocked": True,
            }

        seat = await _build_seat(
            conn, ev, stand, g, row_index, col_index, roster,
            include_unpublished=include_unpublished,
        )
        seat["is_blocked"] = False
        return seat


