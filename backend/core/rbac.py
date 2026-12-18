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
    """RBAC ตาม role (เห็นทุกงานตามสิทธิ์ · ไม่ต้องเป็น member รายงาน · student ห้ามเข้า).

    - SUPER_ADMIN_ID / admin (is_admin) → global bypass
    - student → 403 เสมอ (นักเรียนใช้ได้แค่ /viewer/*)
    - designer/staff → ผ่านถ้า role มี permission นั้น (ทุก event)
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

    if required_permission not in info["permissions"]:
        raise ForbiddenError(f"Access Denied: คุณไม่มีสิทธิ์ '{required_permission}'")
    return True


async def require_event_any_permission(
    conn: asyncpg.Connection, user_id: int, event_id: int,
    required_permissions: tuple[str, ...],
):
    """เหมือน `require_event_permission` แต่ผ่านถ้ามีสิทธิ์ใดก็ได้ใน `required_permissions`."""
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

    if not any(perm in info["permissions"] for perm in required_permissions):
        joined = " หรือ ".join(f"'{perm}'" for perm in required_permissions)
        raise ForbiddenError(f"Access Denied: คุณไม่มีสิทธิ์ {joined}")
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


# Scope → role permissions that grant it.
# Owner decision 2026-12-18: use the existing role permissions instead of
# per-scope field grants (staff = staff pages, designer ⊃ staff, admin = setup).
# Explicit field_grants rows still win when present (zone scoping keeps working).
_FIELD_SCOPE_PERMS = {
    "conductor": ("CONTROL_LIVE",),
    "field.read": ("VIEW_EVENTS",),
    "help.manage": ("VIEW_EVENTS",),
    "ready.manage": ("VIEW_EVENTS",),
    "roster.read": ("VIEW_ROSTERS",),
    "roster.manage": ("MANAGE_ROSTERS",),
    "seat.read": ("VIEW_STUNTS", "VIEW_EVENTS"),
    "draft.read": ("VIEW_STUNTS", "MANAGE_STUNTS"),
    "publish": ("PUBLISH_STUNTS",),
    "attendance.read": ("VIEW_ROSTERS", "CONTROL_LIVE"),
}


async def _role_allows_field_scope(conn: asyncpg.Connection, user_id: int, scope: str) -> bool:
    role = await get_user_role(conn, user_id)
    if role is None:
        return False
    info = get_role_info(role)
    if info["is_admin"]:
        return True
    wanted = _FIELD_SCOPE_PERMS.get(scope)
    if not wanted:
        return False
    perms = set(info["permissions"])
    return any(perm in perms for perm in wanted)


async def has_field_grant(
    conn: asyncpg.Connection, user_id: int, event_id: int, scope: str, *,
    seat: tuple[int, int, int] | None = None, lock: bool = False,
) -> bool:
    """Field authorization: explicit grant rows first, then role permissions.

    Writers hold the event lock and pin the explicit grant until their transaction
    completes. Role-based access is event-wide (no zone scoping).
    """
    stand_id, row, col = seat if seat is not None else (None, None, None)
    query = """
        SELECT g.id FROM field_grants g
        JOIN events e ON e.id=g.event_id AND e.deleted_at IS NULL AND e.project_mode='card_stunt'
        JOIN users u ON u.id=g.user_id AND u.deleted_at IS NULL AND u.role<>'student'
        WHERE g.event_id=$1 AND g.user_id=$2 AND g.scope=$3
          AND g.deleted_at IS NULL AND g.revoked_at IS NULL
          AND (g.expires_at IS NULL OR g.expires_at>clock_timestamp())
          AND (g.stand_id IS NULL OR EXISTS (
              SELECT FROM stands s
              WHERE s.event_id=g.event_id AND s.id=g.stand_id AND s.id=$4::int AND s.deleted_at IS NULL
                AND s.field_zone_revision=g.zone_revision
                AND s.zones @> jsonb_build_array(jsonb_build_object(
                    'name',g.zone_name,'cells',jsonb_build_array(jsonb_build_object('row',$5::int,'col',$6::int))
                ))
          ))
        ORDER BY g.id LIMIT 1
    """
    if lock:
        query += " FOR SHARE OF e, g, u"
    found = await conn.fetchval(query, event_id, user_id, scope, stand_id, row, col) is not None
    if found:
        return True
    return await _role_allows_field_scope(conn, user_id, scope)


async def has_any_field_grant(
    conn: asyncpg.Connection, user_id: int, event_id: int, scopes: tuple[str, ...], *,
    seat: tuple[int, int, int] | None = None, lock: bool = False,
) -> bool:
    for scope in scopes:
        if await has_field_grant(conn, user_id, event_id, scope, seat=seat, lock=lock):
            return True
    return False


async def require_field_grant(
    conn: asyncpg.Connection, user_id: int, event_id: int, scope: str, *,
    seat: tuple[int, int, int] | None = None, lock: bool = False,
) -> None:
    if not await has_field_grant(conn, user_id, event_id, scope, seat=seat, lock=lock):
        raise ForbiddenError("ไม่มีสิทธิ์สนามสำหรับงานหรือตำแหน่งนี้")


async def is_pilot_event(
    conn: asyncpg.Connection, event_id: int, *, event_lock: str | None = None,
) -> bool:
    clause = f" {event_lock}" if event_lock in ("FOR UPDATE", "FOR SHARE") else ""
    state = await conn.fetchval(
        "SELECT field_state FROM events"
        f" WHERE id=$1 AND deleted_at IS NULL AND project_mode='card_stunt'{clause}",
        event_id,
    )
    return state is not None and state != "legacy"


async def require_pilot_grant(
    conn: asyncpg.Connection, user_id: int, event_id: int, scopes: str | tuple[str, ...], *,
    seat: tuple[int, int, int] | None = None, lock: bool = False, event_lock: str | None = None,
) -> bool:
    """Enforce field grants when the event is enrolled in pilot field control."""
    if not await is_pilot_event(conn, event_id, event_lock=event_lock):
        return False
    wanted = (scopes,) if isinstance(scopes, str) else scopes
    if not await has_any_field_grant(conn, user_id, event_id, wanted, seat=seat, lock=lock):
        raise ForbiddenError("ไม่มีสิทธิ์สนามสำหรับงานหรือตำแหน่งนี้")
    return True


async def authorized_scope_cells(
    conn: asyncpg.Connection, user_id: int, event_id: int, scope: str,
) -> tuple[bool, set[tuple[int, int, int]]]:
    """Return (event_wide, allowed_cells) for one scope at the current zone revisions."""
    if await _role_allows_field_scope(conn, user_id, scope):
        return True, set()
    rows = await conn.fetch("""
        SELECT g.stand_id, g.zone_name, s.zones
        FROM field_grants g
        JOIN events e ON e.id=g.event_id AND e.deleted_at IS NULL AND e.project_mode='card_stunt'
        JOIN users u ON u.id=g.user_id AND u.deleted_at IS NULL AND u.role<>'student'
        LEFT JOIN stands s ON s.event_id=g.event_id AND s.id=g.stand_id
            AND s.deleted_at IS NULL AND s.field_zone_revision=g.zone_revision
        WHERE g.event_id=$1 AND g.user_id=$2 AND g.scope=$3
          AND g.deleted_at IS NULL AND g.revoked_at IS NULL
          AND (g.expires_at IS NULL OR g.expires_at>clock_timestamp())
    """, event_id, user_id, scope)
    allowed: set[tuple[int, int, int]] = set()
    for r in rows:
        if r["stand_id"] is None:
            return True, set()
        if r["zones"] is None:
            continue
        zones = json.loads(r["zones"]) if isinstance(r["zones"], str) else r["zones"]
        for z in zones or ():
            if isinstance(z, dict) and z.get("name") == r["zone_name"]:
                for cell in z.get("cells") or ():
                    if isinstance(cell, dict) and "row" in cell and "col" in cell:
                        allowed.add((int(r["stand_id"]), int(cell["row"]), int(cell["col"])))
    return False, allowed


async def require_live_control(
    conn: asyncpg.Connection, user_id: int, event_id: int, *, write: bool = False,
) -> None:
    """Keep legacy control, but never inherit control of a pilot event from global RBAC."""
    await require_event_permission(conn, user_id, event_id, "CONTROL_LIVE")
    await require_pilot_grant(
        conn, user_id, event_id, "conductor", lock=write,
        event_lock="FOR UPDATE" if write else None,
    )
