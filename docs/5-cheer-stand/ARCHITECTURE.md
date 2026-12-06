# ARCHITECTURE — โมดูล `stand` ในระบบเดิม

> ยึด ADR-001: **ระบบเดียว** (app/process/DB/auth/deploy เดียว) แยกแค่ **schema ตาราง**, **โมดูล backend** และ **หน้า UI**
> เอกสารนี้บอกว่าโค้ดใหม่ไปอยู่ไหน ใช้ของเดิมอะไรได้ และเส้นแบ่งที่ต้องบังคับ

---

## 1. ภาพรวม

```
┌────────────────────────── FastAPI app เดิม (backend/main.py) ──────────────────────────┐
│  /api/v1/<Pixel routers>            │  /api/v1/stand  ← stand_router (ใหม่)            │
│  events, stunts, palettes, ...      │  projects/layouts/songs/frames/patterns/...      │
│                                     │  viewer (student, seat-scoped)                   │
│  shared: get_db_pool · get_current_user · AuditLogger · ratelimit · media · Redis      │
└─────────────────────────────────────────────────────────────────────────────────────────┘
                    │
        Postgres เดิม ── public.* (Pixel domain)  |  stand.* (เฉพาะระบบแสตน · 023–026, 030 ✅ · 031 📋)
        Redis เดิม   ── pixelstand:*             |  stand:* (ARQ / rate limit; Live ใช้ DB polling ADR-017)
        ARQ worker เดิม ── generate_export       |  generate_stand_export (job Post-Redesign)

┌──────────────────────────── Vue app เดิม (frontend/) ────────────────────────────────┐
│  routes เดิม /admin, /e ...          │  routes ใหม่ /stand/** (StandShell/Fullscreen) │
│  layouts/ธีม light เดิม              │  Hybrid Theme: .stand-root (light) +           │
│                                     │  .stand-studio-dark (Studio/Live, ADR-015)     │
│  stores/auth (ใช้ร่วม + ล้าง stand:*)│  components/stand/** (ใหม่ ไม่ใช้ของ Pixel)     │
└─────────────────────────────────────────────────────────────────────────────────────┘
```

---

## 2. Directory layout (ไฟล์ใหม่)

### 2.1 Backend

