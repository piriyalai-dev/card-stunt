"""Round-scoped attendance and verified viewer connection diagnostics."""

import asyncio
import json
import logging
from datetime import datetime

import asyncpg

from core.config import settings
from core.exceptions import ConflictError, ForbiddenError, NotFoundError
from core.grid import normalize_blocked
from core.logger import AuditLogger
from core.rbac import (
    authorized_scope_cells, require_event_any_permission, require_event_permission,
    require_field_grant,
)
from services.attendance_export import build_attendance_xlsx
from services.presence_service import READINESS_PERMISSIONS

logger = logging.getLogger(__name__)

ROUND_LIMIT = 30
SAMPLE_LIMIT = 60


async def _check_event(
    conn: asyncpg.Connection, actor_id: int, event_id: int, *, manage: bool = False,
) -> str:
    if manage:
        await require_event_permission(conn, actor_id, event_id, "CONTROL_LIVE")
    else:
        await require_event_any_permission(conn, actor_id, event_id, READINESS_PERMISSIONS)
    field_state = await conn.fetchval("""
        SELECT field_state FROM events
        WHERE id = $1 AND project_mode = 'card_stunt' AND deleted_at IS NULL
    """, event_id)
    if field_state is None:
        raise NotFoundError("ไม่พบกิจกรรมแปรอักษร")
    if field_state != "legacy":
        scope = "conductor" if manage else "attendance.read"
        await require_field_grant(conn, actor_id, event_id, scope, lock=manage)
    return field_state


async def list_rounds(
    pool: asyncpg.Pool, actor_id: int, event_id: int, before: int | None,
) -> dict:
    async with pool.acquire() as conn, conn.transaction(isolation="repeatable_read", readonly=True):
        await _check_event(conn, actor_id, event_id)
        active = await conn.fetchval("""
            SELECT id FROM attendance_rounds
            WHERE event_id = $1 AND ended_at IS NULL AND deleted_at IS NULL
        """, event_id)
        rows = await conn.fetch("""
            SELECT id, started_at, ended_at FROM attendance_rounds
            WHERE event_id = $1 AND deleted_at IS NULL AND ($2::int IS NULL OR id < $2)
            ORDER BY id DESC LIMIT $3
        """, event_id, before, ROUND_LIMIT + 1)
    items = [dict(row) for row in rows[:ROUND_LIMIT]]
    return {
        "active_round_id": active,
        "items": items,
        "next_before": items[-1]["id"] if len(rows) > ROUND_LIMIT else None,
        "presence_enabled": settings.PRESENCE_ENABLED,
    }


async def start_round(pool: asyncpg.Pool, actor_id: int, event_id: int) -> dict:
    async with pool.acquire() as conn, conn.transaction():
        await _check_event(conn, actor_id, event_id, manage=True)
        # Both snapshots use the same statement snapshot. Historical reports survive roster edits.
        row = await conn.fetchrow("""
            WITH layout AS MATERIALIZED (
                SELECT id, name, rows, cols, row_direction, col_direction, row_label_style,
                       col_label_style, row_label_prefix, col_label_prefix, blocked_seats
                FROM stands WHERE event_id = $1 AND deleted_at IS NULL
            ), opened AS (
                INSERT INTO attendance_rounds (event_id, stands)
                SELECT $1, COALESCE(jsonb_agg(to_jsonb(layout) ORDER BY id), '[]'::jsonb) FROM layout
                ON CONFLICT (event_id) WHERE ended_at IS NULL AND deleted_at IS NULL DO NOTHING
                RETURNING id, started_at, ended_at
            ), roster AS (
                INSERT INTO attendance_members (
                    round_id, roster_id, identity, stand_id, row_index, col_index,
                    row_label, seat_label, student_name, student_code
                )
                SELECT opened.id, r.id,
                       CASE WHEN r.pirivoice_user_id IS NOT NULL THEN 'pv:' || r.pirivoice_user_id
                            ELSE 'sc:' || NULLIF(btrim(r.student_code), '') END,
                       r.stand_id, r.row_index, r.col_index, r.row_label, r.seat_label,
                       r.student_name, r.student_code
                FROM opened CROSS JOIN seat_rosters r JOIN layout ON layout.id = r.stand_id
                WHERE r.event_id = $1 AND r.deleted_at IS NULL
            )
            SELECT id, started_at, ended_at FROM opened
        """, event_id)
        if row is None:
            raise ConflictError("มีรอบเช็กชื่อกำลังเปิดอยู่")
        await AuditLogger("attendance").log(
            conn, "START_ATTENDANCE_ROUND", str(actor_id), "web", user_id=actor_id,
            entity_type="attendance_round", entity_id=str(row["id"]), new_values={"event_id": event_id},
        )
    return dict(row)


async def _lock_round(conn: asyncpg.Connection, event_id: int, round_id: int) -> asyncpg.Record:
    row = await conn.fetchrow("""
        SELECT id, started_at, ended_at FROM attendance_rounds
        WHERE id = $1 AND event_id = $2 AND deleted_at IS NULL FOR UPDATE
    """, round_id, event_id)
    if row is None:
        raise NotFoundError("ไม่พบรอบเช็กชื่อ")
    return row


