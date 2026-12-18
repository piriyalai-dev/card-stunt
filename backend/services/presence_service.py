"""
🎯 Student readiness — authoritative snapshot for the admin readiness page.

หลักการ:
- เริ่มจาก `seat_rosters` (ไม่ใช่ presence) ⇒ คนที่ไม่เคยเชื่อมต่อยังปรากฏเป็น `unknown`
- ใช้ `presence.snapshot()` เป็นแหล่ง state/RTT/ACK; project เฉพาะฟิลด์ที่ปลอดภัย
  (ห้ามคืน `pending_n`, `user_id`, sid เต็ม)
- cue delivery ใช้ **primary session เท่านั้น** (ไม่ mix RTT ของแท็บ A กับ ACK ของแท็บ B)
- ETag hash canonical ที่ตัด absolute timestamps ออก ⇒ poll 3 วิ ได้ 304 เมื่อ state ไม่เปลี่ยน
- Redis ล่ม/flag ปิด → คืน layout + roster ต่อ ไม่รายงานเทาเป็นแดงปลอม
"""
from __future__ import annotations

import hashlib
from typing import Optional

import asyncpg

from core import presence
from core.cache import etag_for
from core.config import settings
from core.exceptions import ForbiddenError, NotFoundError, ServiceUnavailableError
from core.grid import StandGeometry, normalize_blocked, seat_labels
from core.live_state_cache import live_state_cache
from core.rbac import (
    authorized_scope_cells, require_event_any_permission, require_event_permission,
    require_pilot_grant,
)
from services import stands_service
from services.rosters_service import ROSTER_IDENTITY_COLS

READINESS_PERMISSIONS = ("CONTROL_LIVE", "VIEW_ROSTERS")
PILOT_READINESS_SCOPES = ("field.read", "conductor", "attendance.read")
MAX_SESSIONS_PER_SEAT = 5


def _sid_short(sid: str) -> str:
    """stable label โดยไม่เปิดเผย sid แม้แต่ prefix."""
    return hashlib.sha256(str(sid).encode("utf-8")).hexdigest()[:8]


def _cue_state(
    primary: Optional[dict], live_seq: int, current_stunt_id: Optional[int],
    ack_enabled: bool, now: int,
) -> dict:
    empty = {
        "state": "none", "received_seq": 0, "applied_seq": 0,
        "live_displayed": False, "ack_stunt_id": None, "ack_age_ms": None,
    }
    if not ack_enabled or live_seq <= 0 or not primary:
        return empty

    received = int(primary.get("received_seq", 0) or 0)
    applied = int(primary.get("applied_seq", 0) or 0)
    displayed = bool(int(primary.get("live_displayed", 0) or 0))
    ack_stunt = int(primary.get("ack_stunt_id", 0) or 0) or None
    ack_ms = int(primary.get("ack_applied_ms", 0) or primary.get("ack_received_ms", 0) or 0)
    has_ack = bool(received or applied or displayed or ack_ms)

    if not has_ack:
        state = "none"
    elif received < live_seq:
        state = "stale"
    elif displayed and applied >= live_seq and (
        current_stunt_id is None or ack_stunt == int(current_stunt_id)
    ):
        state = "synced"
    else:
        # รวม "manual" (แสดงฉากอื่นอยู่) — drawer แยกข้อความด้วย live_displayed=false
        state = "received_not_applied"

    return {
        "state": state,
        "received_seq": received,
        "applied_seq": applied,
        "live_displayed": displayed,
        "ack_stunt_id": ack_stunt,
        "ack_age_ms": (now - ack_ms) if ack_ms else None,
    }


def _network_from(primary: Optional[dict]) -> dict:
    if not primary:
        return {
            "visibility": None, "mode": None, "cache_ok": None,
            "srtt_ms": None, "jitter_ms": None,
        }
    srtt = int(primary.get("srtt", 0) or 0)
    jitter = float(primary.get("jitter", 0) or 0)
    return {
        "visibility": primary.get("visibility") or None,
        "mode": primary.get("mode") or None,
        "cache_ok": bool(int(primary.get("cache_ok", 0) or 0)),
        "srtt_ms": srtt or None,
        "jitter_ms": jitter or None,
    }


