"""
🖨️ Print exports (A4, HTML → PDF ผ่าน Gotenberg)

- **ใบโค้ดรายคน** (`format="pdf"`): 1 คน/หน้า · 3 คอลัมน์ × 4 แถว = 12 โค้ด/หน้า
  การ์ดละ 1 โค้ด + ตารางสีย่อยของที่นั่งนั้น · ต่อคนเกิน 12 ขึ้นแผ่นใหม่
- **แผ่นรวมภาพโค้ด** (`format="sheet"`): 2 คอลัมน์ × 6 แถว = 12 โค้ด/หน้า
  การ์ดละ 1 โค้ด + ภาพอ้างอิง (reference image) หรือภาพกริดสีเป็น fallback
- **ใบโค้ดรายภาพ** (`format="scene_pdf"`): 3 คอลัมน์ × 4 แถว = 12 ที่นั่ง/หน้าต่อฉาก

ทำไมใช้ Gotenberg: ฟอนต์ไทยซ้อนสระ/วรรณยุกต์ต้องอาศัย OpenType shaping ที่ Chromium
มีในตัว · ใช้ HTML/CSS จัด layout ตรงตามต้นแบบได้ง่ายกว่า Pillow
PDF งานใหญ่แบ่ง chunk แล้วรวมไฟล์บน worker ด้วย qpdf
"""
from __future__ import annotations

import asyncio
import base64
import html
import io
import logging
import re
from collections.abc import Iterable, Iterator
from contextlib import suppress
from functools import lru_cache
from itertools import chain, islice
from pathlib import Path
from tempfile import TemporaryDirectory

import httpx
import segno
from PIL import Image

from core import media
from core.config import settings
from core.export_layout import EXPORT_CELLS_PER_PAGE, EXPORT_COLS, EXPORT_ROWS
from services.export_builders import _as_list, _color_map, _geometry, _render_grid_png, seat_records

logger = logging.getLogger("EXPORT_SHEET")

BACKEND_ROOT = Path(__file__).resolve().parent.parent
FONT_PATH = BACKEND_ROOT / "assets" / "fonts" / "NotoSansThai.ttf"
CHAKRA_PATH = BACKEND_ROOT / "assets" / "fonts" / "ChakraPetch-Bold.ttf"

# Gotenberg 8: HTML → PDF
GOTENBERG_CONVERT_PATH = "/forms/chromium/convert/html"
_PAPER = {"paperWidth": "8.27", "paperHeight": "11.69"}  # A4 (นิ้ว)
_MARGINS = {"marginTop": "0", "marginBottom": "0", "marginLeft": "0", "marginRight": "0"}
_OPTS = {"printBackground": "true", "preferCssPageSize": "false"}

# แผ่นรวมภาพใช้ 2×6 (คนละกริดกับใบโค้ดรายคน 3×4)
OVERVIEW_COLS = 2
OVERVIEW_ROWS = 6
OVERVIEW_CELLS_PER_PAGE = OVERVIEW_COLS * OVERVIEW_ROWS  # 12

# จำนวนหน้าต่อ Gotenberg request — คุมขนาด HTML/หน่วยความจำของ Chromium
INDIVIDUAL_PAGES_PER_CHUNK = 40
OVERVIEW_PAGES_PER_CHUNK = 12

MATRIX_MAX_MM = 41.0


class PdfRenderError(Exception):
    """เรียก Gotenberg ไม่สำเร็จ หรือเรนเดอร์ไม่ผ่าน"""


@lru_cache(maxsize=8)
def _font_data_uri(path: Path) -> str:
    """base64 data URI ของฟอนต์ — ใช้ฝังใน HTML ที่ส่งให้ Gotenberg."""
    if not path.is_file():
        logger.error("ไม่พบไฟล์ฟอนต์สำหรับ export: %s", path)
        raise PdfRenderError(f"ไม่พบฟอนต์ที่ใช้เรนเดอร์: {path.name}")
    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:font/ttf;base64,{encoded}"


def _esc(text) -> str:
    return html.escape(str(text or ""))


# ── HTML / CSS ──────────────────────────────────────────────────────

