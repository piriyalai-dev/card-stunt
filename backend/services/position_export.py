"""📗 Excel export ตำแหน่ง/ฝ่าย — pure builder (openpyxl)

โครงไฟล์ยึดฟอร์ม Classroom Management (`backend/services/student/export.py`):
- ชีตแรก `สรุป` (ภาพรวม + สรุปตามห้อง + จำนวนต่อตำแหน่ง)
- ชีตต่อห้อง ตามคอลัมน์ที่ผู้ใช้เลือก (จากหน้า Export)
- คอลัมน์ `เลขที่นั่ง` แสดง seat_label จริง และอยู่หลังคอลัมน์ `ตำแหน่ง/ฝ่าย`
- คอลัมน์ `ตำแหน่ง/ฝ่าย` เป็นข้อความรวม (ไม่ใช่คอลัมน์ ✓ ต่อตำแหน่ง)
  · คนที่ขึ้นนั่งแล้ว = `พิกเซล แปรอักษร` + ตำแหน่งอื่น (ถ้ามี) คั่นด้วย comma

builder เป็น pure function: รับข้อมูลธรรมดา คืน bytes (เทสต์ได้โดยไม่ต้องมี DB/HTTP)
"""
from __future__ import annotations

import io
from datetime import datetime
from typing import Iterable
from zoneinfo import ZoneInfo

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from core.exceptions import ValidationError
from core.natural_sort import natural_key

THAI_TZ = ZoneInfo("Asia/Bangkok")
SEATED_KEY = "seated"
SEATED_LABEL = "พิกเซล แปรอักษร"
EMPTY_POSITION = "—"

# static fields (field id → label/width/align)
STATIC_EXPORT_FIELDS: dict[str, dict] = {
    "student_no": {"label": "เลขที่", "width": 8, "center": True},
    "student_id": {"label": "รหัสนักเรียน", "width": 14, "center": True},
    "full_name": {"label": "ชื่อ-นามสกุล", "width": 28},
    "nickname": {"label": "ชื่อเล่น", "width": 14},
    "room_code": {"label": "ห้อง", "width": 12, "center": True},
    "level": {"label": "ระดับชั้น", "width": 12, "center": True},
    "positions_summary": {"label": "ตำแหน่ง/ฝ่าย", "width": 36, "wrap": True},
    "shirt_size": {"label": "ไซส์เสื้อ", "width": 14, "center": True},
    "seat_label": {"label": "เลขที่นั่ง", "width": 14, "center": True},
}

# ── styling (mirror classroom-management export) ────────────────────
HEADER_FILL = PatternFill("solid", fgColor="B91C1C")   # brand red
SECTION_FILL = PatternFill("solid", fgColor="FEF2F2")  # red-50
STRIPE_FILL = PatternFill("solid", fgColor="F8FAFC")
TOTAL_FILL = PatternFill("solid", fgColor="E5E7EB")
WHITE_BOLD = Font(bold=True, color="FFFFFF")
TITLE_FONT = Font(bold=True, size=16, color="0F172A")
MUTED_FONT = Font(color="64748B", size=10)
BOLD = Font(bold=True)
SECTION_FONT = Font(bold=True, size=12, color="B91C1C")

_GRID_SIDE = Side(style="thin", color="E2E8F0")
CELL_BORDER = Border(left=_GRID_SIDE, right=_GRID_SIDE, top=_GRID_SIDE, bottom=_GRID_SIDE)

_INVALID_SHEET_CHARS = set("[]:*?/\\")


# ── field resolution ────────────────────────────────────────────────

def resolve_fields(fields: Iterable[str]) -> list[dict]:
    """validate + แปลง field ids → descriptors (label/width/align)"""
    out: list[dict] = []
    seen: set[str] = set()

    for raw in fields:
        field = str(raw).strip()
        if not field or field in seen:
            continue
        seen.add(field)

        spec = STATIC_EXPORT_FIELDS.get(field)
        if spec is None:
            raise ValidationError(f"ไม่รู้จักคอลัมน์: {field}")

        out.append({
            "key": field,
            "label": spec["label"],
            "width": spec.get("width", 16),
            "center": bool(spec.get("center")),
            "wrap": bool(spec.get("wrap")),
        })

    if not out:
        raise ValidationError("กรุณาเลือกอย่างน้อย 1 คอลัมน์")
    return out


