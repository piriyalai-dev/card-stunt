"""🏷️ ป้ายชื่อ Pixel Crew — HTML → PDF ผ่าน Gotenberg (A4 แนวนอน 1 ป้าย/หน้า)

ดีไซน์สีเต็มตาม template ที่ผู้ใช้ให้: ฉาก pixel art (ท้องฟ้า/อาคารพิริยาลัย/สนามกีฬา),
กรอบมุมหมากรุก, ริบบิ้น PIXEL CREW, กรอบชื่อนักเรียน, POSITION / ตำแหน่ง และรหัสที่นั่ง
ตัวใหญ่ไล่เฉดขาว→แดง (หรือคำ "สำรอง" ในโหมด RESERVE)

- `build_badges_html` เป็น **pure function**: รับ event + badge dict ธรรมดา คืน HTML
- `build_badge_pdf` ส่ง HTML ให้ Gotenberg (ตัวเดียวกับ export "แผ่นโค้ด")
- งานศิลป์ static ทุกชิ้นถูกฝังเป็น CSS background **ครั้งเดียว** ต่อเอกสาร
  (ดู `services/badge_art.py`) → PDF 5,000 หน้าไม่ต้องแบกภาพซ้ำทุกหน้า
- glyph map / bitmap คำ "สำรอง" อยู่ใน `badge_art.py` — แก้ดีไซน์ที่ไฟล์นั้น
"""
from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

from services import badge_art
from services.export_sheet import _esc, _font_data_uri, html_to_pdf

BACKEND_ROOT = Path(__file__).resolve().parent.parent
FONT_DIR = BACKEND_ROOT / "assets" / "fonts"

# A4 แนวนอน (นิ้ว) — 297 × 210 มม.
A4_LANDSCAPE = ("11.69", "8.27")

_PIXEL_CHARS = re.compile(r"^[A-Z0-9]{1,8}$")

