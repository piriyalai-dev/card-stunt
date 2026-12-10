"""🎨 Pixel art engine + งานศิลป์ static ของป้ายชื่อ Pixel Crew

พอร์ตมาจาก HTML template ที่ผู้ใช้ให้ (PixelBuffer + draw* ของ JS) เพื่อให้ backend
สร้าง SVG ได้เองโดยไม่ต้องใช้ JavaScript ในเอกสารที่ส่งให้ Gotenberg

- ทุกฟังก์ชันเป็น pure และ cache ผลลัพธ์ (ภาพคงที่ทั้งไฟล์)
- ภาพ static ถูกส่งออกเป็น data URI ให้ CSS ใช้เป็น background **ครั้งเดียวต่อเอกสาร**
  → PDF 5,000 หน้าไม่ต้องแบก artwork ซ้ำทุกหน้า
- `code_glyph_svg` / `reserve_svg` เป็น SVG inline (เปลี่ยนตามป้ายแต่ละใบ)
"""
from __future__ import annotations

import base64
import html
import math
from functools import lru_cache

# ---------------------------------------------------------------------------
# Pixel buffer (พอร์ตจาก PixelBuffer ของ template)
# ---------------------------------------------------------------------------


def _round(value: float) -> int:
    """Math.round แบบ JS (ปัด .5 ขึ้น) — round() ของ Python ปัดครึ่งเป็นเลขคู่"""
    return int(math.floor(value + 0.5))


class PixelBuffer:
    def __init__(self, width: int, height: int) -> None:
        self.w = width
        self.h = height
        self.grid: list[list[str | None]] = [
            [None] * width for _ in range(height)
        ]

    def px(self, x: float, y: float, color: str) -> None:
        ix, iy = _round(x), _round(y)
        if 0 <= ix < self.w and 0 <= iy < self.h:
            self.grid[iy][ix] = color

    def get(self, x: int, y: int) -> str | None:
        if 0 <= x < self.w and 0 <= y < self.h:
            return self.grid[y][x]
        return None

    def rect(self, x: float, y: float, w: float, h: float, color: str) -> None:
        x0, y0 = _round(x), _round(y)
        x1, y1 = _round(x + w), _round(y + h)
        for yy in range(y0, y1):
            for xx in range(x0, x1):
                self.px(xx, yy, color)

    def dither_rect(
        self, x: float, y: float, w: float, h: float,
        c1: str, c2: str, step: int = 2,
    ) -> None:
        x0, y0 = _round(x), _round(y)
        x1, y1 = _round(x + w), _round(y + h)
        for yy in range(y0, y1):
            for xx in range(x0, x1):
                self.px(xx, yy, c1 if (xx + yy) % step == 0 else c2)

    def line(
        self, x0: float, y0: float, x1: float, y1: float,
        color: str, thickness: int = 1,
    ) -> None:
        x0, y0, x1, y1 = _round(x0), _round(y0), _round(x1), _round(y1)
        dx, dy = abs(x1 - x0), abs(y1 - y0)
        sx = 1 if x0 < x1 else -1
        sy = 1 if y0 < y1 else -1
        err = dx - dy

        while True:
            if thickness <= 1:
                self.px(x0, y0, color)
            else:
                radius = thickness // 2
                self.rect(
                    x0 - radius, y0 - radius, thickness, thickness, color,
                )
            if x0 == x1 and y0 == y1:
                break
            e2 = 2 * err
            if e2 > -dy:
                err -= dy
                x0 += sx
            if e2 < dx:
                err += dx
                y0 += sy

    def ellipse(self, cx: int, cy: int, rx: int, ry: int, color: str) -> None:
        rx = max(0, int(rx))
        ry = max(0, int(ry))
        for dy in range(-ry, ry + 1):
            for dx in range(-rx, rx + 1):
                value = (dx * dx) / (rx * rx or 1) + (dy * dy) / (ry * ry or 1)
                if value <= 1.0:
                    self.px(cx + dx, cy + dy, color)

    def poly(self, points: list[tuple[float, float]], color: str) -> None:
        if len(points) < 3:
            return
        min_y = max(0, int(math.floor(min(y for _, y in points))))
        max_y = min(self.h - 1, int(math.ceil(max(y for _, y in points))))

        for y in range(min_y, max_y + 1):
            nodes: list[float] = []
            count = len(points)
            j = count - 1
            for i in range(count):
                xi, yi = points[i]
                xj, yj = points[j]
                if ((yi < y + 0.5 <= yj) or (yj < y + 0.5 <= yi)):
                    nodes.append(
                        xi + ((y + 0.5 - yi) / (yj - yi)) * (xj - xi)
                    )
                j = i
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                start = max(0, int(math.ceil(nodes[i])))
                end = min(self.w - 1, int(math.floor(nodes[i + 1])))
                for x in range(start, end + 1):
                    self.px(x, y, color)

    def tree_cluster(
        self, cx: int, cy: int, rx: int, ry: int, palette: tuple[str, ...],
    ) -> None:
        dark, mid, light, hi = palette
        self.ellipse(cx, cy + 1, rx, ry, dark)
        self.ellipse(cx, cy, rx - 1, max(1, ry - 1), mid)
        self.ellipse(
            cx - _round(rx * 0.15), cy - _round(ry * 0.25),
            max(1, rx - 2), max(1, ry - 2), light,
        )
        for dy in range(-ry, 1):
            for dx in range(-rx + 1, rx - 1):
                if ((cx + dx) * 3 + (cy + dy) * 5) % 7 != 0:
                    continue
                # เงื่อนไข `% 7 == 0` ให้ผลเหมือน JS แม้ค่าติดลบ
                if (dx * dx) / ((rx - 1) ** 2 or 1) + (dy * dy) / ((ry - 1) ** 2 or 1) < 0.65:
                    self.px(cx + dx, cy + dy, hi)

    def to_rects(self) -> str:
        """RLE: รวมพิกเซลแนวนอนสีเดียวกันเป็น rect เดียว (เหมือน renderToSVG)"""
        parts: list[str] = []
        for y, row in enumerate(self.grid):
            x = 0
            while x < self.w:
                color = row[x]
                if color is None:
                    x += 1
                    continue
                run = 1
                while x + run < self.w and row[x + run] == color:
                    run += 1
                parts.append(
                    f'<rect x="{x}" y="{y}" width="{run}" height="1" fill="{color}"/>'
                )
                x += run
        return "".join(parts)


