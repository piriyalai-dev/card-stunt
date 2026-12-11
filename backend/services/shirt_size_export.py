"""👕 Excel export ไซส์เสื้อตามแถวที่นั่ง — pure builder (openpyxl)

- ชีทเดียว รวมทุกแถวที่นั่ง เรียงตามที่นั่ง (service เป็นผู้เรียง)
- คอลัมน์: ที่ (เลขที่รัน 1..N) | ตำแหน่ง (ที่นั่ง) | ชื่อ - สกุล | ห้อง | เลขที่ | ไซส์
- ด้านล่าง: สรุปไซส์ทั้งงาน + matrix สรุปแต่ละแถวที่นั่ง
- สไตล์/ตัวช่วย Excel ใช้ร่วมกับ `services/position_export.py` (แหล่งเดียว)
"""
from __future__ import annotations

import io
from datetime import datetime
from zoneinfo import ZoneInfo

from openpyxl import Workbook
from openpyxl.styles import Alignment
from openpyxl.utils import get_column_letter

from services.position_export import (
    BOLD,
    CELL_BORDER,
    MUTED_FONT,
    STRIPE_FILL,
    TITLE_FONT,
    TOTAL_FILL,
    _fmt_ts,
    _safe,
    _section,
    _size_label,
    _size_summary_table,
    _table_header,
)

THAI_TZ = ZoneInfo("Asia/Bangkok")

HEADERS = ["ที่", "ตำแหน่ง", "ชื่อ - สกุล", "ห้อง", "เลขที่", "ไซส์"]
COL_WIDTHS = [8, 12, 32, 12, 8, 12]
SHEET_TITLE = "ไซส์เสื้อ"


def _size_cell_label(size_id, sizes_by_id: dict[int, dict]) -> str:
    """รูปแบบในคอลัมน์ไซส์: 'size M อก 38' (ไม่มีขนาด = 'size M')"""
    if size_id is None:
        return ""
    row = sizes_by_id.get(int(size_id))
    if not row:
        return ""
    label = str(row.get("label") or "").strip()
    if not label:
        return ""
    value = str(row.get("size_value") or "").strip()
    return f"size {label} อก {value}" if value else f"size {label}"


def _group_counts(
    rows: list[dict], sizes_by_id: dict[int, dict],
) -> tuple[dict[int, int], int]:
    counts = {sid: 0 for sid in sizes_by_id}
    unspecified = 0
    for record in rows:
        size_id = record.get("size_id")
        if size_id is not None and int(size_id) in counts:
            counts[int(size_id)] += 1
        else:
            unspecified += 1
    return counts, unspecified


def _write_total_row(ws, row: int, values: list, *, center_from: int = 2) -> None:
    for col, value in enumerate(values, start=1):
        cell = ws.cell(row=row, column=col, value=_safe(value))
        cell.fill = TOTAL_FILL
        cell.font = BOLD
        cell.border = CELL_BORDER
        cell.alignment = Alignment(
            horizontal="center" if col >= center_from else "left",
        )


def _display_labels(groups: list[dict]) -> list[str]:
    """ชื่อแถวสำหรับ matrix — กันชื่อซ้ำกันข้าม stand ด้วย id ของ stand"""
    labels: list[str] = []
    used: set[str] = set()
    for group in groups:
        label = str(group.get("row_label") or "แถว")
        if label in used and group.get("stand_id") is not None:
            label = f"{label} (แสตน {group['stand_id']})"
        used.add(label)
        labels.append(label)
    return labels


