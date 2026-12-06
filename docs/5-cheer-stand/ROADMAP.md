# ROADMAP — แผนการพัฒนาระบบแสตนเชียร์ & Stand Studio Redesign

> **กฎเหล็กในการลงมือทำ:** ทุกเฟสต้องรักษา `SEP-1..8`, ห้ามรื้อโค้ดทั้งระบบในครั้งเดียว, ห้ามแตะตาราง/หน้าโดเมนของ Pixel, และทุกเฟสต้องผ่าน Verification Commands และ Integration Gates ของตัวเองพร้อมรักษาชุดทดสอบเดิมให้เขียวทั้งหมดก่อนขยับไปเฟสถัดไป
> **กติกาการวางแผนรายเฟสและตรวจรับ:** ดู [implementation/README.md](implementation/README.md) (สร้างแผนละเอียด `phase-<N>-<slug>.md` แบบ Just-In-Time ตาม Phase 0 readiness ใน ADR-019)
> **ตารางปิดผลการ Review ทั้ง 18 ข้อ:** ดู [implementation/architecture-review-resolution.md](implementation/architecture-review-resolution.md)

---

## 1. Completed Baseline (`✅ Implemented` บนสาขา `feat/stand-rehearsal`)

| ส่วนงาน | สิ่งที่ส่งมอบแล้วในโค้ดจริง | อ้างอิง |
|---|---|---|
| **Foundation (`023`–`026`)** | Schema `stand`, migrations `023_stand_core`..`026_stand_roster`, `core/stand/*`, `config/stand_roles.json`, Projects/Layouts/Zones/Props/Actions API, App Launcher (`/launcher`), `StandShell`, `ProjectHome`, `test_stand_boundary.py` | ADR-001..009, ADR-013 |
| **Pixel Separation** | ถอด route/UI/API cheering เดิมออกจาก Pixel (คงตาราง `public.*` ไว้รอ cutover) | ADR-014 |
| **Rehearsal-First Workflow (`030`)** | `030_stand_rehearsal.py`, `core/stand/{rehearsal,green_import}.py`, `rehearsal_router.py`, `rehearsal_service.py`, `LayoutBar`, `RehearsalSeatGrid`, `useRehearsalWorkspace`, 5 แท็บพื้นฐาน (`StandView`, `SongbookView`, `GalleryView`, `AnalyticsView`, `BadgesView`, `SettingsView`) และ `SeatReview` (`/stand/e/:slug`) | commit `8935cae` |

---

## 2. Stand Studio Redesign — Phased Plan (Phase 0–6)

### Phase 0 — Architecture Closure (✅ Specification Ready for Phase 1 Planning)

- ADR-019 and the canonical contracts close the material findings from targeted re-review. The resolution matrix records the Phase 5 overview recheck and the Post-Redesign gates for Findings #17–#18.
- Phase 1 planning may begin from this specification. Runtime code, migration, deployment and acceptance results are Phase 1 or later deliverables.

---

