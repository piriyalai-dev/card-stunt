"""
📄 Export builders — PDF (โพยรายที่นั่ง) · CSV (ตารางรวม) · ZIP (ภาพกริดทุกฉาก)

ทั้งหมดเป็น **pure functions**: รับแถวข้อมูลธรรมดา (dict) และคืน `bytes`
⇒ service/worker ทำหน้าที่แค่ query + เขียนไฟล์ · เทสต์ได้โดยไม่ต้องมี DB/Redis

PDF ใช้ Pillow วาดเป็นภาพ A4 (150 DPI) แล้วบันทึกภาพแบบ lossless ลง PDF:
- ข้อความไทยต้องผ่าน text shaping (Raqm) — reportlab ไม่ทำ GPOS ให้สระ/วรรณยุกต์ซ้อนถูกตำแหน่ง
- Pillow binary wheel มี Raqm ฝังมาแล้ว (`PIL.features.check("raqm")`)
"""
from __future__ import annotations

import csv
import io
import json
import re
import zipfile
import zlib
from datetime import date
from functools import lru_cache
from pathlib import Path

import segno
from PIL import Image, ImageDraw, ImageFont, PdfParser

from core.exceptions import ValidationError
from core.grid import StandGeometry, extract_plate, normalize_blocked, seat_labels

# ── palette / colors ────────────────────────────────────────────────

WHITE = (255, 255, 255)
WHITE_CELL_LINE = (194, 201, 210)
INK = (31, 35, 40)
MUTED = (95, 99, 104)
LINE = (211, 219, 229)
EMPTY_CELL = (226, 232, 240)
ACCENT = (25, 55, 84)

# A4 ที่ 150 DPI — Pillow PDF plugin ใช้ `resolution` แปลง px → pt
PAGE_W, PAGE_H = 1240, 1754
# ป้ายชื่อ A4 แนวนอน (841.92 x 595.2 pt ที่ 150 DPI)
BADGE_W, BADGE_H = 1754, 1240
DPI = 150
MARGIN = 60
BODY_TOP = 242
CUE_HEADING = 66
GAP = 26
MIN_CELL = 34
QR_SIZE = 160


def _as_list(value) -> list:
    if value is None:
        return []
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
            return parsed if isinstance(parsed, list) else []
        except json.JSONDecodeError:
            return []
    return value


