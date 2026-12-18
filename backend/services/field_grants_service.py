"""Pilot field enrollment and grant management (admin setup, B4).

Without these endpoints there is no way to move an event from `legacy` into
pilot control or to issue the per-event/zone grants that every field route
enforces (05 §4).  Grants are explicit: creating one never implies another.
"""
from __future__ import annotations

from datetime import datetime

import asyncpg

from core.exceptions import ConflictError, NotFoundError, ValidationError
from core.logger import AuditLogger
from core.rbac import require_event_permission

SCOPES = (
    "conductor", "field.read", "help.manage", "ready.manage", "seat.read",
    "draft.read", "publish", "roster.read", "roster.manage", "attendance.read",
)
ZONE_SCOPES = ("field.read", "help.manage", "ready.manage", "seat.read", "draft.read", "roster.read")


async def _status_out(conn, event_id: int) -> dict:
    ev = await conn.fetchrow("""
        SELECT id, field_state, field_revision, field_release_id, field_queue_revision,
               published_version
        FROM events WHERE id=$1 AND deleted_at IS NULL AND project_mode='card_stunt'
    """, event_id)
    if ev is None:
        raise NotFoundError("ไม่พบงาน")
    return {
        "event_id": ev["id"],
        "field_state": ev["field_state"],
        "field_revision": ev["field_revision"],
        "field_release_id": str(ev["field_release_id"]) if ev["field_release_id"] else None,
        "field_queue_revision": ev["field_queue_revision"],
        "published_version": ev["published_version"],
        "content_editable": ev["field_state"] in ("legacy", "closed"),
    }


async def enroll_event(pool: asyncpg.Pool, actor_id: int, event_id: int) -> dict:
    """Move an event from legacy control into pilot control (`field_state='closed'`).

    Idempotent while already closed; refuses open/unknown states so an active
    run cannot be silently re-enrolled.
    """
    async with pool.acquire() as conn, conn.transaction():
        await require_event_permission(conn, actor_id, event_id, "MANAGE_EVENTS")
        ev = await conn.fetchrow("""
            SELECT id, field_state FROM events
            WHERE id=$1 AND deleted_at IS NULL AND project_mode='card_stunt'
            FOR UPDATE
        """, event_id)
        if ev is None:
            raise NotFoundError("ไม่พบงาน")
        state = ev["field_state"]
        if state == "closed":
            return await _status_out(conn, event_id)
        if state != "legacy":
            raise ConflictError("งานนี้อยู่ในโหมดสนามอยู่แล้ว ไม่สามารถเปิดใช้งานซ้ำได้")
        await conn.execute("""
            UPDATE events SET field_state='closed', field_revision=field_revision+1, updated_at=now()
            WHERE id=$1
        """, event_id)
        await AuditLogger("field_grants").log(
            conn, "ENROLL_FIELD_EVENT", str(actor_id), "web",
            user_id=actor_id, entity_type="event", entity_id=str(event_id),
            old_values={"field_state": "legacy"}, new_values={"field_state": "closed"},
        )
        return await _status_out(conn, event_id)


def _grant_out(row) -> dict:
    return {
        "id": int(row["id"]),
        "user_id": int(row["user_id"]),
        "scope": row["scope"],
        "stand_id": row["stand_id"],
        "zone_name": row["zone_name"],
        "expires_at": row["expires_at"].isoformat() if row["expires_at"] else None,
        "created_at": row["created_at"].isoformat() if row["created_at"] else None,
        "username": row["username"] if "username" in row else None,
        "display_name": row["display_name"] if "display_name" in row else None,
        "stand_name": row["stand_name"] if "stand_name" in row else None,
    }