### Phase 1 — Backend, Migration 031, Authoritative Compiler, Rollout/Security Gates & Cache Security Prerequisite (`✅ Implemented & Verified — Local/Test Gates Complete`)
- **Dependencies:** Phase 0 specification closure in ADR-019.
- **Scope (Backend):**
  - เพิ่ม additive schema migration `031_stand_studio_timeline.py`: `songs.{count_in_beats,timeline_meta}`, `layouts.{saved_patterns,patterns_version,zones_version}`, `live_state.{release_id,mode,seq,heartbeat_at}`. Release-ID repair เป็นงาน activate ที่รันซ้ำได้หลัง drain ตาม ARCHITECTURE §10.
  - เพิ่ม expand/activate guard `STAND_STUDIO_V1_WRITES_ENABLED` และ runbook สำหรับ pause writes, drain, repair/verify, activate ทั้ง fleet และ rollback จาก image ที่รองรับ 031 ตาม ARCHITECTURE §10.
  - อัปเกรด `backend/tests/test_stand_boundary.py` เป็น `ast.parse()` (alias/relative imports) + case-insensitive SQL scanner (`FOR UPDATE OF`, `DO UPDATE SET`, CTE `WITH`, lowercase SQL catch) + `031` DDL schema check + OpenAPI negative check (เส้นทาง cheering เดิมต้องไม่ปรากฏนอก `/api/v1/stand`)
  - พัฒนา Python compiler และ shared golden fixtures ตาม TIMELINE-SPEC §8 รวมกรณีขอบ ADR-019. ใช้กฎ hand-state replay, empty overlap preview, lossless legacy cue edges และ pre-materialization budget ตาม TIMELINE-SPEC.
  - ขยาย rehearsal schemas/services/router ตาม API-SPEC §4.9/§4.14 รวม typed 030-compatible responses, ingress limits แยก NLE/legacy, metadata/lyrics, trash/restore, swap-history, row-sheet, patterns, published snapshot read และ layout-scoped live/heartbeat. เพิ่ม shared project-scoped guard ในทุก write service ตาม API-SPEC §2.3, dependency OCC, timeline reference guards, `zones_version` และ `STAND_LIVE` ให้ designer. Green import เก็บ display code และรายงาน tombstone collision.
