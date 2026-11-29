"""👥 Event Members — เพิ่ม/ถอด designer/staff ประจำ Event (auto pre-provision จาก PIRIvoice)."""
import asyncpg

from core.exceptions import NotFoundError, ValidationError
from core.logger import AuditLogger
from core.rbac import require_permission
from services import pirivoice_client, sso_service

VALID_MEMBER_ROLES = ("designer", "staff")


async def _provision_member(pool: asyncpg.Pool, identity: dict, role: str) -> asyncpg.Record:
    """pre-provision user จาก PIRIvoice · admin เดิมไม่ downgrade · ที่เหลือตั้ง role ตาม member role."""
    pvid = int(identity["pirivoice_user_id"])
    async with pool.acquire() as conn:
        existing_role = await conn.fetchval(
            "SELECT role FROM users WHERE pirivoice_user_id = $1 AND deleted_at IS NULL", pvid,
        )
    if existing_role == "admin":
        return await sso_service.upsert_user(pool, identity)
    return await sso_service.upsert_user(pool, identity, forced_role=role)


async def list_members(pool: asyncpg.Pool, actor_id: int, event_id: int) -> list:
    async with pool.acquire() as conn:
        await require_permission(conn, actor_id, "MANAGE_EVENTS")
        rows = await conn.fetch(
            "SELECT u.id, u.username, u.display_name, u.role, u.pirivoice_user_id, m.role AS member_role"
            " FROM event_members m JOIN users u ON u.id = m.user_id"
            " WHERE m.event_id = $1 ORDER BY m.created_at",
            event_id,
        )
    return [dict(r) for r in rows]


async def add_member(pool: asyncpg.Pool, actor_id: int, event_id: int, pirivoice_user_id: int, role: str) -> dict:
    if role not in VALID_MEMBER_ROLES:
        raise ValidationError("role ต้องเป็น designer หรือ staff")

    async with pool.acquire() as conn:
        await require_permission(conn, actor_id, "MANAGE_EVENTS")
        ev = await conn.fetchval("SELECT 1 FROM events WHERE id = $1 AND deleted_at IS NULL", event_id)
        if not ev:
            raise NotFoundError("ไม่พบ event")

    identity = await pirivoice_client.client.get_user(pirivoice_user_id)
    if identity is None:
        raise NotFoundError("ไม่พบผู้ใช้ใน PIRIvoice")
    user = await _provision_member(pool, identity, role)

    async with pool.acquire() as conn:
        async with conn.transaction():
            await conn.execute(
                "INSERT INTO event_members (event_id, user_id, role, assigned_by)"
                " VALUES ($1, $2, $3, $4)"
                " ON CONFLICT (event_id, user_id) DO UPDATE SET role = EXCLUDED.role",
                event_id, user["id"], role, actor_id,
            )
            await AuditLogger("event_members").log(
                conn, "ADD_MEMBER", str(actor_id), "web",
                user_id=actor_id, entity_type="event", entity_id=str(event_id),
                new_values={"user_id": user["id"], "role": role},
            )
            row = await conn.fetchrow(
                "SELECT u.id, u.username, u.display_name, u.role, u.pirivoice_user_id, m.role AS member_role"
                " FROM event_members m JOIN users u ON u.id = m.user_id"
                " WHERE m.event_id = $1 AND m.user_id = $2",
                event_id, user["id"],
            )
    return dict(row)


async def remove_member(pool: asyncpg.Pool, actor_id: int, event_id: int, user_id: int) -> None:
    async with pool.acquire() as conn:
        async with conn.transaction():
            await require_permission(conn, actor_id, "MANAGE_EVENTS")
            deleted = await conn.fetchval(
                "DELETE FROM event_members WHERE event_id = $1 AND user_id = $2 RETURNING user_id",
                event_id, user_id,
            )
            if not deleted:
                raise NotFoundError("ไม่พบ member ใน event นี้")
            await AuditLogger("event_members").log(
                conn, "REMOVE_MEMBER", str(actor_id), "web",
                user_id=actor_id, entity_type="event", entity_id=str(event_id),
                new_values={"user_id": user_id},
            )