def _svg(
    width: float, height: float, body: str, *,
    stretch: bool = False, crisp: bool = True,
) -> str:
    attrs = []
    if stretch:
        attrs.append('preserveAspectRatio="none"')
    if crisp:
        attrs.append('shape-rendering="crispEdges"')
    extra = (" " + " ".join(attrs)) if attrs else ""
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" '
        f'viewBox="0 0 {width} {height}"{extra}>{body}</svg>'
    )


def _data_uri(svg: str) -> str:
    encoded = base64.b64encode(svg.encode("utf-8")).decode("ascii")
    return f"data:image/svg+xml;base64,{encoded}"


# ---------------------------------------------------------------------------
# Bitmap 12×16 ของ A–Z, 0–9 และช่องว่าง (คัดจาก template)
# ---------------------------------------------------------------------------

PIXEL_GLYPHS: dict[str, tuple[str, ...]] = {
    "A": ("000011110000", "000011110000", "000011110000", "000111111000", "000111111000", "000111011000", "000110011100", "001110011100", "001110011100", "001110011100", "011111111110", "011111111110", "011111111110", "011100001110", "111000000111", "111000000111"),
    "B": ("111111111000", "111111111100", "111111111110", "111100011110", "111100001110", "111100011110", "111111111110", "111111111100", "111111111110", "111100011111", "111100001111", "111100001111", "111100001111", "111111111110", "111111111110", "111111111000"),
    "C": ("000011111110", "000111111111", "001111111111", "011111000001", "011110000000", "111100000000", "111100000000", "111100000000", "111100000000", "111100000000", "111100000000", "011110000000", "011111000001", "001111111111", "000111111111", "000011111110"),
    "D": ("111111110000", "111111111000", "111111111100", "111000111110", "111000001110", "111000001111", "111000001111", "111000000111", "111000000111", "111000001111", "111000001111", "111000001110", "111000111110", "111111111100", "111111111000", "111111110000"),
    "E": ("111111111111", "111111111111", "111111111111", "111100000000", "111100000000", "111100000000", "111111111110", "111111111110", "111111111110", "111110000000", "111100000000", "111100000000", "111100000000", "111111111111", "111111111111", "111111111111"),
    "F": ("111111111111", "111111111111", "111111111111", "111110000000", "111100000000", "111100000000", "111111111111", "111111111111", "111111111111", "111110000000", "111100000000", "111110000000", "111100000000", "111100000000", "111100000000", "111100000000"),
    "G": ("000011111100", "001111111111", "001111111111", "011110000011", "111100000000", "111100000000", "111000000000", "111000011111", "111000011111", "111000011111", "111100000111", "111100000111", "011110000111", "001111111111", "001111111111", "000011111100"),
    "H": ("111000001111", "111000001111", "111000001111", "111000001111", "111000001111", "111000001111", "111111111111", "111111111111", "111111111111", "111100001111", "111000001111", "111000001111", "111000001111", "111000001111", "111000001111", "111000001111"),
    "I": ("111111111111", "111111111111", "111111111111", "000011110000", "000011110000", "000011110000", "000011110000", "000011110000", "000011110000", "000011110000", "000011110000", "000011110000", "000011110000", "111111111111", "111111111111", "111111111111"),
    "J": ("000001111111", "000001111111", "000001111111", "000001111111", "000001111111", "000001111111", "000001111111", "000001111111", "000001111111", "000001111111", "000001111111", "000001111111", "000001111111", "001111111110", "111111111100", "111111110000"),
    "K": ("111000011110", "111000111100", "111000111000", "111001111000", "111011110000", "111111100000", "111111000000", "111111000000", "111111000000", "111111100000", "111011110000", "111001111000", "111001111000", "111000111100", "111000011110", "111000001111"),
    "L": ("111100000000", "111100000000", "111100000000", "111100000000", "111100000000", "111100000000", "111100000000", "111100000000", "111100000000", "111100000000", "111100000000", "111100000000", "111100000000", "111111111111", "111111111111", "111111111111"),
    "M": ("111100001111", "111100001111", "111100001111", "111110011111", "111110011111", "111110011111", "111110011111", "111011110111", "111011110111", "111011110111", "111011110111", "111001100111", "111001100111", "111000000111", "111000000111", "111000000111"),
    "N": ("111100000111", "111110000111", "111110000111", "111110000111", "111111000111", "111111000111", "111011100111", "111011100111", "111001110111", "111001110111", "111000111111", "111000111111", "111000011111", "111000011111", "111000011111", "111000001111"),
    "O": ("000011111000", "001111111100", "011111111110", "011100001110", "011100001111", "111000000111", "111000000111", "111000000111", "111000000111", "111000000111", "111000000111", "011100001111", "011100001110", "011111111110", "001111111100", "000011111000"),
    "P": ("111111111000", "111111111100", "111111111110", "111100011111", "111100001111", "111100001111", "111100001111", "111100011111", "111111111110", "111111111100", "111111100000", "111100000000", "111100000000", "111100000000", "111100000000", "111100000000"),
    "Q": ("000111111000", "001111111100", "011110011110", "011100001111", "111100000111", "111000000111", "111000000111", "111000000111", "111000000111", "111100001111", "011100001110", "001111111110", "000111111100", "000000111000", "000000011100", "000000001110"),
    "R": ("111111110000", "111111111000", "111111111100", "111000111100", "111000011100", "111000011100", "111100111100", "111111111000", "111111110000", "111111111000", "111000111100", "111000111100", "111000011110", "111000011110", "111000001110", "111000001111"),
    "S": ("000111111100", "011111111110", "111111111110", "111100000010", "111100000000", "111100000000", "111111110000", "011111111100", "001111111110", "000001111111", "000000001111", "000000001111", "110000001111", "111111111110", "111111111110", "001111111000"),
    "T": ("111111111111", "111111111111", "111111111111", "000011110000", "000011110000", "000011110000", "000011110000", "000011110000", "000011110000", "000011110000", "000011110000", "000011110000", "000011110000", "000011110000", "000011110000", "000011110000"),
    "U": ("111100001111", "111100001111", "111100001111", "111100001111", "111100001111", "111100001111", "111100001111", "111100001111", "111100001111", "111100001111", "111100001111", "111100001111", "111110011110", "011111111110", "001111111100", "000111111000"),
    "V": ("111000000111", "111000000111", "011100001110", "011100001110", "011100001110", "011100001110", "001110011100", "001110011100", "001110011100", "000110011100", "000111111000", "000111111000", "000111111000", "000011110000", "000011110000", "000011110000"),
    "W": ("110001100011", "110001100011", "110001100011", "111011100111", "011011110110", "011011110110", "011011110110", "011010110110", "011010010110", "011110011110", "011110011110", "011110011110", "001110011100", "001110011100", "001110011100", "001110011100"),
    "X": ("111100001111", "011100001110", "001110011100", "001110011100", "000111111000", "000111111000", "000111111000", "000011110000", "000011110000", "000111111000", "000111111000", "001110011100", "001110011100", "011110011110", "011100001110", "111100001111"),
    "Y": ("111100001111", "011100001110", "011100011110", "001110011100", "001110011100", "000111111000", "000111111000", "000011110000", "000011110000", "000011100000", "000011100000", "000011100000", "000011100000", "000011100000", "000011100000", "000011100000"),
    "Z": ("111111111111", "111111111111", "111111111111", "000000011110", "000000111100", "000000111100", "000001111000", "000011110000", "000011100000", "000111100000", "001111000000", "011110000000", "011110000000", "111111111111", "111111111111", "111111111111"),
    "0": ("000011111000", "001111111100", "011111111110", "011110011110", "011100001111", "111100001111", "111100001111", "111100001111", "111100001111", "111100001111", "111100001111", "011100001111", "011110011110", "011111111110", "001111111100", "000011111000"),
    "1": ("000001110000", "000111110000", "001111110000", "011101110000", "000001110000", "000001110000", "000001110000", "000001110000", "000001110000", "000001110000", "000001110000", "000001110000", "000001110000", "001111111100", "001111111100", "001111111100"),
    "2": ("011111111000", "111111111110", "111111111110", "110000011111", "000000001111", "000000001111", "000000011111", "000000111110", "000001111100", "000011111000", "000111110000", "001111100000", "011111000000", "111111111111", "111111111111", "111111111111"),
    "3": ("011111111000", "011111111110", "011111111110", "000000011111", "000000001111", "000000011110", "000111111100", "000111111100", "000111111110", "000000011111", "000000001111", "000000001111", "100000011111", "111111111110", "111111111110", "011111111000"),
    "4": ("000001111100", "000001111100", "000011111100", "000011111100", "000111111100", "001110111100", "001110111100", "011100111100", "011000111100", "111000111100", "111111111111", "111111111111", "111111111111", "000000111100", "000000111100", "000000111100"),
    "5": ("011111111110", "011111111110", "011111111110", "011100000000", "011100000000", "011111110000", "011111111100", "011111111110", "010000011111", "000000001111", "000000001111", "000000001111", "110000011111", "111111111110", "111111111100", "001111111000"),
    "6": ("000011111100", "000111111110", "001111111110", "011110000000", "011100000000", "111100110000", "111111111100", "111111111110", "111110011111", "111100001111", "111100001111", "111100001111", "011110001111", "011111111110", "001111111100", "000111111000"),
    "7": ("111111111111", "111111111111", "111111111111", "000000011110", "000000011110", "000000011110", "000000111100", "000000111100", "000001111000", "000001111000", "000011110000", "000011110000", "000111100000", "000111100000", "000111100000", "001111000000"),
    "8": ("000111111000", "011111111110", "011111111110", "111100001111", "111100001111", "011110011110", "011111111100", "001111111100", "011111111110", "111100001111", "111100001111", "111100001111", "111100001111", "111111111110", "011111111110", "000111111000"),
    "9": ("000111110000", "001111111100", "011111111110", "111100011110", "111100001110", "111100001111", "111100001111", "111110011111", "011111111111", "001111111111", "000011001111", "000000001110", "000000011110", "011111111100", "011111111000", "001111110000"),
    " ": ("000000",) * 16,
}

