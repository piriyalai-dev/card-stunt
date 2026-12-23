"""Minimal post-commit projection for explicitly delegated Pixel audit readers."""
import asyncio
from datetime import datetime, timedelta, timezone
from uuid import NAMESPACE_URL, UUID, uuid5

import asyncpg

from core.config import settings
from core.exceptions import ForbiddenError
from core.rbac import require_permission
from core.request_context import get_audit_context
from services.ops_activity import read_live_activity

ACTIONS = {
    "VIEW_SEAT": "pixel.card.prepared",
    "VIEW_SEAT_SUBSTITUTE": "pixel.card.prepared",
    "SWAP_RESERVE_SEATED": "pixel.reserve.assigned",
    "EXPORT_DONE": "pixel.pdf.saved",
    "EXPORT_FAILED": "pixel.pdf.failed",
    "RETRY_EXPORT": "pixel.pdf.retry",
    "pixel.card.served": "pixel.card.served",
    "pixel.card.rendered": "pixel.card.rendered",
    "room_result": "pixel.attendance.saved",
    "seat_result": "pixel.attendance.saved",
}

MAX_ROWS = 100


def _uuid(value) -> UUID | None:
    try:
        return UUID(str(value))
    except ValueError:
        return None


async def require_delegated_viewer(conn, principal: int) -> None:
    if not settings.OPS_LOGS_PIRIVOICE_LINKED_AUDIT_VIEWERS and principal not in settings.OPS_LOGS_PIRIVOICE_VIEWERS:
        raise ForbiddenError("Ops Logs denied")
    user = await conn.fetchval("""
        SELECT id FROM users WHERE pirivoice_user_id = $1
          AND deleted_at IS NULL AND NOT must_change_password
    """, principal)
    if user is None:
        raise ForbiddenError("Ops Logs denied")
    await require_permission(conn, user, "VIEW_AUDIT_LOG")


async def read_logs(
    pool: asyncpg.Pool, principal: int, after: datetime,
    activity: bool = False, activity_after: datetime | None = None,
) -> dict:
    async with asyncio.timeout(1), pool.acquire() as conn:
        await require_delegated_viewer(conn, principal)
        now = await conn.fetchval("SELECT clock_timestamp()")
        oldest = now - timedelta(minutes=5)
        expired = not oldest <= after <= now
        start = oldest if expired else after
        rows = await conn.fetch("""
            SELECT log.id, log.created_at, log.action, log.trace_id, log.entity_id, log.status,
                   'audit' AS relation
            FROM audit_logs log
            WHERE log.created_at > $1 AND log.created_at <= $2 AND (
                (log.action IN ('VIEW_SEAT', 'VIEW_SEAT_SUBSTITUTE', 'SWAP_RESERVE_SEATED')
                 AND log.status = 'success')
                OR (log.action IN ('EXPORT_DONE', 'EXPORT_FAILED', 'RETRY_EXPORT') AND log.entity_type = 'export_job'
                    AND EXISTS (
                        SELECT 1 FROM export_jobs e
                        WHERE e.id = CASE WHEN log.entity_id ~ '^[0-9]{1,10}$'
                                          THEN log.entity_id::bigint END
                          AND e.deleted_at IS NULL AND e.format = 'pdf'
                    ))
            )
            UNION ALL
            SELECT id, created_at, type, request_id::text, NULL, 'success', 'checkin'
            FROM checkin_events
            WHERE created_at > $1 AND created_at <= $2 AND type IN ('room_result', 'seat_result')
            ORDER BY created_at DESC, relation DESC, id DESC LIMIT $3
        """, start, now, MAX_ROWS + 1)
        samples = await conn.fetch("""
            SELECT event_id, occurred_at AS created_at, code AS action, request_id AS trace_id,
                   NULL AS entity_id, 'success' AS status, 'viewer' AS relation
            FROM ops_viewer_samples WHERE occurred_at > $1 AND occurred_at <= $2
            ORDER BY occurred_at DESC, event_id DESC LIMIT $3
        """, start, now, MAX_ROWS + 1)
        activity_rows = []
        if activity and settings.OPS_ACTIVITY_CAPTURE_ENABLED:
            activity_start = activity_after if activity_after is not None and start <= activity_after <= now else start
            activity_rows = await read_live_activity(
                conn, activity_start, now, settings.OPS_LOGS_ENVIRONMENT, MAX_ROWS + 1,
            )
    combined = sorted([*rows, *samples], key=lambda row: row["created_at"])
    items = []
    for row in combined:
        code = ACTIONS[row["action"]]
        technical = code.startswith("pixel.pdf.")
        failed = code == "pixel.pdf.failed"
        items.append({
            "event_id": row["event_id"] if row["relation"] == "viewer" else
                        uuid5(NAMESPACE_URL, f"pixelstand:{row['relation']}:{row['id']}"),
            "code": code, "occurred_at": row["created_at"], "ingested_at": now,
            "environment": settings.OPS_LOGS_ENVIRONMENT,
            "level": "error" if failed else "info",
            "outcome": "reported" if code == "pixel.card.rendered" else ("error" if failed else "success"),
            "request_id": _uuid(row["trace_id"]),
            "job_id": f"export:{row['entity_id']}" if technical else None,
        })
    items.extend(activity_rows)
    items.sort(key=lambda item: (item["occurred_at"], item["event_id"]))
    return {"items": items[-MAX_ROWS:], "checkpoint": now.astimezone(timezone.utc),
            "gap": expired or len(items) > MAX_ROWS}


def viewer_sampling_enabled() -> bool:
    return bool(settings.OPS_LOGS_DELEGATION_SECRET and settings.OPS_LOGS_ENVIRONMENT)


def current_trace() -> UUID | None:
    return _uuid(get_audit_context().get("trace_id"))


async def record_viewer_sample(pool: asyncpg.Pool, code: str, request_id: UUID | None) -> None:
    if not viewer_sampling_enabled():
        return
    try:
        async with asyncio.timeout(0.2), pool.acquire() as conn:
            await conn.execute("""
                WITH tick AS (SELECT clock_timestamp() AS now)
                INSERT INTO ops_viewer_samples (code, slot, event_id, request_id, occurred_at)
                SELECT $1, floor(extract(epoch FROM now) * 4)::bigint % 1200,
                       gen_random_uuid(), $2, now FROM tick
                ON CONFLICT (code, slot) DO UPDATE
                SET event_id=EXCLUDED.event_id, request_id=EXCLUDED.request_id,
                    occurred_at=EXCLUDED.occurred_at
                WHERE ops_viewer_samples.occurred_at < EXCLUDED.occurred_at - interval '1 second'
            """, code, request_id)
    except (TimeoutError, asyncpg.PostgresError, asyncpg.InterfaceError, OSError):
        # Viewer response and cache remain independent of sampling.
        return