_CSS_TEMPLATE = """
@page { size: A4 portrait; margin: 0; }
* { box-sizing: border-box; }
html, body { margin: 0; padding: 0; background: #ffffff; }
body {
  font-family: 'NotoSansThai', sans-serif;
  color: #141c24;
  font-size: 9pt;
  -webkit-print-color-adjust: exact;
  print-color-adjust: exact;
}
@font-face {
  font-family: 'NotoSansThai';
  src: url(__NOTO__) format('truetype');
  font-weight: 400;
}
@font-face {
  font-family: 'ChakraPetch';
  src: url(__CHAKRA__) format('truetype');
  font-weight: 700;
}
.page {
  position: relative;
  width: 210mm;
  height: 297mm;
  padding: 10mm 9mm 8.5mm;
  background: #ffffff;
  display: flex;
  flex-direction: column;
  gap: 2.8mm;
  overflow: hidden;
  page-break-after: always;
  break-after: page;
}
.page:last-child { page-break-after: auto; break-after: auto; }
.page::before {
  content: "";
  position: absolute;
  top: 0;
  left: 0;
  right: 0;
  height: 2mm;
  background: linear-gradient(to right, #8b2635 0 36mm, #172c40 36mm 100%);
}
.head {
  display: flex;
  justify-content: space-between;
  align-items: stretch;
  border-bottom: 1.2pt solid #141c24;
  padding-bottom: 3mm;
  min-height: 25.5mm;
  gap: 4.5mm;
  flex: none;
}
.head-main {
  display: flex;
  flex-direction: column;
  justify-content: center;
  min-width: 0;
  flex: 1;
}
.brand {
  display: inline-flex;
  align-items: center;
  gap: 1.5mm;
  font-family: 'ChakraPetch', 'NotoSansThai', sans-serif;
  font-size: 7.5pt;
  letter-spacing: 0.14em;
  font-weight: 700;
  color: #8b2635;
  text-transform: uppercase;
}
.brand::before {
  content: "";
  width: 1.8mm;
  height: 1.8mm;
  background: #8b2635;
  border-radius: 0.35mm;
  display: inline-block;
}
.doc-title {
  font-size: 18.5pt;
  font-weight: 700;
  line-height: 1.2;
  letter-spacing: -0.015em;
  margin: 0.8mm 0 0.6mm;
  color: #141c24;
}
.sub {
  font-size: 8.8pt;
  color: #5a6674;
  line-height: 1.3;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.holder {
  display: inline-flex;
  align-items: baseline;
  gap: 1.5mm;
  margin-top: 1.4mm;
  font-size: 10pt;
  line-height: 1.3;
  min-width: 0;
}
.holder-label { font-size: 8pt; font-weight: 600; color: #5a6674; flex: none; }
.holder-name {
  font-weight: 700;
  color: #141c24;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.head-right { display: flex; align-items: center; gap: 3.5mm; flex: none; }
.seat { display: flex; align-items: center; gap: 3.2mm; white-space: nowrap; }
.seat-box {
  min-width: 29mm;
  border: 1.1pt solid #172c40;
  border-radius: 2mm;
  overflow: hidden;
  text-align: center;
  background: #ffffff;
}
.seat-box small {
  display: block;
  background: #172c40;
  color: #ffffff;
  font-size: 6.8pt;
  font-weight: 700;
  letter-spacing: 0.03em;
  padding: 0.9mm 3mm;
  line-height: 1.2;
}
.seat-box strong {
  display: block;
  font-family: 'ChakraPetch', 'NotoSansThai', sans-serif;
  font-size: 22pt;
  font-weight: 700;
  line-height: 1.15;
  letter-spacing: -0.02em;
  padding: 1.4mm 3.5mm 1.6mm;
  color: #141c24;
  white-space: nowrap;
}
.meta {
  display: flex;
  flex-direction: column;
  gap: 0.8mm;
  font-size: 8.5pt;
  line-height: 1.35;
  color: #141c24;
  padding-left: 2.5mm;
  border-left: 0.6pt solid #cfd7e0;
  max-width: 44mm;
}
.meta span { display: block; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.meta .muted { color: #5a6674; }
.qr { width: 23mm; text-align: center; flex: none; }
.qrbox {
  width: 20mm;
  height: 20mm;
  margin: 0 auto;
  border: 0.9pt dashed #9ba6b4;
  border-radius: 1.4mm;
  background: #f5f7fa;
  display: grid;
  place-items: center;
  overflow: hidden;
}
.qrbox svg { width: 100%; height: 100%; display: block; }
.qrbox.qr-empty {
  font-family: 'ChakraPetch', sans-serif;
  font-size: 7.5pt;
  font-weight: 700;
  color: #5a6674;
  letter-spacing: 0.05em;
}
.qr small {
  display: block;
  font-size: 6.6pt;
  line-height: 1.25;
  color: #5a6674;
  margin-top: 1mm;
}
.hint {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 3mm;
  padding: 1.4mm 2.8mm;
  background: #f5f7fa;
  border: 0.6pt solid #e6ebf1;
  border-radius: 1.5mm;
  font-size: 7.8pt;
  color: #5a6674;
  line-height: 1.3;
  flex: none;
}
.hint-steps { display: flex; align-items: center; gap: 1.6mm; flex-wrap: wrap; }
.hint-steps b { color: #172c40; font-weight: 700; }
.hint-sep { color: #a0abb8; }
.hint-legend {
  display: inline-flex;
  align-items: center;
  gap: 2.2mm;
  white-space: nowrap;
  font-weight: 600;
  color: #141c24;
}
.legend-chip {
  display: inline-flex;
  align-items: center;
  padding: 0.35mm 1.5mm;
  border-radius: 0.9mm;
  font-size: 7pt;
  font-weight: 700;
  line-height: 1.2;
  border: 0.8pt solid #172c40;
}
.legend-chip.a { background: #ffffff; color: #172c40; }
.legend-chip.b { background: #172c40; color: #ffffff; }
.codegrid {
  flex: 1;
  min-height: 0;
  display: grid;
  grid-template-columns: repeat(__COLS__, minmax(0, 1fr));
  grid-template-rows: repeat(__ROWS__, minmax(0, 1fr));
  gap: 2.6mm 2.8mm;
}
.cue {
  border: 0.7pt solid #cfd7e0;
  border-radius: 2mm;
  background: #ffffff;
  display: flex;
  flex-direction: column;
  padding: 1.6mm 2mm 1.8mm;
  min-height: 0;
  overflow: hidden;
}
.cuehead {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 1.5mm;
  flex: none;
  min-height: 5.2mm;
}
.cuetitle {
  font-weight: 700;
  font-size: 11.2pt;
  line-height: 1.15;
  color: #141c24;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.scene-seat-label { font-size: 8pt; }
.side {
  font-size: 8pt;
  font-weight: 700;
  white-space: nowrap;
  padding: 0.55mm 1.7mm;
  border-radius: 1mm;
  border: 0.95pt solid #172c40;
  line-height: 1.15;
  flex: none;
}
.side.a { background: #ffffff; color: #172c40; }
.side.b { background: #172c40; color: #ffffff; }
.description {
  flex: none;
  font-size: 7.4pt;
  color: #5a6674;
  line-height: 1.25;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  padding-bottom: 1.1mm;
  margin: 0.35mm 0 1.2mm;
  border-bottom: 0.45pt solid #e6ebf1;
}
.matrix-wrap {
  align-self: center;
  padding: 0.5mm;
  border: 0.6pt solid #c4cdd7;
  border-radius: 1.1mm;
  background: #ffffff;
  margin-top: auto;
  margin-bottom: auto;
}
.matrix { display: grid; gap: 0.34mm; }
.cell {
  display: grid;
  place-items: center;
  font-family: 'ChakraPetch', 'NotoSansThai', sans-serif;
  font-weight: 700;
  line-height: 1;
  letter-spacing: -0.04em;
  border: 0.35pt solid rgba(0, 0, 0, 0.14);
  border-radius: 0.4mm;
  overflow: hidden;
}
.matrix-empty { align-self: center; margin: auto; font-size: 7.8pt; color: #5a6674; }
.overviewgrid {
  flex: 1;
  min-height: 0;
  display: grid;
  grid-template-columns: repeat(__OVERVIEW_COLS__, minmax(0, 1fr));
  grid-template-rows: repeat(__OVERVIEW_ROWS__, minmax(0, 1fr));
  gap: 2.4mm 3mm;
}
.overviewcue {
  border: 0.7pt solid #cfd7e0;
  border-radius: 2mm;
  background: #ffffff;
  padding: 1.6mm 2.2mm 1.8mm;
  display: flex;
  flex-direction: column;
  min-height: 0;
  overflow: hidden;
}
.preview-slot {
  flex: 1;
  min-height: 0;
  border: 0.75pt dashed #bcc6d2;
  border-radius: 1.2mm;
  background: repeating-linear-gradient(
    -45deg, #fafbfd, #fafbfd 2.2mm, #f3f6fa 2.2mm, #f3f6fa 4.4mm
  );
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 1mm;
}
.preview-slot img { max-width: 100%; max-height: 100%; object-fit: contain; display: block; }
.preview-slot .placeholder {
  font-size: 7.8pt;
  font-weight: 700;
  color: #5a6674;
  text-align: center;
}
.foot {
  border-top: 0.7pt solid #cfd7e0;
  padding-top: 1.8mm;
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 3mm;
  font-size: 7.8pt;
  color: #5a6674;
  flex: none;
}
.foot-left { min-width: 0; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.page-no { font-weight: 700; color: #141c24; white-space: nowrap; }
.empty {
  flex: 1;
  display: flex;
  align-items: center;
  justify-content: center;
  color: #5a6674;
  font-size: 12pt;
}
"""