# bitmap คำ "สำรอง" 101×30 (คัดจาก template)
RESERVE_ROWS: tuple[str, ...] = (
    "00000000000011111100000000000000000000000000000000000000000000000000000000000000000000000000000000000",
    "00000000000111111110000000000000000000000000000000000000000000000000000000000000000000000000000000000",
    "00000000001111001111000000000000000000000000000000000000000000000000000000000000000000000000000000000",
    "00000000001111000111000000000000000000000000000000000000000000000000000000000000000000000000000000000",
    "00000000001111001111000000000000000000000000000000000000000000000000000000000000000000000000000000000",
    "00000000000111111110000000000000000000000000000000000000000000000000000000000000000000000000000000000",
    "00000000000011111100000000000000000000000000000000000000000000000000000000000000000000000000000000000",
    "00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000",
    "00000000000000001111100000000000000000000000000000000000000000000000000000000000000000000000000000000",
    "00000011111111011111100011111111000000000000111111111000000000001111111110000000011111100011111100000",
    "00011111111111111111000111111111110000000011111111111110000001111111111111100000001111100011111111000",
    "00111111111111111111000111111111111000000111111111111110000001111111111111110000001111110011111111100",
    "00111111111111111110000111111111111000001111111111111110000001111111111111111000001111110011111111110",
    "00111111111111111100000111111111111100001111111111111110000001111111111111111100001111110001111111110",
    "00110000000001111110000100000011111100001111110000000010000001000000000111111100000111111000001111111",
    "00000000000001111110000000000011111100001111110000000000000000000000000011111100000111111000000111111",
    "00000000000001111110000000000011111100001111111000000000000000000000000011111110000111111000000111111",
    "00000000011111111110000000000011111100001111111111000000000011111111100001111110000011111000000111111",
    "00000111111111111110000000000011111100000111111111111000000011111111100001111110000011111100000111111",
    "00011111111111111110000000000011111100000011111111111100000011111111100001111110000011111100000111111",
    "00111111111111111110000000000011111100000000111111111110000011111111100001111110000011111100000111111",
    "01111111110001111110000000000011111100000000000111111111000011111000000001111110000001111100000111111",
    "01111110000001111110000000000011111100000000000000111111000011111100000001111110000001111110000111111",
    "11111100000001111110000000000011111100000000000000111111000011111100000011111100000001111110001111110",
    "11111100000001111110000000000011111100000110000000111111000011111100000011111100000000111110001111110",
    "01111110000001111110000000000011111100001111111111111111000001111111111111111100000000111111111111100",
    "01111111111001111110000000000011111100001111111111111111000001111111111111111000000000111111111111100",
    "01111111111001111110000000000011111100011111111111111110000000111111111111110000000000111111111111000",
    "00111111111001111110000000000011111100001111111111111100000000011111111111100000000000011111111110000",
    "00001111111001111110000000000011111100000001111111110000000000000111111110000000000000011111111000000",
)


