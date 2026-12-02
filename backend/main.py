import logging
import uuid
from contextlib import asynccontextmanager

import asyncpg
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from core.config import settings
from core.init_db import init_db
from core.request_context import set_audit_context, clear_audit_context
from core.live_stream import hub
from core.client_ip import client_ip
from services.pirivoice_client import client as pirivoice_client

from routers import (
    auth_router, users_router, events_router, stands_router, palettes_router,
    stunts_router, rosters_router, exports_router, live_router,
    audit_router, version_router, media_router, queue_router, viewer_router,
    pirivoice_users_router, sections_router, props_router, actions_router,
    timeline_router,
)
from routers.stand import stand_router

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")
logger = logging.getLogger("API_MAIN")


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("🚀 Starting Pixel Stand API...")
    app.state.db_pool = await asyncpg.create_pool(settings.DATABASE_URL, min_size=1, max_size=10)
    await init_db(app.state.db_pool)

    # 🔗 shared httpx client สำหรับเรียก PIRIvoice internal API (reuse TCP/TLS pool)
    await pirivoice_client.open()

    # 📡 เปิด live sync hub (Redis Pub/Sub) — `start()` ไม่ raise ถ้าต่อไม่ได้ (live sync เป็นของที่ทำให้เร็วขึ้น)
    await hub.start()

    yield

    logger.info("🛑 Shutting down...")
    await hub.stop()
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

# 🌐 CORS — frontend ที่ deploy จริงอยู่คนละ subdomain จาก API (pixel.* → api.*)
# ⇒ ต้องอนุญาต origin จาก config ไม่ใช่ hardcode localhost (ไม่งั้นเบราว์เซอร์บล็อกทุกคำขอ)
_CORS_ORIGINS = [o.strip() for o in settings.CORS_ORIGINS.split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Trace-Id"],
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
    try:
        response = await call_next(request)
    finally:
        clear_audit_context()
    response.headers["X-Trace-Id"] = trace_id
    return response


@app.middleware("http")
async def body_size_limit_middleware(request: Request, call_next):
    """กัน request ที่มี body ใหญ่เกินไปก่อน endpoint จะ buffer เข้า memory (413)."""
    content_length = request.headers.get("content-length")
    if content_length:
        try:
            if int(content_length) > settings.MAX_REQUEST_BODY_MB * 1024 * 1024:
                return JSONResponse(
                    status_code=413,
                    content={"detail": f"ขนาด request เกิน {settings.MAX_REQUEST_BODY_MB} MB"},
                )
        except ValueError:
            pass
    return await call_next(request)


app.include_router(auth_router.router, prefix="/api/v1")
app.include_router(users_router.router, prefix="/api/v1")
app.include_router(events_router.router, prefix="/api/v1")
app.include_router(stands_router.router, prefix="/api/v1")
app.include_router(palettes_router.router, prefix="/api/v1")
app.include_router(stunts_router.router, prefix="/api/v1")
app.include_router(rosters_router.router, prefix="/api/v1")
app.include_router(exports_router.router, prefix="/api/v1")
app.include_router(live_router.router, prefix="/api/v1")
app.include_router(queue_router.router, prefix="/api/v1")
app.include_router(viewer_router.router, prefix="/api/v1")
app.include_router(pirivoice_users_router.router, prefix="/api/v1")
app.include_router(media_router.router, prefix="/api/v1")
app.include_router(audit_router.router, prefix="/api/v1")
app.include_router(version_router.router, prefix="/api/v1")
app.include_router(sections_router.router, prefix="/api/v1")
app.include_router(props_router.router, prefix="/api/v1")
app.include_router(actions_router.router, prefix="/api/v1")
app.include_router(timeline_router.router, prefix="/api/v1")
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
