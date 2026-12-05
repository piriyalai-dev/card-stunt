# Phase 1 Implementation Plan — Backend, Migration `031`, Authoritative Compiler, Rollout/Security Gates & Early Frontend Cache Patch

> **สถานะ:** ✅ Implementation & Local/Test Verification Complete (ปิดผล Independent Review ทั้ง 6 ข้อแล้ว · รอ Final Approval / Git Checkpoint & Live Swarm Deployment Verification ตาม §6 ก่อนเปิด Phase 2)
> **ฐานโค้ดอ้างอิง:** Branch `feat/stand-rehearsal` @ `357f67a` (code baseline `8935cae`)
> **ขอบเขต:** วางแผนลงมือทำ **Phase 1** ครบทั้งฝั่ง Backend (Migration `031`, Expand/Activate Rollout Gate, Authoritative Python Compiler + Golden Fixtures, Shared Write Guard/Lock Order, Backward-Compatible Typed APIs, Release-Pinned Live Sync, Hardened Student Review) และ **Phase 1 Rollout Prerequisite ฝั่ง Frontend** (Cache Security Patch ใน `stores/auth.ts` และ `SeatReview.vue`)
> **กฎ Anti-Bloat:** เอกสารนี้อ้างอิงนิยามจากไฟล์ canonical (`TIMELINE-SPEC.md`, `DATA-MODEL.md`, `API-SPEC.md`, `ARCHITECTURE.md`, `DECISIONS.md`) โดยไม่คัดลอกสเปกซ้ำ

---

## 1. Goal & Entry Criteria

### 1.1 เป้าหมายของ Phase 1
ส่งมอบฐานข้อมูล, คอมไพเลอร์ Python เชิงกำหนดแน่นอน, สัญญา API ที่เข้ากันได้ย้อนหลังกับ `030`, ระบบความปลอดภัยของ Authorization/Locking/Ingress/Release-Pinned Live และแพตช์ความปลอดภัยของแคชฝั่งนักเรียน (`SeatReview.vue` + `stores/auth.ts`) พร้อมชุดทดสอบบน PostgreSQL จริงและเบราว์เซอร์จริง เพื่อให้พร้อมสำหรับ rollout `030 → 031` อย่างปลอดภัยและพร้อมส่งไม้ต่อให้ **Phase 2** (TypeScript compiler parity, ESLint expansion และ Clean Management UI)

