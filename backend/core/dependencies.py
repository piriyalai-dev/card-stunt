import asyncio
from typing import Optional

import asyncpg
from fastapi import HTTPException, Request, Security
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt

from core.config import settings

bearer_auth = HTTPBearer(auto_error=False)


async def get_db_pool(request: Request) -> asyncpg.Pool:
    return request.app.state.db_pool




# Coalesce concurrent `token_version` lookups into one query per event loop tick.
# No caching: every request still revalidates the current DB row (revoked/deleted
# users fail immediately); only the round-trips are shared.
_LOOKUP_PENDING: dict[tuple, dict[int, list[asyncio.Future]]] = {}
_LOOKUP_TASKS: dict[tuple, asyncio.Task] = {}
_LOOKUP_WINDOW_S = 0.002


async def _flush_token_versions(pool: asyncpg.Pool, key: tuple) -> None:
    await asyncio.sleep(_LOOKUP_WINDOW_S)
    bucket = _LOOKUP_PENDING.pop(key, {})
    _LOOKUP_TASKS.pop(key, None)
    if not bucket:
        return
    try:
        rows = await pool.fetch(
            "SELECT id, token_version FROM users"
            " WHERE id = ANY($1::int[]) AND deleted_at IS NULL",
            list(bucket.keys()),
        )
        by_id = {int(r["id"]): r for r in rows}
        for uid, futs in bucket.items():
            row = by_id.get(uid)
            for fut in futs:
                if not fut.done():
                    fut.set_result(row)
    except BaseException as e:  # noqa: BLE001 — propagate to every waiter
        for futs in bucket.values():
            for fut in futs:
                if not fut.done():
                    fut.set_exception(e)


async def _token_versions(pool: asyncpg.Pool, user_id: int):
    loop = asyncio.get_running_loop()
    key = (loop, pool)
    bucket = _LOOKUP_PENDING.setdefault(key, {})
    fut = loop.create_future()
    bucket.setdefault(user_id, []).append(fut)
    task = _LOOKUP_TASKS.get(key)
    if task is None or task.done():
        _LOOKUP_TASKS[key] = loop.create_task(_flush_token_versions(pool, key))
    return await fut

# 🚀 แปลงทุก Request ให้เป็น user_id ผ่าน JWT Bearer token
async def get_current_user(
    request: Request,
    auth: Optional[HTTPAuthorizationCredentials] = Security(bearer_auth),
) -> dict:
    """JWT Bearer → {"user_id", "must_change_password"} · revalidate ว่า user ยัง active อยู่.

    - token หมดอายุ/ไม่ถูกต้อง → 401
    - user ถูกลบ (soft delete) → 401 (token เก่าใช้ต่อไม่ได้)
    """
    if not auth:
        raise HTTPException(status_code=401, detail="Not authenticated: Bearer Token required")
    try:
        payload = jwt.decode(auth.credentials, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM])
    except JWTError:
        raise HTTPException(status_code=401, detail="Invalid or expired token")

    # refresh token ห้ามใช้เป็น access token
    if payload.get("type") != "access":
        raise HTTPException(status_code=401, detail="Invalid token: not an access token")
    user_id = payload.get("user_id")
    ver = payload.get("ver")
    if user_id is None or ver is None:
        raise HTTPException(status_code=401, detail="Invalid token: Missing claims")

    pool = request.app.state.db_pool
    row = await _token_versions(pool, int(user_id))
    # row None = user ถูกลบ · ver ไม่ตรง = session ถูกเพิกถอน
    if row is None or int(row["token_version"]) != int(ver):
        raise HTTPException(status_code=401, detail="Invalid or expired token")

    request.state.ops_actor_id = int(user_id)
    return {"user_id": int(user_id), "token_version": int(ver), "must_change_password": False}