```
backend/
  core/stand/
    __init__.py         # ✅ Implemented
    constants.py        # ✅ Implemented — enums/labels + LIFECYCLE_ALLOWED
    errors.py           # ✅ Implemented — StandError + ERR-STAND-* helpers
    grid.py             # ✅ Implemented — grid validation/hash
    timing.py           # ✅ Implemented — frame_ms/start_ms/total
    rbac.py             # ✅ Implemented — require_project_permission
    rehearsal.py        # ✅ Implemented (030) — resolve(), seat_sheet(), validate_kit()
    green_import.py     # ✅ Implemented (Phase 1) — legacy stand-green bundle parser + show_code/tombstone collision
    rollout.py          # ✅ Implemented (Phase 1) — post-drain release-ID repair/verify & activation fence
    timeline_compiler.py # ✅ Implemented (Phase 1) — Authoritative Python Compiler (TIMELINE-SPEC.md)
  models/stand/
    __init__.py         # ✅ Implemented
    project_schemas.py  # ✅ Implemented
    layout_schemas.py   # ✅ Implemented
    catalog_schemas.py  # ✅ Implemented
    timeline_schemas.py # ✅ Implemented (Phase 1) — TimelineSourceDoc v1 + CompiledTimeline + SavedPattern
    rehearsal_schemas.py # ✅ Implemented (Phase 1) — 030-compatible typed responses + Live + Limits
  routers/stand/
    __init__.py         # ✅ Implemented — stand_router = APIRouter(prefix="/stand")
    _common.py          # ✅ Implemented (Phase 1) — stand_map_err (+ 413/429/503)
    projects_router.py  # ✅ Implemented
    layouts_router.py   # ✅ Implemented
    props_router.py     # ✅ Implemented
    actions_router.py   # ✅ Implemented
    rehearsal_router.py # ✅ Implemented (Phase 1) — response_model + meta/trash/restore/patterns/live/row-sheet/swap-history
  services/stand/
    __init__.py  _common.py        # ✅ Implemented (Phase 1) — shared project write guard + Role × Lifecycle matrix + lock order
    projects_service.py            # ✅ Implemented (Phase 1)
    layouts_service.py             # ✅ Implemented (Phase 1) — zones_version + timeline_meta reference guards
    props_service.py               # ✅ Implemented (Phase 1)
    actions_service.py             # ✅ Implemented (Phase 1)
    rehearsal_service.py           # ✅ Implemented (Phase 1) — Compiler/Release Lock/Live/OCC/Hardened Review
  migrations/
    023_stand_core.py              # ✅ Implemented — CREATE SCHEMA stand + projects/members/layouts/zones
    024_stand_songs.py             # ✅ Implemented — props/actions/songs/patterns/frames/tracks/clips/lyrics
    025_stand_ops.py               # ✅ Implemented — import_batches/import_rows/export_jobs + indexes
    026_stand_roster.py            # ✅ Implemented — roster_members/swap_batches/seat_assignments/live_state
    030_stand_rehearsal.py         # ✅ Implemented — layouts.equipment*, frames.instructions/targets, songs.release
    031_stand_studio_timeline.py   # ✅ Implemented (Phase 1) — songs.count_in_beats/timeline_meta, layouts.saved_patterns*, live_state.*
  scripts/
    stand_rollout_031.py           # ✅ Implemented (Phase 1) — CLI check-drain / repair / verify
  workers/
    stand_export.py                # ⏸️ Post-Redesign — ARQ job generate_stand_export (EXPORTS.md)
  config/
    stand_roles.json               # ✅ Implemented (Phase 1) — รวม STAND_LIVE ให้ designer
  tests/
    fixtures/stand_timeline_golden.json  # ✅ Implemented (Phase 1) — Shared Golden JSON (18 เคส Python ↔ TS)
    test_stand_boundary.py         # ✅ Implemented (Phase 1) — AST + case-insensitive SQL + 031 DDL + OpenAPI negative check
    test_stand_projects.py  test_stand_layouts.py  test_stand_catalog.py  # ✅ Implemented
    test_stand_rehearsal.py        # ✅ Implemented (Phase 1) — Security/OCC/Release Lock/Green/Row-Sheet/Patterns
    test_stand_live.py             # ✅ Implemented (Phase 1) — Release-pinned Live + Multi-layout Review + Rate limits
    test_stand_migration_031.py    # ✅ Implemented (Phase 1) — Seeded 030->031 + exact 8935cae mixed-version + repair/fence
    test_stand_concurrency.py      # ✅ Implemented (Phase 1) — Real PostgreSQL concurrency & stale-live republish
    test_stand_timeline_compiler.py # ✅ Implemented (Phase 1) — 18 Golden fixtures + edge & budget tests
```

**การลงทะเบียน:** `backend/main.py` เพิ่ม `from routers.stand import stand_router` และ
`app.include_router(stand_router, prefix="/api/v1")` — ไม่แตะ router เดิม

### 2.2 Frontend