_CSS = """
@font-face{font-family:'Prompt';src:url(__PROMPT__) format('truetype');font-weight:700;font-display:block}
@font-face{font-family:'Chakra Petch';src:url(__CHAKRA__) format('truetype');font-weight:700;font-display:block}
@font-face{font-family:'NotoSansThai';src:url(__NOTO__) format('truetype');font-weight:100 900;font-display:block}
*{box-sizing:border-box}
html,body{margin:0;padding:0;background:#fff;color:#231416;font-family:'Prompt','NotoSansThai',Tahoma,sans-serif;-webkit-font-smoothing:antialiased}
@page{size:A4 landscape;margin:0}
.sheet{width:297mm;height:210mm;display:flex;align-items:center;justify-content:center;break-after:page;break-inside:avoid;overflow:hidden}
.sheet:last-child{break-after:auto}
.badge{container-type:inline-size;width:285mm;height:200mm;position:relative;overflow:hidden;background:#fdfaf5 url(__SCENE__) center/100% 100% no-repeat;print-color-adjust:exact;-webkit-print-color-adjust:exact}
.v-divider{position:absolute;left:54.6%;top:19.5%;bottom:19%;width:0.36cqw;background:#5c0d18}
.left-col{position:absolute;left:3.6%;width:49.5%;top:33.8%;bottom:17%;display:flex;flex-direction:column;align-items:center;justify-content:space-between;padding:0.2cqw 0}
.school-row{width:100%;display:flex;align-items:center;justify-content:center;gap:1.4cqw}
.cross-spark{display:block;width:2.8cqw;height:2.8cqw;flex:none;background:url(__SPARK__) center/100% 100% no-repeat}
.school-title{display:block;width:79%;height:6.1cqw;background:url(__SCHOOL__) center/contain no-repeat}
.crew-event-block{position:relative;width:96%;display:flex;flex-direction:column;align-items:center;gap:0.55cqw}
.laurel-side{position:absolute;top:0.2cqw;width:7.4cqw;aspect-ratio:24/28;background:url(__LAUREL__) center/100% 100% no-repeat;pointer-events:none}
.laurel-left{left:0.2cqw}
.laurel-right{right:0.2cqw;transform:scaleX(-1)}
.ribbon-box{position:relative;width:76%;height:4.9cqw;display:flex;align-items:center;justify-content:center;background:url(__RIBBON__) center/100% 100% no-repeat}
.crew-word{display:block;width:63%;height:2.4cqw;background:url(__CREW__) center/contain no-repeat;transform:translateY(-0.22cqw)}
.event-row{display:flex;align-items:center;justify-content:center;gap:1.1cqw;width:100%;margin-top:0.1cqw}
.pixel-dash{display:block;width:2.8cqw;height:0.48cqw;background:#5c0d18;flex:none}
.event-text{font-family:'Chakra Petch','Prompt','NotoSansThai',sans-serif;font-size:2.48cqw;font-weight:700;color:#5c0d18;letter-spacing:0.05cqw;line-height:1.1;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;min-width:0}
.checker-left{display:block;width:88%;height:1.65cqw;background:url(__CHECK_L__) center/100% 100% no-repeat}
.name-card{position:relative;width:94%;min-height:6.9cqw;display:flex;align-items:center;justify-content:center;padding:0.55cqw 3.4cqw;background:url(__NAMECARD__) center/100% 100% no-repeat}
.name-gem{position:absolute;top:50%;transform:translateY(-50%);width:1.25cqw;height:1.25cqw;background:url(__GEM__) center/100% 100% no-repeat}
.name-gem.left{left:1.6cqw}
.name-gem.right{right:1.6cqw}
.student-name{position:relative;z-index:1;font-family:'Prompt','NotoSansThai',sans-serif;font-size:3.1cqw;font-weight:700;color:#4a0a13;text-align:center;line-height:1.15;letter-spacing:0.01cqw;overflow-wrap:anywhere}
.student-name.long{font-size:2.65cqw}
.student-name.xlong{font-size:2.2cqw}
.meta-pill{position:relative;width:65%;height:5.2cqw;display:flex;align-items:center;justify-content:center;padding:0 2cqw;background:url(__METAPILL__) center/100% 100% no-repeat}
.meta-text{position:relative;z-index:1;display:flex;align-items:center;justify-content:center;gap:1.15cqw;font-family:'Prompt','Chakra Petch','NotoSansThai',sans-serif;font-size:2.35cqw;font-weight:700;color:#fff;white-space:nowrap;line-height:1}
.meta-diamond{display:block;width:1.05cqw;height:1.05cqw;flex:none;background:url(__DIA_W__) center/100% 100% no-repeat}
.right-col{position:absolute;left:56.2%;right:3.8%;top:19.8%;bottom:17.5%;display:flex;flex-direction:column;align-items:center;justify-content:space-between}
.pos-header-row{width:96%;display:flex;align-items:center;justify-content:center;gap:1cqw}
.diamond-cluster{display:block;width:2.8cqw;height:2.8cqw;flex:none;background:url(__DIA_L__) center/100% 100% no-repeat}
.diamond-cluster.flip{background-image:url(__DIA_R__)}
.pos-pill{position:relative;flex:1;max-width:78%;height:5.2cqw;display:flex;align-items:center;justify-content:center;background:url(__POSPILL__) center/100% 100% no-repeat}
.pos-pill-text{position:relative;z-index:1;display:inline-flex;align-items:baseline;gap:0.6cqw;color:#fff;white-space:nowrap;line-height:1}
.pos-en{font-family:'Chakra Petch','NotoSansThai',sans-serif;font-size:2.3cqw;font-weight:700;letter-spacing:0.08cqw}
.pos-sep{font-family:'Chakra Petch','NotoSansThai',sans-serif;font-size:2.1cqw;font-weight:700;opacity:0.85}
.pos-th{font-family:'Prompt','NotoSansThai',sans-serif;font-size:2.15cqw;font-weight:700;letter-spacing:0.02cqw}
.badge.is-reserve .pos-en{font-size:2.05cqw}
.badge.is-reserve .pos-th{font-size:1.95cqw}
.code-area{position:relative;width:100%;flex:1;min-height:0;display:flex;align-items:center;justify-content:center;padding:1cqw 0.6cqw 0.4cqw}
.code-svg{width:95%;height:100%;max-height:28cqw;overflow:visible;display:block}
.reserve-svg{width:96%;height:auto;max-height:22cqw;overflow:visible;display:block}
.label{font-family:'Prompt','NotoSansThai',sans-serif;font-size:9cqw;font-weight:700;text-align:center;line-height:1.15;padding:2cqw;overflow-wrap:anywhere;color:#5c0d18}
.label.small{font-size:6.5cqw}
.label.xsmall{font-size:4.5cqw}
.spark-tr{position:absolute;top:0.2cqw;right:0.1cqw;width:2.5cqw;height:2.5cqw;background:url(__STAR__) center/100% 100% no-repeat}
.right-foot{width:96%;display:flex;align-items:center;justify-content:space-between;gap:1.4cqw;padding-bottom:0.2cqw}
.spark-foot{display:block;width:2.4cqw;height:2.4cqw;flex:none;background:url(__STAR__) center/100% 100% no-repeat}
.checker-right{display:block;flex:1;max-width:72%;height:1.65cqw;background:url(__CHECK_R__) center/100% 100% no-repeat}
"""