async def stop_round(pool: asyncpg.Pool, actor_id: int, event_id: int, round_id: int) -> dict:
    async with pool.acquire() as conn, conn.transaction():
        await _check_event(conn, actor_id, event_id, manage=True)
        row = await _lock_round(conn, event_id, round_id)
        if row["ended_at"] is not None:
            return dict(row)
        row = await conn.fetchrow("""
            UPDATE attendance_rounds SET ended_at = GREATEST(clock_timestamp(), started_at)
            WHERE id = $1 AND deleted_at IS NULL RETURNING id, started_at, ended_at
        """, round_id)
        await AuditLogger("attendance").log(
            conn, "STOP_ATTENDANCE_ROUND", str(actor_id), "web", user_id=actor_id,
            entity_type="attendance_round", entity_id=str(round_id),
            new_values={"event_id": event_id, "ended_at": row["ended_at"]},
        )
    return dict(row)


async def delete_round(pool: asyncpg.Pool, actor_id: int, event_id: int, round_id: int) -> None:
    async with pool.acquire() as conn, conn.transaction():
        await _check_event(conn, actor_id, event_id, manage=True)
        round_row = await _lock_round(conn, event_id, round_id)
        deleted_at = await conn.fetchval("""
            UPDATE attendance_rounds
            SET deleted_at = statement_timestamp(),
                ended_at = COALESCE(ended_at, GREATEST(statement_timestamp(), started_at))
            WHERE id = $1 AND deleted_at IS NULL
            RETURNING deleted_at
        """, round_id)
        await AuditLogger("attendance").log(
            conn, "DELETE_ATTENDANCE_ROUND", str(actor_id), "web", user_id=actor_id,
            entity_type="attendance_round", entity_id=str(round_id),
            old_values={"event_id": event_id, "ended_at": round_row["ended_at"]},
            new_values={"deleted_at": deleted_at},
        )


async def _round_snapshot(conn: asyncpg.Connection, event_id: int, round_id: int) -> dict:
    row = await conn.fetchrow("""
        SELECT id, started_at, ended_at, stands FROM attendance_rounds
        WHERE id = $1 AND event_id = $2 AND deleted_at IS NULL
    """, round_id, event_id)
    if row is None:
        raise NotFoundError("ไม่พบรอบเช็กชื่อ")
    members = await conn.fetch("""
        SELECT roster_id, stand_id, row_index, col_index, row_label, seat_label,
               student_name, student_code, first_seen_at, last_seen_at
        FROM attendance_members WHERE round_id = $1 AND deleted_at IS NULL
        ORDER BY stand_id, row_index, col_index, roster_id
    """, round_id)
    stands = json.loads(row["stands"]) if isinstance(row["stands"], str) else row["stands"]
    return {**dict(row), "stands": stands, "members": [dict(member) for member in members]}


async def round_detail(pool: asyncpg.Pool, actor_id: int, event_id: int, round_id: int) -> dict:
    async with pool.acquire() as conn, conn.transaction(isolation="repeatable_read", readonly=True):
        field_state = await _check_event(conn, actor_id, event_id)
        detail = await _round_snapshot(conn, event_id, round_id)
        if field_state != "legacy":
            can_view_rosters = True
            try:
                await require_event_permission(conn, actor_id, event_id, "VIEW_ROSTERS")
            except ForbiddenError:
                can_view_rosters = False
            all_roster, allowed_cells = (
                await authorized_scope_cells(conn, actor_id, event_id, "roster.read")
                if can_view_rosters else (False, set())
            )
            for member in detail["members"]:
                cell = (member["stand_id"], member["row_index"], member["col_index"])
                if not (all_roster or cell in allowed_cells):
                    member["student_name"] = ""
                    member["student_code"] = None
        if detail["ended_at"] is not None:
            rows = await conn.fetch("""
                SELECT roster_id, bool_or(late OR srtt_ms > $2 OR jitter_ms > $3) AS degraded
                FROM attendance_network_samples
                WHERE round_id = $1 AND deleted_at IS NULL
                GROUP BY roster_id
            """, round_id, settings.PRESENCE_RTT_WARN_MS, settings.PRESENCE_JITTER_WARN_MS)
            states = {row["roster_id"]: "degraded" if row["degraded"] else "healthy" for row in rows}
            for member in detail["members"]:
                member["round_network"] = states.get(member["roster_id"])
    for stand in detail["stands"]:
        stand["blocked_seats"] = [
            {"row": r, "col": c} for r, c in normalize_blocked(stand["blocked_seats"])
        ]
    return {**detail, "presence_enabled": settings.PRESENCE_ENABLED}