```
frontend/src/
  router/
    stand.ts                       # ✅ Implemented (Phase 3E–5C: stand-studio, stand-live)
  views/
    AppEntry.vue                   # ✅ Implemented — ทางเข้า `/`
    launcher/AppLauncher.vue       # ✅ Implemented — app picker Pixel/Stand
  lib/
    appChoice.ts                   # ✅ Implemented — ความจำ Pixel/Stand ต่อผู้ใช้
    geometry.ts  wakeLock.ts       # ✅ Implemented — shared pure utilities (ใช้ร่วมได้)
    stand/
      timelineCompiler.ts          # ✅ Implemented (Phase 2) — TypeScript Preview Compiler (18/18 parity กับ Python)
      metronome.ts                 # ✅ Implemented (Phase 2) — Web Audio Lookahead Clock + Tap Tempo
      studioOps.ts                 # ✅ Implemented (Phase 3B) — Pure immutable NLE ops (Split/Duplicate/Merge/Trim/Lyric/Move/Target)
      studioAdvancedOps.ts         # ✅ Implemented (Phase 4B) — Pure Phase 4 NLE ops (Overlays/Continuation/Bake Wave/Sections/Patterns/Ripple/Rolling)
      liveHelpers.ts               # ✅ Implemented (Phase 5A) — Release layout, cue timing and playback speeds
  composables/stand/
    useRehearsalWorkspace.ts       # ✅ Implemented (Phase 2) — Role × Lifecycle permissions + project-scoped workspace
    useStudioEditor.ts             # ✅ Implemented (Phase 3C–4C) — 3-layer Studio state, 60fps playback, Undo/Redo, Overlays/Waves/Sections/Patterns OCC & Ripple/Rolling
    useLiveConductor.ts            # ✅ Implemented (Phase 5B) — Release-pinned live control and heartbeat
    useStudentLiveSync.ts          # ✅ Implemented (Phase 5D) — Layout-scoped student polling and overview recheck
  layouts/stand/
    StandShell.vue                 # ✅ Implemented (Phase 2–3: shell 5 แท็บ + live LifecycleBadge sync + :key="route.path")
  views/stand/
    ProjectHome.vue                # ✅ Implemented — รายการงานของฉัน
    StandView.vue                  # ✅ Implemented (Phase 2) — 4 การ์ดพร้อมโชว์ + 3 โหมดผัง
    SongbookView.vue               # ✅ Implemented (Phase 2–3: ลำดับเพลง/BPM/6/8/เมโทรนอม/เนื้อร้อง/ถังขยะ + ทางเข้า Studio และ ?legacySong=)
    GalleryView.vue                # ✅ Implemented (Phase 5E: ตรวจคิว & ใบพิมพ์ A4 3 มุมมอง)
    AnalyticsView.vue              # ✅ Implemented (Phase 2) — คลังอุปกรณ์ + Buffer % + จัดของรายแถว
    BadgesView.vue                 # ✅ Implemented (Phase 2) — จัดคน/ประวัติการสลับ/QR ปลอด PII
    SettingsView.vue               # ✅ Implemented (Phase 2) — ปุ่ม lifecycle ตาม LIFECYCLE_ALLOWED + Green collision
    SeatReview.vue                 # ✅ Implemented (Phase 1 cache security, Phase 5D live polling and practice)
    StandStudioView.vue            # ✅ Implemented (Phase 3E–4F) — Full-screen Premiere Pro NLE (.stand-studio-dark, overlays/waves/patterns/sections/ripple/rolling)
    LiveConductorView.vue          # ✅ Implemented (Phase 5C) — Full-screen Live Conductor (.stand-studio-dark)
  components/stand/
    StageButton.vue StagePanel.vue StageTabs.vue StageMenu.vue  # ✅ Implemented
    LifecycleBadge.vue StandProjectCard.vue LayoutBar.vue       # ✅ Implemented
    RehearsalSeatGrid.vue          # ✅ Implemented (Phase 3A: v-memo, onionColors, showZoneOverlay, dark contrast)
    LegacyCueSheetDrawer.vue       # ✅ Implemented (Phase 2–3) — permanent legacy fallback สำหรับเพลงที่ยังไม่แปลง/เกินเพดาน (ADR-019 #6/#16)
    studio/
      StudioAssetBin.vue           # ✅ Implemented (Phase 3D–4D) — แผงซ้าย (พับได้: อุปกรณ์/สี, แพทเทิร์น Copy-on-Apply OCC, โซน & ท่า, เนื้อร้อง)
      StudioInspector.vue          # ✅ Implemented (Phase 3D–4E) — แผงขวา (พับได้: คลิปหลัก/คำร้อง/คลิปเสริม+Wave+Bake Wave/ท่อนเพลง/Issues)
      StudioTimeline.vue           # ✅ Implemented (Phase 3D–4E) — Multi-track Timeline (Sections/Lyrics/Main/Interactive Overlays + Ripple/Rolling/Sync-Lock) + Quick Step Table
      StudioWaveModal.vue          # ✅ Implemented (Phase 4D) — ⚡ Wave Generator Modal (6 ทิศทาง + live compiler preview)
  services/stand/
    api.ts projects.ts layouts.ts props.ts actions.ts rehearsal.ts reviewCache.ts  # ✅ Implemented (Phase 1–2)
    studioDraftCache.ts            # ✅ Implemented (Phase 3B) — User-scoped Studio crash-recovery cache (stand:studio:draft:v1:*)
  styles/
    stand.css                      # ✅ Implemented (.stand-root + Phase 3A .stand-studio-dark)
  public fonts: frontend/public/fonts/stand/jetbrains-mono-*.woff2  # ✅ Implemented
```

**การ merge route:** `router/index.ts` เพิ่ม `...standRoutes` ใต้ route เดิม และปรับ guard:
- route `stand-*` ใช้ `requiresAuth: true`
- student ถูกอนุญาตให้เข้า `stand-viewer`/`stand-showcase` (ไม่เด้งไป `/e` ของ Pixel)
- student ที่เปิด `/stand` (workspace) → redirect ไป `/stand/e`

