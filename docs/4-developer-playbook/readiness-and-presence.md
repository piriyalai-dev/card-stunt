# Presence, live sync และ Student Readiness

> แหล่งอ้างอิงหลักของ protocol/operation ฝั่ง presence — ไฟล์อื่นให้ลิงก์มาที่นี่
> โค้ด: `backend/core/presence.py`, `backend/routers/viewer_router.py`,
> `backend/services/presence_service.py`, `frontend/src/views/viewer/StudentViewer.vue`

## ภาพรวม

นักเรียนแต่ละแท็บเปิด SSE `GET /api/v1/viewer/events/{slug}/live` (authenticated)
backend ส่ง `snapshot`/`live` ตามด้วย comment frames:

| Frame | ความหมาย |
|---|---|
| `: hello {sid,ptoken,interval_ms,probe_interval_ms,warn_after_ms,offline_after_ms,ack_*} ` | เปิด session สำเร็จ |
| `: probe {sid,n,issued_ms,expires_ms,ptoken,live,...}` | server-issued nonce; client ตอบ `POST .../presence/pong` |
| `: sync {live}` | reconcile missed live state (flag `LIVE_SYNC_ENABLED`) |
| `: keepalive` | กัน idle timeout |

- **verified SSE** = pong ที่ server ออก nonce และ RTT ใช้ `issued_ms` ของ server เท่านั้น
- HTTP reachable (`last_http_ms`) เป็นหลักฐานเสริม **ไม่ทำให้เขียว**
- ACK แยก `received_seq` (เคยได้รับ) / `applied_seq` (เคยแสดง) / `live_displayed` (ตอนนี้แสดงฉากสด)
- 1 identity = `pv:<pirivoice_user_id>` หรือ `sc:<student_code>`; 1 session = 1 แท็บ
- network/readiness/cue delivery ใช้ **primary session** เดียว (ไม่ mix RTT ของแท็บ A กับ ACK ของแท็บ B)

## Redis keys (`PRESENCE_KEY_PREFIX`, default `pixelstand:presence`)

| Key | ใช้ |
|---|---|
| `sess:<sid>` | session + probe/ACK counters (TTL 10 นาที) |
| `id:<event>:<identity>` | ever_connected/state/hysteresis (TTL 12 ชม.) |
| `act:<event>` | HTTP evidence |
| `stats:<event>` | window 30 วิ: probes/pongs/late/timeouts/degraded (TTL 60 วิ) |
| `mode:<event>` | `congested` เท่านั้น (TTL 20 วิ; ไม่มี key = normal) |
| `budget:<event>` | probe token bucket (TTL 60 วิ) |
| `ackbudget:<event>` | event ACK token bucket (TTL 60 วิ) |
| `pulse:<event>` | on-demand pulse (TTL 10 วิ) |

Redis ล่ม: pong/ACK คืน 503, readiness แสดงเทา (`presence_available=false`) — ไม่รายงานว่า recorded
in-memory fallback ใช้เฉพาะ `ENV=test` หรือไม่มี `REDIS_URL`

## Congestion / intervals / budgets

- congested เมื่อ timeout rate >25% **หรือ** degraded fraction >30% ใน window 30 วิ
- intervals: normal 20 วิ · isolated degraded 12 วิ (≤3 ครั้งแล้ว 20) · hidden 40 วิ · event congested 30 วิ (ห้ามเร่ง)
- jammer ±20% ทุก probe; live priority 3 วิ, probe defer สูงสุด 5 วิ (ไม่ starve)
- probe budget 20/s burst 40 ต่อ event; หมด → ส่ง `: sync`/keepalive แทน (ไม่กิน token จาก pending/fresh)
- ACK budget 200/s burst 300 ต่อ event; หมด → `429 + Retry-After: 1` client เก็บ pending แล้ว retry
- final ACK: client ส่งอีกครั้งหลังฉากนิ่ง 500 ms (เฉพาะ `applied=true`) เพื่อยืนยันตอนนี้แสดงจริง

Threshold ผูกกับ interval ปัจจุบัน (warn/offline/next_state) — normal offline = max(55, 3×20+8) = **68 วิ**
(เปลี่ยนจาก 55 ใน Phase 5)

## On-demand pulse

`POST /api/v1/events/{event_id}/presence/pulse` (RBAC `CONTROL_LIVE` หรือ `VIEW_ROSTERS`)
ตั้ง `pulse:<event>` TTL 10 วิ; generator ส่ง probe รอบถัดไปพร้อม jitter แต่ **ไม่ bypass budget**
ปุ่ม "ตรวจซ้ำ" ในหน้า readiness เรียก endpoint นี้แล้ว poll ใหม่

## Feature flags

| Flag | default | ผล |
|---|---|---|
| `PRESENCE_ENABLED` | false | probe/pong/readiness/pulse |
| `LIVE_SYNC_ENABLED` | false | `: sync` reconcile |
| `LIVE_ACK_ENABLED` | false | cue ACK |
| `PRESENCE_EVENT_CONGESTION` | **true** | stats/mode/probe+ACK budget (ข้อยกเว้นที่อนุมัติ; ปิดได้ด้วย env) |

