import asyncpg

from core.logger import AuditLogger
from core.stand.constants import LIFECYCLE_ALLOWED, LIFECYCLE_HEAD_ONLY
from core.stand.errors import conflict, forbidden, invalid, not_found
from core.stand.rbac import (
    get_member_role,
    is_system_admin,
    require_project_permission,
)
from services.stand._common import (
    PROJECT_COLS_P,
    _COUNT_SQL,
    assert_not_student,
    bump_project_version,
    get_project_out,
    get_project_row,
    resolve_slug,
)

_UPDATE_FIELDS = (
    "name",
    "house_name",
    "color_hex",
    "academic_year",
    "celebration_message",
    "watermark_enabled",
    "viewer_access_start",
    "viewer_access_end",
    "lifecycle",
)


async def list_projects(pool: asyncpg.Pool, user_id: int) -> list[dict]:
    async with pool.acquire() as conn:
        if await is_system_admin(conn, user_id):
            rows = await conn.fetch(
                f"""
                SELECT {PROJECT_COLS_P}, {_COUNT_SQL},
                       (SELECT role FROM stand.members m
                         WHERE m.project_id = p.id AND m.user_id = $1) AS my_role
                  FROM stand.projects p
                 WHERE p.deleted_at IS NULL
                 ORDER BY p.updated_at DESC, p.id DESC
                """,
                int(user_id),
            )
        else:
            rows = await conn.fetch(
                f"""
                SELECT {PROJECT_COLS_P}, {_COUNT_SQL}, m.role AS my_role
                  FROM stand.projects p
                  JOIN stand.members m
                    ON m.project_id = p.id AND m.user_id = $1
                 WHERE p.deleted_at IS NULL
                 ORDER BY p.updated_at DESC, p.id DESC
                """,
                int(user_id),
            )
        return [dict(r) for r in rows]


async def create_project(
    pool: asyncpg.Pool, actor_id: int, data: dict
) -> dict:
    async with pool.acquire() as conn:
        async with conn.transaction():
            await assert_not_student(conn, actor_id)
            slug = await resolve_slug(conn, data["name"], data.get("slug"))
            try:
                project_id = await conn.fetchval(
                    """
                    INSERT INTO stand.projects
                        (slug, name, house_name, color_hex, academic_year,
                         created_by, updated_by)
                    VALUES ($1, $2, $3, $4, $5, $6, $6)
                    RETURNING id
                    """,
                    slug,
                    data["name"],
                    data.get("house_name"),
                    data.get("color_hex"),
                    data.get("academic_year"),
                    int(actor_id),
                )
            except asyncpg.UniqueViolationError:
                raise conflict("ERR-STAND-PROJECT-SLUG-TAKEN", "slug นี้ถูกใช้แล้ว")

            await conn.execute(
                "INSERT INTO stand.members (project_id, user_id, role, assigned_by)"
                " VALUES ($1, $2, 'head', $2)",
                project_id,
                int(actor_id),
            )

            await AuditLogger("stand.projects").log(
                conn,
                "STAND_CREATE_PROJECT",
                str(actor_id),
                "web",
                user_id=int(actor_id),
                entity_type="stand.project",
                entity_id=str(project_id),
                new_values={"slug": slug, "name": data["name"]},
            )
            return await get_project_out(conn, project_id, actor_id)


async def get_project(pool: asyncpg.Pool, user_id: int, project_id: int) -> dict:
    async with pool.acquire() as conn:
        await get_project_row(conn, project_id)
        await require_project_permission(conn, user_id, project_id, "STAND_VIEW")
        return await get_project_out(conn, project_id, user_id)


async def _is_head_or_admin(
    conn: asyncpg.Connection, user_id: int, project_id: int
) -> bool:
    if await is_system_admin(conn, user_id):
        return True
    return (await get_member_role(conn, user_id, project_id)) == "head"


