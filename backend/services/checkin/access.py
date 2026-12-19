"""Temporary seat substitution access for the seat viewer and live stream.

A coverage row with status ``waiting`` or ``confirmed`` inside an *open*
check-in round is the only source of temporary viewer rights:

* the substitute may view the covered seat's paper (opoy) and open the live
  stream as themselves;
* the permanent owner's viewer access to that seat is paused while a coverage
  is active and returns as soon as the coverage is cancelled/released or the
  round closes.

Nothing here reads website-usage statistics, presence, queue state or
acknowledgements. Closing the round ends temporary rights immediately.
"""
from __future__ import annotations

import asyncpg

ACTIVE_COVERAGE_STATUSES = ("waiting", "confirmed")


def _person_key(pirivoice_user_id, roster_id: int | None = None) -> str | None:
    if pirivoice_user_id is not None:
        return f"person:{int(pirivoice_user_id)}"
    if roster_id is not None:
        return f"roster:{int(roster_id)}"
    return None


def _substitute_key_candidates(user_id: int, pirivoice_user_id) -> tuple[int, str | None]:
    return int(user_id), _person_key(pirivoice_user_id)


async def substitute_active_coverage(
    conn: asyncpg.Connection, event_id: int, user_id: int, pirivoice_user_id,
) -> asyncpg.Record | None:
    """Active coverage where this user is the assigned substitute, if any."""
    uid, pkey = _substitute_key_candidates(user_id, pirivoice_user_id)
    return await conn.fetchrow(
        """
        SELECT c.id AS coverage_id, c.round_id, c.status, c.period_key,
               c.assigned_at, c.confirmed_at,
               s.stand_id, s.row_index, s.col_index, s.label, s.seat_key
        FROM seat_coverages c
        JOIN checkin_rounds r ON r.id = c.round_id
        JOIN checkin_seats s ON s.id = c.seat_id AND s.round_id = c.round_id
        JOIN checkin_people p ON p.round_id = c.round_id AND p.person_key = c.substitute_key
        WHERE r.event_id = $1
          AND r.state = 'open'
          AND c.status IN ('waiting', 'confirmed')
          AND p.is_reserve = TRUE
          AND (p.user_id = $2 OR ($3::text IS NOT NULL AND p.person_key = $3))
        ORDER BY c.assigned_at DESC, c.id
        LIMIT 1
        """,
        int(event_id), uid, pkey,
    )


async def substitute_ever_had_coverage(
    conn: asyncpg.Connection, event_id: int, user_id: int, pirivoice_user_id,
) -> bool:
    """True when the user had a substitute assignment for this event (any state)."""
    uid, pkey = _substitute_key_candidates(user_id, pirivoice_user_id)
    return bool(await conn.fetchval(
        """
        SELECT 1
        FROM seat_coverages c
        JOIN checkin_rounds r ON r.id = c.round_id
        JOIN checkin_people p ON p.round_id = c.round_id AND p.person_key = c.substitute_key
        WHERE r.event_id = $1
          AND (p.user_id = $2 OR ($3::text IS NOT NULL AND p.person_key = $3))
        LIMIT 1
        """,
        int(event_id), uid, pkey,
    ))


async def owner_active_coverage(
    conn: asyncpg.Connection, event_id: int, roster: asyncpg.Record,
) -> asyncpg.Record | None:
    """Active coverage on the seat owned by ``roster`` — pauses the owner's viewer."""
    owner_key = f"person:{int(roster['pirivoice_user_id'])}" \
        if roster["pirivoice_user_id"] is not None else f"roster:{int(roster['id'])}"
    return await conn.fetchrow(
        """
        SELECT c.id AS coverage_id, c.round_id, c.status, c.period_key,
               c.assigned_at, c.confirmed_at, s.label
        FROM seat_coverages c
        JOIN checkin_rounds r ON r.id = c.round_id
        JOIN checkin_seats s ON s.id = c.seat_id AND s.round_id = c.round_id
        WHERE r.event_id = $1
          AND r.state = 'open'
          AND c.status IN ('waiting', 'confirmed')
          AND s.stand_id = $2 AND s.row_index = $3 AND s.col_index = $4
          AND s.owner_key = $5
        ORDER BY c.assigned_at DESC, c.id
        LIMIT 1
        """,
        int(event_id), int(roster["stand_id"]), int(roster["row_index"]),
        int(roster["col_index"]), owner_key,
    )


async def is_event_reserve(
    conn: asyncpg.Connection, event_id: int, pirivoice_user_id, student_code,
) -> bool:
    """True when the user holds a reserve position assignment for this event."""
    pv = int(pirivoice_user_id) if pirivoice_user_id is not None else None
    sc = (student_code or "").strip() or None
    if pv is None and sc is None:
        return False
    return bool(await conn.fetchval(
        """
        SELECT 1
        FROM position_assignments pa
        JOIN positions p ON p.id = pa.position_id AND p.deleted_at IS NULL
        WHERE pa.event_id = $1
          AND pa.deleted_at IS NULL
          AND p.system_key = 'reserve'
          AND (($2::int IS NOT NULL AND pa.pirivoice_user_id = $2)
               OR ($3::text IS NOT NULL AND pa.student_code = $3))
        LIMIT 1
        """,
        int(event_id), pv, sc,
    ))


async def owner_roster_for_coverage(
    conn: asyncpg.Connection, event_id: int, coverage: asyncpg.Record,
):
    """Permanent roster row of the seat a coverage refers to (for dispatch matching)."""
    return await conn.fetchrow(
        """
        SELECT r.id, r.stand_id, r.row_index, r.col_index,
               r.student_code, r.student_name, r.pirivoice_user_id
        FROM seat_rosters r
        WHERE r.event_id = $1 AND r.deleted_at IS NULL
          AND r.stand_id = $2 AND r.row_index = $3 AND r.col_index = $4
        ORDER BY r.id
        LIMIT 1
        """,
        int(event_id), int(coverage["stand_id"]),
        int(coverage["row_index"]), int(coverage["col_index"]),
    )
