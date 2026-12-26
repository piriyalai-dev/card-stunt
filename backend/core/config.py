import os
from typing import Literal

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def _read_secret(name: str) -> str | None:
    """อ่าน Docker secret (mount ที่ /run/secrets/<name>) — คืน None ถ้าไม่มี/ว่าง.

    ใช้กับค่า sensitive (API_KEY / SECRET_KEY / JWT_SECRET / DB password) ที่ควรอยู่เป็น
    swarm secret แทน env ⇒ ไม่โผล่ใน `docker service inspect` · บน host/ทดสอบไม่มีไฟล์นี้
    ⇒ fallback ไป env ตามเดิม (backward compatible)
    """
    path = f"/run/secrets/{name}"
    try:
        with open(path, encoding="utf-8") as f:
            value = f.read().strip()
        return value or None
    except OSError:
        return None


class Settings(BaseSettings):
    OPS_ACTIVITY_CAPTURE_ENABLED: bool = False
    OPS_LOGS_DELEGATION_SECRET: str = ""
    OPS_LOGS_ENVIRONMENT: Literal["production", "staging", "development"] | None = None
    OPS_LOGS_PIRIVOICE_VIEWERS: set[int] = set()
    OPS_LOGS_PIRIVOICE_LINKED_AUDIT_VIEWERS: bool = False

    PROJECT_NAME: str = "Pixel Stand API (ระบบแปรอักษรกีฬาสี)"
    PROJECT_VERSION: str = "1.27.3"
    # commit ที่ build image นี้ — ส่งมาจาก build arg (pull_all.sh / setup.sh)
    GIT_SHA: str = "unknown"

    DATABASE_URL: str
    DB_POOL_MAX_SIZE: int = 10
    # Field write bursts (ready / help issue) are micro-batched per process
    # (gathered for this many ms, up to this many requests) so a 297-seat
    # wave commits in a handful of set-based transactions instead of 297.
    FIELD_WRITE_BATCH_WINDOW_MS: float = 25.0
    FIELD_WRITE_BATCH_MAX: int = 300
    # secrets — ค่าเริ่มต้น "" แล้ว validator อ่าน /run/secrets/<name> ถ้า env ว่าง (ดู _secret_or_required)
    API_KEY: str = ""
    SECRET_KEY: str = ""
    SUPER_ADMIN_ID: int = 0

    # JWT
    JWT_SECRET: str = ""
    JWT_ALGORITHM: str = "HS256"
    # access token สั้น (ใช้ยิง API) · refresh token ยาว (เก็บใน httpOnly cookie) — ดู docs/4-developer-playbook
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_MINUTES: int = 10080  # 7 days

    # refresh cookie (httpOnly) — ชื่อ + ความปลอดภัย (เปิด Secure เมื่อมี HTTPS)
    REFRESH_COOKIE_NAME: str = "pixelstand_refresh"
    REFRESH_COOKIE_SECURE: bool = False

    # Rate limit login (กัน brute-force) — per IP + per username, fixed window
    LOGIN_RATE_LIMIT_MAX: int = 10
    LOGIN_RATE_LIMIT_WINDOW_SECONDS: int = 300

    # Rate limit ใส่รหัสล็อกอินนักเรียน (claim) — per IP, fixed window (กันเดารหัส)
    CLAIM_RATE_LIMIT_MAX: int = 30
    CLAIM_RATE_LIMIT_WINDOW_SECONDS: int = 300

    # Rate limit การทำงาน bulk (upload reference image / import roster / สร้าง export) — per user
    BULK_OP_RATE_LIMIT_MAX: int = 60
    BULK_OP_RATE_LIMIT_WINDOW_SECONDS: int = 3600

    # ขนาด request body สูงสุด (gateway กัน buffer ของใหญ่ก่อนถึง endpoint)
    MAX_REQUEST_BODY_MB: int = 20

    # 🎭 Stand Studio Redesign v2.1 rollout & runtime guards (ADR-018, ADR-019)
    # ค่าเริ่มต้น False เพื่อความปลอดภัยช่วง Expand (030 -> 031)
    STAND_STUDIO_V1_WRITES_ENABLED: bool = False
    # เปิดชั่วคราวระหว่าง Step 2 drain & release-ID reconciliation (reads ยังทำงานปกติ)
    STAND_WRITES_PAUSED: bool = False
    # เพดาน request body จริงสำหรับ NLE / Studio writes (2 MiB, TIMELINE-SPEC §7.2)
    STAND_NLE_MAX_BODY_BYTES: int = 2_097_152
    # เกณฑ์ stale ของผู้กำกับซ้อมสด (วินาที, ADR-017)
    STAND_LIVE_STALE_SECONDS: int = 120

    # CORS — origin ของ frontend ที่อนุญาตให้เรียก API (คั่นด้วย comma)
    # ค่าเริ่มต้นรวม dev server + โดเมนจริงของเครื่องนี้ (override ได้ผ่าน .env)
    CORS_ORIGINS: str = (
        "http://localhost:5173,http://127.0.0.1:5173,"
        "https://pixel.singto1597.xyz,http://pixel.singto1597.xyz"
    )

    # Redis — public cache + ETag (ว่าง = ปิด cache แล้วอ่านจาก DB ตรง ๆ)
    REDIS_URL: str = ""

    # live sync (SSE) — Redis Pub/Sub multiplexed hub (1 PSUBSCRIBE connection ต่อ replica)
    # channel = f"{REDIS_LIVE_CHANNEL_PREFIX}:{event_id}"
    REDIS_LIVE_CHANNEL_PREFIX: str = "pixelstand:live"
    # field control (staff/subject invalidations, ready summaries) — separate topic
    REDIS_FIELD_CHANNEL_PREFIX: str = "pixelstand:field"
    REDIS_FIELD_OWN_CHANNEL_PREFIX: str = "pixelstand:fieldown"
    FIELD_SUMMARY_FLUSH_SECONDS: float = 0.25
    # Help-case intake master switch — run.help_enabled must ALSO be true before any case opens.
    FIELD_HELP_MASTER_ENABLED: bool = False
    STREAM_HEARTBEAT_SECONDS: float = 20.0
    STREAM_MAX_SUBSCRIBERS: int = 2000

    # ── Presence / viewer readiness (Batch 1) ───────────────────────
    # ⚠️ ค่าเริ่มต้น False ทุกตัว — เปิดผ่าน env หลัง staging acceptance
    PRESENCE_ENABLED: bool = False
    LIVE_SYNC_ENABLED: bool = False
    LIVE_ACK_ENABLED: bool = False
    PRESENCE_PING_SECONDS: float = 20.0
    PRESENCE_PROBE_TIMEOUT_SECONDS: float = 8.0
    PRESENCE_SESSION_TTL_SECONDS: int = 600
    PRESENCE_IDENTITY_TTL_SECONDS: int = 43200
    PRESENCE_NONCE_TTL_SECONDS: int = 60
    PRESENCE_TOKEN_TTL_SECONDS: int = 7200
    PRESENCE_WARN_AFTER_SECONDS: int = 30
    PRESENCE_OFFLINE_AFTER_SECONDS: int = 55
    PRESENCE_RTT_WARN_MS: int = 800
    PRESENCE_JITTER_WARN_MS: int = 300
    PRESENCE_RTT_EWMA_ALPHA: float = 0.3
    PRESENCE_MAX_RTT_MS: int = 10000
    PRESENCE_ACK_MIN_INTERVAL_MS: int = 1000
    PRESENCE_SYNC_SECONDS: float = 20.0
    PRESENCE_LIVE_PRIORITY_SECONDS: float = 3.0
    PRESENCE_MAX_PROBE_DEFER_SECONDS: float = 5.0
    # ⚠️ ข้อยกเว้นที่เจ้าของอนุมัติ (2026-12-09): flag นี้ default True ตามแผน §12.1
    # เพื่อให้ event-wide congestion/budget ทำงานทันทีเมื่อ deploy; ปิดได้ด้วย env
    PRESENCE_EVENT_CONGESTION: bool = True
    PRESENCE_PROBE_BUDGET_PER_SECOND: float = 20.0
    PRESENCE_PROBE_BUDGET_BURST: float = 40.0
    PRESENCE_ACK_BUDGET_PER_SECOND: float = 200.0
    PRESENCE_ACK_BUDGET_BURST: float = 300.0
    PRESENCE_STATS_WINDOW_SECONDS: float = 30.0
    PRESENCE_MODE_TTL_SECONDS: int = 20
    PRESENCE_BUDGET_TTL_SECONDS: int = 60
    PRESENCE_PULSE_TTL_SECONDS: int = 10
    PRESENCE_DEGRADED_PING_SECONDS: float = 12.0
    PRESENCE_DEGRADED_ROUNDS: int = 3
    PRESENCE_HIDDEN_PING_SECONDS: float = 40.0
    PRESENCE_CONGESTED_PING_SECONDS: float = 30.0
    PRESENCE_DEGRADED_WARN_SECONDS: int = 25
    PRESENCE_DEGRADED_OFFLINE_SECONDS: int = 45
    PRESENCE_HIDDEN_WARN_SECONDS: int = 30
    PRESENCE_HIDDEN_OFFLINE_SECONDS: int = 120
    PRESENCE_CONGESTED_WARN_SECONDS: int = 45
    PRESENCE_CONGESTED_OFFLINE_SECONDS: int = 90
    PRESENCE_KEY_PREFIX: str = "pixelstand:presence"
    LIVE_STATE_CACHE_TTL_SECONDS: float = 30.0
    LIVE_STATE_SYNC_TTL_SECONDS: float = 5.0

    # Public cache TTL (วินาที) — ETag ใช้ประกอบกับ `events.version`
    CACHE_META_TTL_SECONDS: int = 300
    CACHE_SEAT_TTL_SECONDS: int = 60

    # Media — reference image + thumbnail
    # served ผ่าน signed URL (HMAC) เพื่อให้ `<img src>` ใช้ได้โดยไม่ต้องแนบ Bearer token
    MEDIA_STORAGE_DIR: str = "/data/media"
    MEDIA_MAX_UPLOAD_MB: int = 10
    MEDIA_MAX_DIMENSION: int = 10000
    MEDIA_THUMB_DIMENSION: int = 480
    MEDIA_SIGNED_TTL_SECONDS: int = 300
    # cheering: ไฟล์เสียงเพลง/กลอง (อัปโหลดเข้า section)
    AUDIO_MAX_UPLOAD_MB: int = 30

    # Export — ไฟล์ PDF/CSV/ZIP ที่ ARQ worker สร้าง (relative path เก็บใน export_jobs.file_path)
    EXPORT_STORAGE_DIR: str = "/data/exports"
    EXPORT_MAX_AGE_DAYS: int = 7
    EXPORT_MAX_SEATS_PDF: int = 5000

    # Export ใบโค้ด/แผ่นรวมภาพ (sheet) — HTML → PDF ผ่าน Gotenberg (headless Chromium)
    # default เป็น localhost เพื่อให้เทสต์ import ได้ · deploy ต้อง set env ตาม compose
    GOTENBERG_URL: str = "http://localhost:3000"
    # origin สาธารณะของ frontend viewer ใช้สร้าง QR (https://...) — ว่าง = fallback เป็น relative path
    PUBLIC_WEB_ORIGIN: str = ""

    # Stunt revisions — เก็บ full snapshot ต่อครั้ง กันไม่ให้โตเกิน (design §11)
    REVISION_RETENTION: int = 20

    # Stand / grid limits (design §11: MAX_TOTAL_CELLS)
    MAX_TOTAL_CELLS: int = 200000

    # Roster import limits
    ROSTER_MAX_ROWS: int = 5000
    ROSTER_FILE_SIZE_LIMIT_MB: int = 5

    # ============================================================
    # 🔗 SSO (Single Sign-On จาก PIRIvoice) + production gating
    # ============================================================
    # ค่า environment — 'development' | 'production' (ปิด /docs, cookie secure ฯลฯ)
    ENV: str = "development"

    # SSO: Pixel (RP) รับ identity จาก PIRIvoice (IdP) ผ่าน exchange endpoint
    # ⚠️ SSO_INTERNAL_SECRET ว่าง = ปิด SSO (exchange endpoint ตอบ 404)
    SSO_INTERNAL_SECRET: str = ""
    # ปลายทางแลก ticket ของ PIRIvoice:
    #   ระยะ 1 (Cross-VPS) = https://api.pirivoice.com/api/internal/sso/exchange
    #   ระยะ 2 (รวมเครื่อง) = http://<stack>_backend:8000/api/internal/sso/exchange
    PIRIVOICE_SSO_EXCHANGE_URL: str = ""
    # base URL ของ PIRIvoice internal API (ใช้รวม 3 endpoints: exchange/search/get_user)
    #   Cross-VPS = https://api.pirivoice.com · Same-VPS = http://prsc_portal_app_backend:8000
    #   ว่าง ⇒ derive จาก PIRIVOICE_SSO_EXCHANGE_URL (fallback) หรือปิด SSO
    PIRIVOICE_INTERNAL_BASE_URL: str = ""
    # origin ของเว็บ PIRIvoice — ใช้ redirect top-level bounce + target postMessage
    PIRIVOICE_WEB_ORIGIN: str = "https://www.pirivoice.com"
    # frame-ancestors ที่อนุญาต (nginx CSP) — คั่นด้วย space
    ALLOWED_FRAME_ANCESTORS: str = "'self' https://www.pirivoice.com https://prsc-test.pirivoice.com"

    # 🌐 trusted proxy — header CF-Connecting-IP / X-Forwarded-For เชื่อถือได้เฉพาะเมื่อ
    #    request.client.host อยู่ใน CIDR เหล่านี้ (คั่นด้วย comma) — กัน IP spoofing rate-limit
    TRUSTED_PROXY_CIDRS: str = ""

    @property
    def is_prod(self) -> bool:
        return self.ENV.lower() in ("production", "prod")

    @field_validator("SUPER_ADMIN_ID", mode="before")
    @classmethod
    def _blank_super_admin_is_zero(cls, value):
        """`.env` ที่ตั้ง `SUPER_ADMIN_ID=` (เว้นว่าง) ต้องไม่ทำให้ container crash.

        ⚠️ pydantic-settings ใช้ค่าว่างจาก env ทับ default แล้วพยายามแปลงเป็น int
        ⇒ `ValidationError` ตอน import settings (เกิดจริงตอน deploy แรก)
        """
        if value is None or (isinstance(value, str) and value.strip() == ""):
            return 0
        return value

    @field_validator("API_KEY", "SECRET_KEY", "JWT_SECRET", mode="after")
    @classmethod
    def _secret_or_required(cls, value, info):
        """ค่า sensitive — อ่านจาก swarm secret ก่อน ถ้า env ว่าง แล้วค่อยบังคับ.

        Docker secret mount ที่ `/run/secrets/pixelstand_<field_name.lower()>` (เช่น
        `API_KEY` → `/run/secrets/pixelstand_api_key`) · ถ้าไม่มีทั้ง env และ secret → error
        ตอน boot (เหมือน field required เดิม)
        """
        if value:
            return value
        secret = _read_secret(f"pixelstand_{info.field_name.lower()}")
        if secret:
            return secret
        raise ValueError(f"{info.field_name} ไม่ถูกตั้ง — ใส่ใน .env หรือ Docker secret")

    @field_validator("SSO_INTERNAL_SECRET", mode="after")
    @classmethod
    def _sso_secret_or_off(cls, value):
        """SSO_INTERNAL_SECRET อ่านจาก env ก่อน แล้ว fallback Docker secret · ว่าง = ปิด SSO."""
        if value:
            return value
        return _read_secret("pixelstand_sso_internal_secret") or ""

    @field_validator("DATABASE_URL", mode="after")
    @classmethod
    def _inject_db_password(cls, value):
        """DATABASE_URL ที่ไม่มี password (`user@host/db`) → ต่อ password จาก secret/env.

        compose ตั้ง URL โดยไม่ฝัง password ⇒ backend ประกอบ password เองจาก
        `pixelstand_postgres_password` (secret) หรือ `POSTGRES_PASSWORD` (env)
        """
        if not value:
            return value
        password = _read_secret("pixelstand_postgres_password") or os.environ.get("POSTGRES_PASSWORD", "")
        if password and "://" in value:
            scheme, rest = value.split("://", 1)
            userinfo, sep, hostport = rest.partition("@")
            if sep and ":" not in userinfo:
                return f"{scheme}://{userinfo}:{password}@{hostport}"
        return value

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
