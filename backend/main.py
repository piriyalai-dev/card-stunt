import logging
import re
import uuid
from contextlib import asynccontextmanager

import asyncpg
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from core.config import settings
from core.init_db import init_db
from routers import ops_activity_router
from services.ops_activity import ActivityWriter, capture_request
from core.activity import begin_activity, clear_activity
from core.request_context import set_audit_context, clear_audit_context
from core.live_stream import hub
from core.field_stream import hub as field_hub, own_hub as field_own_hub
from core.client_ip import client_ip
from core.stand.rollout import verify_031_activation_ready
from services.pirivoice_client import client as pirivoice_client

from routers import (
    auth_router, users_router, events_router, stands_router, palettes_router,
    stunts_router, rosters_router, exports_router, live_router,
    audit_router, version_router, media_router, queue_router, viewer_router,
    attendance_router, pirivoice_users_router, positions_router, presence_router,
    shirt_sizes_router, badges_router, field_router, checkin_router, ops_logs_router,
)
from routers.stand import stand_router

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")
logger = logging.getLogger("API_MAIN")


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("🚀 Starting Pixel Stand API...")
    app.state.db_pool = await asyncpg.create_pool(
        settings.DATABASE_URL, min_size=1, max_size=settings.DB_POOL_MAX_SIZE,
    )
    await init_db(app.state.db_pool)

    # 🔒 Activation fence สำหรับ Stand Studio 031 (ADR-019): ปฏิเสธบูตหากเปิด flag แต่ DB ยังไม่พร้อม
    if settings.STAND_STUDIO_V1_WRITES_ENABLED:
        async with app.state.db_pool.acquire() as conn:
            await verify_031_activation_ready(conn)

    # 🔗 shared httpx client สำหรับเรียก PIRIvoice internal API (reuse TCP/TLS pool)
    await pirivoice_client.open()

    # 📡 เปิด live sync hub (Redis Pub/Sub) — `start()` ไม่ raise ถ้าต่อไม่ได้ (live sync เป็นของที่ทำให้เร็วขึ้น)
    await hub.start()
    await field_hub.start()
    await field_own_hub.start()

    activity = ActivityWriter(settings.DATABASE_URL, settings.OPS_ACTIVITY_CAPTURE_ENABLED)
    await activity.start()
    app.state.ops_activity = activity
    try:
        yield
    finally:
        await activity.stop()

    logger.info("🛑 Shutting down...")
    await hub.stop()
    await field_hub.stop()
    await field_own_hub.stop()
    await pirivoice_client.close()
    await app.state.db_pool.close()
    logger.info("✅ Database Pool Closed.")


app = FastAPI(
    title=settings.PROJECT_NAME,
    version=settings.PROJECT_VERSION,
    description="Pixel Stand API — ระบบแปรอักษรกีฬาสี",
    lifespan=lifespan,
    # ⛔ Anti-Dump: ปิด /docs /redoc /openapi.json ใน production (ไม่เปิดเผย schema ภายใน)
    docs_url=None if settings.is_prod else "/docs",
    redoc_url=None if settings.is_prod else "/redoc",
    openapi_url=None if settings.is_prod else "/openapi.json",
)

_STAND_NLE_BODY_LIMIT_RE = re.compile(
    r"^/api/v1/stand/layouts/\d+/(?:songs/\d+/(?:meta|restore)|patterns|live(?:/heartbeat)?)$"
)


class _BodyTooLarge(Exception):
    def __init__(self, is_stand: bool, max_bytes: int):
        self.is_stand = is_stand
        self.max_bytes = max_bytes


class BodySizeLimitMiddleware:
    """ASGI middleware นับขนาด request body จริง (รองรับ Transfer-Encoding: chunked → 413).

    - NLE-only Stand write paths จำกัดที่ STAND_NLE_MAX_BODY_BYTES (2 MiB)
    - Route อื่น (รวม shared PUT .../songs/{song} และ Pixel) จำกัดที่ MAX_REQUEST_BODY_MB (20 MiB)
    """

    def __init__(self, app):
        self.app = app

    @staticmethod
    def _limit_for(path: str) -> int:
        global_max = settings.MAX_REQUEST_BODY_MB * 1024 * 1024
        if _STAND_NLE_BODY_LIMIT_RE.match(path):
            return min(global_max, settings.STAND_NLE_MAX_BODY_BYTES)
        return global_max

    @staticmethod
    def _too_large_response(is_stand: bool, max_bytes: int) -> JSONResponse:
        if is_stand:
            return JSONResponse(
                status_code=413,
                content={
                    "detail": {
                        "code": "ERR-STAND-PAYLOAD-TOO-LARGE",
                        "message": f"ขนาด request เกินเพดาน ({max_bytes // (1024 * 1024)} MiB)",
                    }
                },
            )
        return JSONResponse(
            status_code=413,
            content={"detail": f"ขนาด request เกิน {settings.MAX_REQUEST_BODY_MB} MB"},
        )

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "")
        is_stand = path.startswith("/api/v1/stand")
        max_bytes = self._limit_for(path)

        # Fast-path header check
        for name, val in scope.get("headers") or ():
            if name == b"content-length":
                try:
                    if int(val.decode("ascii")) > max_bytes:
                        resp = self._too_large_response(is_stand, max_bytes)
                        await resp(scope, receive, send)
                        return
                except ValueError:
                    pass
                break

        if scope.get("method", "GET").upper() in ("GET", "HEAD", "OPTIONS"):
            await self.app(scope, receive, send)
            return

        # อ่านสตรีมจริง (รองรับ chunked encoding ที่ไม่มี Content-Length) สูงสุด max_bytes + 1
        # แล้วตอบ 413 ก่อนเข้า FastAPI (กัน FastAPI จับ exception จาก receive() เป็น 400)
        chunks: list[bytes] = []
        received = 0
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            if message["type"] != "http.request":
                continue
            chunk = message.get("body", b"")
            if chunk:
                received += len(chunk)
                if received > max_bytes:
                    resp = self._too_large_response(is_stand, max_bytes)
                    await resp(scope, receive, send)
                    return
                chunks.append(chunk)
            if not message.get("more_body", False):
                break

        full_body = b"".join(chunks)
        body_sent = False

        async def replay_receive():
            nonlocal body_sent
            if not body_sent:
                body_sent = True
                return {"type": "http.request", "body": full_body, "more_body": False}
            return await receive()

        await self.app(scope, replay_receive, send)


