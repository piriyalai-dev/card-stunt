"""🏷️ ป้ายชื่อ PDF (A4 แนวนอน) — ดึงข้อมูลจริงจาก PIRIvoice + ที่นั่ง/ตำแหน่ง

- synchronous (ไม่ผ่าน ARQ) เพราะ worker เข้าไม่ถึง PIRIvoice
- 1 ป้าย = 1 หน้า · ข้อความใหญ่ = เลขที่นั่ง / 'สำรอง' / ชื่อฝ่าย (ดู `kind`)
- เรนเดอร์ HTML → PDF ผ่าน Gotenberg ใน `services.badge_render`
- กรองได้ทั้งระดับชั้น / ห้อง / ตำแหน่ง (ขึ้นแสตน, สำรอง, ฝ่ายอื่น)
"""
from datetime import datetime
from zoneinfo import ZoneInfo

import asyncpg

from core.config import settings
from core.exceptions import NotFoundError, ServiceUnavailableError, ValidationError
from core.grid import StandGeometry, seat_labels
from core.logger import AuditLogger
from core.natural_sort import natural_key
from core.rbac import is_pilot_event, require_event_permission, require_field_grant
from services import badge_render, export_builders, pirivoice_client, sso_service
from services.export_sheet import PdfRenderError

THAI_TZ = ZoneInfo("Asia/Bangkok")


def format_seat_label(stand: dict, geometry: StandGeometry,
                      row_index: int, col_index: int) -> str:
    """ป้ายที่นั่งเต็มรูปแบบ = row label + col label (เช่น A1, B13) ตาม config ของ stand."""
    row_label, col_label = seat_labels(
        row_index,
        col_index,
        geometry,
        stand["row_label_style"],
        stand["col_label_style"],
        stand["row_label_prefix"],
        stand["col_label_prefix"],
    )
    return f"{row_label}{col_label}"


def _student_name(student: dict) -> str:
    parts = [
        student.get("prefix"),
        student.get("first_name"),
        student.get("last_name"),
    ]
    name = " ".join(str(part).strip() for part in parts if part and str(part).strip())
    return name or str(student.get("full_name") or "").strip()


def _badge_sort_key(badge: dict):
    no = badge.get("student_no")
    has_no = isinstance(no, int)
    return (
        natural_key(str(badge.get("room_code") or "")),
        0 if has_no else 1,
        no if has_no else 0,
    )


def matches_position_filter(
    seat: str | None,
    assigned: set[int],
    selected_ids: set[int],
    seated_id: int | None,
) -> bool:
    """ตำแหน่งว่าง = ทุกคน · ไม่ว่าง = ต้องมีที่นั่งหรือตำแหน่งที่เลือกอย่างน้อยหนึ่ง."""
    if not selected_ids:
        return True
    if seated_id is not None and seated_id in selected_ids and seat:
        return True
    return bool(selected_ids & assigned)


def resolve_big_label(
    seat: str | None,
    assigned: set[int],
    selected_ids: set[int],
    seated_id: int | None,
    reserve_id: int | None,
    reserve_name: str,
    positions_by_id: dict[int, dict],
) -> tuple[str, str]:
    """ข้อความใหญ่ + ชนิด: เลขที่นั่ง > 'สำรอง' > ชื่อฝ่ายที่เลือก > '—'.

    ชนิด (`kind`) ใช้เลือกหน้าตาใน `badge_render` — seat = pixel glyph,
    reserve = bitmap 'สำรอง', position = ชื่อฝ่าย, none = '—'
    """
    if selected_ids and seated_id is not None and seated_id in selected_ids and seat:
        return seat, "seat"
    if selected_ids and reserve_id is not None and reserve_id in selected_ids and reserve_id in assigned:
        return reserve_name, "reserve"
    if selected_ids:
        custom = [
            positions_by_id[pid]
            for pid in assigned
            if pid in selected_ids and pid not in (seated_id, reserve_id)
        ]
        custom.sort(key=lambda row: (row["sort_order"], row["id"]))
        if custom:
            return str(custom[0]["name"]), "position"
    if seat:
        return seat, "seat"
    if reserve_id in assigned:
        return reserve_name, "reserve"
    return "—", "none"


