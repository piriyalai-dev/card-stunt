"""Printable Excel checklists, one worksheet per stand column."""

from collections import defaultdict
from collections.abc import Iterable
from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.page import PageMargins
from openpyxl.worksheet.worksheet import Worksheet

from core.grid import StandGeometry, seat_labels
from services import sso_service

_HEADERS = ("ตำแหน่งที่นั่ง", "ชื่อ", "ชั้น", "เลขที่") + (None,) * 6
_WIDTHS = (16, 42, 13, 8) + (11.5,) * 6
_HEADER_ROW = 4
_FONT = "Noto Sans Thai"
_TITLE_FILL = PatternFill("solid", fgColor="A92132")
_META_FILL = PatternFill("solid", fgColor="FDF2F4")
_HEADER_FILL = PatternFill("solid", fgColor="F1F5F9")
_STRIPE_FILL = PatternFill("solid", fgColor="F8FAFC")
_GRID = Side(style="thin", color="94A3B8")
_BORDER = Border(left=_GRID, right=_GRID, top=_GRID, bottom=_GRID)


def _write_sheet(
    ws: Worksheet,
    event_name: str,
    stand_name: str,
    rows: list[tuple[str, str, str, int | None]],
) -> None:
    ws.sheet_view.showGridLines = False
    ws.freeze_panes = "A5"
    last_col = get_column_letter(len(_HEADERS))

    ws.merge_cells(f"A1:{last_col}1")
    for cell in ws[1]:
        cell.fill = _TITLE_FILL
    ws["A1"] = f"ใบเช็กชื่อประจำแสตน — {ws.title}"
    ws["A1"].font = Font(name=_FONT, size=20, bold=True, color="FFFFFF")
    ws["A1"].alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[1].height = 38

    ws.merge_cells(f"A2:{last_col}2")
    ws["A2"] = f"{event_name}  •  {stand_name}  •  {len(rows)} คน"
    ws["A2"].data_type = "s"
    ws["A2"].font = Font(name=_FONT, size=12, bold=True, color="7F1D1D")
    ws["A2"].alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    ws["A2"].fill = _META_FILL
    ws.row_dimensions[2].height = 32
    ws.row_dimensions[3].height = 8

    ws.row_dimensions[_HEADER_ROW].height = 26
    for col, (label, width) in enumerate(zip(_HEADERS, _WIDTHS, strict=True), start=1):
        ws.column_dimensions[get_column_letter(col)].width = width
        cell = ws.cell(_HEADER_ROW, col, label)
        cell.font = Font(name=_FONT, size=11, bold=True, color="0F172A")
        cell.fill = _HEADER_FILL
        cell.border = _BORDER
        cell.alignment = Alignment(horizontal="center", vertical="center")

    for row_num, values in enumerate(rows or [()], start=_HEADER_ROW + 1):
        ws.row_dimensions[row_num].height = 30
        for col in range(1, len(_HEADERS) + 1):
            value = values[col - 1] if col <= len(values) else None
            cell = ws.cell(row_num, col, value)
            if isinstance(value, str):
                cell.data_type = "s"
            cell.font = Font(name=_FONT, size=11, color="0F172A")
            cell.border = _BORDER
            cell.alignment = Alignment(
                horizontal="left" if col == 2 else "center",
                vertical="center",
                indent=1 if col == 2 else 0,
                wrap_text=True,
            )
            if col <= 4 and row_num % 2 == 0:
                cell.fill = _STRIPE_FILL

    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.page_setup.orientation = ws.ORIENTATION_LANDSCAPE
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.page_margins = PageMargins(left=0.30, right=0.30, top=0.35, bottom=0.40, footer=0.16)
    ws.print_options.horizontalCentered = True
    ws.print_area = f"A1:{last_col}{ws.max_row}"
    ws.print_title_rows = f"1:{_HEADER_ROW}"
    ws.oddFooter.right.text = "หน้า &P / &N"


def build_seat_checklist_xlsx(
    stand: dict,
    seat_rows: Iterable[dict],
    students_by_user: dict[int, dict],
    students_by_code: dict[str, dict],
) -> bytes:
    geometry = StandGeometry(rows=stand["rows"], cols=stand["cols"])
    by_column: dict[int, list[tuple[str, str, str, int | None]]] = defaultdict(list)
    for row in seat_rows:
        student = students_by_user.get(row["pirivoice_user_id"])
        if student is None:
            code = sso_service.normalize_student_code(row["student_code"])
            student = students_by_code.get(code, {}) if code else {}
        row_label, col_label = seat_labels(
            row["row_index"], row["col_index"], geometry,
            stand["row_label_style"], stand["col_label_style"],
            stand["row_label_prefix"], stand["col_label_prefix"],
        )
        by_column[row["col_index"]].append((
            f"{row_label}{col_label}",
            student.get("full_name") or row["student_name"],
            student.get("room_code") or row["classroom"],
            student.get("student_no"),
        ))

    wb = Workbook()
    for col_index in range(geometry.cols):
        title = f"หลักที่ {col_index + 1}"
        if col_index == 0:
            ws = wb.active
            ws.title = title
        else:
            ws = wb.create_sheet(title)
        _write_sheet(ws, stand["event_name"], stand["name"], by_column[col_index])
    output = BytesIO()
    wb.save(output)
    return output.getvalue()
