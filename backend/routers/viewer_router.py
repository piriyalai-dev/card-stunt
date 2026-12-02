import asyncio
import json

import asyncpg
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse, Response, JSONResponse

from core.config import settings
from core.dependencies import get_db_pool, get_current_user
from core.live_stream import hub
from routers._common import map_err
from services import live_service, viewer_service, cheering_live_service, showcase_service

router = APIRouter(prefix="/viewer", tags=["Viewer"])


@router.get("/my-events")
async def my_events(user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    try:
        return await viewer_service.my_events(pool, user_ctx["user_id"])
    except Exception as e:
        raise map_err(e)


@router.get("/events/{slug}/my-seat")
async def my_seat(slug: str, request: Request, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    try:
        seat, published_version = await viewer_service.my_seat(pool, user_ctx["user_id"], slug)
    except Exception as e:
        raise map_err(e)
    etag = f'W/"{slug}-v{published_version}-u{user_ctx["user_id"]}"'
    headers = {"ETag": etag, "Cache-Control": "private, no-cache"}
    if request.headers.get("if-none-match") == etag:
        return Response(status_code=304, headers=headers)
    return JSONResponse(content=seat, headers=headers)


@router.get("/events/{slug}/my-cues")
async def my_cues(slug: str, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    """คิวเฉพาะที่นั่ง (โหมดแสตนเชียร์) — seat-scoped, เฉพาะ section ที่เผยแพร่."""
    try:
        return await viewer_service.my_cues(pool, user_ctx["user_id"], slug)
    except Exception as e:
        raise map_err(e)


@router.get("/events/{slug}/showcase")
async def showcase(slug: str, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    """แกลเลอรี/แอนิเมชันรวมหลังจบงาน — เปิดด้วย showcase_enabled (ไม่ต้องมีชื่อใน roster)."""
    try:
        return await showcase_service.get_showcase(pool, user_ctx["user_id"], slug)
    except Exception as e:
        raise map_err(e)


@router.get("/events/{slug}/version")
async def version(slug: str, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    try:
        return await viewer_service.version(pool, user_ctx["user_id"], slug)
    except Exception as e:
        raise map_err(e)


@router.get("/events/{slug}/cheering-live")
async def cheering_live(
    slug: str,
    request: Request,
    user_ctx: dict = Depends(get_current_user),
    pool: asyncpg.Pool = Depends(get_db_pool),
):
    """SSE คุมซ้อม cheering — snapshot สถานะ (section/frame) + live event เมื่อสตาฟเปลี่ยน."""
    try:
        event_id = await viewer_service.event_id_for_member(pool, user_ctx["user_id"], slug)
    except Exception as e:
        raise map_err(e)

    if hub.at_capacity(event_id):
        raise HTTPException(status_code=503, detail="เซิร์ฟเวอร์มีผู้รับสตรีมเต็มแล้ว")

    async def event_gen():
        queue = hub.subscribe(event_id)
        try:
            async with pool.acquire() as conn:
                state = await cheering_live_service.get_state(conn, event_id)
            yield _sse("snapshot", json.dumps(state, ensure_ascii=False, default=str))
            while True:
                try:
                    payload = await asyncio.wait_for(queue.get(), timeout=settings.STREAM_HEARTBEAT_SECONDS)
                except asyncio.TimeoutError:
                    yield ": keepalive\n\n"
                    if await request.is_disconnected():
                        return
                    continue
                if isinstance(payload, dict) and payload.get("mode") == "cheering":
                    yield _sse("live", json.dumps(payload, ensure_ascii=False, default=str))
        finally:
            hub.unsubscribe(event_id, queue)

    return StreamingResponse(
        event_gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no", "Connection": "keep-alive"},
    )


def _sse(event: str | None, data: str) -> str:
    prefix = f"event: {event}\n" if event else ""
    return f"{prefix}data: {data}\n\n"


@router.get("/events/{slug}/live")
async def live(
    slug: str,
    request: Request,
    user_ctx: dict = Depends(get_current_user),
    pool: asyncpg.Pool = Depends(get_db_pool),
):
    """SSE live (auth'd) — snapshot แรก + poke เมื่อ state เปลี่ยน · ตัด stunt_ids/event_id."""
    try:
        event_id = await viewer_service.event_id_for_member(pool, user_ctx["user_id"], slug)
    except Exception as e:
        raise map_err(e)

    if hub.at_capacity(event_id):
        raise HTTPException(status_code=503, detail="เซิร์ฟเวอร์มีผู้รับสตรีมเต็มแล้ว")

    async def event_gen():
        queue = hub.subscribe(event_id)
        try:
            state = await live_service.get_live_state_viewer(pool, event_id)
            yield _sse("snapshot", json.dumps(state, ensure_ascii=False, default=str))
            while True:
                try:
                    payload = await asyncio.wait_for(queue.get(), timeout=settings.STREAM_HEARTBEAT_SECONDS)
                except asyncio.TimeoutError:
                    yield ": keepalive\n\n"
                    if await request.is_disconnected():
                        return
                    continue
                yield _sse("live", json.dumps(payload, ensure_ascii=False, default=str))
        finally:
            hub.unsubscribe(event_id, queue)

    return StreamingResponse(
        event_gen(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )
