"""
🖨️ Export "แผ่นโค้ดสี" (sheet) — A4 4×4 = 16 ช่อง/หน้า + QR ตัวเดียวบนหัวแผ่น

เรนเดอร์เป็น **HTML → PDF ผ่าน Gotenberg (headless Chromium)** (แบบเดียวกับ
classroom-management) ไม่ใช้ Pillow `build_pdf` เดิม เพราะ:
- ฟอนต์ไทยซ้อนสระ/วรรณยุกต์ต้องอาศัย OpenType shaping (harfbuzz) ที่ Chromium มีในตัว
- จัด layout 4×4 + QR + รูปย่อกริดเป็น HTML/CSS ง่ายและคมกว่า

แต่ละช่อง = ฉาก (stunt) ที่ถูกติ๊ก "โค้ดหลัก" (`is_main=TRUE`) เท่านั้น:
รหัสฉาก + ชื่อ + รูปย่อกริดสีเต็ม (PNG data URI จาก `export_builders._render_grid_png`)

QR ชี้ไปที่ viewer ของ event: `{PUBLIC_WEB_ORIGIN}/e/{slug}`
"""
from __future__ import annotations

import base64
import html
import logging
from functools import lru_cache
from pathlib import Path

import httpx
import segno

from core.config import settings
from services.export_builders import _color_map, _geometry, _render_grid_png

logger = logging.getLogger("EXPORT_SHEET")

BACKEND_ROOT = Path(__file__).resolve().parent.parent
FONT_PATH = BACKEND_ROOT / "assets" / "fonts" / "NotoSansThai.ttf"

# Gotenberg 8: endpoint เดียว (multipart ฟิลด์ `files` ชื่อ index.html)
GOTENBERG_CONVERT_PATH = "/forms/chromium/convert/html"
_PAPER = {"paperWidth": "8.27", "paperHeight": "11.69"}  # A4 (นิ้ว)
_MARGINS = {"marginTop": "0", "marginBottom": "0", "marginLeft": "0", "marginRight": "0"}
_OPTS = {"printBackground": "true", "preferCssPageSize": "false"}

CELLS_PER_PAGE = 16  # 4 คอลัมน์ × 4 แถว
COLS = 4


class PdfRenderError(Exception):
    """เรียก Gotenberg ไม่สำเร็จ หรือเรนเดอร์ไม่ผ่าน"""


@lru_cache(maxsize=4)
def _font_data_uri(path: Path = FONT_PATH) -> str:
    """base64 data URI ของฟอนต์ — ใช้ฝังใน HTML ที่ส่งให้ Gotenberg."""
    if not path.is_file():
        logger.error("ไม่พบไฟล์ฟอนต์สำหรับ export: %s", path)
        raise PdfRenderError(f"ไม่พบฟอนต์ที่ใช้เรนเดอร์: {path.name}")
    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:font/ttf;base64,{encoded}"


def _esc(text) -> str:
    return html.escape(str(text or ""))


