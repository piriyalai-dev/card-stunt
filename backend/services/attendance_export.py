"""Excel report for one attendance round."""

from collections import Counter
from datetime import datetime
from io import BytesIO
from zoneinfo import ZoneInfo

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

THAI_TZ = ZoneInfo("Asia/Bangkok")
DATE_FORMAT = "dd/mm/yyyy hh:mm:ss"


def _write_row(sheet: Worksheet, row: int, values: tuple) -> None:
    for column, value in enumerate(values, start=1):
        cell = sheet.cell(row=row, column=column, value=value)
        if isinstance(value, str):
            cell.data_type = "s"
        elif isinstance(value, datetime):
            cell.number_format = DATE_FORMAT


def _local_time(value: datetime | None) -> datetime | None:
    return value.astimezone(THAI_TZ).replace(tzinfo=None) if value is not None else None


def _format_table(sheet: Worksheet, header_row: int, widths: tuple[int, ...]) -> None:
    sheet.freeze_panes = f"A{header_row + 1}"
    for cell in sheet[header_row]:
        cell.fill = PatternFill("solid", fgColor="A92132")
        cell.font = Font(bold=True, color="FFFFFF")
    for index, width in enumerate(widths, start=1):
        sheet.column_dimensions[get_column_letter(index)].width = width


def build_attendance_xlsx(event_name: str, detail: dict, network: dict[int, dict]) -> bytes:
    workbook = Workbook()
    summary = workbook.active
    summary.title = "สรุปรอบ"
    roster = workbook.create_sheet("รายชื่อนักเรียน")

    ended_at = detail["ended_at"]
    members = detail["members"]
    names = {stand["id"]: stand["name"] for stand in detail["stands"]}
    totals: Counter[int] = Counter()
    arrivals: Counter[int] = Counter()

    _write_row(roster, 1, (
        "แสตน", "ที่นั่ง", "รหัสนักเรียน", "ชื่อ", "สถานะ", "เข้าแรก", "ติดต่อล่าสุด",
        "ผลวัดปิง", "ตอบช้า", "ปิงเฉลี่ย (ms)", "ปิงสูงสุด (ms)", "ความแกว่งเฉลี่ย (ms)",
        "วัดปิงล่าสุด",
    ))
    for index, member in enumerate(members, start=2):
        stand_id = member["stand_id"]
        first_seen = member["first_seen_at"]
        totals[stand_id] += 1
        if first_seen is not None:
            arrivals[stand_id] += 1
        row_label, seat_label = member["row_label"], member["seat_label"]
        seat = (
            f"{row_label}{seat_label}" if row_label and seat_label
            else f"แถว {member['row_index'] + 1} ที่ {member['col_index'] + 1}"
        )
        metrics = network.get(member["roster_id"], {})
        _write_row(roster, index, (
            names.get(stand_id), seat, member["student_code"], member["student_name"],
            "เข้าแล้ว" if first_seen is not None else "ยังไม่พบการเข้า",
            _local_time(first_seen), _local_time(member["last_seen_at"]),
            metrics.get("sample_count", 0), metrics.get("late_count", 0), metrics.get("avg_rtt_ms"),
            metrics.get("max_rtt_ms"), metrics.get("avg_jitter_ms"), _local_time(metrics.get("last_probe_at")),
        ))
    _format_table(roster, 1, (24, 18, 17, 32, 25, 23, 23, 14, 14, 19, 19, 24, 23))
    roster.auto_filter.ref = roster.dimensions
    for row in roster.iter_rows(min_row=2, min_col=10, max_col=12):
        row[0].number_format = row[2].number_format = "0.00"

    round_info = (
        ("กิจกรรม", event_name),
        ("รอบ", detail["id"]),
        ("สถานะรอบ", "จบรอบ" if ended_at else "กำลังเช็กชื่อ (ยอด ณ เวลาส่งออก)"),
        ("เริ่มรอบ", _local_time(detail["started_at"])),
        ("จบรอบ", _local_time(ended_at)),
        ("เขตเวลา", THAI_TZ.key),
    )
    for index, values in enumerate(round_info, start=1):
        _write_row(summary, index, values)
    header_row = len(round_info) + 1
    _write_row(summary, header_row, ("แสตน", "มีรายชื่อ", "เข้าแล้ว", "ยังไม่พบการเข้า"))
    _write_row(summary, header_row + 1, ("รวม", len(members), arrivals.total(), len(members) - arrivals.total()))
    for index, (stand_id, name) in enumerate(names.items(), start=header_row + 2):
        _write_row(summary, index, (name, totals[stand_id], arrivals[stand_id], totals[stand_id] - arrivals[stand_id]))
    _format_table(summary, header_row, (29, 41, 17, 23))

    with BytesIO() as buffer:
        workbook.save(buffer)
        return buffer.getvalue()