async def build_badges_pdf(
    pool: asyncpg.Pool,
    actor_id: int,
    event_id: int,
    level: str,
    room_codes: list[str] | None = None,
    position_ids: list[int] | None = None,
) -> tuple[bytes, str, str]:
    level = (level or "").strip()
    if not level:
        raise ValidationError("กรุณาระบุระดับชั้น")

    room_codes = [str(code).strip() for code in (room_codes or []) if str(code).strip()]
    position_ids = [int(pid) for pid in (position_ids or [])]
    selected_ids = set(position_ids)

    async with pool.acquire() as conn, conn.transaction(isolation="repeatable_read", readonly=True):
        await require_event_permission(conn, actor_id, event_id, "EXPORT")
        if await is_pilot_event(conn, event_id):
            await require_event_permission(conn, actor_id, event_id, "VIEW_ROSTERS")
            await require_field_grant(conn, actor_id, event_id, "roster.read")

        event = await conn.fetchrow(
            "SELECT id, slug, name, event_date FROM events"
            " WHERE id = $1 AND deleted_at IS NULL",
            event_id,
        )
        if not event:
            raise NotFoundError("ไม่พบ event")

        stand_rows = await conn.fetch(
            "SELECT id, rows, cols, sub_rows, sub_cols, row_direction, col_direction,"
            " row_label_style, col_label_style, row_label_prefix, col_label_prefix"
            " FROM stands WHERE event_id = $1 AND deleted_at IS NULL",
            event_id,
        )
        seat_rows = await conn.fetch(
            "SELECT stand_id, row_index, col_index, pirivoice_user_id, student_code,"
            " student_name, classroom"
            " FROM seat_rosters WHERE event_id = $1 AND deleted_at IS NULL",
            event_id,
        )
        assignment_rows = await conn.fetch(
            "SELECT pa.pirivoice_user_id, pa.position_id"
            " FROM position_assignments pa"
            " JOIN positions p ON p.id = pa.position_id AND p.deleted_at IS NULL"
            " WHERE pa.event_id = $1 AND pa.deleted_at IS NULL",
            event_id,
        )
        position_rows = await conn.fetch(
            "SELECT id, name, system_key, sort_order"
            " FROM positions WHERE deleted_at IS NULL"
        )

    positions_by_id = {int(row["id"]): row for row in position_rows}
    if selected_ids:
        missing = selected_ids - set(positions_by_id)
        if missing:
            raise ValidationError("ไม่พบตำแหน่งที่เลือก")

    seated_id = next(
        (int(row["id"]) for row in position_rows if row["system_key"] == "seated"),
        None,
    )
    reserve_row = next(
        (row for row in position_rows if row["system_key"] == "reserve"),
        None,
    )
    reserve_id = int(reserve_row["id"]) if reserve_row else None
    reserve_name = str(reserve_row["name"]) if reserve_row else "สำรอง"

    # ── seat label ที่คำนวณจาก config จริงของ stand ─────────────────
    stands_by_id = {int(row["id"]): row for row in stand_rows}
    geometries: dict[int, StandGeometry] = {}
    for stand in stand_rows:
        geometries[int(stand["id"])] = StandGeometry(
            rows=int(stand["rows"]),
            cols=int(stand["cols"]),
            sub_rows=int(stand["sub_rows"]),
            sub_cols=int(stand["sub_cols"]),
            row_direction=stand["row_direction"],
            col_direction=stand["col_direction"],
        )

    seat_by_user: dict[int, str] = {}
    seat_by_code: dict[str, str] = {}
    roster_name_by_user: dict[int, str] = {}
    roster_name_by_code: dict[str, str] = {}
    roster_room_by_user: dict[int, str] = {}
    roster_room_by_code: dict[str, str] = {}

    for row in seat_rows:
        stand = stands_by_id.get(int(row["stand_id"]))
        if not stand:
            continue
        seat_label = format_seat_label(
            stand,
            geometries[int(stand["id"])],
            int(row["row_index"]),
            int(row["col_index"]),
        )
        uid = row["pirivoice_user_id"]
        code = sso_service.normalize_student_code(row["student_code"])
        if uid is not None:
            seat_by_user[int(uid)] = seat_label
            roster_name_by_user[int(uid)] = row["student_name"]
            if row["classroom"]:
                roster_room_by_user[int(uid)] = row["classroom"]
        if code:
            seat_by_code[code] = seat_label
            roster_name_by_code[code] = row["student_name"]
            if row["classroom"]:
                roster_room_by_code[code] = row["classroom"]

    assignments_by_user: dict[int, set[int]] = {}
    for row in assignment_rows:
        if row["pirivoice_user_id"] is None:
            continue
        assignments_by_user.setdefault(int(row["pirivoice_user_id"]), set()).add(
            int(row["position_id"])
        )

    grade = await pirivoice_client.client.get_grade(level)
    wanted_rooms = set(room_codes)

    badges: list[dict] = []
    for room in grade.get("rooms", []):
        room_code = str(room.get("room_code") or "")
        if wanted_rooms and room_code not in wanted_rooms:
            continue

        for student in room.get("students", []):
            uid = student.get("pirivoice_user_id")
            code = sso_service.normalize_student_code(student.get("student_id"))

            seat = None
            if uid is not None:
                seat = seat_by_user.get(int(uid))
            if seat is None and code:
                seat = seat_by_code.get(code)

            assigned = (
                assignments_by_user.get(int(uid), set())
                if uid is not None
                else set()
            )

            if not matches_position_filter(
                seat, assigned, selected_ids, seated_id,
            ):
                continue

            big_label, big_label_kind = resolve_big_label(
                seat, assigned, selected_ids, seated_id,
                reserve_id, reserve_name, positions_by_id,
            )

            name = _student_name(student)
            if not name:
                name = (
                    roster_name_by_user.get(int(uid), "")
                    if uid is not None
                    else ""
                ) or (roster_name_by_code.get(code, "") if code else "")
            resolved_room = (
                student.get("room_code")
                or room_code
                or (roster_room_by_user.get(int(uid), "") if uid is not None else "")
                or (roster_room_by_code.get(code, "") if code else "")
            )

            badges.append({
                "big_label": big_label,
                "kind": big_label_kind,
                "name": name or "—",
                "room_code": resolved_room,
                "level": student.get("level") or level,
                "student_no": student.get("student_no"),
            })

    if not badges:
        raise ValidationError("ไม่พบนักเรียนตามเงื่อนไขที่เลือก")

    if len(badges) > settings.EXPORT_MAX_SEATS_PDF:
        raise ValidationError(
            f"จำนวนป้าย {len(badges)} เกินขีดจำกัด"
            f" ({settings.EXPORT_MAX_SEATS_PDF}) — กรุณากรองห้อง/ตำแหน่งเพิ่ม"
        )

    badges.sort(key=_badge_sort_key)

    try:
        content = await badge_render.build_badge_pdf(dict(event), badges)
    except PdfRenderError as exc:
        raise ServiceUnavailableError(
            "สร้าง PDF ป้ายชื่อไม่สำเร็จ — ตัวเรนเดอร์ PDF ไม่พร้อมใช้งาน กรุณาลองใหม่",
        ) from exc

    now = datetime.now(THAI_TZ)
    date_str = now.strftime("%Y%m%d")
    slug = export_builders._safe_filename(
        str(event["slug"] or f"event{event_id}")
    )
    level_part = export_builders._safe_filename(level)
    filename = f"badges-{slug}-{level_part}-{date_str}.pdf"
    ascii_name = f"badges-{slug}-{date_str}.pdf"

    async with pool.acquire() as conn:
        await AuditLogger("badges").log(
            conn, "EXPORT_BADGES", str(actor_id), "web",
            user_id=actor_id, entity_type="event", entity_id=str(event_id),
            new_values={
                "level": level,
                "room_codes": room_codes,
                "position_ids": position_ids,
                "count": len(badges),
            },
        )

    return content, filename, ascii_name
