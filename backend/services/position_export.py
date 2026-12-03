"""📗 Excel export ตำแหน่ง/ฝ่าย — pure builder (openpyxl)

โครงไฟล์ยึดฟอร์ม Classroom Management (`backend/services/student/export.py`):
- ชีตแรก `สรุป` (ภาพรวม + จำนวนต่อตำแหน่ง)
- ชีตต่อห้อง ตามคอลัมน์ที่ผู้ใช้เลือก (จากหน้า PositionExportView)
- คอลัมน์ `ขึ้นนั่ง (เลขที่นั่ง)` แสดง seat_label จริง
- 1 คอลัมน์ต่อตำแหน่ง ใส่ ✓

builder เป็น pure function: รับข้อมูลธรรมดา คืน bytes (เทสต์ได้โดยไม่ต้องมี DB/HTTP)
"""
from __future__ import annotations

import io
from datetime import datetime
from typing import Iterable
from zoneinfo import ZoneInfo

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from core.exceptions import ValidationError

THAI_TZ = ZoneInfo("Asia/Bangkok")
SEATED_KEY = "seated"

# static fields (field id → label/width/align)
STATIC_EXPORT_FIELDS: dict[str, dict] = {
    "student_no": {"label": "เลขที่", "width": 8, "center": True},
    "student_id": {"label": "รหัสนักเรียน", "width": 14, "center": True},
    "full_name": {"label": "ชื่อ-นามสกุล", "width": 28},
    "nickname": {"label": "ชื่อเล่น", "width": 14},
    "room_code": {"label": "ห้อง", "width": 12, "center": True},
    "level": {"label": "ระดับชั้น", "width": 12, "center": True},
    "seat_label": {"label": "ขึ้นนั่ง (เลขที่นั่ง)", "width": 18, "center": True},
    "is_seated": {"label": "ขึ้นนั่ง", "width": 10, "center": True},
    "positions_summary": {"label": "ตำแหน่ง/ฝ่าย", "width": 34, "wrap": True},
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

_INVALID_SHEET_CHARS = set("[]:*?/\\")


# ── field resolution ────────────────────────────────────────────────

def resolve_fields(fields: Iterable[str], positions: list[dict]) -> list[dict]:
    """validate + แปลง field ids → descriptors (label/width/align)

    ยอมรับ static field หรือ `pos:{position_id}` (เฉพาะตำแหน่งที่ไม่ใช่ seated)
    """
    active = {int(p["id"]): p for p in positions if p.get("system_key") != SEATED_KEY}
    out: list[dict] = []
    seen: set[str] = set()

    for raw in fields:
        field = str(raw).strip()
        if not field or field in seen:
            continue
        seen.add(field)

        if field in STATIC_EXPORT_FIELDS:
            spec = STATIC_EXPORT_FIELDS[field]
            out.append({
                "key": field,
                "label": spec["label"],
                "width": spec.get("width", 16),
                "center": bool(spec.get("center")),
                "wrap": bool(spec.get("wrap")),
                "position_id": None,
            })
            continue

        if field.startswith("pos:"):
            try:
                pid = int(field[4:])
            except ValueError:
                raise ValidationError(f"คอลัมน์ตำแหน่งไม่ถูกต้อง: {field}")
            position = active.get(pid)
            if position is None:
                raise ValidationError(f"ไม่พบตำแหน่งที่เลือก (id={pid})")
            name = position["name"]
            out.append({
                "key": field,
                "label": name,
                "width": max(12, min(40, len(name) + 4)),
                "center": True,
                "wrap": False,
                "position_id": pid,
            })
            continue

        raise ValidationError(f"ไม่รู้จักคอลัมน์: {field}")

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


def _field_value(field: dict, student: dict, seat: str | None, pos_ids: set[int]) -> object:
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
    if key == "seat_label":
        return seat or ""
    if key == "is_seated":
        return "✓" if seat else "—"
    if key == "positions_summary":
        return field.get("_summary") or "—"
    if field.get("position_id") is not None:
        return "✓" if field["position_id"] in pos_ids else ""
    return ""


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
    generated_at: datetime | None = None,
) -> bytes:
    """สร้าง workbook: สรุป + 1 ชีตต่อห้อง (คอลัมน์ตาม fields)"""
    generated_at = generated_at or datetime.now(THAI_TZ)
    rooms = grade.get("rooms", [])
    non_seated = [p for p in positions if p.get("system_key") != SEATED_KEY]
    position_names = {int(p["id"]): p["name"] for p in non_seated}

    # นับสรุปจากนักเรียนทุกห้อง
    total = 0
    seated_count = 0
    pos_counts: dict[int, int] = {int(p["id"]): 0 for p in non_seated}
    unassigned = 0
    for room in rooms:
        for student in room.get("students", []):
            total += 1
            seat = _student_seat(student, seated_by_user, seated_by_code)
            if seat:
                seated_count += 1
            pos_ids = _student_positions(student, assignments_by_user)
            if not pos_ids:
                unassigned += 1
            for pid in pos_ids:
                if pid in pos_counts:
                    pos_counts[pid] += 1

    wb = Workbook()

    # ── summary sheet ──
    ws = wb.active
    ws.title = "สรุป"
    ws.sheet_view.showGridLines = False
    ws.column_dimensions["A"].width = 34
    ws.column_dimensions["B"].width = 26

    ws["A1"] = f"สรุปตำแหน่ง/ฝ่าย — {level}"
    ws["A1"].font = TITLE_FONT
    ws["A2"] = (
        f"งาน: {event.get('name') or '—'} · สร้างเมื่อ {_fmt_ts(generated_at)} น. (เวลาไทย)"
    )
    ws["A2"].font = MUTED_FONT

    def section(row: int, label: str) -> None:
        ws.cell(row=row, column=1, value=label).font = Font(bold=True, size=12)
        for col in (1, 2):
            ws.cell(row=row, column=col).fill = SECTION_FILL

    def kv(row: int, label: str, value) -> None:
        # label อาจเป็นชื่อตำแหน่ง (user-controlled) ⇒ ต้องผ่าน _safe ด้วย
        ws.cell(row=row, column=1, value=_safe(label)).font = BOLD
        ws.cell(row=row, column=2, value=_safe(value))

    section(4, "ภาพรวม")
    kv(5, "ระดับชั้น", level)
    kv(6, "จำนวนห้อง", len(rooms))
    total_cell = ws.cell(row=7, column=1, value="จำนวนนักเรียน")
    total_cell.font = BOLD
    count_cell = ws.cell(row=7, column=2, value=total)
    count_cell.font = Font(bold=True, size=12)
    count_cell.fill = TOTAL_FILL
    kv(8, "ขึ้นนั่ง", seated_count)
    kv(9, "ไม่ขึ้นนั่ง", total - seated_count)
    kv(10, "ยังไม่ระบุฝ่าย", unassigned)

    section(12, "สรุปตามตำแหน่ง/ฝ่าย")
    row = 13
    for p in non_seated:
        kv(row, p["name"], pos_counts.get(int(p["id"]), 0))
        row += 1
    if not non_seated:
        kv(row, "— ยังไม่มีตำแหน่ง —", 0)
        row += 1
    kv(row, "ขึ้นนั่ง", seated_count)
    row += 1
    ws.cell(row=row, column=1, value="รวมนักเรียน").font = BOLD
    ws.cell(row=row, column=2, value=total).fill = TOTAL_FILL

    # ── per-room sheets ──
    used_titles: set[str] = {"สรุป"}
    for room in rooms:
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
            summary = " · ".join(
                position_names[pid] for pid in sorted(pos_ids) if pid in position_names
            )
            for c_idx, field in enumerate(fields, start=1):
                field_ctx = field
                if field["key"] == "positions_summary":
                    field_ctx = {**field, "_summary": summary}
                value = _field_value(field_ctx, student, seat, pos_ids)
                cell = ws_room.cell(row=r_idx, column=c_idx, value=_safe(value))
                if field["center"]:
                    cell.alignment = Alignment(horizontal="center")
                elif field["wrap"]:
                    cell.alignment = Alignment(wrap_text=True, vertical="top")
                if r_idx % 2 == 0:
                    cell.fill = STRIPE_FILL

        last_col = get_column_letter(len(fields))
        ws_room.auto_filter.ref = f"A1:{last_col}{len(students) + 1}"

    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()