def _gray_hex(match: re.Match[str]) -> str:
    r, g, b = bytes.fromhex(match[0][1:])
    gray = round(0.2126 * r + 0.7152 * g + 0.0722 * b)
    return "#" + f"{gray:02x}" * 3


@lru_cache(maxsize=2)
def _css(monochrome: bool = False) -> str:
    css = _CSS_TEMPLATE
    if monochrome:
        css = re.sub(r"#[0-9a-fA-F]{6}\b", _gray_hex, css)
        css += ".cell { border-color: #000000; }"
    return (
        css
        .replace("__NOTO__", _font_data_uri(FONT_PATH))
        .replace("__CHAKRA__", _font_data_uri(CHAKRA_PATH))
        .replace("__COLS__", str(EXPORT_COLS))
        .replace("__ROWS__", str(EXPORT_ROWS))
        .replace("__OVERVIEW_COLS__", str(OVERVIEW_COLS))
        .replace("__OVERVIEW_ROWS__", str(OVERVIEW_ROWS))
    )


def _html_doc(title: str, pages: list[str], monochrome: bool = False) -> str:
    return (
        '<!doctype html><html lang="th"><head><meta charset="utf-8">'
        f"<title>{_esc(title)}</title><style>{_css(monochrome)}</style></head>"
        f"<body>{''.join(pages)}</body></html>"
    )