@lru_cache(maxsize=1)
def _css() -> str:
    return (
        _CSS
        .replace("__PROMPT__", _font_data_uri(FONT_DIR / "Prompt-Bold.ttf"))
        .replace("__CHAKRA__", _font_data_uri(FONT_DIR / "ChakraPetch-Bold.ttf"))
        .replace("__NOTO__", _font_data_uri(FONT_DIR / "NotoSansThai.ttf"))
        .replace("__SCENE__", badge_art.scene_uri())
        .replace("__SPARK__", badge_art.spark_uri())
        .replace("__SCHOOL__", badge_art.school_word_uri())
        .replace("__LAUREL__", badge_art.laurel_uri())
        .replace("__RIBBON__", badge_art.ribbon_uri())
        .replace("__CREW__", badge_art.crew_word_uri())
        .replace("__CHECK_L__", badge_art.checker_left_uri())
        .replace("__CHECK_R__", badge_art.checker_right_uri())
        .replace("__NAMECARD__", badge_art.name_card_uri())
        .replace("__GEM__", badge_art.gem_uri())
        .replace("__METAPILL__", badge_art.meta_pill_uri())
        .replace("__DIA_W__", badge_art.meta_diamond_uri())
        .replace("__DIA_L__", badge_art.diamond_left_uri())
        .replace("__DIA_R__", badge_art.diamond_right_uri())
        .replace("__POSPILL__", badge_art.pos_pill_uri())
        .replace("__STAR__", badge_art.star_uri())
    )


def _meta_html(badge: dict) -> str:
    parts: list[str] = []
    if badge.get("room_code"):
        parts.append(f'<span>{_esc(badge["room_code"])}</span>')
    if badge.get("student_no") not in (None, ""):
        if parts:
            parts.append('<span class="meta-diamond"></span>')
        parts.append(f'<span>เลขที่ {_esc(badge["student_no"])}</span>')
    return "".join(parts) or "—"


def _position_html(badge: dict) -> str:
    """พื้นที่กลางขวา: รหัสที่นั่ง pixel / bitmap สำรอง / ชื่อฝ่าย / '—'."""
    label = str(badge.get("big_label") or "—").strip()
    kind = badge.get("kind") or "none"
    if kind == "reserve":
        return badge_art.reserve_svg()
    if kind == "seat" and _PIXEL_CHARS.match(label.upper()):
        code = badge_art.code_glyph_svg(label)
        if code:
            return code
    label_class = (
        "label xsmall" if len(label) > 32
        else "label small" if len(label) > 18
        else "label"
    )
    return f'<div class="{label_class}">{_esc(label)}</div>'