# ---------------------------------------------------------------------------
# ฉาก static (ท้องฟ้า + อาคาร + สนาม + กรอบ)
# ---------------------------------------------------------------------------


def _draw_sky() -> PixelBuffer:
    buf = PixelBuffer(297, 210)

    def cloud(cx: int, cy: int, w: int, h: int) -> None:
        buf.ellipse(cx, cy, w, h, "#f9d7dc")
        buf.ellipse(cx - _round(w * 0.45), cy + 1,
                    _round(w * 0.6), max(1, _round(h * 0.75)), "#f9d7dc")
        buf.ellipse(cx + _round(w * 0.45), cy + 1,
                    _round(w * 0.55), max(1, _round(h * 0.7)), "#f9d7dc")
        buf.rect(cx - w - _round(w * 0.2), cy + _round(h * 0.45),
                 w * 2 + _round(w * 0.4), h, "#fdfaf5")
        buf.rect(cx - _round(w * 0.7), cy + _round(h * 0.25),
                 _round(w * 1.4), 2, "#f4b6c0")
        buf.ellipse(cx - 2, cy - _round(h * 0.35),
                    _round(w * 0.5), max(1, _round(h * 0.35)), "#ffffff")

    cloud(128, 17, 18, 7)
    cloud(212, 18, 22, 8)
    cloud(180, 31, 16, 5)
    cloud(256, 33, 15, 5)
    cloud(95, 178, 10, 4)
    cloud(142, 176, 12, 4)
    return buf