# ── shared page pieces ──────────────────────────────────────────────

def _qr_html(viewer_url: str | None) -> str:
    if not viewer_url:
        return '<div class="qrbox qr-empty">QR</div><small>ยังไม่ได้ตั้งค่าโดเมน</small>'
    # omitsize → ใส่ viewBox ให้ CSS ย่อ/ขยาย QR ภายในกรอบได้
    svg = segno.make_qr(viewer_url, error="m").svg_inline(scale=6, omitsize=True)
    return f'<div class="qrbox">{svg}</div><small>สแกนดูโพยสด</small>'


def _side_class(side: str) -> str:
    return "b" if str(side).upper() == "B" else "a"


def _side_badge(side: str) -> str:
    label = _esc(str(side or "A").upper())
    return f'<div class="side {_side_class(side)}">หน้า {label}</div>'


def _big_seat_label(rec: dict) -> str:
    row = str(rec.get("row_label") or "").strip()
    seat = str(rec.get("seat_label") or "").strip()
    if seat.isdigit() and len(seat) < 2:
        seat = seat.zfill(2)
    return f"{row}-{seat}" if row else seat


def _footer(event: dict, page_no: int, page_total: int) -> str:
    left = _esc(event.get("name") or "Pixel Stand")
    if event.get("event_date"):
        left += f" · {_esc(event['event_date'])}"
    return (
        '<footer class="foot">'
        f'<span class="foot-left">{left}</span>'
        f'<span class="page-no">แผ่น {page_no} / {page_total}</span>'
        "</footer>"
    )


def _individual_header(
    event: dict, rec: dict | None, qr_html: str, page_no: int, page_total: int,
) -> str:
    main = (
        '<div class="head-main">'
        '<div class="brand">PIRIVOICE / PIXEL</div>'
        '<div class="doc-title">ใบโค้ดแปรอักษร</div>'
        f'<div class="sub">{_esc(event.get("name"))}</div>'
    )
    if rec:
        holder = _esc((rec.get("student_name") or "").strip() or "ยังไม่ระบุชื่อ")
        main += (
            '<div class="holder"><span class="holder-label">ผู้ถือแผ่น:</span>'
            f'<span class="holder-name">{holder}</span></div>'
        )
    main += "</div>"

    if rec:
        meta = (
            '<div class="seat">'
            '<div class="seat-box"><small>ตำแหน่งของคุณ</small>'
            f"<strong>{_esc(_big_seat_label(rec))}</strong></div>"
            '<div class="meta">'
            f"<span><b>แถว {_esc(rec.get('row_label'))}</b> · ที่นั่ง {_esc(rec.get('seat_label'))}</span>"
            f'<span class="muted">{_esc(rec.get("stand_name"))}</span>'
            f'<span class="muted">แผ่น {page_no} / {page_total}</span>'
            "</div></div>"
        )
    else:
        meta = '<div class="meta"><span class="muted">ไม่มีข้อมูลที่นั่ง</span></div>'

    return f'<header class="head">{main}<div class="head-right">{meta}<div class="qr">{qr_html}</div></div></header>'


def _overview_header(
    event: dict, qr_html: str, page_no: int, page_total: int,
    total: int, shown: int,
) -> str:
    main = (
        '<div class="head-main">'
        '<div class="brand">PIRIVOICE / PIXEL</div>'
        '<div class="doc-title">แผ่นรวมภาพโค้ด</div>'
        f'<div class="sub">{_esc(event.get("name"))}</div>'
        "</div>"
    )
    meta = (
        '<div class="meta">'
        f"<span><b>{total} โค้ดทั้งหมด</b></span>"
        f'<span class="muted">แสดง {shown} โค้ดในหน้านี้</span>'
        f'<span class="muted">แผ่น {page_no} / {page_total}</span>'
        "</div>"
    )
    return f'<header class="head">{main}<div class="head-right">{meta}<div class="qr">{qr_html}</div></div></header>'