async def export_round(pool: asyncpg.Pool, actor_id: int, event_id: int, round_id: int) -> bytes:
    async with pool.acquire() as conn, conn.transaction(isolation="repeatable_read", readonly=True):
        field_state = await _check_event(conn, actor_id, event_id)
        await require_event_permission(conn, actor_id, event_id, "EXPORT")
        if field_state != "legacy":
            await require_event_permission(conn, actor_id, event_id, "VIEW_ROSTERS")
            await require_field_grant(conn, actor_id, event_id, "roster.read")
        detail = await _round_snapshot(conn, event_id, round_id)
        event_name = await conn.fetchval("SELECT name FROM events WHERE id = $1 AND deleted_at IS NULL", event_id)
        samples = await conn.fetch("""
            SELECT roster_id, count(*) AS sample_count, count(*) FILTER (WHERE late) AS late_count,
                   avg(rtt_ms)::float8 AS avg_rtt_ms, max(rtt_ms) AS max_rtt_ms,
                   avg(jitter_ms) AS avg_jitter_ms, max(observed_at) AS last_probe_at
            FROM attendance_network_samples
            WHERE round_id = $1 AND deleted_at IS NULL
            GROUP BY roster_id
        """, round_id)
    network = {row["roster_id"]: dict(row) for row in samples}
    return await asyncio.to_thread(build_attendance_xlsx, event_name, detail, network)


async def network_history(
    pool: asyncpg.Pool, actor_id: int, event_id: int, round_id: int, roster_id: int,
    before: int | None,
) -> dict:
    async with pool.acquire() as conn, conn.transaction(isolation="repeatable_read", readonly=True):
        await _check_event(conn, actor_id, event_id)
        if not await conn.fetchval("""
            SELECT 1 FROM attendance_rounds r JOIN attendance_members m ON m.round_id = r.id
            WHERE r.id = $1 AND r.event_id = $2 AND m.roster_id = $3
              AND r.deleted_at IS NULL AND m.deleted_at IS NULL
        """, round_id, event_id, roster_id):
            raise NotFoundError("ไม่พบที่นั่งในรอบเช็กชื่อ")
        summary = await conn.fetchrow("""
            SELECT count(*) AS sample_count, count(*) FILTER (WHERE late) AS late_count,
                   avg(rtt_ms)::float8 AS avg_rtt_ms, max(rtt_ms) AS max_rtt_ms
            FROM attendance_network_samples
            WHERE round_id = $1 AND roster_id = $2 AND deleted_at IS NULL
        """, round_id, roster_id)
        rows = await conn.fetch("""
            SELECT id, observed_at, rtt_ms, srtt_ms, jitter_ms, late, visibility, cache_ok
            FROM attendance_network_samples
            WHERE round_id = $1 AND roster_id = $2 AND deleted_at IS NULL
              AND ($3::bigint IS NULL OR id < $3)
            ORDER BY id DESC LIMIT $4
        """, round_id, roster_id, before, SAMPLE_LIMIT + 1)
    items = [dict(row) for row in rows[:SAMPLE_LIMIT]]
    return {
        **dict(summary), "items": items,
        "next_before": items[-1]["id"] if len(rows) > SAMPLE_LIMIT else None,
    }


async def record_viewer_activity(
    conn: asyncpg.Connection, event_id: int, identity: str, actor_id: int, observed_at: datetime,
    *, probe: dict | None = None, visibility: str | None = None, cache_ok: bool | None = None,
) -> None:
    # A shared round lock allows concurrent viewers and makes stopping wait for accepted activity.
    # Keep the observation timestamp so delayed work cannot leak into a newly opened round.
    try:
        await conn.execute("""
            WITH active AS (
                SELECT id FROM attendance_rounds
                WHERE event_id = $1 AND ended_at IS NULL AND deleted_at IS NULL
                  AND started_at <= $4::timestamptz
                FOR SHARE
            ), member AS (
                SELECT m.round_id, m.roster_id FROM active
                JOIN attendance_members m ON m.round_id = active.id AND m.deleted_at IS NULL
                WHERE m.identity = $2::text OR ($2 LIKE 'pv:%' AND m.identity = (
                    SELECT 'sc:' || NULLIF(btrim(student_code), '') FROM users
                    WHERE id = $3 AND deleted_at IS NULL
                ))
                ORDER BY (m.identity = $2) DESC, m.roster_id
                LIMIT 1
            ), observed AS (
                UPDATE attendance_members m
                SET first_seen_at = LEAST(m.first_seen_at, $4), last_seen_at = GREATEST(m.last_seen_at, $4)
                FROM member WHERE m.round_id = member.round_id AND m.roster_id = member.roster_id
                  AND m.deleted_at IS NULL
                RETURNING m.round_id, m.roster_id
            )
            INSERT INTO attendance_network_samples (
                round_id, roster_id, observed_at, rtt_ms, srtt_ms, jitter_ms, late, visibility, cache_ok
            )
            SELECT round_id, roster_id, $4, $5, $6, $7, $8, $9, $10
            FROM observed WHERE $5::int IS NOT NULL
        """, event_id, identity, actor_id, observed_at,
            probe["rtt_ms"] if probe else None, probe["srtt_ms"] if probe else None,
            probe["jitter_ms"] if probe else None, probe["late"] if probe else None,
            visibility, cache_ok, timeout=1.0)
    except (asyncpg.PostgresError, TimeoutError):
        logger.exception("Could not record viewer activity for event %s", event_id)