# ── helpers ─────────────────────────────────────────────────────────

def _safe(value):
    """กัน formula injection — openpyxl ถือ string ที่เริ่มด้วย = + - @ เป็น formula"""
    if isinstance(value, str) and value[:1] in ("=", "+", "-", "@"):
        return " " + value
    return value


def _sheet_title(room_code: str, used: set[str]) -> str:
    title = "".join("-" if ch in _INVALID_SHEET_CHARS else ch for ch in room_code).strip()
    title = title[:31] or "ห้อง"
    if title in used:
        suffix = 2
        base = title[:28]
        while f"{base} ({suffix})" in used:
            suffix += 1
        title = f"{base} ({suffix})"
    used.add(title)
    return title


def _fmt_ts(ts: datetime | None = None) -> str:
    ts = ts or datetime.now(THAI_TZ)
    return ts.astimezone(THAI_TZ).strftime("%d/%m/%Y %H:%M")


def _student_seat(student: dict, seated_by_user: dict, seated_by_code: dict) -> str | None:
    uid = student.get("pirivoice_user_id")
    if uid is not None:
        seat = seated_by_user.get(int(uid))
        if seat:
            return seat
    code = (student.get("student_id") or "").strip()
    if code:
        return seated_by_code.get(code)
    return None


def _student_positions(student: dict, assignments_by_user: dict) -> set[int]:
    uid = student.get("pirivoice_user_id")
    if uid is None:
        return set()
    return assignments_by_user.get(int(uid), set())


def _student_size_id(
    student: dict, sizes_by_user: dict, sizes_by_code: dict,
) -> int | None:
    """ไซส์ของนักเรียน — ใช้ user id ก่อน fallback student_code."""
    uid = student.get("pirivoice_user_id")
    if uid is not None:
        size_id = sizes_by_user.get(int(uid))
        if size_id is not None:
            return int(size_id)
    code = str(student.get("student_id") or "").strip()
    if code:
        size_id = sizes_by_code.get(code)
        if size_id is not None:
            return int(size_id)
    return None


def _size_label(size_id: int | None, sizes_by_id: dict) -> str:
    if size_id is None:
        return ""
    row = sizes_by_id.get(int(size_id))
    if not row:
        return ""
    label = str(row.get("label") or "")
    value = str(row.get("size_value") or "").strip()
    return f"{label} ({value})" if value else label


def _position_summary(
    seat: str | None,
    pos_ids: set[int],
    positions_in_order: list[tuple[int, str]],
) -> str:
    """รวมตำแหน่งเป็นข้อความเดียว — ขึ้นนั่ง = 'พิกเซล แปรอักษร' นำหน้าตำแหน่งอื่น"""
    labels = [SEATED_LABEL] if seat else []
    labels.extend(name for pid, name in positions_in_order if pid in pos_ids)
    return ", ".join(dict.fromkeys(labels)) or EMPTY_POSITION


def _field_value(
    field: dict,
    student: dict,
    seat: str | None,
    summary: str,
    size_label: str = "",
) -> object:
    key = field["key"]
    if key == "student_no":
        return student.get("student_no") or ""
    if key == "student_id":
        return student.get("student_id") or ""
    if key == "full_name":
        return student.get("full_name") or ""
    if key == "nickname":
        return student.get("nickname") or ""
    if key == "room_code":
        return student.get("room_code") or ""
    if key == "level":
        return student.get("level") or ""
    if key == "positions_summary":
        return summary
    if key == "shirt_size":
        return size_label
    if key == "seat_label":
        return seat or ""
    return ""


# ── summary-sheet helpers ───────────────────────────────────────────

def _section(ws, row: int, label: str, last_col: int) -> None:
    ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=last_col)
    cell = ws.cell(row=row, column=1, value=label)
    cell.font = SECTION_FONT
    cell.alignment = Alignment(vertical="center")
    for col in range(1, last_col + 1):
        ws.cell(row=row, column=col).fill = SECTION_FILL
    ws.row_dimensions[row].height = 22


