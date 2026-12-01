import json
import os

import asyncpg

from core.config import settings
from core.exceptions import ForbiddenError

# สิทธิ์ทั้งหมดของ Pixel Stand (4 roles → ~17 perms)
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
    "VIEW_EVENTS",       # designer/staff: อ่านข้อมูลงานทุกงาน
    "VIEW_STUNTS",       # designer/staff: อ่านภาพ/ฉากทุกงาน
    "VIEW_ROSTERS",      # staff: อ่านรายชื่อที่นั่งทุกงาน
    "MANAGE_SECTIONS",   # cheering: ใบเพลง/เซกชัน + เฟรม
    "MANAGE_PROPS",      # cheering: คลังอุปกรณ์
    "MANAGE_ACTIONS",    # cheering: คลังท่าทาง
]

# ── บทบาทภายในคณะสี (house_members.role) → ชุดสิทธิ์ (tenant-scoped) ──
# ใช้เฉพาะ event โหมด cheering_stand — card_stunt ยังใช้ role ระดับ global ตามเดิม
_HOUSE_DESIGN = {
    "VIEW_EVENTS", "VIEW_STUNTS",
    "MANAGE_STANDS", "MANAGE_SECTIONS", "MANAGE_PROPS", "MANAGE_ACTIONS",
    "MANAGE_REVISIONS", "PUBLISH_STUNTS",
}
_HOUSE_STAFF = {
    "VIEW_EVENTS", "VIEW_STUNTS", "VIEW_ROSTERS",
    "MANAGE_ROSTERS", "CONTROL_LIVE", "EXPORT",
}
HOUSE_ROLE_PERMISSIONS = {
    "head": _HOUSE_DESIGN | _HOUSE_STAFF | {"MANAGE_EVENTS"},
    "designer": _HOUSE_DESIGN,
    "staff": _HOUSE_STAFF,
    "student": set(),
}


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


async def member_house_ids(conn: asyncpg.Connection, user_id: int) -> list[int]:
    """house_id ทั้งหมดที่ user เป็นสมาชิก — ใช้กรอง event cheering แบบ tenant isolation."""
    rows = await conn.fetch("SELECT house_id FROM house_members WHERE user_id = $1", int(user_id))
    return [r["house_id"] for r in rows]


async def require_event_permission(
    conn: asyncpg.Connection, user_id: int, event_id: int, required_permission: str,
):
    """RBAC แบบ multi-tenant.

    - SUPER_ADMIN_ID / admin (is_admin) → global bypass
    - event โหมด **cheering_stand** (house_id ไม่ว่าง):
        ต้องเป็นสมาชิกคณะสีนั้น → สิทธิ์มาจาก house_members.role (ไม่ใช่ role global)
        ⇒ designer คณะ A แตะ event คณะ B ไม่ได้ · student ในคณะ → 403 เสมอ
    - event โหมด card_stunt (หรือไม่พบ event) → ตาม role global ระดับเดิม
    - student (global) → 403 ทุกกรณี (นักเรียนใช้ได้แค่ /viewer/*)
    """
    if settings.SUPER_ADMIN_ID and int(user_id) == int(settings.SUPER_ADMIN_ID):
        return True

    role = await get_user_role(conn, user_id)
    if role is None:
        raise ForbiddenError("Access Denied: ไม่พบผู้ใช้")
    info = get_role_info(role)
    if info["is_admin"]:
        return True

    ev = await conn.fetchrow(
        "SELECT project_mode, house_id FROM events WHERE id = $1 AND deleted_at IS NULL", event_id,
    )

    # ── โหมดแสตนเชียร์: tenant-scoped RBAC ตาม house membership ──
    if ev is not None and ev["project_mode"] == "cheering_stand":
        if role == "student":
            raise ForbiddenError("Access Denied: นักเรียนเข้าถึงส่วนจัดการไม่ได้")
        house_id = ev["house_id"]
        if house_id is None:
            raise ForbiddenError("Access Denied: event แสตนเชียร์ไม่มีคณะสีผูกอยู่")
        house_role = await conn.fetchval(
            "SELECT role FROM house_members WHERE house_id = $1 AND user_id = $2",
            house_id, int(user_id),
        )
        if house_role is None:
            raise ForbiddenError("Access Denied: คุณไม่ใช่สมาชิกของคณะสีนี้")
        if required_permission not in HOUSE_ROLE_PERMISSIONS.get(house_role, set()):
            raise ForbiddenError(f"Access Denied: บทบาท '{house_role}' ไม่มีสิทธิ์ '{required_permission}'")
        return True

    # ── โหมดแปรอักษร / ของเดิม: role global ──
    if role == "student":
        raise ForbiddenError("Access Denied: นักเรียนเข้าถึงส่วนจัดการไม่ได้")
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