- backend deploy ก่อน frontend; flags ใน staging `.env` เปิดสามตัวแรก
- rollback: ปิด flags (endpoints ยัง harmless) — **อย่า drop `live_seq`** (additive)

## Verification

```bash
# backend (memory + Redis parity)
docker compose -f docker-compose.test.yml up -d test_db test_redis
docker compose -f docker-compose.test.yml run --rm test_runner \
  pytest /app/tests/test_presence.py /app/tests/test_presence_phase5.py \
         /app/tests/test_presence_redis.py /app/tests/test_readiness.py -q

# frontend
cd frontend && npm run type-check && npm run lint && npm run test:unit && npm run build

# load test (staging; ต้องมี viewer tokens + admin token)
python ops/loadtest/load_presence.py --help
```

Load harness วัด advance→applied / pong / ACK / readiness p50-p95-p99 และ delivery success;
รายละเอียดและเป้าหมายอยู่ใน `ops/loadtest/README.md` และแผน §9.3

## Staging acceptance (2026-12-09, build 5f36f99)

- `piriyalai-prod:~/pixel/test` = `feat/viewer-readiness @ 5f36f99`
- services: backend 2/2, frontend 2/2, worker 1/1
- `/health` = `{"status":"ok","database":"connected"}`; frontend 200
- `GET /events/1/readiness` = 200 (admin) / 401 (no auth)
- `POST /events/1/presence/pulse` = 204 (admin) / 401 (no auth)
- SSE idle 130 วิ ผ่าน Traefik: 6 keepalives, connection ไม่หลุด
- Traefik args: ไม่ตั้ง `respondingTimeouts` → `readTimeout` default 0; ไม่มี buffering middleware

## Load test results (staging, 2026-12-09, build 5f36f99)

รันบน `piriyalai-prod` ผ่าน local Traefik (`http://127.0.0.1` + Host header) เพื่อตัด tunnel
ออกจากตัวเลข; 300 clients ใช้ 5 access tokens (identity แชร์กัน — ดูข้อจำกัดด้านล่าง)

| Scenario | advance→applied p50/p95/p99 | delivery | ACK p50/p95/p99 | pong p50/p95/p99 |
|---|---|---|---|---|
| normal (56 advances / 120 วิ) | **167 / 418 / 819 ms** | **100%** | 537 / 983 / 1525 ms | 16 / 260 / 446 ms |
| congested (`--no-pong`, 90 วิ) | **200 / 435 / 703 ms** | **100%** | 589 / 1016 / 1382 ms | — |

- readiness idle (20 requests): p50 **88 ms**, p95 **163 ms** → ผ่านเป้า idle
- readiness ระหว่าง load: p50 ~266 ms, p95 ~1.35 s — CPU/queue contention
- backend ระหว่าง normal load: CPU ~24–53% ของ 1 core ต่อ replica · RAM ~92 MB
  (เป้า RAM <150 MB ผ่าน; CPU เกินเป้า <20% ในช่วง ACK burst พร้อมกัน)
- ACK ไม่โดน 429 (อัตรา ~145/s ต่ำกว่า budget 200/s)
- `presence_mode` = `congested` ยืนยันได้จาก readiness ใน congested run

ข้อจำกัด: latency ของ ACK/pong/readiness เป็น **client-observed RTT** (รวม client event-loop
ของ harness ที่รัน 300 tasks ใน process เดียว) จึงเป็น upper bound; ตัวเลข server ล้วนต่ำกว่านี้
และยังไม่ได้ทดสอบ 297 identity แยก (ใช้ 5 tokens) — session-level Redis ยังทดสอบครบ 300 sessions

### Performance tuning: จำนวน backend replicas (300 clients, normal run)

| BACKEND_REPLICAS | ACK p50/p95/p99 | readiness p50/p95/p99 | pong p50/p95 | CPU active p50 |
|---|---|---|---|---|
| 2 | 537 / 983 / 1525 ms | 266 / 1355 / 1513 ms | 16 / 260 ms | ~25–53% |
| **4 (ใช้จริงบน staging)** | **250 / 528 / 755 ms** | **105 / 440 / 451 ms** | **14 / 108 ms** | **~25%** |
| 6 | 206 / 492 / 840 ms | 154 / 649 / 769 ms | 13 / 102 ms | ~22% |

สรุป: **4 replicas** เป็นจุดสมดุลบน host 6 cores — ACK p99/readiness ดีกว่า 6 replicas
และยังเหลือ CPU ให้ Traefik/Redis; ตั้งใน staging `.env` (`BACKEND_REPLICAS=4`)
เป้า CPU <20%/replica ยังไม่ผ่านช่วง ACK burst (แต่ total ~1 core) และ ACK latency
ยังเป็น client-observed upper bound