def _badge_html(event: dict, badge: dict) -> str:
    name = str(badge.get("name") or "—")
    if len(name) > 34:
        name_class = "student-name xlong"
    elif len(name) > 26:
        name_class = "student-name long"
    else:
        name_class = "student-name"

    reserve = badge.get("kind") == "reserve"
    badge_class = "badge is-reserve" if reserve else "badge"
    event_name = _esc(event.get("name") or "—")
    pos_en = "RESERVE" if reserve else "POSITION"
    pos_th = "ตำแหน่งสำรอง" if reserve else "ตำแหน่ง"

    return (
        '<div class="sheet">'
        f'<main class="{badge_class}">'
        '<div class="v-divider" aria-hidden="true"></div>'
        '<section class="left-col">'
        '<div class="school-row">'
        '<span class="cross-spark" aria-hidden="true"></span>'
        '<span class="school-title" role="img" aria-label="PIRIYALAI"></span>'
        '<span class="cross-spark" aria-hidden="true"></span>'
        "</div>"
        '<div class="crew-event-block">'
        '<span class="laurel-side laurel-left" aria-hidden="true"></span>'
        '<span class="laurel-side laurel-right" aria-hidden="true"></span>'
        '<div class="ribbon-box">'
        '<span class="crew-word" role="img" aria-label="PIXEL CREW"></span>'
        "</div>"
        '<div class="event-row">'
        '<span class="pixel-dash" aria-hidden="true"></span>'
        f'<div class="event-text">{event_name}</div>'
        '<span class="pixel-dash" aria-hidden="true"></span>'
        "</div>"
        "</div>"
        '<div class="checker-left" aria-hidden="true"></div>'
        '<div class="name-card">'
        '<span class="name-gem left" aria-hidden="true"></span>'
        f'<div class="{name_class}">{_esc(name)}</div>'
        '<span class="name-gem right" aria-hidden="true"></span>'
        "</div>"
        '<div class="meta-pill">'
        f'<div class="meta-text">{_meta_html(badge)}</div>'
        "</div>"
        "</section>"
        '<section class="right-col">'
        '<div class="pos-header-row">'
        '<span class="diamond-cluster" aria-hidden="true"></span>'
        '<div class="pos-pill">'
        '<span class="pos-pill-text">'
        f'<span class="pos-en">{pos_en}</span>'
        '<span class="pos-sep">/</span>'
        f'<span class="pos-th">{pos_th}</span>'
        "</span>"
        "</div>"
        '<span class="diamond-cluster flip" aria-hidden="true"></span>'
        "</div>"
        '<div class="code-area">'
        '<span class="spark-tr" aria-hidden="true"></span>'
        f"{_position_html(badge)}"
        "</div>"
        '<div class="right-foot">'
        '<span class="spark-foot" aria-hidden="true"></span>'
        '<div class="checker-right" aria-hidden="true"></div>'
        '<span class="spark-foot" aria-hidden="true"></span>'
        "</div>"
        "</section>"
        "</main>"
        "</div>"
    )


def build_badges_html(event: dict, badges: list[dict]) -> str:
    """สร้าง HTML เอกสารเดียว — 1 `<div class="sheet">` = 1 หน้า A4 แนวนอน."""
    sheets = "".join(_badge_html(event, badge) for badge in badges or [])
    title = _esc(f"ป้ายชื่อ — {event.get('name') or ''}")
    return (
        '<!doctype html><html lang="th"><head><meta charset="utf-8">'
        f"<title>{title}</title><style>{_css()}</style></head>"
        f"<body>{sheets}</body></html>"
    )


async def build_badge_pdf(event: dict, badges: list[dict]) -> bytes:
    """เรนเดอร์ป้ายทุกใบเป็น PDF ผ่าน Gotenberg (A4 แนวนอน, 1 ป้าย/หน้า)."""
    return await html_to_pdf(build_badges_html(event, badges), paper=A4_LANDSCAPE)
