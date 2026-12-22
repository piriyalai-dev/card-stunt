"""Build the immutable check-in snapshot from persisted event data.

Seat rosters and reserve assignments define physical roles. The room roster
adds active classmates independently of seating and reserve assignments.
"""
from __future__ import annotations

import json
from collections import Counter

import asyncpg

from core.grid import StandGeometry, normalize_blocked, normalize_zones, seat_labels
from services.sso_service import normalize_student_code


def _json(value) -> list:
    if value is None:
        return []
    if isinstance(value, str):
        try:
            return json.loads(value)
        except (TypeError, ValueError):
            return []
    return value


def _blocked(stand) -> set[tuple[int, int]]:
    try:
        return set(normalize_blocked(_json(stand["blocked_seats"])))
    except Exception:
        return set()


def _zone_for(zones: list[dict], row: int, col: int) -> str:
    for zone in zones:
        name = (zone.get("name") or "").strip() if isinstance(zone, dict) else ""
        if not name:
            continue
        for cell in zone.get("cells") or []:
            if int(cell.get("row", -1)) == row and int(cell.get("col", -1)) == col:
                return name
    return "default"


async def user_map(conn) -> tuple[dict[int, int], dict[str, int]]:
    rows = await conn.fetch(
        "SELECT id, pirivoice_user_id, student_code FROM users WHERE deleted_at IS NULL"
    )
    by_pv = {int(r["pirivoice_user_id"]): int(r["id"]) for r in rows if r["pirivoice_user_id"] is not None}
    by_code = {
        code: int(r["id"])
        for r in rows if (code := normalize_student_code(r["student_code"]))
    }
    return by_pv, by_code


async def open_field_run(conn, event_id: int):
    return await conn.fetchval(
        "SELECT run_id FROM field_runs WHERE event_id=$1 AND ended_at IS NULL "
        "AND deleted_at IS NULL LIMIT 1",
        event_id,
    )