- **Scope (Phase 1 Rollout Prerequisite — Frontend Cache Security Patch, Finding #2):**
  - อัปเดต `frontend/src/stores/auth.ts` และ `frontend/src/views/stand/SeatReview.vue` ก่อนหรือพร้อม rollout Phase 1: ล้างคีย์ `stand:review:v1:*`, ย้ายสู่ `stand:review:v2:u{userId}:{slug}:*` + `stand:active-user-id`, ผูก in-flight requests กับ `userId`, ตรวจ Hard TTL `12h` ทั้งตอนอ่านและระหว่าง render/playback, fallback เฉพาะ Network Error/`5xx`, ล้าง storage + state (`home`/`sheet`/`overview`) + หยุด playback ทันทีเมื่อ `401/403/404`/logout/สลับบัญชี, และเพิ่ม online revalidation (`visibilitychange`, `online`, เปลี่ยนเพลง, ทุก `60s`)
- **Acceptance Gate (ต้องผ่าน 100%):**
  - Seeded PostgreSQL `030 → 031` + idempotent migration rerun. ทำ 030 publish หลัง schema expand ขณะ flag off, ยืนยันว่า legacy writer ยังทำงาน, drain/pause แล้ว repair ID สองรอบ, ตรวจว่า ID คงเดิมและ cue/draft/assignments ไม่เปลี่ยน. ทดสอบ activation gate ปฏิเสธเมื่อมี writer เก่าหรือ ID ไม่ครบ และทุก publish หลังเปิด (รวม legacy) มี ID ใหม่. ตรวจ rollback target ของขั้น activate.
  - Always-run **synthetic Green 10×15 compatibility fixture** (multi-song, `show_code`, `movement_confirmed=False`, distinct signals on identical `targets`) ควบคู่กับ optional `STAND_GREEN_TEST_DATA` pilot
  - Real DB concurrency tests: first activation vs publish, stale takeover/heartbeat vs republish, zone update/delete vs save, reviewed dependency drift vs publish, lifecycle transition vs staff write ตาม lock order. ทดสอบ heartbeat wrong sequence/wrong release ของ actor เดียวกันและ conductor read ได้ published cues หลังแก้ draft.
  - HTTP/DB security and integrity: role × lifecycle ทุก write family (รวม project-scoped props/actions), student zero-seat `403`, overview allowlist/revocation, student live multi-layout/seat changes, dependency OCC และ legacy release fallback. ทดสอบ 030 typed wire contract กับ shipped frontend, chunked/body limits กับสอง authoring modes, compiler expansion/issue cap, lossless hydration และ legacy song เกินเพดาน NLE ที่ยัง edit/publish ได้. รัน boundary checks และ fixtures ตาม TIMELINE-SPEC §8.
  - Frontend Vitest และ Playwright cache security gate: shared-device switch, legacy-key purge, terminal authorization failure, expiry/open-tab revalidation และ delayed response. รัน Playwright อีกครั้งกับ 031 backend จริงโดยใช้ shipped 030 frontend สำหรับ dashboard/equipment/song edit/publish/review. บันทึกคำสั่ง live-backend และ fixtures ใน Phase 1 plan.
- **Verification Commands:**
  ```bash
  docker compose -f docker-compose.test.yml up -d test_db test_redis
  docker compose -f docker-compose.test.yml run --rm test_runner pytest tests/test_stand_boundary.py tests/test_stand_timeline_compiler.py tests/test_stand_rehearsal.py tests/test_stand_live.py tests/test_stand_migration_031.py tests/test_stand_concurrency.py tests/test_stand_projects.py tests/test_stand_layouts.py tests/test_stand_catalog.py
  bash scripts/test-stand-deploy-guard.sh
  cd frontend && npm run type-check && npm run lint && npm run test:unit && npm run build && npm run test:e2e -- stand-review.spec.ts
  ```

  - รัน real-backend scenario (`frontend/e2e/stand-real-backend.spec.ts`) และ mixed-version `8935cae` fixture (`STAND_030_BACKEND_DIR`) ตาม [phase-01-backend.md](implementation/phase-01-backend.md) §7.1 (ผ่านแล้วบน local test stack; live Docker Swarm rollout convergence & automatic rollback ตรวจจริงตอน deploy ตาม §6)

---

### Phase 2 — Frontend Compiler Parity, Boundary Lint & Clean Management UI (`✅ Implemented & Verified`)

ผลแก้ไข Independent Code Review อยู่ใน [Phase 2 implementation plan §9](implementation/phase-2-frontend-parity-management-ui.md#9-independent-code-review-resolution)
- **Dependencies:** Phase 1 · **Execution Plan:** [phase-2-frontend-parity-management-ui.md](implementation/phase-2-frontend-parity-management-ui.md)
- **Scope:**
  - `✅ Done (Subphase 2B)`: สร้าง `frontend/src/lib/stand/timelineCompiler.ts` + `metronome.ts` (integer `beatToMs`, Web Audio Lookahead Clock + Tap Tempo outlier filter). Vitest ตรวจครบ 18/18 shared golden fixtures ของ TIMELINE-SPEC §8 + unit/parity tests (`standTimelineCompiler.spec.ts` 30/30, `standMetronome.spec.ts` 10/10) เปิด Dual-Runtime Parity สมบูรณ์
  - `✅ Done (Subphase 2A — Finding #15)`: ขยาย `frontend/eslint.config.ts` ด้วย normalized-path inline rule `stand/no-pixel-imports` ครอบ `views|components|layouts|services|lib|composables/stand/**/*.{vue,ts,mts,tsx}` + `router/stand.{ts,mts,tsx}`, บล็อก alias/relative (รวม `./../` และ traversal), re-export, TS type import และ dynamic `import()` (quoted + constant template literals) ข้ามไป Pixel และบล็อก Stand import `SeatMapEditor.vue` พร้อม 25 negative/positive tests ใน `frontend/src/__tests__/standBoundaryLint.spec.ts`
  - `✅ Done (Subphases 2C–2F)`: ปรับ `services/stand/rehearsal.ts` (+ additive `kind`/`subtitle`/`notes`/`default_beats` บน `SongReadOut`), `useRehearsalWorkspace.ts`, `StandShell.vue` (5 แท็บใหม่ + live `LifecycleBadge` sync), `StandView.vue` (4 การ์ดพร้อมโชว์ + 3 โหมดผัง), `SongbookView.vue` (ลำดับเพลง drag+↑/↓, BPM/`6/8`/`count_in_beats`, Tap Tempo, เมโทรนอม Web Audio, เนื้อร้องพร้อม `lyric_line_map` + destination remap/`422` confirmation, ถังขยะ `songs/trash` ใช้ `PATCH .../meta`), `AnalyticsView.vue` (คลังอุปกรณ์ + Buffer % + จัดของรายแถว + `.st-mobile-top` print fix), `BadgesView.vue` (ประวัติการสลับจาก `swap-history` + cursor pagination + QR `/stand/e/{slug}` ปลอด PII + `STAND_ROSTER` gating), และ `SettingsView.vue` (ปุ่ม lifecycle ตรง `LIFECYCLE_ALLOWED` + รายงาน `deleted_song_exists`)
  - `✅ Done (Subphases 2E & 2G)` **Continuity Bridge:** แยกตัวแก้คิวเดิมไว้ใน `LegacyCueSheetDrawer.vue` ที่เปิดจากหน้าใบเพลงสำหรับ legacy songs และอัปเดต `frontend/e2e/stand-review.spec.ts` + `frontend/e2e/stand-real-backend.spec.ts` ให้ทดสอบ flow สร้าง/แก้/เผยแพร่ครบ 100%
- **Acceptance Gate:** `✅ Verified` — Python/TS Golden Fixtures ตรงกัน 18/18 (`test_stand_timeline_compiler.py` `26/26` + `standTimelineCompiler.spec.ts` `30/30`), ESLint boundary (`25/25`), Frontend 4 Gates (`29` ไฟล์ / `349` unit tests), `stand-review.spec.ts` (`11/11`), Full Mocked E2E (`41 passed, 1 skipped`), Real-Backend Browser Gate (`stand-real-backend.spec.ts` `1/1` บน FastAPI `031` + PostgreSQL), และ Backend Pytest (`102 passed, 1 skipped`).
- **Verification Commands:**
  ```bash
  cd frontend && npm run type-check && npm run lint && npm run test:unit && npm run build && npm run test:e2e -- stand-review.spec.ts
  ```

---

### Phase 3 — Studio MVP & Legacy Continuity (`✅ Implemented & Verified`)

ผลแก้ไข Independent Review อยู่ใน [Phase 3 implementation plan §9](implementation/phase-3-studio-mvp.md#9-independent-review-resolution)
- **Dependencies:** Phase 2 · **Execution Plan:** [phase-3-studio-mvp.md](implementation/phase-3-studio-mvp.md)
- **Scope:**
  - `✅ Done (Subphase 3A)`: เพิ่ม `.stand-studio-dark` ใต้ `.stand-root` ใน `styles/stand.css` และเสริม `v-memo`, `onionColors`, `showZoneOverlay`, และ dark contrast ใน `RehearsalSeatGrid.vue`
  - `✅ Done (Subphases 3B–3C)`: สร้าง `lib/stand/studioOps.ts` (pure immutable NLE ops: Split ไม่สั่งท่าซ้ำ, Duplicate snapshot `base_held`, strict Merge ตาม ADR-019 Finding #5, คง `overlay_tracks`/`sections`/`lyric_sync_locked`), `services/stand/studioDraftCache.ts` (`stand:studio:draft:v1:u{userId}:s{songId}`, TTL 12h + drift classifier), และ `composables/stand/useStudioEditor.ts` (3-layer state, 60fps playback + Web Audio metronome, 50-step Undo/Redo + drag transaction coalescing, `1.5s` debounced autosave, OCC + 4-revision publish)
  - `✅ Done (Subphases 3D–3E)`: สร้าง `StudioAssetBin.vue`, `StudioInspector.vue`, `StudioTimeline.vue` (`main_clips` + `lyric_blocks`, `NLE Timeline` ↔ `Quick Step Table`, Playhead `translate3d`), `StandStudioView.vue` (`/stand/:projectId/studio/:songId`, พาเนลพับ `[` `]`, Dirty Guards, Oversized Legacy Banner, Crash-Recovery Banner), ลงทะเบียน fullscreen route ใน `router/stand.ts`, และเปิด `เปิดใน Studio` + `+ สร้างเพลงใหม่ (Studio)` ใน `SongbookView.vue` พร้อมคง `LegacyCueSheetDrawer.vue` ถาวรสำหรับเพลงที่ยังไม่แปลง/เกินเพดาน (รวม `?legacySong=` auto-open และแก้ `StandShell.vue` `:key="route.path"`)
  - `✅ Done (Subphase 3F)` **Real-backend legacy gates:** ผ่านครบทั้ง Gate A (convertible legacy hydrate → save v1 → `SeatReview` ยังเห็น release เดิม → publish → `SeatReview` เห็นคิวใหม่) และ Gate B (oversized `260`-cue legacy → Studio blocker banner → `LegacyCueSheetDrawer` edit & publish → `SeatReview` เห็นคิวใหม่) บน FastAPI `031` + PostgreSQL (`STAND_STUDIO_V1_WRITES_ENABLED=true`)
- **Acceptance Gate:** `✅ Verified` — Frontend 4 Gates (`vue-tsc` 0 errors, `lint` 0 errors, Vitest `34` ไฟล์ / `394` tests, `vite build`), `stand-review.spec.ts` (`14/14`), Full Mocked E2E (`44 passed, 2 skipped`), Real-Backend Phase 3 Gate (`stand-real-backend.spec.ts` `2/2` บน FastAPI `031` + PostgreSQL), และ Backend Stand Pytest (`102 passed, 1 skipped`).
- **Verification Commands:**
  ```bash
  cd frontend && npm run type-check && npm run lint && npm run test:unit && npm run build && npm run test:e2e -- stand-review.spec.ts
  docker compose -f docker-compose.test.yml run --rm test_runner pytest tests/test_stand_timeline_compiler.py tests/test_stand_rehearsal.py tests/test_stand_boundary.py
  ```

---

### Phase 4 — Advanced Studio Features (Overlay Tracks, Wave Generator, Patterns & Ripple/Rolling Trim) (`✅ Implemented` · Final approval and Git checkpoint pending)
- **Dependencies:** Phase 3 · **Execution Plan:** [phase-4-advanced-studio.md](implementation/phase-4-advanced-studio.md)
- **Scope:**
  - `✅ Done (Subphases 4A–4B)`: ส่งออก pure compiler helpers (`resolveOverlayTargetSeats`, `expandWaveGroups`) ใน `lib/stand/timelineCompiler.ts`, เพิ่ม `fetchPatterns`/`savePatterns` ใน `services/stand/rehearsal.ts`, และสร้าง `lib/stand/studioAdvancedOps.ts` (overlay tracks/clips ≤16/128/512, `reconcileTrackContinuations`, `bakeWaveOverlayClip`, `sections` ≤32, `SavedPattern` Copy-on-Apply, Ripple Edit 3-case interval math + Sync-Lock, Rolling Trim)
  - `✅ Done (Subphase 4C)`: ขยาย `composables/stand/useStudioEditor.ts` รองรับ 4-type mutually exclusive selection, single-Undo Wave/Bake Wave, `editMode` (`normal`/`ripple`/`rolling`), `savedPatterns` OCC `patterns_version` พร้อม safe `layout.updated_at` sync ตาม `ADR-019` Finding `#8` และ overlay-aware `jumpToIssue`
  - `✅ Done (Subphases 4D–4F)`: สร้าง `StudioWaveModal.vue` (6 ทิศทาง + live preview จาก compiler helpers), เพิ่มแท็บ **`แพทเทิร์น`** ใน `StudioAssetBin.vue`, อัปเกรด `StudioTimeline.vue` (interactive `overlay_tracks` เต็มรูปแบบแทนที่ read-only, `Sections` lane, `ปกติ`/`Ripple`/`Rolling`, `🔒 Sync-Lock`, `🔇 Mute`, Rolling handles, `pointercancel` transaction cancel) และ `StudioInspector.vue` (OverlayClip/Wave/Bake Wave/Continuation, SectionMarker, `+ บันทึกแพทเทิร์น`), และเชื่อมครบใน `StandStudioView.vue` พร้อม Mocked + Real-Backend E2E
- **Acceptance evidence** — ชุดตรวจ Phase 4 ผ่านบน working tree รวม Phase 4–5 หลังแก้ live polling. ข้อจำกัดที่ทราบคือ section marker ที่อยู่เลย ruler อาจเลือกกลับไม่ได้. ดู [Phase Completion and Handoff](implementation/phase-4-advanced-studio.md#10-phase-completion-and-handoff) และ [Independent Review Resolution](implementation/phase-4-advanced-studio.md#9-independent-review-resolution).
- **Verification Commands:**
  ```bash
  (cd frontend && npm run type-check && npm run lint && npm run test:unit && npm run build && npm run test:e2e)
  docker compose -f docker-compose.test.yml run --rm test_runner pytest tests/test_stand_timeline_compiler.py tests/test_stand_rehearsal.py tests/test_stand_boundary.py
  ```
- **Real-backend gate** ใช้ FastAPI `031` และฐานทดสอบตาม [Phase 4 execution plan §6](implementation/phase-4-advanced-studio.md#6-detailed-subphases-4a4g).

---

### Phase 5 — Live Conductor, Student Review Live Upgrade & 3-Mode Printing (`Implemented · Local checks passed · Final approval and Git checkpoint pending`)
- **Dependencies:** Phase 4 · **Execution Plan:** [phase-5-live-conductor-review-printing.md](implementation/phase-5-live-conductor-review-printing.md)
- **Scope:**
  - `✅ Done (Subphases 5A–5C)`: เพิ่ม Phase 5 typed API contracts (`rehearsal.ts`), `playbackRate` (`0.5x..1.15x`) บน `LookaheadMetronome`, `lib/stand/liveHelpers.ts`, `standViewer` route-memory guard (`router/index.ts`, `routeMemory.ts`), `composables/stand/useLiveConductor.ts`, และ `LiveConductorView.vue` (`/stand/:projectId/live`, `.stand-studio-dark`, snapshot-first `GET .../release`, `Manual/Hold` + 1-2-3-4 count-in, `Local Auto-BPM` `>= 500ms` coalescing throttle, `30s` heartbeat, `2s` observer poll, `409` takeover/release-mismatch/seq-conflict handling) พร้อม `<RouterLink>` คุมซ้อมสดบน `StandView.vue`
  - `Implemented (Subphase 5D)`: สร้าง `composables/stand/useStudentLiveSync.ts` และอัปเกรด `SeatReview.vue` (opt-in layout-scoped `2s` live polling `/review/{slug}/live?layout_id=` แยกจาก Auto-BPM, multi-layout selector, reconnect same-`seq` sync, `release_id` reload, `my_seat_key` seat swap discard, `is_stale` banner, **Finding #2 open-overview recheck** แยกจาก live poll `200`, ความเร็ว `0.5x..1.15x` + metronome + changed-only filter + `useWakeLock`)
  - `✅ Done (Subphase 5E)`: อัปเกรด `GalleryView.vue` รองรับการพิมพ์ A4 ครบ 3 มุมมองจาก `GET /layouts/{layout}/row-sheet?source=published|draft` และ `seat-preview` (ค่าเริ่มต้น `published`; ป้าย `DRAFT — ยังไม่เผยแพร่` ชัดเจนเมื่อ `draft`; แก้ `@media print` `:global(.st-mobile-top)`)
- **Acceptance evidence** — ผ่าน regression สำหรับการสลับผังระหว่างโหลด, การเพิกถอน overview ขณะ live poll คืน `200`, การเพิกถอนใบเพลงระหว่างรอคิว, คำสั่ง Start ข้ามผัง และการสลับแหล่งข้อมูลใบพิมพ์. Chromium ยืนยัน PDF A4 ทั้งสามมุมมองจาก Published และ Draft. [ผลตรวจรับล่าสุด](implementation/phase-6-regression-benchmark-signoff.md#112-verification)
- **Verification Commands:**
  ```bash
  cd frontend && npm run type-check && npm run lint && npm run test:unit && npm run build && npm run test:e2e -- stand-review.spec.ts
  docker compose -f docker-compose.test.yml run --rm test_runner pytest tests/test_stand_rehearsal.py tests/test_stand_live.py tests/test_stand_concurrency.py tests/test_stand_boundary.py
  ```

---

### Phase 6 — Cross-Module Regression, Performance Benchmark & Stand Studio Sign-Off (Implemented · Sign-off open)
- **Dependencies** — Phase 5, disposition of the open performance and visual acceptance items, final approval, and a reviewed Git checkpoint. The current working tree contains Phases 4–6 together. [Completion report](implementation/phase-6-regression-benchmark-signoff.md#11-completion-report-after-independent-review)
- **Independent review** — Fixed Gallery source switching, inactive Student Live Follow cache invalidation, queued Conductor commands across layout switches, stale seat gradients, and compiler handling of explicit empty targets. All seven functional regression cases reproduced before the fixes and passed afterward.
- **Regression evidence** — Backend **301 passed, 1 optional skip**. Vitest **465 passed**. Mocked Playwright **53 passed**, with six real-backend cases run separately. Type check, lint, Vite build, and local deploy/rollback guard passed. [Verification results](implementation/phase-6-regression-benchmark-signoff.md#112-verification)
- **Performance acceptance** — The updated Chromium benchmark checks the rendering update and measures playhead frame cadence. The final 500-seat median was **20.00 ms** against `< 16 ms`. The strict 500-seat gate remains open under ADR-016. [Benchmark results](implementation/phase-6-regression-benchmark-signoff.md#112-verification)
- **Visual acceptance** — All six Chromium A4 PDFs passed the source and page-size checks. At `360 px`, SeatReview had no horizontal overflow. Its `0.5×` button measured **28 px** tall against the **44 px** target. [Visual evidence](implementation/phase-6-regression-benchmark-signoff.md#112-verification)
- **Real backend** — **6/6** browser tests passed on a disposable migration `031` database. Sustained live polling measured **2,259 ms p95** over 20 transitions with **zero** `429` responses. [Verification results](implementation/phase-6-regression-benchmark-signoff.md#112-verification)
- **Verification Commands:**
  ```bash
  docker compose -f docker-compose.test.yml up -d test_db test_redis
  docker compose -f docker-compose.test.yml run --rm -e STAND_ENFORCE_PERF_BUDGET=1 test_runner pytest -q -rs
  bash scripts/test-stand-deploy-guard.sh
  (cd frontend && npm run type-check && npm run lint && npm run test:unit && STAND_ENFORCE_PERF_BUDGET=1 npx vitest run src/__tests__/standBenchmark.spec.ts && npm run test:e2e && STAND_ENFORCE_PERF_BUDGET=1 npx playwright test e2e/stand-performance.spec.ts --workers=1)
  ```

---

## 3. Test Strategy & Verification Matrix

| ชั้น | เครื่องมือ | ครอบอะไร |
|---|---|---|
| Backend unit & compiler | `pytest` (`test_stand_timeline_compiler.py`) | `stand_timeline_golden.json` (TIMELINE-SPEC §8), integer `beat_to_ms`, two-register reducer, wave/sparse grouping, Ripple bounds, expansion caps |
| Backend integration, upgrade & concurrency | `pytest` + `docker-compose.test.yml` | Seeded `030 → 031` upgrade + rerun, `STAND_STUDIO_V1_WRITES_ENABLED` mixed-version, synthetic Green 10×15 fixture, real DB concurrency (live/publish/takeover/zone), Role × Lifecycle matrix, `overview_enabled` allowlist, zero-seat `403`, NLE/legacy actual-byte ingress (`413`), live rate limits |
| Boundary | `test_stand_boundary.py` + `eslint.config.ts` | AST alias/relative imports, case-insensitive SQL scanner + CTE/`FOR UPDATE`/`DO UPDATE`, `031` DDL, OpenAPI negative check, ESLint `lib/stand` & `composables/stand` + `SeatMapEditor.vue` block |
| Frontend unit & parity | `vitest` (`npm run test:unit`) | Phase 1: `SeatReview` cache security (`v1` purge, `userId` scoping, `12h` TTL, `401/403/404` clear, online revalidation, delayed in-flight discard) · Phase 2+: `timelineCompiler.ts` parity ตาม TIMELINE-SPEC §8 + `metronome.ts` |
| Frontend gates & E2E | `vue-tsc`, `oxlint`+`eslint`, `vite build`, Playwright + real-backend integration | Phase 1 030 wire/cache security gates → Phase 2 drawer → Phase 3 Studio and legacy fallback → Phase 4 advanced authoring, publication and SeatReview → Phase 5 Live/Print → Phase 6 cross-module sign-off |
| Performance | benchmark (Phase 6) | Interactive TypeScript compile median `< 3 ms` and authoritative Python median `< 15 ms` for 150 seats, playhead `60fps` (`translate3d`), frame-switch median `< 16 ms` for 150–500 seats, and live polling `p95 <= 2.5s` |

---

## 4. Post-Redesign / Deferred Gate (`⏸️ Deferred`)

รายการจากสเปก v1 เดิมที่แยกเกณฑ์รับงานออกจาก Phase 6 อย่างชัดเจน (ดู `SPEC.md` §11.2):
- **ARQ Worker Export 5 ชุด** (`workers/stand_export.py` + `EXPORTS.md`: storyboard, inventory, packing, badge, songsheet) — **Prerequisite ก่อนเริ่มเฟส:** ต้องปิด **Finding #18** (reconcile watermark policy กับ `SPEC.md` §10 และเปลี่ยนสูตรข้อมูลจาก `pattern_id`/`grid_*` เป็น `equipment` + compiled `release`/`frames`)
- **Full Legacy `public.*` Cheering Migration & Cutover** (`IMPORT-AND-MIGRATION.md` §4–§9) — **Prerequisite ก่อนเริ่มเฟส:** ต้องปิด **Finding #17** (ทำความสะอาดลิงก์ไฟล์ Pixel ที่ถูกลบแล้ว, ข้อความ rollback legacy UI ที่ขัด `ADR-014`, และอ้างอิง test harness `_STAND_TABLES` ใน `ARCHITECTURE.md` §8) พร้อม backup + ADR แยกก่อน drop ตาราง `014`–`021`
- **Showcase 3 แท็บ & Fullscreen Cinema Player** (`CinemaPlayer`, `/stand/showcase/:slug`, IG Story 9:16 client export)
- **Audio / Video Upload Sync** (`POST /songs/{id}/audio`, `video`, waveform — `ADR-016`)
- **Dedicated `<canvas>` SeatGrid Renderer** (พิจารณาเฉพาะเมื่อ benchmark จริงบนผัง `> 1,000` ช่องสลับคิวเกิน `16ms`)
- **Project-Wide Choreography Live (`layout_id IS NULL`)** — ต้องกำหนด authorization contract เฉพาะก่อนเปิดใน Live
- **Post-v1 Backlog:** Google Sheets OAuth/Service Account, `024` live-ref pattern version pinning, Pixel text stamp (`FR-UI-8`), Real-time multiplayer editing (CRDT/OT), Full offline PWA cold reload