def _sessions_out(
    sessions: list[dict], primary_sid: Optional[str], live_seq: int,
    current_stunt_id: Optional[int], ack_enabled: bool, now: int,
) -> list[dict]:
    ordered = sorted(
        sessions,
        key=lambda s: (s.get("sid") != primary_sid, -int(s.get("last_verified_ms", 0) or 0)),
    )
    out = []
    for sess in ordered[:MAX_SESSIONS_PER_SEAT]:
        out.append({
            "sid_short": _sid_short(sess.get("sid", "")),
            "primary": sess.get("sid") == primary_sid,
            "visibility": sess.get("visibility") or None,
            "mode": sess.get("mode") or None,
            "cue_state": _cue_state(
                sess, live_seq, current_stunt_id, ack_enabled, now,
            )["state"],
            "last_verified_ms": int(sess.get("last_verified_ms", 0) or 0) or None,
        })
    return out


def _canonical(body: dict) -> dict:
    """ตัด timestamps/RTT ออกจาก ETag — state เปลี่ยนเมื่อไร ETag เปลี่ยน, pong ปกติไม่ทำ."""
    stands = []
    for stand in body["stands"]:
        stands.append({
            "id": stand["id"], "name": stand["name"],
            "rows": stand["rows"], "cols": stand["cols"],
            "sub_rows": stand["sub_rows"], "sub_cols": stand["sub_cols"],
            "row_direction": stand["row_direction"], "col_direction": stand["col_direction"],
            "row_label_style": stand["row_label_style"], "col_label_style": stand["col_label_style"],
            "row_label_prefix": stand["row_label_prefix"],
            "col_label_prefix": stand["col_label_prefix"],
            "blocked_seats": stand["blocked_seats"],
            "seats": [
                {
                    "roster_id": seat["roster_id"],
                    "row_index": seat["row_index"], "col_index": seat["col_index"],
                    "row_label": seat["row_label"], "seat_label": seat["seat_label"],
                    "student_name": seat["student_name"], "student_code": seat["student_code"],
                    "state": seat["state"], "reason": seat["reason"],
                    "ever_connected": seat["ever_connected"],
                    "network": {
                        "visibility": seat["network"]["visibility"],
                        "mode": seat["network"]["mode"],
                        "cache_ok": seat["network"]["cache_ok"],
                    },
                    "cue": {
                        "state": seat["cue"]["state"],
                        "received_seq": seat["cue"]["received_seq"],
                        "applied_seq": seat["cue"]["applied_seq"],
                        "live_displayed": seat["cue"]["live_displayed"],
                        "ack_stunt_id": seat["cue"]["ack_stunt_id"],
                    },
                    "sessions": [
                        {
                            "sid_short": s["sid_short"], "primary": s["primary"],
                            "visibility": s["visibility"], "mode": s["mode"],
                            "cue_state": s["cue_state"],
                        }
                        for s in seat["sessions"]
                    ],
                }
                for seat in stand["seats"]
            ],
        })
    return {
        "event_id": body["event_id"],
        "slug": body["slug"],
        "presence_enabled": body["presence_enabled"],
        "presence_available": body["presence_available"],
        "presence_mode": body.get("presence_mode", "normal"),
        "cue_ack_enabled": body["cue_ack_enabled"],
        "live": body["live"],
        "summary": body["summary"],
        "stands": stands,
    }


