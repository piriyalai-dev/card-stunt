# Phase 5 Implementation Plan — Live Conductor, Student Review Live Upgrade & 3-Mode A4 Printing

> **สถานะ:** Implemented. Local acceptance checks passed. Final approval and the combined Phase 4–5 Git checkpoint are pending. [Acceptance evidence](#10-phase-completion-and-handoff)
> **ฐานโค้ดอ้างอิง:** Branch `main` @ `d79d93c` (Merge PR #38 `feat/stand-phase3-studio-mvp`) + working tree ของ Phase 4 (`19` modified, `5` untracked files; ผ่านการตรวจตาม [phase-4-advanced-studio.md](phase-4-advanced-studio.md#10-phase-completion-and-handoff) แล้ว รออนุมัติขั้นสุดท้ายและ Git checkpoint)
> **ขอบเขต:** ส่งมอบ **Phase 5** ตาม [ROADMAP.md](../ROADMAP.md) — `LiveConductorView` (`/stand/:projectId/live`, `.stand-studio-dark`), อัปเกรด `SeatReview.vue` (Live Sync Adaptive Polling + Open-Overview Recheck Gate ของ Finding #2 + Practice Mode `0.5x..1.15x` / Metronome / Changed-Only Filter / Wake Lock) + `router/index.ts` guard cleanup, และ `GalleryView.vue` 3-Mode A4 Printing (`published` default vs `draft`)
> **กฎ Anti-Bloat:** อ้างอิงสัญญาจากเอกสาร canonical โดยไม่คัดลอกนิยามซ้ำ · **0 Backend production code changes · 0 DB migrations** (สัญญาและ endpoint Phase 5 ทั้งหมดสร้างและผ่านเทสต์แล้วใน Phase 1)

---

## 1. Goal & Entry Criteria

### 1.1 เป้าหมายของ Phase 5

1. **`LiveConductorView` (`/stand/:projectId/live`, fullscreen `.stand-studio-dark` — `ADR-015`, `ADR-017`, `ADR-018`, `ADR-019`):**
   - เปิดจากปุ่มลัด `คุมซ้อมสด` บน `StandView.vue` (แสดงเฉพาะผู้ที่มีสิทธิ์ `canRunLive` ตาม Role × Lifecycle matrix)
   - ใช้กฎ **Snapshot-First & Atomic Release Pinning** (`API-SPEC.md` §4.9): โหลด `GET /api/v1/stand/layouts/{layout}/songs/{song}/release` ก่อนแสดง NOW/NEXT และก่อนยิง `PUT /layouts/{layout}/live` เสมอ — ห้ามประกอบคิว/เฟรมจาก draft `GET /songs/{song}`
   - รองรับ 2 โหมดการเดินคิว:
     - **`Manual Step / Hold` (ค่าเริ่มต้น):** เดินคิวทีละขั้น, ข้ามคิว, กด `Hold`, ปุ่ม **"เคาะนับเข้า 1-2-3-4"** (Web Audio `LookaheadMetronome` ภายในเครื่อง ไม่ยิง network write) พร้อม fallback `"🔇 แตะเพื่อเปิดเสียงเคาะจังหวะ"`
     - **`Local Auto-BPM`:** คำนวณระยะเวลาคิวตาม `timing_mode` ของ snapshot (`integer_beat_v1` ใช้ `beatToMs` แบบ boundary-difference; `legacy` ใช้สูตร legacy) และยิง `PUT /live` **เฉพาะเมื่อเปลี่ยนคิว** พร้อม coalescing throttle `>= 500ms` (ไม่เกิน 1 write in-flight และไม่ซิงก์นาฬิกาบีตข้ามเครือข่าย)
   - รักษาความสอดคล้องของ concurrency & release pinning: ส่ง `POST /live/heartbeat` ทุก `30s` พร้อม `{expected_seq, expected_release_id}` โดยไม่เพิ่ม `seq`, รองรับ `409 ERR-STAND-LIVE-CONTROLLED-BY-OTHER` → ยืนยัน `takeover=true`, `409 ERR-STAND-LIVE-RELEASE-MISMATCH` → โหลด snapshot ใหม่ก่อนสั่งต่อ, `409 ERR-STAND-LIVE-SEQ-CONFLICT` → สลับเป็นโหมดดูอย่างเดียว (Observer) พร้อมโหลดสถานะล่าสุด, และส่ง `expected_release_id` ปัจจุบันเมื่อสั่งหยุด (`is_active: false`)
2. **`SeatReview.vue` Live Sync, Finding #2 Overview Recheck & Practice Upgrade (`/stand/e/:slug` + `router/index.ts`):**
   - **แยกโหมดตามคิวซ้อมสดออกจาก Auto-BPM เด็ดขาด (`ADR-017`):** ค่าเริ่มต้นปิดอยู่ (opt-in สวิตช์ `"ตามคิวซ้อมสด"`); เมื่อเปิดจะหยุด Auto-BPM/เมโทรนอมทันที และทำ layout-scoped adaptive polling `GET /api/v1/stand/review/{slug}/live?layout_id={id}` ทุก `2s` (sequential non-overlapping, latest-wins coalescing `p95 <= 2.5s`)
   - **Multi-layout, Reconnect, Release Pinning & Seat Swap Safety (`Finding #10–#11`):** เลือกผังได้เมื่อนักเรียนมีที่นั่ง active มากกว่า 1 ผัง; เมื่อกลับมาออนไลน์/แท็บ visible/ฟื้นจาก stale ให้ sync คิวทันทีแม้ `seq` ไม่เปลี่ยน; เมื่อ `release_id` เปลี่ยนให้ทิ้ง `overview` และโหลด `GET /review/{slug}` + `GET /review/{slug}/{song}` ใหม่ก่อนนำ `frame_index` ไปแสดง; เมื่อ `my_seat_key` เปลี่ยนให้ล้าง state/cache เก่าและโหลดที่นั่งใหม่ทันที; เมื่อ `is_stale === true` (`> 120s`) แสดงแบนเนอร์พร้อมปุ่มลัด `"สลับไปซ้อมเอง"`
   - **ปิด Phase 5 Gate ของ Finding #2 (`ARCHITECTURE.md` §6):** ขณะตามคิวสดและเปิดภาพรวม (`overview`) ค้างอยู่ ให้ revalidate สิทธิ์ผ่าน `GET /review/{slug}/{song}?overview=true` เมื่อ reconnect/กลับมาเห็นแท็บ, เปลี่ยน song/seat/release, และทุก `60s` ขณะออนไลน์ โดย live poll `200` **ไม่ต่ออายุสิทธิ์ overview**; ทิ้ง `overview` ทันทีเมื่อ scope เปลี่ยนหรือ response ล้าสมัย; หากได้รับ `401`/`403`/`404` ให้ล้าง `overview` + cache/state ตามกฎ revocation (ยืนยันด้วย Playwright ว่าเมื่อ server ปิด `overview_enabled` ขณะ live poll ยัง `200`, ภาพเต็มหายภายในรอบ recheck)
   - **Practice Mode Upgrade (`UI-SPEC.md` §12, `FR-VIEWER-4..5`):** ความเร็ว `0.5x / 0.75x / 1.0x / 1.15x`, Web Audio `LookaheadMetronome` รองรับ `playbackRate` + Autoplay fallback, คำนวณระยะเวลาคิวตรงตาม `timing_mode` ของ release, สวิตช์ `"กรองเฉพาะคิวที่เปลี่ยน"`, และ Screen Wake Lock (`useWakeLock`, ซ่อนเมื่อเบราว์เซอร์ไม่รองรับ)
   - **`router/index.ts` Route-Memory Guard:** ป้องกันไม่ให้ route ที่มี `meta.standViewer === true` (`/stand/e/:slug`) ถูกบันทึกทับ `routeMemory` ของฝั่งผู้ดูแล/สตาฟ (และคง `requiresAuth: true` ของ `stand-review` ตามนโยบาย Warm-Cache ใน ADR-017)
3. **`GalleryView.vue` 3-Mode Inspection & A4 Printing (`published` default vs `draft`):**
   - ตัวเลือกแหล่งข้อมูลร่วมกันทั้ง 3 มุมมอง: **`ฉบับเผยแพร่ (Published)` (ค่าเริ่มต้น)** และ **`ฉบับร่าง (Draft)`** พร้อมแบนเนอร์ **`DRAFT — ยังไม่เผยแพร่`** ชัดเจนทั้งบนจอและในใบพิมพ์ A4 เมื่อเลือก `draft`
   - ครบ 3 มุมมองตาม `UI-SPEC.md` §7 และ `API-SPEC.md` §4.14:
     1. `👤 รายที่นั่งมุมน้อง` — ใช้ `GET /layouts/{layout}/songs/{song}/seat-preview?seat=...&source=published|draft` (และผังสีจาก `release` เมื่อ `published` หรือ `song` เมื่อ `draft`)
     2. `📋 ใบเช็กแถวพี่สตาฟ` — ใช้ `GET /layouts/{layout}/row-sheet?source=published|draft` แสดงตารางรายชื่อ/จัดของรายแถว + สรุปสีประจำแถวรายคิว
     3. `🥁 ใบคิวพี่กลองและต้นเสียงทั้งโชว์` — ใช้ `GET /layouts/{layout}/row-sheet?source=published|draft` แสดงลำดับเพลงทั้งโชว์, BPM, meter, `count_in_beats`, เวลารวม, คำไฮไลต์สัญญาณ และคิวกลอง/เปลี่ยนเพลง พร้อมสั่งพิมพ์ A4
   - แก้บั๊ก `@media print` ใน `GalleryView.vue` (เปลี่ยน `:global(.st-mobile-header)` → `:global(.st-mobile-top)`) และจัดเลย์เอาต์ A4 portrait ให้สะอาด

### 1.2 Entry Criteria (ก่อนเริ่มลงมือเขียนโค้ด Subphase `5A`)

- [ ] **Phase 4 Final Approval & Git Checkpoint:** อนุมัติ Phase 4 และสร้าง commit/checkpoint จาก working tree ปัจจุบันก่อนเริ่ม branch/commit ของ Phase 5 (อ้าง [phase-4-advanced-studio.md §10.3](phase-4-advanced-studio.md#103-limitations-and-phase-5-dependencies))
- [x] **Phase 1 Backend Live, Release Snapshot, Student Poll & Row-Sheet Contracts Verified:** ตรวจยืนยันจากโค้ดจริงแล้วว่า endpoint, response model, lock order, rate limit และเทสต์ฝั่ง backend (`test_stand_live.py`, `test_stand_rehearsal.py`, `test_stand_concurrency.py`) ครบ 100%
- [x] **Phase 1–4 Frontend Baseline Verified:** `427` Vitest passed (`36` files), `47 passed / 3 skipped` mocked E2E, `3 passed` real-backend E2E, `102 passed / 1 skipped` backend pytest (อ้าง [phase-4-advanced-studio.md §10.2](phase-4-advanced-studio.md#102-final-verification))
- [ ] **ก่อนเริ่ม Subphase `5A`:** รัน `cd frontend && npm run type-check && npm run lint && npm run test:unit && npm run build` ยืนยัน baseline เขียวหลัง Phase 4 Git checkpoint

---

## 2. Codebase Verification (`CLAUDE.md` Rule 4 Check)

ผลการตรวจโค้ดจริงและชุดทดสอบบน `main` @ `d79d93c` (+ Phase 4 working tree):

| ส่วนระบบ | ไฟล์จริงที่ตรวจสอบ | ข้อเท็จจริงที่ยืนยันแล้วซึ่งกำหนดดีไซน์ Phase 5 |
|---|---|---|
| Backend Live & Release Snapshot APIs | `backend/routers/stand/rehearsal_router.py:103-112, 270-297`, `backend/services/stand/rehearsal_service.py:1627-1916`, `backend/models/stand/rehearsal_schemas.py:147-160, 376-407`, `backend/tests/test_stand_live.py` | **พร้อมใช้ 100% (ไม่ต้องแก้ backend):**<br>1. `GET /layouts/{layout}/songs/{song:int}/release` คืน `PublishedReleaseOut` (`Cache-Control: private, no-store`) รวม `{layout_id, song_id, release_id, published_version, layout_meta, count_in_beats, timing_mode, sheet, frames}` ใน snapshot เดียว<br>2. `GET /layouts/{layout}/live` คืน `LiveStateOut` (`is_active`, `is_stale`, `song_id`, `release_id`, `frame_index`, `mode`, `seq`, `controller_id`, `controller_name`, `heartbeat_at`, `updated_at`)<br>3. `PUT /layouts/{layout}/live` (rate limit `180/min/user/layout`) บังคับ `expected_seq`, `expected_release_id`, `takeover`, และ **ข้อสำคัญตอน Stop (`is_active: false`)**: `rehearsal_service.py:1786-1791` บังคับว่าเมื่อ live row active อยู่ `expected_release_id` ต้องตรงกับ `live_state.release_id` ปัจจุบัน (ส่ง `null` จะได้ `409 ERR-STAND-LIVE-RELEASE-MISMATCH`)<br>4. `POST /layouts/{layout}/live/heartbeat` (rate limit `180/min/user/layout`) รับ `{expected_seq, expected_release_id}`, ตรวจทั้งสอง token ใต้ lock, คืน `{ok, seq, heartbeat_at}` โดยไม่เพิ่ม `seq` |
| Backend Student Review & Live Poll APIs | `backend/routers/stand/rehearsal_router.py:356-405`, `backend/services/stand/rehearsal_service.py:2203-2374`, `backend/models/stand/rehearsal_schemas.py:409-465` | **พร้อมใช้ 100% (ไม่ต้องแก้ backend):**<br>1. `GET /review/{slug}/live` ลงทะเบียนก่อน `/review/{slug}/{song:int}` แล้ว (rate limit `60/min/user`); เมื่อส่ง `?layout_id=` คืน `StudentLivePollStateOut` `{layout_id, my_seat_key, is_active, is_stale, song_id, release_id, frame_index, seq}` (คืน `403` ถ้าไม่มีที่นั่งบนผังนั้น); เมื่อไม่ส่งคืน `StudentLivePollMapOut` `{layouts: Record<string, StudentLivePollStateOut>}`<br>2. `GET /review/{slug}/{song:int}` คืน `StudentReviewSheetOut` ที่มี `seat_label`, `count_in_beats`, `timing_mode` (`integer_beat_v1`\|`legacy`), `release_id`, `layout_id`, `my_seat_key`<br>3. `GET /review/{slug}/{song:int}?overview=true` คืน `StudentOverviewOut` 8 ฟิลด์ allowlist (`release_id`, `published_version`, `rows`, `cols`, `row_direction`, `col_direction`, `frames`, `my_seat`) และคืน `403 ERR-STAND-FORBIDDEN` ทันทีเมื่อ `overview_enabled == FALSE` |
| Backend Row-Sheet & Seat-Preview APIs | `backend/routers/stand/rehearsal_router.py:115-128, 237-248`, `backend/services/stand/rehearsal_service.py:538-606, 1367-1621`, `backend/models/stand/rehearsal_schemas.py:309-345` | **ข้อค้นพบสำคัญ (Rule 4):**<br>1. `GET /layouts/{layout}/row-sheet?source=published\|draft` (ค่าเริ่มต้น `published`) คืน `{layout_meta, source, generated_at, rows, songs}` โดย `rows` คือ roster/packing ปัจจุบันเรียงตาม `row_order`, และ `songs[i]` มี `{song_id, show_code, title, bpm, meter, count_in_beats, release_id, is_published, layout_meta, cues}` โดยแต่ละ cue มี `{index, start_ms, duration_ms, beats, kind, signal, line, highlight, row_summary}` (`row_summary` ใช้ key เป็น string ของ `row_index` เช่น `"0"` → `string[]` สีที่ปรากฏในแถวนั้น)<br>2. **ไม่มีฟิลด์ `lyrics` array ใน `row-sheet`** (ตรงกับ `API-SPEC.md` §4.14) — มุมมองที่ 3 ของ `GalleryView.vue` จึงแสดง `cue.signal` พร้อมไฮไลต์ `cue.highlight` และเลขบรรทัด `บรรทัด {cue.line}` โดยไม่ต้องแก้ backend<br>3. `GET /layouts/{layout}/songs/{song}/seat-preview?seat=row,col&source=draft\|published` คืน `404` เมื่อ `source=published` แต่เพลงยังไม่เคยเผยแพร่ — UI ต้องแสดง empty/info state ที่เข้าใจง่าย |
| Frontend API Client Gap (`rehearsal.ts`) | `frontend/src/services/stand/rehearsal.ts:270-294, 603-705` | ยังไม่มี types/functions สำหรับ Live (`fetchLiveState`, `updateLiveState`, `sendLiveHeartbeat`, `fetchPublishedRelease`), Student Live Poll (`fetchStudentLiveState`, `fetchStudentLiveMap`), และ Row-Sheet (`fetchRowSheet`). นอกจากนี้ `StudentReviewSheet` ยังขาด `seat_label`, `count_in_beats`, `timing_mode` และ `StudentOverviewPayload` ยังขาด `release_id`, `published_version` — ต้องเติมใน Subphase `5A` |
| Metronome BPM Clamp vs Practice Speed (`0.5x..1.15x`) | `frontend/src/lib/stand/metronome.ts:194, 294, 327`, `frontend/src/__tests__/standMetronome.spec.ts` | **ข้อค้นพบสำคัญ (Rule 4):** `LookaheadMetronome` clamp `bpm` ไว้ที่ `[40, 240]` แต่ไม่มี `playbackRate` — หากเพลง `60 BPM` ถูกเล่นที่ `0.5x` (`30 BPM`) หรือ `220 BPM` ที่ `1.15x` (`253 BPM`) แล้วส่ง `effectiveBpm` เข้า `setTempo()` เสียงคลิกจะถูก clamp และหลุดจังหวะจากตัวนับคิว! ต้องเพิ่ม optional `playbackRate` (default `1.0`) + `setPlaybackRate()` ใน `LookaheadMetronome` โดยคง `TAP_TEMPO_MIN_BPM=40..240` ไว้สำหรับ `bpm` ฐาน |
| `StandView.vue` Live Shortcut Placeholder | `frontend/src/views/stand/StandView.vue:482-490`, `frontend/src/__tests__/standViewModes.spec.ts:173-185, 241` | มีปุ่ม disabled `คุมซ้อมสด (Phase 5)` รออยู่แล้วเมื่อ `ws.canRunLive.value === true` — ต้องเปลี่ยนเป็น `<RouterLink :to="{ name: 'stand-live', params: { projectId }, query: ... }">` และอัปเดต `standViewModes.spec.ts` (เพิ่ม route `stand-live` ใน test router + อัปเดต assertion) |
| `GalleryView.vue` Print Selector Bug | `frontend/src/views/stand/GalleryView.vue:324-337`, `frontend/src/layouts/stand/StandShell.vue:245`, `frontend/src/styles/stand.css:257` | **ข้อค้นพบสำคัญ (Rule 4):** `GalleryView.vue:328` ใช้ `:global(.st-mobile-header)` ซึ่งไม่มีใน DOM จริง (`StandShell.vue:245` ใช้ `.st-mobile-top` เช่นเดียวกับที่แก้ใน `AnalyticsView.vue:529` ตอน Phase 2) — ต้องแก้เป็น `:global(.st-mobile-top)` เพื่อให้หน้าพิมพ์บนจอแคบไม่ติดหัวบาร์มือถือ |
| `router/stand.ts` & `router/index.ts` | `frontend/src/router/stand.ts:1-76`, `frontend/src/router/index.ts:246-350`, `frontend/src/lib/routeMemory.ts:12-17` | 1. `router/stand.ts` ยังไม่มี route `/stand/:projectId/live` (`stand-live`)<br>2. `router/index.ts:292-296` อนุญาต `to.meta.standViewer === true` สำหรับ student แล้ว (แต่มีคอมเมนต์เก่า Phase 5)<br>3. **ข้อค้นพบสำคัญ (Rule 4):** `router/index.ts:342` บันทึก `saveRoute(to.fullPath)` ยกเว้นเฉพาะ `sso-callback` และ `viewer` แต่ยังไม่ยกเว้น `to.meta.standViewer === true` และ `routeMemory.ts:15` ยอมรับทุก `/stand/*` ทำให้ `/stand/e/:slug` หลุดเข้าไปทับ boot route memory ของฝั่งสตาฟได้ — ต้องกัน `to.meta.standViewer !== true` ใน `router/index.ts` (และกัน `/stand/e/` ใน `safeRestorableRoute` หากไม่กระทบ test เดิม) |
| `SeatReview.vue` Existing Cache & Test Compatibility | `frontend/src/views/stand/SeatReview.vue:1-369`, `frontend/src/services/stand/reviewCache.ts`, `frontend/e2e/stand-review.spec.ts:1-60, 253-460` | 1. `SeatReview.vue` ปัจจุบันใช้ `setTimeout` เดี่ยว `(60000 * beats) / bpm`, ยังไม่มี live follow, speed `0.5x..1.15x`, metronome, changed-only filter, `useWakeLock`, multi-layout picker, หรือ overview recheck ระหว่าง live follow<br>2. เทสต์ Phase 1 ใน `stand-review.spec.ts` ไม่ได้ mock `/review/{slug}/live` — ดังนั้น live follow **ต้องเริ่มต้นเป็น `false` (opt-in)** เสมอตาม `UI-SPEC.md` §12 เพื่อให้ทุกเทสต์ Phase 1–4 คงผ่าน 100% และไม่เปลืองแบตตอนซ้อมเอง |
| Shared Infrastructure & Boundary Lint | `frontend/src/lib/wakeLock.ts`, `frontend/src/components/stand/RehearsalSeatGrid.vue`, `frontend/src/styles/stand.css:58-122`, `frontend/eslint.config.ts:214-232`, `frontend/scripts/check-*.mjs` | `useWakeLock`, `RehearsalSeatGrid`, และ `.stand-root .stand-studio-dark` พร้อมใช้งานแล้ว · กฎ `stand/no-pixel-imports` ครอบไฟล์ใหม่ทั้งหมดใต้ `views\|components\|composables\|lib\|services/stand/**` อัตโนมัติ · ต้องเลี่ยง Tailwind `emerald/green/teal/lime-\d+` และ hex แบรนด์ Pixel ตาม `lint:colors` และ `lint:palette` |

---

## 3. Canonical Spec References

| เอกสาร | หัวข้อที่เป็นแหล่งอ้างอิงหลักสำหรับ Phase 5 |
|---|---|
| [ROADMAP.md](../ROADMAP.md) | Phase 5 Scope, Acceptance Gate & Verification Commands, §3 Test Strategy |
| [API-SPEC.md](../API-SPEC.md) | §2.2 (Role × Lifecycle Matrix + `STAND_LIVE`), §3 (`ERR-STAND-LIVE-*`, `ERR-STAND-FORBIDDEN`, `ERR-STAND-RATE-LIMITED`, `ERR-STAND-V1-WRITES-DISABLED`), §4.9 (Live Sync Adaptive HTTP Polling + Published Release Snapshot + `/review/{slug}/live`), §4.14 (`seat-preview`, `row-sheet`, `/review/{slug}*`), §5 (Anti-Leak & Controlled `overview_enabled` Allowlist), §6 (Rate Limits `180/min` & `60/min`, Cache Security) |
| [ARCHITECTURE.md](../ARCHITECTURE.md) | §5 (Live Sync Adaptive HTTP Polling, Discrete Cue-Only, Latest-Wins Coalescing `p95 <= 2.5s`, Heartbeat `30s`, Stale `120s`), §6 (Hybrid Theme, Warm-Cache Revocation, **Phase 5 Gate — Open Overview Recheck for Finding #2**), §7.2 (Frontend Boundary `stand/no-pixel-imports`) |
| [UI-SPEC.md](../UI-SPEC.md) | §2.1 (`.stand-root` + `.stand-studio-dark`), §3.3 (Routes `/stand/:projectId/live`, `/stand/e/:slug`, `/stand/:projectId/gallery`), §5 (`StandView` shortcut to Live Conductor), §5.4 (`LiveConductorView` NOW/NEXT, `Manual/Hold` + 1-2-3-4 count-in, `Local Auto-BPM`, Takeover/Conflict), §7 (`GalleryView` 3-mode A4 printing + `DRAFT` banner), §12 (`SeatReview` Live Follow vs Practice Mode, speed `0.5x..1.15x`, changed-only filter, `wakeLock`), §16–§17 (Accessibility & Visual QA) |
| [SPEC.md](../SPEC.md) | `FR-LIVE-1..5`, `FR-VIEWER-1..6`, `FR-UI-1/2/5`, `FR-SEC-1..4`, `NFR-PERF-4` (`p95 <= 2.5s`), `NFR-OFFLINE-1` (`12h` Hard TTL), §9 #8 (Practice speed), §11.1 #5–#8 |
| [DATA-MODEL.md](../DATA-MODEL.md) | §6.1 (`stand.songs.release`, `release_id`, `timing_mode`, `count_in_beats`, `layout_meta`), §7.4 (`stand.live_state`) |
| [DECISIONS.md](../DECISIONS.md) | `ADR-015` (Hybrid Theme `.stand-studio-dark`), `ADR-017` (Adaptive HTTP Polling, Discrete Cue-Only, Single-Release Lock, Warm-Cache `12h` TTL), `ADR-018` (#1 Timing Math, #5–#7 Live/Student Scope/Rate Limits), `ADR-019` (Findings `#2`, `#10`, `#11`, `#12`, `#13`) |
| [architecture-review-resolution.md](architecture-review-resolution.md) | §3 Disposition for Finding `#2` (Phase 5 open-overview recheck), `#10` (published snapshot + heartbeat tokens + reconnect), `#11` (layout-scoped student poll + multi-layout + seat swap), `#12` (latest-wins polling budget), `#13` (`row-sheet` 3-mode print contract) |

---

## 4. Scope Boundaries (In-Scope vs Out-of-Scope)

| หมวดงาน | ในขอบเขต Phase 5 (แผนนี้) | นอกขอบเขต Phase 5 (ห้ามทำในรอบนี้) |
|---|---|---|
| Live Conductor | `LiveConductorView.vue` (`.stand-studio-dark`), `useLiveConductor.ts`, route `/stand/:projectId/live`, ปุ่มลัดใน `StandView.vue`, snapshot-first (`GET .../release`), `Manual/Hold` + 1-2-3-4 count-in, `Local Auto-BPM` (`>= 500ms` throttle), heartbeat `30s`, observer poll `2s`, conflict/takeover/release-mismatch handling, `useWakeLock` | Project-wide choreography live (`layout_id IS NULL`), SSE/WebSocket, beat-clock sync ข้ามเครือข่าย, multi-layout simultaneous broadcast |
| Student Review (`SeatReview.vue`) | Layout-scoped live polling (`/review/{slug}/live?layout_id=`), multi-layout selector, reconnect sync (แม้ `seq` ไม่เปลี่ยน), `release_id` reload, `my_seat_key` change discard, `is_stale` banner, **Finding #2 open-overview recheck**, practice speed `0.5x..1.15x`, `LookaheadMetronome` (+ `playbackRate`), changed-only cue filter, `useWakeLock`, `router/index.ts` `standViewer` route-memory guard | Showcase 3 แท็บ (`ShowcaseView`), CinemaPlayer, IG Story 9:16 PNG badge export, Cold Offline Reload / Service Worker |
| 3-Mode A4 Printing (`GalleryView.vue`) | 3 มุมมอง (`รายที่นั่งมุมน้อง` / `ใบเช็กแถวพี่สตาฟ` / `ใบคิวพี่กลองและต้นเสียงทั้งโชว์`), `source=published\|draft` (default `published`, ป้าย `DRAFT — ยังไม่เผยแพร่` เมื่อ `draft`), แก้ `@media print` `.st-mobile-top`, A4 print CSS | ARQ Worker PDF/CSV export 5 ชุด (`workers/stand_export.py`, Post-Redesign Gate Finding #18), Gallery pattern `×N` / duplicate hide |
| Backend, DB & Pixel | **0 การแก้โค้ด backend production · 0 DB migrations** (รัน backend pytest regression ยืนยันความเข้ากันได้) | ห้ามแก้ `backend/**` (เว้นแต่พบ defect จริงซึ่งต้องหยุดขออนุมัติตาม §7.4), ห้ามแก้ตาราง/หน้า/component ของ Pixel (`views/admin/**`, `components/ui/**`, `SeatMapEditor.vue`), ห้ามรัน Phase 6 benchmark/5-role sign-off ในรอบนี้ |

---

## 5. Subphase Dependency Graph & Exact File Change List

### 5.1 Dependency Graph (`5A` → `5G`)

```mermaid
flowchart TD
    S5A["5A: Phase 5 API Client Types, Metronome playbackRate, Live Helpers & Router Guards"]
    S5B["5B: Live Conductor Composable (useLiveConductor.ts)"]
    S5C["5C: LiveConductorView.vue (.stand-studio-dark) & StandView.vue Entry Link"]
    S5D["5D: Student Live Sync, Finding #2 Overview Recheck & SeatReview.vue Practice Upgrade"]
    S5E["5E: GalleryView.vue 3-Mode Inspection & A4 Printing (published/draft)"]
    S5F["5F: Mocked & Real-Backend Playwright E2E Gates"]
    S5G["5G: Full Regression Sweep, Boundary Audit & Canonical Doc-Sync"]

    S5A --> S5B
    S5B --> S5C
    S5A --> S5D
    S5A --> S5E
    S5C --> S5F
    S5D --> S5F
    S5E --> S5F
    S5F --> S5G
```

*(หมายเหตุ: หลังผ่าน `5A` แล้ว สามารถทำ `5B→5C`, `5D`, และ `5E` เรียงลำดับหรือตรวจสอบแยกอิสระต่อกันได้ ก่อนรวมเข้าด่าน `5F` และ `5G`)*

### 5.2 Exact File Change List

#### Application Code (`frontend/src/`)

| Action | Path | Subphase | Summary |
|---|---|---|---|
| `[MODIFY]` | `frontend/src/services/stand/rehearsal.ts` | 5A | เพิ่ม types + API clients: `fetchLiveState`, `updateLiveState`, `sendLiveHeartbeat`, `fetchPublishedRelease`, `fetchRowSheet`, `fetchStudentLiveState`, `fetchStudentLiveMap`; ขยาย `StudentReviewSheet` (`seat_label`, `count_in_beats`, `timing_mode`) และ `StudentOverviewPayload` (`release_id`, `published_version`) |
| `[MODIFY]` | `frontend/src/lib/stand/metronome.ts` | 5A | เพิ่ม optional `playbackRate` (`0.5..1.15`, default `1.0`) และ `setPlaybackRate(rate)` บน `LookaheadMetronome` โดยคง `TAP_TEMPO_MIN_BPM=40..240` |
| `[NEW]` | `frontend/src/lib/stand/liveHelpers.ts` | 5A | Pure helpers: `computeCueDurationMs` (`integer_beat_v1` vs `legacy` + `playbackRate`), `buildSnapshotLayout`, `formatMsMmSs`, `isLiveController`, `normalizeErrorCode` |
| `[MODIFY]` | `frontend/src/router/stand.ts` | 5C | เพิ่ม fullscreen route `/stand/:projectId/live` (`name: 'stand-live'`) พร้อม `LiveConductorView.vue` (ย้ายจาก `5A` → `5C` ตาม `CLAUDE.md` Rule 4 เพื่อไม่ให้ `vue-tsc`/`vite build` อ้างไฟล์ที่ยังไม่สร้างและไม่ปล่อย stub route) |
| `[MODIFY]` | `frontend/src/router/index.ts` | 5A | ไม่เรียก `saveRoute()` เมื่อ `to.meta.standViewer === true` และอัปเดตคอมเมนต์ Phase 5 บรรทัด 292 |
| `[MODIFY]` | `frontend/src/lib/routeMemory.ts` | 5A | ป้องกัน `safeRestorableRoute` ไม่รับ `/stand/e/*` (student viewer path) เข้าสู่ staff boot route memory |
| `[NEW]` | `frontend/src/composables/stand/useLiveConductor.ts` | 5B | State machine สำหรับ Live Conductor: snapshot-first, `Manual/Hold`, Count-in, `Local Auto-BPM` (`>= 500ms` coalescing throttle), `30s` heartbeat, `2s` observer polling, `409`/`429` handling, cleanup |
| `[NEW]` | `frontend/src/views/stand/LiveConductorView.vue` | 5C | หน้าเต็มจอ `.stand-root .stand-studio-dark` แสดง NOW/NEXT, mini `RehearsalSeatGrid`, controls, Count-in visual, Takeover/Conflict banners, keyboard shortcuts, `useWakeLock` |
| `[MODIFY]` | `frontend/src/views/stand/StandView.vue` | 5C | เปิดใช้งานปุ่มลัด `คุมซ้อมสด` (`<RouterLink>` → `stand-live` พร้อม `query.layoutId`) แทนปุ่ม disabled `(Phase 5)` |
| `[NEW]` | `frontend/src/composables/stand/useStudentLiveSync.ts` | 5D | Composable จัดการ layout-scoped live polling (`2s`), latest-wins coalescing, reconnect sync (แม้ `seq` ไม่เปลี่ยน), `release_id`/`my_seat_key` guards, `is_stale` handling, และ **Finding #2 open-overview recheck** |
| `[MODIFY]` | `frontend/src/views/stand/SeatReview.vue` | 5D | รวมโหมดตามคิวซ้อมสด (แยกจาก Auto-BPM), multi-layout selector, Finding #2 overview recheck, ความเร็ว `0.5x..1.15x`, `LookaheadMetronome` + Autoplay fallback, กรองเฉพาะคิวที่เปลี่ยน, `useWakeLock` |
| `[MODIFY]` | `frontend/src/views/stand/GalleryView.vue` | 5E | อัปเกรด 3 มุมมองพิมพ์ A4 (`รายที่นั่งมุมน้อง`, `ใบเช็กแถวพี่สตาฟ`, `ใบคิวพี่กลองและต้นเสียงทั้งโชว์`), ตัวเลือก `source=published\|draft` (default `published` + แบนเนอร์ `DRAFT — ยังไม่เผยแพร่`), แก้ `@media print` `.st-mobile-top` |

#### Automated Tests (`frontend/src/__tests__/` & `frontend/e2e/`)

| Action | Path | Subphase | Summary |
|---|---|---|---|
| `[MODIFY]` | `frontend/src/__tests__/standMetronome.spec.ts` | 5A | เพิ่มเทสต์ `playbackRate` (`0.5x` ที่ `60 BPM` = `30 eff. BPM`, `1.15x` ที่ `240 BPM` = `276 eff. BPM`, live rate change) |
| `[MODIFY]` | `frontend/src/__tests__/routeMemory.spec.ts` | 5A | เพิ่มเทสต์ยืนยัน `safeRestorableRoute('/stand/e/green') === null` และ `/stand/12/live` ผ่าน |
| `[NEW]` | `frontend/src/__tests__/standLiveHelpers.spec.ts` | 5A | ทดสอบ `computeCueDurationMs` (`integer_beat_v1` split invariance vs `legacy`, `0.5x..1.15x`), `buildSnapshotLayout`, `formatMsMmSs`, และ API client URLs/params |
| `[NEW]` | `frontend/src/__tests__/standLiveConductor.spec.ts` | 5B | ทดสอบ `useLiveConductor` ครบทุก flow + fake timers (`500ms` throttle, `30s` heartbeat, `409` seq/takeover/release-mismatch/writes-disabled, `429`, stop `expected_release_id`, observer poll, cleanup) |
| `[MODIFY]` | `frontend/src/__tests__/standViewModes.spec.ts` | 5C | เพิ่ม route `stand-live` และอัปเดต assertion จากปุ่ม disabled เป็น `<RouterLink>` คุมซ้อมสด |
| `[NEW]` | `frontend/src/__tests__/standLiveConductorView.spec.ts` | 5C | ทดสอบ component `LiveConductorView.vue` (`.stand-studio-dark`, NOW/NEXT, takeover UI, release-mismatch banner, count-in, read-only showcase gating, keyboard shortcuts) |
| `[NEW]` | `frontend/src/__tests__/standSeatReviewLive.spec.ts` | 5D | ทดสอบ `SeatReview.vue` + `useStudentLiveSync`: live vs Auto-BPM isolation, multi-layout `?layout_id=`, reconnect same `seq`, `release_id` reload, `my_seat_key` swap discard, `is_stale`, **Finding #2 open-overview revocation while live poll `200`**, `403` lockdown full clear, practice speed `0.5x..1.15x` + metronome + changed-only filter + Wake Lock |
| `[NEW]` | `frontend/src/__tests__/standGalleryPrint.spec.ts` | 5E | ทดสอบ `GalleryView.vue` 3 มุมมอง, `source=published` default vs `source=draft` (`DRAFT — ยังไม่เผยแพร่`), unpublished song empty state, error/loading/empty states, `window.print()` |
| `[MODIFY]` | `frontend/e2e/stand-review.spec.ts` | 5F | เพิ่ม mocked E2E สำหรับ Live Conductor, SeatReview Live + Practice, **Finding #2 Open-Overview Revocation Browser Gate**, และ Gallery 3-Mode Printing |
| `[MODIFY]` | `frontend/e2e/stand-real-backend.spec.ts` | 5F | เพิ่ม Phase 5 Real-Backend Browser Gate (multi-context head/staff/student บน FastAPI `031` + PostgreSQL จริง) |

#### Documentation Sync (`docs/5-cheer-stand/` — เฉพาะ Subphase `5G` หลังผ่านเทสต์ครบ)

| Action | Path | Subphase | Summary |
|---|---|---|---|
| `[NEW]` | `docs/5-cheer-stand/implementation/phase-5-live-conductor-review-printing.md` | 5A–5G | แผน การลงมือทำ และรายงานผลตรวจรับ |
| `[MODIFY]` | `docs/5-cheer-stand/ROADMAP.md`, `docs/5-cheer-stand/README.md`, `docs/5-cheer-stand/UI-SPEC.md`, `docs/5-cheer-stand/ARCHITECTURE.md`, `docs/5-cheer-stand/SPEC.md`, `docs/5-cheer-stand/implementation/README.md` | 5G | อัปเดตสถานะการลงมือทำและผลตรวจรับ Phase 5 ตาม `implementation/README.md` §3.3 |

---

## 6. Detailed Subphases (`5A`–`5G`)

### Subphase `5A` — Phase 5 API Client Contracts, Metronome `playbackRate`, Live Helpers & Router Plumbing

#### Scope
1. **`frontend/src/services/stand/rehearsal.ts`:**
   - เพิ่ม Types ที่ตรง 1:1 กับ `backend/models/stand/rehearsal_schemas.py`:
     - `LiveMode = 'manual' | 'hold' | 'auto'`, `TimingMode = 'integer_beat_v1' | 'legacy'`
     - `LiveState`, `LiveUpdatePayload`, `LiveHeartbeatPayload`, `LiveHeartbeatResponse`
     - `PublishedLayoutMeta`, `PublishedReleaseSnapshot` (`GET /layouts/{layout}/songs/{song}/release`)
     - `StudentLivePollState`, `StudentLivePollMap`
     - `RowSheetMember`, `RowSheetSeat`, `RowSheetRow`, `RowSheetCue`, `RowSheetSong`, `RowSheetResponse`
   - ขยาย `StudentReviewSheet` (`seat_label?: string | null`, `count_in_beats?: number`, `timing_mode?: TimingMode`) และ `StudentOverviewPayload` (`release_id?: string | null`, `published_version?: number | null`)
   - เพิ่มฟังก์ชัน API client (ใช้ `standApi`, ห้ามใช้ `any`):
     - `fetchLiveState(layoutId: number): Promise<LiveState>`
     - `updateLiveState(layoutId: number, payload: LiveUpdatePayload): Promise<LiveState>`
     - `sendLiveHeartbeat(layoutId: number, payload: LiveHeartbeatPayload): Promise<LiveHeartbeatResponse>`
     - `fetchPublishedRelease(layoutId: number, songId: number): Promise<PublishedReleaseSnapshot>`
     - `fetchRowSheet(layoutId: number, source: 'published' | 'draft' = 'published'): Promise<RowSheetResponse>`
     - `fetchStudentLiveState(slug: string, layoutId: number): Promise<StudentLivePollState>` (`params: { layout_id: layoutId }`)
     - `fetchStudentLiveMap(slug: string): Promise<StudentLivePollMap>`
2. **`frontend/src/lib/stand/metronome.ts`:**
   - เพิ่ม `playbackRate?: number` ใน `MetronomeOptions` (ค่าเริ่มต้น `1`, clamp ใน `[0.25, 2.0]`) และเมธอด `setPlaybackRate(rate: number): void`
   - ใช้ `const secPerBeat = 60 / (this.bpm * this.playbackRate)` ใน `schedulerTick()` เพื่อรองรับ `0.5x..1.15x` โดยไม่ถูก clamp `40..240` ของ `bpm` ฐาน
3. **`frontend/src/lib/stand/liveHelpers.ts`:**
   - `computeCueStartBeats(cues: readonly { beats: number }[]): number[]`
   - `computeCueDurationMs(cues, cueIndex, bpm, timingMode, playbackRate = 1)`:
     - `integer_beat_v1`: ใช้ `beatToMs(startBeat + beats, bpm) - beatToMs(startBeat, bpm)` แล้วหาร `playbackRate` (`Math.max(100, Math.round(baseMs / playbackRate))`)
     - `legacy`: `Math.max(100, Math.round((60_000 * beats) / (bpm * playbackRate)))`
   - `buildSnapshotLayout(snapshot: PublishedReleaseSnapshot, fallbackLayout?: StandLayout | null): StandLayout` แปลง `snapshot.layout_meta` เป็น `StandLayout` สำหรับเรนเดอร์ `RehearsalSeatGrid` ให้ตรงกับ snapshot เสมอ
   - `formatMsMmSs(ms: number): string` (format `MM:SS` พร้อม guard ค่าลบ/NaN)
   - `isLiveController(live: LiveState | null, userId: number | null): boolean` (`Boolean(live?.is_active && !live.is_stale && userId !== null && live.controller_id === userId)`)
   - `extractStandErrorCode(err: unknown): string | undefined`
4. **`frontend/src/router/index.ts`, `frontend/src/lib/routeMemory.ts`:**
   - ใน `router/index.ts:342`: ข้าม `saveRoute` เมื่อ `to.meta.standViewer === true` และอัปเดตคอมเมนต์ Phase 5 บนบรรทัด 292
   - ใน `routeMemory.ts:15`: ปฏิเสธ `/stand/e` และ `/stand/e/*` ใน `safeRestorableRoute`
   - *(ปรับแผนตาม `CLAUDE.md` Rule 4: เลื่อนการลงทะเบียน `stand-live` lazy import ใน `frontend/src/router/stand.ts` ไปลงพร้อม `LiveConductorView.vue` ใน Subphase `5C` เพื่อให้ `5A` ผ่าน `vue-tsc` และ `vite build` โดยไม่ต้องสร้างไฟล์ stub)*

#### Affected Files
- `[MODIFY]` `frontend/src/services/stand/rehearsal.ts`
- `[MODIFY]` `frontend/src/lib/stand/metronome.ts`
- `[NEW]` `frontend/src/lib/stand/liveHelpers.ts`
- `[MODIFY]` `frontend/src/router/index.ts`
- `[MODIFY]` `frontend/src/lib/routeMemory.ts`
- `[MODIFY]` `frontend/src/__tests__/standMetronome.spec.ts`
- `[MODIFY]` `frontend/src/__tests__/routeMemory.spec.ts`
- `[NEW]` `frontend/src/__tests__/standLiveHelpers.spec.ts`

#### Required Tests & Acceptance Criteria
- `standMetronome.spec.ts`: ทดสอบ `60 BPM @ 0.5x` (`2.0s/beat`) และ `240 BPM @ 1.15x` (`~0.217s/beat`), `setPlaybackRate()` ระหว่างเล่น, และคงเดิมทุกเทสต์ Phase 2 (`10/10`)
- `routeMemory.spec.ts`: ยืนยัน `safeRestorableRoute('/stand/e/green') === null` และ `safeRestorableRoute('/stand/12/live') === '/stand/12/live'`
- `standLiveHelpers.spec.ts`: ทดสอบ boundary-difference duration (`180 BPM`, `3 beats` = `1000ms` = `333+334+333`), `legacy` vs `integer_beat_v1`, `playbackRate` (`0.5 / 0.75 / 1.0 / 1.15`), `buildSnapshotLayout` กับ reversed directions, `formatMsMmSs`, และ mock `standApi` ตรวจ path/params ของทุกฟังก์ชันใหม่ใน `rehearsal.ts`
- **Verification Commands:**
  ```bash
  cd frontend && npm run type-check && npm run lint && npm run test:unit -- src/__tests__/standMetronome.spec.ts src/__tests__/routeMemory.spec.ts src/__tests__/standLiveHelpers.spec.ts src/__tests__/standBoundaryLint.spec.ts
  ```

---

### Subphase `5B` — Live Conductor Composable (`useLiveConductor.ts`)

#### Scope
สร้าง `frontend/src/composables/stand/useLiveConductor.ts` เพื่อแยก business logic และ concurrency/timer safety ออกจาก template:
1. **Bootstrap & Layout Scope:**
   - โหลด `project`, `layouts`, `dashboard` (รับ `initialLayoutId` จาก query ได้), และ `GET /layouts/{layout}/live`
   - คำนวณ `canRunLive` จาก `computeStandPermissions({ isAdmin, role: project.my_role, lifecycle: project.lifecycle })`
   - รายการเพลงที่เลือกคุมสดได้: `publishedSongs = dashboard.songs.filter((s) => s.published && Boolean(s.release_id))` (แสดงจำนวนเพลงที่ยังไม่เผยแพร่แยกไว้)
   - หาก `liveState.is_active && liveState.song_id != null`: โหลด `fetchPublishedRelease(layoutId, liveState.song_id)` อัตโนมัติ, ตรวจ `snapshot.release_id === liveState.release_id`, และซิงก์ `activeCueIndex = liveState.frame_index`
2. **Snapshot-First Loading:**
   - `selectSong(songId)`: เรียก `fetchPublishedRelease(layoutId, songId)` เท่านั้น (ป้องกัน race ด้วย generation counter); หากกำลังคุมสดอยู่และผู้กำกับสลับเพลง ให้ยิง `PUT /live` ด้วย `{ song_id: songId, expected_release_id: snapshot.release_id, frame_index: 0, is_active: true, mode: 'manual', expected_seq }` (หยุด Auto-BPM ก่อนสลับเพลงเสมอ)
3. **2 Control Modes + Coalescing Throttle (`>= 500ms`):**
   - `LIVE_WRITE_THROTTLE_MS = 500`, `LIVE_HEARTBEAT_INTERVAL_MS = 30_000`, `LIVE_OBSERVER_POLL_MS = 2_000`
   - คิว write แบบ **at-most-one in-flight + 1 pending latest target**:
     - เมื่อมีการเลื่อนคิวถี่กว่า `500ms` จะอัปเดต UI preview ทันทีและ coalesce เป้าหมายล่าสุดเพื่อยิงหลังครบ `500ms` (ไม่ยิงซ้อนกันและไม่ทำ `expected_seq` ชนตัวเอง!)
     - เมื่อ `stopLive()` ถูกเรียกจะล้าง pending cue update, หยุด Auto-BPM/metronome/heartbeat, และส่ง `PUT /live` ด้วย `{ is_active: false, song_id: null, expected_release_id: liveState.release_id, frame_index: 0, mode: 'manual', expected_seq: liveState.seq, takeover }`
   - **`Manual Step / Hold` (ค่าเริ่มต้น):** `startLive()`, `stepCue(delta)`, `jumpToCue(index)`, `holdCue()` (`mode: 'hold'`), `startCountIn()` (เล่น `LookaheadMetronome` นับเข้า `snapshot.count_in_beats || beatsPerBar(meter)` จังหวะ แสดงเลข `countInDisplay` `1..N` บนจอแล้วหยุดเอง ไม่ส่ง HTTP request)
   - **`Local Auto-BPM`:** `startAutoBpm()` / `pauseToHold()`:
     - เปิด `LookaheadMetronome` ตาม `snapshot.sheet.bpm`, `snapshot.sheet.meter`, `snapshot.count_in_beats` (นับเข้าเฉพาะตอนเริ่มจากคิว 0 ถ้ามี `count_in_beats > 0`)
     - เดินคิวด้วย `computeCueDurationMs(..., snapshot.timing_mode, 1)` และยิง `PUT /live` (ผ่าน `500ms` coalescing throttle) เฉพาะตอนเปลี่ยน `frame_index`
     - เมื่อถึงคิวสุดท้ายให้ค้างที่คิวสุดท้าย (`mode: 'hold'`) โดยไม่เด้งกลับคิว 0 เอง
4. **Heartbeat (`30s`) & Observer Polling (`2s`):**
   - เมื่อ `isController === true`: ยิง `POST /live/heartbeat` ทุก `30_000 ms` พร้อม `{ expected_seq: liveState.seq, expected_release_id: liveState.release_id }` — หากมี `PUT /live` กำลัง in-flight ให้ข้ามรอบนั้นและตั้งรอบใหม่หลัง `PUT` จบ; เมื่อสำเร็จอัปเดต `liveState.heartbeat_at` โดยคง `seq` เดิม
   - เมื่อ `isController === false` (ยังไม่ได้เริ่ม หรืออีกคนกำลังคุมอยู่): โพล `GET /live` ทุก `2_000 ms` เฉพาะตอนแท็บ visible และออนไลน์ (และรีเฟรชทันทีเมื่อ `visibilitychange` / `online`); หากผู้กำกับอีกคนเปลี่ยนเพลงหรือ `release_id` เปลี่ยน ให้โหลด `fetchPublishedRelease` ใหม่ตาม
5. **Exact Conflict & Error Recovery (`API-SPEC.md` §3 & §4.9):**
   - `409 ERR-STAND-LIVE-CONTROLLED-BY-OTHER`: หยุด Auto-BPM/heartbeat, โหลด `GET /live` เพื่อได้ชื่อผู้กำกับ + `seq` ล่าสุด, เปิด state `takeoverPrompt` ให้กด `confirmTakeover()` (ส่งคำสั่งเดิมซ้ำด้วย `takeover: true`)
   - `409 ERR-STAND-LIVE-RELEASE-MISMATCH`: หยุด Auto-BPM/heartbeat, ตั้ง `releaseMismatchNotice`, โหลด `GET /live` + `fetchPublishedRelease` ใหม่ (ไม่ auto-write ทับจนกว่าผู้กำกับจะยืนยัน/กดเริ่มใหม่)
   - `409 ERR-STAND-LIVE-SEQ-CONFLICT`: หยุด Auto-BPM/heartbeat, สลับเป็น Observer Mode, โหลด `GET /live` ล่าสุด + แสดงแจ้งเตือน
   - `409 ERR-STAND-V1-WRITES-DISABLED`: หยุด Auto-BPM/heartbeat + แสดงข้อความปิดปรับปรุงชั่วคราว
   - `429 ERR-STAND-RATE-LIMITED`: หยุด Auto-BPM + หน่วง backoff `4_000 ms` + แสดงข้อความเตือน
6. **Strict Cleanup:** ล้าง timers ทั้งหมด, `metronome.dispose()`, `wakeLock.disable()`, ลบ event listeners, และ bump `generation` ใน `onBeforeUnmount` และเมื่อเปลี่ยน layout/user

#### Affected Files
- `[NEW]` `frontend/src/composables/stand/useLiveConductor.ts`
- `[NEW]` `frontend/src/__tests__/standLiveConductor.spec.ts`

#### Required Tests & Acceptance Criteria
- `standLiveConductor.spec.ts` (Vitest + fake timers):
  1. โหลด `GET .../release` ก่อนสั่ง `PUT /live`; ไม่เคยเรียก `fetchSong` (draft)
  2. Start / Step / Jump / Hold / Stop ส่ง `expected_seq` และ `expected_release_id` ถูกต้อง (รวมถึง Stop ส่ง `liveState.release_id` ไม่ใช่ `null`)
  3. Rapid cue stepping (`< 500ms`) ถูก coalesce เหลือปลายทางล่าสุดและไม่ยิง `PUT /live` ซ้อนกัน
  4. `Local Auto-BPM` คำนวณระยะเวลาจาก `timing_mode` (`integer_beat_v1` vs `legacy`) และหยุดเมื่อกด `Hold`
  5. Count-in (`1-2-3-4` และ `6/8`) เดินเลขจังหวะและหยุดเองโดยไม่ยิง `PUT /live`
  6. Heartbeat ส่งทุก `30s` พร้อม `{expected_seq, expected_release_id}` และคง `seq` เดิม; หยุดทันทีเมื่อ `409`
  7. `409 ERR-STAND-LIVE-CONTROLLED-BY-OTHER` เปิด takeover prompt และ `confirmTakeover()` ส่ง `takeover: true` ด้วย `seq` ล่าสุด
  8. `409 ERR-STAND-LIVE-RELEASE-MISMATCH` หยุด Auto-BPM และโหลด `fetchPublishedRelease` ใหม่
  9. `409 ERR-STAND-LIVE-SEQ-CONFLICT` สลับเป็น observer mode และโหลด `GET /live` ล่าสุด
  10. `is_stale === true` อนุญาตให้รับช่วงคุมต่อได้; `429` หยุด Auto-BPM; `unmount` ล้าง timer ทั้งหมด (`vi.getTimerCount() === 0`)
- **Verification Commands:**
  ```bash
  cd frontend && npm run type-check && npm run lint && npm run test:unit -- src/__tests__/standLiveConductor.spec.ts
  ```

---

### Subphase `5C` — `LiveConductorView.vue` Fullscreen Dark UI & `StandView.vue` Entry Link

#### Scope
1. **`frontend/src/views/stand/LiveConductorView.vue`:**
   - โครง root: `<div class="stand-root"><div class="stand-studio-dark lc-shell">` (ADR-015 — ห้ามใช้ token ของ Pixel, ห้าม gradient/glow, `font-variant-numeric: tabular-nums`)
   - **Top Bar (48–56px):**
     - ปุ่ม `← กลับภาพรวมแสตน` (`stand-stand`), ชื่องาน + `LifecycleBadge`, dropdown เลือกผัง (`layouts`), ป้ายสถานะ Live (`🔴 กำลังคุมสด` / `👁 โหมดดูสถานะ` / `⚠ สัญญาณขาดหาย >2 นาที` / `ยังไม่เปิดคุมสด`), ชื่อผู้กำกับปัจจุบัน, ปุ่ม Wake Lock (เฉพาะเมื่อ `wakeLock.supported`)
   - **Alert / Action Banners:**
     - Read-only lifecycle banner (เมื่อ `!canRunLive`)
     - Takeover confirmation card (`{controller_name} กำลังคุมซ้อมสดอยู่` + ปุ่ม `ยืนยันรับช่วงคุมต่อ` / `ดูสถานะต่อไป`)
     - Release-mismatch banner (พร้อมปุ่ม `โหลด Snapshot ล่าสุด`)
     - Error / Rate-limit / Maintenance (`ERR-STAND-V1-WRITES-DISABLED`) banner + ปุ่มรีเฟรช
   - **Main Stage (2-Column Responsive `>= 1024px`, Stack `< 1024px`):**
     - **NOW Panel (เด่นซ้าย/บน):** `[show_code] title`, `คิว {i+1} / {N}`, `BPM · meter · {beats} บีต`, ป้ายชนิดสัญญาณ (`คำร้อง`/`นับ`/`กลอง`/`กลองเปลี่ยนเพลง`), ข้อความสัญญาณขนาดใหญ่, บรรทัดเนื้อร้องพร้อมไฮไลต์ (`highlightLyricParts`), แถบ visual Count-in (`นับเข้า: 1 · 2 · 3 · 4`) เมื่อกำลังนับเข้า, และ `RehearsalSeatGrid` (read-only, ใช้ `snapshotLayout` จาก `layout_meta` + `snapshot.frames[activeCueIndex]`)
     - **NEXT Panel (ขวา/ล่าง):** ตัวอย่างคิวถัดไป (`signal`, `beats`, เนื้อร้องไฮไลต์, `RehearsalSeatGrid` ย่อของ `frames[activeCueIndex + 1]`) หรือการ์ด `"คิวสุดท้ายของเพลง"` + ปุ่มลัดเลือกเพลงเผยแพร่ถัดไป
   - **Bottom Control Dock:**
     - ตัวเลือกเพลงเผยแพร่ (`publishedSongs`) + แจ้งเตือนหากยังมีเพลงร่างที่ยังไม่เผยแพร่
     - Mode switch: `Manual / Hold` vs `Local Auto-BPM`
     - Transport buttons: `เริ่มคุมสด` / `หยุดคุมสด`, `⏮ ก่อนหน้า`, `⏭ คิวถัดไป`, `⏸ ค้างท่านี้ (Hold)`, `เคาะนับเข้า 1-2-3-4`, และปุ่ม `"🔇 แตะเพื่อเปิดเสียงเคาะจังหวะ"` เมื่อ `metronomeAudioState === 'suspended'`
     - Horizontal cue strip สำหรับกระโดดไปยังคิวใดก็ได้
   - **Keyboard Shortcuts (ละเว้นเมื่อ focus อยู่ใน `<input>/<select>/<textarea>`):** `ArrowLeft` / `ArrowRight` (คิวก่อน/ถัดไป), `Space` (คิวถัดไปใน manual หรือสลับ hold/auto), `H` (Hold), `C` (เคาะนับเข้า 1-2-3-4)
2. **`frontend/src/views/stand/StandView.vue`:**
   - เปลี่ยนปุ่ม disabled บรรทัด 482–490 เป็น `<RouterLink>` ชื่อ `คุมซ้อมสด` พาไป `{ name: 'stand-live', params: { projectId }, query: ws.layoutId.value ? { layoutId: String(ws.layoutId.value) } : undefined }` (ยังคงเงื่อนไข `v-if="ws.canRunLive.value"`)

#### Affected Files
- `[NEW]` `frontend/src/views/stand/LiveConductorView.vue`
- `[MODIFY]` `frontend/src/router/stand.ts`
- `[MODIFY]` `frontend/src/views/stand/StandView.vue`
- `[MODIFY]` `frontend/src/__tests__/standViewModes.spec.ts`
- `[NEW]` `frontend/src/__tests__/standLiveConductorView.spec.ts`

#### Required Tests & Acceptance Criteria
- `standViewModes.spec.ts`: ยืนยันปุ่มลัด `คุมซ้อมสด` แสดงเป็นลิงก์ไปยัง `/stand/10/live?layoutId=101` เมื่อ `canRunLive === true` และซ่อนเมื่อสิทธิ์ไม่ผ่าน
- `standLiveConductorView.spec.ts`:
  - ยืนยัน DOM ห่อด้วย `.stand-root .stand-studio-dark`
  - ยืนยัน NOW/NEXT แสดงข้อมูลจาก `PublishedReleaseSnapshot` (ไม่ใช่ draft) และเรนเดอร์ `RehearsalSeatGrid`
  - ยืนยันปุ่มเริ่มคุมสด/เลื่อนคิว/ค้างท่า/หยุดคุมสด/นับเข้า 1-2-3-4 และ keyboard shortcuts ทำงานครบ
  - ยืนยัน Takeover dialog แสดงชื่อผู้กำกับอีกคนและส่ง `takeover: true` เมื่อกดยืนยัน
  - ยืนยัน read-only mode เมื่อ `lifecycle === 'showcase'` และ `my_role === 'staff'` (ทุกปุ่ม write ถูกปิด)
- **Verification Commands:**
  ```bash
  cd frontend && npm run type-check && npm run lint && npm run test:unit -- src/__tests__/standLiveConductorView.spec.ts src/__tests__/standViewModes.spec.ts
  ```

---

### Subphase `5D` — Student Review Live Sync, Finding #2 Overview Recheck & Practice Upgrade (`SeatReview.vue`)

#### Scope
1. **`frontend/src/composables/stand/useStudentLiveSync.ts`:**
   - รับ dependencies (`slug`, `userId`, `selectedLayoutId`, `liveFollowEnabled`, `home`, `sheet`, `overview`, callbacks: `onApplyLiveCue`, `onReloadForRelease`, `onSeatChanged`, `onTerminalAuthError`, `onOverviewRevoked`, `checkCacheExpiry`)
   - **Layout-Scoped Sequential Adaptive Polling (`2_000 ms`):**
     - เริ่มทำงานเฉพาะเมื่อ `liveFollowEnabled === true && selectedLayoutId > 0 && userId !== null`
     - ยิง `fetchStudentLiveState(slug, selectedLayoutId)` (`GET /review/{slug}/live?layout_id={id}`) โดยรอให้ request ก่อนหน้าจบก่อนตั้งรอบถัดไป `2_000 ms` (ป้องกัน request pile-up และไม่เกิน `60 req/min/user`)
     - ผูกทุก request กับ `(pollGen, reqUserId, reqSlug, reqLayoutId)` — ทิ้งผลลัพธ์ที่กลับมาช้าหลังเปลี่ยนบัญชี/ผัง/ปิด live follow
     - ตรวจ `checkCacheExpiry()` ก่อนใช้ผลลัพธ์ทุกครั้ง
   - **Reconnect Sync (แม้ `seq` ไม่เปลี่ยน — Finding #10):**
     - เก็บสถานะ `needsForceSync` (ตั้งเป็น `true` ตอนเปิด live follow, เมื่อเกิด network error/`5xx`, เมื่อ `is_stale === true`, เมื่อ `online`, และเมื่อ `visibilitychange` กลับมา `visible`) → รอบถัดไปที่ตอบกลับสำเร็จจะ apply `(song_id, release_id, frame_index)` ทันทีแม้ `seq === lastSeq`
   - **Seat Swap Guard (`my_seat_key` — Finding #11):**
     - เทียบ `poll.my_seat_key` กับ `home.seat_keys?.[poll.layout_id]` และ `sheet.my_seat_key`; หากไม่ตรงกันให้เรียก `onSeatChanged(poll)` ซึ่งล้าง `sheet`/`overview`/cache เก่าทันทีและโหลด `home` + เพลงใหม่ก่อน apply `frame_index`
   - **Release Pinning Guard (`release_id` — Finding #10):**
     - เมื่อ `poll.is_active && poll.song_id != null`: หากเพลงเปลี่ยนหรือ `sheet.release_id !== poll.release_id` ห้ามนำ `frame_index` ไปใส่ `sheet` เดิม! ให้ทิ้ง `overview` ทันที และเรียก `onReloadForRelease(poll)` โหลด `GET /review/{slug}` + `GET /review/{slug}/{poll.song_id}` ใหม่ แล้วตรวจ `(layout_id, song_id, release_id, my_seat_key)` ครบทั้ง 4 ค่าก่อนตั้ง `index`
   - **Stale (`120s`) & Error Handling:**
     - `poll.is_stale === true`: ตั้ง `liveStale = true` แจ้งเตือนให้นักเรียนสลับซ้อมเองต่อได้
     - `401`/`403`/`404`: หยุด polling ทันที, ปิด `liveFollowEnabled`, และเรียก `onTerminalAuthError` (ล้าง storage + `home`/`sheet`/`overview` + หยุด playback)
     - Network error/`5xx`: คงแคชเดิม (ถ้ายังไม่หมด Hard TTL `12h`), ตั้ง `liveConnectionLost = true` + `needsForceSync = true`
     - `429`: backoff `4_000 ms` ก่อนโพลรอบถัดไป
   - **Open-Overview Authorization Recheck (`ARCHITECTURE.md` §6, Finding #2):**
     - ฟังก์ชัน `recheckOpenOverview()` ถูกเรียกเมื่อ `overview.value != null` และออนไลน์ ใน 4 เหตุการณ์: (1) ทุก `60_000 ms` (timer แยกที่ live poll `200` **ไม่มีวันรีเซ็ต**), (2) `visibilitychange` → `visible`, (3) `online`, (4) เมื่อ scope (`song`/`seat`/`release`) เปลี่ยนจะทิ้ง `overview.value = undefined` ทันทีก่อน fetch
     - เรียก `fetchStudentReviewOverview(reqSlug, reqSong)` พร้อม guard `(overviewGen, reqUserId, reqSlug, reqSong, reqReleaseId, reqSeatKey)`
     - เมื่อ `200`: ตรวจ `res.release_id === sheet.release_id && res.my_seat === sheet.my_seat_key` (ถ้าไม่ตรงทิ้ง `overview.value = undefined`)
     - เมื่อ `401` หรือ `404`: เรียก `onTerminalAuthError` ทันที (ล้างทุกอย่าง)
     - เมื่อ `403`: ล้าง `overview.value = undefined` + ล้าง project review cache ทันที แล้วเรียก `onOverviewRevoked()` เพื่อ revalidate `GET /review/{slug}` (หาก `home` ก็คืน `401`/`403`/`404` เช่น `lockdown` → ล้างทุกอย่างและหยุด live follow; หาก `home` คืน `200` พร้อม `overview_enabled: false` → อัปเดต `home` ซ่อนปุ่มภาพรวมและคง live cues ไว้ให้เด็กซ้อมต่อได้โดยไม่มีภาพเต็มหลงเหลือ!)
2. **`frontend/src/views/stand/SeatReview.vue`:**
   - **Live Follow Bar:**
     - หากนักเรียนมีที่นั่ง `> 1` ผัง (`Object.keys(home.seats).length > 1`) แสดงตัวเลือกผัง (`selectedLayoutId`) พร้อมป้ายที่นั่งของผังนั้นและกรอง/ระบุผังในรายการเพลง
     - ปุ่ม/สวิตช์ `"ตามคิวซ้อมสด"` (ค่าเริ่มต้น `false`): เมื่อเปิดจะเรียก `stop()` หยุด Auto-BPM + เมโทรนอมทันที และปิดปุ่ม `เล่นตามจังหวะ`/ความเร็ว/วนท่อนชั่วคราว
     - แสดงสถานะ Live (`กำลังตามคิวสด`, `รอผู้กำกับเริ่มคิว…`, แบนเนอร์ `is_stale` + ปุ่ม `สลับไปซ้อมเอง`, แบนเนอร์ `ขาดการเชื่อมต่อชั่วคราว`)
   - **Practice Mode Controls (เมื่อปิด Live Follow):**
     - ปุ่มเลือกความเร็ว: `0.5x`, `0.75x`, `1.0x` (default), `1.15x`
     - สวิตช์ `"เสียงเมโทรนอม"` ใช้ `LookaheadMetronome` (`bpm`, `meter`, `playbackRate`) + ปุ่ม `"🔇 แตะเพื่อเปิดเสียงเคาะจังหวะ"` เมื่อ `suspended`
     - คำนวณระยะเวลาคิวด้วย `computeCueDurationMs(sheet.cues, index, sheet.bpm, sheet.timing_mode ?? 'legacy', playbackRate)`
     - สวิตช์ `"กรองเฉพาะคิวที่เปลี่ยน"` (`onlyChangedCues`): กรอง `<ol class="sr-cue-ol">` และ `<select>` ข้ามคิวเฉพาะคิวที่ `moves.length > 0` โดยคงเลขคิวจริง (`i + 1`) และคงการแสดง NOW card เต็มคิวขณะตามคิวสด
     - ปุ่ม `"กันหน้าจอดับ"` (`useWakeLock`, แสดงเฉพาะเมื่อ `wakeLock.supported === true`, ปลด lock อัตโนมัติใน `clearReviewState` และ `onBeforeUnmount`)
   - รักษา Phase 1 Cache Security invariants ทั้งหมด 100% (`purgeLegacyReviewV1Keys`, `stand:review:v2:u{userId}:{slug}:*`, `ACTIVE_USER_KEY`, `12h` Hard TTL, `storage` cross-tab switch, never cache `overview`)

#### Affected Files
- `[NEW]` `frontend/src/composables/stand/useStudentLiveSync.ts`
- `[MODIFY]` `frontend/src/views/stand/SeatReview.vue`
- `[NEW]` `frontend/src/__tests__/standSeatReviewLive.spec.ts`

#### Required Tests & Acceptance Criteria
- `standSeatReviewLive.spec.ts` (Vitest + fake timers):
  1. Default state: Live follow ปิดอยู่ ไม่ยิง `fetchStudentLiveState` (รักษา backward compatibility กับ Phase 1 tests)
  2. เปิด `"ตามคิวซ้อมสด"` หยุด Auto-BPM + เมโทรนอมทันที และปิดควบคุม Auto-BPM
  3. Multi-layout: นักเรียนที่มี 2 ผังส่ง `?layout_id={selectedLayoutId}` เท่านั้น; สลับผังจะทิ้ง response จากผังเก่าและโพลผังใหม่
  4. Reconnect sync: หลัง network error / `is_stale` / `visibilitychange` → แม้ `seq` เท่าเดิมก็ซิงก์ `frame_index` ใหม่ตรงตามเซิร์ฟเวอร์
  5. Release mismatch: เมื่อ `poll.release_id !== sheet.release_id` จะทิ้ง `overview`, ไม่ใช้ `frame_index` กับ `sheet` เก่า, โหลด `home` + `song` ใหม่แล้วจึง apply `frame_index`
  6. Seat swap (`my_seat_key` เปลี่ยน): ล้าง `sheet`, `overview` และ `localStorage` cache ของโปรเจกต์ แล้วโหลดที่นั่งใหม่
  7. `is_stale === true` แสดงแบนเนอร์เตือนและปุ่ม `"สลับไปซ้อมเอง"` ปิด live follow ได้จริง
  8. **Finding #2 Open-Overview Recheck:** เปิด `overview` ค้างไว้ขณะตามคิวสด → `live` poll ยังคืน `200` ตลอด → ปิดสิทธิ์ `?overview=true` (`403`) → เมื่อครบ `60s` หรือ `visibilitychange`/`online`: `overview` หายจาก DOM ทันที, cache เก่าถูกล้าง, response ล้าสมัยไม่ทำให้ภาพกลับมา, และหาก `home` คืน `403` (lockdown) จะล้าง `home`/`sheet`/storage + หยุด live poll ทั้งหมด
  9. Practice Mode: เปลี่ยนความเร็ว `0.5x / 0.75x / 1.0x / 1.15x` ปรับระยะเวลาคิวตาม `timing_mode` (`integer_beat_v1` vs `legacy`) และอัปเดต `LookaheadMetronome.setPlaybackRate`; ปุ่ม Autoplay fallback ปลดล็อกเสียงได้
  10. `"กรองเฉพาะคิวที่เปลี่ยน"` กรองเหลือเฉพาะคิวที่ `moves.length > 0` พร้อมคงเลขคิว 1-based เดิม และแสดงข้อความเมื่อไม่มีคิวเปลี่ยนท่า; Wake Lock ซ่อนเมื่อ `supported === false`
- **Verification Commands:**
  ```bash
  cd frontend && npm run type-check && npm run lint && npm run test:unit -- src/__tests__/standSeatReviewLive.spec.ts src/__tests__/standReviewCache.spec.ts
  ```

---

### Subphase `5E` — `GalleryView.vue` 3-Mode Inspection & A4 Printing (`published` default vs `draft`)

#### Scope
อัปเกรด `frontend/src/views/stand/GalleryView.vue`:
1. **Shared Source Control & Draft Banner:**
   - สวิตช์เลือกแหล่งข้อมูล: `source: ref<'published' | 'draft'>('published')` (`ฉบับเผยแพร่ (Published)` เป็นค่าเริ่มต้น)
   - แบนเนอร์ **`DRAFT — ยังไม่เผยแพร่`** แสดงชัดเจนทั้งบนหน้าจอและในส่วน `.gv-printable` (ติดไปกับใบพิมพ์ A4 เสมอเมื่อ `source === 'draft'`)
2. **3 Print/Inspect Modes (`StageTabs` ใน `.gv-no-print`):**
   - **Mode 1 (`seat` — `👤 รายที่นั่งมุมน้อง`):**
     - เลือกเพลง + คลิกที่นั่งบน `RehearsalSeatGrid`
     - เมื่อ `source === 'published'`: โหลดผังสีจาก `fetchPublishedRelease(layoutId, songId)` และใบคิวจาก `fetchSeatPreview(layoutId, songId, seatKey, 'published')`; หากเพลงยังไม่เผยแพร่แสดงสถานะว่างพร้อมปุ่มสลับเป็น `draft`
     - เมื่อ `source === 'draft'`: โหลดผังสีจาก `fetchSong(layoutId, songId)` และใบคิวจาก `fetchSeatPreview(layoutId, songId, seatKey, 'draft')`
     - แสดงหัวใบพิมพ์ (`ที่นั่ง`, `ชื่อเพลง`, `BPM`, `meter`, `count_in_beats`, `DRAFT` หรือ `Published`), อุปกรณ์ประจำที่นั่ง, และตารางคิวครบคอลัมน์
   - **Mode 2 (`row` — `📋 ใบเช็กแถวพี่สตาฟ`):**
     - โหลด `fetchRowSheet(layoutId, source)` พร้อม request-generation guard และแยกสถานะ `loading` / `error` (พร้อมปุ่ม `ลองใหม่`) / `empty` (`!loading && !error`)
     - ตัวกรอง `เลือกแถว` (`ทุกแถว` หรือรายแถว) และ `เลือกเพลง` (`ทุกเพลง` หรือรายเพลง)
     - ส่วนพิมพ์ A4 ต่อแถว (`.gv-row-block` พร้อม `break-inside: avoid` และตัวเลือก `ขึ้นหน้าใหม่ทุกแถว`):
       - ตารางจัดคน & เช็กอุปกรณ์ของแถวนั้น (`ที่นั่ง`, `ชื่อเล่น / ชื่อ-สกุล`, `รหัส`, `อุปกรณ์ประจำมือ`, `เช็ก [ ]`)
       - ตารางสรุปสีประจำแถวตามลำดับเพลง/คิว (`#`, `เวลา MM:SS`, `บีต`, `สัญญาณ`, ชิปสีจาก `cue.row_summary[String(row.row_index)]`)
   - **Mode 3 (`conductor` — `🥁 ใบคิวพี่กลองและต้นเสียงทั้งโชว์`):**
     - ใช้ข้อมูลชุดเดียวจาก `fetchRowSheet(layoutId, source)` (ไม่ยิงซ้ำเมื่อสลับระหว่าง Mode 2 ↔ Mode 3 บน `layoutId` และ `source` เดิม)
     - หัวใบพิมพ์: ชื่องาน/ผัง, จำนวนเพลง, จำนวนคิวรวม, เวลารวมทั้งโชว์ (`formatMsMmSs`), แหล่งข้อมูล (`Published` / `DRAFT — ยังไม่เผยแพร่`), เวลาสร้างใบพิมพ์ (`generated_at`)
     - ตัวกรอง: เลือกเพลง (`ทุกเพลงทั้งโชว์` หรือรายเพลง) + สวิตช์ `เฉพาะคิวกลองและเปลี่ยนเพลง` (`kind === 'กลอง' || kind === 'กลองเปลี่ยนเพลง'`)
     - ตารางต่อเพลง: `[show_code] title`, `BPM · meter · นับเข้า {count_in_beats} บีต`, คอลัมน์ `#`, `เวลาเริ่ม (MM:SS)`, `บีต`, `ชนิดสัญญาณ`, `สัญญาณ / คำไฮไลต์` (`highlightLyricParts(cue.signal, cue.highlight)` + `บรรทัด {cue.line}`), `ความยาว`
3. **`@media print` A4 Polish:**
   - แก้ `:global(.st-mobile-header)` → `:global(.st-mobile-top)`
   - เพิ่ม `@page { size: A4 portrait; margin: 12mm; }`, `thead { display: table-header-group; }`, `tr { break-inside: avoid; }`, และ `print-color-adjust: exact` บนชิปสี/ป้าย Draft

#### Affected Files
- `[MODIFY]` `frontend/src/views/stand/GalleryView.vue`
- `[NEW]` `frontend/src/__tests__/standGalleryPrint.spec.ts`

#### Required Tests & Acceptance Criteria
- `standGalleryPrint.spec.ts`:
  1. Default source คือ `'published'`; ไม่แสดงแบนเนอร์ `DRAFT — ยังไม่เผยแพร่`
  2. Mode 1 ส่ง `source: 'published'` ให้ `fetchSeatPreview` และใช้ `fetchPublishedRelease` สำหรับผัง; เมื่อเพลงยังไม่เผยแพร่ในโหมด `published` แสดงข้อความแนะนำแทน error crash
  3. สลับเป็น `source: 'draft'` แสดงแบนเนอร์ `DRAFT — ยังไม่เผยแพร่` ในพื้นที่ `.gv-printable` ทั้ง 3 มุมมอง และส่ง `source: 'draft'` ให้ทั้ง `fetchSeatPreview` และ `fetchRowSheet`
  4. Mode 2 เรนเดอร์ตารางจัดคน/อุปกรณ์รายแถว + สี `row_summary` ตรงตาม `row_index`, กรองรายแถว/รายเพลงได้
  5. Mode 3 เรนเดอร์ลำดับเพลงทั้งโชว์, `show_code`, `bpm`, `count_in_beats`, เวลา `MM:SS`, ไฮไลต์สัญญาณ, และตัวกรองเฉพาะคิวกลอง/เปลี่ยนเพลง
  6. แยกสถานะ loading / error (มีปุ่มลองใหม่ ไม่กลืน error เป็น "ว่าง") / empty ถูกต้อง; ทิ้ง stale `fetchRowSheet` response เมื่อสลับ layout/source; ปุ่มพิมพ์เรียก `window.print()`
- **Verification Commands:**
  ```bash
  cd frontend && npm run type-check && npm run lint && npm run test:unit -- src/__tests__/standGalleryPrint.spec.ts
  ```

---

### Subphase `5F` — Playwright E2E Gates (Mocked + Real-Backend)

#### Scope
1. **Mocked Browser Suite (`frontend/e2e/stand-review.spec.ts`):**
   - **Scenario P5-M1 (`LiveConductorView`):** เข้าจากปุ่ม `คุมซ้อมสด` บน `StandView`, ยืนยัน `.stand-studio-dark`, โหลด `/release` ก่อนสั่ง `PUT /live`, เดินคิว `Manual/Hold`, กด `เคาะนับเข้า 1-2-3-4`, ทดสอบ `409 ERR-STAND-LIVE-CONTROLLED-BY-OTHER` → ยืนยัน `takeover: true`, ทดสอบ `409 ERR-STAND-LIVE-RELEASE-MISMATCH` → โหลด snapshot ใหม่, และ `409 ERR-STAND-LIVE-SEQ-CONFLICT` → สลับ Observer
   - **Scenario P5-M2 (`SeatReview` Live Sync + Practice Upgrade):** เปิด `"ตามคิวซ้อมสด"` บนบัญชีนักเรียนที่มี 2 ผัง, ยืนยันการยิง `/review/{slug}/live?layout_id=`, Auto-BPM ถูกปิด, เปลี่ยน `release_id` โหลด `/review/{slug}/{song}` ใหม่, เปลี่ยน `my_seat_key` ทิ้งข้อมูลเก่า, `is_stale=true` แสดงแบนเนอร์สลับซ้อมเอง, reconnect sync แม้ `seq` คงเดิม, และทดสอบความเร็ว `0.5x..1.15x` + `"กรองเฉพาะคิวที่เปลี่ยน"`
   - **Scenario P5-M3 (Finding #2 Mandatory Browser Gate — Open Overview Recheck During Live Following):** เปิด `overview` ค้างไว้ระหว่างตามคิวสด → server เปลี่ยน `?overview=true` เป็น `403` ขณะ `/review/{slug}/live` ยังคืน `200` ตลอด → เร่งเวลาด้วย `page.clock` ครบ `60s` (และทดสอบ `visibilitychange`/online) → ยืนยันว่าภาพรวมทั้งแสตนหายจาก DOM ทันทีและ live poll ยังทำงานต่อได้ (และทดสอบกรณี `lockdown` ที่ `home` คืน `403` ว่าล้างทุกอย่างครบ!)
   - **Scenario P5-M4 (`GalleryView` 3-Mode A4 Printing):** เปิด `/stand/1/gallery`, ตรวจค่าเริ่มต้น `published`, สลับครบ 3 มุมมอง (`รายที่นั่งมุมน้อง`, `ใบเช็กแถวพี่สตาฟ`, `ใบคิวพี่กลองและต้นเสียงทั้งโชว์`), สลับเป็น `draft` ยืนยันแบนเนอร์ `"DRAFT — ยังไม่เผยแพร่"` ปรากฏในพื้นที่พิมพ์
2. **Real-Backend Browser Gate (`frontend/e2e/stand-real-backend.spec.ts`):**
   - เพิ่ม test `Phase 5 Real-Backend Gate` รันบน FastAPI `031` + disposable PostgreSQL + Redis (`ENV=test`, `STAND_STUDIO_V1_WRITES_ENABLED=true`) ด้วย 3 browser contexts จริง (`head`, `staff`, `student`):
     - Seed 2 layouts, 1 published song on L1 (with `overview_enabled=true`), 1 published song on L2, assign `student` to both L1 (`0,0`) และ L2 (`0,1`), และ `head` + `staff` memberships
     - `head` เปิด `/stand/:projectId/live`, เริ่มคุมสดบน L1 → ตรวจ `POST /publish` ขณะ live active คืน `409 ERR-STAND-LIVE-SONG-ACTIVE`
     - `staff` เปิด `/stand/:projectId/live`, กดควบคุม → เจอ `ERR-STAND-LIVE-CONTROLLED-BY-OTHER` → กด Takeover (`takeover=true`) และเลื่อนไปคิวที่ 2
     - `student` เปิด `/stand/e/:slug`, เปิด `"ตามคิวซ้อมสด"` สำหรับ L1 → ได้รับคิวที่ 2 ภายใน `<= 2.5s`, เปิด `"ดูภาพทั้งแสตน"` → `head` ยิง `PUT .../overview?enabled=false` ขณะ live poll ยัง `200` → กระตุ้น recheck (`visibilitychange`/`online`) → ยืนยันภาพเต็มหายจากหน้าจอน้องทันที!
     - `staff` หยุดคุมสด → `head` แก้/เผยแพร่เพลงใหม่ (ได้ `release_id` ใหม่) และเริ่มคุมสดใหม่ → `student` โหลด `/review/{slug}/{song}` ใหม่อัตโนมัติและแสดงคิวของ release ใหม่
     - `head` สลับที่นั่งน้อง (`POST .../swap-seats` `0,0` ↔ `0,1`) → `student` live poll ตรวจพบ `my_seat_key` เปลี่ยนและโหลดที่นั่งใหม่
     - `head` เปิด `/stand/:projectId/gallery` ตรวจครบ 3 มุมมองทั้ง `source=published` และ `source=draft` (ยืนยันป้าย `"DRAFT — ยังไม่เผยแพร่"`)

#### Affected Files
- `[MODIFY]` `frontend/e2e/stand-review.spec.ts`
- `[MODIFY]` `frontend/e2e/stand-real-backend.spec.ts`

#### Verification Commands
```bash
cd frontend && npm run test:e2e -- stand-review.spec.ts
# Real-backend gate (live FastAPI 031 + disposable PostgreSQL + test Redis + STAND_STUDIO_V1_WRITES_ENABLED=true):
STAND_REAL_BACKEND_URL=http://localhost:8000 \
  STAND_E2E_HEAD_USER_ID=<id> STAND_E2E_STAFF_USER_ID=<id> \
  STAND_E2E_STUDENT_USER_ID=<id> STAND_E2E_SECOND_STUDENT_USER_ID=<id> \
  STAND_E2E_STUDENT_CODE=<code1> STAND_E2E_SECOND_STUDENT_CODE=<code2> \
  npx playwright test e2e/stand-real-backend.spec.ts
```
*(หมายเหตุ: เพิ่ม `STAND_E2E_STAFF_USER_ID` หรือสร้างสมาชิก role `staff` จาก `STAND_E2E_SECOND_STUDENT_USER_ID` / seed user ใน script รัน real-backend — ให้สร้าง helper ชัดเจนโดยไม่บังคับ env เก่าให้พังในเทสต์ Phase 1–4)*

---

### Subphase `5G` — Full Regression Sweep, Boundary Audit & Canonical Doc-Sync

#### Scope
1. รัน Full Frontend 4 Gates + Full Mocked E2E + Real-Backend E2E + Backend Stand Pytest Regression ครบทุกชุด
2. ตรวจ `git diff --stat` และ `git diff --check`:
   - 0 ไฟล์ backend production ถูกแก้
   - 0 ไฟล์ Pixel domain (`views/admin/**`, `components/ui/**`, `SeatMapEditor.vue`) ถูกแก้
   - `stand/no-pixel-imports`, `lint:colors`, `lint:palette` ผ่าน 0 errors
3. อัปเดตสถานะในเอกสาร canonical (`ROADMAP.md`, `README.md`, `UI-SPEC.md`, `ARCHITECTURE.md`, `SPEC.md`, `implementation/README.md`) และบันทึกหลักฐานการตรวจรับใน `phase-5-live-conductor-review-printing.md`

---

## 7. Continuity & Rollback Considerations

### 7.1 Prerequisites & Git Isolation
- แผนเดิมกำหนดให้ปิด Phase 4 Git checkpoint ก่อนเริ่มเขียนโค้ด Phase 5. โค้ดทั้งสองเฟสอยู่ใน working tree เดียวกันบน `d79d93c` และยังรออนุมัติขั้นสุดท้าย.

### 7.2 Zero Schema / Backend Coupling Rollback Safety
- Phase 5 ใช้ backend API และ schema `031` เดิม. การ rollback เฉพาะ Phase 5 ต้องมี commit หรือ bundle สำหรับ Phase 4 แยกไว้ก่อน. การ rollback bundle และ downtime ยังไม่ได้ทดสอบ.
- **Feature-Flag Rollout Compatibility (`STAND_STUDIO_V1_WRITES_ENABLED`):** หาก deploy ในสภาพแวดล้อมที่ปิด `STAND_STUDIO_V1_WRITES_ENABLED=false`, `LiveConductorView` จะรับ `409 ERR-STAND-V1-WRITES-DISABLED` อย่างสง่างามและแสดงข้อความปิดปรับปรุงชั่วคราวโดยไม่ crash; `SeatReview` และ `GalleryView` (read-only) ยังใช้งานได้ 100%

### 7.3 Legacy Continuity
- คง `LegacyCueSheetDrawer.vue` และเส้นทางแก้/เผยแพร่เพลง legacy ไว้ครบ 100% ตาม `ADR-019` Finding `#6` / `#16`
- `LiveConductorView` และ `SeatReview` รองรับทั้ง release ที่ `timing_mode === 'integer_beat_v1'` และ `timing_mode === 'legacy'` (รวมเพลง legacy ที่นำเข้าจาก Green หรือเผยแพร่ผ่าน `LegacyCueSheetDrawer`)
- `SeatReview` ยังคงปิด live follow เป็นค่าเริ่มต้น (opt-in) เพื่อให้ flow ซ้อมเองและ Warm-Cache Phase 1 ทำงานเหมือนเดิม 100% เมื่อไม่ได้เปิดโหมดซ้อมสด

### 7.4 Defect Escalation Rule (Backend)
- แผนนี้กำหนด **0 backend production changes** หากระหว่างลงมือทำหรือรัน Real-Backend Gate พบ defect จริงใน `backend/**` ที่บล็อก Phase 5 (เช่น payload mismatch หรือ edge case ใน `rehearsal_service.py`) ให้ **หยุดงาน, บันทึกหลักฐาน test reproduction, และขออนุมัติขยายขอบเขตก่อนแก้โค้ด backend**

---

## 8. Acceptance Gate & Exact Verification Commands

ทุกเกณฑ์ด้านล่างต้องผ่าน 100% ก่อนปิด Phase 5:

| Gate | รายการที่ต้องผ่าน | คำสั่งตรวจสอบ |
|---|---|---|
| **1. Frontend 4 Gates** | `vue-tsc` 0 errors, `oxlint` + `eslint` (รวม `stand/no-pixel-imports`) + `lint:colors` + `lint:palette` 0 errors, Vitest ทุกไฟล์ (รวม Phase 1–5) ผ่าน 100%, `vite build` ผ่าน | `cd frontend && npm run type-check && npm run lint && npm run test:unit && npm run build` |
| **2. Mocked Playwright E2E** | `stand-review.spec.ts` (รวม Live Conductor, Multi-layout Student Live, **Finding #2 Open-Overview Recheck**, 3-Mode Printing) + Full E2E suite เขียวทั้งหมด | `cd frontend && npm run test:e2e -- stand-review.spec.ts` และ `cd frontend && npm run test:e2e` |
| **3. Real-Backend Browser Gate** | `stand-real-backend.spec.ts` ผ่านครบทุกเฟส (Phase 1–5) บน FastAPI `031` + PostgreSQL + Redis จริง (`STAND_STUDIO_V1_WRITES_ENABLED=true`) รวม concurrent conductor takeover, publish live-lock `409`, multi-layout student polling, Finding #2 open-overview revocation while live poll `200`, release republish reload, seat swap reload, และ 3-mode `row-sheet` printing | `STAND_REAL_BACKEND_URL=http://localhost:8000 ... npx playwright test e2e/stand-real-backend.spec.ts` |
| **4. Backend Regression & Boundary** | ยืนยัน backend endpoints, live locking/rate-limit, concurrency และ boundary checks เขียวครบ | `docker compose -f docker-compose.test.yml up -d test_db test_redis && docker compose -f docker-compose.test.yml run --rm test_runner pytest tests/test_stand_rehearsal.py tests/test_stand_live.py tests/test_stand_concurrency.py tests/test_stand_boundary.py` |
| **5. Diff & Boundary Audit** | ไม่มีไฟล์นอกขอบเขต §5.2, ไม่มี backend production diff, ไม่มี Pixel domain diff, `git diff --check` สะอาด | `git diff --stat && git diff --check` |

---

## 9. Execution Progress Log

### Subphase `5A` — Completed & Verified (`2026-12-06`)

- **Implemented Changes:**
  - `frontend/src/services/stand/rehearsal.ts`: เพิ่ม Phase 5 types (`LiveMode`, `TimingMode`, `PublishedLayoutMeta`, `PublishedReleaseSnapshot`, `LiveState`, `LiveUpdatePayload`, `LiveHeartbeatPayload`, `LiveHeartbeatResponse`, `StudentLivePollState`, `StudentLivePollMap`, `RowSheet*`) + ขยาย `StudentReviewSheet` (`seat_label`, `count_in_beats`, `timing_mode`) และ `StudentOverviewPayload` (`release_id`, `published_version`) + เพิ่ม API clients (`fetchLiveState`, `updateLiveState`, `sendLiveHeartbeat`, `fetchPublishedRelease`, `fetchRowSheet`, `fetchStudentLiveState`, `fetchStudentLiveMap`)
  - `frontend/src/lib/stand/metronome.ts`: เพิ่ม `playbackRate` (`METRONOME_MIN_PLAYBACK_RATE=0.25..2.0`, default `1`), `currentPlaybackRate`, และ `setPlaybackRate()` บน `LookaheadMetronome` เพื่อไม่ให้ effective BPM ถูก clamp เมื่อซ้อมที่ `0.5x..1.15x`
  - `frontend/src/lib/stand/liveHelpers.ts`: สร้าง pure helpers (`PRACTICE_SPEED_OPTIONS`, `computeCueStartBeats`, `computeCueDurationMs`, `buildSnapshotLayout` พร้อม `030` `blocked_seats: null` guard, `formatMsMmSs`, `isLiveController`, `extractStandErrorCode`)
  - `frontend/src/router/index.ts` & `frontend/src/lib/routeMemory.ts`: ป้องกัน `meta.standViewer === true` (`/stand/e/*`) ไม่ให้ถูกบันทึกหรือกู้คืนเข้า staff `routeMemory`
  - **Plan Adjustment (`CLAUDE.md` Rule 4):** ย้ายการลงทะเบียน `stand-live` lazy import ใน `frontend/src/router/stand.ts` จาก `5A` ไป `5C` เพื่อให้ `5A` ผ่าน `vue-tsc` และ `vite build` โดยไม่ต้องสร้าง stub view
- **Tests Added/Updated:**
  - `frontend/src/__tests__/standMetronome.spec.ts` (+1 test: `0.5x @ 60 BPM` และ `1.15x @ 240 BPM` + `NaN` fallback → `11/11` passed)
  - `frontend/src/__tests__/routeMemory.spec.ts` (+assertions `/stand/12/live` vs `/stand/e/green` → `3/3` passed)
  - `frontend/src/__tests__/standLiveHelpers.spec.ts` (new file, `5/5` tests passed: `integer_beat_v1` split invariance, `0.5x..1.15x`, `buildSnapshotLayout` 030 null guard, `formatMsMmSs`/`isLiveController`/`extractStandErrorCode`, และทุก endpoint ใน `rehearsal.ts`)
- **Verification Results:**
  - `npm run type-check` (`vue-tsc --build`): **0 errors**
  - `npm run lint`: `oxlint` **0 warnings / 0 errors** (`221` files), `eslint` **0 errors** (1 pre-existing warning on conditional `.skip()` in `e2e/stand-real-backend.spec.ts`), `lint:colors` ✅ (`204` files), `lint:palette` ✅ (`203` files)
  - Targeted Vitest (`standMetronome`, `routeMemory`, `standLiveHelpers`, `standBoundaryLint`): **4 files / 44 tests passed**
  - Full `npm run test:unit`: **37 files / 433 tests passed**
  - `npm run build` (`type-check` + `vite build`): **Passed** (`6.30s`)

### Subphases `5B`–`5G` — Implementation Progress (`2026-12-06`)

| Subphase | Summary & Evidence |
|---|---|
| **5B** | สร้าง `frontend/src/composables/stand/useLiveConductor.ts` (snapshot-first `GET .../release`, `Manual/Hold` + Count-in 1-2-3-4 ไม่ยิง network, `Local Auto-BPM` discrete cue-only + `>= 500ms` coalescing write throttle, `30s` heartbeat คง `seq`, `2s` observer polling, `409` `CONTROLLED-BY-OTHER`/`RELEASE-MISMATCH`/`SEQ-CONFLICT`/`V1-WRITES-DISABLED`, `429` backoff, stop ส่ง `expected_release_id` ปัจจุบัน, cleanup) · `standLiveConductor.spec.ts`: **9/9 passed** |
| **5C** | สร้าง `frontend/src/views/stand/LiveConductorView.vue` (`.stand-root .stand-studio-dark`, NOW/NEXT + mini `RehearsalSeatGrid`, Count-in visual, Takeover/Conflict banners, keyboard shortcuts, `useWakeLock`), ลงทะเบียน `/stand/:projectId/live` (`stand-live`) ใน `frontend/src/router/stand.ts`, เปิด `<RouterLink>` `คุมซ้อมสด` ใน `StandView.vue` · `standLiveConductorView.spec.ts` (`3/3`) + `standViewModes.spec.ts` (`3/3`) passed |
| **5D** | สร้าง `frontend/src/composables/stand/useStudentLiveSync.ts` และอัปเกรด `frontend/src/views/stand/SeatReview.vue` (opt-in layout-scoped `2s` live polling `?layout_id=` แยกจาก Auto-BPM, multi-layout selector, reconnect same-`seq` sync, `release_id` reload, `my_seat_key` seat swap discard, `is_stale` banner, **Finding #2 independent `60s`/`visibilitychange`/`online` open-overview recheck**, practice speed `0.5x..1.15x` + `LookaheadMetronome` + `timing_mode` + changed-only filter + `useWakeLock`). เพิ่ม regression สลับผังและปิดเปิด live follow ระหว่างรอคำตอบเดิม. `standSeatReviewLive.spec.ts` **9/9** + `standReviewCache.spec.ts` **7/7** passed. |
| **5E** | อัปเกรด `frontend/src/views/stand/GalleryView.vue` ครบ 3 มุมมองพิมพ์ A4 (`รายที่นั่งมุมน้อง`, `ใบเช็กแถวพี่สตาฟ`, `ใบคิวพี่กลองและต้นเสียงทั้งโชว์`), ตัวเลือก `source=published\|draft` (ค่าเริ่มต้น `published`, แบนเนอร์ `DRAFT — ยังไม่เผยแพร่` เมื่อ `draft`), แก้ `@media print` `:global(.st-mobile-top)` และกันชื่อซ้ำเมื่อ `nickname === fullname` · `standGalleryPrint.spec.ts`: **3/3 passed** |
| **5F** | เพิ่ม 3 mocked E2E cases และ real-backend scenario สำหรับ conductor takeover, publish lock, open-overview revocation ขณะ live poll `200`, release reload, seat swap และ Gallery. รายละเอียด assertion และช่องว่างอยู่ใน §10.2. |
| **5G** | ชุดตรวจ local และ final diff ของ Phase 4–5 ผ่านแล้ว. เพิ่มหลักฐานตรวจรับเฉพาะเรื่องการสลับผัง การเพิกถอน overview และ A4 print ใน §10.2. รออนุมัติและ Git checkpoint. |

---

## 10. Phase Completion and Handoff

### 10.1 Final Verification Matrix

The 2026-12-06 audit used the combined Phase 4–5 working tree on `main` at `d79d93c`, with the polling fixes applied. All 254 tracked and new frontend inputs matched the snapshot used for the remediation gates. The dedicated Stand browser suite and backend regression ran again for this report. Supplemental probes used temporary test files and production code from that same snapshot.

| Check | Result on the combined tree |
|---|---|
| `npm run type-check`, `npm run lint`, `npm run build` | Passed with zero errors. ESLint reported the existing conditional Playwright skip warning. Stand/Pixel boundary, brand color and palette checks passed. |
| `npm run test:unit` | **457 passed across 41 files**, including all four polling regressions and the 18 TypeScript compiler golden cases. |
| `npm run test:e2e -- stand-review.spec.ts` | **20 passed** on the final snapshot. |
| `npm run test:e2e` | **50 passed, 4 skipped**. All 20 `stand-review.spec.ts` cases passed. The conditional real-backend cases ran separately. |
| `STAND_REAL_BACKEND_URL=http://localhost:48083 … playwright test e2e/stand-real-backend.spec.ts` | **4 passed** against FastAPI `031`, disposable PostgreSQL and test Redis with Studio v1 writes enabled. Used the current frontend bundle and seeded head, staff and two student accounts. The disposable database was dropped. |
| `pytest -q -rs tests/test_stand_timeline_compiler.py tests/test_stand_rehearsal.py tests/test_stand_live.py tests/test_stand_concurrency.py tests/test_stand_boundary.py` | **113 passed, 1 skipped** on the host virtualenv with local test PostgreSQL and Redis. The two phase test lists include all 18 Python golden cases. The skipped Green pilot requires `STAND_GREEN_TEST_DATA`. Starlette emitted one AnyIO deprecation warning. |
| Supplemental acceptance probes | **10 component checks and 2 Chromium scenarios passed**. The component checks exercised delayed replies, timing and practice controls. The real API scenario verified the two layout scopes, initial cue timing and six A4 PDFs. The mocked browser scenario verified recovery from a sequence conflict. See §10.2. |
| Final Git diff | Reviewed against `d79d93c`, including new files. **45 paths** across Stand documentation and frontend, with 30 modified and 15 new. Tracked and new-file whitespace checks passed. Zero backend, migration or Pixel domain paths changed. |

### 10.2 Acceptance Criteria and Remaining Gaps

| Subphase | Finding |
|---|---|
| 5A | Metronome rates and live rate changes, staff route-memory exclusion, both duration formulas, snapshot mapping and typed API URL/parameter checks passed. |
| 5B–5C | Tests cover published snapshot loading, release/sequence pinning, coalesced stepping, Auto-BPM and Hold with both timing modes, manual controls, count-in, heartbeat, conflict handling, read-only showcase and teardown. The real browser verified takeover with two sessions, the active-song publish lock and manual control of a legacy release. Earlier isolated probes also covered six-beat count-in, Jump tokens, heartbeat conflict and `429` during Auto-BPM. |
| 5D | Tests passed for live opt-in, same-sequence recovery, release reload, seat swap, lockdown and in-flight layout changes. Finding #2 passed with the 60-second mocked timer and a real `online` event while live polling still returned `200`. Supplemental component checks discarded a delayed overview reply after a layout change and cleared the sheet, cache and polling when both overview and home returned `403` during a visibility recheck. Practice checks passed for legacy cue timing at all four speeds, audio unlock with a simulated suspended audio context, and hiding Wake Lock when unsupported. |
| 5E | Unit tests covered published seat preview, print invocation, row and conductor views, draft presentation and retry. Two temporary component checks discarded late row-sheet replies after a source or layout change. With FastAPI and Chromium, all three modes rendered both sources, and the mobile toolbar was hidden in print media. All six PDFs were portrait A4. Extracted PDF text contained the `DRAFT` marker in each draft and excluded it in each published output. |
| 5F | Both seeded layouts had published songs in the supplemental real case. The browser verified scoped requests to both layouts, return to the active cue, and an initial cue visible in **281 ms** against the one-shot 2.5-second criterion. The additional mocked browser test entered observer mode on a sequence conflict, displayed the refreshed cue and resumed polling. |
| 5G | The frontend gates, browser suites, targeted backend tests and diff checks passed. Final approval and the Git checkpoint apply to the combined Phase 4–5 diff. Independent targeted sign-off is unrecorded. |

**Verification limits.** A slow in-flight poll or song reload can delay the newly selected layout. The initial cue timing is one local observation. The sustained `p95` target and five-role manual sign-off remain Phase 6 work. Student audio unlock and Wake Lock on actual devices, physical printer output, deployed bundle rollback and the optional Green pilot remain unverified. [Mocked browser scenarios](../../../frontend/e2e/stand-review.spec.ts) · [Real-backend scenarios](../../../frontend/e2e/stand-real-backend.spec.ts)

### 10.3 Handoff to Phase 6

- **Entry conditions.** Record the final review disposition, obtain approval and create a Git checkpoint for the reviewed tree. Phase 4 and Phase 5 share the present working tree. The Phase 4 checkpoint originally planned before Phase 5 was never created.
- **Dependencies.** Phase 6 needs a checkpointed frontend and a local FastAPI `031` stack with PostgreSQL, Redis, and Studio v1 writes enabled. It also needs the 150- and 500-seat benchmarking fixtures and accounts for the five sign-off roles. The next phase owns the full backend and cross-module regression, compile/frame-switch/live-polling targets (`< 3ms`, `< 16ms`, `p95 <= 2.5s`), and `SPEC.md` §11.1 scenarios 1–8. [Roadmap](../ROADMAP.md) · [Sign-off scenarios](../SPEC.md#111-stand-studio-redesign-sign-off-scenarios-ต้องผ่านใน-phase-16)
- **Deferred items.** Phase 4 section markers beyond the ruler remain a known usability issue. Worker exports and legacy cutover depend on Findings #18 and #17 respectively. Showcase/Cinema, audio/video sync, Canvas rendering and project-wide live stay in the post-redesign backlog. [Phase 4 limitations](phase-4-advanced-studio.md#103-limitations-and-phase-5-dependencies) · [Roadmap §4](../ROADMAP.md)

### 10.4 Review Resolution

| Confirmed finding | Fix submitted for targeted re-review |
|---|---|
| Switching layouts during a pending live poll stalled the newly selected layout. Rapidly turning live follow off and on stalled it for the same reason. | When an invalidated poll settles, the current follow session can start its first poll. The existing in-flight guard still permits one poll at a time. Regressions cover a late success, a late `403` on the former layout, and disabling and re-enabling while a request is pending. |
| A pending song reload from the old poll could restore the previous layout after the student changed the selection. | `SeatReview` checks the poll's existing scope guard before applying or caching a reloaded home or song or handling a reload error. A regression holds the old home reload, selects a different layout, and verifies that only the new layout's song loads. |

The four regressions failed on the original source and passed after the fixes. The focused SeatReview live and cache run passed **16 tests**. The final verification matrix in §10.1 includes the passing full suites. [Regression tests](../../../frontend/src/__tests__/standSeatReviewLive.spec.ts) · [Phase 4 review resolution](phase-4-advanced-studio.md#9-independent-review-resolution)

The combined review also fixed Gallery source switching, inactive Live Follow song revocation, and the Conductor write queue during layout changes. The current results and approval status are in the [Phase 6 completion report](phase-6-regression-benchmark-signoff.md#11-completion-report-after-independent-review).