def _rgb(hex_color: str | None, fallback=WHITE) -> tuple[int, int, int]:
    raw = (hex_color or "").lstrip("#")
    if len(raw) != 6:
        return fallback
    try:
        return tuple(int(raw[i:i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]
    except ValueError:
        return fallback


def _color_map(palettes: list[dict]) -> dict[int, dict]:
    out: dict[int, dict] = {}
    for palette in palettes:
        for color in palette.get("colors") or []:
            out[int(color["id"])] = color
    return out


def _geometry(stand: dict) -> StandGeometry:
    return StandGeometry(
        rows=int(stand["rows"]), cols=int(stand["cols"]),
        sub_rows=int(stand["sub_rows"]), sub_cols=int(stand["sub_cols"]),
        row_direction=stand.get("row_direction", "bottom_to_top"),
        col_direction=stand.get("col_direction", "left_to_right"),
    )


def _plate(grid: list, g: StandGeometry, r: int, c: int):
    if len(grid) != g.grid_width * g.grid_height:
        return None
    return extract_plate(grid, g, r, c)


# ── seat records ────────────────────────────────────────────────────

def seat_records(event: dict, stands: list[dict], palettes: list[dict],
                 stunts: list[dict], rosters: list[dict]) -> list[dict]:
    """แตกทุกที่นั่งของทุก stand เป็นแถวเดียวต่อที่นั่ง พร้อมเพลทของทุกฉาก.

    `stand.blocked_seats` (ช่องบันได/ทางเดิน) ถูกข้าม — ไม่มีนักเรียนนั่งตรงนั้น
    """
    roster_index = {
        (int(r["stand_id"]), int(r["row_index"]), int(r["col_index"])): r
        for r in rosters
    }
    stunts_by_stand: dict[int, list[tuple[dict, list]]] = {}
    for stunt in stunts:
        stunts_by_stand.setdefault(int(stunt["stand_id"]), []).append(
            (stunt, _as_list(stunt.get("grid_data"))),
        )

    records: list[dict] = []
    for stand in stands:
        g = _geometry(stand)
        blocked = set(normalize_blocked(_as_list(stand.get("blocked_seats"))))
        for r in range(g.rows):
            for c in range(g.cols):
                if (r, c) in blocked:
                    continue
                row_label, seat_label = seat_labels(
                    r, c, g,
                    stand.get("row_label_style", "alpha"), stand.get("col_label_style", "numeric"),
                    stand.get("row_label_prefix", ""), stand.get("col_label_prefix", ""),
                )
                student = roster_index.get((int(stand["id"]), r, c))
                cues = []
                for stunt, grid in stunts_by_stand.get(int(stand["id"]), []):
                    cues.append({
                        "stunt_id": stunt["id"],
                        "code": stunt["code"],
                        "title": stunt["title"],
                        "notes": stunt.get("notes"),
                        "side": stunt.get("side", "A"),
                        "plate": _plate(grid, g, r, c),
                    })
                records.append({
                    "event_name": event["name"],
                    "event_date": event.get("event_date"),
                    "stand_id": int(stand["id"]),
                    "stand_name": stand["name"],
                    "row_index": r,
                    "col_index": c,
                    "sub_rows": g.sub_rows,
                    "sub_cols": g.sub_cols,
                    "row_label": row_label,
                    "seat_label": seat_label,
                    "student_code": (student or {}).get("student_code"),
                    "student_name": (student or {}).get("student_name"),
                    "cues": cues,
                })
    return records


# ── CSV ─────────────────────────────────────────────────────────────

CSV_HEADER = [
    "stand", "row", "seat", "row_index", "col_index",
    "student_code", "student_name",
    "stunt_code", "stunt_title", "side", "sub_grid_codes", "notes",
]


def _plate_codes(plate, colors: dict[int, dict]) -> str:
    if not plate:
        return ""
    out = []
    for row in plate:
        for cell in row:
            if cell is None:
                out.append("-")
            else:
                color = colors.get(int(cell))
                out.append(color["code"] if color else str(cell))
    return " ".join(out)


def build_csv(records: list[dict], palettes: list[dict]) -> bytes:
    colors = _color_map(palettes)
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\r\n")
    writer.writerow(CSV_HEADER)
    for rec in records:
        base = [
            rec["stand_name"], rec["row_label"], rec["seat_label"],
            # index เป็น 0-based (ตรงกับ DB/API) — label ด้านบนเป็น 1-based ตามป้ายแสตน
            rec["row_index"], rec["col_index"],
            rec["student_code"] or "", rec["student_name"] or "",
        ]
        for cue in rec["cues"]:
            writer.writerow(base + [
                cue["code"], cue["title"], cue["side"],
                _plate_codes(cue["plate"], colors), cue.get("notes") or "",
            ])
        if not rec["cues"]:
            writer.writerow(base + ["", "", "", "", ""])
    # BOM — ให้ Excel เปิดภาษาไทย/UTF-8 ถูกต้องโดยไม่ต้อง import wizard
    return ("﻿" + buf.getvalue()).encode("utf-8")


# ── fonts ───────────────────────────────────────────────────────────

_FONT_CANDIDATES = [
    Path(__file__).resolve().parent.parent / "assets" / "fonts" / "NotoSansThai.ttf",
    Path("/usr/share/fonts/truetype/noto/NotoSansThai-Regular.ttf"),
    Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
]
_font_cache: dict[int, ImageFont.FreeTypeFont | ImageFont.ImageFont] = {}


def _font(size: int):
    if size in _font_cache:
        return _font_cache[size]
    font = None
    for candidate in _FONT_CANDIDATES:
        if candidate.is_file():
            try:
                font = ImageFont.truetype(str(candidate), size=size)
                break
            except OSError:
                continue
    if font is None:
        font = ImageFont.load_default()
    _font_cache[size] = font
    return font


def _fit_text(draw: ImageDraw.ImageDraw, text: str, font, max_width: float) -> str:
    """ตัดข้อความ (ใส่ …) ให้พอดีความกว้าง — ข้อความไทยตัดกลาง clustered mark ได้บ้าง แต่พอดีกว่า overflow."""
    text = text or ""
    if draw.textlength(text, font=font) <= max_width:
        return text
    ellipsis = "…"
    if draw.textlength(ellipsis, font=font) > max_width:
        return ""
    lo, hi = 0, len(text)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if draw.textlength(text[:mid] + ellipsis, font=font) <= max_width:
            lo = mid
        else:
            hi = mid - 1
    return (text[:lo] + ellipsis) if lo else ellipsis


# ── PDF ─────────────────────────────────────────────────────────────

@lru_cache(maxsize=128)
def _grid_layout(count: int, rows: int, cols: int) -> tuple[int, int, int]:
    """เลือกจำนวนคอลัมน์ที่ทำให้ช่องสีใหญ่ที่สุดบน A4."""
    width = PAGE_W - 2 * MARGIN
    height = PAGE_H - MARGIN - BODY_TOP
    best = (0, 0, 0)
    for columns in range(1, min(count, (width + GAP) // (cols * MIN_CELL + GAP)) + 1):
        lines = (count + columns - 1) // columns
        slot_w = (width - GAP * (columns - 1)) // columns
        slot_h = (height - GAP * (lines - 1)) // lines
        cell = min(slot_w // cols, (slot_h - CUE_HEADING) // rows)
        if cell > best[2]:
            best = columns, slot_w, cell
    if best[2] < MIN_CELL:
        raise ValidationError("ตารางสีจะเล็กเกินไปบน A4 แผ่นเดียว — กรุณาลดจำนวนฉากหลักของแสตนแล้วส่งออกใหม่")
    return best


def _single_line(value: str) -> str:
    return " ".join(value.splitlines())


def _best_font(text: str, size: int, min_size: int, width: int):
    while size > min_size and _font(size).getlength(text) > width:
        size -= 1
    return _font(size)


@lru_cache(maxsize=8192)
def _color_label(code: str, cell: int) -> tuple[tuple[str, ...], int]:
    """ใช้ตัวใหญ่เป็นหลัก และขึ้นบรรทัดเพิ่มเมื่อรหัสสียาว."""
    available = cell - max(4, cell // 10)
    for size in range(max(12, cell * 47 // 100), 9, -1):
        font = _font(size)
        if font.getlength(code) <= available:
            return (code,), size
        if size > cell // 4:
            continue
        for count in (2, 3):
            length = (len(code) + count - 1) // count
            parts = tuple(code[i:i + length] for i in range(0, len(code), length))
            if size * 5 * len(parts) // 4 <= cell * 64 // 100 and all(
                font.getlength(part) <= available for part in parts
            ):
                return parts, size
    raise ValidationError(f"รหัสสี {code} ยาวเกินพื้นที่ในโพย A4 — กรุณาลดจำนวนฉากหลักหรือใช้รหัสสีที่สั้นลง")


@lru_cache(maxsize=512)
def _label_ink(fill: tuple[int, int, int]) -> tuple[int, int, int]:
    def linear(channel: int) -> float:
        value = channel / 255
        return value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4

    r, g, b = map(linear, fill)
    luminance = 0.2126 * r + 0.7152 * g + 0.0722 * b
    return (0, 0, 0) if luminance >= 0.179 else WHITE


def _draw_plate(draw: ImageDraw.ImageDraw, plate: list, colors: dict[int, dict],
                side: str, x: int, y: int, cell: int) -> None:
    gutter = max(2, cell // 32)
    side_font = _font(max(10, cell * 27 // 100))
    for r, row in enumerate(plate):
        for c, value in enumerate(row):
            color = colors.get(int(value)) if value is not None else None
            fill = _rgb(color["hex"], EMPTY_CELL) if color else EMPTY_CELL
            x0, y0 = x + c * cell, y + r * cell
            draw.rounded_rectangle(
                (x0, y0, x0 + cell - gutter, y0 + cell - gutter),
                radius=min(8, cell // 12), fill=fill, outline=WHITE_CELL_LINE if fill == WHITE else None,
                width=max(1, cell // 90),
            )
            cx = x0 + (cell - gutter) / 2
            cy = y0 + (cell - gutter) / 2
            if value is None:
                draw.text((cx, cy), "—", font=side_font, fill=MUTED, anchor="mm")
                continue

            ink = _label_ink(fill)
            code = _single_line(str(color["code"])).lstrip("#").strip() if color else ""
            code = code or str(value)
            lines, size = _color_label(code, cell)
            draw.text((cx, y0 + cell * 0.24), side, font=side_font, fill=ink, anchor="mm")
            step = size * 1.15
            for index, line in enumerate(lines):
                label_y = y0 + cell * 0.64 + (index - (len(lines) - 1) / 2) * step
                draw.text((cx, label_y), line, font=_font(size), fill=ink, anchor="mm")


def _draw_cue(draw: ImageDraw.ImageDraw, cue: dict, colors: dict[int, dict],
              x: int, y: int, slot_w: int, cell: int, rows: int, cols: int) -> None:
    side = cue["side"]
    code, title = _single_line(cue["code"]), _single_line(cue["title"])
    width = max(cols * cell, min(288, slot_w))
    gx = x + (slot_w - cols * cell) // 2
    hx = x + (slot_w - width) // 2

    badge = f"หน้า {side}"
    badge_font = _best_font(badge, 30, 13, max(25, width * 2 // 5))
    badge_w = int(badge_font.getlength(badge)) + 16
    code_width = max(1, width - badge_w - 10)
    code_font = _best_font(code, 36, 10, code_width)
    draw.text((hx, y + 17), _fit_text(draw, code, code_font, code_width),
              font=code_font, fill=ACCENT, anchor="lm")
    badge_x = hx + width - badge_w
    draw.rounded_rectangle((badge_x, y, hx + width, y + 36), radius=8, outline=LINE, width=2)
    draw.text((badge_x + badge_w / 2, y + 17), badge, font=badge_font, fill=ACCENT, anchor="mm")
    title_font = _font(20)
    draw.text((hx, y + 43), _fit_text(draw, title, title_font, width),
              font=title_font, fill=MUTED, anchor="lt")

    if cue["plate"]:
        _draw_plate(draw, cue["plate"], colors, side, gx, y + CUE_HEADING, cell)
    else:
        draw.text((x + slot_w / 2, y + CUE_HEADING + rows * cell / 2),
                  "ยังไม่มีตารางสี", font=_font(25), fill=MUTED, anchor="mm")


def _viewer_qr(viewer_url: str) -> Image.Image:
    qr = segno.make_qr(viewer_url, error="m")
    size, _ = qr.symbol_size(border=4)
    pixels = bytes(0 if module else 255 for row in qr.matrix_iter(border=4) for module in row)
    scale = max(1, QR_SIZE // size)
    with Image.frombytes("L", (size, size), pixels) as source:
        return source.resize((size * scale, size * scale), Image.Resampling.NEAREST)


def _draw_student_name(draw: ImageDraw.ImageDraw, student: str, width: int) -> None:
    if _font(34).getlength(student) <= width:
        font = _best_font(student, 55, 34, width)
        draw.text((MARGIN, 130), student, font=font, fill=INK, anchor="lm")
        return

    middle = len(student) // 2
    spaces = [i for i in range(len(student) // 3, len(student) * 2 // 3) if student[i].isspace()]
    split = min(spaces, key=lambda i: abs(i - middle), default=middle)
    lines = (student[:split].rstrip(), student[split:].lstrip())
    larger = max(lines, key=_font(36).getlength)
    font = _best_font(larger, 36, 9, width)
    for y, line in zip((111, 151), lines):
        draw.text((MARGIN, y), _fit_text(draw, line, font, width), font=font, fill=INK, anchor="lm")


def _draw_header(draw: ImageDraw.ImageDraw, event: dict, rec: dict | None, with_qr: bool) -> None:
    width = PAGE_W - 2 * MARGIN - (QR_SIZE + 28 if with_qr else 0)
    title = _single_line(event["name"])
    label = _font(28)
    draw.text((MARGIN, 65), _fit_text(draw, title, label, width),
              font=label, fill=ACCENT, anchor="lt")

    if rec:
        student = _single_line(rec["student_name"] or "ยังไม่ระบุชื่อ").strip() or "ยังไม่ระบุชื่อ"
        _draw_student_name(draw, student, width)
        seat = f"แถว {rec['row_label']}  ·  ที่นั่ง {rec['seat_label']}"
        stand = _single_line(rec["stand_name"])
        seat_font = _best_font(seat, 29, 20, width)
        stand_width = width - int(seat_font.getlength(seat)) - 20
        draw.text((MARGIN, 186), seat, font=seat_font, fill=ACCENT, anchor="lm")
        if stand_width >= 60:
            draw.text((MARGIN + width - stand_width, 186),
                      _fit_text(draw, stand, label, stand_width), font=label, fill=MUTED, anchor="lm")

    draw.line((MARGIN, 215, PAGE_W - MARGIN, 215), fill=LINE, width=2)


def _draw_seat_page(draw: ImageDraw.ImageDraw, rec: dict | None, colors: dict[int, dict]) -> None:
    if rec is None or not rec["cues"]:
        message = "ยังไม่มีฉากหลักที่เผยแพร่" if rec else "ยังไม่มีที่นั่งสำหรับส่งออก"
        draw.text((PAGE_W / 2, (BODY_TOP + PAGE_H - MARGIN) / 2), message,
                  font=_font(33), fill=MUTED, anchor="mm")
        return

    cues = rec["cues"]
    rows, cols = rec["sub_rows"], rec["sub_cols"]
    columns, slot_w, cell = _grid_layout(len(cues), rows, cols)
    lines = (len(cues) + columns - 1) // columns
    item_h = CUE_HEADING + rows * cell
    body_h = lines * item_h + (lines - 1) * GAP
    top = BODY_TOP + (PAGE_H - MARGIN - BODY_TOP - body_h) // 2

    for index, cue in enumerate(cues):
        line, col = divmod(index, columns)
        count = min(columns, len(cues) - line * columns)
        line_width = count * slot_w + (count - 1) * GAP
        x = (PAGE_W - line_width) // 2 + col * (slot_w + GAP)
        _draw_cue(draw, cue, colors, x, top + line * (item_h + GAP), slot_w, cell, rows, cols)


def _watermark_tile(text: str) -> Image.Image:
    """ตัวอักษรลายน้ำเอียง ~28° เป็น RGBA tile — paste ซ้ำเต็มหน้า PDF."""
    font = _font(18)
    tw = int(font.getlength(text))
    with Image.new("RGBA", (max(1, tw + 90), 90)) as tile:
        ImageDraw.Draw(tile).text(((tile.width - tw) / 2, 32), text,
                                  font=font, fill=(31, 35, 40, 24))
        return tile.rotate(28, expand=True)


def _apply_watermark(page: Image.Image, tile: Image.Image) -> None:
    step_x, step_y = tile.width + 24, tile.height + 36
    for y in range(-step_y // 2, page.height, step_y):
        for x in range(-step_x // 2, page.width, step_x):
            page.paste(tile, (x, y), tile)


def _write_pdf_page(pdf: PdfParser.PdfParser, index: int, page: Image.Image) -> None:
    # Flate เก็บขอบตัวอักษรและ QR คมชัด และบีบอัดพื้นที่สีเรียบของโพยได้ดี
    image_ref = pdf.write_obj(
        None, Type=PdfParser.PdfName("XObject"), Subtype=PdfParser.PdfName("Image"),
        Width=page.width, Height=page.height, BitsPerComponent=8,
        ColorSpace=PdfParser.PdfName("DeviceRGB"), Filter=PdfParser.PdfName("FlateDecode"),
        stream=zlib.compress(page.tobytes()),
    )
    width, height = page.width * 72 / DPI, page.height * 72 / DPI
    content = pdf.write_obj(None, stream=b"q %f 0 0 %f 0 0 cm /Seat Do Q\n" % (width, height))
    pdf.write_page(
        index, MediaBox=[0, 0, width, height], Contents=content,
        Resources=PdfParser.PdfDict(XObject=PdfParser.PdfDict(Seat=image_ref)),
    )


def build_pdf(event: dict, records: list[dict], palettes: list[dict],
              watermark: str | None = None, *, viewer_url: str | None = None) -> bytes:
    colors = _color_map(palettes)
    groups: dict[int, list[dict]] = {}
    for rec in records:
        groups.setdefault(rec["stand_id"], []).append(rec)
    ordered = [rec for group in groups.values() for rec in group] or [None]
    qr = _viewer_qr(viewer_url) if viewer_url else None
    tile = _watermark_tile(_single_line(watermark)) if watermark else None

    out = io.BytesIO()
    pdf = PdfParser.PdfParser(f=out, mode="w+b")
    try:
        pdf.start_writing()
        pdf.write_header()
        pdf.pages = [pdf.next_object_id(0) for _ in ordered]
        pdf.write_catalog()
        for index, rec in enumerate(ordered):
            with Image.new("RGB", (PAGE_W, PAGE_H), WHITE) as page:
                draw = ImageDraw.Draw(page)
                _draw_header(draw, event, rec, qr is not None)
                _draw_seat_page(draw, rec, colors)
                if tile is not None:
                    _apply_watermark(page, tile)
                if qr is not None:
                    qr_x = PAGE_W - MARGIN - QR_SIZE // 2
                    page.paste(qr, (qr_x - qr.width // 2, 32))
                    draw.text((qr_x, 196), "สแกนดูโพยสดของตัวเอง",
                              font=_font(17), fill=MUTED, anchor="mm")
                _write_pdf_page(pdf, index, page)
        pdf.write_xref_and_trailer()
        return out.getvalue()
    finally:
        pdf.close()
        if qr is not None:
            qr.close()
        if tile is not None:
            tile.close()


# ── badge PDF (A4 landscape, 1 badge/page) ──────────────────────────

def _badge_largest_font(
    text: str, max_width: int, max_height: int,
    max_size: int = 460, min_size: int = 72,
):
    """หา font ใหญ่สุดที่ข้อความยังพอดีทั้งกว้างและสูง (กัน 'สำรอง' ทะลุจอ)."""
    text = text or ""
    size = max_size
    while size > min_size:
        font = _font(size)
        bbox = font.getbbox(text)
        width = bbox[2] - bbox[0]
        height = bbox[3] - bbox[1]
        if width <= max_width and height <= max_height:
            return font
        size -= 8
    return _font(min_size)


def _draw_badge_page(draw: ImageDraw.ImageDraw, event: dict, badge: dict) -> None:
    margin = 40
    draw.rectangle(
        [margin, margin, BADGE_W - margin, BADGE_H - margin],
        outline=LINE, width=3,
    )

    header = " · ".join(
        str(part) for part in (
            event.get("name"), badge.get("level"), badge.get("room_code"),
        ) if part
    )
    draw.text(
        (BADGE_W // 2, 105), _single_line(header),
        font=_font(38), fill=MUTED, anchor="mm",
    )

    # ── ข้อความใหญ่ที่สุด: เลขที่นั่ง / 'สำรอง' / ชื่อฝ่าย ─────────
    max_w = BADGE_W - 2 * 120
    big = _single_line(str(badge.get("big_label") or "—"))
    big_font = _badge_largest_font(big, max_w, 430, max_size=460, min_size=80)
    if big_font.getlength(big) > max_w:
        big = _fit_text(draw, big, big_font, max_w)
    draw.text(
        (BADGE_W // 2, 500), big, font=big_font, fill=INK, anchor="mm",
    )

    # ── ชื่อ-นามสกุล ───────────────────────────────────────────────
    name = _single_line(str(badge.get("name") or "—"))
    name_font = _badge_largest_font(name, max_w, 130, max_size=96, min_size=48)
    if name_font.getlength(name) > max_w:
        name = _fit_text(draw, name, name_font, max_w)
    draw.text(
        (BADGE_W // 2, 830), name, font=name_font, fill=INK, anchor="mm",
    )

    # ── ชั้น · เลขที่ ──────────────────────────────────────────────
    parts = []
    if badge.get("room_code"):
        parts.append(f"ชั้น {badge['room_code']}")
    if badge.get("student_no") not in (None, ""):
        parts.append(f"เลขที่ {badge['student_no']}")
    details = " · ".join(parts) or "—"
    details_font = _badge_largest_font(details, max_w, 90, max_size=64, min_size=40)
    if details_font.getlength(details) > max_w:
        details = _fit_text(draw, details, details_font, max_w)
    draw.text(
        (BADGE_W // 2, 960), details, font=details_font, fill=INK, anchor="mm",
    )


def build_badge_pdf(
    event: dict, badges: list[dict], *, watermark: str | None = None,
) -> bytes:
    """สร้าง PDF ป้ายชื่อ A4 แนวนอน — 1 ป้าย = 1 หน้า (pure function)."""
    ordered = badges or []
    tile = _watermark_tile(_single_line(watermark)) if watermark else None

    out = io.BytesIO()
    pdf = PdfParser.PdfParser(f=out, mode="w+b")
    try:
        pdf.start_writing()
        pdf.write_header()
        pdf.pages = [pdf.next_object_id(0) for _ in ordered]
        pdf.write_catalog()
        for index, badge in enumerate(ordered):
            with Image.new("RGB", (BADGE_W, BADGE_H), WHITE) as page:
                draw = ImageDraw.Draw(page)
                _draw_badge_page(draw, event, badge)
                if tile is not None:
                    _apply_watermark(page, tile)
                _write_pdf_page(pdf, index, page)
        pdf.write_xref_and_trailer()
        return out.getvalue()
    finally:
        pdf.close()
        if tile is not None:
            tile.close()


# ── ZIP ─────────────────────────────────────────────────────────────

def _safe_filename(text: str) -> str:
    cleaned = re.sub(r"[^0-9A-Za-zก-๙._-]+", "-", text or "").strip("-")
    return cleaned or "stunt"


def _render_grid_png(stunt: dict, g: StandGeometry, colors: dict[int, dict], scale: int) -> bytes:
    width, height = g.grid_width, g.grid_height
    img = Image.new("RGB", (width * scale, height * scale), EMPTY_CELL)
    draw = ImageDraw.Draw(img)
    grid = _as_list(stunt.get("grid_data"))
    if len(grid) == width * height:
        for r in range(height):
            for c in range(width):
                value = grid[r * width + c]
                if value is None:
                    continue
                color = colors.get(int(value))
                if not color:
                    continue
                x0, y0 = c * scale, r * scale
                draw.rectangle([x0, y0, x0 + scale - 1, y0 + scale - 1], fill=_rgb(color["hex"]))
    out = io.BytesIO()
    img.save(out, format="PNG", optimize=True)
    return out.getvalue()


def build_zip(event: dict, stands: list[dict], palettes: list[dict],
              stunts: list[dict], records: list[dict], watermark: str | None = None) -> bytes:
    colors = _color_map(palettes)
    geom_by_stand = {int(s["id"]): _geometry(s) for s in stands}
    buf = io.BytesIO()

    manifest = {
        "event": {"slug": event.get("slug"), "name": event["name"],
                  "event_date": str(event.get("event_date") or "")},
        "generated": str(date.today()),
        "watermark": watermark or "-",
        "files": [],
        "colors": [
            {"id": cid, "code": c["code"], "name_th": c["name_th"], "hex": c["hex"]}
            for cid, c in sorted(colors.items())
        ],
    }

    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for index, stunt in enumerate(stunts, start=1):
            g = geom_by_stand.get(int(stunt["stand_id"]))
            if not g:
                continue
            scale = max(2, min(12, 1800 // max(1, g.grid_width)))
            code = _safe_filename(stunt["code"])

            side = str(stunt.get("side", "A")).lower()
            name = f"stunts/{index:02d}-{code}-{side}.png"
            zf.writestr(name, _render_grid_png(stunt, g, colors, scale))
            manifest["files"].append({
                "file": name, "code": stunt["code"], "title": stunt["title"],
                "side": side, "order_index": stunt.get("order_index", 0),
            })

        zf.writestr("seats.csv", build_csv(records, palettes))
        zf.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8"))
        zf.writestr("README.txt", (
            f"Pixel Stand — {event['name']}\n"
            f"สร้างเมื่อ {date.today().isoformat()}\n"
            f"ลายน้ำ: {watermark or '-'}\n\n"
            "stunts/*.png = ภาพกริดเต็มของแต่ละฉาก (ตามด้าน A/B)\n"
            "seats.csv   = ตารางรวมรายที่นั่ง (ด้าน, รหัสสีทุกช่อง, รหัสล็อกอิน)\n"
            "manifest.json = ลำดับฉาก + รายการสี\n"
        ).encode("utf-8"))

    return buf.getvalue()
