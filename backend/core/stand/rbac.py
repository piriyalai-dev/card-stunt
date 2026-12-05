"""RBAC ของ stand — membership ระดับโปรเจกต์ (ADR-009).

⚠️ ห้าม import `core.rbac` ของ Pixel — โมดูลนี้มี catalogue ของตัวเอง
   (`backend/config/stand_roles.json`) และ system admin คือ `users.role = 'admin'`
"""

import json
import os

import asyncpg

from core.config import settings
from core.stand.errors import forbidden

_ROLE_CACHE: dict | None = None


def _roles_path() -> str:
    backend_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return os.path.join(backend_dir, "config", "stand_roles.json")


def _load_roles() -> dict:
    global _ROLE_CACHE
    if _ROLE_CACHE is None:
        try:
            with open(_roles_path(), encoding="utf-8") as f:
                _ROLE_CACHE = json.load(f).get("roles", {})
        except Exception:
            _ROLE_CACHE = {}
    return _ROLE_CACHE


def clear_role_cache() -> None:
    """ล้าง cache สิทธิ์ระดับโมดูล (ใช้ในชุดทดสอบ)."""
    global _ROLE_CACHE
    _ROLE_CACHE = None


def get_role_info(role: str) -> dict:
    data = _load_roles().get(role, {})
    return {
        "label": data.get("label", role),
        "permissions": list(data.get("permissions", [])),
    }


def role_permissions(role: str) -> list[str]:
    return get_role_info(role)["permissions"]


async def is_system_admin(conn: asyncpg.Connection, user_id: int) -> bool:
    """Pixel admin (system admin) ผ่านทุก endpoint ของ stand."""
    if settings.SUPER_ADMIN_ID and int(user_id) == int(settings.SUPER_ADMIN_ID):
        return True
    role = await conn.fetchval(
        "SELECT role FROM public.users WHERE id = $1 AND deleted_at IS NULL",
        int(user_id),
    )
    return role == "admin"


async def get_member_role(
    conn: asyncpg.Connection, user_id: int, project_id: int
) -> str | None:
    return await conn.fetchval(
        "SELECT role FROM stand.members WHERE project_id = $1 AND user_id = $2",
        int(project_id),
        int(user_id),
    )


async def require_project_permission(
    conn: asyncpg.Connection, user_id: int, project_id: int, permission: str
) -> bool:
    """ผ่านถ้าเป็น system admin หรือ membership role มี permission ที่ขอ."""
    if await is_system_admin(conn, user_id):
        return True

    role = await get_member_role(conn, user_id, project_id)
    if role and permission in role_permissions(role):
        return True
    raise forbidden()