def _write_sheet(
    ws,
    *,
    event_name: str,
    groups: list[dict],
    labels: list[str],
    sizes: list[dict],
    sizes_by_id: dict[int, dict],
    generated_at: datetime,
) -> None:
    ws.sheet_view.showGridLines = False
    for idx, width in enumerate(COL_WIDTHS, start=1):
        ws.column_dimensions[get_column_letter(idx)].width = width

    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=len(HEADERS))
    title = ws.cell(
        row=1, column=1, value="รายชื่อและไซส์เสื้อ — เรียงตามแถวที่นั่ง",
    )
    title.font = TITLE_FONT
    ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=len(HEADERS))
    meta = ws.cell(
        row=2,
        column=1,
        value=_safe(f"งาน: {event_name} · สร้างเมื่อ {_fmt_ts(generated_at)} น."),
    )
    meta.font = MUTED_FONT

    row = 4
    _table_header(ws, row, HEADERS)
    row += 1

    total_counts = {sid: 0 for sid in sizes_by_id}
    total_unspecified = 0
    total_students = 0
    stripe = 0
    running_no = 0

    for group in groups:
        counts, unspecified = _group_counts(group["rows"], sizes_by_id)
        for sid, count in counts.items():
            total_counts[sid] += count
        total_unspecified += unspecified
        total_students += len(group["rows"])

        for record in group["rows"]:
            running_no += 1
            size_id = record.get("size_id")
            values = [
                running_no,
                record.get("seat_label") or "",
                record.get("full_name") or "",
                record.get("room_code") or "",
                record.get("student_no") if record.get("student_no") is not None else "",
                _size_cell_label(size_id, sizes_by_id),
            ]
            for col, value in enumerate(values, start=1):
                cell = ws.cell(row=row, column=col, value=_safe(value))
                cell.border = CELL_BORDER
                cell.alignment = Alignment(
                    horizontal="left" if col == 3 else "center",
                    vertical="center",
                )
                if stripe % 2 == 1:
                    cell.fill = STRIPE_FILL
            stripe += 1
            row += 1

    last_col = max(len(HEADERS), len(sizes) + 3)

    row += 1
    _section(ws, row, "สรุปไซส์เสื้อ — ทั้งงาน", last_col)
    row += 1
    row = _size_summary_table(
        ws, row, sizes, total_counts, total_unspecified, total_students,
    )

    row += 1
    _section(ws, row, "สรุปตามแถวที่นั่ง", last_col)
    row += 1
    _table_header(
        ws,
        row,
        ["แถว"] + [_size_label(int(size["id"]), sizes_by_id) for size in sizes]
        + ["ไม่ระบุ", "รวม"],
    )
    row += 1

    for idx, group in enumerate(groups):
        counts, unspecified = _group_counts(group["rows"], sizes_by_id)
        values = [labels[idx]]
        values.extend(counts[int(size["id"])] for size in sizes)
        values.extend([unspecified, len(group["rows"])])
        for col, value in enumerate(values, start=1):
            cell = ws.cell(row=row, column=col, value=_safe(value))
            cell.border = CELL_BORDER
            cell.alignment = Alignment(
                horizontal="left" if col == 1 else "center",
            )
            if idx % 2 == 1:
                cell.fill = STRIPE_FILL
        row += 1

    _write_total_row(
        ws,
        row,
        ["รวมทั้งหมด"] + [total_counts[int(size["id"])] for size in sizes]
        + [total_unspecified, total_students],
    )


def build_shirt_sizes_xlsx(
    *,
    event: dict,
    groups: list[dict],
    sizes: list[dict],
    generated_at: datetime | None = None,
) -> bytes:
    """สร้าง workbook ชีทเดียว: รายชื่อทุกแถว + สรุปทั้งงาน + สรุปรายแถว"""
    generated_at = generated_at or datetime.now(THAI_TZ)
    sizes_by_id = {int(size["id"]): size for size in sizes}
    event_name = str(event.get("name") or "—")

    wb = Workbook()
    ws = wb.active
    ws.title = SHEET_TITLE
    _write_sheet(
        ws,
        event_name=event_name,
        groups=groups,
        labels=_display_labels(groups),
        sizes=sizes,
        sizes_by_id=sizes_by_id,
        generated_at=generated_at,
    )

    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()