def _table_header(ws, row: int, labels: list[str]) -> None:
    for col, label in enumerate(labels, start=1):
        cell = ws.cell(row=row, column=col, value=label)
        cell.fill = HEADER_FILL
        cell.font = WHITE_BOLD
        cell.border = CELL_BORDER
        cell.alignment = Alignment(horizontal="center", vertical="center")


def _kv(ws, row: int, label: str, value, *, highlight: bool = False) -> None:
    label_cell = ws.cell(row=row, column=1, value=_safe(label))
    label_cell.font = BOLD
    value_cell = ws.cell(row=row, column=2, value=_safe(value))
    value_cell.alignment = Alignment(horizontal="center")
    if highlight:
        value_cell.fill = TOTAL_FILL
        value_cell.font = Font(bold=True, size=12)


def _size_summary_table(
    ws,
    row: int,
    sizes: list[dict],
    counts: dict[int, int],
    unspecified: int,
    total: int,
) -> int:
    """ตารางสรุปไซส์ (ไซส์ | ขนาด | จำนวน) + ไม่ระบุ + รวม — คืนแถวถัดไป"""
    _table_header(ws, row, ["ไซส์", "ขนาด", "จำนวน (คน)"])
    row += 1

    for idx, size in enumerate(sizes):
        sid = int(size["id"])
        values = [
            size.get("label") or "",
            size.get("size_value") or "—",
            counts.get(sid, 0),
        ]
        for col, value in enumerate(values, start=1):
            cell = ws.cell(row=row, column=col, value=_safe(value))
            cell.border = CELL_BORDER
            cell.alignment = Alignment(
                horizontal="left" if col == 1 else "center",
            )
            if idx % 2 == 1:
                cell.fill = STRIPE_FILL
        row += 1

    for col, value in enumerate(["ไม่ระบุ", "—", unspecified], start=1):
        cell = ws.cell(row=row, column=col, value=_safe(value))
        cell.border = CELL_BORDER
        cell.alignment = Alignment(horizontal="left" if col == 1 else "center")
    row += 1

    for col, value in enumerate(["รวม", "", total], start=1):
        cell = ws.cell(row=row, column=col, value=_safe(value))
        cell.fill = TOTAL_FILL
        cell.font = BOLD
        cell.border = CELL_BORDER
        cell.alignment = Alignment(horizontal="left" if col == 1 else "center")
    return row + 1


# ── workbook builder ────────────────────────────────────────────────

