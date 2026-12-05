"""ตัวช่วยร่วมของ services/stand — project lookup, slug, version bump, shared write guard."""

import json
import re
import secrets

import asyncpg

from core.config import settings
from core.stand.errors import StandError, conflict, forbidden, not_found
from core.stand.rbac import get_member_role, is_system_admin, role_permissions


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


def assert_stand_writes_not_paused() -> None:
    """ปฏิเสธทุก Stand mutation ระหว่าง Step 2 drain/reconcile (reads ยังทำงานปกติ)."""
    if settings.STAND_WRITES_PAUSED:
        raise StandError(
            "ERR-STAND-WRITES-PAUSED",
            "ระบบกำลังพักการแก้ไขชั่วคราวระหว่างปรับปรุงข้อมูล กรุณาลองใหม่ในอีกสักครู่",
            503,
        )


async def authorize_extra_project_permission(
    conn: asyncpg.Connection,
    actor_id: int,
    project: dict,
    permission: str,
) -> None:
    """ตรวจสิทธิ์เสริมกับแถว project ที่ล็อกไว้แล้วตาม Role × Lifecycle Write Matrix (API-SPEC §2.2)."""
    if await is_system_admin(conn, actor_id):
        return
    role = await get_member_role(conn, actor_id, int(project["id"]))
    if not role or permission not in role_permissions(role):
        raise forbidden()
    lifecycle = project["lifecycle"]
    if lifecycle == "lockdown" and role == "staff" and permission != "STAND_LIVE":
        raise forbidden("งานอยู่ในสถานะล็อก — สตาฟไม่สามารถแก้ไขข้อมูลได้")
    if lifecycle == "showcase" and role != "head":
        raise forbidden("งานอยู่ในสถานะหลังจบงาน — แก้ไขได้เฉพาะหัวหน้าโปรเจกต์")


async def authorize_project_write(
    conn: asyncpg.Connection,
    actor_id: int,
    project_id: int,
    permission: str,
) -> dict:
    """Shared project-scoped write guard (API-SPEC §2.3, ADR-019).

    1. ตรวจ STAND_WRITES_PAUSED
    2. ล็อกแถว active stand.projects เป็นลำดับแรก (FOR NO KEY UPDATE)
    3. ตรวจ Role × Lifecycle Write Matrix หลังได้ lock
    """
    assert_stand_writes_not_paused()
    row = await conn.fetchrow(
        f"SELECT {PROJECT_COLS} FROM stand.projects"
        " WHERE id = $1 AND deleted_at IS NULL FOR NO KEY UPDATE",
        int(project_id),
    )
    if not row:
        raise not_found("PROJECT")
    project = dict(row)
    await authorize_extra_project_permission(conn, actor_id, project, permission)
    return project


async def acquire_layout_write_lock(
    conn: asyncpg.Connection,
    actor_id: int,
    layout_id: int,
    permission: str,
) -> tuple[dict, dict]:
    """Unified lock order: project (FOR NO KEY UPDATE) -> layout (FOR UPDATE)."""
    assert_stand_writes_not_paused()
    project_id = await conn.fetchval(
        """
        SELECT l.project_id
        FROM stand.layouts l
        JOIN stand.projects p ON p.id = l.project_id
        WHERE l.id = $1 AND l.deleted_at IS NULL AND p.deleted_at IS NULL
        """,
        int(layout_id),
    )
    if not project_id:
        raise not_found("LAYOUT")
    project = await authorize_project_write(conn, actor_id, int(project_id), permission)
    layout_row = await conn.fetchrow(
        """
        SELECT * FROM stand.layouts
        WHERE id = $1 AND project_id = $2 AND deleted_at IS NULL
        FOR UPDATE
        """,
        int(layout_id),
        int(project["id"]),
    )
    if not layout_row:
        raise not_found("LAYOUT")
    return project, dict(layout_row)


