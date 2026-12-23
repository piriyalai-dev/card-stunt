"""
📄 Export builders — CSV (ตารางรวม) · ZIP (ภาพกริดทุกฉาก)

ทั้งหมดเป็น **pure functions**: รับแถวข้อมูลธรรมดา (dict) และคืน `bytes`
⇒ service/worker ทำหน้าที่แค่ query + เขียนไฟล์ · เทสต์ได้โดยไม่ต้องมี DB/Redis

ไฟล์ PDF/ใบพิมพ์ย้ายไป `services/export_sheet.py` (HTML → Gotenberg) ทั้งหมด
"""
from __future__ import annotations

import csv
import io
import json
import re
import zipfile
from datetime import date

from PIL import Image, ImageDraw

from core.grid import StandGeometry, extract_plate, normalize_blocked, seat_labels

# ── palette / colors ────────────────────────────────────────────────

WHITE = (255, 255, 255)
EMPTY_CELL = (226, 232, 240)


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
                 stunts: list[dict], rosters: list[dict], *, assigned_only: bool = False) -> list[dict]:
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
                student = roster_index.get((int(stand["id"]), r, c))
                if assigned_only and (not student or not (student.get("student_name") or "").strip()):
                    continue
                row_label, seat_label = seat_labels(
                    r, c, g,
                    stand.get("row_label_style", "alpha"), stand.get("col_label_style", "numeric"),
                    stand.get("row_label_prefix", ""), stand.get("col_label_prefix", ""),
                )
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
              stunts: list[dict], records: list[dict]) -> bytes:
    colors = _color_map(palettes)
    geom_by_stand = {int(s["id"]): _geometry(s) for s in stands}
    buf = io.BytesIO()

    manifest = {
        "event": {"slug": event.get("slug"), "name": event["name"],
                  "event_date": str(event.get("event_date") or "")},
        "generated": str(date.today()),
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
            f"สร้างเมื่อ {date.today().isoformat()}\n\n"
            "stunts/*.png = ภาพกริดเต็มของแต่ละฉาก (ตามด้าน A/B)\n"
            "seats.csv   = ตารางรวมรายที่นั่ง (ด้าน, รหัสสีทุกช่อง, รหัสล็อกอิน)\n"
            "manifest.json = ลำดับฉาก + รายการสี\n"
        ).encode("utf-8"))

    return buf.getvalue()