def _thumb_scale(grid_width: int) -> int:
    """scale ของ thumbnail — ขนาด ≤ ~240px กว้าง กัน PNG โตเกิน"""
    return max(1, min(6, 240 // max(1, grid_width)))


def _chunks(items: list, size: int):
    for i in range(0, len(items), size):
        yield items[i:i + size]


def _viewer_url(slug: str) -> str:
    origin = (settings.PUBLIC_WEB_ORIGIN or "").strip().rstrip("/")
    if origin:
        return f"{origin}/e/{slug}"
    logger.warning(
        "PUBLIC_WEB_ORIGIN ว่าง — QR จะเป็น relative path ใช้สแกนไม่ได้ กรุณาตั้งค่าใน .env"
    )
    return f"/e/{slug}"


def _cell_html(stunt: dict, colors: dict, geometry) -> str:
    png = _render_grid_png(stunt, geometry, colors, _thumb_scale(stunt.get("grid_width") or 1))
    thumb = base64.b64encode(png).decode("ascii")
    return (
        '<div class="cell">'
        f'<div class="code">{_esc(stunt["code"])}</div>'
        f'<div class="title">{_esc(stunt["title"])}</div>'
        '<div class="thumb">'
        f'<img alt="" src="data:image/png;base64,{thumb}" />'
        "</div></div>"
    )


def _css() -> str:
    return f"""
@page {{ size: A4; margin: 0; }}
* {{ box-sizing: border-box; }}
html, body {{ margin: 0; padding: 0; }}
body {{
  font-family: 'NotoSansThai', 'Anuphan', sans-serif;
  color: #1f2328;
  font-size: 9pt;
}}
@font-face {{
  font-family: 'NotoSansThai';
  src: url({_font_data_uri()}) format('truetype');
  font-weight: 400;
}}
.page {{
  width: 210mm; height: 297mm;
  padding: 9mm 10mm;
  display: flex; flex-direction: column;
  page-break-after: always;
}}
.page:last-child {{ page-break-after: auto; }}
.header {{ display: flex; align-items: center; gap: 6mm; padding-bottom: 5mm; }}
.header .titles {{ flex: 1; min-width: 0; }}
.header h1 {{ margin: 0; font-size: 16pt; }}
.header .sub {{ margin: 1mm 0 0; color: #5f6368; }}
.qr {{ width: 24mm; height: 24mm; flex: none; }}
.qr svg {{ width: 100%; height: 100%; display: block; }}
.grid {{
  flex: 1;
  display: grid;
  grid-template-columns: repeat({COLS}, 1fr);
  grid-template-rows: repeat({COLS}, 1fr);
  gap: 3mm;
}}
.cell {{
  border: 0.35mm solid #e7e7ea;
  border-radius: 2mm;
  padding: 2.5mm;
  display: flex; flex-direction: column;
  min-width: 0; min-height: 0;
  page-break-inside: avoid;
}}
.cell .code {{ font-size: 15pt; font-weight: 700; line-height: 1.1; }}
.cell .title {{ color: #5f6368; margin-top: 1mm; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
.cell .thumb {{ flex: 1; display: flex; align-items: center; justify-content: center; min-height: 0; margin-top: 2mm; }}
.cell .thumb img {{ max-width: 100%; max-height: 100%; object-fit: contain; }}
.empty {{ flex: 1; display: flex; align-items: center; justify-content: center; color: #5f6368; font-size: 12pt; }}
.footer {{ text-align: center; color: #9aa0a6; font-size: 7.5pt; padding-top: 2mm; }}
.watermark {{
  position: fixed; inset: 0; z-index: 9999; pointer-events: none;
  overflow: hidden; opacity: 0.075;
  display: flex; flex-wrap: wrap; align-content: space-around;
}}
.watermark span {{
  width: 33.33%; text-align: center; padding: 7mm 0;
  transform: rotate(-28deg); white-space: nowrap; font-size: 9pt;
}}
"""


def _watermark_html(text: str) -> str:
    if not text:
        return ""
    spans = "".join(f"<span>{_esc(text)}</span>" for _ in range(30))
    return f'<div class="watermark">{spans}</div>'


def build_sheet_html(event: dict, stands: list[dict], palettes: list[dict],
                     stunts: list[dict], base_url: str, watermark: str | None = None) -> str:
    """เรนเดอร์แผ่นโค้ดเป็น HTML ไฟล์เดียว (pure — เทสต์ได้โดยไม่ต้องมี Gotenberg)."""
    colors = _color_map(palettes)
    geom_by_stand = {int(s["id"]): _geometry(s) for s in stands}

    main_stunts = [s for s in stunts if s.get("is_main")]

    qr = segno.make_qr(base_url, error="m").svg_inline(scale=6)

    title = event.get("name") or ""
    header = (
        '<div class="header">'
        f'<div class="qr">{qr}</div>'
        '<div class="titles">'
        f'<h1>{_esc(title)}</h1>'
        f'<div class="sub">แผ่นโค้ดหลัก · {len(main_stunts)} ฉาก · สแกน QR เพื่อเข้าสู่ระบบ</div>'
        '</div></div>'
    )

    pages: list[str] = []
    if not main_stunts:
        body = '<div class="empty">ยังไม่มีโค้ดหลัก — ไปติ๊ก "โค้ดหลัก" ที่ฉากก่อน export</div>'
        pages.append(f'<div class="page">{header}{body}</div>')
    else:
        chunks = list(_chunks(main_stunts, CELLS_PER_PAGE))
        for idx, chunk in enumerate(chunks):
            cells = "".join(
                _cell_html(s, colors, geom_by_stand.get(int(s["stand_id"])))
                for s in chunk
                if int(s["stand_id"]) in geom_by_stand
            )
            page_header = header if idx == 0 else ""
            footer = f'<div class="footer">หน้า {idx + 1}/{len(chunks)}</div>' if len(chunks) > 1 else ""
            pages.append(f'<div class="page">{page_header}<div class="grid">{cells}</div>{footer}</div>')

    return (
        "<!doctype html><html lang=\"th\"><head><meta charset=\"utf-8\">"
        f"<title>แผ่นโค้ด — {_esc(title)}</title>"
        f"<style>{_css()}</style></head><body>{_watermark_html(watermark or '')}{''.join(pages)}</body></html>"
    )


async def html_to_pdf(
    html: str, *, timeout: float = 120.0,
    paper: tuple[str, str] | None = None,
) -> bytes:
    """POST HTML เข้า Gotenberg → คืน bytes ของ PDF.

    `paper` = (กว้าง, สูง) หน่วยนิ้ว · None = A4 แนวตั้ง (ค่าเดิมของแผ่นโค้ด)
    """
    url = f"{settings.GOTENBERG_URL.rstrip('/')}{GOTENBERG_CONVERT_PATH}"
    files = {"files": ("index.html", html.encode("utf-8"), "text/html")}
    data = {**_PAPER, **_MARGINS, **_OPTS}
    if paper is not None:
        data["paperWidth"], data["paperHeight"] = paper

    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.post(url, files=files, data=data)
    except httpx.HTTPError as e:
        logger.error("สร้างแผ่นโค้ดไม่สำเร็จ: ต่อ Gotenberg ไม่ได้ (url=%s): %s", url, e)
        raise PdfRenderError("สร้างแผ่นโค้ดไม่สำเร็จ — ต่อตัวเรนเดอร์ PDF ไม่ได้") from e

    if resp.status_code != 200:
        detail = resp.text[:500] if resp.text else "(ไม่มีรายละเอียด)"
        logger.error("สร้างแผ่นโค้ดไม่สำเร็จ: Gotenberg ตอบ %s — %s", resp.status_code, detail)
        raise PdfRenderError("สร้างแผ่นโค้ดไม่สำเร็จ")

    if not resp.content:
        raise PdfRenderError("สร้างแผ่นโค้ดไม่สำเร็จ")
    return resp.content


async def build_sheet(event: dict, stands: list[dict], palettes: list[dict],
                      stunts: list[dict], watermark: str | None = None) -> bytes:
    """entrypoint ที่ `exports_service._render` เรียก — คืน PDF bytes."""
    base_url = _viewer_url(event.get("slug") or "")
    page = build_sheet_html(event, stands, palettes, stunts, base_url, watermark)
    return await html_to_pdf(page)
