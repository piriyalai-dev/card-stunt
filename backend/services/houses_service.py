import re

import asyncpg

from core.exceptions import ConflictError, NotFoundError
from core.logger import AuditLogger
from core.rbac import require_permission

HOUSE_COLS = "id, slug, name, color_hex, created_at, updated_at"
MEMBER_COLS = "hm.house_id, hm.user_id, hm.role, u.username, u.display_name, u.student_code"


def _slugify(name: str) -> str:
    s = name.strip().lower()
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return s or "house"


async def _gen_slug(conn: asyncpg.Connection, base: str) -> str:
    slug = base
    n = 2
    while await conn.fetchval("SELECT 1 FROM houses WHERE slug = $1", slug):
        slug = f"{base}-{n}"
        n += 1
    return slug


async def list_houses(pool: asyncpg.Pool, user_id: int) -> list:
    async with pool.acquire() as conn:
        await require_permission(conn, user_id, "VIEW_EVENTS")
        rows = await conn.fetch(
            f"SELECT {HOUSE_COLS} FROM houses WHERE deleted_at IS NULL ORDER BY id"
        )
        return [dict(r) for r in rows]


async def get_house(pool: asyncpg.Pool, user_id: int, house_id: int) -> dict:
    async with pool.acquire() as conn:
        await require_permission(conn, user_id, "VIEW_EVENTS")
        row = await conn.fetchrow(
            f"SELECT {HOUSE_COLS} FROM houses WHERE id = $1 AND deleted_at IS NULL", house_id,
        )
        if not row:
            raise NotFoundError("ไม่พบคณะสี")
        return dict(row)


async def create_house(pool: asyncpg.Pool, actor_id: int, data: dict) -> dict:
    async with pool.acquire() as conn:
        async with conn.transaction():
            await require_permission(conn, actor_id, "MANAGE_EVENTS")
            slug = data.get("slug") or await _gen_slug(conn, _slugify(data["name"]))
            try:
                hid = await conn.fetchval(
                    "INSERT INTO houses (slug, name, color_hex, created_by)"
                    " VALUES ($1,$2,$3,$4) RETURNING id",
                    slug, data["name"], data.get("color_hex"), actor_id,
                )
            except asyncpg.UniqueViolationError:
                raise ConflictError("slug นี้ถูกใช้แล้ว")
            await AuditLogger("houses").log(
                conn, "CREATE_HOUSE", str(actor_id), "web",
                user_id=actor_id, entity_type="house", entity_id=str(hid),
                new_values={"slug": slug, "name": data["name"]},
            )
            row = await conn.fetchrow(f"SELECT {HOUSE_COLS} FROM houses WHERE id = $1", hid)
    return dict(row)


async def update_house(pool: asyncpg.Pool, actor_id: int, house_id: int, data: dict) -> dict:
    async with pool.acquire() as conn:
        async with conn.transaction():
            await require_permission(conn, actor_id, "MANAGE_EVENTS")
            row = await conn.fetchrow(
                "SELECT id FROM houses WHERE id = $1 AND deleted_at IS NULL", house_id,
            )
            if not row:
                raise NotFoundError("ไม่พบคณะสี")
            sets, params = [], []
            for col in ("name", "color_hex"):
                if data.get(col) is not None:
                    params.append(data[col])
                    sets.append(f"{col} = ${len(params)}")
            if data.get("slug"):
                params.append(data["slug"])
                sets.append(f"slug = ${len(params)}")
            if sets:
                sets.append("updated_at = NOW()")
                params.append(house_id)
                try:
                    await conn.execute(
                        f"UPDATE houses SET {', '.join(sets)} WHERE id = ${len(params)}", *params,
                    )
                except asyncpg.UniqueViolationError:
                    raise ConflictError("slug นี้ถูกใช้แล้ว")
            await AuditLogger("houses").log(
                conn, "UPDATE_HOUSE", str(actor_id), "web",
                user_id=actor_id, entity_type="house", entity_id=str(house_id),
                new_values=data,
            )
    return await get_house(pool, actor_id, house_id)