**App launcher:** non-student ที่ยังไม่เคยเลือกฝั่ง → `/launcher` (ครั้งแรกครั้งเดียว)
· เก็บ choice ต่อ user id ใน localStorage (`pixelstand:app-choice:v1:{userId}`)
· `/` → `AppEntry` ตัดสินใจตาม choice · `/admin` ยังหมายถึง Pixel ชัดเจน
· สลับฝั่งได้ตลอดจากเมนูของ `DashboardLayout`, `EventWorkspaceLayout` และ `StandShell`

---

## 3. Runtime & auth

| เรื่อง | กติกา |
|---|---|
| Process | process เดียว, lifespan เดียว; stand router ใช้ `get_db_pool` เดิม |
| Pool/queries | raw asyncpg; service signature `(pool, ...)`; `async with pool.acquire()` + `conn.transaction()` |
| Auth | `get_current_user` เดิม (JWT/refresh cookie เดิม) — ห้ามมี login/session ใหม่ |
| RBAC | `core/stand/rbac.py`; membership จาก `stand.members`; system admin bypass |
| Redis | prefix `stand:live:{project_id}:{layout_id}`; ไม่ใช้ channel ของ Pixel |
| Worker | ARQ worker เดิม โหลด `workers/stand_export.py` (job `generate_stand_export`) |
| Media | audio/export ใช้ signed URL ของ `core/media.py`; โฟลเดอร์ `stand/` ใต้ media/export dir เดิม |
| OpenAPI | dev เท่านั้น; prod ปิดตามเดิม |

---

## 4. Database & migrations

- `023_stand_core.py` ขึ้นต้นด้วย `CREATE SCHEMA IF NOT EXISTS stand;` (`023`–`026`, `030_stand_rehearsal.py`, `031_stand_studio_timeline.py` = `✅ Implemented`, โดย `031` เป็น additive 100%)
- ตารางทั้งหมด qualified `stand.*` (ดู `DATA-MODEL.md`)
- `core/migrations.py` รันทุก migration ภายใต้ `conn.transaction()` เดียวร่วมกับ `pg_advisory_xact_lock` → **ห้ามใช้ `CREATE INDEX CONCURRENTLY`** ใน migration
- `init_db.py` / `tests/conftest.py` ดูแลรายชื่อตาราง stand ใน test harness
- FK ภายใน `stand`; `public.users` เฉพาะ identity
- Seed ข้อมูลธุรกิจใช้ import endpoint. Release identity repair ใช้ขั้น activate ใน §10 และรันซ้ำได้แยกจาก migration runner.

**ห้าม:** แก้ migration 014–021 หรือตาราง cheering เดิมในรอบสร้างโมดูลใหม่ (เว้นแต่มี ADR แยก)

---

## 5. Live Sync (Adaptive HTTP Polling — ADR-017, ADR-018)

> ⚠️ **อัปเดต (ADR-017, ADR-018):** แทนที่ Redis Pub/Sub + SSE เดิม (`ADR-010`) ด้วย **Authenticated Adaptive HTTP Polling** ผ่าน `standApi` เพราะ `/api/v1/stand/**` ใช้ `Authorization: Bearer <accessToken>` ในหน่วยความจำ (ที่ `EventSource` แนบไม่ได้) และต้องรันข้ามหลาย Replica บน Docker Swarm

```
LiveConductorView → GET /api/v1/stand/layouts/{layout}/songs/{song}/release (ID + cues + frames จาก snapshot เดียว)
LiveConductorView → PUT /api/v1/stand/layouts/{layout}/live (+ expected_seq + expected_release_id จาก snapshot)
   → project write guard → lock layout → lock/upsert stand.live_state
   → ตรวจ song.layout_id == layout, release_id == expected_release_id, 0 <= frame_index < len(frames), takeover, seq
   → อัปเดต (song_id, release_id, frame_index, is_active, mode, seq+1, heartbeat_at)

SeatReview (polling GET /api/v1/stand/review/{slug}/live?layout_id={id} ทุก 2s เมื่อ active)
   → ประกาศ route ก่อน /review/{slug}/{song:int} เสมอ
   → อ่าน (layout_id, my_seat_key, song_id, release_id, frame_index, is_active, is_stale, seq)
   → ถ้า release_id เปลี่ยน โหลด GET /review/{slug}/{song} ใหม่ก่อนนำ frame_index ไปแสดง
   → ถ้า my_seat_key เปลี่ยนหรือถูกปฏิเสธ (403/404) ทิ้ง state/cache เก่าทันที
```