def _draw_school_building() -> PixelBuffer:
    buf = PixelBuffer(176, 68)
    roof_dark = "#194454"
    roof_mid = "#236f85"
    roof_bright = "#3ea6be"
    roof_hi = "#7ad4e3"
    wall = "#5ec4d4"
    wall_light = "#86dce8"
    veranda_dark = "#1e3d47"
    veranda_mid = "#2d5866"
    white = "#ffffff"
    win_shadow = "#cbe8ee"
    foliage = ("#1d4222", "#2f6b32", "#4e9641", "#7dc25b")

    # 1. เงาพื้นและฐานหญ้า
    buf.rect(4, 62, 168, 4, "#d9e3d5")
    buf.rect(8, 60, 160, 3, "#4e9641")
    buf.rect(8, 62, 160, 1, "#2f6b32")

    # 2. ปีกซ้าย/ขวา
    for wx in (10, 132):
        buf.rect(wx, 25, 34, 34, wall)
        for y in range(27, 58, 3):
            buf.rect(wx + 1, y, 32, 1, wall_light)
        buf.rect(wx, 25, 34, 2, roof_mid)
        buf.rect(wx, 25, 1, 34, roof_dark)
        buf.rect(wx + 33, 25, 1, 34, roof_dark)

        for win_x in (wx + 6, wx + 20):
            buf.rect(win_x, 29, 8, 10, white)
            buf.rect(win_x + 1, 30, 6, 8, win_shadow)
            buf.rect(win_x + 3, 30, 2, 8, white)
            buf.rect(win_x + 1, 33, 6, 1, white)
            buf.rect(win_x, 39, 8, 1, roof_mid)

            buf.rect(win_x, 45, 8, 11, white)
            buf.rect(win_x + 1, 46, 6, 9, win_shadow)
            buf.rect(win_x + 3, 46, 2, 9, white)
            for sy in range(48, 55, 2):
                buf.rect(win_x + 1, sy, 6, 1, white)

    # 3. ปีกเชื่อมต่อ
    for rx in (44, 104):
        buf.rect(rx, 25, 28, 34, veranda_dark)
        buf.rect(rx, 27, 28, 12, veranda_mid)
        buf.rect(rx, 44, 28, 13, veranda_mid)

        buf.rect(rx, 40, 28, 3, wall)
        buf.rect(rx, 40, 28, 1, white)

        for x in range(rx, rx + 28, 2):
            buf.px(x, 43, white)
            buf.px(x + 1, 44, white)

        for cx in (rx + 1, rx + 9, rx + 18, rx + 26):
            buf.rect(cx, 25, 2, 34, white)

        for rail_y in (35, 53):
            buf.rect(rx, rail_y, 28, 1, white)
            buf.rect(rx, rail_y + 4, 28, 1, white)
            for x in range(rx + 2, rx + 26, 4):
                buf.px(x, rail_y + 1, white)
                buf.px(x + 2, rail_y + 1, white)
                buf.px(x + 1, rail_y + 2, white)
                buf.px(x, rail_y + 3, white)
                buf.px(x + 2, rail_y + 3, white)

    # 4. มุขกลาง
    buf.rect(72, 19, 32, 40, wall)
    for y in range(21, 40, 3):
        buf.rect(73, y, 30, 1, wall_light)
    buf.rect(71, 19, 1, 40, roof_dark)
    buf.rect(104, 19, 1, 40, roof_dark)

    buf.rect(82, 23, 12, 9, white)
    buf.rect(83, 24, 10, 7, win_shadow)
    buf.rect(86, 24, 1, 7, white)
    buf.rect(89, 24, 1, 7, white)
    buf.rect(83, 27, 10, 1, white)
    for nx in (75, 97):
        buf.rect(nx, 23, 4, 9, white)
        buf.rect(nx + 1, 24, 2, 7, win_shadow)
        buf.rect(nx + 1, 27, 2, 1, white)

    # ป้ายชื่ออาคาร
    buf.rect(81, 34, 14, 4, "#5e3819")
    buf.rect(82, 35, 12, 2, "#c98838")
    for sx in range(83, 93, 2):
        buf.px(sx, 35, "#e8b85a")
        buf.px(sx + 1, 36, "#5e3819")

    # โถงทางเข้า
    buf.rect(72, 40, 32, 19, white)
    buf.rect(74, 42, 28, 17, veranda_dark)
    buf.rect(85, 45, 6, 14, "#5e3819")
    buf.rect(86, 46, 4, 12, "#7d4c24")
    buf.rect(87, 47, 2, 4, "#cbe8ee")
    buf.rect(74, 41, 28, 2, white)
    for fx in range(74, 102, 2):
        buf.px(fx, 43, white)
    for ex in (74, 95):
        buf.rect(ex, 53, 7, 1, white)
        buf.rect(ex, 57, 7, 1, white)
        buf.px(ex + 1, 54, white)
        buf.px(ex + 3, 54, white)
        buf.px(ex + 5, 54, white)
        buf.px(ex + 2, 55, white)
        buf.px(ex + 4, 55, white)
        buf.px(ex + 1, 56, white)
        buf.px(ex + 3, 56, white)
        buf.px(ex + 5, 56, white)

    # บันได/ทางเดิน
    buf.rect(78, 59, 20, 2, "#d9c7a7")
    buf.rect(76, 61, 24, 2, "#c49876")
    buf.rect(74, 63, 28, 4, "#c49876")
    buf.dither_rect(75, 63, 26, 4, "#9e6b52", "#c49876", 2)

    # 5. หลังคา
    buf.poly([(40, 25), (46, 16), (74, 16), (74, 25)], roof_bright)
    buf.poly([(102, 16), (130, 16), (136, 25), (102, 25)], roof_bright)
    for x in range(45, 74, 3):
        buf.line(x, 16, x - 2, 25, roof_hi)
    for x in range(103, 132, 3):
        buf.line(x, 16, x + 2, 25, roof_hi)
    buf.rect(44, 24, 30, 1, white)
    buf.rect(102, 24, 30, 1, white)

    for cx, top_y in ((26, 12), (150, 12)):
        buf.poly([(cx - 21, 25), (cx, top_y), (cx + 21, 25)], roof_mid)
        buf.poly([(cx - 18, 24), (cx, top_y + 2), (cx + 18, 24)], roof_bright)
        for i in range(-14, 15, 4):
            buf.line(cx + i, 24, cx + _round(i * 0.4), top_y + 6, roof_hi)
        buf.line(cx - 21, 25, cx, top_y, white, 1)
        buf.line(cx + 21, 25, cx, top_y, white, 1)
        buf.line(cx - 21, 26, cx, top_y + 1, roof_dark, 1)
        buf.line(cx + 21, 26, cx, top_y + 1, roof_dark, 1)
        buf.rect(cx - 21, 25, 42, 1, white)

    # หลังคาจั่วกลาง
    buf.poly([(65, 22), (88, 5), (111, 22)], roof_dark)
    buf.poly([(68, 21), (88, 7), (108, 21)], roof_bright)
    buf.poly([(72, 21), (88, 10), (104, 21)], wall)
    for y in range(13, 21, 2):
        span = _round((y - 10) * 1.4)
        buf.rect(88 - span, y, span * 2, 1, wall_light)
    buf.line(66, 21, 88, 5, white, 2)
    buf.line(110, 21, 88, 5, white, 2)
    buf.line(65, 22, 88, 4, roof_dark, 1)
    buf.line(111, 22, 88, 4, roof_dark, 1)

    # 6. สวนและต้นไม้
    for tx in (30, 146):
        buf.line(tx, 61, tx, 49, "#5e3819", 2)
        buf.line(tx, 54, tx - 6, 48, "#5e3819", 1)
        buf.line(tx, 53, tx + 6, 48, "#5e3819", 1)
        buf.tree_cluster(tx - 6, 46, 6, 4, foliage)
        buf.tree_cluster(tx + 6, 46, 6, 4, foliage)
        buf.tree_cluster(tx, 43, 8, 5, foliage)

    buf.tree_cluster(60, 56, 7, 6, foliage)
    buf.tree_cluster(116, 56, 7, 6, foliage)

    for cx in (72, 104):
        buf.poly([(cx - 3, 60), (cx, 50), (cx + 3, 60)], "#1d4222")
        buf.poly([(cx - 2, 59), (cx, 52), (cx + 2, 59)], "#2f6b32")
        buf.px(cx, 53, "#4e9641")

    buf.tree_cluster(14, 58, 6, 4, foliage)
    buf.tree_cluster(162, 58, 6, 4, foliage)
    return buf