async def delete_house(pool: asyncpg.Pool, actor_id: int, house_id: int) -> None:
    async with pool.acquire() as conn:
        async with conn.transaction():
            await require_permission(conn, actor_id, "MANAGE_EVENTS")
            row = await conn.fetchrow(
                "SELECT id FROM houses WHERE id = $1 AND deleted_at IS NULL", house_id,
            )
            if not row:
                raise NotFoundError("ไม่พบคณะสี")
            in_use = await conn.fetchval(
                "SELECT 1 FROM events WHERE house_id = $1 AND deleted_at IS NULL LIMIT 1",
                house_id,
            )
            if in_use:
                raise ConflictError("คณะสีนี้ยังมี event ใช้อยู่ — ลบไม่ได้")
            await conn.execute("UPDATE houses SET deleted_at = NOW() WHERE id = $1", house_id)
            await AuditLogger("houses").log(
                conn, "DELETE_HOUSE", str(actor_id), "web",
                user_id=actor_id, entity_type="house", entity_id=str(house_id),
            )


# ── members ────────────────────────────────────────────────────────

async def list_members(pool: asyncpg.Pool, user_id: int, house_id: int) -> list:
    async with pool.acquire() as conn:
        await require_permission(conn, user_id, "VIEW_EVENTS")
        rows = await conn.fetch(
            f"SELECT {MEMBER_COLS} FROM house_members hm"
            " JOIN users u ON u.id = hm.user_id"
            " WHERE hm.house_id = $1 AND u.deleted_at IS NULL"
            " ORDER BY hm.role, u.id",
            house_id,
        )
        return [dict(r) for r in rows]


async def add_member(pool: asyncpg.Pool, actor_id: int, house_id: int, data: dict) -> dict:
    async with pool.acquire() as conn:
        async with conn.transaction():
            await require_permission(conn, actor_id, "MANAGE_EVENTS")
            ok = await conn.fetchval("SELECT 1 FROM houses WHERE id = $1 AND deleted_at IS NULL", house_id)
            if not ok:
                raise NotFoundError("ไม่พบคณะสี")
            ok = await conn.fetchval("SELECT 1 FROM users WHERE id = $1 AND deleted_at IS NULL", data["user_id"])
            if not ok:
                raise NotFoundError("ไม่พบผู้ใช้")
            try:
                await conn.execute(
                    "INSERT INTO house_members (house_id, user_id, role, assigned_by)"
                    " VALUES ($1,$2,$3,$4)",
                    house_id, data["user_id"], data["role"], actor_id,
                )
            except asyncpg.UniqueViolationError:
                raise ConflictError("ผู้ใช้นี้เป็นสมาชิกคณะสีนี้แล้ว")
            await AuditLogger("houses").log(
                conn, "ADD_HOUSE_MEMBER", str(actor_id), "web",
                user_id=actor_id, entity_type="house_member",
                entity_id=f"{house_id}:{data['user_id']}", new_values=data,
            )
    return await _get_member(pool, house_id, data["user_id"])


async def update_member(pool: asyncpg.Pool, actor_id: int, house_id: int, user_id: int, data: dict) -> dict:
    async with pool.acquire() as conn:
        async with conn.transaction():
            await require_permission(conn, actor_id, "MANAGE_EVENTS")
            row = await conn.fetchrow(
                "SELECT 1 FROM house_members WHERE house_id = $1 AND user_id = $2", house_id, user_id,
            )
            if not row:
                raise NotFoundError("ไม่พบสมาชิกในคณะสีนี้")
            await conn.execute(
                "UPDATE house_members SET role = $1, updated_at = NOW()"
                " WHERE house_id = $2 AND user_id = $3",
                data["role"], house_id, user_id,
            )
            await AuditLogger("houses").log(
                conn, "UPDATE_HOUSE_MEMBER", str(actor_id), "web",
                user_id=actor_id, entity_type="house_member",
                entity_id=f"{house_id}:{user_id}", new_values=data,
            )
    return await _get_member(pool, house_id, user_id)


async def remove_member(pool: asyncpg.Pool, actor_id: int, house_id: int, user_id: int) -> None:
    async with pool.acquire() as conn:
        async with conn.transaction():
            await require_permission(conn, actor_id, "MANAGE_EVENTS")
            await conn.execute(
                "DELETE FROM house_members WHERE house_id = $1 AND user_id = $2", house_id, user_id,
            )
            await AuditLogger("houses").log(
                conn, "REMOVE_HOUSE_MEMBER", str(actor_id), "web",
                user_id=actor_id, entity_type="house_member",
                entity_id=f"{house_id}:{user_id}",
            )


async def _get_member(pool: asyncpg.Pool, house_id: int, user_id: int) -> dict:
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            f"SELECT {MEMBER_COLS} FROM house_members hm"
            " JOIN users u ON u.id = hm.user_id"
            " WHERE hm.house_id = $1 AND hm.user_id = $2",
            house_id, user_id,
        )
        if not row:
            raise NotFoundError("ไม่พบสมาชิกในคณะสีนี้")
        return dict(row)