### 1.2 Entry Criteria (ยืนยันผ่านแล้ว)
- [x] **Phase 0 Specification Closure** ผ่าน Independent Review, Targeted Re-review และ Architecture Remediation (`APPROVE PHASE 1 IMPLEMENTATION PLANNING`) ตาม [ADR-019](../DECISIONS.md#adr-019--phase-1-readiness-and-remaining-stand-v21-contracts) และ [architecture-review-resolution.md](architecture-review-resolution.md) §3
- [x] ไม่มี product decision หรือ architecture blocker คงค้างในระดับสเปกสำหรับ Phase 1
- [x] **ก่อนเริ่มเขียนโค้ดจริงใน Subphase 1A:** รันชุดทดสอบ baseline เดิม (`test_stand_*.py` และ frontend `type-check/lint/test:unit/build`) ให้เขียว 100% บนเครื่องพัฒนา

---

## 2. Codebase Verification (CLAUDE.md Rule 4 Check)

ผลการตรวจโค้ดจริงบน `feat/stand-rehearsal` (`357f67a`, code commit `8935cae`):

| ส่วนระบบ | ไฟล์จริงใน repo | ข้อเท็จจริงที่ยืนยันแล้วซึ่งมีผลต่อการออกแบบ Phase 1 |
|---|---|---|
| Migration runner | `backend/core/migrations.py` | รันทุก `NNN_*.py` ภายใต้ `conn.transaction()` เดียว + `pg_advisory_xact_lock(hashtext('pixelstand_schema_migrations'))` และข้าม version ที่บันทึกใน `schema_migrations` แล้ว → **ห้ามใช้ `CREATE INDEX CONCURRENTLY`** และ **ห้ามฝัง release-ID repair ใน `031` เพียงอย่างเดียว** (ต้องมีงาน repair ที่รันซ้ำได้แยกต่างหากหลัง drain) |
| Existing `024`/`026`/`030` schema | `backend/migrations/024_stand_songs.py`, `026_stand_roster.py`, `030_stand_rehearsal.py` | `stand.songs` มี `uq_songs_project_code (project_id, code)` **ไม่มี `WHERE deleted_at IS NULL`** (ต้องคง `code` เป็น immutable internal key และใช้ `show_code` สำหรับป้ายแก้ได้); `stand.frames.beats` มี `CHECK (beats BETWEEN 1 AND 128)`; `stand.live_state` ปัจจุบันมี `(project_id, layout_id, song_id, frame_index, is_active, updated_by, updated_at)` เท่านั้น; `stand.zones` ไม่มี `deleted_at` (hard `DELETE`) |
| Config & middleware | `backend/core/config.py`, `backend/main.py` | `Settings` มี `MAX_REQUEST_BODY_MB: int = 20`, `CORS_ORIGINS` มีพอร์ต `5173` (ไม่มี `4173` ของ Playwright `vite preview`); `body_size_limit_middleware` ตรวจเฉพาะ header `content-length` ไม่นับ byte จริงของ `Transfer-Encoding: chunked` |
| Error mapping & RBAC | `backend/routers/stand/_common.py`, `backend/core/stand/rbac.py`, `backend/config/stand_roles.json` | `stand_map_err` ยังไม่ map `RateLimitError` (`429`), `PayloadTooLargeError` (`413`), `ServiceUnavailableError` (`503`); `stand_roles.json` ยังไม่มี `STAND_LIVE` ใน `designer`; `rbac.py` cache `_ROLE_CACHE` ระดับโมดูล |
| Services & lock order | `backend/services/stand/{projects,layouts,props,actions,rehearsal}_service.py` | `layouts_service.py` (`resize_layout:220`, `set_blocked_seats:317`) ล็อก `stand.layouts` ก่อนเรียก `bump_project_version` (ลำดับกลับด้าน `layout → project`); `rehearsal_service.py:50` ล็อกเฉพาะ `stand.layouts` ด้วย `FOR update OF l` และยังไม่ตรวจ Role × Lifecycle matrix; `projects_service`, `props_service`, `actions_service` ยังไม่ล็อกแถว `stand.projects` ก่อนตรวจ lifecycle/role |
| Active `030` wire contract | `backend/routers/stand/rehearsal_router.py`, `frontend/src/services/stand/rehearsal.ts`, `frontend/src/views/stand/{StandView,SongbookView,SeatReview}.vue` | `rehearsal_router.py` ยังไม่มี `response_model=` บน endpoint ใดเลย; `StandView.vue:59` ส่ง `dashboard.version` เข้า `PUT /equipment` (คืน bare `int`); `test_stand_rehearsal.py:129` assert dict equality เป๊ะ `report == dict(songs=16, new_songs=expected, cues=151, seats=150)` บน `import-green`; `green_import.py:72` ยังไม่คืน/บันทึก raw `show_code` |
| Boundary tests | `backend/tests/test_stand_boundary.py`, `frontend/eslint.config.ts` | Backend ใช้ regex case-sensitive ไม่จับ alias/relative import หรือ lowercase SQL; Frontend ESLint `stand/import-boundary` ครอบ `views\|components\|layouts\|services/stand/**` + `router/stand.ts` (ยังไม่ครอบ `src/lib/stand/**` จนถึง Phase 2) |
| Frontend auth & cache | `frontend/src/stores/auth.ts`, `frontend/src/services/stand/api.ts`, `frontend/src/views/stand/SeatReview.vue` | `stores/auth.ts:70-74` ล้างเฉพาะ `pixelstand:v2:*`; `SeatReview.vue:47-106` ใช้คีย์ `stand:review:v1:${slug}:*` ไม่มี `userId`/TTL, fallback cache กับทุก error รวม `403`, ไม่มี `v1` purge และไม่มี online revalidation; `standApi` (`api.ts:94-100`) ส่ง `StandApiError(message, status, code)` โดย `status === undefined` เมื่อเป็น Network Error |
| Swarm & test harness | `docker-compose.app.yml`, `docker-compose.test.yml`, `backend/tests/conftest.py`, `frontend/playwright.config.ts` | Swarm ใช้ `order: start-first` + `failure_action: rollback` (`BACKEND_REPLICAS:-2`); `test_db` map ที่ `127.0.0.1:5436`, `test_redis` ที่ `127.0.0.1:6380`; `conftest.py` ตรวจ `_STAND_TABLES` (20 ตาราง); `playwright.config.ts` รัน `vite preview` ที่ `http://localhost:4173` |

---

## 3. Canonical Spec References

| เอกสาร | หัวข้อที่เป็นแหล่งอ้างอิงหลักสำหรับ Phase 1 |
|---|---|
| [DECISIONS.md](../DECISIONS.md) | `ADR-016` (TimelineSourceDoc v1), `ADR-017` (Polling/Live Lock/TTL), `ADR-018` (Findings #1–#16), `ADR-019` (Phase 1 Readiness & Final Contracts) |
| [TIMELINE-SPEC.md](../TIMELINE-SPEC.md) | §1.2–§1.3 (Integer Beat & `beat_to_ms`), §3 (Schemas), §4 (Two-Register Reducer & Split/Merge/Bake), §5 (Compiler Algorithm & Structured Output), §6 (Hydration, Legacy Editing, Lyric Remap), §7 (Referential Integrity & Pre-Materialization Limits), §8 (Golden Fixtures & ADR-019 Edge Cases) |
| [DATA-MODEL.md](../DATA-MODEL.md) | §4.1–§4.2 (`layouts.saved_patterns/patterns_version/zones_version`, `zones` lock), §6.1 (`songs.count_in_beats/timeline_meta`, Immutable Release Snapshot, `030` Read Fallback, Draft Revisions & Reads, Soft Delete/Restore), §7.4 (`live_state` columns & scope), §9.14 (`live_mode`), §13 |
| [API-SPEC.md](../API-SPEC.md) | §1 (Actual Byte Limits, OCC, `response_model=`), §2.2–§2.3 (Role × Lifecycle Write Matrix & Shared Project → Layout → Child Lock Order), §3 (Error Codes `ERR-STAND-*`), §4.9 (Live Sync & Published Snapshot), §4.14 (Active API Surface & `030` Compatibility), §5 (Student Review Anti-Leak & Overview Allowlist), §6 (Rate Limits & Cache Security) |
| [ARCHITECTURE.md](../ARCHITECTURE.md) | §2 (Directory Layout), §4 (Migrations), §5 (Live Sync Polling), §6 (Frontend Cache Security Patch), §7.1 (Backend Boundary Rules), §8 (Local Dev & Test Harness), §10 (Expand-Drain-Repair-Activate Rollout & Compatible Rollback) |
| [IMPORT-AND-MIGRATION.md](../IMPORT-AND-MIGRATION.md) | Header (`green_import.py` raw `show_code`, tombstone collision, read-time auto-hydration) |
| [ROADMAP.md](../ROADMAP.md) | Phase 1 Scope, Acceptance Gate & Verification Commands, §3 Test Strategy |
| [architecture-review-resolution.md](architecture-review-resolution.md) | §2–§3 Disposition ของ Findings `#1`–`#16` และ Deferred Gates `#2` (Phase 5), `#17`–`#18` |

---

## 4. Subphase Dependency Graph & Exact File Change Summary

### 4.1 Dependency Graph (`1A` → `1G`)

```mermaid
flowchart TD
    S1A["1A: Baseline, Migration 031, Rollout Gate & Boundary Guardrails"]
    S1B["1B: Timeline Models, Lossless Hydration, Python Compiler & Golden Fixtures"]
    S1C["1C: Shared Write Guard, Lock Order, Ingress Limits & Layout/Zone Integrity"]
    S1D["1D: 030-Compatible Rehearsal/Studio APIs, Persistence, OCC, Lyrics, Trash, Patterns, Row-Sheet & Green Import"]
    S1E["1E: Release-Pinned Live Sync Contracts & Hardened Student Review"]
    S1F["1F: Early Frontend Cache Security Patch (reviewCache + auth.ts + SeatReview.vue)"]
    S1G["1G: Seeded 030->031 Upgrade, DB Concurrency, Synthetic Green & Real-Backend Browser Gate"]

    S1A --> S1B
    S1A --> S1C
    S1B --> S1D
    S1C --> S1D
    S1C --> S1E
    S1D --> S1E
    S1A -. "independent FE prerequisite\n(must ship <= backend activation)" .-> S1F
    S1D --> S1G
    S1E --> S1G
    S1F --> S1G
```

### 4.2 Exact File Change List (Phase 1 Scope Only)

**Backend `[NEW]`:**
- `backend/migrations/031_stand_studio_timeline.py` (`1A`)
- `backend/core/stand/rollout.py` (`1A`)
- `backend/scripts/stand_rollout_031.py` (`1A`)
- `backend/models/stand/timeline_schemas.py` (`1B`)
- `backend/core/stand/timeline_compiler.py` (`1B`)
- `backend/tests/fixtures/stand_timeline_golden.json` (`1B`)
- `backend/tests/test_stand_timeline_compiler.py` (`1B`)
- `backend/tests/test_stand_live.py` (`1E`)
- `backend/tests/test_stand_migration_031.py` (`1G`)
- `backend/tests/test_stand_concurrency.py` (`1G`)

**Backend `[MODIFY]`:**
- `backend/core/config.py` (`1A`)
- `backend/config/stand_roles.json` (`1A`)
- `backend/routers/stand/_common.py` (`1A`, `1C`)
- `backend/main.py` (`1A`, `1C`)
- `backend/tests/test_stand_boundary.py` (`1A`)
- `backend/models/stand/rehearsal_schemas.py` (`1B`, `1D`, `1E`)
- `backend/core/stand/rbac.py` (`1C`)
- `backend/services/stand/_common.py` (`1C`)
- `backend/services/stand/projects_service.py` (`1C`)
- `backend/services/stand/layouts_service.py` (`1C`)
- `backend/services/stand/props_service.py` (`1C`)
- `backend/services/stand/actions_service.py` (`1C`)
- `backend/core/stand/green_import.py` (`1D`)
- `backend/services/stand/rehearsal_service.py` (`1C`, `1D`, `1E`)
- `backend/routers/stand/rehearsal_router.py` (`1C`, `1D`, `1E`)
- `backend/tests/test_stand_rehearsal.py` (`1C`, `1D`, `1E`, `1G` — รวมการตรวจ regression บน `test_stand_projects.py`, `test_stand_layouts.py`, `test_stand_catalog.py` โดยไม่ต้องลดความเข้มของเทสต์เดิม)

**Deploy & Rollout Guards (เพิ่มระหว่างปิดผล Independent Implementation Review — §8):**
- `[MODIFY]` `backend/Dockerfile` (`LABEL xyz.singto1597.pixelstand.stand-writer-contract="031"`)
- `[MODIFY]` `.env.example`, `docker-compose.app.yml` (ส่งผ่าน `STAND_STUDIO_V1_WRITES_ENABLED` และ `STAND_WRITES_PAUSED` จาก `.env`)
- `[NEW]` `scripts/stand-deploy-guard.sh`, `scripts/test-stand-deploy-guard.sh`
- `[MODIFY]` `setup.sh`, `pull_all.sh`, `rollback.sh` (บังคับ `stand_check_backend_deploy` + โหลด `ENV_NAME` จาก `.env` ใน `rollback.sh`)

**Frontend `[NEW]` & `[MODIFY]` (Phase 1 Rollout Prerequisite & Real-Backend Gate Only):**
- `[NEW]` `frontend/src/services/stand/reviewCache.ts` (`1F` — อยู่ใน `src/services/stand/**` ซึ่งอยู่ภายใต้ ESLint `stand/import-boundary` แล้ว)
- `[MODIFY]` `frontend/src/stores/auth.ts`, `frontend/src/services/api.ts`, `frontend/src/services/stand/api.ts`, `frontend/src/services/stand/rehearsal.ts` (`1F` + review fix ป้องกัน silent refresh ข้ามบัญชีและส่งต่อ `release_id`/`my_seat_key`/`layout_id`)
- `[MODIFY]` `frontend/src/views/stand/SeatReview.vue` (`1F`)
- `[NEW]` `frontend/src/__tests__/standReviewCache.spec.ts` (`1F`)
- `[MODIFY]` `frontend/e2e/stand-review.spec.ts` (`1F`)
- `[NEW]` `frontend/e2e/stand-real-backend.spec.ts` (`1G`)

> **ไม่มีไฟล์ `[DELETE]` ใน Phase 1** และไม่แก้ไข `backend/core/stand/timing.py`, `backend/migrations/001..030`, หรือไฟล์โดเมนของ Pixel (ยกเว้น `frontend/src/services/api.ts` และ `stores/auth.ts` ที่เป็น shared auth refresh boundary ซึ่งผ่านชุดทดสอบทั้งหมดแล้ว)

---

## 5. Detailed Subphases (`1A`–`1G`)

---

### Subphase 1A — Baseline Verification, Additive Migration `031`, Rollout/Activation Gate & Boundary Guardrails

#### 1. Objective and Scope
ยืนยันความพร้อมของฐานโค้ด `030`, เพิ่ม additive schema migration `031_stand_studio_timeline.py`, เพิ่ม config flag + เครื่องมือ post-drain release-ID repair/verify ที่รันซ้ำได้อิสระ + startup activation fence, เพิ่มสิทธิ์ `STAND_LIVE` ให้ `designer`, ขยาย `stand_map_err`, และอัปเกรด `test_stand_boundary.py` ให้จับการละเมิด SEP-1..8 ตั้งแต่วันแรกก่อนเพิ่มโค้ดใหม่

#### 2. Exact Files & Existing Functions
- **Reuse:**
  - `backend/core/migrations.py::run_migrations`
  - `backend/core/exceptions.py::{RateLimitError, PayloadTooLargeError, ServiceUnavailableError}`
  - `backend/scripts/verify_media.py` (CLI pattern)
- **Create:**
  - `backend/migrations/031_stand_studio_timeline.py` — `VERSION = "031_stand_studio_timeline"`, `DESCRIPTION`, `async def upgrade(conn)`
  - `backend/core/stand/rollout.py` — `is_valid_uuid4(value)`, `check_no_inflight_stand_writes(conn)`, `repair_release_ids(conn)`, `verify_release_ids(conn)`, `verify_031_activation_ready(conn, *, active_legacy_writers: int = 0)`
  - `backend/scripts/stand_rollout_031.py` — CLI subcommands `check-drain`, `repair`, `verify` (exit code `0` เมื่อผ่าน, `1` เมื่อไม่ผ่าน)
- **Modify:**
  - `backend/core/config.py::Settings` — เพิ่ม `STAND_STUDIO_V1_WRITES_ENABLED: bool = False`, `STAND_WRITES_PAUSED: bool = False`, `STAND_NLE_MAX_BODY_BYTES: int = 2_097_152`, `STAND_LIVE_STALE_SECONDS: int = 120`
  - `backend/config/stand_roles.json` — เพิ่ม `"STAND_LIVE"` ให้ `roles.designer.permissions`
  - `backend/core/stand/rbac.py` — เพิ่ม helper `clear_role_cache()` (ใช้ใน test เพื่อ reload `stand_roles.json` ได้สะอาด)
  - `backend/routers/stand/_common.py::stand_map_err` — map `RateLimitError → 429 ERR-STAND-RATE-LIMITED`, `PayloadTooLargeError → 413 ERR-STAND-PAYLOAD-TOO-LARGE`, `ServiceUnavailableError → 503 ERR-STAND-WRITES-PAUSED`
  - `backend/main.py::lifespan` — เรียก activation fence `await verify_031_activation_ready(...)` หลัง `init_db` เมื่อ `settings.STAND_STUDIO_V1_WRITES_ENABLED` เป็น `True` (fail-fast หาก migration `031` ยังไม่รัน หรือมี non-null `release` ที่ไม่มี/ซ้ำ/ผิดรูป UUIDv4)
  - `backend/tests/test_stand_boundary.py` — แทนที่ regex เดิมด้วย `ast.parse()` + case-insensitive SQL scanner + `031` DDL schema check + OpenAPI negative check

#### 3. Relevant Canonical Specification References
- [DATA-MODEL.md](../DATA-MODEL.md) §4.1, §6.1, §7.4, §9.14
- [ARCHITECTURE.md](../ARCHITECTURE.md) §4, §7.1, §10
- [API-SPEC.md](../API-SPEC.md) §2.2, §3
- [DECISIONS.md](../DECISIONS.md) `ADR-018` (#4, #7), `ADR-019`

#### 4. Implementation Sequence & Dependencies
1. **Baseline check (ก่อนแก้ไฟล์ใดๆ):** รัน `test_stand_*.py` และ frontend 4 gates บันทึกผลเขียว
2. สร้าง `031_stand_studio_timeline.py` ด้วย DDL additive ล้วน (ไม่มี `CONCURRENTLY`, ไม่ backfill `release_id` ใน migration):
   - `stand.songs`: `count_in_beats INT NOT NULL DEFAULT 0 CHECK (count_in_beats BETWEEN 0 AND 64)`, `timeline_meta JSONB NOT NULL DEFAULT '{}'::jsonb`
   - `stand.layouts`: `saved_patterns JSONB NOT NULL DEFAULT '[]'::jsonb`, `patterns_version INT NOT NULL DEFAULT 1`, `zones_version INT NOT NULL DEFAULT 1`
   - `stand.live_state`: `release_id TEXT`, `mode TEXT NOT NULL DEFAULT 'manual' CHECK (mode IN ('manual','hold','auto'))`, `seq BIGINT NOT NULL DEFAULT 0`, `heartbeat_at TIMESTAMPTZ`
3. เพิ่ม settings flags ใน `core/config.py`, อัปเดต `stand_roles.json`, และขยาย `routers/stand/_common.py::stand_map_err`
4. สร้าง `core/stand/rollout.py` + `scripts/stand_rollout_031.py` + activation fence ใน `main.py::lifespan`
5. อัปเกรด `tests/test_stand_boundary.py` พร้อม positive/negative unit tests ของตัว scanner เอง

#### 5. Required Invariants & Edge Cases
- **Additive & Idempotent DDL:** ใช้ `ADD COLUMN IF NOT EXISTS` ทุกคอลัมน์ และใส่ `CHECK` constraint แบบ idempotent (`DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = ...) THEN ALTER TABLE ... ADD CONSTRAINT ...; END IF; END $$;`) เพื่อให้รันซ้ำได้ปลอดภัย 100%
- **No In-Migration Backfill:** `031` ไม่แก้ข้อมูล `stand.songs.release` เพื่อไม่ให้ซ้ำซ้อนหรือพลาด publish จาก `030` ระหว่าง Expand overlap
- **Idempotent Post-Drain Repair (`repair_release_ids`):**
  - ล็อก `pg_advisory_xact_lock(hashtext('stand_rollout_031_repair'))` และ `LOCK TABLE stand.songs IN SHARE ROW EXCLUSIVE MODE` ภายใน transaction เดียว
  - สแกน `stand.songs WHERE release IS NOT NULL ORDER BY id`
  - หาก `release->>'release_id'` เป็น UUIDv4 ที่ถูกต้องและยังไม่ซ้ำในชุดที่พบ → **คงค่าเดิม 100% ห้ามแก้**
  - หากขาด / `NULL` / ไม่ใช่ UUIDv4 / ซ้ำกับแถวอื่น → ตั้ง `release = jsonb_set(release, '{release_id}', to_jsonb($2::text), true)` ด้วย `str(uuid4())` ใหม่โดย **ไม่แตะ** `sheet`, `frames`, `equipment`, `rows`, `cols`, `published_version` หรือ revision fields อื่น (ไม่เติม revisions ย้อนหลัง!)
- **Activation Fence (`verify_031_activation_ready`):**
  - ปฏิเสธ (raise `StandError` / `RuntimeError`) เมื่อ: (a) `031_stand_studio_timeline` ยังไม่อยู่ใน `schema_migrations`, (b) `active_legacy_writers > 0`, (c) มีแถว `stand.songs WHERE release IS NOT NULL` ที่ขาด/ผิดรูป/ซ้ำ `release_id`, หรือ (d) มีแถว `stand.live_state WHERE is_active = TRUE` ที่อ้างเพลงไม่มี `release_id` ที่ถูกต้อง
- **AST & SQL Boundary Scanner (`test_stand_boundary.py`):**
  - จับทั้ง `import services.events_service as es`, `from services import events_service`, relative imports (`from ..services import ...`), และห้าม `core.grid`/`core.cheering`/`core.rbac`/`models.stand_schemas`
  - SQL scanner ใช้ `re.IGNORECASE` กับ string literals ที่แยกจาก AST (ไม่ใช่ raw text ทั้งไฟล์ จึงไม่ false-positive กับ Python `from ... import`) จับ `FROM/JOIN/UPDATE/INTO` ตัวพิมพ์เล็ก (`from events`, `update stands`), รู้จัก CTE alias (`WITH cte AS (...)`), ข้าม `FOR UPDATE OF <alias>` และ `ON CONFLICT ... DO UPDATE SET`, และยอมรับเฉพาะ `stand.*`, `public.users`, `ALLOWED_TABLE_FUNCS`
  - ตรวจ DDL ของ `031_stand_studio_timeline.py` ว่าทุก `ALTER TABLE` / `CREATE` อยู่ใน schema `stand.*` และไม่มี `CONCURRENTLY`
  - OpenAPI negative check: ยืนยันไม่มีเส้นทาง cheering เก่า (`/sections`, `/props`, `/actions`, `/cheering-live`, `/my-cues`) อยู่นอก `/api/v1/stand`

#### 6. Required Tests
- Unit tests ใน `test_stand_boundary.py`: positive + negative fixtures สำหรับ AST import checker (alias + relative), case-insensitive SQL scanner (lowercase table ref ถูกจับ, CTE/`FOR UPDATE OF`/`DO UPDATE SET` ผ่าน), `031` DDL check, OpenAPI negative check
- Unit/DB tests สำหรับ `rollout.py`: `repair_release_ids` รัน 2 รอบ idempotent + ไม่เปลี่ยน UUIDv4 ที่ valid + แก้ duplicate/missing/invalid UUID; `verify_031_activation_ready` ปฏิเสธเมื่อ `active_legacy_writers > 0` หรือมี release ไร้ ID
- RBAC test: `designer` มี `STAND_LIVE` ใน `role_permissions("designer")`

#### 7. Verification Commands
```bash
docker compose -f docker-compose.test.yml up -d test_db test_redis
docker compose -f docker-compose.test.yml run --rm test_runner pytest \
  tests/test_stand_boundary.py tests/test_stand_projects.py \
  tests/test_stand_layouts.py tests/test_stand_catalog.py tests/test_stand_rehearsal.py
```

#### 8. Acceptance Criteria
- Migration `031` รันผ่านและรันซ้ำได้โดยไม่ error; ทุกตารางใน `conftest.py::_STAND_TABLES` ครบเหมือนเดิม
- `test_stand_boundary.py` ผ่านทั้ง positive และ negative tests และตรวจ `031` + OpenAPI ครบ
- `stand_rollout_031.py repair` และ `verify` ทำงานได้แยกจาก startup migration runner
- ชุดทดสอบ `030` เดิมทั้งหมดผ่าน 100% ด้วยค่าเริ่มต้น `STAND_STUDIO_V1_WRITES_ENABLED=False`

#### 9. Compatibility & Rollback Considerations
- Schema `031` เป็น additive 100% (`DEFAULT` ครบทุกคอลัมน์ใหม่) → replica `030` ยังอ่าน/เขียน `stand.songs`, `stand.layouts`, `stand.live_state` ได้ปกติระหว่าง Expand overlap ขณะ `STAND_STUDIO_V1_WRITES_ENABLED=false`
- Rollback ก่อน activation กลับไป image `030` ปลอดภัยโดยคงคอลัมน์ additive ของ `031` ไว้

#### 10. Explicit Out-of-Scope
- ยังไม่แก้ business logic ของ `rehearsal_service.py` หรือ endpoint ใหม่
- ยังไม่เพิ่ม `STAND_STUDIO_V1_WRITES_ENABLED` ลง `docker-compose.app.yml` (ทำตอน deploy phase ตาม runbook §6)
- ไม่แตะ `frontend/eslint.config.ts` (Phase 2)

#### 11. Recommended Git Checkpoint
`feat(stand): add migration 031, rollout repair/fence utilities, and AST/SQL boundary tests`

#### 12. Stop Conditions Requiring Architectural Clarification
- หากพบ migration `031` ชนชื่อหรือลำดับกับ migration ใหม่บน `main`
- หากพบว่า `backend/core/init_db.py` มี `CREATE TABLE` ของ `stand.*` ซ้ำ (ปัจจุบัน `stand.*` อยู่ใน `023`–`026`, `030` เท่านั้น — ห้ามย้ายเข้า `init_db.py`)

---

### Subphase 1B — Canonical Timeline Models, Lossless Legacy Hydration, Authoritative Python Compiler & Shared Golden Fixtures

#### 1. Objective and Scope
สร้างโมเดล Pydantic สำหรับ `TimelineSourceDoc v1`, ฟังก์ชัน pure lossless read-time hydration จาก `030` `Sheet`, และ Authoritative Python Compiler (`timeline_compiler.py`) ที่ปฏิบัติตาม `TIMELINE-SPEC.md` ครบทุกข้อ (รวมกรณีขอบ `ADR-019`) พร้อมสร้างชุด Golden JSON กลาง (`stand_timeline_golden.json`) ที่ Phase 2 จะนำไปใช้ตรวจ parity กับ TypeScript

#### 2. Exact Files & Existing Functions
- **Reuse:**
  - `backend/models/stand/rehearsal_schemas.py::{Hand, ItemKind, SignalKind, Item, Holding, Equipment, Move, Cue, Sheet}`
  - `backend/core/stand/rehearsal.py::{seat_keys, resolve}` (อ้างอิงกฎ hand/color ของ `rehearsal.py:127-138` เพื่อความตรงกัน 100% โดยไม่ทำลาย `resolve` เดิม)
- **Modify:**
  - `backend/models/stand/rehearsal_schemas.py` — เพิ่ม `retrigger: bool = False` ใน `Move` (default `False` คงความเข้ากันได้ 100% กับ `030` payloads)
- **Create:**
  - `backend/models/stand/timeline_schemas.py` — `TargetSelector` (mutually exclusive validator), `BaseStateClip`, `WaveSpec` (`hold_mode` ↔ `hold_beats` validator), `OverlayClip` (รวม `is_continuation: bool = False`), `OverlayTrack`, `LyricTimelineBlock`, `SongSectionMarker`, `TimelineSourceDoc`, `SavedPattern`, `CompiledIssue`, `CompiledCue`, `CompiledTimeline`, `TimelineUpgradeBlocker`, `TimelineLimitError` (หรือ map ไป `StandError("ERR-STAND-TIMELINE-LIMIT-EXCEEDED", ..., 422)`)
  - `backend/core/stand/timeline_compiler.py` —
    - `beat_to_ms(beat: int, bpm: int) -> int`
    - `beats_per_bar(meter: str) -> int`
    - `validate_timeline_limits(doc, lyrics, kit)` (document caps)
    - `validate_timeline_references(doc, layout, valid_seats, valid_zone_ids, lyric_count)` (hard `422`: duplicate IDs, non-existent `zone_id`, out-of-bounds/blocked seats, `line`/`line_no > lyric_count`, invalid `is_continuation` preconditions)
    - `hydrate_legacy_sheet_to_timeline(song_id: int, sheet: Sheet, *, default_beats: int = 16) -> tuple[TimelineSourceDoc | None, TimelineUpgradeBlocker | None]`
    - `compile_timeline(doc, *, bpm, meter, count_in_beats, lyrics, layout, zones_by_id, kit) -> CompiledTimeline`
    - `project_compiled_to_sheet(title, bpm, meter, lyrics, compiled) -> Sheet` (สำหรับ compatibility fields ของ `030` ใน `1D`)
  - `backend/tests/fixtures/stand_timeline_golden.json` — ชุดทดสอบกลาง ≥ 14 เคสหลัก + กรณีขอบ `ADR-019`
  - `backend/tests/test_stand_timeline_compiler.py` — unit tests + golden runner + pre-materialization budget tests + hydration round-trip tests

#### 3. Relevant Canonical Specification References
- [TIMELINE-SPEC.md](../TIMELINE-SPEC.md) §1.1–§1.3, §2, §3, §4.1–§4.2, §5.1–§5.7, §6 (#2–#3), §7.1–§7.2, §8
- [DECISIONS.md](../DECISIONS.md) `ADR-016`, `ADR-018` (#1–#3, #7), `ADR-019`

#### 4. Implementation Sequence & Dependencies
- **Depends on:** Subphase `1A` (เพื่อให้ `test_stand_boundary.py` ตรวจไฟล์ใหม่ทันที)
1. เพิ่ม `Move.retrigger: bool = False` ใน `rehearsal_schemas.py`
2. สร้าง `models/stand/timeline_schemas.py` พร้อม Pydantic validators (`TargetSelector`, `WaveSpec`, bounds per field)
3. สร้าง `core/stand/timeline_compiler.py` ตามลำดับ pipeline:
   - Step 1: Timing helpers (`beat_to_ms`, `beats_per_bar`)
   - Step 2: Document limit validation & referential integrity validator (รวม `is_continuation` invariant: ต้องมีคลิปก่อนหน้าติดกันบนแทร็กเดียวกัน, ไม่มี wave ทั้งคู่, และ `target`/`move` เท่ากัน)
   - Step 3: Empty/overlap pre-check — ตรวจ `main_clips` ว่าง (`EMPTY_TIMELINE`), ตรวจ `LyricTimelineBlock` overlap (`LYRIC_OVERLAP`), และ `OverlayTrack` (`muted == False`) within-track overlap (`TRACK_OVERLAP`); หากมี overlap คืน `cues=[], frames=[]` + sorted issues ทันทีโดยไม่ evaluate slices
   - Step 4: Pre-materialization work budget (3 components ตาม `TIMELINE-SPEC.md` §7.2):
     - Component (1): นับ candidate seats ต่อ overlay clip จาก geometry/zone/selector **ก่อน** resolve/กรอง/ขยาย wave
     - Expand wave groups (`dense grouping`, integer `rank`, `WAVE_TOO_SHORT`, clamp กับ `[0, total_beats]`, **ทิ้งกลุ่มที่ `sub_start >= sub_end` หลัง clamp ก่อนสะสม cut points หรือ evaluate!**)
     - Collect cut points ใน `[0, total_beats]`, auto-chunk ช่วง `> 128` บีต → ตรวจ `compiled_slices <= 1_024`
     - Component (2): `len(active_seats) * compiled_slices`
     - Component (3): สำหรับแต่ละ overlay interval นับ `len(interval_seats) * overlapping_slices` **ก่อนตัดผู้แพ้**
     - หาก `(1) + (2) + (3) > 250_000` → raise `ERR-STAND-TIMELINE-LIMIT-EXCEEDED` **ก่อนสร้าง `frames`/`cues`**
   - Step 5: Two-register reducer (`base_held`, `effective_held`) ต่อที่นั่งเรียงตาม `(row, col)`:
     - อัปเดต `base_held` ณ ต้น `BaseStateClip` เสมอ (ตรวจ `HAND_DUPLICATE` / `EQUIPMENT_MISMATCH`)
     - เลือก overlay ผู้ชนะตาม `(order_index, id)` descending (`HAND_CONFLICT` เมื่อชนมือ/สองมือ)
     - คำนวณ `desired_held` และสร้าง `emitted_moves` ที่ replay แล้วได้ `desired_held` พอดี (เก็บ action-only, distinct action, `retrigger=True`; ข้าม authored edge บน `is_continuation=True`; ใช้ `"กลับท่าหลัก"` / `"กลับท่าเสริม"` / `"เก็บท่า"`)
     - คำนวณสีแสดงผล (`" / ".join(dict.fromkeys(visible[h] for h in ("ขวา", "สองมือ", "ซ้าย") if visible.get(h)))` ตรงกับ `rehearsal.py:134-138`)
     - ตรวจ `TARGET_MISMATCH` เฉพาะที่นั่งที่ไม่ถูก overlay ทับอยู่
   - Step 6: Issue sorting แบบ deterministic (Unicode code-point tie-break, ไม่ใช้ locale), คำนวณ `has_errors` **ก่อน** ตัดที่ 200 รายการ (`truncated_issues_count`)
   - Step 7: `hydrate_legacy_sheet_to_timeline`: แปลงแต่ละ `Cue` เป็น `BaseStateClip(id=f"legacy-clip-{song_id}-{i}", ...)`, ตั้ง `retrigger=True` ให้ทุก authored move ของ `030`, คง effective beats (`cue.beats or default_beats`), `movement_confirmed`, `targets`, `signal/kind/line/highlight`; หากเกินเพดาน §7.2 คืน `(None, TimelineUpgradeBlocker(code="ERR-STAND-TIMELINE-LIMIT-EXCEEDED", message=...))` โดยไม่ตัดข้อมูล
4. เขียน `stand_timeline_golden.json` และ `test_stand_timeline_compiler.py`

#### 5. Required Invariants & Edge Cases
- **Exact Integer Half-Up Timing:** `beat_to_ms(1, 192) == 313`; `beat_to_ms(3, 180) == 1000 == (333 - 0) + (667 - 333) + (1000 - 667)`
- **Staggered Dual-Hand Restoration (`TIMELINE-SPEC.md` §4.1):** ฐานถือป้ายสองมือ + overlay ซ้าย `[0,2)` + overlay ขวา `[0,4)` ในเพลง 6 บีต → beat 0 ส่งซ้าย+ขวา, beat 2 ส่ง `"เก็บท่า"` ซ้ายเท่านั้น (คงขวา), beat 4 ส่ง `"กลับท่าหลัก"` ป้ายสองมือ 1 ครั้ง
- **Short Wave Empty Interval Discard (`ADR-019`):** เพลง 8 บีต, wave `[0,2)`, 2 กลุ่ม, `step_beats=3` → กลุ่ม 0 ได้ `[0,2)`, กลุ่ม 1 `[3,2)` ถูกทิ้งก่อนสะสม cut points → ไม่มี cut ที่ beat 3, มี `WAVE_TOO_SHORT` 1 รายการ
- **Overlap Empty Preview (`ADR-019`):** `LyricTimelineBlock` ซ้อนกัน `[0,4)` กับ `[2,5)` หรือคลิปใน `OverlayTrack` เดียวกัน (`muted=False`) ซ้อนกัน → คืน `cues=[]`, `frames=[]`, `has_errors=True` พร้อม error ครบทุกคู่ (muted track ข้ามการตรวจ overlap และออก `TRACK_MUTED`)
- **Lossless Legacy Hydration (`ADR-019`):** คิว 0 และ 1 ต่างสั่ง `พลิก` มือขวาด้วยอุปกรณ์+หน้าเดียวกัน → หลัง hydrate (`retrigger=True`) และ compile ทั้งสองคิวยังมี move; คิวที่ `targets` เหมือนกันแต่ `signal` ต่างกันยังแยกเป็นคนละคลิปครบถ้วน
- **Issue Truncation Preserves Blocking (`ADR-019`):** หากมี warning 210 รายการและ error 1 รายการ (หรือ >200 errors) → `len(issues) == 200`, `truncated_issues_count > 0`, `has_errors == True` (error เรียงหน้า warning ตาม §5.7 และ `has_errors` ประเมินก่อนตัดเสมอ)
- **Pre-Materialization Budget:** worst-case wave/global ที่เกิน `250,000` seat ops หรือ `> 1,024` slices หยุดด้วย `ERR-STAND-TIMELINE-LIMIT-EXCEEDED` ก่อนสร้าง `frames`

#### 6. Required Tests (`backend/tests/test_stand_timeline_compiler.py`)
- Golden runner อ่าน `backend/tests/fixtures/stand_timeline_golden.json` ครอบครบ **14 เคสหลัก** ใน `TIMELINE-SPEC.md` §8 + **5 เคสขอบ ADR-019** (short wave empty interval discard, lyric/track overlap empty preview, staggered left/right overlay over `"สองมือ"`, pre-materialization budget overflow, issue truncation with error past cap)
- Pydantic validation tests (`TargetSelector` mutually exclusive, `WaveSpec` `fixed_beats`/`until_clip_end`, invalid `is_continuation`)
- Hydration tests: deterministic IDs across calls, repeated identical 030 moves preserved, `movement_confirmed=False` preserved, oversized legacy song (>256 cues หรือ >4,096 beats) คืน `TimelineUpgradeBlocker` โดยไม่ truncate

#### 7. Verification Commands
```bash
docker compose -f docker-compose.test.yml run --rm test_runner pytest \
  tests/test_stand_timeline_compiler.py tests/test_stand_boundary.py tests/test_stand_rehearsal.py
```

#### 8. Acceptance Criteria
- Golden fixtures ทุกเคสผ่าน 100% แบบ canonical JSON equality
- `backend/core/stand/timing.py` ไม่ถูกแก้ไข (legacy timing report ไม่กระทบ)
- `test_stand_boundary.py` ผ่านกับไฟล์ใหม่ทุกไฟล์

#### 9. Compatibility & Rollback Considerations
- `Move.retrigger` มีค่าเริ่มต้น `False` และไม่เปลี่ยนพฤติกรรมของ `rehearsal.py::resolve()` หรือ `seat_sheet()`
- เป็น pure domain layer ที่ยังไม่ถูก wire เข้า HTTP route จึง rollback/revert ได้อิสระ

#### 10. Explicit Out-of-Scope
- **TypeScript compiler (`frontend/src/lib/stand/timelineCompiler.ts`)** และ Vitest parity runner → **Phase 2**
- Editor-only operations (`Merge` UI/command, `Bake Wave` UI/command, `Ripple Edit`, `Rolling Trim`) → **Phase 3–4** (อย่างไรก็ตาม compiler ตรวจ `is_continuation` และ output contract พร้อมแล้ว)

#### 11. Recommended Git Checkpoint
`feat(stand): implement authoritative Python timeline compiler and shared golden fixtures`

#### 12. Stop Conditions Requiring Architectural Clarification
- หากพบเคสใน `rehearsal.py::resolve()` ที่พฤติกรรมสีหรือการล้างมือ `"สองมือ"` ขัดแย้งกับ `TIMELINE-SPEC.md` §4.1 (ให้หยุดและบันทึก ADR ใหม่แทนการเดา)

---

### Subphase 1C — Shared Project-Scoped Write Guard, Unified Lock Order, Request Ingress Limits & Layout/Zone Integrity

#### 1. Objective and Scope
ปิดช่องโหว่ Authorization/Concurrency/DoS ระดับระบบก่อนเปิด endpoint ใหม่:
1. สร้าง shared project-scoped write guard (`authorize_project_write`) และบังคับลำดับล็อกเดียว **`project → layout → child`** ทุก write service (`projects`, `layouts`, `props`, `actions`, `rehearsal`)
2. ขยาย `layouts_service.py` ให้ bump `zones_version` และตรวจการอ้างอิงใน `stand.songs.timeline_meta` ก่อนลบโซน/ย่อผัง/บล็อกที่นั่ง
3. อัปเกรดระบบตรวจขนาด Request Body ให้นับ byte จริง (รองรับ chunked encoding) แยกเพดาน NLE `2 MiB` vs legacy `MAX_REQUEST_BODY_MB`
4. เพิ่ม rate limit helper สำหรับ Stand mutations และ Live Conductor / Student Live polling

#### 2. Exact Files & Existing Functions
- **Reuse:**
  - `backend/core/stand/rbac.py::{is_system_admin, get_member_role, role_permissions}`
  - `backend/core/ratelimit.py::check_rate_limit`
  - `backend/services/stand/_common.py::{get_project_row, bump_project_version, parse_jsonb}`
- **Modify:**
  - `backend/services/stand/_common.py` — เพิ่ม:
    - `authorize_project_write(conn, actor_id, project_id, permission)` — ตรวจ `STAND_WRITES_PAUSED` (`503`), ล็อก `SELECT * FROM stand.projects WHERE id = $1 AND deleted_at IS NULL FOR NO KEY UPDATE`, ตรวจ Role × Lifecycle Write Matrix (`API-SPEC.md` §2.2) หลังล็อก, คืน `project` row
    - `acquire_layout_write_lock(conn, actor_id, layout_id, permission)` — หา `project_id` ของ layout → เรียก `authorize_project_write` (ล็อก project ก่อน!) → ล็อก `SELECT * FROM stand.layouts WHERE id = $1 AND project_id = $2 AND deleted_at IS NULL FOR UPDATE` → คืน `(project, layout)`
    - `find_timeline_zone_references(conn, layout_id, zone_id)` / `find_timeline_seat_references(conn, layout_id, seat_keys)` / `has_active_timeline_songs(conn, layout_id)` (ตรวจ `stand.songs.timeline_meta` ของเพลง `deleted_at IS NULL`)
  - `backend/services/stand/projects_service.py` — `update_project`, `delete_project`, `add_member`, `update_member`, `remove_member` เปลี่ยนมาใช้ `authorize_project_write` (ล็อก `stand.projects` ก่อนทุกครั้ง; คง `create_project` ใช้ `assert_not_student` + ตรวจ `STAND_WRITES_PAUSED`)
  - `backend/services/stand/props_service.py` — `create_prop`, `update_prop`, `delete_prop` ใช้ `authorize_project_write` + re-verify `prop.project_id == project_id` และ `deleted_at IS NULL` หลังล็อก
  - `backend/services/stand/actions_service.py` — `create_action`, `update_action`, `delete_action` ใช้ `authorize_project_write` + re-verify หลังล็อก
  - `backend/services/stand/layouts_service.py`:
    - `create_layout`: ใช้ `authorize_project_write`
    - `update_layout`, `resize_layout`, `set_blocked_seats`, `delete_layout`, `create_zone`, `update_zone`, `delete_zone`: ใช้ `acquire_layout_write_lock` (แก้ลำดับล็อกกลับด้าน `layout → project` ใน `resize_layout:220` และ `set_blocked_seats:317`!)
    - `create_zone`, `update_zone`, `delete_zone`: เพิ่ม `UPDATE stand.layouts SET zones_version = zones_version + 1, updated_at = NOW() WHERE id = $1` ใน transaction เดียวกัน
    - `delete_zone`: ตรวจ `timeline_meta` อ้าง `zone_id` (คืน `409 ERR-STAND-ZONE-IN-USE`) เพิ่มจาก `stand.action_clips`
    - `resize_layout`: ตรวจ `timeline_meta` มีที่นั่งนอกขนาดใหม่หรือเพลง v1 อ้างผัง (คืน `409 ERR-STAND-LAYOUT-RESIZE`)
    - `set_blocked_seats`: ตรวจ `timeline_meta` (`main_clips`, `overlay_tracks.clips.target.seats`) อ้าง `new_keys` (คืน `409 ERR-STAND-LAYOUT-BLOCKED`)
  - `backend/services/stand/rehearsal_service.py::_workspace` — แยก `write: bool`:
    - Read path (`write=False`): ไม่ต้อง write-lock project/layout (หรือใช้ readonly/consistent read)
    - Write path (`write=True`): ใช้ `acquire_layout_write_lock` (`project → layout`), ตรวจสิทธิ์เสริม (เช่น `STAND_ROSTER` บน `import_green_bundle` เมื่อมี roster) ด้วย matrix เดียวกันหลังล็อก
  - `backend/main.py::body_size_limit_middleware` (หรือ ASGI wrapper) — นับ byte จริงขณะรับ request body (รวม chunked transfer encoding ที่ไม่ส่ง `Content-Length`) ให้ตัดทันทีที่เกิน `MAX_REQUEST_BODY_MB * 1024 * 1024` ด้วย `413`
  - `backend/routers/stand/_common.py` — เพิ่ม helper:
    - `enforce_nle_body_limit(request: Request)` (คืน `413 ERR-STAND-PAYLOAD-TOO-LARGE` เมื่อ body จริง `> settings.STAND_NLE_MAX_BODY_BYTES`)
    - `check_stand_rate_limit(scope, actor_id, resource_id, max_count, window_seconds=60)` ใช้ prefix `stand:ratelimit:*` (แยกจาก `pixelstand:*` ตาม `ARCHITECTURE.md` §1)

#### 3. Relevant Canonical Specification References
- [API-SPEC.md](../API-SPEC.md) §1 (Request Body Size, OCC & Lock Order), §2.2–§2.3 (Role × Lifecycle Matrix & Shared Write Guard), §6 (Rate Limits)
- [DATA-MODEL.md](../DATA-MODEL.md) §4.1–§4.2 (`zones_version` & zone lock)
- [TIMELINE-SPEC.md](../TIMELINE-SPEC.md) §7.1–§7.2
- [DECISIONS.md](../DECISIONS.md) `ADR-018` (#5–#7), `ADR-019`

#### 4. Implementation Sequence & Dependencies
- **Depends on:** Subphase `1A` (flags, error mapping, `zones_version` column)
1. เขียน `authorize_project_write` + `acquire_layout_write_lock` + timeline reference helpers ใน `services/stand/_common.py`
2. Refactor `projects_service.py`, `props_service.py`, `actions_service.py`, `layouts_service.py` และ `rehearsal_service.py::_workspace` ให้ใช้ guard และลำดับล็อกเดียวกันทั้งหมด
3. อัปเกรด actual-byte body limit ใน `main.py` (chunked-safe) + NLE `2 MiB` guard helper และ Stand rate-limit helper ใน `routers/stand/_common.py`
4. เพิ่ม tests ครอบ Role × Lifecycle matrix ทุก service family + `zones_version` + `timeline_meta` guards + chunked `413` + rate limits

#### 5. Required Invariants & Edge Cases
- **Role × Lifecycle Matrix (`API-SPEC.md` §2.2):**
  - `preparation` / `rehearsal`: ตาม `stand_roles.json`
  - `lockdown`: `staff` ทำได้เฉพาะ `STAND_LIVE` (`403 ERR-STAND-FORBIDDEN` สำหรับ `STAND_REHEARSAL_EDIT`, `STAND_ROSTER`, `STAND_DESIGN`, `STAND_ADMIN`); `head`/`designer` ทำได้ตามสิทธิ์เดิม + บันทึก audit
  - `showcase`: ทุก write (รวม `STAND_LIVE`, `STAND_DESIGN`, `STAND_ROSTER`, `STAND_REHEARSAL_EDIT`, `STAND_ADMIN`) อนุญาตเฉพาะ `head` และ `system_admin` (`designer`/`staff` → `403`)
  - `system_admin`: bypass membership role แต่ยังผ่าน object ownership/active state และ `STAND_WRITES_PAUSED`
- **No Lock Inversion:** ห้ามมี service ใดของ `stand` ล็อก `stand.layouts` ก่อน `stand.projects` (ตรวจผ่าน code inspection + concurrency test ใน `1G`)
- **Re-verify After Lock:** ทุก mutation ที่ resolve `project_id` จาก resource (`layout_id`, `zone_id`, `prop_id`, `action_id`) ต้องตรวจ `deleted_at IS NULL` และ `project_id` ซ้ำหลังถือ project lock แล้ว (กัน TOCTOU หาก resource ถูกลบระหว่างรอ lock)
- **Chunked Actual-Byte Limit:** คำขอที่ส่ง `Transfer-Encoding: chunked` (ไม่มี `Content-Length`) เกิน `2 MiB` บน NLE endpoint หรือเกิน `MAX_REQUEST_BODY_MB` บน endpoint ทั่วไป ต้องถูกตัดด้วย `413` โดยไม่ buffer เกินเพดาน
- **Shared `PUT /layouts/{layout}/songs/{song}` Limit Split:** รับได้ถึง `MAX_REQUEST_BODY_MB` เพื่อตรวจว่า `timeline` เป็น `None` หรือไม่ — ถ้า `timeline is not None` และ `actual_bytes > 2_097_152` คืน `413` ทันทีก่อน Pydantic validation/compilation ของ timeline; ถ้า `timeline is None` ยอมรับได้ถึง `MAX_REQUEST_BODY_MB`

#### 6. Required Tests
- Parametrized Role × Lifecycle matrix tests ใน `test_stand_projects.py`, `test_stand_layouts.py`, `test_stand_catalog.py`, `test_stand_rehearsal.py` ครอบ 4 lifecycles × 4 roles (`head`, `designer`, `staff`, `student`) + `system_admin` ข้ามทั้ง project-scoped (`props`, `actions`, `projects`, `members`) และ layout-scoped (`layouts`, `zones`, `equipment`, `songs`, `publish`, `overview`, `assignment`, `swap-seats`, `import-green`)
- `layouts_service` tests: `create/update/delete` zone bump `zones_version`; `delete_zone` คืน `409 ERR-STAND-ZONE-IN-USE` เมื่อ `timeline_meta` อ้างถึง; `set_blocked_seats` และ `resize_layout` คืน `409` เมื่อ `timeline_meta` อ้างถึง
- Ingress limit tests: `Content-Length` และ chunked stream `> 2 MiB` บน NLE route คืน `413`, legacy `PUT /songs` ที่ `timeline=None` > `2 MiB` (แต่ `<= MAX_REQUEST_BODY_MB`) ผ่าน
- Pause test: `STAND_WRITES_PAUSED=True` ปฏิเสธทุก Stand mutation ด้วย `503` ขณะทุก GET ยังคืน `200`

#### 7. Verification Commands
```bash
docker compose -f docker-compose.test.yml run --rm test_runner pytest \
  tests/test_stand_boundary.py tests/test_stand_projects.py \
  tests/test_stand_layouts.py tests/test_stand_catalog.py tests/test_stand_rehearsal.py
```

#### 8. Acceptance Criteria
- ทุก write service ของ Stand ผ่าน `authorize_project_write` ตามลำดับ `project → layout → child`
- `zones_version` bump ทุก zone mutation และ `timeline_meta` reference guards ทำงานครบ
- Chunked body limit และ rate limits ทำงานถูกต้องโดยไม่กระทบ Pixel endpoints หรือ `030` legacy endpoints

#### 9. Compatibility & Rollback Considerations
- การบังคับ Role × Lifecycle ใน `lockdown`/`showcase` เป็น intentional security hardening ตาม `ADR-018`/`ADR-019` (ไม่กระทบ `test_stand_*` เดิมเพราะ creator เป็น `head`)
- การอัปเกรด `body_size_limit_middleware` ต้องรักษาพฤติกรรม `MAX_REQUEST_BODY_MB` เดิมของฝั่ง Pixel 100%

#### 10. Explicit Out-of-Scope
- ยังไม่เพิ่ม endpoint ใหม่ของ `rehearsal_router.py` (ทำใน `1D` และ `1E`)

#### 11. Recommended Git Checkpoint
`feat(stand): enforce shared project write guard, unified lock order, zone versioning, and chunked body limits`

#### 12. Stop Conditions Requiring Architectural Clarification
- หากพบ endpoint ฝั่ง Pixel ที่พึ่งพา streaming upload เกิน `MAX_REQUEST_BODY_MB` และต้องการข้อยกเว้น (ปัจจุบัน `main.py:103` บังคับ `MAX_REQUEST_BODY_MB` ทุก route อยู่แล้ว)

---

### Subphase 1D — Backward-Compatible Rehearsal/Studio APIs, Persistence, Dependency OCC, Lyric Remap, Trash/Restore, Patterns, Row-Sheet & Green Import

#### 1. Objective and Scope
เชื่อมต่อ Python Compiler (`1B`) และ Write Guard (`1C`) เข้ากับ `rehearsal_service.py` และ `rehearsal_router.py` พร้อมใส่ typed `response_model=` ครบทุก endpoint โดยรักษา wire contract ของ `030` ไว้ 100% และปิดฟีเจอร์ CRUD/OCC/Publish/Trash/Restore/Patterns/Row-Sheet/Swap-History/Green-Import ทั้งหมดของ Phase 1

#### 2. Exact Files & Existing Functions
- **Reuse:**
  - `backend/core/stand/timeline_compiler.py::{compile_timeline, hydrate_legacy_sheet_to_timeline, validate_timeline_limits, validate_timeline_references, project_compiled_to_sheet, beat_to_ms}`
  - `backend/core/stand/rehearsal.py::{seat_keys, seat_label, seat_equipment_summary, validate_kit, resolve, suggest_target_matches, seat_sheet}`
  - `backend/core/stand/timing.py::compute_frame_timings` (เฉพาะ legacy report ที่ต้องการ integer duration ของ `030` release ตาม `DATA-MODEL.md` §6.1)
  - `backend/services/stand/_common.py::{acquire_layout_write_lock, parse_jsonb}`
- **Modify:**
  - `backend/models/stand/rehearsal_schemas.py` —
    - ขยาย `SongEdit` ด้วย `timeline: TimelineSourceDoc | None = None`
    - เพิ่ม request schemas: `SongMetaPatch` (`version`, `title?`, `show_code?`, `kind?`, `subtitle?`, `notes?`, `bpm?`, `meter?`, `default_beats?`, `count_in_beats?`, `lyrics?`, `lyric_line_map?: dict[int, int | None]`, `clear_orphan_line_refs: bool = False`), `RestoreSongRequest` (`version: int`), `PatternsEdit` (`version: int`, `patterns: list[SavedPattern]`)
    - เพิ่ม explicit response schemas (รักษาชื่อและชนิดฟิลด์ `030` ครบถ้วน): `DashboardSongOut`, `DashboardOut` (`version`, `equipment_version`, `zones_version`, `patterns_version`, `equipment`, `songs`, `roster`, `zones`), `SongReadOut`, `SongSaveOut`, `PublishOut`, `OverviewToggleOut`, `SongMetaOut`, `SongTrashItemOut`, `SongDeleteOut`, `SongRestoreOut`, `PatternsOut`, `SwapHistoryPageOut`, `RowSheetOut`, `SeatPreviewOut`, `AssignOut`, `UnassignOut`, `SwapSeatsOut`, `RosterImportOut`, `SongOrderOut`, `GreenImportOut` (`deleted_song_exists: list[dict] | None = None`)
  - `backend/core/stand/green_import.py::parse_files` — คืน raw `show_code` (`(row["show_code"] or "").strip() or None`) คู่กับ `(sid, order, show_code, sheet)`
  - `backend/services/stand/rehearsal_service.py`:
    - อัปเดต `get_dashboard`: คืน `version` (= `equipment_version`), `equipment_version`, `zones_version`, `patterns_version`; คำนวณ `has_unpublished_changes` แบบ conservative (`DATA-MODEL.md` §6.1: `false` เมื่อไม่มี release; `true` เมื่อ `published_version`, `equipment_version`, `zones_version`, หรือ `layout_updated_at` ขาดหรือไม่ตรงค่าปัจจุบัน); เพิ่ม song metadata (`show_code`, `bpm`, `meter`, `count_in_beats`, `kind`, `order_index`, `release_id`, `is_timeline_persisted`, `updated_at`)
    - อัปเดต `get_song`: read-only! หาก `timeline_meta` มี `schema_version == 1` → compile สดจาก source + dependency ปัจจุบัน (หากเกินเพดานหลัง dependency เปลี่ยน คืน `timeline` + `compiled=None`/`issues` + empty `frames`/`sheet.cues=[]` เพื่อให้แก้ได้); หาก `timeline_meta == {}` → คง legacy `sheet/frames/issues/suggestions` 100% + project `timeline`/`compiled` แบบ pure read-time (`is_timeline_persisted=False`) หรือ `timeline_upgrade_blocker`; คืน `equipment_version`, `zones_version`, `layout_updated_at`, `show_code`, `count_in_beats`
    - อัปเดต `save_song`:
      - หาก `edit.timeline is not None`: บังคับ `settings.STAND_STUDIO_V1_WRITES_ENABLED == True` (มิฉะนั้น `503 ERR-STAND-V1-WRITES-DISABLED`); ตรวจ `validate_timeline_limits` + `validate_timeline_references` (`422`); compile ด้วย `compile_timeline`; ใช้ `project_compiled_to_sheet` เขียน `stand.frames` + `stand.lyric_lines` และเก็บ `timeline_meta` + `count_in_beats` ใน transaction เดียว
      - หาก `edit.timeline is None`: หากเพลงเดิมมี `timeline_meta.get("schema_version") == 1` → **`409 ERR-STAND-TIMELINE-UPGRADED`**; มิฉะนั้นรันเส้นทาง `030` เดิม (`resolve`, `_write_sheet`, ไม่บังคับเพดาน NLE)
      - แก้ `creation_key` collision ใน `song_id == 0`: หาก `existing["deleted_at"] is not None` → **`409 ERR-STAND-DUPLICATE-DRAFT`** (ห้ามคืน deleted song ID)
      - ตรวจ OCC `version` + bump `version`
    - เพิ่ม `patch_song_meta`: ตรวจ OCC `version` + bump `version`, อัปเดต metadata (ไม่เปลี่ยน legacy เป็น v1!), บังคับสัญญา `lyric_line_map` + `clear_orphan_line_refs` (`TIMELINE-SPEC.md` §6 #5 → `422 ERR-STAND-LYRIC-LINE-IN-USE`), apply remapping กับ `line`/`line_no` ใน `timeline_meta` (พร้อม recompile + rewrite `stand.frames`) หรือใน `stand.frames` (legacy) และเขียน `stand.lyric_lines` ใน transaction เดียว
    - เพิ่ม `delete_song`: ตรวจ OCC `version` + bump `version`, ตั้ง `deleted_at = NOW(), updated_by = actor_id, release = NULL, status = 'draft', overview_enabled = FALSE`; หาก `stand.live_state` ของ layout กำลังเปิด `song_id` นี้ → ปิด `is_active = FALSE, song_id = NULL, release_id = NULL, seq = seq + 1, updated_by = actor_id, updated_at = NOW()` ใน transaction เดียว
    - เพิ่ม `list_trashed_songs`: รายการ tombstone `{id, show_code, title, version, deleted_at, deleted_by}` (`deleted_by` จาก `updated_by`)
    - เพิ่ม `restore_song`: ตรวจ OCC `version` บน tombstone + bump `version`, ล้าง `deleted_at = NULL`, revalidate `timeline_meta` (หรือ legacy frames) กับ `layout`/`zones`/`equipment` ปัจจุบัน, คืนเป็น draft (`status='draft', release=NULL`)
    - อัปเดต `publish_song`:
      - คง `?version=N` สำหรับ legacy; สำหรับ v1 บังคับรับ `equipment_version`, `zones_version`, `layout_updated_at` ครบทั้งสาม (`422` หากขาด; เทียบทั้ง 4 ค่ารวม `version` ภายใต้ lock → `409 ERR-STAND-VERSION-CONFLICT` หาก drift)
      - ตรวจ Single-Release Live Lock ภายใต้ lock: หาก `stand.live_state` ของ layout มี `is_active = TRUE AND song_id = $song_id` และไม่ stale (`now() - COALESCE(heartbeat_at, updated_at) <= 120s`) → **`409 ERR-STAND-LIVE-SONG-ACTIVE`**
      - Compile/resolve จาก current inputs: v1 บล็อกเมื่อ `cues` ว่างหรือ `compiled.has_errors` (`BAR_ALIGNMENT_WARNING` ไม่บล็อก), ตรวจ UTF-8 compact JSON ของ release `<= 4 MiB` (`422 ERR-STAND-TIMELINE-LIMIT-EXCEEDED`); legacy ใช้ `030` validation เดิม
      - สร้าง release snapshot: หลัง `STAND_STUDIO_V1_WRITES_ENABLED == True` สร้าง `release_id = str(uuid4())` ใหม่ทุกครั้ง (รวม legacy!), บันทึก `published_version`, `equipment_version`, `zones_version`, `layout_updated_at`, `published_at`, `published_by`, top-level `rows, cols, row_direction, col_direction`, `layout_meta`, `show_code`, `count_in_beats`, `timing_mode` (`integer_beat_v1` หรือ `legacy`), `equipment`, `sheet`, `frames`; หาก fail คง release เดิมไม่แตะต้อง
    - อัปเดต `get_seat_preview`: รองรับ `source: Literal["draft", "published"] = "draft"` (draft = compile v1 จาก current inputs หรืออ่าน legacy; published = อ่านจาก immutable `release` พร้อม `030` fallback, คืน `404` หากไม่มี release)
    - เพิ่ม `get_row_sheet(pool, actor_id, layout_id, source="published")`: คืน `rows` (roster/packing ปัจจุบัน) + `songs` (published ใช้ metadata/equipment/cues ของ release ของแต่ละเพลง พร้อม `030` fallback; draft ใช้ current inputs)
    - เพิ่ม `get_patterns` / `save_patterns`: อ่าน/บันทึก `stand.layouts.saved_patterns` (`<= 64`, ตรวจ/bump `patterns_version` OCC, validate `SavedPattern` seats กับผัง)
    - เพิ่ม `get_swap_history(pool, actor_id, layout_id, limit=50, cursor=None)`: อ่านจาก `stand.swap_batches` + `stand.seat_assignments` แบบ cursor-paginated
    - อัปเดต `import_green_bundle`: บันทึก `show_code` ดิบลง `stand.songs.show_code`, ตรวจ `code` ที่ชนแถว `deleted_at IS NOT NULL` และรายงานใน `deleted_song_exists` (คืน `None` เมื่อไม่มี collision เพื่อคง exact 4-key response เดิม)
  - `backend/routers/stand/rehearsal_router.py`:
    - ใส่ `response_model=` ครบทุก route (`PUT /equipment` ใช้ `response_model=int`; `POST /import-green` ใช้ `response_model=GreenImportOut, response_model_exclude_none=True`)
    - ลงทะเบียน `GET /layouts/{layout}/songs/trash` **ก่อน** `GET /layouts/{layout}/songs/{song:int}`
    - เพิ่ม `PATCH /layouts/{layout}/songs/{song:int}/meta`, `DELETE /layouts/{layout}/songs/{song:int}` (query `version: int`), `POST /layouts/{layout}/songs/{song:int}/restore`, `GET /layouts/{layout}/row-sheet`, `GET/PUT /layouts/{layout}/patterns`, `GET /layouts/{layout}/swap-history`
    - แนบ `enforce_nle_body_limit` และ `check_stand_rate_limit` ตาม `API-SPEC.md` §1 & §6

#### 3. Relevant Canonical Specification References
- [API-SPEC.md](../API-SPEC.md) §1, §3, §4.14 (รวม 030 Compatibility Contract)
- [DATA-MODEL.md](../DATA-MODEL.md) §4.1, §6.1 (Release Snapshot, `030` Fallback, Draft Revisions & Reads, Soft Delete/Restore)
- [TIMELINE-SPEC.md](../TIMELINE-SPEC.md) §3, §6 (#1–#5), §7.1–§7.2
- [IMPORT-AND-MIGRATION.md](../IMPORT-AND-MIGRATION.md) Header
- [DECISIONS.md](../DECISIONS.md) `ADR-016`, `ADR-018`, `ADR-019`

#### 4. Implementation Sequence & Dependencies
- **Depends on:** Subphases `1A`, `1B`, `1C`
1. ขยาย `models/stand/rehearsal_schemas.py` ด้วย request/response models ที่ backward-compatible กับ `030`
2. อัปเดต `core/stand/green_import.py` ให้ส่ง raw `show_code` ออกมา
3. อัปเดต `rehearsal_service.py` ตามลำดับ: `get_dashboard`/`get_song` → `save_song` → `patch_song_meta` → `delete_song`/`trash`/`restore` → `publish_song` → `seat_preview`/`row_sheet` → `patterns`/`swap_history`/`import_green_bundle`
4. อัปเดต `rehearsal_router.py` (route precedence + `response_model=` + body limit + rate limits)
5. เขียน/ขยาย tests ใน `test_stand_rehearsal.py`

#### 5. Required Invariants & Edge Cases
- **030 Typed Compatibility:** ทุก field ใน `frontend/src/services/stand/rehearsal.ts` (`Dashboard`, `SongResponse`, `StudentReviewSheet`) ต้อง parse ตรง 100% จาก response จริงของ FastAPI (รวม `version` เป็น equipment OCC บน dashboard, `issues: list[str]`, `frames: list[dict[str,str]]`, `suggestions: list[dict[str,list[dict]]]`)
- **Pure Read-Time Hydration:** `GET /songs/{song}` บน legacy song ห้ามเขียน DB, คืน `is_timeline_persisted=False` และ deterministic clip IDs `legacy-clip-{song_id}-{i}` เท่ากันทุกครั้ง
- **Strict Upgrade & Oversized Legacy:** เพลงที่มี `timeline_meta.schema_version == 1` แล้วต้องคืน `409 ERR-STAND-TIMELINE-UPGRADED` เมื่อส่ง Legacy `PUT` (`timeline=None`); เพลง `030` ที่เกินเพดาน NLE (เช่น 300 cues หรือ 5,000 beats) คืน `timeline_upgrade_blocker` ใน GET, ปฏิเสธ NLE `PUT` ด้วย `422 ERR-STAND-TIMELINE-LIMIT-EXCEEDED`, แต่ยังคงแก้ไขและ `publish` บนเส้นทาง legacy ได้ครบ 100%
- **Lyric Remapping (`TIMELINE-SPEC.md` §6 #5):** แม้ `len(new_lyrics) == len(old_lyrics)` (เช่น swap `["A","B"] → ["B","A"]`) หากมี cue/lyric block อ้างถึง ต้องส่ง `lyric_line_map` ครบทุกบรรทัดที่ถูกอ้าง (ห้ามสองบรรทัดที่ถูกอ้าง map ไปเลขใหม่เดียวกัน; `null` ใช้ได้เฉพาะเมื่อ `clear_orphan_line_refs=true`; ขาดหรือผิดคืน `422 ERR-STAND-LYRIC-LINE-IN-USE`)
- **v1 Dependency OCC on Publish (`ADR-019`):** แก้โซน (`zones_version` เปลี่ยน) หรืออุปกรณ์ (`equipment_version` เปลี่ยน) หรือ layout direction/labels (`layout_updated_at` เปลี่ยน) โดย `song.version` ไม่เปลี่ยน → `POST .../publish` ด้วย tuple เก่าจาก draft GET ต้องคืน `409 ERR-STAND-VERSION-CONFLICT`
- **Historical `030` Release Fallback (`DATA-MODEL.md` §6.1):** release เก่าที่ไม่มี `layout_meta`, `count_in_beats`, `show_code`, `timing_mode`, `equipment_version`, `zones_version`, `layout_updated_at` ต้องยังอ่านได้ปกติ (`count_in_beats=0`, `show_code=None`, `timing_mode="legacy"`, `blocked_seats=None` ไม่เดาจาก live layout, และ `has_unpublished_changes=True` เตือนให้ตรวจและเผยแพร่ใหม่)
- **Soft Delete & Restore:** `DELETE` ล้าง `release=NULL, status='draft', overview_enabled=FALSE` + ปิด `live_state` ใน tx เดียว; `POST .../restore` กู้คืนเฉพาะ draft (ไม่คืน release เก่า) หลัง revalidate กับ layout/zones/equipment ปัจจุบัน

#### 6. Required Tests (`backend/tests/test_stand_rehearsal.py`)
- Typed `030` response assertions บนทุก endpoint ใน `rehearsal_router.py` (ตรวจ OpenAPI schema ว่าทุก endpoint มี `response_model` และ JSON ตรงกับ `030` types)
- Pure read-time hydration (DB `timeline_meta` ยังคง `{}` หลัง GET) + NLE save → `409 ERR-STAND-TIMELINE-UPGRADED` on legacy PUT
- Oversized legacy song (>256 cues / >4,096 beats): GET คืน `timeline_upgrade_blocker`, NLE PUT คืน `422`, legacy PUT + publish ผ่าน 200
- `PATCH .../meta`: OCC conflict `409`, preserve authoring mode (legacy stays legacy), lyric reorder/shrink/remap/orphan-clear + `422 ERR-STAND-LYRIC-LINE-IN-USE`
- `DELETE` / `songs/trash` / `restore`: OCC `409`, clears `release`/`overview_enabled`/active `live_state`, `creation_key` tombstone collision `409`, restore revalidates draft after zone/seat change
- `publish`: v1 missing dependency params `422`, drifted `equipment_version`/`zones_version`/`layout_updated_at` `409`, `BAR_ALIGNMENT_WARNING` non-blocking, error preserves prior release, release `> 4 MiB` returns `422`, every post-activation publish (including legacy) gets fresh UUIDv4 `release_id`
- `seat-preview?source=draft|published`, `row-sheet?source=published|draft` (including `030` historical release fallback), `patterns` OCC & `> 64` limit, `swap-history` pagination, `import-green` raw `show_code` + tombstone `deleted_song_exists`

#### 7. Verification Commands
```bash
docker compose -f docker-compose.test.yml run --rm test_runner pytest \
  tests/test_stand_rehearsal.py tests/test_stand_timeline_compiler.py tests/test_stand_boundary.py
```

#### 8. Acceptance Criteria
- ทุก endpoint ใน `rehearsal_router.py` มี explicit `response_model=`
- `test_stand_rehearsal.py` เดิมทั้งหมดยังคงเขียว 100% (รวม exact 4-key contract ของ `import-green` เมื่อไม่มี collision)
- ข้อกำหนด Findings `#6`, `#8`, `#9`, `#12`, `#13`, `#14` ฝั่ง persistence/API ผ่านครบทุกเคส

#### 9. Compatibility & Rollback Considerations
- ขณะ `STAND_STUDIO_V1_WRITES_ENABLED=False` (Expand phase): `PUT /songs` ที่มี `timeline != None` และ `PUT /patterns` ถูกปฏิเสธด้วย `503`, ส่วน legacy `PUT /songs` และ `POST /publish` ยังทำงานแบบ `030`-compatible ได้เต็มที่
- หลังเปิด flag (`True`): ทุก publish ทั้ง NLE และ legacy สร้าง UUIDv4 `release_id` ใหม่เสมอ

#### 10. Explicit Out-of-Scope
- Live Sync endpoints & Student Review hardening → **Subphase `1E`**
- Frontend UI consumers (`SongbookView`, `StandStudioView`, `GalleryView`, `BadgesView`) → **Phases 2–5**

#### 11. Recommended Git Checkpoint
`feat(stand): implement 030-compatible rehearsal/studio APIs, OCC publish, lyric remap, trash/restore, and patterns`

#### 12. Stop Conditions Requiring Architectural Clarification
- หากพบ consumer ใดใน `frontend/src/views/stand/**` ที่คาดหวัง field หรือ HTTP status ของ `030` ต่างจากที่ระบุใน `API-SPEC.md` §4.14 (ตรวจแล้วไม่พบ แต่หากพบระหว่าง implement ให้หยุดและบันทึกก่อนแก้)

---

### Subphase 1E — Release-Pinned Live Sync Contracts & Hardened Student Review Authorization

#### 1. Objective and Scope
ปิดสัญญา Live Conductor backend (`GET/PUT /live`, `POST /live/heartbeat`, `GET /songs/{song}/release`) และยกระดับความปลอดภัยของ Student Review (`GET /review/{slug}` zero-seat `403`, `GET /review/{slug}/live?layout_id=` layout-scoped, `GET /review/{slug}/{song:int}` strict `overview=true` allowlist + `release_id` + `030` fallback)

#### 2. Exact Files & Existing Functions
- **Reuse:**
  - `backend/services/stand/_common.py::acquire_layout_write_lock`
  - `backend/core/stand/rehearsal.py::{seat_label, seat_equipment_summary, seat_sheet}`
  - `backend/routers/stand/_common.py::{ensure_user, stand_map_err, check_stand_rate_limit, enforce_nle_body_limit}`
- **Modify:**
  - `backend/models/stand/rehearsal_schemas.py` — เพิ่ม schemas: `LiveStateOut`, `LiveUpdateRequest`, `LiveHeartbeatRequest`, `LiveHeartbeatOut`, `PublishedReleaseOut`, `StudentReviewHomeOut`, `StudentReviewSheetOut`, `StudentOverviewOut` (explicit allowlist เท่านั้น!), `StudentLivePollStateOut`, `StudentLivePollMapOut`
  - `backend/services/stand/rehearsal_service.py`:
    - เพิ่ม `get_published_release(pool, actor_id, layout_id, song_id)`: อ่านจาก immutable `stand.songs.release` snapshot เดียว (ตรวจ `STAND_VIEW`, active layout/song ownership, และ `release_id` เป็น valid UUIDv4; ไม่มี release ที่ใช้ได้คืน `404 ERR-STAND-SONG-NOT-FOUND`; ห้ามประกอบจาก draft)
    - เพิ่ม `get_live_state(pool, actor_id, layout_id)`: คืน default inactive `{is_active: False, is_stale: False, seq: 0, song_id: None, release_id: None, frame_index: 0, mode: "manual", controller_id: None, controller_name: None}` เมื่อยังไม่มีแถว; คำนวณ `is_stale = bool(is_active and (now - (heartbeat_at or updated_at)) > LIVE_STALE_SECONDS)`
    - เพิ่ม `put_live_state(pool, actor_id, layout_id, req)`:
      - บังคับ `STAND_STUDIO_V1_WRITES_ENABLED == True`
      - ใช้ `acquire_layout_write_lock(..., "STAND_LIVE")` (ล็อก `project → layout`), จากนั้นล็อก `stand.live_state ... FOR UPDATE` (upsert ถ้ายังไม่มี)
      - ตรวจ `expected_seq == current_seq` (`409 ERR-STAND-LIVE-SEQ-CONFLICT`)
      - ตรวจ controller: หาก `is_active and not is_stale and updated_by != actor_id and not req.takeover` → `409 ERR-STAND-LIVE-CONTROLLED-BY-OTHER`
      - กรณี start/cue/switch (`req.is_active == True`): ตรวจ `req.song_id` เป็นเพลง active ของ `layout_id` เดียวกัน (`song.layout_id == layout_id`, ปฏิเสธ `layout_id IS NULL` ด้วย `422 ERR-STAND-LIVE-INVALID`), มี `release` ที่มี valid UUIDv4 `release_id == req.expected_release_id` (`409 ERR-STAND-LIVE-RELEASE-MISMATCH`), และ `0 <= req.frame_index < len(release["frames"])` (`422 ERR-STAND-LIVE-INVALID`); อัปเดต `song_id, release_id, frame_index, is_active=True, mode, seq=seq+1, heartbeat_at=NOW(), updated_by=actor_id, updated_at=NOW()`
      - กรณี stop (`req.is_active == False`): ตรวจ `req.expected_release_id == current.release_id` (`None` ได้เฉพาะเมื่อ live row ยังว่าง/inactive; ไม่ตรงคืน `409 ERR-STAND-LIVE-RELEASE-MISMATCH`); ล้าง `is_active=False, song_id=None, release_id=None, frame_index=0, seq=seq+1, updated_by=actor_id, updated_at=NOW()`
    - เพิ่ม `post_live_heartbeat(pool, actor_id, layout_id, req)`:
      - บังคับ `STAND_STUDIO_V1_WRITES_ENABLED == True`
      - ภายใต้ lock order เดียวกัน (`project → layout → live_state → song`): ตรวจ active, `updated_by == actor_id`, `req.expected_seq == live.seq`, และ `req.expected_release_id == live.release_id == song.release->>'release_id'`
      - หากตัวใดไม่ตรง → คืน `409` (`ERR-STAND-LIVE-CONTROLLED-BY-OTHER` / `ERR-STAND-LIVE-SEQ-CONFLICT` / `ERR-STAND-LIVE-RELEASE-MISMATCH`) **โดยไม่แก้ `heartbeat_at`**
      - หากผ่าน → อัปเดตเฉพาะ `heartbeat_at = NOW()` และ **คง `seq` เดิม**
    - อัปเกรด `get_student_review`:
      - หาก `not seats` (zero active seat ในโปรเจกต์) → **`403 ERR-STAND-FORBIDDEN`** (ห้ามคืน `200` หรือเผย `project.name`)
      - คืน `release_id` ในรายการ `songs` ของ home และใน `seat_sheet` (`release_id`, `layout_id`, `my_seat_key`, `seat_label`, `count_in_beats`, `timing_mode`) พร้อม `030` historical release fallback
      - เมื่อ `overview=True`: สร้าง dict จาก **explicit allowlist เท่านั้น**: `{release_id, published_version, rows, cols, row_direction, col_direction, frames, my_seat}` (ห้าม filter แบบ blacklist)
    - เพิ่ม `get_student_live_poll(pool, actor_id, slug, layout_id: int | None = None)`:
      - `conn.transaction(isolation="repeatable_read", readonly=True)` ใช้ project/lifecycle/window + active-seat auth เดียวกับ `get_student_review`
      - ถ้า `not seats` → `403 ERR-STAND-FORBIDDEN`
      - ถ้าระบุ `layout_id` ที่นักเรียนไม่มี active seat → `403 ERR-STAND-FORBIDDEN`; คืน `StudentLivePollStateOut` (`layout_id, my_seat_key, is_active, is_stale, song_id, release_id, frame_index, seq`)
      - ถ้าไม่ระบุ `layout_id` → คืน `{layouts: {<layout_id>: StudentLivePollStateOut}}` เฉพาะผังที่นักเรียนมีที่นั่ง active เท่านั้น
  - `backend/routers/stand/rehearsal_router.py`:
    - เพิ่ม `GET /layouts/{layout}/live`, `PUT /layouts/{layout}/live` (`180/min/user/layout`), `POST /layouts/{layout}/live/heartbeat` (`180/min/user/layout`), `GET /layouts/{layout}/songs/{song:int}/release` (`Cache-Control: private, no-store`)
    - ลงทะเบียน **`@router.get("/review/{slug}/live")`** (`60/min/user`, `Cache-Control: private, no-store`) **ก่อน** `@router.get("/review/{slug}/{song:int}")` (`120/min/user`) เสมอ!
- **Create:**
  - `backend/tests/test_stand_live.py` — HTTP + DB tests สำหรับ Live Sync, Heartbeat, Published Snapshot, Student Live Poll, Zero-Seat `403`, Overview Allowlist & Rate Limits

#### 3. Relevant Canonical Specification References
- [API-SPEC.md](../API-SPEC.md) §3, §4.9, §4.14, §5.1–§5.2, §6
- [DATA-MODEL.md](../DATA-MODEL.md) §6.1, §7.4, §13 (#7)
- [ARCHITECTURE.md](../ARCHITECTURE.md) §5
- [DECISIONS.md](../DECISIONS.md) `ADR-017`, `ADR-018` (#1, #5, #6, #7), `ADR-019`

#### 4. Implementation Sequence & Dependencies
- **Depends on:** Subphases `1C`, `1D`
1. เพิ่ม Live & Student Review Pydantic response/request models ใน `rehearsal_schemas.py`
2. Implement `get_published_release`, `get_live_state`, `put_live_state`, `post_live_heartbeat` ใน `rehearsal_service.py`
3. อัปเกรด `get_student_review` และเพิ่ม `get_student_live_poll` ใน `rehearsal_service.py`
4. ลงทะเบียน routes ใน `rehearsal_router.py` โดยตรวจ route precedence (`/review/{slug}/live` ก่อน `/review/{slug}/{song:int}`), `Cache-Control: private, no-store`, body limits และ rate limits
5. เขียน `test_stand_live.py` และอัปเดต `test_stand_rehearsal.py`

#### 5. Required Invariants & Edge Cases
- **Route Precedence:** `GET /api/v1/stand/review/green/live` ต้อง match handler `review_live` เสมอ ห้ามตกไป `{song:int}` แล้วคืน `422`
- **Heartbeat Both Tokens Checked:** ผู้กำกับคนเดิมส่ง heartbeat ด้วย `expected_seq` ผิด หรือ `expected_release_id` ผิด → คืน `409` และ `heartbeat_at` ใน DB ไม่เปลี่ยน; heartbeat ที่ถูกอัปเดต `heartbeat_at` โดย **`seq` เท่าเดิม**
- **Published Snapshot Independence:** แก้ draft ของเพลงที่เผยแพร่แล้ว (`PUT /songs/{song}`) → `GET /layouts/{layout}/songs/{song}/release` ยังคงคืน `release_id`, `sheet`, `frames` ของฉบับเผยแพร่เดิม (ไม่ปน draft)
- **Layout-Bound Live v1:** เพลงที่ `layout_id IS NULL` (`choreography`) หรืออยู่คนละ layout → `PUT /live` ปฏิเสธด้วย `422 ERR-STAND-LIVE-INVALID`
- **Zero-Seat Anti-Leak:** นักเรียนที่ล็อกอินแล้วแต่ไม่มี active seat ในโปรเจกต์เรียก `GET /review/{slug}` หรือ `GET /review/{slug}/live` → `403 ERR-STAND-FORBIDDEN` และ response body ไม่มี `project.name`
- **Overview Strict Allowlist:** `GET /review/{slug}/{song}?overview=true` คืนเฉพาะ 8 keys `{release_id, published_version, rows, cols, row_direction, col_direction, frames, my_seat}` — ไม่มี `sheet`, `equipment`, `moves`, `targets`, roster, หรือ draft; เมื่อสตาฟปิด `overview_enabled=false` คืน `403` ทันที
- **Multi-Layout Student Live:** นักเรียนที่มีที่นั่งใน 2 ผังเรียก `?layout_id=A` ได้เฉพาะผัง A, เรียก `?layout_id=C` (ไม่มีที่นั่ง) ได้ `403`, เรียกไม่ระบุ `layout_id` ได้ map เฉพาะ `{A, B}`

#### 6. Required Tests (`backend/tests/test_stand_live.py`)
- Conductor lifecycle: default inactive `GET /live`, `GET .../release` (after draft edit still returns published snapshot), start/cue/mode/stop `PUT /live`, `409` on `expected_seq` / `expected_release_id` / `CONTROLLED_BY_OTHER`, `takeover=True`, `422` on out-of-range `frame_index` or `layout_id IS NULL` song
- Heartbeat: preserves `seq`, updates `heartbeat_at`, rejects same actor with wrong `expected_seq` or wrong `expected_release_id` without changing `heartbeat_at`
- Single-release live lock: `POST .../publish` returns `409 ERR-STAND-LIVE-SONG-ACTIVE` while non-stale active, succeeds after stop or after stale (>120s)
- Student review hardening: zero-seat `403` without `project.name`, overview strict 8-key allowlist & immediate revocation, `030` historical release read fallback, multi-layout `/review/{slug}/live`, seat swap/unassignment reflected in `my_seat_key` / `403`, route precedence `/review/{slug}/live` vs `/review/{slug}/{song:int}`
- Rate limits: conductor `180/min/user/layout` (allow burst within limit, `429 ERR-STAND-RATE-LIMITED` above), student live poll `60/min/user`

#### 7. Verification Commands
```bash
docker compose -f docker-compose.test.yml run --rm test_runner pytest \
  tests/test_stand_live.py tests/test_stand_rehearsal.py tests/test_stand_boundary.py
```

#### 8. Acceptance Criteria
- ทุก Live & Student Review tests ผ่าน 100% พร้อม DB-state assertions (`stand.live_state.seq`, `heartbeat_at`, `release_id`)
- `designer` และ `staff` คุม live ได้ตาม Role × Lifecycle matrix (`lockdown` อนุญาต `staff` คุม live; `showcase` เฉพาะ `head`/`system_admin`)

#### 9. Compatibility & Rollback Considerations
- Live write routes (`PUT /live`, `POST /live/heartbeat`) ปิดด้วย `STAND_STUDIO_V1_WRITES_ENABLED=False` ระหว่าง Expand phase (`503`)
- `GET /review/{slug}` (สำหรับนักเรียนที่มีที่นั่ง) และ `GET /review/{slug}/{song}` รักษา field เดิมทั้งหมดของ `030` `SeatReview.vue` (เพิ่ม `release_id`, `layout_id`, `my_seat_key`, `seat_label`, `count_in_beats`, `timing_mode` แบบ additive)

#### 10. Explicit Out-of-Scope
- `LiveConductorView.vue` และ Student Live Polling UI ใน `SeatReview.vue` → **Phase 5**
- Project-wide `choreography` (`layout_id IS NULL`) Live → **Deferred (`ROADMAP.md` §4)**

#### 11. Recommended Git Checkpoint
`feat(stand): add release-pinned live sync contracts and harden student review authorization`

#### 12. Stop Conditions Requiring Architectural Clarification
- หากพบว่ามี test/UI เดิมใดพึ่งพาพฤติกรรม `GET /review/{slug}` คืน `200` สำหรับผู้ใช้ที่ไม่มีที่นั่ง (ตรวจ `test_stand_rehearsal.py` และ `e2e/stand-review.spec.ts` แล้ว — ไม่พบ; `SeatReview.vue:197` มี empty-seat box ซึ่งเมื่อได้ `403` จะแสดง error alert แทนอย่างปลอดภัย)

---

### Subphase 1F — Early Frontend Cache Security Patch (`Phase 1 Rollout Prerequisite`, Finding `#2`)

#### 1. Objective and Scope
ปิดช่องโหว่แคชรั่วข้ามบัญชีและสิทธิ์ค้างหลัง `lockdown`/ถอดที่นั่งใน `SeatReview.vue` และ `stores/auth.ts` **ก่อนหรือพร้อมการเปิดใช้งาน Phase 1** โดยไม่แตะ UI อื่นของ Phase 2–5

#### 2. Exact Files & Existing Functions
- **Reuse:**
  - `frontend/src/stores/auth.ts::{useAuthStore, setUser, ssoLogin, bootstrap, loadMe, logout}`
  - `frontend/src/services/stand/api.ts::StandApiError` (`err.status === undefined` สำหรับ Network Error)
  - `frontend/src/services/stand/rehearsal.ts::{fetchStudentReviewHome, fetchStudentReviewSong, fetchStudentReviewOverview}`
- **Create:**
  - `frontend/src/services/stand/reviewCache.ts` (อยู่ใน `src/services/stand/**` ซึ่งอยู่ใต้ ESLint `stand/import-boundary` แล้ว) —
    - `REVIEW_CACHE_TTL_MS = 12 * 60 * 60 * 1000` (`12h`)
    - `ACTIVE_USER_KEY = 'stand:active-user-id'`
    - `purgeLegacyReviewV1Keys()` — ลบทุกคีย์ขึ้นต้น `stand:review:v1:`
    - `purgeAllStandClientCaches()` — ลบทุกคีย์ขึ้นต้น `stand:review:`, `stand:studio:draft:`, และ `stand:active-user-id`
    - `syncActiveStandUser(userId: number | null)` — ล้าง `v1` เสมอ; หาก `userId == null` หรือ `localStorage.getItem(ACTIVE_USER_KEY) !== String(userId)` ให้ `purgeAllStandClientCaches()` แล้วตั้ง `ACTIVE_USER_KEY` ใหม่ (เมื่อ `userId != null`)
    - `reviewCacheKey(userId: number, slug: string, suffix: string)` → `stand:review:v2:u${userId}:${slug}:${suffix}`
    - `writeReviewCache(userId, slug, suffix, value, now = Date.now())` → บันทึก `{ savedAt: now, expiresAt: now + REVIEW_CACHE_TTL_MS, value }`
    - `readReviewCache<T>(userId, slug, suffix, now = Date.now())` → หากหมดอายุ (`now > expiresAt`) หรือ JSON เสียหาย ลบคีย์นั้นทันทีและคืน `null`
    - `purgeProjectReviewCache(userId, slug)` — ลบทุกคีย์ของ `stand:review:v2:u${userId}:${slug}:*`
    - `isCacheFallbackAllowed(err: unknown): boolean` — `true` เฉพาะ Network Error (`status === undefined`) หรือ `5xx` (`status >= 500`)
    - `isTerminalAuthError(err: unknown): boolean` — `true` เมื่อ `status === 401 || status === 403 || status === 404`
  - `frontend/src/__tests__/standReviewCache.spec.ts` — Vitest unit tests ครอบทุก cache helper + `useAuthStore` logout/switch + `SeatReview` expiry/revocation/delayed-response logic
- **Modify:**
  - `frontend/src/stores/auth.ts`:
    - `setUser(u)`: เรียก `syncActiveStandUser(u?.id ?? null)` ทันทีเมื่อ user เปลี่ยน (ครอบคลุม `ssoLogin`, `bootstrap`, `loadMe` และ account switch บนเครื่องใช้ร่วม)
    - `logout()`: เรียก `purgeAllStandClientCaches()` เพิ่มจาก `pixelstand:v2:*` ในบล็อก `finally`
  - `frontend/src/views/stand/SeatReview.vue`:
    - นำเข้า `useAuthStore` และ helpers จาก `@/services/stand/reviewCache`
    - เรียก `purgeLegacyReviewV1Keys()` และ `syncActiveStandUser(authStore.user?.id ?? null)` ตอนเปิดหน้า
    - แยก helper `clearReviewState(purgeSlugCache: boolean)` ที่หยุด `stop()`, ล้าง `home`, `sheet`, `overview`, `offlineNotice`, `cacheExpiresAt` และล้าง project cache เมื่อ `purgeSlugCache=true`
    - ผูก in-flight request guard กับ `(gen, reqUserId, reqSlug)`: ทุก `await` ใน `open()`, `toggleOverview()`, และ `revalidate()` ต้องตรวจ `gen !== generation || authStore.user?.id !== reqUserId || slug.value !== reqSlug` ก่อนเขียน state หรือ `localStorage`
    - Error handling:
      - `isTerminalAuthError(e)` (`401`/`403`/`404`) → เรียก `clearReviewState(true)` ทันที + แสดง `error` (ห้าม fallback แคช!)
      - `isCacheFallbackAllowed(e)` (Network Error/`5xx`) → อ่าน `readReviewCache` (ตรวจ `expiresAt`); หาก valid แสดง `offlineNotice` และเก็บ `cacheExpiresAt`; หากหมดอายุ/ไม่มี → `clearReviewState(true)` + แสดง `error`
      - `4xx` อื่น (เช่น `429`) → ไม่ fallback แคชเงียบๆ และไม่ทำลาย state ที่ยัง valid เว้นแต่เป็น terminal auth error
    - Hard TTL enforcement ระหว่างเปิดค้าง/เล่น: ตรวจ `cacheExpiresAt` ทุกครั้งใน `play()` tick และ timer ตรวจสอบ TTL → เมื่อหมดอายุเรียก `clearReviewState(true)` ทันที
    - Online revalidation: ผูก listener `visibilitychange` (เมื่อ `document.visibilityState === 'visible'`), `window` `'online'`, และ `setInterval(..., 60_000)` (เฉพาะเมื่อ `navigator.onLine`) เพื่อ revalidate `fetchStudentReviewHome` (และ active song + overview ถ้าเปิดอยู่) — หากได้ `401/403/404` ล้าง state + cache + หยุดเล่นทันที; หาก `overview_enabled` เปลี่ยนเป็น `false` ล้าง `overview` ทันที; ทำความสะอาด listener/interval ใน `onBeforeUnmount`
    - Watch `() => authStore.user?.id`: หากบัญชีเปลี่ยนหรือ logout → `generation++`, `clearReviewState(false)`, และโหลดใหม่เมื่อมี `userId` ใหม่
  - `frontend/e2e/stand-review.spec.ts`: เพิ่ม Playwright tests สำหรับ cache security gate (legacy `v1` purge, shared-device user switch, `403` lockdown clearing cache+UI+playback, `12h` TTL expiry while open, delayed response discarded after user switch/logout)

#### 3. Relevant Canonical Specification References
- [ARCHITECTURE.md](../ARCHITECTURE.md) §6 (Offline Scope & Cache Revocation)
- [API-SPEC.md](../API-SPEC.md) §6 (Student review caching)
- [ROADMAP.md](../ROADMAP.md) Phase 1 Rollout Prerequisite & Acceptance Gate
- [DECISIONS.md](../DECISIONS.md) `ADR-017`, `ADR-018` (#6), `ADR-019`

#### 4. Implementation Sequence & Dependencies
- **Depends on:** สามารถพัฒนาขนานหลัง `1A` และ **ต้อง ship พร้อมหรือก่อนเปิดใช้งาน Backend Phase 1 (`1G`)**
1. สร้าง `frontend/src/services/stand/reviewCache.ts` + unit tests ใน `standReviewCache.spec.ts`
2. อัปเดต `frontend/src/stores/auth.ts` ให้เรียก `syncActiveStandUser` และ `purgeAllStandClientCaches`
3. อัปเดต `frontend/src/views/stand/SeatReview.vue` ด้วย `v2` user-scoped cache, Hard TTL, error classification, in-flight identity guard, และ online revalidation
4. เพิ่ม Playwright cache security scenarios ใน `frontend/e2e/stand-review.spec.ts`
5. รัน 4 Frontend Gates + Playwright E2E

#### 5. Required Invariants & Edge Cases
- **No Unscoped Keys:** ห้ามเขียน `stand:review:*` เมื่อ `authStore.user?.id` เป็น `null`/`undefined`
- **Legacy Key Purge:** หากใน `localStorage` มี `stand:review:v1:green:home` ค้างอยู่จากเวอร์ชัน `030` ต้องถูกลบทิ้งทันทีตอน boot/mount
- **Delayed In-Flight Response:** User A เปิดเพลง (request ค้าง 500ms) → User A logout หรือ User B login → response ของ User A กลับมาทีหลัง → ต้องถูกทิ้ง ไม่แสดงบนจอ User B และไม่ถูกเขียนลง `localStorage`
- **TTL Expiry While Playing:** เปิดเล่น (`play()`) จาก Warm-Cache ที่กำลังจะครบ `12h` → ทันทีที่ข้าม `expiresAt` playback หยุด, `home`/`sheet`/`overview` หายจาก DOM, และคีย์ `localStorage` ถูกลบ
- **Terminal `401`/`403`/`404` vs Network Error:** `403` lockdown หรือ `404` project deleted ต้อง **ล้าง** cache + state + หยุดเล่นทันที (ห้ามตกไปแสดง Warm-Cache!); Network Error (`status === undefined`) หรือ `503` ใช้ Warm-Cache ได้เฉพาะที่ยังไม่เกิน `12h`
- **Open-Tab Online Revalidation (Practice Mode):** แท็บเปิดค้างอยู่แล้วสตาฟสลับ `lockdown` หรือปิด `overview_enabled` → เมื่อกลับมาที่แท็บ (`visibilitychange`) หรือครบ `60s` online recheck → `403` ล้างทุกอย่าง / `overview_enabled=false` ปิดภาพเต็มทันที

#### 6. Required Tests
- **Vitest (`frontend/src/__tests__/standReviewCache.spec.ts`):**
  1. Legacy `stand:review:v1:*` purge on init
  2. `v2:u{userId}` key isolation & shared-device account switch clearing previous user's `stand:review:*` and `stand:studio:draft:*`
  3. `authStore.logout()` purges `pixelstand:v2:*`, `stand:review:*`, `stand:studio:draft:*`, `stand:active-user-id`
  4. `12h` Hard TTL expiration (boundary `expiresAt - 1` valid, `expiresAt + 1` purged and returns `null`)
  5. Error classifier: `undefined` and `500`/`503` allow fallback; `401`/`403`/`404` return terminal denial
- **Playwright (`frontend/e2e/stand-review.spec.ts`):**
  1. Legacy `v1` key present before navigation → purged after load, new cache written under `stand:review:v2:u{id}:*`
  2. Shared-device switch (User 1 loads song → switch to User 2) → User 1 cache purged, User 2 never sees User 1 cues
  3. Terminal `403` (e.g., lockdown on reload or open-tab revalidation via `visibilitychange`/clock tick) → clears `localStorage`, clears `home`/`sheet`/`overview`, stops playback
  4. `12h` expiry while tab open (`page.clock`) → clears state/storage and stops playback
  5. Delayed in-flight response (route held until after logout/account switch) → discarded cleanly, zero leakage into UI or `localStorage`

#### 7. Verification Commands
```bash
cd frontend && npm run type-check && npm run lint && npm run test:unit && npm run build && npm run test:e2e -- stand-review.spec.ts
```

#### 8. Acceptance Criteria
- ผ่านครบ 4 Frontend Gates (`type-check`, `lint`, `test:unit`, `build`) + Playwright `stand-review.spec.ts`
- ESLint `stand/import-boundary` ไม่แจ้ง error และไม่ละเมิด `SEP-5`
- ไม่มี `any` ในโค้ด TypeScript ที่เพิ่ม/แก้

#### 9. Compatibility & Rollback Considerations
- ทำงานได้ทั้งกับ Backend `030` (ก่อน rollout) และ Backend `031` (หลัง rollout) เพราะไม่พึ่งพา endpoint ใหม่ใดๆ ของ `031` → สามารถ deploy frontend cache patch นำหน้า backend `031` ได้อย่างปลอดภัย
- การลบคีย์ `stand:review:v1:*` ไม่กระทบผู้ใช้ออนไลน์ (โหลดใหม่จาก API ทันที) และปิดความเสี่ยงข้อมูลค้างจากเวอร์ชันเดิม

#### 10. Explicit Out-of-Scope
- Student Live Polling (`GET /review/{slug}/live`) และ Phase 5 open-overview recheck ระหว่างตามคิวสด → **Phase 5**
- Studio Crash-Recovery Draft UI (`StandStudioView`) → **Phase 3** (แต่ `auth.ts` ล้าง prefix `stand:studio:draft:*` รองรับไว้ล่วงหน้าแล้ว)

#### 11. Recommended Git Checkpoint
`fix(stand): ship Phase 1 cache security patch for SeatReview and auth store`

#### 12. Stop Conditions Requiring Architectural Clarification
- หากพบว่า `router/index.ts` redirect ผู้ใช้ที่ offline (`stand-review` route ใช้ `meta.requiresAuth: true` ต่างจาก Pixel `viewer` ที่ `router/index.ts:247` จับ offline network error) — หมายเหตุ: `ADR-017` กำหนดชัดเจนว่า `SeatReview` รองรับเฉพาะ **Warm-Cache / In-Session** (ไม่รองรับ Cold Reload ขณะไร้เน็ต) จึงไม่แก้ `router/index.ts` ใน Phase 1

---

### Subphase 1G — Seeded PostgreSQL `030 → 031` Upgrade, Real DB Concurrency, Synthetic Green & Real-Backend Browser Gate

#### 1. Objective and Scope
สร้างและรันชุดทดสอบบูรณาการขั้นสุดท้ายของ Phase 1 บน PostgreSQL จริงและ FastAPI `031` backend จริงร่วมกับ shipped `030` frontend เพื่อปิดทุก Phase 1 Acceptance Gate ใน `ROADMAP.md` และ `ADR-019` (พิสูจน์ว่าไม่มี mock blind spot)

#### 2. Exact Files & Existing Functions
- **Reuse:**
  - `backend/core/migrations.py::{_discover_migrations, run_migrations}`
  - `backend/core/stand/rollout.py::{repair_release_ids, verify_release_ids, verify_031_activation_ready}`
  - `backend/tests/conftest.py::{test_db_url, db_pool, client, admin, designer, staff, student}`
  - `backend/routers/auth_router.py::test_session` (`ENV=test`)
- **Create:**
  - `backend/tests/test_stand_migration_031.py` — Seeded PostgreSQL `030 → 031` upgrade, Expand overlap `030` publish, idempotent double repair, activation fencing, post-activation fresh UUIDv4 on all publishes (including legacy), compatible rollback checks
  - `backend/tests/test_stand_concurrency.py` — Real asyncpg multi-connection concurrency tests (`asyncio.gather`)
  - `frontend/e2e/stand-real-backend.spec.ts` — Playwright real-backend compatibility & cache security suite (รันเมื่อกำหนด `STAND_REAL_BACKEND_URL`)
- **Modify:**
  - `backend/tests/test_stand_rehearsal.py` — เพิ่ม always-run **synthetic Green 10×15 compatibility fixture** (multi-song, raw `show_code`, `movement_confirmed=False`, distinct signals on identical `targets`, drag-reorder preserving `order_index` independently of `show_code`, soft-deleted song collision `deleted_song_exists`)

#### 3. Relevant Canonical Specification References
- [ROADMAP.md](../ROADMAP.md) Phase 1 Acceptance Gate & Verification Commands
- [ARCHITECTURE.md](../ARCHITECTURE.md) §8, §10
- [DECISIONS.md](../DECISIONS.md) `ADR-019`
- [architecture-review-resolution.md](architecture-review-resolution.md) §3

#### 4. Implementation Sequence & Dependencies
- **Depends on:** Subphases `1A`–`1F` ผ่านครบทั้งหมด
1. สร้าง `backend/tests/test_stand_migration_031.py` (สร้าง DB ชั่วคราวแยก, รัน migrations `001`..`030` เท่านั้น → seed ข้อมูลจริง → apply `031` → rerun `run_migrations` → simulate `030` publish ขณะ flag off → pause writes → รัน `repair_release_ids` 2 รอบ → ทดสอบ activation gate fail/pass → activate → publish ใหม่ทั้ง NLE/legacy → ตรวจ rollback invariant → drop DB)
2. สร้าง `backend/tests/test_stand_concurrency.py` (ใช้ `db_pool` หลาย connection พร้อมกันจริง)
3. เพิ่ม synthetic Green 10×15 fixture ใน `test_stand_rehearsal.py`
4. สร้าง `frontend/e2e/stand-real-backend.spec.ts` สำหรับรัน shipped `030` frontend (`StandView`, `SongbookView`, `SeatReview`) กับ real `031` FastAPI backend
5. รันชุด Verification Commands ครบทั้งหมด (Backend + Frontend + Real-Backend Browser Gate)

#### 5. Required Invariants & Edge Cases
- **Seeded `030 → 031` Upgrade:**
  - DB เริ่มที่ `030` มี draft song, published `030` release (ไม่มี `release_id` / ไม่มี `layout_meta`), roster, active seat assignments, zones, equipment
  - หลัง `031` expand ด้วย `STAND_STUDIO_V1_WRITES_ENABLED=False`: legacy `030` publish ยังทำงานได้ (overwrite release JSON แบบไม่มี `release_id`), `031`-only NLE/Live writes ถูกปฏิเสธ
  - Activation gate ปฏิเสธเมื่อ `active_legacy_writers > 0` หรือมี release ที่ไม่มี valid unique `release_id`
  - หลัง pause (`STAND_WRITES_PAUSED=True`) + รัน `repair_release_ids` **สองรอบ**: รอบแรกเติม UUIDv4 ครบทุก non-null release; รอบสอง **UUIDv4 ไม่เปลี่ยน**, และ `sheet`, `frames`, `equipment`, draft frames, seat assignments, roster ไม่เปลี่ยนแปลงแม้แต่ตัวเดียว
  - หลัง activate (`STAND_STUDIO_V1_WRITES_ENABLED=True`) + resume: ทุก publish (ทั้ง NLE และ legacy) ได้ UUIDv4 `release_id` ใหม่เสมอ; ตรวจว่า rollback target หลัง activation ยังคงบังคับ `031` writer contract (และ `409 ERR-STAND-TIMELINE-UPGRADED` กับเพลง v1)
- **Real DB Concurrency (Zero Deadlocks, Exact Serialization):**
  1. First live activation (`PUT /live`) แข่งกับ `publish_song` → ตัวใดตัวหนึ่งชนะแบบ atomic, ห้ามเกิด active live ที่ `release_id != song.release->>'release_id'`
  2. Stale takeover / heartbeat แข่งกับ `publish_song` → ไม่เกิด release mismatch หรือ revive release เก่า
  3. `update_zone` / `delete_zone` แข่งกับ `save_song` (v1 อ้างโซนนั้น) → ไม่มี dangling `zone_id` ใน `timeline_meta` และไม่มี deadlock
  4. Reviewed dependency drift (`save_equipment` / `update_zone` / `update_layout`) แข่งกับ v1 `publish_song` → ตัวที่แพ้ได้ `409 ERR-STAND-VERSION-CONFLICT`
  5. `update_project(lifecycle='lockdown')` แข่งกับ `staff` write (`save_song`/`save_equipment`) → serialize ตาม `project → layout → child` lock order (ไม่มี deadlock; write หลัง transition ได้ `403`, write ก่อน transition ตรวจตามสถานะก่อนเปลี่ยน)
  6. Same-actor heartbeat ผิด `expected_seq` หรือผิด `expected_release_id` → `409` โดย `heartbeat_at` ไม่เปลี่ยน; และ `GET .../release` ยังคืน published cues เดิมหลังแก้ draft
- **Real-Backend Browser Gate:**
  - ใช้ `ENV=test` backend จริงต่อกับ `test_db` (`postgres:16-alpine`), mint session ผ่าน `POST /api/v1/auth/test-session` (ไม่ mock API ของ `/api/v1/stand/**`!)
  - พิสูจน์จริงว่า shipped `030` frontend โหลด dashboard (`StandView`), สร้าง/บันทึกอุปกรณ์ (`PUT /equipment`), สร้าง/แก้/บันทึก/เผยแพร่เพลง (`SongbookView`), และนักเรียนเปิดทบทวน (`SeatReview`) + cache security (switch user, `403` lockdown revocation, `v1` purge) ทำงานกับ FastAPI `031` response จริงได้ 100%

#### 6. Required Tests
- `backend/tests/test_stand_migration_031.py` (seeded `030 → 031`, idempotent rerun, mixed-version `030` publish, double repair, activation fence, post-activation UUIDv4 on legacy+v1, rollback contract)
- `backend/tests/test_stand_concurrency.py` (6 real PostgreSQL concurrency scenarios)
- `backend/tests/test_stand_rehearsal.py` (always-run synthetic Green 10×15 fixture + optional `STAND_GREEN_TEST_DATA` pilot)
- `frontend/e2e/stand-real-backend.spec.ts` (real-backend shipped-030 frontend + cache security browser suite)

#### 7. Verification Commands
ดูรายละเอียดการตั้งค่าและคำสั่ง live-backend ฉบับสมบูรณ์ใน **§7 ด้านล่าง** และคำสั่งมาตรฐานจาก `ROADMAP.md`:

```bash
# 1. Start test Postgres + Redis
docker compose -f docker-compose.test.yml up -d test_db test_redis

# 2. Backend full Phase 1 suite
docker compose -f docker-compose.test.yml run --rm test_runner pytest \
  tests/test_stand_boundary.py \
  tests/test_stand_timeline_compiler.py \
  tests/test_stand_rehearsal.py \
  tests/test_stand_live.py \
  tests/test_stand_migration_031.py \
  tests/test_stand_concurrency.py \
  tests/test_stand_projects.py \
  tests/test_stand_layouts.py \
  tests/test_stand_catalog.py

# 3. Frontend 4 gates + mock E2E
cd frontend && npm run type-check && npm run lint && npm run test:unit && npm run build && npm run test:e2e -- stand-review.spec.ts

# 4. Mandatory Real-Backend Browser Gate (Playwright mock suite alone does NOT pass Phase 1!)
# (See §7.1 for starting the live 031 backend against test_db on port 8000)
cd frontend && STAND_REAL_BACKEND_URL=http://localhost:8000 \
  VITE_API_BASE_URL=http://localhost:8000 \
  VITE_ALLOW_TOP_LEVEL=true \
  npm run build-only && \
  STAND_REAL_BACKEND_URL=http://localhost:8000 npx playwright test e2e/stand-real-backend.spec.ts
```

#### 8. Acceptance Criteria
- ผ่าน 100% ทุก test suite ด้านบนโดยไม่ skip เคสบังคับ (ยกเว้น optional `STAND_GREEN_TEST_DATA` pilot ซึ่งมี always-run synthetic Green 10×15 fixture ทดแทนแล้ว)
- ไม่พบ deadlock หรือ flaky failure ใน `test_stand_concurrency.py`
- Real-backend Playwright suite ผ่าน 100% บน FastAPI `031` + PostgreSQL จริง
- อัปเดตสถานะใน `ROADMAP.md` และเอกสาร canonical ตาม `implementation/README.md` §3.3 หลัง implement เสร็จ

#### 9. Compatibility & Rollback Considerations
- ยืนยันทั้งสองเส้นทางใน test: (a) pre-activation rollback สู่ `030` และ (b) post-activation rollback ต้องใช้ image ที่บังคับ `031` writer contract (หรือ pause writes + forward-fix)

#### 10. Explicit Out-of-Scope
- TypeScript compiler parity & Management UI cleanup → **Phase 2**
- Studio NLE UI & real-backend Studio conversion round-trip → **Phase 3**
- Live Conductor UI & open-overview recheck while following live cues → **Phase 5**
- Full repo regression & performance benchmark → **Phase 6**
- Findings `#17` & `#18` → Deferred phase gates (`ROADMAP.md` §4)

#### 11. Recommended Git Checkpoint
`test(stand): add seeded 030->031 upgrade, DB concurrency, synthetic Green, and real-backend E2E gates`

#### 12. Stop Conditions Requiring Architectural Clarification
- หากการรัน real-backend Playwright พบ `SameSite`/CORS/cookie mismatch บน `localhost:4173 ↔ localhost:8000` ให้ตรวจสอบ `CORS_ORIGINS` และ `VITE_API_BASE_URL` (ห้ามลด security ของ `REFRESH_COOKIE_SECURE` ใน production config)

---

## 6. Rollout, Write Pause, Per-Replica Verification & Rollback Runbook (`ARCHITECTURE.md` §10 / `ADR-019`)

ขั้นตอนปฏิบัติจริงเมื่อ deploy Phase 1 ขึ้น Docker Swarm (`docker-compose.app.yml`: `order: start-first`, `failure_action: rollback`):

บันทึกทั้งสอง flag ใน `.env` ของ stack และ deploy tag ปัจจุบันซ้ำเมื่อเปลี่ยนค่า เพื่อให้ deploy รอบถัดไปใช้ค่าเดิม:

```bash
set -a; source ./.env; set +a
export IMAGE_TAG='current-031-tag'
source ./scripts/stand-deploy-guard.sh
stand_check_backend_deploy "${ENV_NAME}_app" "pixelstand-${ENV_NAME}-backend:${IMAGE_TAG}" &&
  docker stack deploy -c docker-compose.app.yml "${ENV_NAME}_app"
```

1. **Prerequisite (Frontend Cache Security Patch):**
   - Deploy frontend build ที่มี Subphase `1F` (`reviewCache.ts`, `stores/auth.ts`, `SeatReview.vue`) **ก่อนหรือพร้อม** backend `031`
2. **Step 1 — Expand (`030 → 031` Schema Only, New Writes Disabled):**
   - Deploy backend image `031` ด้วย env: `STAND_STUDIO_V1_WRITES_ENABLED=false`, `STAND_WRITES_PAUSED=false`
   - Migration `031_stand_studio_timeline.py` รันผ่าน `pg_advisory_xact_lock` ครั้งเดียวแบบ additive; replicas `030` และ `031` ทำงานร่วมกันบน `030` writer contract
   - *Rollback window:* หากเกิดปัญหาในขั้นนี้ สามารถ rollback ไป image `030` ได้ทันที (คงคอลัมน์ additive ของ `031` ไว้)
3. **Step 2 — Drain Old Writers, Pause Mutations & Reconcile Release IDs:**
   - ตรวจ per-replica state ด้วย `docker service ps --no-trunc <stack>_backend`. รอให้ทุก task `030` หยุดจริง รวม task ที่ desired state เป็น shutdown แต่ current state ยังรันอยู่ และยืนยัน image digest ของทุก replica ที่ให้บริการเป็น `031`
   - ตั้ง `STAND_WRITES_PAUSED=true` ใน `.env` แล้ว deploy tag `031` ปัจจุบันซ้ำ รอให้ทุก running task ใช้ค่าใหม่ ตรวจว่า GET/Student Review ยัง `200 OK` และทุก Stand write คืน `503 ERR-STAND-WRITES-PAUSED`
   - รันบน container `031` หนึ่งตัว (หรือ host ที่มี `DATABASE_URL`):
     ```bash
     python -m scripts.stand_rollout_031 check-drain
     python -m scripts.stand_rollout_031 repair
     python -m scripts.stand_rollout_031 verify
     ```
   - หาก `verify` คืน exit code ไม่ใช่ `0` → **ห้ามเปิด activation** (แก้ต้นเหตุและรัน `repair`/`verify` ซ้ำจนผ่าน)
4. **Step 3 — Activate Under Fence & Resume Mutations:**
   - ตั้ง `STAND_STUDIO_V1_WRITES_ENABLED=true` ใน `.env` ขณะที่ `STAND_WRITES_PAUSED=true` แล้ว deploy tag เดิมซ้ำ
   - Startup activation fence (`main.py::lifespan`) ตรวจ DB อีกครั้งในทุก replica ก่อนเปิดรับ traffic → หากผิดพลาด container fail healthcheck และ Swarm rollback อัตโนมัติโดยไม่เปิด writes
   - ตรวจ `docker service ps` ยืนยันทุก serving replica เป็น `031` image + `STAND_STUDIO_V1_WRITES_ENABLED=true` + healthy
   - หลังทุก replica ผ่าน fence ให้ตั้ง `STAND_WRITES_PAUSED=false` ใน `.env` แล้ว deploy tag เดิมซ้ำ
   - ตั้งแต่จุดนี้ทุก publish (รวม legacy) สร้าง UUIDv4 `release_id` ใหม่ใน transaction เดียว
5. **Step 4 — Post-Activation Rollback Rule:**
   - **ห้าม** rollback กลับ image `030` หลัง Step 3 (เพราะ `030` ไม่รู้จัก `release_id`, `timeline_meta`, `409 ERR-STAND-TIMELINE-UPGRADED`, lock order และ soft-delete/restore rules)
   - คง `STAND_STUDIO_V1_WRITES_ENABLED=true` ใน `.env` หลัง activation. `setup.sh`, `pull_all.sh` และ `rollback.sh` ตรวจ label `xyz.singto1597.pixelstand.stand-writer-contract=031` ของ image เป้าหมาย. หากยังไม่มี image rollback ที่รองรับ ให้ตั้ง `STAND_WRITES_PAUSED=true` แล้วทำ forward-fix

---

## 7. Live-Backend Browser Gate Harness & Phase 1 Sign-Off

### 7.1 ขั้นตอนรัน Real-Backend Playwright Gate (Local / CI)
เนื่องจาก `frontend/playwright.config.ts` รัน `vite preview` ที่ `http://localhost:4173` และ `backend/core/config.py` ตั้ง default `CORS_ORIGINS` เป็นพอร์ต `5173` ให้รัน real-backend gate ตามคำสั่งนี้:

```bash
# Terminal 1: Start Postgres + Redis (test harness)
docker compose -f docker-compose.test.yml up -d test_db test_redis

# Terminal 2: Boot real 031 FastAPI backend against a disposable test DB
cd backend
ENV=test \
DATABASE_URL=postgresql://test_admin:test_password@127.0.0.1:5436/test_pixelstand_db \
REDIS_URL=redis://127.0.0.1:6380/15 \
API_KEY=test-api-key-1234 \
SECRET_KEY=test-secret \
JWT_SECRET=test-jwt-secret \
CORS_ORIGINS=http://localhost:4173,http://127.0.0.1:4173 \
STAND_STUDIO_V1_WRITES_ENABLED=true \
STAND_WRITES_PAUSED=false \
uvicorn main:app --host 127.0.0.1 --port 8000

# Terminal 3: Export the IDs of the seeded head and both students, then build and test
cd frontend
export STAND_E2E_HEAD_USER_ID='head-id'
export STAND_E2E_STUDENT_USER_ID='first-student-id'
export STAND_E2E_SECOND_STUDENT_USER_ID='second-student-id'
VITE_API_BASE_URL=http://localhost:8000 \
VITE_ALLOW_TOP_LEVEL=true \
npm run build-only

STAND_REAL_BACKEND_URL=http://localhost:8000 \
npx playwright test e2e/stand-real-backend.spec.ts
```

Fixture setup: seed a user with Pixel role `designer` and two users with role `student` and student codes `E2E001` and `E2E002` in the disposable database. If using other codes, export `STAND_E2E_STUDENT_CODE` and `STAND_E2E_SECOND_STUDENT_CODE`. Playwright uses `POST /api/v1/auth/test-session` for real refresh cookies, edits an existing song after publication and switches student accounts in the same browser context.

For the required mixed-version PostgreSQL check, extract the exact `030` backend and pass its path to the integration test:

```bash
stand_030_fixture=$(mktemp -d)
git archive 8935cae backend | tar -x -C "$stand_030_fixture"
docker compose -f docker-compose.test.yml run --rm \
  -v "$stand_030_fixture/backend:/baseline-030:ro" -e STAND_030_BACKEND_DIR=/baseline-030 \
  test_runner pytest tests/test_stand_migration_031.py
bash scripts/test-stand-deploy-guard.sh
```

### 7.2 Phase 1 Final Exit Checklist (ต้องครบ 100% ก่อนเปิด Phase 2)
- [x] Subphase `1A`–`1G` ผ่าน Verification Commands และ Acceptance Criteria ครบทุกข้อบน local PostgreSQL + Redis + Browser
- [x] Seeded PostgreSQL `030 → 031` upgrade (พร้อม exact `8935cae` mixed-version fixture), double repair, activation fencing และ deploy/rollback guard checks (`scripts/test-stand-deploy-guard.sh`) ผ่าน 100% *(การ verify live Swarm convergence & automatic rollback รันจริงตอน deploy ตาม §6)*
- [x] Real DB concurrency tests (`test_stand_concurrency.py` — 5 concurrent suites ครอบคลุม 6 สถานการณ์รวม stale-live republish vs heartbeat/takeover) ผ่านโดยไม่มี deadlock
- [x] Synthetic Green 10×15 fixture + Golden compiler fixtures (18 JSON cases + 8 unit tests ครอบคลุม 14 เคสหลักและเคสขอบ `ADR-019`) ผ่าน 100% *(optional `STAND_GREEN_TEST_DATA` pilot ถูกข้ามตามปกติเมื่อไม่ได้ mount ข้อมูลท้องถิ่น)*
- [x] Frontend 4 gates (`type-check`, `lint`, `test:unit` 247/247, `build`) + Playwright `stand-review.spec.ts` (10/10) + full mocked Playwright suite (40/40) + 2-student Real-Backend Browser Gate (`stand-real-backend.spec.ts` 1/1) ผ่าน 100%
- [x] `test_stand_boundary.py` (AST + case-insensitive SQL + `031` DDL + OpenAPI negative check) ผ่าน 100%
- [x] ทำ Doc-Sync Checklist ใน [implementation/README.md](README.md) §3.3 และตรวจ relative links (`0` broken links) ครบแล้ว

## 8. Independent Implementation Review Resolution

All six blocking findings have fixes and regression coverage. Fresh end-to-end verification passed on the current working tree; Phase 1 is ready for final approval and Git checkpoint.

| Finding | Resolution and evidence |
|---|---|
| Stale live pin prevents startup after republish | Publish clears the pin and increments `seq` in the release transaction. The PostgreSQL regression checks the activation fence after a stale republish and races publish against heartbeat and takeover. See [test_stand_concurrency.py](../../../backend/tests/test_stand_concurrency.py). |
| Silent refresh can cross accounts | The auth store validates the refresh identity and supplies the exact token for a same-user retry. Both API clients discard retries after an identity change. Browser and unit tests cover a changed account and a late refresh response. |
| Open tabs retain old cues or restore revoked data | Review refreshes the selected sheet, checks the seat and release, tracks expiry for the rendered data, and invalidates pending responses on revocation. Mocked browser tests cover seat and release changes, expiry and delayed responses. |
| Deploy or rollback can restore the legacy writer contract | Compose takes the persistent stack flags from `.env`. Setup, deploy and rollback reject incompatible backend images after activation and reject disabling an enabled service. The deployment regression uses the actual Compose renderer and simulated image and service inspection. |
| Published preview uses current geometry | The preview validates against the published dimensions and blocked seats. The HTTP regression checks frozen and draft previews after changing the layout. |
| Mixed-version, rollback and browser acceptance gaps | The upgrade gate runs the exact `8935cae` publisher after schema expansion, verifies snapshot preservation and tests fresh legacy and NLE release IDs. The rollback script test rejects a 030 target after activation. The real browser gate edits an existing song, changes student accounts in one browser context and verifies revocation. |

Fresh verification on the final working tree (PostgreSQL `127.0.0.1:5436` + Redis `127.0.0.1:6380`):
- Backend Phase 1 suite (9 files): `130 passed, 1 skipped` (optional local `STAND_GREEN_TEST_DATA` pilot skipped); dedicated mixed-version check with exact `8935cae` `030` backend fixture (`STAND_030_BACKEND_DIR`): `1 passed`.
- Deploy & rollback guards: `bash scripts/test-stand-deploy-guard.sh` passed; `bash -n pull_all.sh rollback.sh setup.sh scripts/stand-deploy-guard.sh scripts/test-stand-deploy-guard.sh` passed.
- Frontend 4 gates: `vue-tsc --build` (0 errors), `oxlint` (0 warnings/errors), `eslint` (0 errors, 1 expected `playwright/no-skipped-test` warning on conditional `STAND_REAL_BACKEND_URL` skip), `lint:colors` & `lint:palette` passed, Vitest `23 files / 247 tests passed`, production `vite build` passed.
- Browser E2E: `stand-review.spec.ts` `10 passed`; full mocked Playwright suite `40 passed, 1 skipped` (real-backend conditional skip); live 2-student `stand-real-backend.spec.ts` against real `031` FastAPI + disposable PostgreSQL `001`..`031`: `1 passed`.

Deferred / remaining limitations: (1) `models/stand/rehearsal_schemas.py` ↔ `timeline_schemas.py` mid-file import cycle (`# noqa: E402`); (2) live Docker Swarm `start-first` convergence, per-replica drain, and automatic rollback require actual staging/production deployment verification using §6; (3) optional local `STAND_GREEN_TEST_DATA` pilot remains environment-dependent.
