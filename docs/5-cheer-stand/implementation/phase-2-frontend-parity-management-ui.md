# Phase 2 Implementation Plan — Frontend Compiler Parity, Boundary Lint & Clean Management UI

> **สถานะ:** ✅ Complete & Verified (`Subphases 2A–2G` + `§9 Independent Code Review Resolution` ผ่านครบทุก Acceptance Gates)
> **ฐานโค้ดอ้างอิง:** Branch `main` @ `54d8c23` (Merge PR #36 `feat/stand-rehearsal` — Phase 1 complete @ `85b4171`)
> **ขอบเขต:** ส่งมอบ **Phase 2** ตาม [ROADMAP.md](../ROADMAP.md) — ขยาย ESLint boundary, TypeScript Preview Compiler ที่มี parity 100% กับ Python ผ่าน 18 Golden Fixtures, Web Audio Lookahead Metronome + Tap Tempo, ปรับโครงสร้าง `services/stand/rehearsal.ts` + 5 แท็บจัดการ (`StandShell`, `StandView`, `SongbookView`, `AnalyticsView`, `BadgesView`, `SettingsView`), และ Continuity Bridge `LegacyCueSheetDrawer.vue` พร้อมอัปเดต E2E gates
> **กฎ Anti-Bloat:** เอกสารนี้อ้างอิงนิยามจากไฟล์ canonical (`TIMELINE-SPEC.md`, `API-SPEC.md`, `UI-SPEC.md`, `ARCHITECTURE.md`, `DECISIONS.md`) โดยไม่คัดลอกสเปกซ้ำ

---

## 1. Goal & Entry Criteria

### 1.1 เป้าหมายของ Phase 2
1. เปิด **Dual-Runtime Compiler Parity** ฝั่ง TypeScript (`frontend/src/lib/stand/timelineCompiler.ts`) ให้ผลลัพธ์ตรงกับ Authoritative Python Compiler (`backend/core/stand/timeline_compiler.py`) ครบทั้ง **18 เคส** ใน `backend/tests/fixtures/stand_timeline_golden.json` รวมขอบเขต `ADR-019`
2. สร้างระบบจับจังหวะมาตรฐาน (`frontend/src/lib/stand/metronome.ts`: Web Audio Lookahead Clock, เน้นจังหวะ `4/4` / `3/4` / `2/4` / `6/8`, Autoplay fallback, และ Tap Tempo พร้อม outlier filter)
3. ขยาย **ESLint Import Boundary** (`frontend/eslint.config.ts`) ครอบ `src/lib/stand/**` และ `src/composables/stand/**` ทันที พร้อมบล็อก relative imports ข้ามไป Pixel และบล็อก Stand import `SeatMapEditor.vue` (ปิดส่วนที่เหลือของ Finding `#15`)
4. แยกหน้าที่ 5 แท็บจัดการให้ชัดเจนตาม `UI-SPEC.md` (`StandShell`, `StandView`, `SongbookView`, `AnalyticsView`, `BadgesView`, `SettingsView`) โดยย้ายตัวแก้คิวเดิมไปไว้ใน **`LegacyCueSheetDrawer.vue`** เป็น Continuity Bridge ที่สร้าง/แก้/เผยแพร่เพลง legacy ได้ครบ 100% จนกว่า Studio MVP (Phase 3) จะผ่าน real-backend gate

### 1.2 Entry Criteria (ยืนยันผ่านแล้วจาก Phase 1)
- [x] **Phase 1 Backend & Cache Security Prerequisite** ผ่าน Local/Test Gates ครบ 100% และ merge เข้า `main` (`54d8c23`, ดูสรุปผลตรวจใน [phase-01-backend.md](phase-01-backend.md) §7.2–§8)
- [x] Endpoints ฝั่ง Backend ที่ Phase 2 เรียกใช้มีอยู่จริงและผ่าน integration tests แล้ว: `GET /layouts/{layout}/rehearsal` (`DashboardOut`), `GET /layouts/{layout}/songs/{song}` (`SongReadOut`), `PATCH /layouts/{layout}/songs/{song}/meta` (`SongMetaOut`), `GET /layouts/{layout}/songs/trash`, `DELETE /layouts/{layout}/songs/{song}`, `POST /layouts/{layout}/songs/{song}/restore`, `POST /layouts/{layout}/songs/{song}/publish`, `GET /layouts/{layout}/swap-history`, `POST/PATCH/DELETE` zones & `PATCH /layouts/{layout}/blocked-seats`
- [x] **ก่อนเริ่มเขียนโค้ดจริงใน Subphase `2A`:** รัน `cd frontend && npm run type-check && npm run lint && npm run test:unit && npm run build` ยืนยัน baseline เขียว 100% *(ยืนยันแล้วก่อนเริ่ม `2A`: `vue-tsc` 0 errors, `oxlint` 0/0, `eslint` 0 errors, Vitest 23 files / 247 tests passed, `vite build` ผ่าน)*

---

## 2. Codebase Verification (`CLAUDE.md` Rule 4 Check)

ผลการตรวจโค้ดจริงบน `main` @ `54d8c23`:

| ส่วนระบบ | ไฟล์จริงใน repo | ข้อเท็จจริงที่ยืนยันแล้วซึ่งมีผลต่อแผน Phase 2 |
|---|---|---|
| Python Compiler & Golden Fixtures | `backend/core/stand/timeline_compiler.py` (1,111 บรรทัด), `backend/models/stand/timeline_schemas.py`, `backend/tests/fixtures/stand_timeline_golden.json`, `backend/tests/test_stand_timeline_compiler.py` | มี **18 Golden Cases** (`01_legacy_hydration_roundtrip` .. `18_adr019_overlay_reveal_lower_track`) + 8 unit tests (รวม selector/wave validation, `is_continuation`, `TRACK_OVERLAP` empty preview, 3-component `MAX_WORK_OPS = 250_000` / `MAX_COMPILED_SLICES = 1_024`, issue cap `200`, oversized legacy blocker). ข้อความ `CompiledIssue.message` เป็นภาษาไทยเฉพาะจุดซึ่ง TS ต้องใช้ข้อความเดียวกันเป๊ะตาม `TIMELINE-SPEC.md` §5.7 |
| TypeScript & Vitest Config | `frontend/tsconfig.app.json`, `frontend/tsconfig.vitest.json`, `frontend/vitest.config.ts`, `frontend/package.json` | `tsconfig.app.json` เปิด `"noUncheckedIndexedAccess": true` (ห้ามใช้ `any`, ต้อง guard index lookup ทุกจุด); `tsconfig.vitest.json` มี `"types": ["node", "jsdom"]` → Vitest อ่าน `../../../backend/tests/fixtures/stand_timeline_golden.json` ตรงด้วย `node:fs` ได้โดยไม่ copy ไฟล์ซ้ำ; `"qrcode": "^1.5.4"` + `"@types/qrcode": "^1.5.6"` และ `"eslint": "^10.2.1"` ติดตั้งไว้แล้วใน `package.json` |
| ESLint Boundary & Color Lint | `frontend/eslint.config.ts`, `frontend/scripts/check-brand-colors.mjs`, `frontend/scripts/check-status-palette.mjs` | `stand/import-boundary` ปัจจุบันครอบเฉพาะ `views\|components\|layouts\|services/stand/**` + `router/stand.ts` — **ยังไม่ครอบ** `src/lib/stand/**` และ `src/composables/stand/**`, ยังไม่มี pattern ดัก relative imports (`../...`) และยังไม่มีกฎห้าม Stand import `SeatMapEditor.vue`; `lint:colors` ห้าม `[#b91c1c]`/`[#991b1b]` และ `lint:palette` ห้าม `emerald/green/teal/lime-\d+` |
| Active API & Service Layer | `backend/models/stand/rehearsal_schemas.py`, `backend/services/stand/rehearsal_service.py`, `backend/routers/stand/rehearsal_router.py`, `frontend/src/services/stand/{rehearsal,layouts,projects}.ts` | `rehearsal.ts` ยังเป็นสัญญา `030` (ยังไม่มี `patchSongMeta`, `fetchTrashedSongs`, `deleteSong`, `restoreSong`, `fetchSwapHistory` และยังไม่ได้ใส่ field ใหม่ของ `DashboardOut`/`SongReadOut`/`PublishOut`); `layouts.ts` มี `createZone`/`updateZone`/`deleteZone`/`setBlockedSeats` พร้อมใช้แล้ว |
| **Rule 4 Gap (`SongReadOut` Metadata)** | `backend/models/stand/rehearsal_schemas.py:210-224`, `backend/services/stand/rehearsal_service.py:471-527` | `PATCH /layouts/{layout}/songs/{song}/meta` รับและคืน `subtitle`, `notes`, `default_beats`, `kind` แต่ `GET /layouts/{layout}/songs/{song}` (`SongReadOut`) คืนเฉพาะ `show_code`, `count_in_beats` (ยังไม่มี `kind`, `subtitle`, `notes`, `default_beats` แม้ `_song_row` จะดึง `SELECT *` มาแล้ว). **ผลกระทบ:** หาก `SongbookView` เปิดแก้ `subtitle`/`notes`/`default_beats` โดยไม่เติม 4 ฟิลด์ additive นี้ใน `SongReadOut` ค่าที่บันทึกไว้จะไม่ถูกโหลดกลับมาแสดงหลัง reload (ดู §3 User Decision) |
| Workspace Composable & Shell | `frontend/src/composables/stand/useRehearsalWorkspace.ts`, `frontend/src/layouts/stand/StandShell.vue`, `frontend/src/router/stand.ts` | `StandShell.vue` ใช้ป้าย 5 แท็บเดิม (`แสตนเชียร์ / ใบเพลง / ตรวจรายที่นั่ง / รายการจัดของ / จัดที่นั่ง`) และโหลด `project` แยก ref จาก `useRehearsalWorkspace` (ทำให้เปลี่ยน lifecycle ใน `SettingsView` แล้วยังไม่สะท้อนใน header/sidebar จนกว่าจะ reload); `useRehearsalWorkspace` ยังไม่มี `refreshLayouts()` สำหรับอัปเดต `blocked_seats` หลังแก้ผัง |
| Seat Grid & Management Views | `frontend/src/components/stand/RehearsalSeatGrid.vue`, `frontend/src/views/stand/{Stand,Songbook,Analytics,Badges,Settings}View.vue` | (1) `RehearsalSeatGrid.vue:82,259` บล็อก click ที่นั่งใน `blocked_seats` (`:disabled="blocked.has(...)"`) — โหมด 3 ของ `StandView` ต้องมี prop `allowBlockedSelect` เพื่อปลดบล็อกได้; (2) `SongbookView.vue` (917 บรรทัด) รวมตัวแก้คิว/ผังไว้กลางหน้า; (3) `StandView.vue` ยังรวมฟอร์มสร้างชนิดอุปกรณ์ไว้ด้วยกัน; (4) `AnalyticsView.vue:244` ใช้ `:global(.st-mobile-header)` ไม่ตรงกับ `.st-mobile-top` ของ `StandShell`; (5) `SettingsView.vue:107-130` มีปุ่ม `กลับไปเตรียมงาน` (`→ preparation`) ที่ผิด `LIFECYCLE_ALLOWED` (`422`) และขาดปุ่ม `lockdown → showcase` |
| Existing E2E & Unit Tests | `frontend/e2e/stand-review.spec.ts`, `frontend/e2e/stand-real-backend.spec.ts`, `frontend/src/__tests__/{rehearsal,standReviewCache}.spec.ts` | `stand-review.spec.ts:62-102` ทดสอบสร้าง/เผยแพร่เพลงจาก `SongbookView` โดยตรง (ต้องอัปเดตให้เปิด `LegacyCueSheetDrawer`); `stand-real-backend.spec.ts:55-82` อ้าง `1. กำหนดคลังอุปกรณ์` บน `StandView` และปุ่ม `เพิ่มคิว` บน `SongbookView` (ต้องอัปเดตให้สอดคล้องกับการย้ายคลังอุปกรณ์ไป `AnalyticsView` และย้ายตัวแก้คิวเข้า `LegacyCueSheetDrawer` เพื่อรักษา real-backend gate ให้ผ่าน 100%) |

---

## 3. Items Requiring User Confirmation Before Execution

> [!IMPORTANT]
> **Decision 1 (Rule 4 Gap) — Additive `SongReadOut` Metadata Fields (`kind`, `subtitle`, `notes`, `default_beats`):**
> `UI-SPEC.md` §6 กำหนดให้ `SongbookView` แก้ `show_code`, `title`, `subtitle`, `kind`, `notes`, `bpm`, `meter`, `default_beats`, `count_in_beats` ผ่าน `PATCH .../meta` แต่ `GET /layouts/{layout}/songs/{song}` (`SongReadOut`) ใน Phase 1 ยังไม่ได้ส่งคืน `kind`, `subtitle`, `notes`, `default_beats`
> - **(Recommended) Option A:** เพิ่ม 4 ฟิลด์ optional แบบ additive ใน `backend/models/stand/rehearsal_schemas.py::SongReadOut` และ `backend/services/stand/rehearsal_service.py::get_song` (ค่าเริ่มต้นตรง schema เดิม, 0 migration, 100% `030`-compatible) + เพิ่ม 1 assertion ใน `backend/tests/test_stand_rehearsal.py` เพื่อเปิดแก้ครบทุกฟิลด์ตาม `UI-SPEC.md` §6
> - **Option B:** จำกัด Phase 2 ไว้เฉพาะ `frontend/` 100% และแสดงใน `SongbookView` เฉพาะ 7 ฟิลด์ที่ `GET` คืนอยู่แล้ว (`title`, `show_code`, `kind`, `bpm`, `meter`, `count_in_beats`, `lyrics`) โดยพักฟิลด์ `subtitle`, `notes`, `default_beats` ไว้จนกว่าจะมีรอบแก้ backend

> [!NOTE]
> **Decision 2 — Scope Boundaries for Unbuilt Phase 3 & Phase 5 Routes:**
> Route `/stand/:projectId/studio/:songId` (Phase 3) และ `/stand/:projectId/live` (Phase 5) ยังไม่ถูก mount ใน `router/stand.ts` ตามแผน ROADMAP ดังนั้นใน Phase 2:
> - ปุ่ม `🎬 เปิดใน Studio` ใน `SongbookView` และปุ่ม `คุมซ้อมสด` ใน `StandView` จะแสดงเป็นปุ่ม disabled พร้อมข้อความบอกสถานะ (`พร้อมใช้งานในเฟสถัดไป`) เพื่อไม่ให้มี dead link โดยปุ่มทำงานหลักของ `SongbookView` ใน Phase 2 คือ `LegacyCueSheetDrawer.vue`
> - การสร้าง/แก้ไขชนิดอุปกรณ์ (`equipment.items`) ย้ายไปอยู่ที่แท็บ 4 `AnalyticsView` (`คลังอุปกรณ์ & จัดของ`) ตาม `UI-SPEC.md` §8 ส่วนแท็บ 1 `StandView` โหมด 2 (`ระบายแจกอุปกรณ์`) ทำหน้าที่ระบายแจก/ถอนอุปกรณ์ลงบนผังพร้อมลิงก์ลัดไปสร้างชนิดอุปกรณ์ที่แท็บ 4 หากยังไม่มีอุปกรณ์

---

## 4. Canonical Spec References

| เอกสาร | หัวข้อที่เป็นแหล่งอ้างอิงหลักสำหรับ Phase 2 |
|---|---|
| [ROADMAP.md](../ROADMAP.md) | Phase 2 Scope, Acceptance Gate, Verification Commands, §3 Test Strategy |
| [TIMELINE-SPEC.md](../TIMELINE-SPEC.md) | §1.1–§1.3 (Integer Beat, `beat_to_ms`, `6/8`, `count_in_beats`), §3 (Schemas), §4.1–§4.2 (Two-Register Reducer), §5 (Compiler Algorithm & Deterministic Ordering/Comparison), §6 (#2–#5 Hydration, Legacy Editing, Strict `lyric_line_map`), §7.1–§7.2 (References & Pre-Materialization Budget), §8 (14 Core + ADR-019 Golden Cases) |
| [API-SPEC.md](../API-SPEC.md) | §2.2 (Role × Lifecycle Write Matrix & Permissions), §3 (Error Codes `ERR-STAND-*`), §4.1 (Lifecycle transitions), §4.2 (Layouts/Zones/Blocked Seats), §4.14 (Active API Surface: `rehearsal`, `equipment`, `songs/trash`, `songs/{song}`, `meta`, `delete`, `restore`, `publish`, `overview`, `song-order`, `swap-history`) |
| [UI-SPEC.md](../UI-SPEC.md) | §2 (`.stand-root` Light Tokens & Typography), §3.3 (5-Tab Labels), §5 (`StandView` 4 Readiness Cards + 3 Modes), §6 (`SongbookView` + Tap Tempo + Metronome + Lyrics + Trash + `LegacyCueSheetDrawer`), §8 (`AnalyticsView` Catalog + Buffer % + Packing List), §9 (`BadgesView` Swap History + QR), §10 (`SettingsView` `LIFECYCLE_ALLOWED` fix), §14–§16 (States, Responsive, Accessibility/Thai typography) |
| [ARCHITECTURE.md](../ARCHITECTURE.md) | §2.2 (Frontend Directory Layout: `lib/stand/`, `composables/stand/`, `components/stand/`), §7.2 (Frontend Boundary Rules & `SeatMapEditor.vue` Pixel-only Exception) |
| [DECISIONS.md](../DECISIONS.md) | `ADR-013` (Light Theme `.stand-root`), `ADR-015` (Hybrid Theme scope — `.stand-studio-dark` อยู่ใน Phase 3), `ADR-016` (Dual-Runtime Compiler), `ADR-018` (#1–#3, #6), `ADR-019` |
| [architecture-review-resolution.md](architecture-review-resolution.md) | Findings `#3`, `#4`, `#5`, `#13`, `#15`, `#16` (Phase 2 obligations) |

---

## 5. Subphase Dependency Graph & Exact File Change Summary

### 5.1 Dependency Graph (`2A` → `2G`)

```mermaid
flowchart TD
    S2A["2A: ESLint Boundary Expansion & Negative Lint Tests"]
    S2B["2B: TS Timeline Compiler (18/18 Golden Parity) & Metronome / Tap Tempo"]
    S2C["2C: Rehearsal API Contracts, Workspace State, StandShell & Optional Additive SongReadOut"]
    S2D["2D: StandView (4 Readiness Cards + 3 Grid Modes) & RehearsalSeatGrid"]
    S2E["2E: SongbookView Clean Split & LegacyCueSheetDrawer Continuity Bridge"]
    S2F["2F: AnalyticsView (Catalog + Buffer %), BadgesView (Swap History + QR) & SettingsView (LIFECYCLE_ALLOWED)"]
    S2G["2G: E2E Continuity Updates, Full 4 Frontend Gates, Real-Backend Gate & Doc-Sync"]

    S2A --> S2B
    S2A --> S2C
    S2B --> S2C
    S2B --> S2D
    S2C --> S2D
    S2B --> S2E
    S2C --> S2E
    S2C --> S2F
    S2D --> S2G
    S2E --> S2G
    S2F --> S2G
```

### 5.2 Exact File Change List (Phase 2 Scope Only)

**Frontend `[NEW]`:**
- `frontend/src/lib/stand/timelineCompiler.ts` (`2B`)
- `frontend/src/lib/stand/metronome.ts` (`2B`)
- `frontend/src/components/stand/LegacyCueSheetDrawer.vue` (`2E`)
- `frontend/src/__tests__/standBoundaryLint.spec.ts` (`2A`)
- `frontend/src/__tests__/standTimelineCompiler.spec.ts` (`2B`)
- `frontend/src/__tests__/standMetronome.spec.ts` (`2B`)
- `frontend/src/__tests__/standViewModes.spec.ts` (`2D`)
- `frontend/src/__tests__/songbookMeta.spec.ts` (`2E`)
- `frontend/src/__tests__/standManagementViews.spec.ts` (`2F`)

**Frontend `[MODIFY]`:**
- `frontend/eslint.config.ts` (`2A`)
- `frontend/src/services/stand/rehearsal.ts` (`2C`)
- `frontend/src/composables/stand/useRehearsalWorkspace.ts` (`2C`)
- `frontend/src/layouts/stand/StandShell.vue` (`2C`)
- `frontend/src/components/stand/RehearsalSeatGrid.vue` (`2D`)
- `frontend/src/views/stand/StandView.vue` (`2D`)
- `frontend/src/views/stand/SongbookView.vue` (`2E`)
- `frontend/src/views/stand/AnalyticsView.vue` (`2F`)
- `frontend/src/views/stand/BadgesView.vue` (`2F`)
- `frontend/src/views/stand/SettingsView.vue` (`2F`)
- `frontend/src/__tests__/rehearsal.spec.ts` (`2C`)
- `frontend/e2e/stand-review.spec.ts` (`2G`)
- `frontend/e2e/stand-real-backend.spec.ts` (`2G`)

**Backend `[MODIFY]` *(Conditional on Decision 1 — Option A Recommended)*:**
- `backend/models/stand/rehearsal_schemas.py` (`2C` — 4 optional additive fields on `SongReadOut`)
- `backend/services/stand/rehearsal_service.py` (`2C` — include `kind`, `subtitle`, `notes`, `default_beats` in `get_song` dict)
- `backend/tests/test_stand_rehearsal.py` (`2C` — verify `GET /layouts/{layout}/songs/{song}` returns saved `subtitle`/`notes`/`default_beats`/`kind`)

**Docs `[MODIFY]` (Doc-Sync in `2G` หลังผ่าน verification ครบทุกด่าน):**
- `docs/5-cheer-stand/ROADMAP.md`
- `docs/5-cheer-stand/README.md`
- `docs/5-cheer-stand/TIMELINE-SPEC.md`
- `docs/5-cheer-stand/UI-SPEC.md`
- `docs/5-cheer-stand/ARCHITECTURE.md`
- `docs/5-cheer-stand/implementation/phase-2-frontend-parity-management-ui.md`

> **ไม่มีไฟล์ `[DELETE]` ใน Phase 2** · ห้ามแตะ `frontend/src/styles/stand.css` เพิ่ม `.stand-studio-dark` (Phase 3), ห้ามแตะ `SeatReview.vue` หรือ `GalleryView.vue` (Phase 5), ห้ามแตะ `router/stand.ts` เพิ่ม route Studio/Live, และห้ามแตะไฟล์โดเมน Pixel (`views/admin/**`, `components/ui/**`, `components/stand/SeatMapEditor.vue`)

---

## 6. Detailed Subphases (`2A`–`2G`)

---

### Subphase 2A — ESLint Boundary Expansion & Negative Lint Verification (Finding #15) (`✅ Complete`)

#### 1. Objective and Scope
ขยายกฎ `stand/import-boundary` ใน `frontend/eslint.config.ts` ก่อนสร้างไฟล์ใน `src/lib/stand/` เพื่อให้ทุกไฟล์ของ Stand ถูกบังคับเส้นแบ่ง `SEP-5` ทั้ง alias imports (`@/...`), relative imports (`../...`), และการห้าม import `SeatMapEditor.vue` (Pixel-only legacy exception) พร้อมเขียนชุดทดสอบ negative/positive ด้วย ESLint JS API

#### 2. Affected Files
- `[MODIFY]` `frontend/eslint.config.ts`
- `[NEW]` `frontend/src/__tests__/standBoundaryLint.spec.ts`

#### 3. Exact Changes
1. ขยาย `files` ใน block `stand/import-boundary` ให้ครอบ:
   - `src/views/stand/**/*.{vue,ts}`
   - `src/components/stand/**/*.{vue,ts}`
   - `src/layouts/stand/**/*.{vue,ts}`
   - `src/services/stand/**/*.ts`
   - `src/lib/stand/**/*.ts` *(ใหม่)*
   - `src/composables/stand/**/*.ts` *(ใหม่)*
   - `src/router/stand.ts`
2. คง `ignores: ['src/components/stand/SeatMapEditor.vue']` ไว้เฉพาะไฟล์ legacy ของ Pixel ตัวมันเอง
3. ขยาย `no-restricted-imports` `patterns`:
   - บล็อก Pixel admin views ทั้ง alias และ relative: `@/views/admin/*`, `@/views/admin/**`, `**/views/admin/*`, `**/views/admin/**`, `../admin/*`, `../admin/**`
   - บล็อก Pixel UI primitives ทั้ง alias และ relative: `@/components/ui/*`, `@/components/ui/**`, `**/components/ui/*`, `**/components/ui/**`, `../ui/*`, `../ui/**`
   - บล็อก Pixel layouts ทั้ง alias และ relative: `@/layouts/DashboardLayout*`, `@/layouts/EventWorkspaceLayout*`, `**/layouts/DashboardLayout*`, `**/layouts/EventWorkspaceLayout*`, `../DashboardLayout*`, `../EventWorkspaceLayout*`
   - บล็อก `SeatMapEditor.vue` สำหรับทุกไฟล์ Stand: `@/components/stand/SeatMapEditor*`, `**/SeatMapEditor*`, `./SeatMapEditor*`
   - *หมายเหตุ:* อนุญาต `@/lib/geometry`, `@/lib/wakeLock`, `@/lib/appChoice`, `@/stores/auth`, `@/types/stand` ตาม `ARCHITECTURE.md` §2.2 & §7.2
4. สร้าง `frontend/src/__tests__/standBoundaryLint.spec.ts` ใช้ `new ESLint({ cwd: frontendRoot })` เรียก `lintText(code, { filePath })`:
   - Negative tests (ต้องได้ error `no-restricted-imports`):
     - `src/lib/stand/sample.ts` import `../../components/ui/BaseButton.vue` และ `@/views/admin/Dashboard.vue`
     - `src/composables/stand/sample.ts` import `../../layouts/DashboardLayout.vue` และ `@/layouts/EventWorkspaceLayout.vue`
     - `src/views/stand/Sample.vue` import `../../components/stand/SeatMapEditor.vue` และ `@/components/stand/SeatMapEditor.vue`
     - `src/components/stand/Sample.vue` import `./SeatMapEditor.vue`
   - Positive tests (ต้องได้ 0 `no-restricted-imports` errors):
     - `src/lib/stand/sample.ts` import `@/lib/geometry` และ `@/services/stand/rehearsal`
     - `src/composables/stand/sample.ts` import `@/stores/auth` และ `@/types/stand`

#### 4. Verification Commands
```bash
cd frontend && npm run lint && npm run test:unit -- standBoundaryLint
```

#### 5. Acceptance Criteria
- `npm run lint` (oxlint + eslint + colors + palette) ผ่าน 0 errors บนโค้ดเดิมทั้งหมด (ไม่เกิด false positive กับ `SeatMapEditor.vue` หรือไฟล์ Pixel)
- `standBoundaryLint.spec.ts` ผ่าน 100% ทั้ง negative cases และ positive cases

#### 6. Rollback Considerations
- เปลี่ยนเฉพาะ config lint และไฟล์ test; revert `eslint.config.ts` ได้ทันทีโดยไม่กระทบ runtime

---

### Subphase 2B — TypeScript Timeline Compiler (18/18 Golden Parity) & Web Audio Metronome / Tap Tempo (`✅ Complete`)

#### 1. Objective and Scope
สร้าง pure TypeScript modules ใต้ `frontend/src/lib/stand/`:
1. `timelineCompiler.ts` — TypeScript Preview Compiler ที่ให้ผลลัพธ์ตรงกับ `backend/core/stand/timeline_compiler.py` แบบ Canonical JSON 100% ครบทุกกฎใน `TIMELINE-SPEC.md` §1–§8 และ `ADR-019`
2. `metronome.ts` — Web Audio Lookahead Metronome + `TapTempoTracker` พร้อมรองรับ `4/4`, `3/4`, `2/4`, `6/8` (เน้นบีต 1 และบีต 4), `count_in_beats`, และ Autoplay blocked fallback

#### 2. Affected Files
- `[NEW]` `frontend/src/lib/stand/timelineCompiler.ts`
- `[NEW]` `frontend/src/lib/stand/metronome.ts`
- `[NEW]` `frontend/src/__tests__/standTimelineCompiler.spec.ts`
- `[NEW]` `frontend/src/__tests__/standMetronome.spec.ts`

#### 3. Exact Design & Parity Invariants
- **`timelineCompiler.ts` (Mirror ของ `backend/core/stand/timeline_compiler.py`):**
  - Export ค่าคงที่เพดานเดียวกับ Python (`MAX_LYRIC_LINES = 200`, `MAX_LYRIC_LINE_CHARS = 500`, `MAX_MAIN_CLIPS = 256`, `MAX_TOTAL_BEATS = 4_096`, `MAX_OVERLAY_TRACKS = 16`, `MAX_CLIPS_PER_TRACK = 128`, `MAX_TOTAL_OVERLAY_CLIPS = 512`, `MAX_LYRIC_BLOCKS = 256`, `MAX_SECTIONS = 32`, `MAX_EQUIPMENT_ITEMS = 64`, `MAX_SAVED_PATTERNS = 64`, `MAX_COMPILED_SLICES = 1_024`, `MAX_WORK_OPS = 250_000`, `MAX_ISSUES_RETURNED = 200`, `MAX_FRAME_BEATS = 128`)
  - Export `TimelineCompilerError` (`code`, `message`, `statusCode = 422`) สำหรับ hard validation (`ERR-STAND-TIMELINE-LIMIT-EXCEEDED`, `ERR-STAND-REHEARSAL-INVALID`, `ERR-STAND-CLIP-TARGET-INVALID`)
  - `beatToMs(beat: number, bpm: number): number`: `Math.floor((beat * 60_000 + Math.floor(bpm / 2)) / bpm)` (ยืนยัน `beatToMs(1, 192) === 313` และ `beatToMs(3, 180) === 1000`)
  - `beatsPerBar(meter: string): number`
  - **Unicode Code-Point Comparison Helper (`compareCodePoints(a, b)`):** เปรียบเทียบด้วย `codePointAt` แทน `localeCompare` เพื่อให้ลำดับของ `track_id`, `clip_id`, `code`, `message` ตรงกับ Python ทุกอักขระ
  - **Input Validators:**
    - `validateTargetSelector(selector)`: mutual exclusion (`global` ไม่มี `zone_id`/ไม่มี `seats`; `zone` มี `zone_id` ไม่มี `seats`; `seats` ไม่มี `zone_id`, `seats.length >= 1`, ไม่มีพิกัดซ้ำ)
    - `validateWaveSpec(wave)`: `fixed_beats` ต้องมี `hold_beats` (`1..64`); `until_clip_end` ต้องมี `hold_beats == null`
    - `validateTimelineLimits(doc, lyrics, kit)`
    - `validateTimelineReferences(doc, validSeats, validZoneIds, lyricCount)` (ID ห้ามซ้ำทั้งเอกสาร, `zone_id` มีอยู่จริง, `seats` อยู่ใน `validSeats`, `line`/`line_no <= lyricCount`, และตรวจ `is_continuation` preconditions ตรงกับ `timeline_compiler.py:262-274`)
  - **Pure Hydration (`hydrateLegacySheetToTimeline`):**
    - คืน `{ doc, blocker }`: `id = "legacy-clip-${songId}-${i}"`, ตั้ง `retrigger: true` บนทุก authored move, เรียง `moves`/`targets` keys ตาม `(row, col)`, หาก `beats` นอก `1..512` หรือเกิน `validateTimelineLimits` คืน `{ doc: null, blocker: { code, message } }` โดยไม่ตัดข้อมูล
  - **Compiler Pipeline (`compileTimeline`):**
    1. Empty `main_clips` → `EMPTY_TIMELINE` (`cues: []`, `frames: []`, `has_errors: true`)
    2. Overlap pre-check (`LYRIC_OVERLAP`, `TRACK_OVERLAP` ข้าม muted track) → หากพบคืน `cues: []`, `frames: []`, sorted issues, `has_errors: true` ทันที
    3. `BAR_ALIGNMENT_WARNING` (non-blocking warning เมื่อ `total_beats % beatsPerBar(meter) !== 0`)
    4. Overlay pre-resolution + **Budget Component (1)** (candidate count ก่อน resolve/กรอง/ขยาย wave), `TRACK_MUTED`, `CLIP_OUT_OF_RANGE`, `CLIP_TRUNCATED`, `EMPTY_TARGET`, integer wave ranking (`left_to_right`, `right_to_left`, `bottom_to_top`, `top_to_bottom`, `center_out`, `edges_in`) + dense grouping + `WAVE_TOO_SHORT` + **ทิ้งกลุ่มที่ `clampedStart >= clampedEnd` ก่อนสะสม cut points**
    5. Lyric block truncate / out-of-range
    6. Cut points + auto-chunk `> 128` beats → ตรวจ `slices.length <= 1_024`
    7. **Budget Component (2) & (3)** (`activeSeats.length * slices.length` + `sum(iv.seats.size * overlappingSlices)` ด้วย binary search) ก่อนสร้าง `frames`/`cues`
    8. Two-register reducer (`baseHeld`, `effectiveHeld`), winner precedence `(order_index, track_id, clip_id)` descending, `HAND_CONFLICT`, `HAND_DUPLICATE`, `EQUIPMENT_MISMATCH`, `MOVEMENT_UNCONFIRMED`, `_shouldKeepAuthored` (รักษา action-only, `retrigger=true`, distinct action), `"กลับท่าหลัก"` / `"กลับท่าเสริม"` / `"เก็บท่า"`, color hand order `["ขวา", "สองมือ", "ซ้าย"]`, และ `TARGET_MISMATCH` เฉพาะที่นั่งไม่ถูก overlay ทับ
    9. Deterministic issue sorting + `has_errors` ประเมินก่อนตัดที่ 200 รายการ + `truncated_issues_count`
    10. ทุก `CompiledIssue.message` ใช้ข้อความภาษาไทยเดียวกับ `timeline_compiler.py` ทุกตัวอักษร
  - `projectCompiledToSheet(title, bpm, meter, lyrics, compiled)`
- **`metronome.ts`:**
  - `beatAccent(barBeatIndex: number, meter: string): 'primary' | 'secondary' | 'normal'` (`6/8`: index `0` = `'primary'`, index `3` = `'secondary'`; อื่นๆ: index `0` = `'primary'`)
  - `describeMeter(meter: string, bpm: number): string` (สำหรับ `6/8` แสดงคำอธิบายพัลส์ต่อห้องและจังหวะใหญ่/นาทีตาม `TIMELINE-SPEC.md` §1.2)
  - `TapTempoTracker`:
    - `tap(nowMs?: number): { bpm: number | null; tapCount: number; resetOccurred: boolean }`
    - รีเซ็ตเมื่อ `nowMs - lastTapMs > 2500`
    - เก็บสูงสุด `8` ช่วงล่าสุด (สูงสุด `9` taps); ต้องมีอย่างน้อย `3` taps (`2` ช่วง) ก่อนคำนวณ BPM
    - หาค่า `median` ของช่วงทั้งหมด → กรองเฉพาะช่วงใน `[0.65 * median, 1.35 * median]` → คำนวณ `Math.round(60_000 / mean)` และ clamp ใน `[40, 240]`
    - `reset(): void`
  - `LookaheadMetronome`:
    - Web Audio API oscillator click (`1000Hz` primary, `750Hz` secondary, `550Hz` normal, `30ms` envelope) บน lookahead clock (`lookaheadMs = 25`, `scheduleAheadSec = 0.1`)
    - รองรับ `countInBeats` (`-countInBeats .. -1` เป็น `isCountIn: true`, แล้วเริ่ม `0, 1, 2, ...`)
    - ตรวจ Autoplay policy: หาก `AudioContext` สร้างไม่ได้ (`typeof AudioContext === 'undefined'`) คืน `audioState = 'unsupported'`; หาก `ctx.state === 'suspended'` หลัง `resume()` คืน `audioState = 'suspended'` พร้อม method `unlockAudio(): Promise<boolean>` สำหรับปุ่ม `"🔇 แตะเพื่อเปิดเสียงเคาะจังหวะ"`
    - `start()`, `stop()`, `setTempo(bpm, meter)`, `dispose()`

#### 4. Required Tests
- `frontend/src/__tests__/standTimelineCompiler.spec.ts`:
  - โหลด `../../../backend/tests/fixtures/stand_timeline_golden.json` ตรงด้วย `fs.readFileSync` → รันครบทั้ง **18 เคส** แบบ `expect(actual).toEqual(case.expected)` (รวม deterministic hydration IDs ซ้ำ 2 รอบในเคส `01_legacy_hydration_roundtrip`)
  - ตรวจ cue-to-frame replay invariant ทุกเคสที่มี cues (`replayFramesFromCues(actual.cues) === actual.frames`)
  - Unit tests parity กับ `test_stand_timeline_compiler.py`: `beatToMs` half-up & split invariance, `TargetSelector`/`WaveSpec` validation, invalid `is_continuation` throws 422, `TRACK_OVERLAP` deterministic empty preview, pre-materialization budget overflow (Component 1 & Component 2/3), `> 200` issue truncation preserving `has_errors`, oversized legacy hydration blocker, `projectCompiledToSheet`
- `frontend/src/__tests__/standMetronome.spec.ts`:
  - `TapTempoTracker`: `< 3` taps คืน `null`; 4 taps @ `500ms` คืน `120 BPM`; gap `> 2500ms` รีเซ็ตชุดเดิม; outlier 1 ครั้งนอก `[0.65×median, 1.35×median]` ถูกตัดออกโดยไม่ทำให้ BPM เพี้ยน; clamp `< 40 → 40` และ `> 240 → 240`; sliding window สูงสุด 8 intervals
  - `beatAccent` & `describeMeter`: ครบ `4/4`, `3/4`, `2/4`, `6/8`
  - `LookaheadMetronome`: mock `AudioContext` + `vi.useFakeTimers()` ตรวจ `countInBeats` pre-roll beat indices, การเปลี่ยน BPM/meter ระหว่างเล่น, Autoplay `suspended` → `unlockAudio()`, และ `stop()`/`dispose()` ล้าง timer หมด

#### 5. Verification Commands
```bash
cd frontend && npm run type-check && npm run lint && npm run test:unit -- standTimelineCompiler standMetronome
```

#### 6. Acceptance Criteria
- 18/18 Golden Fixtures ผ่าน 100% ตรงกับ Python แบบ field-by-field และข้อความภาษาไทยตรงทุกตัวอักษร
- ไม่มี `any` ใน `timelineCompiler.ts` หรือ `metronome.ts`, ผ่าน `vue-tsc` (`noUncheckedIndexedAccess: true`) และ `stand/import-boundary`
- `TapTempoTracker` และ `LookaheadMetronome` ผ่าน unit tests ครบทุก edge case

#### 7. Rollback Considerations
- Pure library modules ใหม่ใต้ `src/lib/stand/` ยังไม่ผูกกับ view ใดๆ → ลบหรือ revert ได้อิสระโดยไม่กระทบแอป

---

### Subphase 2C — Rehearsal Service Contracts, Workspace State, `StandShell.vue` & Optional Additive `SongReadOut` (`✅ Complete`)

#### 1. Objective and Scope
อัปเดต TypeScript API contracts ใน `services/stand/rehearsal.ts` ให้ตรงกับ Phase 1 Backend (`rehearsal_schemas.py`), เพิ่ม helper จัดการ `lyric_line_map`, เพิ่ม capability/layout-refresh helpers ใน `useRehearsalWorkspace.ts`, และปรับป้าย 5 แท็บ + sync `LifecycleBadge` ใน `StandShell.vue` *(และหากอนุมัติ Decision 1 Option A: เพิ่ม 4 ฟิลด์ additive บน `SongReadOut`)*

#### 2. Affected Files
- `[MODIFY]` `frontend/src/services/stand/rehearsal.ts`
- `[MODIFY]` `frontend/src/composables/stand/useRehearsalWorkspace.ts`
- `[MODIFY]` `frontend/src/layouts/stand/StandShell.vue`
- `[MODIFY]` `frontend/src/__tests__/rehearsal.spec.ts`
- *(Conditional on Decision 1 Option A)* `[MODIFY]` `backend/models/stand/rehearsal_schemas.py`, `backend/services/stand/rehearsal_service.py`, `backend/tests/test_stand_rehearsal.py`

#### 3. Exact Changes
1. **`frontend/src/services/stand/rehearsal.ts`:**
   - ขยาย types ให้ตรงกับ `backend/models/stand/rehearsal_schemas.py` 100%:
     - `Move`: เพิ่ม `retrigger?: boolean`
     - `SongKind = 'grid_timeline' | 'choreography' | 'transition'`
     - `DashboardSong`: เพิ่ม `show_code?: string | null`, `bpm?: number`, `meter?: string`, `count_in_beats?: number`, `kind?: SongKind`, `order_index?: number`, `release_id?: string | null`, `is_timeline_persisted?: boolean`, `updated_at?: string | null`
     - `Dashboard`: เพิ่ม `equipment_version?: number`, `zones_version?: number`, `patterns_version?: number`
     - `SongResponse`: เพิ่ม `equipment_version?: number`, `zones_version?: number`, `layout_updated_at?: string`, `show_code?: string | null`, `count_in_beats?: number`, `kind?: SongKind`, `subtitle?: string | null`, `notes?: string | null`, `default_beats?: number`, `is_timeline_persisted?: boolean`, `timeline?: TimelineSourceDoc | null`, `compiled?: CompiledTimeline | null`, `timeline_upgrade_blocker?: TimelineUpgradeBlocker | null`
     - `PublishResponse`: `{ published: boolean; release_id?: string | null; warnings?: CompiledIssue[] }`
     - `SongMetaPatch`, `SongMetaResponse`, `SongTrashItem`, `SongDeleteResponse`, `SongRestoreResponse`, `SwapHistoryMove`, `SwapHistoryItem`, `SwapHistoryPage`, `GreenImportResult` (เพิ่ม `deleted_song_exists?: { song_id?: number; title?: string; show_code?: string }[]`)
   - เพิ่ม API methods:
     - `patchSongMeta(layoutId, songId, payload: SongMetaPatch): Promise<SongMetaResponse>` → `PATCH /layouts/${layoutId}/songs/${songId}/meta`
     - `fetchTrashedSongs(layoutId): Promise<SongTrashItem[]>` → `GET /layouts/${layoutId}/songs/trash`
     - `deleteSong(layoutId, songId, version): Promise<SongDeleteResponse>` → `DELETE /layouts/${layoutId}/songs/${songId}` (`params: { version }`)
     - `restoreSong(layoutId, songId, version): Promise<SongRestoreResponse>` → `POST /layouts/${layoutId}/songs/${songId}/restore` (`{ version }`)
     - `fetchSwapHistory(layoutId, opts?: { limit?: number; cursor?: number }): Promise<SwapHistoryPage>` → `GET /layouts/${layoutId}/swap-history`
     - อัปเดต `publishSong(layoutId, songId, version, deps?: { equipment_version?: number; zones_version?: number; layout_updated_at?: string }): Promise<PublishResponse>` (ยังคง backward-compatible เมื่อไม่ส่ง `deps` สำหรับ legacy songs!)
     - อัปเดต `fetchSeatPreview(layoutId, songId, seat, source?: 'draft' | 'published')`
   - เพิ่ม pure helper `buildLyricLineMap(originalCount: number, rows: { origLine: number | null; text: string }[]): { lyrics: string[]; lyricLineMap: Record<number, number | null>; removedOrigLines: number[] }` สำหรับสร้าง `lyric_line_map` ที่ถูกต้องตาม `TIMELINE-SPEC.md` §6 #5 (identity map เมื่อแก้ข้อความ, permutation map เมื่อสลับแถว, `null` เมื่อลบแถวเดิม)
2. **`frontend/src/composables/stand/useRehearsalWorkspace.ts`:**
   - เพิ่ม `refreshLayouts()` และ `replaceLayout(updated: StandLayout)` เพื่ออัปเดต `blocked_seats` / layout metadata หลังแก้ไขใน `StandView` Mode 3
   - เพิ่ม computed permissions ตาม Role × Lifecycle Write Matrix (`API-SPEC.md` §2.2) โดยอ่านจาก `auth.isAdmin`, `project.value?.my_role`, `project.value?.lifecycle`:
     - `isHead`
     - `canEditRehearsal` (`preparation`/`rehearsal`: `head`/`designer`/`staff`; `lockdown`: `head`/`designer`; `showcase`: `head`/`admin`)
     - `canManageDesign` (`head`/`designer` ใน `preparation`/`rehearsal`/`lockdown`; `head`/`admin` ใน `showcase`)
     - `canManageRoster` (matrix เดียวกับ `canManageDesign`)
     - `canRunLive` (`head`/`designer`/`staff` ใน `preparation`/`rehearsal`/`lockdown`; `head`/`admin` ใน `showcase`)
   - Export reactive `project` shared ref หรือ helper `syncProject(next)` ให้ `StandShell.vue` ใช้แสดง `LifecycleBadge` ที่ซิงก์ทันทีเมื่อ `SettingsView` เปลี่ยน lifecycle
3. **`frontend/src/layouts/stand/StandShell.vue`:**
   - อัปเดตป้าย 5 แท็บตาม `UI-SPEC.md` §3.3 (คง route name & path เดิมทุกตัว):
     - `stand-stand` → `ภาพรวมแสตน`
     - `stand-songs` → `ใบเพลง`
     - `stand-gallery` → `ตรวจคิว & ใบพิมพ์`
     - `stand-analytics` → `คลังอุปกรณ์ & จัดของ`
     - `stand-badges` → `จัดคน & ป้ายชื่อ`
   - ซิงก์ `project` กับ `useRehearsalWorkspace` เมื่อ `SettingsView` เรียก `setProject(updated)`
4. *(หากอนุมัติ Decision 1 Option A)* **`backend/models/stand/rehearsal_schemas.py` & `backend/services/stand/rehearsal_service.py`:**
   - เพิ่ม `kind: str = "grid_timeline"`, `subtitle: str | None = None`, `notes: str | None = None`, `default_beats: int = 16` ใน `SongReadOut` และส่งคืนในทั้ง branch v1 และ legacy ของ `get_song`

#### 4. Required Tests
- `frontend/src/__tests__/rehearsal.spec.ts`:
  - `buildLyricLineMap`: แก้ข้อความเดิม (identity map), สลับบรรทัด `["A","B"] → ["B","A"]` ได้ `{ 1: 2, 2: 1 }`, แทรกบรรทัดกลาง, ลบบรรทัดเดิมคืน `removedOrigLines` และ `lyricLineMap[old] = null`
  - Role × Lifecycle helper matrix unit test ครบทั้ง 4 roles × 4 lifecycles
- *(ถ้าทำ Decision 1 Option A)* `backend/tests/test_stand_rehearsal.py`: test `PATCH .../meta` บันทึก `subtitle`, `notes`, `default_beats`, `kind` แล้ว `GET /layouts/{layout}/songs/{song}` คืนค่าเดิมครบ

#### 5. Verification Commands
```bash
cd frontend && npm run type-check && npm run lint && npm run test:unit -- rehearsal
# และถ้าอนุมัติ Decision 1 Option A:
docker compose -f docker-compose.test.yml run --rm test_runner pytest tests/test_stand_rehearsal.py tests/test_stand_boundary.py
```

#### 6. Acceptance Criteria
- TypeScript types ของ `rehearsal.ts` ตรงกับ `rehearsal_schemas.py` ทุกฟิลด์ ไม่มี `any`
- `StandShell.vue` แสดง 5 แท็บใหม่ครบทั้ง desktop sidebar และ mobile bottom nav และซิงก์ `LifecycleBadge` ทันทีเมื่อเปลี่ยน lifecycle
- ไม่ทำลาย callers เดิม (`SeatReview.vue`, `GalleryView.vue`)

#### 7. Rollback Considerations
- การเพิ่ม field optional และ API wrappers เป็น additive 100% — revert ได้โดยไม่กระทบหน้า `SeatReview` หรือ backend

---

### Subphase 2D — `StandView.vue` (4 Readiness Cards + 3 Modes on Seat Grid) & `RehearsalSeatGrid.vue` (`✅ Complete`)

#### 1. Objective and Scope
ยกระดับแท็บ 1 (`StandView.vue`) ให้เป็นศูนย์ภาพรวมแสตนและการทำงานบนผังแสตนขนาดใหญ่ 3 โหมดในบริบทเดียวตาม `UI-SPEC.md` §5:
1. **แถบสรุปความพร้อมโชว์ 4 การ์ด**
2. **โหมด 1: `▶ เล่นพรีวิวโชว์`** (default) — เล่นพรีวิวคิว/สีอุปกรณ์บนผังพร้อม transport bar + เมโทรนอม Web Audio + ค้นหา/focus ที่นั่ง + การ์ดรายละเอียดที่นั่ง
3. **โหมด 2: `🎒 ระบายแจกอุปกรณ์`** — เลือกมือ + อุปกรณ์ ระบายแจก/ถอนลงที่นั่งพร้อม OCC (`equipment_version`)
4. **โหมด 3: `🗺️ ตั้งโซน & ที่นั่งปิดกั้น`** — สร้าง/แก้/ลบโซน และสลับที่นั่งปิดกั้น (`blocked_seats`) บนผังเดียวกัน

#### 2. Affected Files
- `[MODIFY]` `frontend/src/components/stand/RehearsalSeatGrid.vue`
- `[MODIFY]` `frontend/src/views/stand/StandView.vue`
- `[NEW]` `frontend/src/__tests__/standViewModes.spec.ts`

#### 3. Exact Changes
1. **`frontend/src/components/stand/RehearsalSeatGrid.vue`:**
   - เพิ่ม optional props แบบ backward-compatible:
     - `allowBlockedSelect?: boolean` (default `false`) — เมื่อ `true` (ใช้ใน `StandView` Mode 3 เท่านั้น) ยอมให้คลิก/ลากที่นั่งที่ถูกบล็อกได้เพื่อสลับเปิด/ปิด `blocked_seats`
     - `focusSeat?: string` (default `''`) — เมื่อมีค่า ให้หรี่ที่นั่งอื่นด้วย class `.rsg-seat--dimmed` (`opacity: 0.28`) เพื่อเน้นที่นั่งที่ค้นหา/focus ตาม `UI-SPEC.md` §5.1
2. **`frontend/src/views/stand/StandView.vue`:**
   - **Header & 4 Readiness Cards:**
     - การ์ด 1 — **เพลงพร้อมโชว์:** `publishedCount / totalSongs` + ป้ายจำนวนเพลงที่ `has_unpublished_changes`
     - การ์ด 2 — **จัดคนลงที่นั่ง:** `roster.length / activeSeatCount` + เปอร์เซ็นต์ + จำนวนที่นั่งปิดกั้น
     - การ์ด 3 — **แจกอุปกรณ์ประจำที่นั่ง:** จำนวนที่นั่งที่มีอุปกรณ์ / `activeSeatCount` + จำนวนชนิดอุปกรณ์ (`Object.keys(equipment.items).length`)
     - การ์ด 4 — **โซน & สถานะงาน:** `zones.length` โซน + `LifecycleBadge` + ปุ่ม `คุมซ้อมสด` (แสดงเฉพาะ `ws.canRunLive` แบบ disabled พร้อมป้าย `"Phase 5"` จนกว่า `LiveConductorView` จะสร้างใน Phase 5)
   - **Mode Switcher (`StageTabs` หรือ segmented bar):**
     - **Mode 1 (`preview` — ค่าเริ่มต้น):**
       - Dropdown เลือกเพลงจาก `dashboard.songs` → โหลด `fetchSong(layoutId, songId)` (แสดง loading/error/empty แยกชัดตาม `docs/rules/frontend.md`)
       - Transport bar: `⏮ / ▶ เล่น / ⏸ หยุด / ⏭`, ป้ายคิว `i+1 / N`, สัญญาณ/คำร้อง, `BPM · meter` (`tabular-nums`), สวิตช์คลิกเมโทรนอม (`LookaheadMetronome` จาก `2B` + ปุ่มปลดล็อกเสียงเมื่อ Autoplay suspended)
       - เดินคิวอัตโนมัติตาม `beatToMs(duration_beats, bpm)` เมื่อกดเล่น และหยุดสะอาดใน `onBeforeUnmount` / เมื่อสลับโหมดหรือเปลี่ยนผัง
       - ช่องค้นหาที่นั่ง (ชื่อเล่น/ชื่อจริง/รหัส/ป้ายที่นั่ง) → focus บนผัง (`:focus-seat`) + การ์ดรายละเอียดที่นั่งที่คลิก (ชื่อ, อุปกรณ์ประจำที่นั่ง, และคำสั่งท่าในคิวปัจจุบัน)
     - **Mode 2 (`equipment`):**
       - ย้ายฟอร์ม "กำหนดชนิดอุปกรณ์" ออกจากหน้านี้ไปอยู่ `AnalyticsView.vue` (แสดงลิงก์ไปแท็บ `คลังอุปกรณ์ & จัดของ` หากยังไม่มีอุปกรณ์ในผัง)
       - เลือกมือ (`ซ้าย`/`ขวา`/`สองมือ`) + อุปกรณ์ (chip/select) → เลือก/ลากคลุมที่นั่งบน `RehearsalSeatGrid` → กด `แจกให้ที่เลือก` หรือ `ถอนจากที่เลือก` → `saveEquipment(layout.id, dashboard.equipment_version ?? dashboard.version, nextKit)` → `refreshDashboard()`
       - ปิดปุ่มแก้ไขเมื่อ `!ws.canEditRehearsal` พร้อมข้อความบอกเหตุผล (เช่น `lockdown`/`showcase`)
     - **Mode 3 (`zones`):**
       - **ส่วนจัดการโซน:** รายการโซนเดิม (คลิกเพื่อโหลด cells เข้า selection), ฟอร์มสร้าง/แก้ไขชื่อ + สีโซนจากที่นั่งที่เลือก (`createZone` / `updateZone`), ปุ่มลบโซน (`deleteZone` พร้อมแสดง error `ERR-STAND-ZONE-IN-USE` จาก server ชัดเจน), หลังแก้เรียก `refreshDashboard()` เพื่อรับ `zones_version` ใหม่
       - **ส่วนที่นั่งปิดกั้น (`blocked_seats`):** ปุ่มสลับ `ปิดกั้นที่นั่งที่เลือก` / `ปลดบล็อกที่นั่งที่เลือก` (เปิด `:allow-blocked-select="true"` บน `RehearsalSeatGrid`) → เรียก `setBlockedSeats(layout.id, nextBlocked)` → `ws.replaceLayout(updated)` + `ws.refreshDashboard()` (แสดง error `ERR-STAND-LAYOUT-BLOCKED` หากมีเพลง/รายชื่ออ้างอยู่)
       - ปิดการแก้ไขเมื่อ `!ws.canManageDesign`

#### 4. Required Tests
- `frontend/src/__tests__/standViewModes.spec.ts`:
  - Render 4 readiness cards ด้วยตัวเลขที่ถูกต้อง (รวมกรณีไม่มีเพลง/ไม่มีอุปกรณ์/มี blocked seats)
  - สลับระหว่าง 3 โหมด (`preview` → `equipment` → `zones`) และตรวจว่า playback/metronome หยุดเมื่อออกจากโหมด `preview`
  - โหมด `equipment`: แจก/ถอนอุปกรณ์เรียก `saveEquipment` ด้วย `equipment_version` ที่ถูกต้อง
  - โหมด `zones`: สร้าง/ลบโซน และ toggle `blocked_seats` เรียก `createZone`/`deleteZone`/`setBlockedSeats` ถูกต้อง และแสดง error จาก API โดยไม่กลืนเป็น empty state

#### 5. Verification Commands
```bash
cd frontend && npm run type-check && npm run lint && npm run test:unit -- standViewModes
```

#### 6. Acceptance Criteria
- `StandView.vue` แสดง 4 การ์ดความพร้อมและ 3 โหมดบนผังเดียวครบถ้วน ใช้งานได้ทั้ง desktop และ mobile โดยไม่มี overflow แนวนอน
- ทุก state (`loading`, `error`, `empty`) แยกชัดเจนตาม `docs/rules/frontend.md`
- `RehearsalSeatGrid` คง backward-compatibility กับ `BadgesView`, `GalleryView`, และ `LegacyCueSheetDrawer`

#### 7. Rollback Considerations
- เปลี่ยนเฉพาะ `StandView.vue` และเพิ่ม optional props บน `RehearsalSeatGrid.vue` — revert กลับได้โดยไม่กระทบ API หรือแท็บอื่น

---

### Subphase 2E — `SongbookView.vue` Clean Separation & `LegacyCueSheetDrawer.vue` Continuity Bridge (`✅ Complete`)

#### 1. Objective and Scope
1. แยกตัวแก้คิว/ผังที่นั่งเดิมออกจาก `SongbookView.vue` ไปอยู่ในคอมโพเนนต์ **`LegacyCueSheetDrawer.vue`** (Continuity Bridge ตาม `ROADMAP.md` Phase 2–3) เพื่อรักษาความสามารถสร้าง/แก้/เผยแพร่เพลง legacy ครบ 100%
2. ปรับ `SongbookView.vue` ให้เป็นหน้าจัดการใบเพลงที่สะอาด ปราศจากผังที่นั่ง/ฟอร์มใส่ท่าปะปนในหน้าหลัก: ลำดับเพลง (drag-reorder + ↑/↓), ตั้งค่าหัวเพลง/BPM/`6/8`/`count_in_beats`, **Tap Tempo**, **ทดลองฟังเมโทรนอม Web Audio**, **บรรณาธิการเนื้อร้องพร้อม `lyric_line_map`**, เผยแพร่/เปิดภาพรวม, และ **ถังขยะกู้คืนเพลง (`songs/trash`)**

#### 2. Affected Files
- `[NEW]` `frontend/src/components/stand/LegacyCueSheetDrawer.vue`
- `[MODIFY]` `frontend/src/views/stand/SongbookView.vue`
- `[NEW]` `frontend/src/__tests__/songbookMeta.spec.ts`

#### 3. Exact Changes
1. **`frontend/src/components/stand/LegacyCueSheetDrawer.vue`:**
   - Props: `open: boolean`, `layout: StandLayout`, `dashboard: Dashboard`, `songId: number` (`0` = สร้างร่างใหม่, `>0` = โหลดเพลง legacy เดิม), `canEdit: boolean`
   - Emits: `close`, `saved(songId: number)`, `published(songId: number)`
   - ย้ายตรรกะแก้คิวเดิมจาก `SongbookView.vue` มาทั้งหมด (undo/redo 40 ขั้น, cue list, cue form, `RehearsalSeatGrid` พร้อม layer switch `ภาพจริงจากท่า`/`สีเป้าหมาย`, move editor, target color paint, `จับคู่สีกับอุปกรณ์` + ambiguous chooser, `issues` jump link, `บันทึกและตรวจร่าง`, `บันทึกและเผยแพร่`)
   - **Guards สำคัญ:**
     - หากโหลดเพลงแล้วพบ `is_timeline_persisted === true` → แสดงข้อความแจ้งว่าเพลงนี้อัปเกรดเป็น Studio v1 แล้วและปิดปุ่ม `บันทึก` แบบ legacy (ป้องกัน `409 ERR-STAND-TIMELINE-UPGRADED`)
     - หากมี `timeline_upgrade_blocker` → แสดงแบนเนอร์อธิบายสาเหตุที่ยังไม่เข้า Studio v1 และยืนยันว่ายังแก้/เผยแพร่บน Legacy Drawer ได้ตามปกติ (`TIMELINE-SPEC.md` §6 #4)
     - ปิดด้วยปุ่ม `×` หรือ `Esc` พร้อมยืนยันหากมีร่างที่ยังไม่บันทึก
   - คง accessible labels ที่สำคัญ (`ชื่อเพลง`, `เพิ่มคิว`, `สัญญาณเริ่ม`, `ฝั่งซ้ายของพี่`, `ใส่ท่าให้ที่เลือก`, `บันทึกและเผยแพร่`) ให้ชัดเจนและใช้งานง่ายกับ keyboard/screen reader
2. **`frontend/src/views/stand/SongbookView.vue`:**
   - **แถบสรุป:** จำนวนเพลงทั้งหมด, เผยแพร่แล้ว, มีร่างใหม่ (`has_unpublished_changes`), ปุ่ม `🗑 ถังขยะ` (เปิดลิ้นชักกู้คืน) และปุ่ม `+ สร้างเพลงใหม่ (Legacy)` (เปิด `LegacyCueSheetDrawer` ที่ `songId = 0`)
   - **คอลัมน์ซ้าย — Setlist (ลำดับเพลง):**
     - แสดง `[show_code || (order_index + 1)]`, `title`, `kind`, `bpm · meter`, `count_in_beats` (เมื่อ > 0), ป้ายสถานะ (`เผยแพร่แล้ว` / `มีร่างใหม่` / `ร่าง`), ป้าย `v1` หรือ `Legacy`
     - รองรับ **Drag-and-drop reorder** (HTML5 drag events) ควบคู่กับปุ่ม `↑ / ↓` เรียก `reorderSongs(layout.id, ids, prev)`
     - ปุ่มลัดในแต่ละรายการ / หัวแผง:
       - `แก้คิว (Legacy)` → เปิด `LegacyCueSheetDrawer` (แสดงสำหรับเพลงที่ `!is_timeline_persisted`; หากเป็น v1 แสดงป้าย `Studio v1`)
       - `เปิดใน Studio` → disabled พร้อม tooltip `"พร้อมใช้งานใน Phase 3"`
       - `ลบลงถังขยะ` → ยืนยันก่อนเรียก `deleteSong(layout.id, song.id, song.version)` (เตือนชัดว่าหากเพลงเคยเผยแพร่ ฉบับเผยแพร่จะถูกล้างและต้องเผยแพร่ใหม่หลังกู้คืน)
   - **คอลัมน์ขวา — ตั้งค่าหัวเพลง จังหวะ และเนื้อร้อง (`PATCH /layouts/{layout}/songs/{song}/meta`):**
     - ฟิลด์: `show_code`, `title`, `kind` (`grid_timeline` = ไทม์ไลน์สี/คิว, `choreography` = ท่าเต้น, `transition` = ช่วงเปลี่ยนเพลง), *(และ `subtitle`, `notes`, `default_beats` เมื่ออนุมัติ Decision 1 Option A)*
     - **จังหวะและเมโทรนอม:**
       - `bpm` (`40..240`), `meter` (`<select>` รองรับ `4/4`, `3/4`, `2/4`, `6/8` พร้อมข้อความอธิบายจาก `describeMeter(meter, bpm)` ของ `2B`; หากเพลงเดิมมี meter แปลกเช่น `5/4` แสดงเป็น option เพิ่มอัตโนมัติเพื่อไม่ทำค่าหาย)
       - `count_in_beats` (`0..64`, คำอธิบาย: "จังหวะนับเข้าก่อนบีต 0 — ไม่เลื่อนเวลาคลิปบนไทม์ไลน์")
       - ปุ่ม **`เคาะจังหวะ (Tap Tempo)`** ใช้ `TapTempoTracker` จาก `2B` (แสดงจำนวนครั้งที่เคาะและอัปเดต `bpm` เมื่อครบ ≥ 3 ครั้ง)
       - ปุ่ม **`ทดลองฟังเมโทรนอม`** ใช้ `LookaheadMetronome` จาก `2B` (เน้นบีต 1 และบีต 4 สำหรับ `6/8`, แสดงปุ่ม `"🔇 แตะเพื่อเปิดเสียงเคาะจังหวะ"` เมื่อ Autoplay ถูกบล็อก, หยุดอัตโนมัติใน `onBeforeUnmount` และเมื่อเปลี่ยนเพลง)
     - **บรรณาธิการเนื้อร้อง (`lyrics`):**
       - จัดการเป็นรายการแถว `{ id, origLine: number | null, text: string }` เพื่อให้สลับขึ้น/ลง, แทรก, ลบ, หรือพิมพ์แก้ได้พร้อมสร้าง `lyric_line_map` อัตโนมัติ (มีปุ่มสลับวางข้อความหลายบรรทัดเมื่อเพลงยังไม่มีบรรทัดอ้างอิง)
       - เมื่อกด `บันทึกข้อมูลเพลง`: ส่ง `PATCH /layouts/{layout}/songs/{song}/meta` พร้อม `version` และหาก `lyrics` เปลี่ยน ส่ง `lyric_line_map` (ถ้ามี `removedOrigLines` แสดงกล่องยืนยันให้ผู้ใช้เลือกว่าจะ remap ไปบรรทัดอื่น หรือยืนยันส่ง `clear_orphan_line_refs: true`; และหาก server คืน `422 ERR-STAND-LYRIC-LINE-IN-USE` แสดงข้อความ error ชัดเจนพร้อมทางเลือกยืนยัน)
     - **การเผยแพร่และภาพรวม:**
       - ปุ่ม `เผยแพร่เพลงนี้`: ส่ง `publishSong(layout.id, song.id, songVersion, v1Deps)` (ส่ง `equipment_version`, `zones_version`, `layout_updated_at` เมื่อ `is_timeline_persisted === true`), แสดง `warnings` (เช่น `BAR_ALIGNMENT_WARNING`) แบบ non-blocking หลังเผยแพร่สำเร็จ
       - Checkbox `overview_enabled` (เมื่อ `published === true`)
   - **ลิ้นชักถังขยะกู้คืนเพลง (`songs/trash`):**
     - โหลด `fetchTrashedSongs(layout.id)` เมื่อเปิดลิ้นชัก (แยก loading / error / empty ชัดเจน)
     - แสดง `show_code`, `title`, `deleted_at` และปุ่ม `กู้คืน` → `restoreSong(layout.id, item.id, item.version)` → แจ้งสถานะ "กู้คืนเป็นฉบับร่างแล้ว (ต้องกดเผยแพร่ใหม่เพื่อให้เด็กเห็น)" และ refresh ทั้ง trash list และ dashboard

#### 4. Required Tests
- `frontend/src/__tests__/songbookMeta.spec.ts`:
  - `SongbookView` ไม่มี `RehearsalSeatGrid` เรนเดอร์ในหน้าหลักเมื่อ `LegacyCueSheetDrawer` ปิดอยู่
  - แก้ `show_code`, `bpm`, `meter='6/8'`, `count_in_beats` และกดบันทึก → เรียก `patchSongMeta` ด้วย payload และ `version` ที่ถูกต้อง + แสดงคำอธิบาย `6/8`
  - สลับบรรทัดเนื้อร้อง → ส่ง `lyric_line_map` แบบ permutation (`{ 1: 2, 2: 1 }`)
  - ลบบรรทัดเนื้อร้องที่ถูกอ้างอิง → ได้รับ `422 ERR-STAND-LYRIC-LINE-IN-USE` → แสดงกล่องยืนยัน → กดยืนยันส่ง `clear_orphan_line_refs: true` สำเร็จ
  - เปิดลิ้นชักถังขยะ → แสดงรายการจาก `fetchTrashedSongs` → กดกู้คืนเรียก `restoreSong(layoutId, id, version)`
  - กด `+ สร้างเพลงใหม่` / `แก้คิว (Legacy)` → เปิด `LegacyCueSheetDrawer` และบันทึก/เผยแพร่ได้

#### 5. Verification Commands
```bash
cd frontend && npm run type-check && npm run lint && npm run test:unit -- songbookMeta
```

#### 6. Acceptance Criteria
- `SongbookView.vue` สะอาดตาม `UI-SPEC.md` §6 ไม่มีผังที่นั่ง/ฟอร์มใส่ท่าปะปนในหน้าหลัก
- `LegacyCueSheetDrawer.vue` สร้าง/แก้/เผยแพร่เพลง legacy ได้ครบทุกฟีเจอร์เดิม (ไม่ทำฟีเจอร์เก่าหาย)
- Tap Tempo, Metronome (`6/8` + count-in), Lyrics remapping (`422` handling), และ Trash/Restore ทำงานครบทุกเส้นทาง

#### 7. Rollback Considerations
- `LegacyCueSheetDrawer.vue` แยกเป็น component อิสระ; หากพบปัญหากับ `SongbookView` ใหม่สามารถ revert 2 ไฟล์นี้ได้โดยไม่กระทบ API หรือ compiler

---

### Subphase 2F — `AnalyticsView.vue`, `BadgesView.vue` & `SettingsView.vue` Management Upgrades (`✅ Complete`)

#### 1. Objective and Scope
ปิดงานหน้าจัดการที่เหลืออีก 3 แท็บให้ครบตาม `ROADMAP.md` Phase 2 และ `UI-SPEC.md` §8–§10:
1. `AnalyticsView.vue` — คลังอุปกรณ์ (`equipment.items` CRUD + OCC) + **Buffer %** คำนวณยอดสั่งซื้อ + ใบจัดของรายแถวพิมพ์ A4
2. `BadgesView.vue` — ประวัติการสลับที่นั่ง (`GET /layouts/{layout}/swap-history` + cursor pagination) + ป้ายประจำตัวพร้อม **QR (`/stand/e/{slug}` ปลอด Token/PII)** + RBAC read-only gating สำหรับ `staff`
3. `SettingsView.vue` — แก้ปุ่ม lifecycle ให้ตรง `LIFECYCLE_ALLOWED` 100% (ถอดปุ่ม `→ preparation` ที่คืน `422`, เพิ่ม `lockdown → showcase`) + แสดงรายงาน `deleted_song_exists` จาก `import-green`

#### 2. Affected Files
- `[MODIFY]` `frontend/src/views/stand/AnalyticsView.vue`
- `[MODIFY]` `frontend/src/views/stand/BadgesView.vue`
- `[MODIFY]` `frontend/src/views/stand/SettingsView.vue`
- `[NEW]` `frontend/src/__tests__/standManagementViews.spec.ts`

#### 3. Exact Changes
1. **`frontend/src/views/stand/AnalyticsView.vue`:**
   - **Section 1 — คลังชนิดอุปกรณ์ของผัง (`equipment.items`):**
     - ฟอร์มเพิ่ม/แก้ไขชนิดอุปกรณ์ (`หน้าเดียว` / `สองหน้า` / `เปิดปิด`, สีแต่ละหน้า) และลบชนิดอุปกรณ์ (บล็อกพร้อมข้อความไทยหากยังมีที่นั่งถืออยู่)
     - บันทึกผ่าน `saveEquipment(layout.id, dashboard.equipment_version ?? dashboard.version, nextKit)` + `refreshDashboard()`
     - ปิดฟอร์มเมื่อ `!ws.canEditRehearsal`
   - **Section 2 — สรุปยอดสั่งซื้ออุปกรณ์พร้อม Buffer %:**
     - ตัวปรับ **`เผื่อสำรอง (Buffer %)`** (range slider + number input `0..50%`, ค่าเริ่มต้น `10%`, เก็บใน component state และซ่อน slider ตอน `@media print` โดยแสดงตัวเลข `%` แทน)
     - แต่ละชนิดอุปกรณ์แสดง: `ใช้งานจริง (N ชิ้น)` + `เผื่อสำรอง (+M ชิ้น)` = **`ยอดสั่งซื้อรวม (Math.ceil(N * (1 + buffer / 100)) ชิ้น)`** (`tabular-nums`)
   - **Section 3 — รายการจัดของวางประจำที่นั่ง (แยกตามแถว, พิมพ์ A4):**
     - เพิ่มตัวกรองแถว (`ทุกแถว` หรือเลือกเฉพาะแถว) และยอดสรุปจำนวนชิ้นต่อแถว
     - แก้ bug `@media print` ใน `AnalyticsView.vue:244`: เปลี่ยน `:global(.st-mobile-header)` เป็น `:global(.st-mobile-top)` ให้ซ่อนแถบมือถือตอนพิมพ์จริง
2. **`frontend/src/views/stand/BadgesView.vue`:**
   - **RBAC Gating:** ซ่อน/ปิดฟอร์มผูกคน/สลับที่นั่ง/นำเข้า CSV และปุ่ม `ถอน` เมื่อ `!ws.canManageRoster` (สตาฟยังดูตารางรายชื่อ, ประวัติการสลับ และพิมพ์ป้าย/QR ได้ตาม `UI-SPEC.md` §9)
   - **Section ใหม่ — ประวัติการสลับที่นั่ง (`GET /layouts/{layout}/swap-history`):**
     - โหลดอัตโนมัติเมื่อเลือกผังและรีโหลดหลัง `swapSeats` สำเร็จ (แยก loading / error / empty ชัดเจน)
     - แสดงเวลา (`Asia/Bangkok` / locale `th-TH`), ผู้ทำรายการ (`actor_name`), เหตุผล (`reason || 'ไม่ระบุเหตุผล'`), และรายการย้าย (`fullname` → `label(layout, m.to_seat)`)
     - ปุ่ม `โหลดประวัติเพิ่มเติม` เมื่อ `next_cursor !== null`
   - **Section ใหม่ — ป้ายประจำตัว & QR สำหรับเด็ก (`/stand/e/{slug}`):**
     - ใช้ `QRCode.toDataURL(reviewUrl, { width: 180, margin: 1 })` จาก package `qrcode` ที่ติดตั้งอยู่แล้ว
     - **`reviewUrl` Security Invariant:** สร้างจาก `${window.location.origin}/stand/e/${ws.project.value.slug}` เท่านั้น — **ห้าม**แนบ query token, user_id, student_code หรือ PII ใดๆ ใน QR!
     - แสดงการ์ดป้ายตัวอย่าง (เลือกจากที่นั่งที่คลิกหรือทั้งแถวสำหรับพิมพ์ A4: ชื่อเล่น/ชื่อจริง, ป้ายที่นั่งขนาดใหญ่, ชื่อผัง, QR ลิงก์ทบทวน) + ปุ่ม `คัดลอกลิงก์` + ปุ่ม `พิมพ์ป้าย A4` (`window.print()`, ซ่อนควบคุมด้วย `.bv-no-print`)
3. **`frontend/src/views/stand/SettingsView.vue`:**
   - กำหนด `LIFECYCLE_TRANSITIONS` ตรงตาม `backend/core/stand/constants.py`:
     - `preparation` → `[{ next: 'rehearsal', label: 'เปิดช่วงทบทวน (ซ้อม)', variant: 'solid' }]`
     - `rehearsal` → `[{ next: 'lockdown', label: 'ปิดช่วงทบทวน (ล็อก)', variant: 'outline' }]`
     - `lockdown` → `[{ next: 'rehearsal', label: 'เปิดช่วงทบทวนอีกครั้ง (ซ้อม)', variant: 'outline' }, { next: 'showcase', label: 'เปิดโหมดหลังจบงาน (Showcase)', variant: 'solid' }]`
     - `showcase` → `[{ next: 'rehearsal', label: 'กลับสู่ช่วงซ้อม', variant: 'outline', headOnly: true }]`
   - **ห้าม**มีปุ่มเปลี่ยนกลับไป `preparation` ในสถานะใดๆ ทั้งสิ้น
   - แสดงชื่อสถานะเป็นภาษาไทยใน `statusMsg` (`เปลี่ยนสถานะเป็น "${LIFECYCLE_THAI[next]}" แล้ว`)
   - อัปเดต `runGreenImport` ให้แสดงคำเตือนชัดเจนหาก `r.deleted_song_exists?.length` ไม่ว่าง (เช่น รายชื่อเพลงที่อยู่ในถังขยะและชนกับชุดนำเข้า)

#### 4. Required Tests
- `frontend/src/__tests__/standManagementViews.spec.ts`:
  - `AnalyticsView`: สร้าง/ลบชนิดอุปกรณ์ผ่าน `saveEquipment`, บล็อกการลบอุปกรณ์ที่ยังมีที่นั่งถือ, คำนวณ `Buffer %` (`0%`, `10%`, `25%`) ด้วย `Math.ceil` ถูกต้อง
  - `BadgesView`: โหลด `fetchSwapHistory` + กดโหลดหน้าถัดไปด้วย `next_cursor`, ยืนยัน QR URL เป็น `/stand/e/{slug}` ปราศจาก token/PII, ยืนยัน role `staff` ไม่เห็นปุ่มแก้ไขรายชื่อ/สลับที่นั่ง
  - `SettingsView`: ทดสอบครบทั้ง 4 lifecycles (`preparation`, `rehearsal`, `lockdown`, `showcase`) — ยืนยันว่าปุ่ม `กลับไปเตรียมงาน` ไม่ปรากฏเลย, `lockdown` มีทั้ง `rehearsal` และ `showcase`, และ `showcase → rehearsal` แสดงเฉพาะ `head`/`admin`

#### 5. Verification Commands
```bash
cd frontend && npm run type-check && npm run lint && npm run test:unit -- standManagementViews
```

#### 6. Acceptance Criteria
- `AnalyticsView` จัดการชนิดอุปกรณ์ + Buffer % + พิมพ์รายการจัดของรายแถวได้ครบ
- `BadgesView` แสดงประวัติสลับจาก API จริง + QR ปลอด PII/Token + เคารพสิทธิ์ `STAND_ROSTER`
- `SettingsView` แสดงเฉพาะ transition ที่ถูกกฎหมายตาม `LIFECYCLE_ALLOWED` (ไม่มีปุ่มที่ยิงแล้วได้ `422`)

#### 7. Rollback Considerations
- เปลี่ยนเฉพาะ 3 view files และ 1 unit test file; ไม่มี schema/route breaking change

---

### Subphase 2G — E2E Continuity Gate, Full Verification & Doc-Sync (`✅ Complete`)

#### 1. Objective and Scope
อัปเดต Playwright E2E tests (`stand-review.spec.ts` และ `stand-real-backend.spec.ts`) ให้ครอบคลุม flow ของ Phase 2 (`LegacyCueSheetDrawer`, `SongbookView` meta/trash, `AnalyticsView` equipment catalog, `SettingsView` lifecycle, `BadgesView` swap history & QR) พร้อมรัน Verification Gates ครบทุกด่านและอัปเดตเอกสาร canonical ตาม `implementation/README.md` §3.3

#### 2. Affected Files
- `[MODIFY]` `frontend/e2e/stand-review.spec.ts`
- `[MODIFY]` `frontend/e2e/stand-real-backend.spec.ts`
- `[MODIFY]` Docs (Doc-Sync หลังผ่านเทสต์ 100%): `ROADMAP.md`, `README.md`, `TIMELINE-SPEC.md`, `UI-SPEC.md`, `ARCHITECTURE.md`, `implementation/phase-2-frontend-parity-management-ui.md`

#### 3. Exact Changes
1. **`frontend/e2e/stand-review.spec.ts`:**
   - อัปเดตเทสต์ `'สตาฟสร้างคิวฝั่งซ้ายของพี่และเผยแพร่จากหน้าใบเพลง'` ให้คลิก `+ สร้างเพลงใหม่ (Legacy)` เพื่อเปิด **`LegacyCueSheetDrawer.vue`** แล้วกรอก `ชื่อเพลง` → `เพิ่มคิว` → `สัญญาณเริ่ม` → `ฝั่งซ้ายของพี่` → `ใส่ท่าให้ที่เลือก` → `บันทึกและเผยแพร่` → ยืนยัน `เผยแพร่แล้ว` และ `moves` เป็น `['0,0']`
   - เพิ่ม mocked E2E scenario ครอบ flow ใหม่ของ Phase 2:
     - แก้ metadata เพลง (`show_code`, `6/8`, `count_in_beats`) ผ่าน `PATCH .../meta` และกู้คืนเพลงจากลิ้นชักถังขยะ (`songs/trash` + `restore`)
     - ตรวจปุ่ม lifecycle ใน `SettingsView` ว่าไม่มีปุ่ม `กลับไปเตรียมงาน` ในสถานะ `rehearsal`
   - **คงชุดทดสอบ Phase 1 Cache Security Prerequisite ทั้ง 8 เคสใน `stand-review.spec.ts` ไว้ครบถ้วนและเขียว 100%**
2. **`frontend/e2e/stand-real-backend.spec.ts`:**
   - อัปเดต step 2 (สร้างชนิดอุปกรณ์ `"เพลท"`) ให้ทำบนแท็บ 4 (`/stand/${project.id}/analytics` — `คลังอุปกรณ์ & จัดของ`) แล้วไปตรวจสอบบนแท็บ 1 (`/stand/${project.id}/stand`)
   - อัปเดต step 3 (สร้าง, แก้ไขหลังเผยแพร่, และเผยแพร่ซ้ำ) ให้เปิด **`LegacyCueSheetDrawer.vue`** จาก `/stand/${project.id}/songs` และทดสอบเพิ่มเติมว่า `PATCH .../meta` ทำงานกับ FastAPI `031` + PostgreSQL จริง
   - คง step 4 (2-student real-backend cache isolation & lockdown revocation) ให้ผ่าน 100% เหมือนเดิม
3. **Doc-Sync (`implementation/README.md` §3.3):**
   - อัปเดตสถานะ Phase 2 จาก `📋 Planned` เป็น `✅ Implemented & Verified` ใน `ROADMAP.md`, `README.md`, `TIMELINE-SPEC.md`, `UI-SPEC.md`, `ARCHITECTURE.md` และบันทึกผลการรันคำสั่งจริงในไฟล์แผนนี้

#### 4. Verification Commands (Mandatory Phase 2 Exit Gate)
```bash
# 1. Frontend 4 Mandatory Gates + Stand E2E (ROADMAP.md Phase 2 Gate)
cd frontend && npm run type-check && npm run lint && npm run test:unit && npm run build && npm run test:e2e -- stand-review.spec.ts

# 2. Full Mocked Playwright Regression (ยืนยันไม่กระทบฝั่ง Pixel)
cd frontend && npm run test:e2e

# 3. Backend Compiler & Boundary Parity Check (และ test_stand_rehearsal หากอนุมัติ Decision 1 Option A)
docker compose -f docker-compose.test.yml up -d test_db test_redis
docker compose -f docker-compose.test.yml run --rm test_runner pytest \
  tests/test_stand_timeline_compiler.py tests/test_stand_boundary.py tests/test_stand_rehearsal.py

# 4. Real-Backend Browser Gate (ตามขั้นตอน phase-01-backend.md §7.1)
#    รัน uvicorn 031 + disposable test DB แล้ว:
#    cd frontend && STAND_REAL_BACKEND_URL=http://localhost:8000 npx playwright test e2e/stand-real-backend.spec.ts
```

#### 5. Acceptance Criteria
- [x] **Dual-Runtime Compiler Parity:** `standTimelineCompiler.spec.ts` (TS, `30/30`) และ `test_stand_timeline_compiler.py` (Python, `26/26`) ผ่าน 18/18 เคสจาก `stand_timeline_golden.json` ตรงกัน 100%
- [x] **ESLint Boundary (`2A`):** `eslint.config.ts` ใช้ normalized-path inline rule `stand/no-pixel-imports` ครอบ `views|components|layouts|services|lib|composables/stand/**/*.{vue,ts,mts,tsx}` + `router/stand.{ts,mts,tsx}`, บล็อก alias/relative (รวม `./../` และ alias traversal), re-export, TS type import, และ dynamic `import()` (ทั้ง quoted literal, constant template literal และ constant concatenation) ข้ามไป Pixel หรือ `SeatMapEditor.vue` พร้อม negative/positive + harness guard tests (`standBoundaryLint.spec.ts` 25/25) ผ่าน 100%
- [x] **Management UI & Continuity Bridge:** ทั้ง 5 แท็บ (`StandView`, `SongbookView`, `AnalyticsView`, `BadgesView`, `SettingsView`) + `StandShell` + `LegacyCueSheetDrawer.vue` ผ่าน unit tests (`29` ไฟล์ / `349` tests) + 4 Frontend Gates (`type-check`, `lint`, `test:unit`, `build`) + `stand-review.spec.ts` (`11/11`) + full mocked E2E (`41 passed, 1 skipped`)
- [x] **Real-Backend Gate:** `stand-real-backend.spec.ts` ผ่าน 100% (`1/1`) บน FastAPI `031` + PostgreSQL จริง
- [x] **Zero Pixel Regression & Zero Bloat:** `git diff --stat` มีเฉพาะไฟล์ในขอบเขต Phase 2 (รวม Decision 1 Option A additive `SongReadOut` ที่อนุมัติ) ไม่มีไฟล์ Pixel หรือไฟล์ชั่วคราวหลุดเข้ามา

---

## 7. Continuity & Rollback Strategy

1. **Legacy Continuity Bridge (`LegacyCueSheetDrawer.vue`):**
   - ใน Phase 2 ผู้ใช้ยังคงสร้าง แก้ไข และเผยแพร่เพลง legacy ได้ครบ 100% ผ่าน `LegacyCueSheetDrawer.vue` ที่เปิดจาก `SongbookView`
   - ห้ามถอด `LegacyCueSheetDrawer.vue` ใน Phase 2 — ตาม `ROADMAP.md` Phase 3 จะคง drawer นี้ไว้เป็น permanent fallback สำหรับเพลงที่ยังไม่แปลงหรือเกินเพดาน NLE เสมอ
2. **Backend & Data Compatibility:**
   - Phase 2 **ไม่มี DB migration** และไม่เปลี่ยนพฤติกรรม write path ของ Phase 1 (`STAND_STUDIO_V1_WRITES_ENABLED` / `031` writer contract คงเดิมทุกประการ)
   - หากอนุมัติ Decision 1 Option A การเพิ่ม `kind`/`subtitle`/`notes`/`default_beats` ใน `SongReadOut` เป็น additive 100% — frontend เก่าหรือ `030` client ที่ไม่รู้จักฟิลด์ใหม่จะข้ามไปโดยไม่ error
3. **Rollback Safety:**
   - Rollback Phase 2 ทำได้ด้วยการ deploy frontend bundle ของ commit Phase 1 (`54d8c23`) กลับได้ทันทีโดยไม่กระทบข้อมูลใน PostgreSQL หรือแคช `stand:review:v2:*` ของนักเรียน (`SeatReview.vue` และ `reviewCache.ts` ไม่ถูกแก้ไขใน Phase 2)
4. **Stop Conditions ระหว่างลงมือทำ:**
   - หากพบเคสใดใน `stand_timeline_golden.json` ที่ Python vs TS ต่างกันเพราะกฎใน `timeline_compiler.py` ขัดกับ `TIMELINE-SPEC.md` → **หยุดและแจ้งผู้ดูแล** (ห้ามแก้เฉพาะฝั่ง TS ให้เบี้ยวจาก Python หรือแก้ golden fixture โดยไม่ตรวจสอบ canonical spec)
   - หากพบว่า `SongbookView` หรือ `StandView` ต้องการ endpoint ใหม่ที่ไม่มีใน Phase 1 (`API-SPEC.md` §4.14) → **หยุดและขออนุมัติ** ก่อนเพิ่ม endpoint

---

## 8. Execution Progress Log

### Subphase 2A — Verified (`✅ Complete` — Review Remediation Applied)
- **Files changed:** `frontend/eslint.config.ts`, `frontend/src/__tests__/standBoundaryLint.spec.ts`, `docs/5-cheer-stand/ARCHITECTURE.md` (§7.2)
- **Baseline check:** `cd frontend && npm run type-check && npm run lint && npm run test:unit && npm run build` → passed (23 files / 247 tests).
- **Review remediation applied:**
  - Replaced raw-string regexes (`no-restricted-imports` / `no-restricted-syntax`) with normalized-path inline ESLint rule `stand/no-pixel-imports` resolving `@/`, `/src/`, and relative paths against `context.filename` (closing `./../` and alias-traversal bypasses) and evaluating static AST string expressions (`Literal`, constant `TemplateLiteral`, constant `+` `BinaryExpression`) across `ImportDeclaration`, `ExportNamedDeclaration`, `ExportAllDeclaration`, `ImportExpression`, `TSImportType`, and `TSExternalModuleReference`.
  - Aligned `stand/import-boundary` globs with `app/files-to-lint` (`{vue,ts,mts,tsx}`).
  - Hardened `standBoundaryLint.spec.ts` to fail on any fatal parser error or `ruleId === null` diagnostic, verify active rule configuration via `calculateConfigForFile`, and assert exact per-import diagnostic counts and messages across 25 tests (18 negative, 6 positive, 1 unlintable-fixture guard).
- **Subphase 2A final verification:**
  - `cd frontend && npx eslint . --no-cache` → 0 errors (1 pre-existing `playwright/no-skipped-test` warning in `e2e/stand-real-backend.spec.ts`).
  - `cd frontend && npm run type-check && npm run lint && npm run test:unit && npm run build` → `vue-tsc` 0 errors, `oxlint` 0/0 (195 files), `eslint` 0 errors, `lint:colors` & `lint:palette` passed, Vitest **24 files / 272 tests passed** (25/25 in `standBoundaryLint.spec.ts`), `vite build` passed in 6.16s.
  - `git diff --check` → passed (0 whitespace/conflict issues).
- **Note:** During parallel Vitest execution, cold `jiti` flat-config load exceeded 5s on the first test case; resolved cleanly by running `standBoundaryLint.spec.ts` in `// @vitest-environment node` with a one-time `beforeAll` config warm-up (`30_000ms` hook timeout).

### Subphases 2B–2G — Verified (`✅ Complete`)
- **Subphase 2B (`timelineCompiler.ts`, `metronome.ts`, `standTimelineCompiler.spec.ts`, `standMetronome.spec.ts`):**
  - TypeScript Preview Compiler ผ่านครบ **18/18 shared golden fixtures** จาก `backend/tests/fixtures/stand_timeline_golden.json` แบบ field-by-field + cue-to-frame replay + 8 unit tests (`standTimelineCompiler.spec.ts` `27/27`).
  - Web Audio Lookahead Metronome + `TapTempoTracker` (`6/8` accent, `count_in_beats`, outlier filter, Autoplay suspended unlock) ผ่าน `standMetronome.spec.ts` (`8/8`).
- **Subphase 2C (Decision 1 Option A Approved):**
  - Backend additive fields (`kind`, `subtitle`, `notes`, `default_beats`) บน `SongReadOut` + `rehearsal_service.py::get_song` + regression test `test_song_read_out_roundtrips_additive_metadata_fields`.
  - Frontend typed Phase 1 contracts & `buildLyricLineMap` ใน `services/stand/rehearsal.ts`, Role × Lifecycle permission matrix + `refreshLayouts`/`replaceLayout`/`sharedStandProject` ใน `useRehearsalWorkspace.ts`, และ 5 แท็บใหม่ + live `LifecycleBadge` sync ใน `StandShell.vue` (`rehearsal.spec.ts` `22/22`).
- **Subphase 2D (`RehearsalSeatGrid.vue`, `StandView.vue`, `standViewModes.spec.ts`):**
  - เพิ่ม `allowBlockedSelect` และ `focusSeat` ใน `RehearsalSeatGrid.vue`; ยกระดับ `StandView.vue` เป็น 4 การ์ดความพร้อม + 3 โหมดผัง (`preview` พร้อมเมโทรนอมและค้นหาที่นั่ง, `equipment` พร้อม OCC `equipment_version`, `zones` จัดการโซน & `blocked_seats`) (`standViewModes.spec.ts` `3/3`).
- **Subphase 2E (`LegacyCueSheetDrawer.vue`, `SongbookView.vue`, `songbookMeta.spec.ts`):**
  - แยกตัวแก้คิวเดิมไว้ใน `LegacyCueSheetDrawer.vue` (Continuity Bridge พร้อม v1/blocker guards); ปรับ `SongbookView.vue` ให้สะอาด (setlist drag+↑/↓, `PATCH .../meta`, `6/8` + `count_in_beats`, Tap Tempo, เมโทรนอม Web Audio, `lyric_line_map` + `422 ERR-STAND-LYRIC-LINE-IN-USE` confirmation, และ Trash drawer `songs/trash` + `restore`) (`songbookMeta.spec.ts` `6/6`).
- **Subphase 2F (`AnalyticsView.vue`, `BadgesView.vue`, `SettingsView.vue`, `standManagementViews.spec.ts`):**
  - `AnalyticsView.vue`: คลังชนิดอุปกรณ์ CRUD + `Buffer %` (`Math.ceil`) + กรอง/พิมพ์รายแถว + แก้ `.st-mobile-top` print rule.
  - `BadgesView.vue`: `swap-history` + cursor pagination + QR `/stand/e/{slug}` ปลอด PII/Token + `STAND_ROSTER` gating.
  - `SettingsView.vue`: ปุ่ม lifecycle ตรง `LIFECYCLE_ALLOWED` 100% (ไม่มี `→ preparation`, มี `lockdown → showcase`) + รายงาน `deleted_song_exists` จาก Green import (`standManagementViews.spec.ts` `7/7`).
- **Subphase 2G (Final End-to-End Verification & Doc-Sync):**
  - `cd frontend && npx eslint . --no-cache` → `0` errors (`1` pre-existing `playwright/no-skipped-test` warning in `e2e/stand-real-backend.spec.ts:12`).
  - `cd frontend && npm run type-check && npm run lint && npm run test:unit && npm run build` → `vue-tsc` `0` errors, `oxlint` `0/0` (`203` files), `eslint` `0` errors, `lint:colors` (`186` files) & `lint:palette` (`185` files) passed, Vitest **`29` test files / `340` tests passed**, `vite build` passed (`5.28s`).
  - `cd frontend && npm run test:e2e -- stand-review.spec.ts` → **`11 passed`** (`20.9s`).
  - `cd frontend && npm run test:e2e` → **`41 passed, 1 skipped`** (conditional real-backend skip; zero Pixel regressions).
  - Real-Backend Browser Gate (`STAND_REAL_BACKEND_URL=http://localhost:8000 npx playwright test e2e/stand-real-backend.spec.ts` on live FastAPI `031` + PostgreSQL + Redis) → **`1 passed`** (`10.1s`).
  - Backend Pytest (`docker compose -f docker-compose.test.yml run --rm test_runner pytest tests/test_stand_timeline_compiler.py tests/test_stand_boundary.py tests/test_stand_rehearsal.py`) → **`102 passed, 1 skipped`** (optional local `STAND_GREEN_TEST_DATA` pilot skipped).
  - Remaining Phase 3+ dependencies & limitations: `StandStudioView` (`/stand/:projectId/studio/:songId`, `.stand-studio-dark`, Phase 3) และ `LiveConductorView` (`/stand/:projectId/live`, Phase 5) แสดงเป็นปุ่ม disabled indicator ตาม Decision 2; `SeatMapEditor.vue` ยังคงเป็น Pixel-only legacy exception (`CLAUDE.md` Rule 7); Findings `#17`–`#18` ยังคง deferred หลัง redesign.

## 9. Independent Code Review Resolution

| Severity | Finding | Resolution submitted for targeted re-review |
|---|---|---|
| High | Project switch could reuse another project’s layouts and dashboard | The workspace binds project, layout, dashboard and pending actions to the same project. The shell ignores superseded project reads. |
| High | Out-of-order song reads could submit another song’s metadata at the same version | Songbook accepts detail only from the latest selection request and binds save and publish to that loaded song. |
| Medium | Compiler parity diverged on equipment lookup and lyric length | TypeScript checks own equipment and state keys, and counts Unicode code points for the lyric limit. |
| Medium | Audio start could resume after cancellation and fallback could tick at the scheduler interval | Stop and dispose invalidate pending starts. The no-audio scheduler uses a monotonic clock to keep tempo. |
| Medium | Deleted lyric references could only be cleared | The lyric confirmation offers a surviving destination for each removed line and explicit clearing for unmapped references. The backend keeps enforcing unique reference destinations. |
| Medium | Publishing discarded warning details on refresh | Songbook carries the response warnings through the refresh of the published song. |
| Low | Legacy drawer keyboard focus | Deferred. Focus entry, containment and restoration remain outside this remediation. |

- Regression verification: 10 targeted cases failed on the pre-fix snapshot and passed with the fixes. The song detail fixtures follow the existing `SongReadOut` response, which has no `id` field.
- Frontend gates: type-check, lint, 29 Vitest files with 349 tests, and production build passed. ESLint reported the existing warning for the conditional Playwright skip.
- Browser gates: 41 mocked tests passed and the real-backend case was skipped in that run. The separate FastAPI `031` browser gate passed against disposable PostgreSQL and test Redis. A temporary extension of that scenario also passed with a same-tab project switch and an assertion on the second project’s selected layout.
- Backend Phase 2 compiler, boundary and rehearsal suite: 102 passed and one optional Green pilot skipped against disposable PostgreSQL with Redis disabled for that run.

## 10. Final Phase 2 Completion Summary, Limitations & Phase 3 Dependencies

- **Final Verified State (Post-§9 Remediation):**
  - `npx eslint . --no-cache` (`0` errors; `1` pre-existing conditional Playwright skip warning in `e2e/stand-real-backend.spec.ts:12`), `vue-tsc --build` (`0` errors), `npm run lint` (`oxlint`, `eslint`, `lint:colors`, `lint:palette` passed), Vitest **`29` files / `349` tests passed** (`standBoundaryLint` `25`, `standTimelineCompiler` `30` incl. `18/18` golden fixtures, `standMetronome` `10`, `rehearsal` `22`, `standViewModes` `3`, `songbookMeta` `10`, `standManagementViews` `7`, `standReviewCache` `7`, plus `235` Pixel/shared unit tests), production `vite build` passed.
  - Browser & Backend gates: `stand-review.spec.ts` (`11/11`), full mocked Playwright E2E (`41 passed, 1 skipped`), Real-Backend Browser Gate (`stand-real-backend.spec.ts` `1 passed` on FastAPI `031` + PostgreSQL), Backend Stand Pytest (`102 passed, 1 skipped` — optional local `STAND_GREEN_TEST_DATA` pilot skipped).
- **Remaining Limitations & Deferred Items:**
  1. `LegacyCueSheetDrawer.vue` keyboard focus entry, containment/trap, and close focus restoration remain deferred (`§9` Low).
  2. Unbuilt Phase 3 (`/stand/:projectId/studio/:songId`) and Phase 5 (`/stand/:projectId/live`) entries remain disabled indicators (Decision 2).
  3. `stand/no-pixel-imports` checks statically resolvable import targets only; `frontend/src/components/stand/SeatMapEditor.vue` remains a documented Pixel-only legacy exception (`CLAUDE.md` Rule 7).
  4. Post-redesign Findings `#17` (legacy cutover docs/harness cleanup) and `#18` (ARQ worker exports) remain deferred per `architecture-review-resolution.md`.
- **Phase 3 (Studio MVP) Dependencies Ready:** Dual-runtime Python↔TS compiler (`18/18` golden parity), `metronome.ts`, `LegacyCueSheetDrawer.vue` permanent fallback, `RehearsalSeatGrid.vue`, and additive `SongReadOut` contracts are verified and ready for Phase 3 planning.