def _draw_stadium() -> PixelBuffer:
    buf = PixelBuffer(280, 54)
    foliage = ("#2f5229", "#4a7035", "#769145", "#a3a858")

    bushes = (
        (68, 48, 8, 5), (80, 46, 9, 6), (94, 47, 8, 5),
        (106, 46, 8, 5), (118, 43, 9, 6), (132, 44, 9, 6),
        (146, 41, 10, 6), (160, 42, 8, 5),
    )
    for cx, cy, rx, ry in bushes:
        buf.tree_cluster(cx, cy, rx, ry, foliage)

    def floodlight(lx: int, ly: int, pole_h: int, tilt: int = 0) -> None:
        buf.rect(lx, ly + 7, 2, pole_h, "#5c0d18")
        buf.rect(lx + 1, ly + 7, 1, pole_h, "#c91d33")
        buf.rect(lx - 5 + tilt, ly, 12, 7, "#5c0d18")
        for r in range(2):
            for c in range(4):
                buf.rect(lx - 4 + tilt + c * 3, ly + 1 + r * 3, 2, 2, "#ffffff")

    floodlight(16, 12, 26, -1)
    floodlight(108, 25, 19, 0)
    floodlight(144, 12, 28, 1)

    # อัฒจันทร์
    buf.poly([(22, 26), (64, 29), (64, 32), (22, 29)], "#5c0d18")
    buf.poly([(23, 27), (63, 29), (63, 30), (23, 28)], "#c91d33")
    for sx in (26, 44, 60):
        buf.rect(sx, 29, 2, 11, "#5c0d18")
    for step in range(5):
        sy = 38 + step * 3
        sx = 20 + step * 3
        sw = 44 + step * 2
        buf.rect(sx, sy, sw, 2, "#fce0e4")
        buf.rect(sx, sy + 2, sw, 1, "#c91d33")
        buf.rect(sx - 4, sy, 5, 3, "#851020")

    # ลู่วิ่ง
    for x in range(96, 278):
        t = (x - 96) / (278 - 96)
        top_y = _round(52 - (t ** 0.85) * 26)
        if top_y < 54:
            buf.rect(x, top_y, 1, 54 - top_y, "#d92038")
            buf.px(x, top_y, "#851020")
        lanes = (
            _round(53 - (t ** 0.9) * 23),
            _round(56 - (t ** 1.02) * 21),
            _round(60 - (t ** 1.15) * 19),
            _round(65 - (t ** 1.28) * 17),
        )
        for lane_y in lanes:
            if top_y + 1 < lane_y < 53:
                buf.rect(x, lane_y, 1, 2, "#ffffff")
    return buf


def _draw_frame() -> PixelBuffer:
    buf = PixelBuffer(297, 210)
    maroon = "#5c0d18"
    buf.rect(8, 2, 281, 3, maroon)
    buf.rect(8, 205, 281, 3, maroon)
    buf.rect(2, 8, 3, 194, maroon)
    buf.rect(292, 8, 3, 194, maroon)
    for cx, cy in ((5, 5), (289, 5), (5, 202), (289, 202)):
        buf.rect(cx, cy, 3, 3, maroon)

    cell = 4
    steps = 7
    for pos in ("tl", "tr", "bl", "br"):
        for r in range(steps):
            for c in range(steps - r):
                is_dark = (r + c) % 2 == 0
                color = (maroon if r + c < 3 else "#c91d33") if is_dark else "#ffffff"
                if pos == "tl":
                    x, y = 5 + c * cell, 5 + r * cell
                elif pos == "tr":
                    x, y = 292 - (c + 1) * cell, 5 + r * cell
                elif pos == "bl":
                    x, y = 5 + c * cell, 205 - (r + 1) * cell
                else:
                    x, y = 292 - (c + 1) * cell, 205 - (r + 1) * cell
                buf.rect(x, y, cell, cell, color)
    return buf


@lru_cache(maxsize=1)
def scene_svg() -> str:
    """ฉากเต็ม A4 (297×210 grid) — ใช้เป็น background ของ `.badge`"""
    sky = _draw_sky().to_rects()
    building = _draw_school_building().to_rects()
    stadium = _draw_stadium().to_rects()
    frame = _draw_frame().to_rects()
    defs = (
        "<defs>"
        '<linearGradient id="bfade" x1="0" y1="0" x2="0" y2="1">'
        '<stop offset="0%" stop-color="white" stop-opacity="1"/>'
        '<stop offset="30%" stop-color="white" stop-opacity="1"/>'
        '<stop offset="100%" stop-color="black" stop-opacity="1"/>'
        "</linearGradient>"
        '<mask id="bmask" maskUnits="userSpaceOnUse" x="0" y="0" width="176" height="68">'
        '<rect x="0" y="0" width="176" height="68" fill="url(#bfade)"/>'
        "</mask>"
        "</defs>"
    )
    return _svg(
        297, 210,
        defs
        + '<rect x="0" y="0" width="297" height="210" fill="#fdfaf5"/>'
        + sky
        + '<g transform="translate(12.474 22.05) scale(0.8353125)">'
        + '<g mask="url(#bmask)">' + building + "</g></g>"
        + '<g transform="translate(2.97 151.77) scale(1.0395)">'
        + stadium + "</g>"
        + frame,
        stretch=True,
    )


@lru_cache(maxsize=1)
def scene_uri() -> str:
    return _data_uri(scene_svg())


# ---------------------------------------------------------------------------
# งานศิลป์ชิ้นเล็ก (ใช้เป็น CSS background — ฝังครั้งเดียวต่อเอกสาร)
# ---------------------------------------------------------------------------


def _flat_pixel_text(text: str, fg: str, shadow: str | None) -> str:
    chars = list(text)
    gap = 2
    total_w = 0
    for index, char in enumerate(chars):
        glyph = PIXEL_GLYPHS.get(char) or PIXEL_GLYPHS[" "]
        total_w += len(glyph[0]) + (gap if index < len(chars) - 1 else 0)

    buf = PixelBuffer(max(1, total_w + 2), 18)
    cur_x = 0
    for char in chars:
        glyph = PIXEL_GLYPHS.get(char) or PIXEL_GLYPHS[" "]
        for y, row in enumerate(glyph):
            for x, bit in enumerate(row):
                if bit == "1" and shadow:
                    buf.px(cur_x + x + 1, y + 1, shadow)
        for y, row in enumerate(glyph):
            for x, bit in enumerate(row):
                if bit == "1":
                    buf.px(cur_x + x, y, fg)
        cur_x += len(glyph[0]) + gap
    return _svg(buf.w, 18, buf.to_rects())