- **Discrete Cue-Only & Latest-Wins Coalescing:** ซิงก์เฉพาะ `(layout_id, song_id, release_id, frame_index, is_active, seq)` ห้ามซิงก์นาฬิกาบีตข้ามเครือข่าย; `LiveConductorView` ยิง `PUT /live` เฉพาะตอนเปลี่ยนคิว (throttle `>= 500ms`, live rate-limit `180 req/min/user/layout`); `SeatReview` ใช้ `60 req/min/user` และแสดงคิวล่าสุดที่ได้รับ (**p95 ≤ `2.5s`**)
- **Concurrent Conductor, Release Pinning & Stale Safety:** `POST /live/heartbeat` ส่งทุก `30s` พร้อม `{expected_seq, expected_release_id}` และ **ไม่เพิ่ม `seq`** (ตรวจ token ทั้งคู่กับ live row และ current release ใต้ lock ตาม API-SPEC §4.9); หากไม่มีอัปเดต/heartbeat เกิน `120s` (`LIVE_STALE_SECONDS = 120`) คืน `is_stale = true`; ผู้กำกับคนที่ 2 ต้องส่ง `takeover = true` มิฉะนั้นได้ `409 ERR-STAND-LIVE-CONTROLLED-BY-OTHER`; `expected_seq` ไม่ตรงได้ `409 ERR-STAND-LIVE-SEQ-CONFLICT`; `expected_release_id` ไม่ตรงได้ `409 ERR-STAND-LIVE-RELEASE-MISMATCH`; เมื่อเน็ตฝั่งน้องกลับมาหรือออกจากสถานะ stale ให้ sync คิวทันทีแม้ `seq` ไม่เปลี่ยน
- **Single-Release Live Lock & Layout-Bound Scope:** `publish_song` และ `delete_song` ใช้ lock order เดียวกับ live ตาม API-SPEC §2.3; `publish_song` บล็อกด้วย `409 ERR-STAND-LIVE-SONG-ACTIVE` หากเพลงนั้นกำลังรันซ้อมสดอยู่ (และยังไม่ stale); การ soft-delete เพลงล้าง `release = NULL, status = 'draft', overview_enabled = FALSE` และปิด `live_state` ใน transaction เดียวกัน; Live v1 จำกัดเฉพาะเพลงที่ผูก `song.layout_id == layout_id`

---

## 6. Frontend integration

