"""ตัวช่วยร่วมของ services/stand — project lookup, slug, version bump."""

import json
import re
import secrets

import asyncpg

from core.stand.errors import conflict, forbidden, not_found


def parse_jsonb(value, default=None):
    """asyncpg คืน JSONB เป็น str (ไม่มี codec) — แปลงเป็น object ก่อนส่งออก."""
    if isinstance(value, str):
        try:
            return json.loads(value)
        except Exception:
            return [] if default is None else default
    if value is None:
        return [] if default is None else default
    return value

PROJECT_COLS = (
    "id, slug, name, house_name, color_hex, academic_year, lifecycle,"
    " celebration_message, watermark_enabled, viewer_access_start, viewer_access_end,"
    " version, created_at, updated_at"
)

# ต้องใช้ตัวนี้เมื่อ query JOIN ตารางอื่น (เช่น stand.members) — กัน column ชื่อซ้ำ
PROJECT_COLS_P = (
    "p.id, p.slug, p.name, p.house_name, p.color_hex, p.academic_year, p.lifecycle,"
    " p.celebration_message, p.watermark_enabled, p.viewer_access_start,"
    " p.viewer_access_end, p.version, p.created_at, p.updated_at"
)

_COUNT_SQL = """
    (SELECT COUNT(*) FROM stand.songs s
      WHERE s.project_id = p.id AND s.deleted_at IS NULL) AS song_count,
    (SELECT COUNT(*) FROM stand.frames f
      JOIN stand.songs s ON s.id = f.song_id
      WHERE s.project_id = p.id AND s.deleted_at IS NULL AND f.deleted_at IS NULL) AS frame_count
"""


async def get_project_row(conn: asyncpg.Connection, project_id: int) -> dict:
    row = await conn.fetchrow(
        f"SELECT {PROJECT_COLS} FROM stand.projects"
        " WHERE id = $1 AND deleted_at IS NULL",
        int(project_id),
    )
    if not row:
        raise not_found("PROJECT")
    return dict(row)


async def get_project_out(
    conn: asyncpg.Connection, project_id: int, user_id: int
) -> dict:
    row = await conn.fetchrow(
        f"""
        SELECT {PROJECT_COLS}, {_COUNT_SQL},
               (SELECT role FROM stand.members m
                 WHERE m.project_id = p.id AND m.user_id = $2) AS my_role
          FROM stand.projects p
         WHERE p.id = $1 AND p.deleted_at IS NULL
        """,
        int(project_id),
        int(user_id),
    )
    if not row:
        raise not_found("PROJECT")
    return dict(row)


async def bump_project_version(conn: asyncpg.Connection, project_id: int) -> int:
    return await conn.fetchval(
        "UPDATE stand.projects SET version = version + 1, updated_at = NOW()"
        " WHERE id = $1 RETURNING version",
        int(project_id),
    )


async def assert_not_student(conn: asyncpg.Connection, user_id: int) -> None:
    role = await conn.fetchval(
        "SELECT role FROM public.users WHERE id = $1 AND deleted_at IS NULL",
        int(user_id),
    )
    if role is None:
        raise not_found("USER")
    if role == "student":
        raise forbidden("นักเรียนสร้างโปรเจกต์แสตนไม่ได้")


def _slugify(name: str) -> str:
    value = name.strip().lower()
    value = re.sub(r"[^a-z0-9]+", "-", value).strip("-")
    return value[:70]


async def _slug_exists(conn: asyncpg.Connection, slug: str) -> bool:
    return bool(
        await conn.fetchval("SELECT 1 FROM stand.projects WHERE slug = $1", slug)
    )


async def resolve_slug(
    conn: asyncpg.Connection, name: str, explicit: str | None
) -> str:
    """ถ้าผู้ใช้ส่ง slug มาเองและซ้ำ → 409; ถ้าสร้างเองให้เติม suffix จนไม่ซ้ำ."""
    if explicit:
        if await _slug_exists(conn, explicit):
            raise conflict("ERR-STAND-PROJECT-SLUG-TAKEN", "slug นี้ถูกใช้แล้ว")
        return explicit

    base = _slugify(name) or f"stand-{secrets.token_hex(3)}"
    candidate = base[:80]
    if not await _slug_exists(conn, candidate):
        return candidate
    for index in range(2, 50):
        suffix = f"-{index}"
        candidate = f"{base[: 80 - len(suffix)]}{suffix}"
        if not await _slug_exists(conn, candidate):
            return candidate
    return f"{base[:70]}-{secrets.token_hex(3)}"