@lru_cache(maxsize=1)
def school_word_uri() -> str:
    return _data_uri(_flat_pixel_text("PIRIYALAI", "#5c0d18", "#c46a74"))


@lru_cache(maxsize=1)
def crew_word_uri() -> str:
    return _data_uri(_flat_pixel_text("PIXEL CREW", "#ffffff", "#851020"))


@lru_cache(maxsize=1)
def ribbon_uri() -> str:
    buf = PixelBuffer(120, 22)
    buf.poly([(0, 5), (16, 5), (16, 19), (0, 19), (6, 12)], "#851020")
    buf.rect(12, 16, 4, 3, "#5c0d18")
    buf.poly([(120, 5), (104, 5), (104, 19), (120, 19), (114, 12)], "#851020")
    buf.rect(104, 16, 4, 3, "#5c0d18")
    buf.rect(12, 1, 96, 16, "#cc1f36")
    buf.rect(12, 1, 96, 1, "#e6475e")
    buf.rect(12, 16, 96, 1, "#851020")
    return _data_uri(_svg(120, 22, buf.to_rects(), stretch=True))


@lru_cache(maxsize=1)
def laurel_uri() -> str:
    buf = PixelBuffer(24, 28)
    buf.line(15, 25, 9, 20, "#5c0d18", 2)
    buf.line(9, 20, 7, 13, "#5c0d18", 2)
    buf.line(7, 13, 10, 5, "#5c0d18", 2)
    leaves = (
        (11, 2, 3, 3, "#c91d33"),
        (4, 5, 4, 3, "#c91d33"), (11, 7, 4, 3, "#9e1124"),
        (2, 10, 4, 3, "#c91d33"), (10, 12, 4, 3, "#9e1124"),
        (2, 15, 4, 3, "#c91d33"), (11, 17, 4, 3, "#9e1124"),
        (5, 21, 4, 3, "#c91d33"), (13, 21, 4, 3, "#9e1124"),
        (16, 24, 4, 2, "#c91d33"),
    )
    for x, y, w, h, color in leaves:
        buf.rect(x, y, w, h, color)
        buf.px(x, y, "#e6475e")
    return _data_uri(_svg(24, 28, buf.to_rects()))


def _checker_body(width: int, height: int) -> str:
    return "".join(
        f'<rect x="{x}" y="{y}" width="1" height="1" fill="#d42238"/>'
        for y in range(height)
        for x in range(width)
        if (x + y) % 2 == 0
    )


@lru_cache(maxsize=1)
def checker_left_uri() -> str:
    return _data_uri(_svg(36, 2, _checker_body(36, 2), stretch=True))


@lru_cache(maxsize=1)
def checker_right_uri() -> str:
    return _data_uri(_svg(24, 2, _checker_body(24, 2), stretch=True))


_SPARK_5 = (
    '<rect x="2" y="0" width="1" height="1" fill="#5c0d18"/>'
    '<rect x="2" y="1" width="1" height="1" fill="#c91d33"/>'
    '<rect x="0" y="2" width="1" height="1" fill="#5c0d18"/>'
    '<rect x="1" y="2" width="1" height="1" fill="#c91d33"/>'
    '<rect x="2" y="2" width="1" height="1" fill="#fce0e4"/>'
    '<rect x="3" y="2" width="1" height="1" fill="#c91d33"/>'
    '<rect x="4" y="2" width="1" height="1" fill="#5c0d18"/>'
    '<rect x="2" y="3" width="1" height="1" fill="#c91d33"/>'
    '<rect x="2" y="4" width="1" height="1" fill="#5c0d18"/>'
)
_SPARK_7 = (
    '<rect x="3" y="0" width="1" height="7" fill="#5c0d18"/>'
    '<rect x="0" y="3" width="7" height="1" fill="#5c0d18"/>'
    '<rect x="2" y="2" width="3" height="3" fill="#c91d33"/>'
    '<rect x="3" y="3" width="1" height="1" fill="#ffffff"/>'
)
_GEM = (
    '<rect x="1" y="0" width="1" height="1" fill="#c91d33"/>'
    '<rect x="0" y="1" width="1" height="1" fill="#c91d33"/>'
    '<rect x="1" y="1" width="1" height="1" fill="#f7b2bc"/>'
    '<rect x="2" y="1" width="1" height="1" fill="#c91d33"/>'
    '<rect x="1" y="2" width="1" height="1" fill="#c91d33"/>'
)
_DIAMOND_LEFT = (
    '<rect x="0" y="0" width="1" height="1" fill="#5c0d18"/>'
    '<rect x="2" y="0" width="1" height="1" fill="#c91d33"/>'
    '<rect x="1" y="1" width="1" height="1" fill="#c91d33"/>'
    '<rect x="0" y="2" width="1" height="1" fill="#c91d33"/>'
    '<rect x="2" y="2" width="1" height="1" fill="#5c0d18"/>'
)
_DIAMOND_RIGHT = (
    '<rect x="0" y="0" width="1" height="1" fill="#c91d33"/>'
    '<rect x="2" y="0" width="1" height="1" fill="#5c0d18"/>'
    '<rect x="1" y="1" width="1" height="1" fill="#c91d33"/>'
    '<rect x="0" y="2" width="1" height="1" fill="#5c0d18"/>'
    '<rect x="2" y="2" width="1" height="1" fill="#c91d33"/>'
)
_DIAMOND_WHITE = (
    '<rect x="1" y="0" width="1" height="1" fill="#ffffff"/>'
    '<rect x="0" y="1" width="3" height="1" fill="#ffffff"/>'
    '<rect x="1" y="2" width="1" height="1" fill="#ffffff"/>'
)


@lru_cache(maxsize=1)
def spark_uri() -> str:
    return _data_uri(_svg(5, 5, _SPARK_5))


@lru_cache(maxsize=1)
def star_uri() -> str:
    return _data_uri(_svg(7, 7, _SPARK_7))