def _individual_hint(rows: int, cols: int) -> str:
    return (
        '<div class="hint">'
        '<div class="hint-steps"><b>วิธีดู:</b>'
        "<span>1. ดูชื่อภาพ</span><span class=\"hint-sep\">›</span>"
        "<span>2. ตรวจหน้าแผ่น</span><span class=\"hint-sep\">›</span>"
        f"<span>3. จัดรหัสตามตาราง {rows} × {cols}</span></div>"
        '<div class="hint-legend">'
        '<span class="legend-chip a">หน้า A</span>'
        '<span class="legend-chip b">หน้า B</span>'
        "</div></div>"
    )


def _overview_hint() -> str:
    return (
        '<div class="hint">'
        '<div class="hint-steps"><b>คำแนะนำ:</b>'
        "<span>ใช้สำหรับอ้างอิงลำดับชื่อโค้ดคู่กับภาพบนแสตนด์</span></div>"
        f'<div class="hint-legend">{OVERVIEW_CELLS_PER_PAGE} ช่องภาพ · สัดส่วน 3.61 : 1</div>'
        "</div>"
    )


# ── individual code sheet ───────────────────────────────────────────

def _css_color(value: str | None, fallback: str) -> str:
    raw = (value or "").lstrip("#")
    if len(raw) != 6:
        return fallback
    try:
        int(raw, 16)
    except ValueError:
        return fallback
    return f"#{raw.upper()}"


def _contrast_ink(hex_color: str) -> str:
    raw = hex_color.lstrip("#")
    try:
        r, g, b = (int(raw[i:i + 2], 16) / 255 for i in (0, 2, 4))
    except (ValueError, IndexError):
        return "#141C24"

    def linear(channel: float) -> float:
        return channel / 12.92 if channel <= 0.04045 else ((channel + 0.055) / 1.055) ** 2.4

    luminance = 0.2126 * linear(r) + 0.7152 * linear(g) + 0.0722 * linear(b)
    return "#000000" if luminance >= 0.179 else "#FFFFFF"


def _matrix_html(plate, colors: dict[int, dict], rows: int, cols: int, monochrome: bool) -> str:
    if not plate:
        return '<div class="matrix-empty">ยังไม่มีตารางสี</div>'

    max_dim = max(1, rows, cols)
    cell_mm = MATRIX_MAX_MM / max_dim
    width_mm, height_mm = cell_mm * cols, cell_mm * rows
    base_font_pt = max(3.5, min(18.0, cell_mm * 1.34))
    inner_mm = max(1.0, cell_mm - 1.0)
    style = (
        f"width:{width_mm:.2f}mm;height:{height_mm:.2f}mm;"
        f"grid-template-columns:repeat({cols},1fr);"
        f"grid-template-rows:repeat({rows},1fr);"
    )
    cells: list[str] = []
    for row in plate:
        for value in row:
            if value is None:
                empty_fill, empty_ink = ("#FFFFFF", "#000000") if monochrome else ("#E2E8F0", "#5F6368")
                cells.append(f'<div class="cell" style="background:{empty_fill};color:{empty_ink}">—</div>')
                continue
            color = colors.get(int(value))
            if monochrome:
                fill, ink = "#FFFFFF", "#000000"
            else:
                fill = _css_color((color or {}).get("hex"), "#E2E8F0")
                ink = _contrast_ink(fill)
            label_text = str((color or {}).get("code") or value)
            label = _esc(label_text)
            # ย่อฟอนต์ให้รหัสยาว ๆ พอดีช่อง ไม่ถูก overflow ตัดหาย
            fit_pt = (inner_mm * 2.8346) / max(1.0, 0.62 * len(label_text))
            font_pt = max(3.5, min(base_font_pt, fit_pt))
            cells.append(
                f'<div class="cell" style="background:{fill};color:{ink};'
                f'font-size:{font_pt:.2f}pt">{label}</div>'
            )
    return (
        '<div class="matrix-wrap">'
        f'<div class="matrix" style="{style}">{"".join(cells)}</div>'
        "</div>"
    )


def _cue_card(cue: dict, colors: dict[int, dict], rows: int, cols: int, monochrome: bool) -> str:
    code = _esc(cue.get("code") or "—")
    title = _esc(cue.get("title") or "")
    return (
        '<article class="cue">'
        f'<div class="cuehead"><div class="cuetitle">{code}</div>'
        f'{_side_badge(cue.get("side") or "A")}</div>'
        f'<div class="description">{title}</div>'
        f'{_matrix_html(cue.get("plate"), colors, rows, cols, monochrome)}'
        "</article>"
    )