async def update_project(
    pool: asyncpg.Pool, actor_id: int, project_id: int, data: dict
) -> dict:
    async with pool.acquire() as conn:
        async with conn.transaction():
            current = await get_project_row(conn, project_id)
            await require_project_permission(conn, actor_id, project_id, "STAND_ADMIN")

            new_lifecycle = data.get("lifecycle")
            if new_lifecycle and new_lifecycle != current["lifecycle"]:
                allowed = LIFECYCLE_ALLOWED.get(current["lifecycle"], set())
                if new_lifecycle not in allowed:
                    raise invalid(
                        "ERR-STAND-LIFECYCLE-TRANSITION",
                        f"เปลี่ยนสถานะจาก {current['lifecycle']} เป็น {new_lifecycle} ไม่ได้",
                    )
                if (
                    current["lifecycle"],
                    new_lifecycle,
                ) in LIFECYCLE_HEAD_ONLY and not await _is_head_or_admin(
                    conn, actor_id, project_id
                ):
                    raise forbidden("เฉพาะหัวหน้าโปรเจกต์เท่านั้นที่ย้อนสถานะนี้ได้")

            fields = [f for f in _UPDATE_FIELDS if f in data]
            sets = [f"{field} = ${index + 2}" for index, field in enumerate(fields)]
            if sets:
                sets.append("updated_at = NOW()")
                params = [data[field] for field in fields]
                await conn.execute(
                    f"UPDATE stand.projects SET {', '.join(sets)} WHERE id = $1",
                    int(project_id),
                    *params,
                )

            await AuditLogger("stand.projects").log(
                conn,
                "STAND_UPDATE_PROJECT",
                str(actor_id),
                "web",
                user_id=int(actor_id),
                entity_type="stand.project",
                entity_id=str(project_id),
                old_values={f: current.get(f) for f in fields},
                new_values={f: data.get(f) for f in fields},
            )
            if fields:
                await bump_project_version(conn, project_id)
            return await get_project_out(conn, project_id, actor_id)


async def delete_project(
    pool: asyncpg.Pool, actor_id: int, project_id: int
) -> None:
    async with pool.acquire() as conn:
        async with conn.transaction():
            await get_project_row(conn, project_id)
            await require_project_permission(conn, actor_id, project_id, "STAND_ADMIN")
            await conn.execute(
                "UPDATE stand.projects SET deleted_at = NOW(), updated_at = NOW()"
                " WHERE id = $1 AND deleted_at IS NULL",
                int(project_id),
            )
            await AuditLogger("stand.projects").log(
                conn,
                "STAND_DELETE_PROJECT",
                str(actor_id),
                "web",
                user_id=int(actor_id),
                entity_type="stand.project",
                entity_id=str(project_id),
            )


# ── members ────────────────────────────────────────────────────────

_MEMBER_SQL = """
    SELECT m.project_id, m.user_id, m.role, m.assigned_by,
           m.created_at, m.updated_at, u.username, u.display_name
      FROM stand.members m
      JOIN public.users u ON u.id = m.user_id
     WHERE m.project_id = $1 AND m.user_id = $2
"""


async def _member_row(
    conn: asyncpg.Connection, project_id: int, user_id: int
) -> dict:
    row = await conn.fetchrow(_MEMBER_SQL, int(project_id), int(user_id))
    if not row:
        raise not_found("MEMBER")
    return dict(row)


async def list_members(
    pool: asyncpg.Pool, user_id: int, project_id: int
) -> list[dict]:
    async with pool.acquire() as conn:
        await get_project_row(conn, project_id)
        await require_project_permission(conn, user_id, project_id, "STAND_VIEW")
        rows = await conn.fetch(
            """
            SELECT m.project_id, m.user_id, m.role, m.assigned_by,
                   m.created_at, m.updated_at, u.username, u.display_name
              FROM stand.members m
              JOIN public.users u ON u.id = m.user_id
             WHERE m.project_id = $1
             ORDER BY CASE m.role
                        WHEN 'head' THEN 0 WHEN 'designer' THEN 1
                        WHEN 'staff' THEN 2 ELSE 3 END,
                      u.display_name NULLS LAST, u.username
            """,
            int(project_id),
        )
        return [dict(r) for r in rows]