@lru_cache(maxsize=1)
def gem_uri() -> str:
    return _data_uri(_svg(3, 3, _GEM))


@lru_cache(maxsize=1)
def diamond_left_uri() -> str:
    return _data_uri(_svg(3, 3, _DIAMOND_LEFT))


@lru_cache(maxsize=1)
def diamond_right_uri() -> str:
    return _data_uri(_svg(3, 3, _DIAMOND_RIGHT))


@lru_cache(maxsize=1)
def meta_diamond_uri() -> str:
    return _data_uri(_svg(3, 3, _DIAMOND_WHITE))


@lru_cache(maxsize=1)
def name_card_uri() -> str:
    body = (
        '<path d="M12 2 H248 V6 H254 V12 H258 V32 H254 V38 H248 V42 H12 V38'
        ' H6 V32 H2 V12 H6 V6 H12 Z" fill="#ffffff" stroke="#5c0d18" stroke-width="3.2"/>'
    )
    return _data_uri(_svg(260, 44, body, stretch=True, crisp=False))


@lru_cache(maxsize=1)
def meta_pill_uri() -> str:
    body = (
        '<path d="M12 1 H188 V5 H194 V11 H198 V25 H194 V31 H188 V35 H12 V31'
        ' H6 V25 H2 V11 H6 V5 H12 Z" fill="#ffffff" stroke="#5c0d18" stroke-width="2.2"/>'
        '<path d="M14 5 H186 V8 H191 V13 H194 V23 H191 V28 H186 V31 H14 V28'
        ' H9 V23 H6 V13 H9 V8 H14 Z" fill="#9e1124"/>'
    )
    return _data_uri(_svg(200, 36, body, stretch=True, crisp=False))


@lru_cache(maxsize=1)
def pos_pill_uri() -> str:
    body = (
        '<path d="M14 2 H206 V7 H213 V13 H218 V25 H213 V31 H206 V36 H14 V31'
        ' H7 V25 H2 V13 H7 V7 H14 Z" fill="#ffffff" stroke="#5c0d18" stroke-width="2.4"/>'
        '<path d="M16 6 H204 V10 H210 V15 H214 V23 H210 V28 H204 V32 H16 V28'
        ' H10 V23 H6 V15 H10 V10 H16 Z" fill="#a81326"/>'
    )
    return _data_uri(_svg(220, 38, body, stretch=True, crisp=False))


# ---------------------------------------------------------------------------
# รหัสที่นั่ง (pixel glyph ไล่เฉดขาว→แดง) และคำ "สำรอง"
# ---------------------------------------------------------------------------

_BAYER_4X4 = (
    (0, 8, 2, 10),
    (12, 4, 14, 6),
    (3, 11, 1, 9),
    (15, 7, 13, 5),
)


def _shaded_svg(
    matrix: list[str] | tuple[str, ...], *, scale: int,
    class_name: str, label: str,
    border: int = 2, pad: int = 3, shadow_y: int = 1,
) -> str:
    src_rows = len(matrix)
    src_cols = len(matrix[0]) if matrix else 1
    rows, cols = src_rows * scale, src_cols * scale

    def is_on(x: int, y: int) -> bool:
        if x < 0 or x >= cols or y < 0 or y >= rows:
            return False
        return matrix[y // scale][x // scale] == "1"

    def dither_pick(x: int, y: int, t: float, top: str, bottom: str) -> str:
        threshold = (_BAYER_4X4[y & 3][x & 3] + 0.5) / 16
        return bottom if t > threshold else top

    buf = PixelBuffer(cols + pad * 2 + 1, rows + pad * 2 + shadow_y)

    # ชั้น 1: ขอบนอกสีเลือดหมูเข้ม
    for y in range(rows):
        for x in range(cols):
            if not is_on(x, y):
                continue
            for dy in range(-border, border + shadow_y + 1):
                for dx in range(-border, border + 1):
                    if abs(dx) == border and abs(dy) == border and dy <= border:
                        continue
                    if not is_on(x + dx, y + dy):
                        buf.px(x + dx + pad, y + dy + pad, "#540710")

    # ชั้น 2: ตัวอักษรไล่เฉด
    for y in range(rows):
        ratio = y / max(1, rows - 1)
        for x in range(cols):
            if not is_on(x, y):
                continue
            if ratio < 0.42:
                color = "#ffffff"
            elif ratio < 0.60:
                color = dither_pick(x, y, (ratio - 0.42) / 0.18, "#ffffff", "#ffccd4")
            elif ratio < 0.76:
                color = dither_pick(x, y, (ratio - 0.60) / 0.16, "#ffccd4", "#f05a6e")
            elif ratio < 0.90:
                color = dither_pick(x, y, (ratio - 0.76) / 0.14, "#f05a6e", "#d6182c")
            else:
                color = dither_pick(x, y, (ratio - 0.90) / 0.10, "#d6182c", "#b80d22")
            buf.px(x + pad, y + pad, color)

    return (
        f'<svg class="{class_name}" viewBox="0 0 {buf.w} {buf.h}"'
        ' shape-rendering="crispEdges" role="img"'
        f' aria-label="{html.escape(label, quote=True)}">{buf.to_rects()}</svg>'
    )


def _code_matrix(label: str) -> list[str] | None:
    if not label:
        return None
    rows = [""] * 16
    chars = list(label)
    for index, char in enumerate(chars):
        glyph = PIXEL_GLYPHS.get(char)
        if glyph is None:
            return None
        suffix = "00" if index < len(chars) - 1 else ""
        for y in range(16):
            rows[y] += glyph[y] + suffix
    return rows


@lru_cache(maxsize=256)
def code_glyph_svg(label: str) -> str:
    matrix = _code_matrix(label.upper())
    if matrix is None:
        return ""
    return _shaded_svg(
        matrix, scale=1, class_name="code-svg", label=label.upper(),
        border=1, pad=2,
    )


@lru_cache(maxsize=1)
def reserve_svg() -> str:
    return _shaded_svg(RESERVE_ROWS, scale=1, class_name="reserve-svg", label="สำรอง")