def build_positions_xlsx(
    *,
    event: dict,
    level: str,
    grade: dict,
    positions: list[dict],
    assignments_by_user: dict[int, set[int]],
    seated_by_user: dict[int, str],
    seated_by_code: dict[str, str],
    fields: list[dict],
    shirt_sizes: list[dict] | None = None,
    sizes_by_user: dict[int, int] | None = None,
    sizes_by_code: dict[str, int] | None = None,
    generated_at: datetime | None = None,
) -> bytes:
    """สร้าง workbook: สรุป + 1 ชีตต่อห้อง (คอลัมน์ตาม fields)"""
    generated_at = generated_at or datetime.now(THAI_TZ)
    shirt_sizes = shirt_sizes or []
    sizes_by_id = {int(size["id"]): size for size in shirt_sizes}
    sizes_by_user = sizes_by_user or {}
    sizes_by_code = sizes_by_code or {}
    rooms = sorted(
        grade.get("rooms", []),
        key=lambda r: natural_key(str(r.get("room_code") or "")),
    )
    non_seated = [p for p in positions if p.get("system_key") != SEATED_KEY]
    positions_in_order = [(int(p["id"]), p["name"]) for p in non_seated]
    known_ids = {pid for pid, _ in positions_in_order}

    # นับสรุปจากนักเรียนทุกห้อง
    total = 0
    seated_count = 0
    vacant_total = 0
    pos_counts: dict[int, int] = {pid: 0 for pid, _ in positions_in_order}
    room_stats: list[dict] = []
    total_size_counts: dict[int, int] = {
        int(size["id"]): 0 for size in shirt_sizes
    }
    total_unspecified = 0

    for room in rooms:
        r_total = r_seated = r_vacant = 0
        r_size_counts: dict[int, int] = {
            int(size["id"]): 0 for size in shirt_sizes
        }
        r_unspecified = 0
        for student in room.get("students", []):
            total += 1
            r_total += 1
            seat = _student_seat(student, seated_by_user, seated_by_code)
            if seat:
                seated_count += 1
                r_seated += 1
            assigned = _student_positions(student, assignments_by_user) & known_ids
            for pid in assigned:
                pos_counts[pid] += 1
            if not seat and not assigned:
                vacant_total += 1
                r_vacant += 1

            if shirt_sizes:
                sid = _student_size_id(student, sizes_by_user, sizes_by_code)
                if sid is not None and sid in r_size_counts:
                    r_size_counts[sid] += 1
                    total_size_counts[sid] += 1
                else:
                    r_unspecified += 1
                    total_unspecified += 1

        room_stats.append({
            "room_code": room.get("room_code") or "ห้อง",
            "total": r_total,
            "seated": r_seated,
            "vacant": r_vacant,
            "sizes": r_size_counts,
            "unspecified": r_unspecified,
        })

    wb = Workbook()

    # ── summary sheet ──
    ws = wb.active
    ws.title = "สรุป"
    ws.sheet_view.showGridLines = False
    ws.column_dimensions["A"].width = 30
    ws.column_dimensions["B"].width = 18
    ws.column_dimensions["C"].width = 14
    ws.column_dimensions["D"].width = 20
    last_col = 4

    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=last_col)
    title = ws.cell(row=1, column=1, value=f"สรุปตำแหน่ง/ฝ่าย — {level}")
    title.font = TITLE_FONT
    ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=last_col)
    meta = ws.cell(
        row=2,
        column=1,
        value=_safe(
            f"งาน: {event.get('name') or '—'} · สร้างเมื่อ {_fmt_ts(generated_at)} น. (เวลาไทย)"
        ),
    )
    meta.font = MUTED_FONT

    row = 4
    _section(ws, row, "ภาพรวม", last_col)
    row += 1
    _kv(ws, row, "ระดับชั้น", level)
    row += 1
    _kv(ws, row, "จำนวนห้อง", len(rooms))
    row += 1
    _kv(ws, row, "นักเรียนทั้งหมด", total)
    row += 1
    _kv(ws, row, "ขึ้นนั่งแล้ว", seated_count)
    row += 1
    _kv(ws, row, "ยังไม่ขึ้นนั่ง", total - seated_count)
    row += 1
    _kv(ws, row, "ลงตำแหน่งแล้ว", total - vacant_total)
    row += 1
    _kv(ws, row, "ตำแหน่งว่าง", vacant_total, highlight=True)

    row += 2
    _section(ws, row, "สรุปตามห้อง", last_col)
    row += 1
    _table_header(ws, row, ["ห้อง", "นักเรียน", "ขึ้นนั่ง", "ตำแหน่งว่าง"])
    row += 1

    if not room_stats:
        ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=last_col)
        empty = ws.cell(row=row, column=1, value="— ไม่มีห้อง/นักเรียนในระดับนี้ —")
        empty.font = MUTED_FONT
        row += 1

    for idx, stat in enumerate(room_stats):
        values = [stat["room_code"], stat["total"], stat["seated"], stat["vacant"]]
        for col, value in enumerate(values, start=1):
            cell = ws.cell(row=row, column=col, value=_safe(value))
            cell.border = CELL_BORDER
            cell.alignment = Alignment(horizontal="left" if col == 1 else "center")
            if idx % 2 == 1:
                cell.fill = STRIPE_FILL
        row += 1

    totals = ["รวมทั้งหมด", total, seated_count, vacant_total]
    for col, value in enumerate(totals, start=1):
        cell = ws.cell(row=row, column=col, value=value)
        cell.fill = TOTAL_FILL
        cell.font = BOLD
        cell.border = CELL_BORDER
        cell.alignment = Alignment(horizontal="left" if col == 1 else "center")
    row += 2

    _section(ws, row, "สรุปตามตำแหน่ง/ฝ่าย", last_col)
    row += 1
    _table_header(ws, row, ["ตำแหน่ง/ฝ่าย", "จำนวนคน"])
    row += 1

    position_rows: list[tuple[str, int]] = [(SEATED_LABEL, seated_count)]
    position_rows.extend((name, pos_counts.get(pid, 0)) for pid, name in positions_in_order)
    for idx, (name, count) in enumerate(position_rows):
        label_cell = ws.cell(row=row, column=1, value=_safe(name))
        count_cell = ws.cell(row=row, column=2, value=count)
        for cell in (label_cell, count_cell):
            cell.border = CELL_BORDER
            if idx % 2 == 1:
                cell.fill = STRIPE_FILL
        count_cell.alignment = Alignment(horizontal="center")
        row += 1

    if not non_seated:
        ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=2)
        placeholder = ws.cell(row=row, column=1, value="— ยังไม่มีตำแหน่ง/ฝ่ายอื่น —")
        placeholder.font = MUTED_FONT
        row += 1

    if shirt_sizes:
        row += 1
        _section(ws, row, f"สรุปไซส์เสื้อ — {level}", last_col)
        row += 1
        row = _size_summary_table(
            ws, row, shirt_sizes, total_size_counts,
            total_unspecified, total,
        )

    row += 1
    ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=last_col)
    note = ws.cell(
        row=row,
        column=1,
        value="หมายเหตุ: 1 คนมีได้หลายตำแหน่ง ยอดรวมแต่ละตำแหน่งจึงอาจมากกว่านักเรียนทั้งหมด",
    )
    note.font = MUTED_FONT

    # ── per-room sheets ──
    used_titles: set[str] = {"สรุป"}
    for room_idx, room in enumerate(rooms):
        room_code = room.get("room_code") or "ห้อง"
        ws_room = wb.create_sheet(_sheet_title(room_code, used_titles))
        ws_room.sheet_view.showGridLines = False
        ws_room.freeze_panes = "A2"

        # header
        for idx, field in enumerate(fields, start=1):
            cell = ws_room.cell(row=1, column=idx, value=_safe(field["label"]))
            cell.fill = HEADER_FILL
            cell.font = WHITE_BOLD
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            ws_room.column_dimensions[get_column_letter(idx)].width = field["width"]

        students = room.get("students", [])
        if not students:
            ws_room.cell(row=2, column=1, value="— ไม่มีนักเรียนในห้องนี้ —").font = MUTED_FONT
            continue

        for r_idx, student in enumerate(students, start=2):
            seat = _student_seat(student, seated_by_user, seated_by_code)
            pos_ids = _student_positions(student, assignments_by_user)
            summary = _position_summary(seat, pos_ids, positions_in_order)
            size_label = _size_label(
                _student_size_id(student, sizes_by_user, sizes_by_code),
                sizes_by_id,
            )
            for c_idx, field in enumerate(fields, start=1):
                value = _field_value(field, student, seat, summary, size_label)
                cell = ws_room.cell(row=r_idx, column=c_idx, value=_safe(value))
                if field["center"]:
                    cell.alignment = Alignment(horizontal="center")
                elif field["wrap"]:
                    cell.alignment = Alignment(wrap_text=True, vertical="top")
                if r_idx % 2 == 0:
                    cell.fill = STRIPE_FILL

        last_col_room = get_column_letter(len(fields))
        ws_room.auto_filter.ref = f"A1:{last_col_room}{len(students) + 1}"

        if shirt_sizes:
            stat = room_stats[room_idx]
            summary_row = len(students) + 3
            _section(
                ws_room, summary_row,
                f"สรุปไซส์เสื้อ — ห้อง {room_code}",
                max(len(fields), 3),
            )
            _size_summary_table(
                ws_room, summary_row + 1, shirt_sizes,
                stat["sizes"], stat["unspecified"], stat["total"],
            )

    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()