def _iter_timeline_docs(rows) -> list[dict]:
    docs: list[dict] = []
    for row in rows:
        meta = parse_jsonb(row["timeline_meta"], {})
        if isinstance(meta, dict) and meta.get("schema_version") == 1:
            docs.append(meta)
    return docs


async def timeline_uses_zone(
    conn: asyncpg.Connection, layout_id: int, zone_id: int
) -> bool:
    """ตรวจว่ามีเพลง v1 ที่ไม่ถูกลบในผังนี้ใช้ zone_id ใน timeline_meta หรือไม่."""
    rows = await conn.fetch(
        """
        SELECT timeline_meta
        FROM stand.songs
        WHERE layout_id = $1 AND deleted_at IS NULL AND timeline_meta <> '{}'::jsonb
        """,
        int(layout_id),
    )
    target_zid = int(zone_id)
    for doc in _iter_timeline_docs(rows):
        for track in doc.get("overlay_tracks") or []:
            dt = track.get("default_target") or {}
            if dt.get("type") == "zone" and dt.get("zone_id") == target_zid:
                return True
            for clip in track.get("clips") or []:
                t = clip.get("target") or {}
                if t.get("type") == "zone" and t.get("zone_id") == target_zid:
                    return True
    return False


async def timeline_uses_seats(
    conn: asyncpg.Connection, layout_id: int, seat_keys_set: set[str]
) -> bool:
    """ตรวจว่ามีเพลง v1 ที่ไม่ถูกลบในผังนี้อ้างพิกัดใน seat_keys_set หรือไม่."""
    if not seat_keys_set:
        return False
    rows = await conn.fetch(
        """
        SELECT timeline_meta
        FROM stand.songs
        WHERE layout_id = $1 AND deleted_at IS NULL AND timeline_meta <> '{}'::jsonb
        """,
        int(layout_id),
    )
    for doc in _iter_timeline_docs(rows):
        for clip in doc.get("main_clips") or []:
            if (set((clip.get("moves") or {}).keys()) | set((clip.get("targets") or {}).keys())) & seat_keys_set:
                return True
        for track in doc.get("overlay_tracks") or []:
            dt = track.get("default_target") or {}
            if dt.get("type") == "seats" and (set(dt.get("seats") or []) & seat_keys_set):
                return True
            for clip in track.get("clips") or []:
                t = clip.get("target") or {}
                if t.get("type") == "seats" and (set(t.get("seats") or []) & seat_keys_set):
                    return True
    return False


async def timeline_has_out_of_bounds(
    conn: asyncpg.Connection, layout_id: int, rows_limit: int, cols_limit: int
) -> bool:
    """ตรวจว่ามีเพลง v1 ที่ไม่ถูกลบอ้างที่นั่งนอกขนาดใหม่ (rows_limit x cols_limit) หรือไม่."""
    rows = await conn.fetch(
        """
        SELECT timeline_meta
        FROM stand.songs
        WHERE layout_id = $1 AND deleted_at IS NULL AND timeline_meta <> '{}'::jsonb
        """,
        int(layout_id),
    )

    def _oob(keys) -> bool:
        for k in keys:
            try:
                r_s, c_s = str(k).split(",", 1)
                r, c = int(r_s), int(c_s)
            except ValueError:
                continue
            if r >= rows_limit or c >= cols_limit or r < 0 or c < 0:
                return True
        return False

    for doc in _iter_timeline_docs(rows):
        for clip in doc.get("main_clips") or []:
            if _oob((clip.get("moves") or {}).keys()) or _oob((clip.get("targets") or {}).keys()):
                return True
        for track in doc.get("overlay_tracks") or []:
            dt = track.get("default_target") or {}
            if dt.get("type") == "seats" and _oob(dt.get("seats") or []):
                return True
            for clip in track.get("clips") or []:
                t = clip.get("target") or {}
                if t.get("type") == "seats" and _oob(t.get("seats") or []):
                    return True
    return False
