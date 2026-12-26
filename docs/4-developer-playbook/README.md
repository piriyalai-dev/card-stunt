# Developer Playbook — Pixel Stand

> ดู [กฎของ repo และ Skills ตามงาน](../../CLAUDE.md) สำหรับขั้นตอนการทำงาน · ดูคู่มือติดตั้ง รัน dev และเทสต์ที่ [Setup & Development](setup-and-development.md)

## Architecture

```
frontend (Vue 3 + Vite)
  /admin/*  ──axios(JWT)──┐
  /e/:slug  ──fetch(public)┤
                          ▼
                 backend (FastAPI)
                 routers → services → asyncpg
                          │
        ┌─────────────────┼──────────────────┐
        ▼                 ▼                  ▼
    PostgreSQL         Redis            /data/media
    (+ LISTEN/NOTIFY)  (cache + ARQ)    /data/exports
                          ▲
                          │
                    worker (ARQ)
                    workers/export_worker.py
```

- Swarm แยก staging และ production ด้วย `ENV_NAME` ในชื่อ stack, image, volume และ network. ดู [Swarm และ worker](../../.agents/skills/swarm-operations/SKILL.md).
- backend ไม่มี ORM · SQL อยู่ใน `services/` เท่านั้น · router map exception → HTTP
- public endpoints มี Redis cache + ETag (`core/cache.py`) — mutation bump `events.version`
- Presence / live sync / cue ACK / student readiness: [`readiness-and-presence.md`](readiness-and-presence.md)

## Phase 5 ที่เพิ่มเข้ามา

### 1. Media signed URL (`core/media.py`, `routers/media_router.py`)
- `<img src>` แนบ Bearer ไม่ได้ ⇒ ใช้โทเคน HMAC สั้น (`SECRET_KEY`, path + exp)
- `GET /api/v1/stunts/{id}/media-urls` คืน URL ของ reference/thumbnail
- client ต้องตั้ง `img.crossOrigin = 'anonymous'` **ก่อน** `src` ถ้าจะวาดลง canvas

### 2. ARQ export worker (`workers/export_worker.py`, `services/export_builders.py`, `services/export_sheet.py`)
- `POST /events/{id}/exports` → insert `export_jobs` → enqueue `generate_export`
- worker `max_jobs=1` → builder (pure functions) → เขียนไฟล์ → อัปเดต status
- **ใบโค้ดรายคน/แผ่นรวมภาพใช้ HTML → Gotenberg (Chromium)** เพื่อ text shaping ไทย
  · PDF ใหญ่เก็บไฟล์ย่อยชั่วคราวและรวมด้วย qpdf ใน worker · CSV/ZIP ใช้ pure builders ใน `export_builders.py`
  · ฟอนต์อยู่ที่ `backend/assets/fonts/`
- ไฟล์: `EXPORT_STORAGE_DIR/exports/<job_id>/export.<ext>` · `file_path` เก็บ relative
- ถ้า Redis ล่ม job ค้าง `queued` → `POST /exports/{id}/retry` เพื่อ requeue

### 3. Student viewer (`frontend/src/views/viewer/`, `components/viewer/`)
- `StudentViewer` = picker → list → focus · ข้อมูล cache ใน `localStorage` (`services/publicCache.ts`)
- การใช้งานออฟไลน์ของ viewer มาจาก client cache. `public/sw.js` ใช้ปลด service worker รุ่นเก่า.
- SSE live: `subscribeLive()` — เป็น of enhancement; UI ต้องทำงานได้เมื่อหลุด
- wake lock: `lib/wakeLock.ts` (ขอใหม่บน `visibilitychange`)

### 4. Staff tools
- `ExportCenter.vue` — roster import + export jobs + poll
- `LiveControl.vue` — next/prev/goto (`GET /events/{id}/live` ต้อง `CONTROL_LIVE`)

## Authentication sessions

- `/api/v1/auth/sso/exchange` แลก PIRIvoice ticket เป็น access token และ refresh cookie. ค่าเริ่มต้นของ access token คือ 15 นาที เก็บไว้ในหน่วยความจำของ frontend. Refresh token ค่าเริ่มต้น 7 วัน อยู่ใน HttpOnly cookie แบบ SameSite=Lax ที่ใช้กับ `/api/v1/auth`.
- Access และ refresh token มี claim `ver` ที่ต้องตรงกับ `users.token_version` และใช้ได้เมื่อบัญชียัง active. การเพิ่ม `token_version` ทำให้ token ทั้งสองแบบที่ออกก่อนหน้าใช้ไม่ได้ เช่น เมื่อ SSO เปิดใช้งานบัญชีที่เคยถูก soft delete กลับมา.
- `/api/v1/auth/logout` ล้าง refresh cookie. Access token เดิมหมดอายุตามกำหนด เว้นแต่ถูกเพิกถอนด้วยกลไกข้างต้น.

## Commands

```bash
# backend tests (Postgres/Redis ของ test harness)
docker compose -f docker-compose.test.yml up -d test_db test_redis
docker compose -f docker-compose.test.yml run --rm test_runner

# frontend gates (ต้องผ่านครบ)
cd frontend && npm run type-check && npm run lint && npm run test:unit && npm run build

# E2E (mock API — ไม่ต้องมี backend)
cd frontend && npm run test:e2e
```

## Testing conventions

- backend: `pytest` + `pytest-asyncio` · fixtures ใน `tests/conftest.py` (DB สุ่มชื่อ, TRUNCATE ก่อนทุก test)
- viewer helpers เป็น pure functions ใน `lib/seatView.ts` — เทสต์ใน `src/__tests__/seatView.spec.ts`
- export builders ทดสอบผ่าน worker lifecycle จริง (`tests/test_exports_worker.py`) ไม่ mock DB

## Deploy notes (Swarm)

`docker-compose.app.yml` มี 3 service: `backend`, `worker`, `frontend`
- Backend และ worker ใช้ image `pixelstand-${ENV_NAME}-backend` ร่วมกัน โดย worker override command.
- รักษา media และ export volumes ของ `ENV_NAME` ที่กำลัง deploy.
- หลัง redeploy ตรวจ worker tasks ของ `${ENV_NAME}_app_worker` และดูว่าประมวลผล export ได้จริง.
- ⚠️ งานที่เหลือก่อน "deploy swarm จริง" (HTTPS / Docker secrets / resource limits)
  ดู [`production-hardening.md`](production-hardening.md)
