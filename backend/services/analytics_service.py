"""
📊 Analytics & logistics (cheering) — คำนวณจาก frames จริงของงาน

- prop inventory: ยอดใช้รวม + ใช้พร้อมกันสูงสุด + จำนวนที่ควรสั่ง (เผื่อ 10%)
- seat packing sheet: อุปกรณ์ที่แต่ละที่นั่งต้องใช้ทั้งงาน
- impossible swap: เปลี่ยนอุปกรณ์ในเฟรมที่สั้นกว่า 1.5 วิ (เวลาไม่พอสลับ)
- seat complexity: จำนวนครั้งเปลี่ยนอุปกรณ์ต่อที่นั่ง (heatmap)
- readiness: ที่นั่งที่ผูกนักเรียนแล้ว / ที่นั่งที่ใช้งานได้
"""
import json
import math

import asyncpg

from core.cheering import compute_frame_timings
from core.exceptions import NotFoundError
from core.grid import StandGeometry, normalize_blocked, seat_labels
from core.rbac import require_event_permission

IMPOSSIBLE_SWAP_MS = 1500


def _json(v):
    return json.loads(v) if isinstance(v, str) else v


def _geom(stand) -> StandGeometry:
    return StandGeometry(
        rows=stand["rows"], cols=stand["cols"], sub_rows=stand["sub_rows"],
        sub_cols=stand["sub_cols"], row_direction=stand["row_direction"],
        col_direction=stand["col_direction"],
    )


def _label(stand, idx: int) -> str:
    cols = stand["cols"]
    r, c = divmod(idx, cols)
    rl, cl = seat_labels(r, c, _geom(stand), stand["row_label_style"], stand["col_label_style"],
                         stand["row_label_prefix"], stand["col_label_prefix"])
    return f"{rl}{cl}"


def frame_prop_uses(stand, frame) -> list[tuple[int, int]]:
    """คืน [(seat_idx, prop_id)] ต่อมือ/ที่นั่ง — dual นับ 2 มือ."""
    n = stand["rows"] * stand["cols"]
    gd = _json(frame.get("grid_data"))
    uses: list[tuple[int, int]] = []
    if gd is not None:
        for idx, pid in enumerate(gd[:n]):
            if pid is not None:
                uses.append((idx, int(pid)))
    else:
        gl = _json(frame.get("grid_l")) or []
        gr = _json(frame.get("grid_r")) or []
        for idx in range(n):
            if idx < len(gl) and gl[idx] is not None:
                uses.append((idx, int(gl[idx])))
            if idx < len(gr) and gr[idx] is not None:
                uses.append((idx, int(gr[idx])))
    return uses


def frame_seat_sets(stand, frame) -> dict[int, frozenset]:
    """per-seat set ของ prop id (ใช้ตรวจการเปลี่ยนอุปกรณ์)."""
    out: dict[int, set] = {}
    for idx, pid in frame_prop_uses(stand, frame):
        out.setdefault(idx, set()).add(pid)
    n = stand["rows"] * stand["cols"]
    return {idx: frozenset(out.get(idx, set())) for idx in range(n)}


def suggested_order(max_simultaneous: int) -> int:
    return math.ceil(max_simultaneous * 1.1)