def _individual_page(
    event: dict,
    rec: dict | None,
    cues: list[dict],
    colors: dict[int, dict],
    qr_html: str,
    header_page: int,
    header_total: int,
    footer_page: int,
    footer_total: int,
    monochrome: bool,
) -> str:
    header = _individual_header(event, rec, qr_html, header_page, header_total)
    if rec is None:
        hint = ""
        body = '<div class="empty">ยังไม่มีที่นั่งสำหรับส่งออก</div>'
    else:
        rows = max(1, int(rec.get("sub_rows") or 1))
        cols = max(1, int(rec.get("sub_cols") or 1))
        hint = _individual_hint(rows, cols)
        if cues:
            body = (
                '<div class="codegrid">'
                + "".join(_cue_card(cue, colors, rows, cols, monochrome) for cue in cues)
                + "</div>"
            )
        else:
            body = '<div class="empty">ยังไม่มีโค้ดสำหรับโพยนี้</div>'
    return (
        f'<section class="page">{header}{hint}{body}'
        f"{_footer(event, footer_page, footer_total)}</section>"
    )


def _individual_pages(
    event: dict, records: list[dict], palettes: list[dict], viewer_url: str | None,
    monochrome: bool,
) -> tuple[str, list[str]]:
    colors = _color_map(palettes)
    qr_html = _qr_html(viewer_url)
    specs: list[tuple[dict | None, list[dict], int, int]] = []

    if not records:
        specs.append((None, [], 1, 1))
    else:
        for rec in records:
            cues = rec.get("cues") or []
            if not cues:
                specs.append((rec, [], 1, 1))
                continue
            chunks = [
                cues[i:i + EXPORT_CELLS_PER_PAGE]
                for i in range(0, len(cues), EXPORT_CELLS_PER_PAGE)
            ]
            for page_no, chunk in enumerate(chunks, 1):
                specs.append((rec, chunk, page_no, len(chunks)))

    total = len(specs)
    pages = [
        _individual_page(event, rec, cues, colors, qr_html, page_no, page_total, index, total, monochrome)
        for index, (rec, cues, page_no, page_total) in enumerate(specs, 1)
    ]
    return f"ใบโค้ดแปรอักษร — {event.get('name') or ''}", pages


def build_individual_html(
    event: dict, records: list[dict], palettes: list[dict], base_url: str | None,
    *, monochrome: bool = False,
) -> str:
    """HTML ใบโค้ดรายคนทั้งชุด (pure — เทสต์ได้โดยไม่ต้องมี Gotenberg)."""
    title, pages = _individual_pages(event, records, palettes, base_url, monochrome)
    return _html_doc(title, pages, monochrome)


# ── per-scene code sheet ────────────────────────────────────────────

def _scene_card(rec: dict, colors: dict[int, dict]) -> str:
    return (
        '<article class="cue">'
        f'<div class="cuehead"><div class="cuetitle scene-seat-label">{_esc(_big_seat_label(rec))}</div></div>'
        f'{_matrix_html(rec["cues"][0]["plate"], colors, rec["sub_rows"], rec["sub_cols"], False)}'
        '</article>'
    )