async def build_snapshot(conn, event_id: int) -> dict:
    """Return seats, people and pre-flight diagnostics for a new round."""
    stands = await conn.fetch(
        "SELECT * FROM stands WHERE event_id=$1 AND deleted_at IS NULL ORDER BY id",
        event_id,
    )
    if not stands:
        return {"seats": [], "people": [], "warnings": [], "field_run_id": None,
                "meta": {"stand_count": 0, "rosters": 0, "reserves": 0}}

    stand_by_id = {int(s["id"]): s for s in stands}
    geom: dict[int, StandGeometry] = {}
    zones_by_stand: dict[int, list] = {}
    blocked_by_stand: dict[int, set] = {}
    for s in stands:
        sid = int(s["id"])
        geom[sid] = StandGeometry(
            rows=int(s["rows"]), cols=int(s["cols"]),
            sub_rows=int(s["sub_rows"]), sub_cols=int(s["sub_cols"]),
            row_direction=s["row_direction"], col_direction=s["col_direction"],
        )
        blocked_by_stand[sid] = _blocked(s)
        try:
            zones_by_stand[sid] = normalize_zones(_json(s["zones"]), geom[sid], _json(s["blocked_seats"]))
        except Exception:
            zones_by_stand[sid] = _json(s["zones"])

    roster_rows = await conn.fetch(
        "SELECT id, stand_id, row_index, col_index, row_label, seat_label,"
        "       student_code, student_name, pirivoice_user_id, classroom, note"
        " FROM seat_rosters WHERE event_id=$1 AND deleted_at IS NULL"
        " ORDER BY stand_id, row_index, col_index, id",
        event_id,
    )
    by_pv, by_code = await user_map(conn)

    warnings: list[dict] = []
    seats: list[dict] = []
    people: list[dict] = []
    roster_seat_keys: set[str] = set()
    seated_pv: set[int] = set()
    seated_codes: set[str] = set()
    roster_people_count: dict[str, int] = Counter()
    duplicate_positions: list[str] = []
    assigned_seats: set[tuple[int, int, int]] = set()

    for r in roster_rows:
        sid = int(r["stand_id"])
        stand = stand_by_id.get(sid)
        if stand is None:
            continue
        g = geom[sid]
        row, col = int(r["row_index"]), int(r["col_index"])
        if not (0 <= row < g.rows and 0 <= col < g.cols):
            warnings.append({"code": "seat_out_of_bounds", "message": f"ที่นั่ง {r['student_name']} อยู่นอกผังแสตน", "ref": f"roster:{r['id']}"})
            continue
        computed_row, computed_col = seat_labels(
            row, col, g, stand["row_label_style"], stand["col_label_style"],
            stand["row_label_prefix"] or "", stand["col_label_prefix"] or "",
        )
        row_label = (r["row_label"] or computed_row).strip()
        col_label = (r["seat_label"] or computed_col).strip()
        label = f"{row_label}{col_label}"
        seat_key = f"{sid}:{label}"
        if seat_key in roster_seat_keys:
            duplicate_positions.append(label)
            warnings.append({"code": "duplicate_seat", "message": f"มีชื่อซ้อนที่ {label}", "ref": seat_key})
            continue
        roster_seat_keys.add(seat_key)
        assigned_seats.add((sid, row, col))
        blocked = (row, col) in blocked_by_stand[sid]
        pv = r["pirivoice_user_id"]
        code = normalize_student_code(r["student_code"])
        if pv is not None:
            seated_pv.add(int(pv))
        if code:
            seated_codes.add(code)
        person_key = f"person:{int(pv)}" if pv is not None else f"roster:{int(r['id'])}"
        room = (r["classroom"] or "").strip() or "ไม่ระบุห้อง"
        roster_people_count[room] += 1
        seats.append({
            "seat_key": seat_key, "stand_id": sid, "row_index": row, "col_index": col,
            "label": label, "zone": _zone_for(zones_by_stand[sid], row, col),
            "owner_key": person_key, "required": not blocked,
            "blocked": blocked,
        })
        people.append({
            "person_key": person_key,
            "user_id": by_pv.get(int(pv)) if pv is not None else by_code.get(code or ""),
            "student_code": code,
            "display_name": r["student_name"],
            "room": room,
            "seat_key": seat_key,
            "is_reserve": False,
            "reserve_zone": None,
        })
        if blocked:
            warnings.append({"code": "seat_blocked", "message": f"{label} มีชื่อแต่เป็นที่นั่งปิด", "ref": seat_key})

    # Reserves come from the event's system position "สำรอง"; a person who
    # already owns a seat is never duplicated as a reserve.
    reserve_rows = await conn.fetch(
        "SELECT pa.id, pa.pirivoice_user_id, pa.student_code, pa.student_name,"
        "       pa.nickname, pa.classroom"
        " FROM position_assignments pa"
        " JOIN positions p ON p.id=pa.position_id AND p.deleted_at IS NULL"
        " WHERE pa.event_id=$1 AND pa.deleted_at IS NULL AND p.system_key='reserve'"
        " ORDER BY pa.classroom NULLS LAST, pa.student_name, pa.id",
        event_id,
    )
    reserve_count = 0
    for r in reserve_rows:
        pv = r["pirivoice_user_id"]
        code = normalize_student_code(r["student_code"])
        if (pv is not None and int(pv) in seated_pv) or (code and code in seated_codes):
            continue
        key = f"person:{int(pv)}" if pv is not None else f"reserve:{int(r['id'])}"
        if any(p["person_key"] == key for p in people):
            continue
        room = (r["classroom"] or "").strip() or "ไม่ระบุห้อง"
        reserve_count += 1
        people.append({
            "person_key": key,
            "user_id": by_pv.get(int(pv)) if pv is not None else by_code.get(code or ""),
            "student_code": code,
            "display_name": r["student_name"],
            "room": room,
            "seat_key": None,
            "is_reserve": True,
            "reserve_zone": "default",
        })

    # Diagnostics shown before opening the round.
    if duplicate_positions:
        warnings.append({"code": "duplicate_positions", "message": f"ตำแหน่งซ้ำ {len(duplicate_positions)} รายการ", "count": len(duplicate_positions)})
    rooms_missing = [p["display_name"] for p in people if p["room"] == "ไม่ระบุห้อง"]
    if rooms_missing:
        warnings.append({"code": "missing_room", "message": f"ไม่มีชื่อห้อง {len(rooms_missing)} คน", "count": len(rooms_missing)})
    empty_rows: list[str] = []
    for s in stands:
        sid = int(s["id"])
        for row_index in range(int(s["rows"])):
            if not any((sid, row_index, c) in assigned_seats for c in range(int(s["cols"]))):
                empty_rows.append(f"{s['name']} แถว {row_index + 1}")
    if empty_rows:
        warnings.append({"code": "empty_rows", "message": f"มีแถวที่ยังไม่มีรายชื่อ {len(empty_rows)} แถว", "count": len(empty_rows)})
    physical = 0
    for s in stands:
        sid = int(s["id"])
        for row in range(int(s["rows"])):
            for col in range(int(s["cols"])):
                if (row, col) not in blocked_by_stand[sid]:
                    physical += 1
    unowned = max(0, physical - len(assigned_seats))
    if unowned:
        warnings.append({"code": "seats_without_owner", "message": f"ยังไม่มีตัวจริง {unowned} ที่นั่งจากทั้งหมด {physical} ที่", "count": unowned})
    if not reserve_count:
        warnings.append({"code": "no_reserves", "message": "ยังไม่มีรายชื่อตำแหน่งสำรองของงานนี้", "count": 0})

    run_id = await open_field_run(conn, event_id)
    return {
        "seats": seats,
        "people": people,
        "warnings": warnings,
        "field_run_id": run_id,
        "meta": {
            "stand_count": len(stands), "rosters": len(seats), "reserves": reserve_count,
            "physical_seats": physical, "unowned_seats": unowned,
            "warnings": warnings,
        },
    }
