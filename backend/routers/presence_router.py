"""Admin readiness endpoint — separate from LiveControl (source plan Phase 4)."""
import asyncpg
from fastapi import APIRouter, Depends, HTTPException, Request, Response

from core import presence
from core.config import settings
from core.dependencies import get_current_user, get_db_pool
from core.exceptions import NotFoundError
from core.rbac import require_event_any_permission, require_pilot_grant
from models.presence_schemas import EventReadinessOut
from routers._common import ensure_user, map_err
from services import presence_service

router = APIRouter(prefix="/events", tags=["Readiness"])


def _etag_matches(header: str | None, etag: str) -> bool:
    if not header:
        return False
    current = etag.removeprefix("W/")
    for part in header.split(","):
        if part.strip().removeprefix("W/") == current:
            return True
    return False


@router.get("/{event_id}/readiness", response_model=EventReadinessOut)
async def readiness(
    event_id: int,
    request: Request,
    response: Response,
    user_ctx: dict = Depends(get_current_user),
    pool: asyncpg.Pool = Depends(get_db_pool),
):
    """ETag/304 — poll 3 วิ; 200 ครั้งแรก + 304 เมื่อ state ไม่เปลี่ยน."""
    uid = ensure_user(user_ctx)
    try:
        body, etag = await presence_service.event_readiness(
            pool, actor_id=uid, event_id=event_id,
        )
    except Exception as e:  # noqa: BLE001 — router แปลง domain error เป็น HTTP
        raise map_err(e)

    headers = {
        "ETag": etag,
        "Cache-Control": "private, no-store",
        "Vary": "Authorization",
    }
    if _etag_matches(request.headers.get("if-none-match"), etag):
        return Response(status_code=304, headers=headers)
    response.headers.update(headers)
    return body


@router.post("/{event_id}/presence/pulse", status_code=204)
async def presence_pulse(
    event_id: int,
    user_ctx: dict = Depends(get_current_user),
    pool: asyncpg.Pool = Depends(get_db_pool),
):
    """On-demand pulse — ตั้ง key TTL 10 วิ ให้ generator ส่ง probe รอบถัดไป (ไม่ bypass budget)."""
    if not settings.PRESENCE_ENABLED:
        raise HTTPException(status_code=404, detail="presence disabled")
    uid = ensure_user(user_ctx)
    try:
        async with pool.acquire() as conn:
            await require_event_any_permission(
                conn, uid, event_id, presence_service.READINESS_PERMISSIONS,
            )
            await require_pilot_grant(
                conn, uid, event_id, presence_service.PILOT_READINESS_SCOPES,
            )
            exists = await conn.fetchval(
                "SELECT 1 FROM events WHERE id = $1 AND deleted_at IS NULL", int(event_id),
            )
            if not exists:
                raise NotFoundError("ไม่พบ event")
        await presence.request_pulse(int(event_id))
    except Exception as e:  # noqa: BLE001 — router แปลง domain error เป็น HTTP
        raise map_err(e)
    return Response(status_code=204)
