"""Single server-owned definition of the dispatchable live queue.

Every reader/writer that decides which queued scene can be sent must use this
module: the effective-queue endpoint, live advance/state, and field-run start
validation. Keeping one predicate prevents the UI, live control and field
guards from disagreeing about what is dispatchable.

A queued slot is dispatchable only when the stunt belongs to the same event,
is not soft-deleted, is published, and its stand belongs to the same event and
is not soft-deleted.
"""
from typing import Optional

import asyncpg

QUEUE_SQL = """
    SELECT q.position,
           q.stunt_id,
           s.id AS stunt_row_id,
           s.code,
           s.title,
           s.side,
           s.status,
           s.deleted_at AS stunt_deleted_at,
           t.id AS valid_stand_id
    FROM live_queue q
    LEFT JOIN stunts s
           ON s.id = q.stunt_id AND s.event_id = q.event_id
    LEFT JOIN stands t
           ON t.id = s.stand_id AND t.event_id = q.event_id AND t.deleted_at IS NULL
    WHERE q.event_id = $1
    ORDER BY q.position, q.id
"""


def skip_reason(row) -> Optional[str]:
    if row["stunt_row_id"] is None:
        return "unavailable"
    if row["stunt_deleted_at"] is not None:
        return "deleted"
    if row["status"] == "draft":
        return "draft"
    if row["status"] != "published":
        return "unpublished"
    if row["valid_stand_id"] is None:
        return "stand_missing"
    return None


def is_dispatchable(row) -> bool:
    return skip_reason(row) is None


async def rows(conn: asyncpg.Connection, event_id: int):
    """All raw live_queue slots for the event, with skip reasons derivable per row."""
    return await conn.fetch(QUEUE_SQL, event_id)


async def dispatchable_ids(conn: asyncpg.Connection, event_id: int) -> list[int]:
    return [row["stunt_id"] for row in await rows(conn, event_id) if is_dispatchable(row)]


async def has_complete_effective_queue(conn: asyncpg.Connection, event_id: int) -> bool:
    queue = await rows(conn, event_id)
    return bool(queue) and all(is_dispatchable(row) for row in queue)