async def list_grants(pool: asyncpg.Pool, actor_id: int, event_id: int) -> list[dict]:
    async with pool.acquire() as conn, conn.transaction(isolation="repeatable_read", readonly=True):
        await require_event_permission(conn, actor_id, event_id, "MANAGE_EVENTS")
        rows = await conn.fetch("""
            SELECT g.id, g.user_id, g.scope, g.stand_id, g.zone_name, g.expires_at, g.created_at,
                   u.username, u.display_name, s.name AS stand_name
            FROM field_grants g
            JOIN users u ON u.id = g.user_id
            LEFT JOIN stands s ON s.id = g.stand_id
            WHERE g.event_id=$1 AND g.deleted_at IS NULL AND g.revoked_at IS NULL
              AND (g.expires_at IS NULL OR g.expires_at > now())
            ORDER BY g.id DESC
        """, event_id)
        return [_grant_out(r) for r in rows]


async def create_grant(
    pool: asyncpg.Pool, actor_id: int, event_id: int, *,
    user_id: int, scope: str, stand_id: int | None = None,
    zone_name: str | None = None, expires_at: datetime | None = None,
) -> dict:
    if scope not in SCOPES:
        raise ValidationError("scope ไม่ถูกต้อง")
    if (stand_id is None) != (zone_name is None):
        raise ValidationError("ต้องระบุ stand_id และ zone_name พร้อมกัน")
    if stand_id is not None and scope not in ZONE_SCOPES:
        raise ValidationError("scope นี้ไม่รองรับขอบเขตโซน")
    async with pool.acquire() as conn, conn.transaction():
        await require_event_permission(conn, actor_id, event_id, "MANAGE_EVENTS")
        exists = await conn.fetchval(
            "SELECT 1 FROM events WHERE id=$1 AND deleted_at IS NULL AND project_mode='card_stunt'",
            event_id,
        )
        if not exists:
            raise NotFoundError("ไม่พบงาน")
        zone_rev = None
        if stand_id is not None:
            stand = await conn.fetchrow("""
                SELECT field_zone_revision FROM stands
                WHERE id=$1 AND event_id=$2 AND deleted_at IS NULL
            """, stand_id, event_id)
            if stand is None:
                raise NotFoundError("ไม่พบแสตน")
            zone_rev = stand["field_zone_revision"]
        try:
            row = await conn.fetchrow("""
                INSERT INTO field_grants
                    (event_id, user_id, scope, stand_id, zone_name, zone_revision, expires_at)
                VALUES ($1,$2,$3,$4,$5,$6,$7)
                RETURNING id, user_id, scope, stand_id, zone_name, expires_at, created_at
            """, event_id, user_id, scope, stand_id, zone_name, zone_rev, expires_at)
        except asyncpg.UniqueViolationError as e:
            raise ConflictError("มีสิทธิ์นี้อยู่แล้วสำหรับผู้ใช้และขอบเขตนี้") from e
        except asyncpg.PostgresError as e:
            raise ValidationError(str(e)) from e
        await AuditLogger("field_grants").log(
            conn, "GRANT_FIELD_SCOPE", str(actor_id), "web",
            user_id=actor_id, entity_type="field_grant", entity_id=str(row["id"]),
            new_values={"event_id": event_id, "user_id": user_id, "scope": scope,
                        "stand_id": stand_id, "zone_name": zone_name},
        )
        return _grant_out(row)


async def revoke_grant(pool: asyncpg.Pool, actor_id: int, event_id: int, grant_id: int) -> dict:
    async with pool.acquire() as conn, conn.transaction():
        await require_event_permission(conn, actor_id, event_id, "MANAGE_EVENTS")
        row = await conn.fetchrow("""
            UPDATE field_grants SET revoked_at=now(), updated_at=now()
            WHERE id=$1 AND event_id=$2 AND revoked_at IS NULL AND deleted_at IS NULL
            RETURNING id, user_id, scope
        """, grant_id, event_id)
        if row is None:
            raise NotFoundError("ไม่พบสิทธิ์นี้")
        await AuditLogger("field_grants").log(
            conn, "REVOKE_FIELD_SCOPE", str(actor_id), "web",
            user_id=actor_id, entity_type="field_grant", entity_id=str(grant_id),
            old_values={"user_id": row["user_id"], "scope": row["scope"]},
        )
        return {"revoked": True, "id": int(row["id"])}