def _scene_pages(
    event: dict, stands: list[dict], palettes: list[dict], stunts: list[dict], rosters: list[dict],
) -> Iterator[str]:
    colors = _color_map(palettes)
    stands_by_id = {stand["id"]: stand for stand in stands}
    for stunt in stunts:
        stand = stands_by_id[stunt["stand_id"]]
        records = seat_records(event, [stand], palettes, [stunt], rosters, assigned_only=True)
        total = max(1, (len(records) + EXPORT_CELLS_PER_PAGE - 1) // EXPORT_CELLS_PER_PAGE)
        header = (
            '<header class="head"><div class="head-main">'
            '<div class="brand">PIRIVOICE / PIXEL</div>'
            f'<div class="doc-title">ใบโค้ดรายภาพ · {_esc(stunt["code"])}</div>'
            f'<div class="sub">{_esc(stunt["title"])} · {_esc(stand["name"])}</div>'
            '</div><div class="head-right">'
            f'{_side_badge(stunt.get("side") or "A")}</div></header>'
        )
        for index in range(total):
            start = index * EXPORT_CELLS_PER_PAGE
            if records:
                cards = "".join(_scene_card(rec, colors) for rec in records[start:start + EXPORT_CELLS_PER_PAGE])
                body = f'<div class="codegrid">{cards}</div>'
            else:
                body = '<div class="empty">ยังไม่มีที่นั่งที่ลงชื่อสำหรับฉากนี้</div>'
            yield f'<section class="page">{header}{body}{_footer(event, index + 1, total)}</section>'


# ── overview sheet ──────────────────────────────────────────────────

def _selected_stunts(stunts: list[dict], stunt_ids: list[int] | None) -> list[dict]:
    """โค้ดที่จะพิมพ์ — ตามลำดับ id ที่ผู้ใช้จัด หรือ fallback is_main สำหรับ job เก่า."""
    if stunt_ids is None:
        return [s for s in stunts if s.get("is_main")]
    by_id = {int(s["id"]): s for s in stunts}
    return [by_id[int(sid)] for sid in stunt_ids if int(sid) in by_id]


def _reference_data_uri(path: str) -> str | None:
    try:
        with Image.open(media.resolve_relative(path)) as src:
            src.load()
            if src.mode in ("RGBA", "LA") or (
                src.mode == "P" and "transparency" in src.info
            ):
                rgba = src.convert("RGBA")
                canvas = Image.new("RGB", rgba.size, (255, 255, 255))
                canvas.paste(rgba, mask=rgba.split()[-1])
                img = canvas
            else:
                img = src.convert("RGB")
        img.thumbnail((900, 900), Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=82, optimize=True)
        return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode("ascii")
    except Exception as exc:  # noqa: BLE001 — ภาพหายต้องไม่ทำให้ export ล้ม
        logger.warning("อ่าน reference image ไม่ได้ (%s): %s", path, exc)
        return None


def _stunt_image_uri(stunt: dict, colors: dict[int, dict], geometry) -> str | None:
    ref = stunt.get("reference_image_path")
    if ref:
        uri = _reference_data_uri(ref)
        if uri:
            return uri
    if geometry is not None:
        grid = _as_list(stunt.get("grid_data"))
        if len(grid) == geometry.grid_width * geometry.grid_height:
            scale = max(2, min(300, 1200 // max(1, geometry.grid_width)))
            png = _render_grid_png(stunt, geometry, colors, scale)
            return "data:image/png;base64," + base64.b64encode(png).decode("ascii")
    return None


def _overview_card(stunt: dict, image_uri: str | None) -> str:
    code = _esc(stunt.get("code") or "—")
    title = _esc(stunt.get("title") or "")
    if image_uri:
        preview = f'<img alt="" src="{image_uri}" />'
    else:
        preview = '<span class="placeholder">ไม่มีภาพอ้างอิง</span>'
    return (
        '<article class="overviewcue">'
        f'<div class="cuehead"><div class="cuetitle">{code}</div>'
        f'{_side_badge(stunt.get("side") or "A")}</div>'
        f'<div class="description">{title}</div>'
        f'<div class="preview-slot">{preview}</div>'
        "</article>"
    )


def _overview_pages(
    event: dict, stands: list[dict], palettes: list[dict], stunts: list[dict],
    viewer_url: str | None, stunt_ids: list[int] | None,
) -> tuple[str, list[str]]:
    colors = _color_map(palettes)
    geom_by_stand = {int(s["id"]): _geometry(s) for s in stands}
    selected = _selected_stunts(stunts, stunt_ids)
    qr_html = _qr_html(viewer_url)
    title = f"แผ่นรวมภาพโค้ด — {event.get('name') or ''}"

    if not selected:
        page = (
            f'<section class="page">{_overview_header(event, qr_html, 1, 1, 0, 0)}'
            f"{_overview_hint()}"
            '<div class="empty">ยังไม่ได้เลือกโค้ด — '
            'กลับไปเลือกโค้ดหรือติ๊ก "โค้ดหลัก" ที่ฉากก่อน export</div>'
            f"{_footer(event, 1, 1)}</section>"
        )
        return title, [page]

    chunks = [
        selected[i:i + OVERVIEW_CELLS_PER_PAGE]
        for i in range(0, len(selected), OVERVIEW_CELLS_PER_PAGE)
    ]
    pages: list[str] = []
    for page_no, chunk in enumerate(chunks, 1):
        cards = []
        for stunt in chunk:
            geometry = geom_by_stand.get(int(stunt["stand_id"]))
            cards.append(_overview_card(stunt, _stunt_image_uri(stunt, colors, geometry)))
        pages.append(
            f'<section class="page">'
            f"{_overview_header(event, qr_html, page_no, len(chunks), len(selected), len(chunk))}"
            f"{_overview_hint()}"
            f'<div class="overviewgrid">{"".join(cards)}</div>'
            f"{_footer(event, page_no, len(chunks))}"
            "</section>"
        )
    return title, pages


def build_overview_html(
    event: dict, stands: list[dict], palettes: list[dict], stunts: list[dict],
    base_url: str | None, stunt_ids: list[int] | None = None,
) -> str:
    """HTML แผ่นรวมภาพทั้งชุด (pure — เทสต์ได้โดยไม่ต้องมี Gotenberg)."""
    title, pages = _overview_pages(event, stands, palettes, stunts, base_url, stunt_ids)
    return _html_doc(title, pages)


# ── Gotenberg ───────────────────────────────────────────────────────

async def html_to_pdf(
    html: str, *, timeout: float = 120.0,
    paper: tuple[str, str] | None = None,
) -> bytes:
    """POST HTML เข้า Gotenberg → คืน bytes ของ PDF."""
    url = f"{settings.GOTENBERG_URL.rstrip('/')}{GOTENBERG_CONVERT_PATH}"
    files = {"files": ("index.html", html.encode("utf-8"), "text/html")}
    data = {**_PAPER, **_MARGINS, **_OPTS}
    if paper is not None:
        data["paperWidth"], data["paperHeight"] = paper

    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.post(url, files=files, data=data)
    except httpx.HTTPError as e:
        logger.error("สร้าง PDF ไม่สำเร็จ: ต่อ Gotenberg ไม่ได้ (url=%s): %s", url, e)
        raise PdfRenderError("สร้าง PDF ไม่สำเร็จ — ต่อตัวเรนเดอร์ PDF ไม่ได้") from e

    if resp.status_code != 200:
        detail = resp.text[:500] if resp.text else "(ไม่มีรายละเอียด)"
        logger.error("สร้าง PDF ไม่สำเร็จ: Gotenberg ตอบ %s — %s", resp.status_code, detail)
        raise PdfRenderError("สร้าง PDF ไม่สำเร็จ")

    if not resp.content:
        raise PdfRenderError("สร้าง PDF ไม่สำเร็จ")
    return resp.content


async def _merge_pdf_files(parts: list[Path], output: Path) -> None:
    """รวมไฟล์ตามลำดับโดยให้ qpdf อ่านและเขียนบนดิสก์."""
    try:
        process = await asyncio.create_subprocess_exec(
            "qpdf", "--empty", "--pages", *parts, "--", output,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.PIPE,
        )
    except OSError as exc:
        logger.exception("ไม่สามารถเริ่ม qpdf ได้")
        raise PdfRenderError("เริ่มตัวรวมไฟล์ PDF ไม่สำเร็จ") from exc

    try:
        _, stderr = await process.communicate()
    except asyncio.CancelledError:
        with suppress(ProcessLookupError):
            process.kill()
        await process.wait()
        raise

    if process.returncode != 0:
        logger.error(
            "qpdf รวม %d ไฟล์ไม่สำเร็จ (exit %s): %s",
            len(parts), process.returncode, stderr.decode(errors="replace")[:1000],
        )
        raise PdfRenderError("รวมไฟล์ PDF ไม่สำเร็จ")


async def _render_pages(
    title: str, pages: Iterable[str], chunk_size: int, output: Path, *, monochrome: bool = False,
) -> None:
    pages = iter(pages)
    first = list(islice(pages, chunk_size))
    next_page = next(pages, None)
    if next_page is None:
        output.write_bytes(await html_to_pdf(_html_doc(title, first, monochrome)))
        return

    remaining = chain((next_page,), pages)
    with TemporaryDirectory(prefix="pixelstand-pdf-") as tmp:
        parts: list[Path] = []
        chunk = first
        while chunk:
            part = Path(tmp) / f"part-{len(parts) + 1:04d}.pdf"
            document = _html_doc(title, chunk, monochrome)
            part.write_bytes(await html_to_pdf(document))
            parts.append(part)
            chunk = list(islice(remaining, chunk_size))

        await _merge_pdf_files(parts, output)


# ── entrypoints ที่ exports_service เรียก ───────────────────────────

async def build_individual_pdf(
    event: dict, records: list[dict], palettes: list[dict],
    viewer_url: str | None = None, *, output: Path, monochrome: bool = False,
) -> None:
    """entrypoint `format="pdf"` — ใบโค้ดรายคน (หลายแผ่นต่อคนได้)."""
    title, pages = _individual_pages(event, records, palettes, viewer_url, monochrome)
    await _render_pages(title, pages, INDIVIDUAL_PAGES_PER_CHUNK, output, monochrome=monochrome)


async def build_overview_pdf(
    event: dict, stands: list[dict], palettes: list[dict], stunts: list[dict],
    viewer_url: str | None = None, stunt_ids: list[int] | None = None, *, output: Path,
) -> None:
    """entrypoint `format="sheet"` — แผ่นรวมภาพโค้ด (12 โค้ด/หน้า)."""
    title, pages = _overview_pages(event, stands, palettes, stunts, viewer_url, stunt_ids)
    await _render_pages(title, pages, OVERVIEW_PAGES_PER_CHUNK, output)


async def build_scene_pdf(
    event: dict, stands: list[dict], palettes: list[dict], stunts: list[dict], rosters: list[dict],
    *, output: Path,
) -> None:
    title = f"ใบโค้ดรายภาพ — {event['name']}"
    await _render_pages(title, _scene_pages(event, stands, palettes, stunts, rosters),
                        INDIVIDUAL_PAGES_PER_CHUNK, output)
