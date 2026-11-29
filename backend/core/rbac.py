import json
import os

import asyncpg

from core.config import settings
from core.exceptions import ForbiddenError

# สิทธิ์ทั้งหมดของ Pixel Stand (4 roles → ~14 perms — ตาม design report §3)
AVAILABLE_PERMISSIONS = [
    "MANAGE_USERS",      # admin: จัดการ user/role
    "MANAGE_EVENTS",     # admin: event CRUD + duplicate + publish
    "MANAGE_STANDS",     # admin: ตั้งค่าแสตน + blocked seats
    "MANAGE_PALETTES",   # admin/designer: ชุดสี
    "MANAGE_STUNTS",     # designer: ภาพ/ฉาก CRUD + reorder
    "MANAGE_REVISIONS",  # designer: รีวิชัน/restore
    "PUBLISH_STUNTS",    # admin/designer: เผยแพร่โพย
    "CONTROL_LIVE",      # staff: คุมคิวสด
    "MANAGE_ROSTERS",    # staff: import รายชื่อที่นั่ง
    "EXPORT",            # staff: export PDF/CSV/ZIP
    "VIEW_AUDIT_LOG",    # admin: ดูบันทึกการใช้งาน
    "VIEW_EVENTS",       # designer/staff: อ่านข้อมูลงาน (scoped ตาม event_members)
    "VIEW_STUNTS",       # designer/staff: อ่านภาพ/ฉาก (scoped ตาม event_members)
    "VIEW_ROSTERS",      # staff: อ่านรายชื่อที่นั่ง (scoped ตาม event_members)
]


async def get_user_role(conn: asyncpg.Connection, user_id: int):
    row = await conn.fetchrow(
        "SELECT role FROM users WHERE id = $1 AND deleted_at IS NULL",
        int(user_id),
    )
    return row["role"] if row else None


async def require_permission(conn: asyncpg.Connection, user_id: int, required_permission: str):
    """RBAC: SUPER_ADMIN_ID ผ่านฉลุย · role ที่ is_admin ผ่านฉลุย · ไม่งั้นเช็ค permission จาก roles.json."""
    if settings.SUPER_ADMIN_ID and int(user_id) == int(settings.SUPER_ADMIN_ID):
        return True

    role = await get_user_role(conn, user_id)
    if role is None:
        raise ForbiddenError("Access Denied: ไม่พบผู้ใช้")
    info = get_role_info(role)
    if info["is_admin"]:
        return True
    if required_permission not in info["permissions"]:
        raise ForbiddenError(f"Access Denied: คุณไม่มีสิทธิ์ '{required_permission}'")
    return True


async def require_event_permission(
    conn: asyncpg.Connection, user_id: int, event_id: int, required_permission: str,
):
    """RBAC แบบ per-event (designer/staff ต้องอยู่ใน `event_members` ของงานนั้น · student ห้ามเข้า).

    - SUPER_ADMIN_ID / admin (is_admin) → global bypass
    - student → 403 เสมอ (นักเรียนใช้ได้แค่ /viewer/*)
    - designer/staff → ต้องมีแถว event_members(event_id, user_id) + มี permission นั้น
    """
    if settings.SUPER_ADMIN_ID and int(user_id) == int(settings.SUPER_ADMIN_ID):
        return True

    role = await get_user_role(conn, user_id)
    if role is None:
        raise ForbiddenError("Access Denied: ไม่พบผู้ใช้")
    info = get_role_info(role)
    if info["is_admin"]:
        return True
    if role == "student":
        raise ForbiddenError("Access Denied: นักเรียนเข้าถึงส่วนจัดการไม่ได้")

    member = await conn.fetchval(
        "SELECT 1 FROM event_members WHERE event_id = $1 AND user_id = $2",
        int(event_id), int(user_id),
    )
    if not member:
        raise ForbiddenError("Access Denied: คุณไม่มีสิทธิ์ในงานนี้")

    if required_permission not in info["permissions"]:
        raise ForbiddenError(f"Access Denied: คุณไม่มีสิทธิ์ '{required_permission}'")
    return True


# แคช roles (อ่าน config/roles.json ครั้งเดียว)
_ROLE_CACHE = None


def _load_roles() -> dict:
    global _ROLE_CACHE
    if _ROLE_CACHE is None:
        roles_path = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "config", "roles.json",
        )
        try:
            with open(roles_path, encoding="utf-8") as f:
                _ROLE_CACHE = json.load(f).get("roles", {})
        except Exception:
            _ROLE_CACHE = {}
    return _ROLE_CACHE


def get_role_info(role: str) -> dict:
    data = _load_roles().get(role, {})
    return {
        "label": data.get("label", role),
        "is_admin": bool(data.get("is_admin", False)),
        "permissions": list(data.get("permissions", [])),
    }


def get_role_permissions(role: str) -> list:
    return get_role_info(role)["permissions"]


def get_role_is_admin(role: str) -> bool:
    return get_role_info(role)["is_admin"]