# 🌐 CORS — frontend ที่ deploy จริงอยู่คนละ subdomain จาก API (pixel.* → api.*)
# ⇒ ต้องอนุญาต origin จาก config ไม่ใช่ hardcode localhost (ไม่งั้นเบราว์เซอร์บล็อกทุกคำขอ)
_CORS_ORIGINS = [o.strip() for o in settings.CORS_ORIGINS.split(",") if o.strip()]
app.add_middleware(BodySizeLimitMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=_CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Trace-Id", "ETag", "X-Pixel-Ops-Render"],
)


def _client_ip(request: Request) -> str:
    """IP จริงของ client — ผ่าน trusted-proxy allowlist (กัน header spoofing)."""
    return client_ip(request)


@app.middleware("http")
async def audit_context_middleware(request: Request, call_next):
    """ตั้ง request context ให้ AuditLogger เก็บ ip/UA/endpoint/trace_id อัตโนมัติ."""
    trace_id = str(uuid.uuid4())
    set_audit_context(
        ip_address=_client_ip(request),
        user_agent=request.headers.get("user-agent"),
        trace_id=trace_id,
        endpoint=f"{request.method} {request.url.path}",
    )
    response_status = 500
    begin_activity()
    try:
        response = await call_next(request)
        response_status = response.status_code
    finally:
        capture_request(request, response_status)
        clear_activity()
        clear_audit_context()
    response.headers["X-Trace-Id"] = trace_id
    return response


app.include_router(auth_router.router, prefix="/api/v1")
app.include_router(ops_activity_router.router, prefix="/api/v1")
app.include_router(users_router.router, prefix="/api/v1")
app.include_router(events_router.router, prefix="/api/v1")
# 🎯 ตรวจความพร้อมนักเรียน (Phase 4) — แยกจาก LiveControl
app.include_router(presence_router.router, prefix="/api/v1")
app.include_router(attendance_router.router, prefix="/api/v1")
app.include_router(checkin_router.router, prefix="/api/v1")
app.include_router(stands_router.router, prefix="/api/v1")
app.include_router(palettes_router.router, prefix="/api/v1")
app.include_router(stunts_router.router, prefix="/api/v1")
app.include_router(rosters_router.router, prefix="/api/v1")
app.include_router(exports_router.router, prefix="/api/v1")
app.include_router(live_router.router, prefix="/api/v1")
app.include_router(field_router.router, prefix="/api/v1")
app.include_router(queue_router.router, prefix="/api/v1")
app.include_router(viewer_router.router, prefix="/api/v1")
app.include_router(pirivoice_users_router.router, prefix="/api/v1")
app.include_router(media_router.router, prefix="/api/v1")
app.include_router(audit_router.router, prefix="/api/v1")
app.include_router(ops_logs_router.router, prefix="/api/v1")
app.include_router(version_router.router, prefix="/api/v1")
# 📍 ตำแหน่ง/ฝ่าย — global CRUD + ผูกคนราย event + export
app.include_router(positions_router.router, prefix="/api/v1")
app.include_router(positions_router.event_router, prefix="/api/v1")
app.include_router(positions_router.student_router, prefix="/api/v1")
# 👕 ไซส์เสื้อ — ชุดไซส์/ไซส์ + ไซส์รายคนราย event + สรุป
app.include_router(shirt_sizes_router.router, prefix="/api/v1")
app.include_router(shirt_sizes_router.size_router, prefix="/api/v1")
app.include_router(shirt_sizes_router.event_router, prefix="/api/v1")
# 🏷️ ป้ายชื่อ PDF (A4 แนวนอน)
app.include_router(badges_router.router, prefix="/api/v1")
# 🎭 ระบบแสตนเชียร์ — module แยก namespace `/api/v1/stand` (ADR-009)
app.include_router(stand_router, prefix="/api/v1")


@app.get("/health", tags=["Health"])
async def health_check():
    try:
        async with app.state.db_pool.acquire() as conn:
            await conn.fetchval("SELECT 1")
        return {"status": "ok", "database": "connected"}
    except Exception:
        # 503 (ไม่ใช่ 200) เพื่อให้ healthcheck `curl -f` จับ DB-down ได้จริง
        return JSONResponse(status_code=503, content={"status": "error", "database": "disconnected"})


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