async def event_readiness(
    pool: asyncpg.Pool, *, actor_id: int, event_id: int,
) -> tuple[dict, str]:
    """คืน (response_body, etag). raise NotFoundError/ForbiddenError."""
    event_id = int(event_id)
    async with pool.acquire() as conn, conn.transaction(isolation="repeatable_read", readonly=True):
        await require_event_any_permission(conn, actor_id, event_id, READINESS_PERMISSIONS)
        ev = await conn.fetchrow(
            "SELECT id, slug, field_state, published_version, live_stunt_id, live_is_active, live_seq"
            " FROM events WHERE id = $1 AND deleted_at IS NULL",
            event_id,
        )
        if not ev:
            raise NotFoundError("ไม่พบ event")
        all_roster = True
        allowed_roster_cells: set[tuple[int, int, int]] = set()
        if ev["field_state"] != "legacy":
            await require_pilot_grant(conn, actor_id, event_id, PILOT_READINESS_SCOPES)
            can_view_rosters = True
            try:
                await require_event_permission(conn, actor_id, event_id, "VIEW_ROSTERS")
            except ForbiddenError:
                can_view_rosters = False
            all_roster, allowed_roster_cells = (
                await authorized_scope_cells(conn, actor_id, event_id, "roster.read")
                if can_view_rosters else (False, set())
            )
        stand_rows = await conn.fetch(
            "SELECT * FROM stands WHERE event_id = $1 AND deleted_at IS NULL ORDER BY id",
            event_id,
        )
        roster_rows = await conn.fetch(
            f"SELECT {ROSTER_IDENTITY_COLS} FROM seat_rosters"
            " WHERE event_id = $1 AND deleted_at IS NULL"
            " ORDER BY stand_id, row_index, col_index, id",
            event_id,
        )

    stands = [stands_service._out(r) for r in stand_rows]
    rosters = [dict(r) for r in roster_rows]
    now = presence.now_ms()

    presence_enabled = bool(settings.PRESENCE_ENABLED)
    presence_available = False
    presence_mode = "normal"
    identities: dict[str, dict] = {}
    if presence_enabled:
        try:
            presence_mode = await presence.event_state(event_id)
        except ServiceUnavailableError:
            presence_mode = "normal"
        try:
            snap = await presence.snapshot(event_id, now, event_mode=presence_mode)
            identities = {item["identity"]: item for item in snap["identities"]}
            presence_available = True
        except ServiceUnavailableError:
            presence_available = False

    # live state: cache (สดสุด ≤5s) → peek → event row
    live: dict | None = None
    try:
        live = await live_state_cache.get(
            pool, event_id, max_age=settings.LIVE_STATE_SYNC_TTL_SECONDS,
        )
    except Exception:  # noqa: BLE001 — DB ล่มยังใช้ cache/event row
        live = live_state_cache.peek(event_id)
    if live is None:
        live = {
            "live_seq": int(ev["live_seq"] or 0),
            "current_stunt_id": ev["live_stunt_id"],
            "current_index": None,
            "total": None,
            "is_active": bool(ev["live_is_active"]),
            "published_version": int(ev["published_version"] or 0),
        }
    live_seq = int(live.get("live_seq", 0) or 0)
    current_stunt_id = live.get("current_stunt_id")
    ack_enabled = bool(settings.LIVE_ACK_ENABLED)

    stand_by_id = {int(s["id"]): s for s in stands}
    geometry: dict[int, StandGeometry] = {}
    blocked_by_stand: dict[int, set[tuple[int, int]]] = {}
    for stand in stands:
        sid = int(stand["id"])
        geometry[sid] = StandGeometry(
            rows=stand["rows"], cols=stand["cols"],
            sub_rows=stand["sub_rows"], sub_cols=stand["sub_cols"],
            row_direction=stand["row_direction"], col_direction=stand["col_direction"],
        )
        blocked_by_stand[sid] = set(normalize_blocked(stand["blocked_seats"]))

    seats_by_stand: dict[int, list[dict]] = {sid: [] for sid in stand_by_id}
    used_identities: set[str] = set()
    used_cells: set[tuple[int, int, int]] = set()
    unmapped = 0

    for roster in rosters:
        stand_id = int(roster["stand_id"])
        stand = stand_by_id.get(stand_id)
        row = int(roster["row_index"])
        col = int(roster["col_index"])
        if stand is None or stand_id not in geometry:
            unmapped += 1
            continue
        g = geometry[stand_id]
        if not (0 <= row < g.rows and 0 <= col < g.cols):
            unmapped += 1
            continue
        cell = (stand_id, row, col)
        if (row, col) in blocked_by_stand[stand_id] or cell in used_cells:
            # blocked หรือ roster ซ้อนช่องเดิม (ข้อมูลเก่า) — แสดงเฉพาะแถวแรก
            unmapped += 1
            continue
        used_cells.add(cell)

        identity = presence.identity_key(
            roster["pirivoice_user_id"], roster["student_code"],
        )
        if identity:
            used_identities.add(identity)
        item = identities.get(identity) if identity else None

        row_label, seat_label = seat_labels(
            row, col, g, stand["row_label_style"], stand["col_label_style"],
            stand["row_label_prefix"], stand["col_label_prefix"],
        )

        if item is not None:
            primary = presence.select_primary_session(item["sessions"], now)
            primary_sid = (primary or {}).get("sid")
            state = item["state"]
            reason = item.get("reason")
            sessions_raw = item.get("sessions", [])
            ever_connected = bool(item.get("ever_connected"))
            last_verified = int(item.get("last_verified_ms", 0) or 0) or None
            last_http = int(item.get("last_http_ms", 0) or 0) or None
            next_at = item.get("next_state_at_ms")
            probe_interval_ms = item.get("probe_interval_ms")
            warn_after_ms = item.get("warn_after_ms")
            offline_after_ms = item.get("offline_after_ms")
        else:
            primary = None
            primary_sid = None
            sessions_raw = []
            ever_connected = False
            last_verified = None
            last_http = None
            next_at = None
            default_interval, default_mode = presence.session_probe_interval(
                None, presence_mode,
            )
            thresholds = presence.thresholds_for(default_interval, default_mode)
            probe_interval_ms = thresholds["probe_interval_ms"]
            warn_after_ms = thresholds["warn_after_ms"]
            offline_after_ms = thresholds["offline_after_ms"]
            if not presence_enabled:
                state, reason = "unknown", "presence_disabled"
            elif not presence_available:
                state, reason = "unknown", "presence_unavailable"
            else:
                state, reason = "unknown", ("no_identity" if identity is None else None)

        show_student = all_roster or cell in allowed_roster_cells
        seats_by_stand[stand_id].append({
            "roster_id": roster["id"],
            "row_index": row,
            "col_index": col,
            "row_label": row_label,
            "seat_label": seat_label,
            "student_name": roster["student_name"] if show_student else "",
            "student_code": roster["student_code"] if show_student else None,
            "state": state,
            "reason": reason,
            "ever_connected": ever_connected,
            "last_verified_ms": last_verified,
            "last_http_ms": last_http,
            "next_state_at_ms": int(next_at) if next_at else None,
            "probe_interval_ms": int(probe_interval_ms or 0) or None,
            "warn_after_ms": int(warn_after_ms or 0) or None,
            "offline_after_ms": int(offline_after_ms or 0) or None,
            "cue": _cue_state(
                primary, live_seq, current_stunt_id, ack_enabled, now,
            ),
            "network": _network_from(primary),
            "sessions": _sessions_out(
                sessions_raw, primary_sid, live_seq, current_stunt_id, ack_enabled, now,
            ),
        })

    # summary
    total_seats = 0
    blocked_total = 0
    for stand in stands:
        sid = int(stand["id"])
        g = geometry[sid]
        blocked = blocked_by_stand[sid]
        valid_blocked = sum(1 for r, c in blocked if 0 <= r < g.rows and 0 <= c < g.cols)
        blocked_total += valid_blocked
        total_seats += max(0, g.rows * g.cols - valid_blocked)

    network_counts = {"healthy": 0, "degraded": 0, "unreachable": 0, "unknown": 0}
    cue_counts = {"synced": 0, "received_not_applied": 0, "stale": 0, "none": 0}
    for seats in seats_by_stand.values():
        for seat in seats:
            network_counts[seat["state"]] += 1
            cue_counts[seat["cue"]["state"]] += 1

    assigned = sum(len(v) for v in seats_by_stand.values())
    summary = {
        "seats_total": total_seats,
        "blocked": blocked_total,
        "assigned": assigned,
        "empty": max(0, total_seats - assigned),
        "unmapped": unmapped,
        "healthy": network_counts["healthy"],
        "degraded": network_counts["degraded"],
        "unreachable": network_counts["unreachable"],
        "unknown": network_counts["unknown"],
        "unassigned_identities": len(set(identities) - used_identities),
        "cue": cue_counts,
    }

    body = {
        "event_id": event_id,
        "slug": ev["slug"],
        "generated_ms": now,
        "data_age_ms": live_state_cache.age_ms(event_id) or 0,
        "presence_enabled": presence_enabled,
        "presence_available": presence_available,
        "presence_mode": presence_mode,
        "cue_ack_enabled": ack_enabled,
        "live": {
            "live_seq": live_seq,
            "current_stunt_id": current_stunt_id,
            "current_index": live.get("current_index"),
            "total": live.get("total"),
            "is_active": bool(live.get("is_active")),
            "published_version": int(live.get("published_version", 0) or 0),
        },
        "summary": summary,
        "stands": [
            {
                "id": int(stand["id"]),
                "name": stand["name"],
                "rows": stand["rows"],
                "cols": stand["cols"],
                "sub_rows": stand["sub_rows"],
                "sub_cols": stand["sub_cols"],
                "row_direction": stand["row_direction"],
                "col_direction": stand["col_direction"],
                "row_label_style": stand["row_label_style"],
                "col_label_style": stand["col_label_style"],
                "row_label_prefix": stand["row_label_prefix"],
                "col_label_prefix": stand["col_label_prefix"],
                "blocked_seats": [
                    {"row": r, "col": c}
                    for r, c in sorted(blocked_by_stand[int(stand["id"])])
                ],
                "seats": sorted(
                    seats_by_stand[int(stand["id"])],
                    key=lambda s: (s["row_index"], s["col_index"]),
                ),
            }
            for stand in stands
        ],
    }
    return body, etag_for(_canonical(body))