async def add_member(
    pool: asyncpg.Pool, actor_id: int, project_id: int, data: dict
) -> dict:
    async with pool.acquire() as conn:
        async with conn.transaction():
            await get_project_row(conn, project_id)
            await require_project_permission(conn, actor_id, project_id, "STAND_ADMIN")

            target_id = int(data["user_id"])
            exists = await conn.fetchval(
                "SELECT 1 FROM public.users WHERE id = $1 AND deleted_at IS NULL",
                target_id,
            )
            if not exists:
                raise not_found("MEMBER")

            try:
                await conn.execute(
                    "INSERT INTO stand.members (project_id, user_id, role, assigned_by)"
                    " VALUES ($1, $2, $3, $4)",
                    int(project_id),
                    target_id,
                    data["role"],
                    int(actor_id),
                )
            except asyncpg.UniqueViolationError:
                raise conflict("ERR-STAND-MEMBER-EXISTS", "ผู้ใช้นี้เป็นสมาชิกอยู่แล้ว")

            await AuditLogger("stand.projects").log(
                conn,
                "STAND_ADD_MEMBER",
                str(actor_id),
                "web",
                user_id=int(actor_id),
                entity_type="stand.member",
                entity_id=f"{project_id}:{target_id}",
                new_values={"role": data["role"]},
            )
            await bump_project_version(conn, project_id)
            return await _member_row(conn, project_id, target_id)


async def _head_count(conn: asyncpg.Connection, project_id: int) -> int:
    return int(
        await conn.fetchval(
            "SELECT COUNT(*) FROM stand.members WHERE project_id = $1 AND role = 'head'",
            int(project_id),
        )
    )


async def update_member(
    pool: asyncpg.Pool,
    actor_id: int,
    project_id: int,
    target_user_id: int,
    data: dict,
) -> dict:
    async with pool.acquire() as conn:
        async with conn.transaction():
            await get_project_row(conn, project_id)
            await require_project_permission(conn, actor_id, project_id, "STAND_ADMIN")
            current = await conn.fetchrow(
                "SELECT role FROM stand.members WHERE project_id = $1 AND user_id = $2",
                int(project_id),
                int(target_user_id),
            )
            if not current:
                raise not_found("MEMBER")

            new_role = data["role"]
            if current["role"] == "head" and new_role != "head":
                if await _head_count(conn, project_id) <= 1:
                    raise conflict(
                        "ERR-STAND-LAST-HEAD", "ต้องเหลือหัวหน้าโปรเจกต์อย่างน้อย 1 คน"
                    )

            await conn.execute(
                "UPDATE stand.members SET role = $3, updated_at = NOW()"
                " WHERE project_id = $1 AND user_id = $2",
                int(project_id),
                int(target_user_id),
                new_role,
            )
            await AuditLogger("stand.projects").log(
                conn,
                "STAND_UPDATE_MEMBER",
                str(actor_id),
                "web",
                user_id=int(actor_id),
                entity_type="stand.member",
                entity_id=f"{project_id}:{target_user_id}",
                old_values={"role": current["role"]},
                new_values={"role": new_role},
            )
            await bump_project_version(conn, project_id)
            return await _member_row(conn, project_id, target_user_id)


async def remove_member(
    pool: asyncpg.Pool, actor_id: int, project_id: int, target_user_id: int
) -> None:
    async with pool.acquire() as conn:
        async with conn.transaction():
            await get_project_row(conn, project_id)
            await require_project_permission(conn, actor_id, project_id, "STAND_ADMIN")
            current = await conn.fetchrow(
                "SELECT role FROM stand.members WHERE project_id = $1 AND user_id = $2",
                int(project_id),
                int(target_user_id),
            )
            if not current:
                raise not_found("MEMBER")
            if current["role"] == "head" and await _head_count(conn, project_id) <= 1:
                raise conflict(
                    "ERR-STAND-LAST-HEAD", "ต้องเหลือหัวหน้าโปรเจกต์อย่างน้อย 1 คน"
                )

            await conn.execute(
                "DELETE FROM stand.members WHERE project_id = $1 AND user_id = $2",
                int(project_id),
                int(target_user_id),
            )
            await AuditLogger("stand.projects").log(
                conn,
                "STAND_REMOVE_MEMBER",
                str(actor_id),
                "web",
                user_id=int(actor_id),
                entity_type="stand.member",
                entity_id=f"{project_id}:{target_user_id}",
                old_values={"role": current["role"]},
            )
            await bump_project_version(conn, project_id)