## Production rollout (prepared 2026-12-09 — ยังไม่รัน)

สถานะ production ก่อน deploy (ตรวจแล้ว):
- `piriyalai-prod:~/pixel/prod` = `main @ 1fa8cd9`, backend 2/2, frontend 2/2, worker 1/1
- DB production ~15 MB · `schema_migrations` ล่าสุด **031** (ยังไม่มี 032)
- `.env` production **ไม่มี** `PRESENCE_ENABLED/LIVE_SYNC_ENABLED/LIVE_ACK_ENABLED`
  ⇒ ค่า default = false (ปิด presence); `PRESENCE_EVENT_CONGESTION` default true แต่ไม่มีผลเมื่อ presence ปิด
- image สำหรับ rollback: `1fa8cd9` (backend/frontend) มีอยู่บน host

### 1. รวม branch (ต้องได้รับการอนุมัติก่อน push main)

`main` มี 5 commit ที่ branch ยังไม่มี (positions/export) — dry-run merge แล้ว **ไม่มี conflict**
(`git merge-tree --write-tree origin/main feat/viewer-readiness` สำเร็จ)

```bash
git checkout main && git pull --ff-only
git merge --no-ff feat/viewer-readiness
# รัน full tests + frontend gates on merged tree
git push origin main
```

### 2. Backup ก่อน deploy

```bash
cd ~/pixel/prod
cp .env .env.bak.$(date +%Y%m%d-%H%M%S)
DB=$(docker ps --filter "name=pixelstand_production_infra_db" --format '{{.ID}}' | head -1)
set -a; . ./.env; set +a
docker exec "$DB" pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" | gzip \
  > /tmp/pixel_prod_before_presence_$(date +%Y%m%d-%H%M%S).sql.gz
docker image ls pixelstand-pixelstand_production-backend --format '{{.Tag}}' | head -3
```

### 3. Deploy (backend + frontend พร้อมกัน, start-first)

```bash
cd ~/pixel/prod
git fetch origin && git reset --hard origin/main
./pull_all.sh
```

Migration `032_events_live_seq` จะรันเองตอน backend startup (advisory lock, additive:
`ADD COLUMN IF NOT EXISTS live_seq`, trigger สำหรับ events live fields + live_queue)
— replica เก่า/ใหม่ coexist ได้

### 4. Verify หลัง deploy (flags ยังปิด)

```bash
set -a; . ./.env; set +a
docker stack services "${ENV_NAME}_app" --format '{{.Name}} {{.Replicas}} {{.Image}}'
curl -sS "https://${API_DOMAIN}/health"
DB=$(docker ps --filter "name=${ENV_NAME}_infra_db" --format '{{.ID}}' | head -1)
docker exec "$DB" psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" \
  -c "SELECT version FROM schema_migrations ORDER BY version DESC LIMIT 2;"   # ต้องมี 032
docker exec "$DB" psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" \
  -c "SELECT column_name FROM information_schema.columns WHERE table_name='events' AND column_name='live_seq';"
curl -s -o /dev/null -w '%{http_code}\n' https://pixel.pirivoice.com/
```

- presence ปิด: `POST /api/v1/events/{id}/presence/pulse` = **404**
- readiness ยังคืน 200 + ผัง static (ไม่ error) เมื่อ auth ผ่าน; ไม่ auth = 401
- viewer/live เดิมต้องทำงานเหมือนก่อน deploy

### 5. เปิด flags (แยกขั้น หลังเจ้าของอนุมัติ)

เพิ่มใน `~/pixel/prod/.env` แล้ว redeploy:

```
PRESENCE_ENABLED=true
LIVE_SYNC_ENABLED=true
LIVE_ACK_ENABLED=true
# event congestion เปิดด้วย default true ของโค้ด; ใส่ true ชัดเจนได้
# BACKEND_REPLICAS=4  # แนะนำสำหรับวันงาน (staging tuning); ปกติ 2
```

หลังเปิด: ทดสอบด้วยบัญชีนักเรียนจริง 1–2 คน → readiness เขียว, cue ACK, pulse "ตรวจซ้ำ"

### 6. Rollback

1. presence มีปัญหา → ปิด flags แล้ว redeploy (endpoints ยัง harmless)
2. ปัญหาอื่น → `./rollback.sh --list` แล้ว `./rollback.sh 1fa8cd9 --dry-run`
   ก่อน `./rollback.sh 1fa8cd9 --yes`
3. **ไม่ drop `live_seq`/trigger** — additive และปลอดภัยกับ image เก่า

## Operational checks

- `/health` = `{"status":"ok","database":"connected"}`
- `GET /api/v1/events/{id}/readiness` = 401 เมื่อไม่ auth (route มีจริง)
- SSE idle: Traefik ปัจจุบันไม่ตั้ง `respondingTimeouts` (readTimeout default 0) และ keepalive 20 วิ
- อย่าแตะ `LiveControl.vue` จากงาน presence; readiness เป็นหน้าแยก