- **Hybrid Theme (ADR-013, ADR-015):** `.stand-root` ห่อทุกหน้า stand ด้วยโทนสว่างเดียวกับ Pixel; `.stand-studio-dark` ภายใน `.stand-root` ใช้เฉพาะหน้าเต็มจอ `StandStudioView` และ `LiveConductorView` (ห้ามตั้ง global `body`)
- **ฟอนต์:** `Noto Sans Thai` สำหรับ UI + self-host `JetBrains Mono` ใต้ `frontend/public/fonts/stand/`
- **UI primitives:** สร้างใหม่ใน `components/stand/**` — ห้าม import `components/ui/**`, `layouts/DashboardLayout.vue`, `EventWorkspaceLayout.vue`, `views/admin/**` (ใช้ utility กลางใน `@/lib/geometry` และ `@/lib/wakeLock` ได้)
- **State & 3-Layer Studio Model:** ใช้ `stores/auth` เดิม; Studio แยก `documentState` → `compiledTimeline` (`< 3ms`) → `previewState`/`editorState` เพื่อให้หัวอ่านลื่น 60fps (`translate3d`) โดยไม่ re-compile/re-render ทุกเฟรม; Local Crash-Recovery Draft เก็บ `{baseSongVersion, baseEquipmentVersion, baseZonesVersion}`
- **Offline Scope & Cache Revocation (`✅ Implemented` ใน Phase 1 Rollout Prerequisite — FE Security Patch, ADR-017, ADR-018):**
  - `frontend/public/sw.js` ปลด Service Worker ทั้งหมด → `SeatReview` รองรับเฉพาะ **Warm-Cache / In-Session** (ไม่รองรับ Cold Reload ขณะไร้เน็ต)
  - ล้างคีย์เก่า `stand:review:v1:*` ทันทีตอนโหลด; ย้ายไปใช้คีย์แยกตาม `userId` (`stand:review:v2:u{userId}:{slug}:*`, `stand:studio:draft:v1:u{userId}:s{songId}`) พร้อม `stand:active-user-id` และผูก in-flight request generation กับ `userId` (ทิ้งผลลัพธ์ที่กลับมาช้าหลังเปลี่ยนบัญชี/logout)
  - บังคับ **Hard TTL 12 ชั่วโมง** ทั้งตอนอ่านและระหว่าง render/playback (`Date.now() > expiresAt` → ล้าง storage + state + หยุดเล่นทันที)
  - อัปเดต `frontend/src/stores/auth.ts` ให้ล้างคีย์ `stand:review:*` และ `stand:studio:draft:*` ทั้งหมดทันทีเมื่อ `logout()` และเมื่อสลับบัญชีผู้ใช้ (`user.id != stand:active-user-id`)
  - ใช้แคชฝั่งน้องเฉพาะกรณี Network Error (`status === undefined`) หรือ `5xx` เท่านั้น; หากได้ `401`/`403`/`404` ล้างแคชของโปรเจกต์นั้น + state (`home`/`sheet`/`overview`) + หยุด playback ทันที
  - **Online Revalidation สำหรับแท็บที่เปิดค้าง:** ตรวจสิทธิ์ใหม่เมื่อ `visibilitychange`, `online`, เปลี่ยนเพลง, และทุก `60s` ขณะซ้อมเองหรือรอคิวสด. เมื่อ live เปลี่ยนเป็น inactive ให้ตรวจใบเพลงที่เปิดอยู่ทันที เพราะ live poll `200` ยืนยันสิทธิ์ของผังและที่นั่งเท่านั้น. หากเพลงถูกถอดจากฉบับเผยแพร่ให้ล้างใบเพลง ภาพรวม และแคช โดยยังติดตามผังเดิมต่อ.

  - **Phase 5 gate — open overview recheck (`✅ Implemented Phase 5`, Finding #2):** ขณะตามคิวสดและเปิด overview ให้ revalidate ผ่าน `GET /review/{slug}/{song}?overview=true` เมื่อ reconnect/กลับมาเห็นแท็บ, เปลี่ยน song/seat/release, และอย่างน้อยทุก `60s` ขณะออนไลน์ (`useStudentLiveSync.ts`). Live poll `200` ไม่ต่ออายุสิทธิ์ overview. ทิ้ง overview เดิมทันทีเมื่อ scope เปลี่ยน, ทิ้ง response เก่าที่ไม่ตรง scope/identity และใช้กฎ clear state/cache เมื่อได้รับ `401/403/404`. ผ่านการทดสอบทั้ง Vitest (`standSeatReviewLive.spec.ts`), Mocked Playwright (`stand-review.spec.ts`) และ Real-Backend Playwright (`stand-real-backend.spec.ts`).

---

## 7. Boundary rules (บังคับ)

### 7.1 Backend
- ห้าม `from services.<pixel>`, `from routers.<pixel>`, `from core.grid`, `from core.cheering`, `from core.rbac`, `from models.stand_schemas` ในโมดูล stand
- ใช้ได้: `core.dependencies`, `core.logger`, `core.media`, `core.ratelimit`, `core.exceptions`, `core.config`, `core.db`/pool
- ห้าม SQL อ้างตาราง Pixel โดเมน; อนุญาตเฉพาะ `public.users` (identity)
- `test_stand_boundary.py` (`✅ Implemented` — Phase 1 อัปเกรดแล้ว):
  - ใช้ `ast.parse()` ตรวจ import ทั้งรูปแบบ `from ... import`, `import ... as ...` และ relative import พร้อม positive/negative unit tests
  - ใช้ตัวสแกน SQL แบบ **case-insensitive (`re.IGNORECASE`)** ที่จับ SQL ตัวพิมพ์เล็ก (`from events`, `update stands`) แต่รองรับไวยากรณ์ PostgreSQL มาตรฐาน (`FOR UPDATE OF`, `DO UPDATE SET`, CTE `WITH <name> AS`, `ALLOWED_TABLE_FUNCS`) พร้อม positive/negative tests
  - ตรวจ `migrations/031_*.py` ว่าแก้ DDL เฉพาะ schema `stand.*` และเพิ่ม OpenAPI negative test ยืนยันว่าเส้นทาง cheering เดิม (`/sections`, `/props`, `/actions`, `/cheering-live`, `/my-cues`) ยังไม่ปรากฏนอก `/api/v1/stand`
- `layouts_service.py`: **`✅ Implemented` (Phase 1)** ใช้ project write guard + layout lock ตาม API-SPEC §2.3. Bump `zones_version` เมื่อ zone เปลี่ยนและตรวจ `timeline_meta` ก่อนลบโซน ย่อผัง หรือบล็อกที่นั่ง.

### 7.2 Frontend
- ห้าม import `@/views/admin/**`, `@/components/ui/**`, `@/layouts/DashboardLayout.vue`, `@/layouts/EventWorkspaceLayout.vue` (รวม relative imports ที่ชี้ไปยังโฟลเดอร์เหล่านั้น)
- **ข้อยกเว้นที่บันทึกไว้ (CLAUDE.md กฎข้อ 7):** `frontend/src/components/stand/SeatMapEditor.vue` เป็นคอมโพเนนต์ของ **Pixel** (`views/admin/StandConfigurator.vue` เป็นผู้เรียกใช้ เพียงแต่ชื่อโฟลเดอร์ซ้ำ) — โค้ดของระบบแสตน **ห้าม** import ไฟล์นี้ (และ `eslint.config.ts` คง `ignores` ไว้เฉพาะไฟล์ตัวมันเองจนกว่าจะย้ายออกในรอบ cleanup ของ Pixel)
- ห้ามใช้ Tailwind token ของ Pixel (`bg-brand`, `text-ink-*`, `bg-canvas`, ...) ในหน้า stand
- ทุก style ของ stand อยู่ใต้ `.stand-root` (และ `.stand-studio-dark` ภายใน `.stand-root`)
- `frontend/eslint.config.ts`: `✅ Implemented (Phase 2A)` — `stand/import-boundary` ใช้ inline rule `stand/no-pixel-imports` (normalize path เทียบ `frontend/src` ก่อนตรวจ) ครอบ `views|components|layouts|services|lib|composables/stand/**/*.{vue,ts,mts,tsx}` + `router/stand.{ts,mts,tsx}` (ยกเว้นเฉพาะตัวไฟล์ `SeatMapEditor.vue`), บล็อกทั้ง alias/relative (รวม `./../` และ traversal), re-export, TS `import type`, และ dynamic `import()` (ทั้ง string literal, constant template literal และ constant concatenation) ข้ามไป Pixel และห้าม Stand import `SeatMapEditor.vue` พร้อม negative/positive tests ใน `frontend/src/__tests__/standBoundaryLint.spec.ts`

### 7.3 API
- path ทั้งหมดอยู่ใต้ `/api/v1/stand`; ไม่เพิ่ม path ของ stand ใน router เดิม
- error code ใช้ `ERR-STAND-*` เท่านั้น (ไม่ใช้ code ของ Pixel)

### 7.4 Data
- query/schema stand ใช้ `stand.` prefix เสมอ
- ห้าม FK/trigger ข้าม schema ไปตารางโดเมน Pixel
- audit ใช้ `AuditLogger` เดิม (system) โดย `entity_type` ขึ้นต้น `stand.`

---

## 8. Local dev & testing

> ⚠️ Docker บนเครื่องนี้ build/run ไม่มี DNS (memory `docker-env-gotcha`) ⇒ verify บน host เป็นหลัก

```bash
# backend
cd backend
python3 -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt
docker compose -f ../docker-compose.test.yml up -d test_db   # ใช้ compose mapping ได้
DATABASE_URL=postgresql://...@127.0.0.1:5436/... pytest tests/test_stand_*.py
pytest tests/test_stand_boundary.py          # boundary
# frontend
cd frontend && npm install
npm run type-check && npm run lint && npm run test:unit
npm run test:e2e          # Playwright mock API (ไม่ต้อง backend)
```

Test harness:
- `conftest.py` สร้าง DB สุ่มต่อ session + รัน migrations (รวม 023–026)
- assert ตาราง stand ครบ (`list_stand_tables()`)
- mint session ผ่าน `POST /auth/test-session` เดิม
- fixture: project/layout 15×10, props, actions, songs, patterns, roster

---

## 9. Observability & audit

- ทุก mutation เขียน audit (`stand.project.create`, `stand.song.update`, `stand.lifecycle.change`, `stand.swap.commit`, `stand.export.create`, `stand.import.commit`)
- viewer: log การเปิด cues/live (สำหรับ readiness + audit ตาม lifecycle) — ไม่เก็บ payload เต็ม
- `GET /health` เดิมใช้ได้; ไม่เพิ่ม health endpoint ใหม่
- error log ใช้ `core/logger.py`; trace_id เดิม

---

## 10. Deploy & Writer-Compatibility Rollout Gate (ADR-019)

Swarm uses `start-first` and automatic rollback. The activation step has a separate data check after the additive schema migration.

1. **Expand:** Roll out 031 with `STAND_STUDIO_V1_WRITES_ENABLED=false`. Migration 031 expands the schema. Serving replicas continue using the 030-compatible write contract and 031-only mutations stay disabled. A 030 publisher can still replace the release JSON during overlap.
2. **Drain and reconcile:** Verify all 030 tasks are gone. Temporarily pause Stand mutations, including legacy publication, and drain in-flight writes. Keep reads available. Run an independently rerunnable release-ID repair against the final committed snapshots (DATA-MODEL §6.1). Verify valid, unique IDs on all non-null releases. Rerunning repair preserves valid IDs and all prior cue data. A failed verification keeps activation closed. The startup migration runner skips applied migrations, so this check and repair run independently.
3. **Activate and resume:** Enable 031 writes while the pause remains in force. Confirm every serving writer is 031-compatible and enabled, then resume Stand mutations. Every successful publish from this boundary, including a legacy song publish, assigns a fresh ID transactionally. Live and NLE writes open after activation.
4. **Rollback:** Before activation, 030 rollback is safe for the 030-format writer contract. Repeat post-drain repair on any later activation attempt. From activation onward, automatic and manual rollback require an image that enforces the 031 writer contract. If none is available, pause writes and forward-fix. The rule covers publish, delete and restore as well as NLE and live writes. Retain additive schema changes on rollback.

**Phase 1 rollout prerequisite:** ship and verify the account isolation, TTL and revocation patch before or with backend activation according to §6 and ROADMAP. Phase 1 planning specifies the write pause, per-replica verification and rollback mechanics.

- ไฟล์ export อยู่ใต้ volume เดิม (`{ENV_NAME}_export_data`) ในโฟลเดอร์ย่อย `stand/`.
- Frontend build เดียว (Vite), Stand route แบบ lazy-loaded.

---

## 11. Show-day operations

| สถานการณ์ | การจัดการ |
|---|---|
| โค้ดหลุด/ต้องปิดนักเรียน | เปลี่ยน lifecycle → `lockdown` (เครื่องออนไลน์โดน `403` และล้างแคช+state ทันทีเมื่อ revalidate; เครื่องที่ตัดเน็ตไปแล้วจะมีผลเมื่อต่อเน็ตตรวจสิทธิ์ครั้งถัดไปหรือเมื่อครบ Hard TTL `12h` จึงควรล็อกล่วงหน้าก่อนวันแข่ง, ADR-017/018) |
| คนคุมเปลี่ยนเพลง/เฟรม | `LiveConductorView` (`Manual/Hold` หรือ `Local Auto-BPM`) → `PUT /live` (พร้อม `expected_release_id`) → `SeatReview` polling (`2s` active, latest-wins p95 ≤ `2.5s`) |
| เน็ตหลุดที่สนาม | `SeatReview` ใช้ Warm-Cache ในเซสชันเดิม (ภายใน TTL `12h`) + สลับซ้อมเองพร้อมเมโทรนอม; เมื่อเน็ตกลับต่อติดและ sync คิวอัตโนมัติ (แม้ `seq` ไม่เปลี่ยน) |
| แก้ฉุกเฉินหน้าแข่ง | หยุดซ้อมสดหรือสลับเพลงอื่นก่อนกด `publish` (ระบบบล็อก `409 ERR-STAND-LIVE-SONG-ACTIVE` หากเพลงกำลังรันสด; ใน `lockdown` แก้ได้เฉพาะ `head`/`designer`) — audit ทุกครั้ง |
| หลังจบงาน | lifecycle → `showcase` (แก้ไข/คุม live ได้เฉพาะ `head` / `system_admin`) |

---

## 12. Definition of "แยกขาด" ในระบบนี้

| ชั้น | แชร์ | ไม่แชร์ |
|---|---|---|
| Process/deploy | ✅ | — |
| Auth/session | ✅ | — |
| ตารางข้อมูล | เฉพาะ `public.users` (identity) | `stand.*` ทั้งหมด |
| Backend code | core infra เท่านั้น | service/router/model ของ Pixel |
| API | `/api/v1` เดียวกัน | resource namespace `/stand` |
| Frontend build | ✅ | views/layouts/components/theme ของ stand |
| Redis/worker | instance เดียว | channel/job/table ของ stand |
| Audit | ✅ (system) | entity_type `stand.*` |
