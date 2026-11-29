import asyncpg
from fastapi import APIRouter, Depends, HTTPException

from core.dependencies import get_current_user, get_db_pool
from core.rbac import get_user_role, get_role_info
from core.exceptions import ForbiddenError
from services import pirivoice_client

router = APIRouter(prefix="/pirivoice-users", tags=["PIRIvoice Users"])


async def _can_search_students(conn: asyncpg.Connection, user_id: int) -> bool:
    """scope=students — ต้องมี MANAGE_ROSTERS (อย่างน้อย 1 event) หรือ MANAGE_USERS (admin)."""
    role = await get_user_role(conn, user_id)
    if role is None:
        raise ForbiddenError("Access Denied: ไม่พบผู้ใช้")
    info = get_role_info(role)
    if info["is_admin"]:
        return True
    perms = info["permissions"]
    if "MANAGE_USERS" in perms:
        return True
    if "MANAGE_ROSTERS" in perms:
        member = await conn.fetchval("SELECT 1 FROM event_members WHERE user_id = $1 LIMIT 1", user_id)
        if member:
            return True
    raise ForbiddenError("Access Denied: คุณไม่มีสิทธิ์ค้นผู้ใช้")


async def _can_search_all(conn: asyncpg.Connection, user_id: int) -> bool:
    """scope=all — ต้องมี MANAGE_USERS หรือ MANAGE_EVENTS (admin เท่านั้น)."""
    role = await get_user_role(conn, user_id)
    if role is None:
        raise ForbiddenError("Access Denied: ไม่พบผู้ใช้")
    info = get_role_info(role)
    if info["is_admin"]:
        return True
    if "MANAGE_USERS" in info["permissions"] or "MANAGE_EVENTS" in info["permissions"]:
        return True
    raise ForbiddenError("Access Denied: คุณไม่มีสิทธิ์ค้นผู้ใช้")


@router.get("/search")
async def search_users(
    q: str,
    scope: str = "students",
    limit: int = 15,
    user_ctx: dict = Depends(get_current_user),
    pool: asyncpg.Pool = Depends(get_db_pool),
):
    """Search proxy ไป PIRIvoice — พิมพ์ ≥2 ตัวอักษรถึงจะยิง (anti-dump)."""
    if scope not in ("students", "all"):
        raise HTTPException(status_code=400, detail="scope ต้องเป็น 'students' หรือ 'all'")

    try:
        async with pool.acquire() as conn:
            if scope == "students":
                await _can_search_students(conn, user_ctx["user_id"])
            else:
                await _can_search_all(conn, user_ctx["user_id"])
    except ForbiddenError as e:
        raise HTTPException(status_code=403, detail=str(e))

    if len(q.strip()) < 2:
        return {"items": []}

    items = await pirivoice_client.client.search_users(q, scope, min(max(1, limit), 20))
    return {"items": items}