async def analytics_summary(pool: asyncpg.Pool, actor_id: int, event_id: int) -> dict:
    async with pool.acquire() as conn:
        await require_event_permission(conn, actor_id, event_id, "VIEW_STUNTS")
        event = await conn.fetchrow("SELECT id, name FROM events WHERE id = $1 AND deleted_at IS NULL", event_id)
        if not event:
            raise NotFoundError("ไม่พบ event")
        stands = {
            r["id"]: dict(r) for r in await conn.fetch(
                "SELECT * FROM stands WHERE event_id = $1 AND deleted_at IS NULL", event_id,
            )
        }
        props = {
            r["id"]: dict(r) for r in await conn.fetch(
                "SELECT id, name, color_hex FROM props WHERE event_id = $1 AND deleted_at IS NULL ORDER BY order_index, id",
                event_id,
            )
        }
        sections = await conn.fetch(
            "SELECT id, stand_id, bpm, default_beats FROM sections"
            " WHERE event_id = $1 AND deleted_at IS NULL ORDER BY order_index, id", event_id,
        )
        frames_by_section = {}
        for s in sections:
            frames_by_section[s["id"]] = [
                dict(r) for r in await conn.fetch(
                    "SELECT id, section_id, order_index, grid_data, grid_l, grid_r FROM frames"
                    " WHERE section_id = $1 AND deleted_at IS NULL ORDER BY order_index, id", s["id"],
                )
            ]
        roster_seats = {
            (r["stand_id"], r["row_index"], r["col_index"])
            for r in await conn.fetch(
                "SELECT stand_id, row_index, col_index FROM seat_rosters"
                " WHERE event_id = $1 AND deleted_at IS NULL", event_id,
            )
        }

    inventory: dict[int, dict] = {}
    complexity: dict[tuple[int, int], int] = {}
    last_sets: dict[tuple[int, int], frozenset] = {}
    packing: dict[tuple[int, int], set] = {}
    swaps: list[dict] = []

    for sec in sections:
        stand = stands.get(sec["stand_id"])
        if not stand:
            continue
        timed = compute_frame_timings(sec["bpm"], sec["default_beats"], frames_by_section[sec["id"]])
        for fi, f in enumerate(timed):
            uses = frame_prop_uses(stand, f)
            counts: dict[int, int] = {}
            for _, pid in uses:
                counts[pid] = counts.get(pid, 0) + 1
            for pid, cnt in counts.items():
                inv = inventory.setdefault(pid, {"total_uses": 0, "max_simultaneous": 0})
                inv["total_uses"] += cnt
                inv["max_simultaneous"] = max(inv["max_simultaneous"], cnt)
            seat_sets = frame_seat_sets(stand, f)
            for idx, ps in seat_sets.items():
                if ps:
                    packing.setdefault((stand["id"], idx), set()).update(ps)
                prev = last_sets.get((stand["id"], idx))
                if prev is not None and prev != ps:
                    complexity[(stand["id"], idx)] = complexity.get((stand["id"], idx), 0) + 1
                    # เฟรมที่เพิ่งผ่านไปสั้นกว่าเกณฑ์ ⇒ เวลาไม่พอสลับ
                    prev_f = timed[fi - 1] if fi > 0 else None
                    if prev_f is not None and prev_f["duration_ms"] < IMPOSSIBLE_SWAP_MS:
                        swaps.append({
                            "stand_id": stand["id"], "row": idx // stand["cols"],
                            "col": idx % stand["cols"], "label": _label(stand, idx),
                            "from": sorted(prev), "to": sorted(ps),
                            "duration_ms": prev_f["duration_ms"],
                        })
                last_sets[(stand["id"], idx)] = ps

    # total seats (ไม่นับช่องปิด)
    total_seats = 0
    for st in stands.values():
        total_seats += st["rows"] * st["cols"] - len(normalize_blocked(_json(st["blocked_seats"]) or []))
    assigned = len(roster_seats)

    prop_list = []
    for pid, inv in sorted(inventory.items()):
        p = props.get(pid, {"id": pid, "name": f"#{pid}", "color_hex": None})
        prop_list.append({
            "id": pid, "name": p["name"], "color_hex": p["color_hex"],
            "total_uses": inv["total_uses"], "max_simultaneous": inv["max_simultaneous"],
            "suggested_order": suggested_order(inv["max_simultaneous"]),
        })

    complexity_list = [
        {"stand_id": sid, "row": idx // stands[sid]["cols"], "col": idx % stands[sid]["cols"],
         "label": _label(stands[sid], idx), "changes": n}
        for (sid, idx), n in sorted(complexity.items(), key=lambda kv: -kv[1])
    ] if complexity else []

    packing_list = [
        {"stand_id": sid, "row": idx // stands[sid]["cols"], "col": idx % stands[sid]["cols"],
         "label": _label(stands[sid], idx), "props": sorted(pset)}
        for (sid, idx), pset in sorted(packing.items())
    ]

    return {
        "event_id": event["id"], "event_name": event["name"],
        "props": prop_list,
        "seat_complexity": complexity_list,
        "impossible_swaps": swaps,
        "seat_packing": packing_list,
        "readiness": {
            "total_seats": total_seats, "assigned": assigned,
            "percent": round(100 * assigned / total_seats, 1) if total_seats else 0.0,
        },
    }
