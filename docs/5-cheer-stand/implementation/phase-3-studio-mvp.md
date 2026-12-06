# Phase 3 Implementation Plan — Stand Studio MVP & Legacy Continuity

> **สถานะ:** ✅ Complete & Verified (`Subphases 3A–3G` + [§9 Independent Review Resolution](#9-independent-review-resolution))
> **ฐานโค้ดอ้างอิง:** Branch `main` @ `91986c5` (Merge PR #37 `feat/stand-phase2-parity-management-ui` — Phase 2 Complete & Verified)
> **ขอบเขต:** ส่งมอบ **Phase 3** ตาม [ROADMAP.md](../ROADMAP.md) — เพิ่มโทนมืดระดับสตูดิโอ `.stand-studio-dark` ใต้ `.stand-root`, พัฒนาหน้าเต็มจอ `StandStudioView` (`/stand/:projectId/studio/:songId`) พร้อม 4 พาเนล (`StudioAssetBin`, Program Monitor + `RehearsalSeatGrid` เสริม `v-memo`/`onionColors`, `StudioInspector`, `StudioTimeline` สำหรับ `main_clips` + `lyric_blocks` และ `Quick Step Table`), Undo/Redo 50 ขั้นรวมจังหวะลาก, Local Crash-Recovery Draft (`{baseSongVersion, baseEquipmentVersion, baseZonesVersion}`), Dirty Guards, Oversized Legacy Banner, เชื่อมต่อ `SongbookView` และผ่าน Real-Backend Legacy Continuity Gates (Convertible + Non-Convertible/Oversized)
> **กฎ Anti-Bloat:** อ้างอิงสัญญาจากเอกสาร canonical (`TIMELINE-SPEC.md`, `API-SPEC.md`, `UI-SPEC.md`, `ARCHITECTURE.md`, `DECISIONS.md`) โดยไม่คัดลอกนิยามซ้ำ · **0 Backend code changes · 0 DB migrations**

---

## 1. Goal & Entry Criteria

### 1.1 เป้าหมายของ Phase 3
1. เปิดใช้งาน **Hybrid Theme โทนมืดเฉพาะสตูดิโอ (`.stand-root .stand-studio-dark`)** ตาม `ADR-015` และ `UI-SPEC.md` §2.1 โดยไม่รั่วออกสู่หน้าจัดการ/ใบพิมพ์โทนสว่าง (`.stand-root`)
2. ยกระดับ `RehearsalSeatGrid.vue` ด้วย **`v-memo`**, **`onionColors`** (เงาเฟรมก่อนหน้า `opacity: 0.18`), **`showZoneOverlay`** และคอนทราสต์รองรับ `.stand-studio-dark` โดยรักษา backward-compatibility กับทุกผู้เรียกเดิม (`StandView`, `BadgesView`, `GalleryView`, `LegacyCueSheetDrawer`)
3. สร้าง **Stand Studio MVP** เต็มจอ (`/stand/:projectId/studio/:songId`) บนสถาปัตยกรรม State 3 ชั้น (`documentState` → `compiledTimeline` → `previewState`/`editorState`) ที่รองรับการตัดต่อ `main_clips` และ `lyric_blocks` ตามกฎ `TIMELINE-SPEC.md` §4–§6:
   - พาเนลซ้าย/ขวาพับได้ (`[` / `]`) และปรับความสูงไทม์ไลน์ได้ (รองรับ `>= 1280×720` และ slide-over drawer `< 1024px`)
   - Playhead `translate3d` 60fps + เมโทรนอม Web Audio (`LookaheadMetronome` พร้อมปุ่มปลดล็อก Autoplay)
   - ลากเลื่อน/ยืดหด/หั่น `✂` ไม่สั่งท่าซ้ำ, `Duplicate` แบบ snapshot `base_held`, `Merge` แบบ strict guard ตาม `ADR-019` Finding `#5`, และโหมดผู้เริ่มต้น **`Quick Step Table`** ที่แก้ `main_clips` ชุดเดียวกันโดยตรง
   - **Undo/Redo 50 ขั้น** รวมจังหวะลากเมาส์เป็น 1 step ตอน `pointerup` และกด `Esc` ระหว่างลากเพื่อยกเลิกทันที
   - **Local Crash-Recovery Draft** (`stand:studio:draft:v1:u{userId}:s{songId}`, debounce `1.5s`) พร้อม `{baseSongVersion, baseEquipmentVersion, baseZonesVersion}` และแจ้งเตือนเมื่อ `equipment_version`/`zones_version` เปลี่ยน (ปิด Phase 3 obligation ของ Finding `#8`) + Dirty Guards (`onBeforeRouteLeave` + `beforeunload`)
   - **Oversized / Non-Convertible Legacy Banner** พร้อมลิงก์ตรงกลับไปแก้/เผยแพร่ใน `LegacyCueSheetDrawer.vue` บน `SongbookView`
4. เปิดใช้ Studio เป็น editor หลักจาก `SongbookView` พร้อมผ่าน **Real-Backend Legacy Gates** ครบทั้ง 2 เส้นทาง (เพลงที่แปลงได้ hydrate → save v1 → `SeatReview` ยังเห็น release เดิม → publish → เห็นคิวใหม่; และเพลงเกินเพดาน/แปลงไม่ปลอดภัยยังเปิด `LegacyCueSheetDrawer.vue` แก้และ publish ได้ครบถ้วน) โดยคง legacy entry ไว้ถาวรสำหรับเพลงที่ยังไม่แปลง (ปิด Phase 3 obligations ของ Findings `#6` & `#16`)

### 1.2 Entry Criteria (ยืนยันผ่านแล้วจาก Phase 1–2)
- [x] **Phase 1 & Phase 2 Complete & Verified** บน `main` @ `91986c5` (Dual-Runtime Compiler Parity `18/18` golden fixtures, normalized ESLint `stand/no-pixel-imports` ครอบ `views|components|layouts|services|lib|composables/stand/**` + `router/stand.ts`, Frontend 4 Gates `29` files / `349` tests, `stand-review.spec.ts` `11/11`, `stand-real-backend.spec.ts` `1/1`, Backend pytest `102 passed, 1 skipped`)
- [x] **Backend Phase 1 NLE APIs พร้อมใช้งาน 100%:** `GET /layouts/{layout}/songs/{song}` (`SongReadOut` พร้อม pure hydration + `timeline_upgrade_blocker` + `equipment_version`/`zones_version`/`layout_updated_at`), `PUT /layouts/{layout}/songs/{song}` (`SongEdit` รับ `timeline`, บังคับ `2 MiB` และ `STAND_STUDIO_V1_WRITES_ENABLED`), และ `POST /layouts/{layout}/songs/{song}/publish` (รับ 4 reviewed dependency revisions สำหรับ v1)
- [x] **ก่อนเริ่มเขียนโค้ด Subphase `3A`:** รัน `cd frontend && npm run type-check && npm run lint && npm run test:unit && npm run build` ยืนยัน baseline เขียว 100%

---

## 2. Codebase Verification (`CLAUDE.md` Rule 4 Check)

ผลการตรวจโค้ดและเทสต์จริงบน `main` @ `91986c5`:

| ส่วนระบบ | ไฟล์จริงใน repo | ข้อเท็จจริงที่ยืนยันแล้วซึ่งกำหนดดีไซน์ Phase 3 |
|---|---|---|
| Theme & Lint Guards | `frontend/src/styles/stand.css` (620 บรรทัด), `frontend/scripts/check-brand-colors.mjs`, `frontend/scripts/check-status-palette.mjs`, `frontend/eslint.config.ts:214-232` | `stand.css` ยังมีเฉพาะ `.stand-root` โทนสว่าง ยังไม่มี `.stand-studio-dark`. `eslint.config.ts` ครอบโฟลเดอร์ใหม่ทั้งหมดของ Phase 3 (`components/stand/studio/**`, `composables/stand/**`, `lib/stand/**`, `views/stand/**`) โดยอัตโนมัติ. `lint:colors` ห้าม `[#b91c1c]`/`[#991b1b]` และ `lint:palette` ห้าม `emerald/green/teal/lime-\d+` (ไม่กระทบ CSS hex token ใน `.stand-studio-dark`) |
| Fullscreen Route & Auth Guard | `frontend/src/router/stand.ts` (70 บรรทัด), `frontend/src/router/index.ts:293-296`, `frontend/src/lib/routeMemory.ts:12-17` | `StandShell.vue` ห่อเฉพาะ child routes ใต้ `/stand`; `stand-review` (`/stand/e/:slug`) เป็น top-level sibling. ดังนั้น `stand-studio` (`/stand/:projectId/studio/:songId`) ต้องเป็น top-level sibling route พร้อม `meta: { requiresAuth: true, stand: true }` (กัน `student` ออกโดยอัตโนมัติที่ `router/index.ts:294` และ `routeMemory.ts` จำ path `/stand/...` ให้แล้ว). เพราะ URL ไม่มี `:layoutId` จึงต้องรองรับ `?layout=<id>` จาก `SongbookView` และมี fallback สแกน `listLayouts(projectId)` + `fetchDashboard` เมื่อ deep-link/F5 |
| `RehearsalSeatGrid.vue` Contrast & Memo Gap | `frontend/src/components/stand/RehearsalSeatGrid.vue:258-288,313-326,400-428` | ยังไม่มี `v-memo`, `onionColors`, `showZoneOverlay`. พบกับดักคอนทราสต์ในโหมดมืด: `.rsg-pill` ฮาร์ดโค้ด `#fee2e2`/`#991b1b`, `.rsg-pill--student` ฮาร์ดโค้ด `#dbeafe`/`#1e40af`, และ `.rsg-seat-badge` ใช้ `background: rgba(255,255,255,0.85); color: var(--st-text-2)` ซึ่งใน `.stand-studio-dark` (`--st-text-2: #a1a1aa`) จะอ่านไม่ออกบนพื้นขาว — ต้อง override ภายใต้ `.stand-studio-dark` ใน Subphase `3A` |
| Crash-Recovery Prefix Already Wired to Auth | `frontend/src/services/stand/reviewCache.ts:10,44-49`, `frontend/src/stores/auth.ts:110` | `STUDIO_DRAFT_PREFIX = 'stand:studio:draft:'` ถูกนิยามและถูก `purgeAllStandClientCaches()` ล้างทันทีเมื่อ `logout()` หรือสลับบัญชีผู้ใช้ (`syncActiveStandUser`) เรียบร้อยแล้วตั้งแต่ Phase 1 — Phase 3 ใช้ prefix เดิม (`stand:studio:draft:v1:u{userId}:s{songId}`) จึงได้ account isolation ฟรีโดยไม่ต้องแก้ `stores/auth.ts` |
| Compiler & Metronome Modules | `frontend/src/lib/stand/timelineCompiler.ts` (1,895 บรรทัด), `frontend/src/lib/stand/metronome.ts` (351 บรรทัด) | Export ครบพร้อมใช้: `compileTimeline`, `hydrateLegacySheetToTimeline`, `beatToMs`, `beatsPerBar`, `projectCompiledToSheet`, `validateTimelineLimits`, `validateTimelineReferences`, `TimelineCompilerError`, `MAX_MAIN_CLIPS=256`, `MAX_TOTAL_BEATS=4096`, `MAX_LYRIC_BLOCKS=256`, `LookaheadMetronome`, `describeMeter` |
| Backend NLE Wire Contract & Publish Revisions | `backend/models/stand/rehearsal_schemas.py:78-83,210-239`, `backend/services/stand/rehearsal_service.py:450-535,609-769,1095-1206`, `backend/routers/stand/rehearsal_router.py:131-160` | **(ข้อค้นพบสำคัญ 3 ข้อ):** (1) `SongSaveOut` ไม่คืน `equipment_version`/`zones_version`/`layout_updated_at` — Studio ต้องจำ 3 ค่านี้จาก `SongReadOut` ที่ตรวจทานล่าสุด (และดึง `fetchSong` หลังสร้างเพลงใหม่ `songId=0` เพื่อรับค่าตั้งต้น) เพื่อให้ `publishSong` ส่งครบ 4 ค่าและจับ dependency drift ด้วย `409` ได้จริงตาม ADR-019; (2) เมื่อ `timeline != null` ฝั่ง backend สร้าง `projected_sheet` ใหม่จาก compiler และไม่ใช้ `edit.sheet.cues` ดังนั้น Studio ส่ง `sheet: { title, bpm, meter, lyrics, cues: [] }` เพื่อประหยัดขนาดภายใต้เพดาน `2 MiB` และหลีกเลี่ยง Pydantic `Cue.beats <= 128` ระหว่างร่างที่มี overlap; (3) `STAND_STUDIO_V1_WRITES_ENABLED` มีค่าเริ่มต้น `False` (`backend/core/config.py:63`) — ต้องเปิด `STAND_STUDIO_V1_WRITES_ENABLED=true` ตอนรัน real-backend E2E gate และแสดงข้อความ `503` อย่างสุภาพใน Studio หาก flag ถูกปิดระหว่าง deploy |
| `SongbookView.vue` & Existing Tests | `frontend/src/views/stand/SongbookView.vue:520-526,619-634`, `frontend/src/__tests__/songbookMeta.spec.ts:447-460`, `frontend/e2e/stand-review.spec.ts:62-131`, `frontend/e2e/stand-real-backend.spec.ts:64-97` | `SongbookView.vue` มีปุ่ม `เปิดใน Studio` แบบ disabled รอเปิดใช้งาน และปุ่ม `แก้คิว (Legacy)` มีเงื่อนไข `v-if="!s.is_timeline_persisted"` อยู่แล้ว. เทสต์เดิมอ้างปุ่ม `+ สร้างเพลงใหม่ (Legacy)` และ `แก้คิว (Legacy)` — การคงปุ่ม legacy ทั้งสองควบคู่กับ `+ สร้างเพลงใหม่ (Studio)` และ `เปิดใน Studio` ช่วยให้ legacy continuity ครบ 100% และไม่ทำลายเทสต์เดิม |

---

## 3. Canonical Spec References

| เอกสาร | หัวข้อที่เป็นแหล่งอ้างอิงหลักสำหรับ Phase 3 |
|---|---|
| [ROADMAP.md](../ROADMAP.md) | Phase 3 Scope, Real-Backend Legacy Gates, Verification Commands, §3 Test Strategy |
| [TIMELINE-SPEC.md](../TIMELINE-SPEC.md) | §1.1–§1.3 (Integer Beat, `beat_to_ms`, `count_in_beats`), §3 (`TimelineSourceDoc v1`, `BaseStateClip`, `LyricTimelineBlock`), §4.1–§4.2 (Two-Register Reducer, `Split`, `Duplicate`, `Merge`, `Trim`), §5.1–§5.7 (Compiler & `CompiledIssue`), §6 (#1–#4 Hydration, Conversion Boundary, Legacy Editing), §7.1–§7.2 (Limits & Pre-Materialization Budget) |
| [UI-SPEC.md](../UI-SPEC.md) | §2.1–§2.3 (`.stand-root .stand-studio-dark` tokens, typography, scrollbar), §3.2–§3.3 (Fullscreen route `/stand/:projectId/studio/:songId`), §6 (`SongbookView` Studio entry + Legacy Drawer fallback), §11 (`StandStudioView` 4-panel layout, `Quick Step Table`, 3-layer state, 60fps `translate3d`, Undo/Redo 50 steps, Crash-Recovery Draft, Dirty Guards, Oversized Banner, Publish review) |
| [API-SPEC.md](../API-SPEC.md) | §1 (2 MiB NLE body ceiling), §2.2 (Role × Lifecycle Write Matrix), §3 (`ERR-STAND-VERSION-CONFLICT`, `ERR-STAND-TIMELINE-UPGRADED`, `ERR-STAND-TIMELINE-LIMIT-EXCEEDED`, `ERR-STAND-LIVE-SONG-ACTIVE`, `ERR-STAND-V1-WRITES-DISABLED`), §4.14 (`GET/PUT /layouts/{layout}/songs/{song}`, `POST .../publish`) |
| [ARCHITECTURE.md](../ARCHITECTURE.md) | §2.2 (Frontend Directory Layout: `useStudioEditor.ts`, `StandStudioView.vue`, `components/stand/studio/*`), §6 (3-Layer Studio Model, Hybrid Theme, User-scoped `stand:studio:draft:*` purge), §7.2 (Frontend Boundary `stand/no-pixel-imports`) |
| [DECISIONS.md](../DECISIONS.md) | `ADR-015` (Hybrid Theme `.stand-studio-dark`), `ADR-016` (`TimelineSourceDoc v1`, `RehearsalSeatGrid` + `v-memo`), `ADR-017` (Single-Release Live Lock, User-scoped draft keys), `ADR-018` (#1–#3, #5–#6), `ADR-019` |
| [architecture-review-resolution.md](architecture-review-resolution.md) | Findings `#5` (Editor Merge/Split verification), `#6` (Real-backend round-trip + reachable fallback), `#8` (Recovery drift UI test + reviewed dependency publish), `#16` (Converted & non-convertible real-backend gates) |

---

## 4. Scope Boundaries (In-Scope vs Deferred to Phase 4–5)

| รายการ | Phase 3 (แผนนี้) | อยู่นอก Phase 3 (ห้ามทำในรอบนี้) |
|---|---|---|
| Tracks ใน Studio | `main_clips` (`BaseStateClip`) + `lyric_blocks` (`LyricTimelineBlock`) ครบชุด + **คงค่า** `overlay_tracks`/`sections`/`lyric_sync_locked` เดิมแบบ lossless หากเพลงมีอยู่แล้ว | การสร้าง/แก้ไข `overlay_tracks`, `⚡ Wave Generator`, `Bake Wave`, `saved_patterns` CRUD UI, `sections` marker authoring, Ripple Edit / Rolling Trim (Phase 4) |
| Backend & DB | **ไม่มีการแก้โค้ด backend หรือ DB migration** (ใช้สัญญา Phase 1–2 เดิม 100%) | ห้ามแก้ `backend/**` และห้ามเพิ่ม migration |
| Pixel & Other Stand Views | ปรับเฉพาะ `SongbookView.vue` (เปิดปุ่ม Studio + `?legacySong=`), `RehearsalSeatGrid.vue`, `styles/stand.css`, `router/stand.ts` | ห้ามแตะ `LiveConductorView`, `SeatReview.vue`, `GalleryView.vue` (Phase 5) และห้ามแตะไฟล์ Pixel (`views/admin/**`, `components/ui/**`, `SeatMapEditor.vue`) |

---

## 5. Subphase Dependency Graph & Exact File Change Summary

### 5.1 Dependency Graph (`3A` → `3G`)

```mermaid
flowchart TD
    S3A["3A: Dark Studio Tokens (.stand-studio-dark) & RehearsalSeatGrid (v-memo + onionColors + zones)"]
    S3B["3B: Pure NLE Studio Ops (studioOps.ts) & User-Scoped Crash-Recovery Cache (studioDraftCache.ts)"]
    S3C["3C: 3-Layer Studio Editor Composable (useStudioEditor.ts): Compile, 60fps Playback, 50-Step Undo, OCC"]
    S3D["3D: Studio Sub-Panels (StudioAssetBin, StudioInspector, StudioTimeline + Quick Step Table)"]
    S3E["3E: Fullscreen StandStudioView, Route (/stand/:projectId/studio/:songId) & SongbookView Integration"]
    S3F["3F: Mocked & Real-Backend Playwright E2E Gates (Convertible Round-Trip + Oversized Legacy)"]
    S3G["3G: Final 4-Gate + Cross-Module Verification Sweep & Canonical Doc-Sync"]

    S3A --> S3D
    S3A --> S3E
    S3B --> S3C
    S3C --> S3D
    S3C --> S3E
    S3D --> S3E
    S3E --> S3F
    S3F --> S3G
```

### 5.2 Exact File Change List (Phase 3 Scope Only)

**Frontend `[NEW]`:**
- `frontend/src/lib/stand/studioOps.ts` (`3B`)
- `frontend/src/services/stand/studioDraftCache.ts` (`3B`)
- `frontend/src/composables/stand/useStudioEditor.ts` (`3C`)
- `frontend/src/components/stand/studio/StudioAssetBin.vue` (`3D`)
- `frontend/src/components/stand/studio/StudioInspector.vue` (`3D`)
- `frontend/src/components/stand/studio/StudioTimeline.vue` (`3D`)
- `frontend/src/views/stand/StandStudioView.vue` (`3E`)
- `frontend/src/__tests__/standSeatGridMemo.spec.ts` (`3A`)
- `frontend/src/__tests__/standStudioOps.spec.ts` (`3B`)
- `frontend/src/__tests__/standStudioEditor.spec.ts` (`3C`)
- `frontend/src/__tests__/standStudioPanels.spec.ts` (`3D`)
- `frontend/src/__tests__/standStudioView.spec.ts` (`3E`)

**Frontend `[MODIFY]`:**
- `frontend/src/styles/stand.css` (`3A`)
- `frontend/src/components/stand/RehearsalSeatGrid.vue` (`3A`)
- `frontend/src/router/stand.ts` (`3E`)
- `frontend/src/views/stand/SongbookView.vue` (`3E`)
- `frontend/src/__tests__/songbookMeta.spec.ts` (`3E`)
- `frontend/e2e/stand-review.spec.ts` (`3F`)
- `frontend/e2e/stand-real-backend.spec.ts` (`3F`)

**Docs `[MODIFY]` (Doc-Sync เฉพาะใน `3G` หลังผ่าน verification ครบ 100%):**
- `docs/5-cheer-stand/ROADMAP.md`
- `docs/5-cheer-stand/README.md`
- `docs/5-cheer-stand/UI-SPEC.md`
- `docs/5-cheer-stand/ARCHITECTURE.md`
- `docs/5-cheer-stand/TIMELINE-SPEC.md`
- `docs/5-cheer-stand/implementation/phase-3-studio-mvp.md`

> **ไม่มีไฟล์ `[DELETE]` และไม่มีไฟล์ใน `backend/` ที่ถูกแก้ไขใน Phase 3**

---

## 6. Detailed Subphases (`3A`–`3G`)

---

### Subphase 3A — Dark Studio Theme (`.stand-studio-dark`) & `RehearsalSeatGrid.vue` Upgrades (`✅ Complete`)

#### 1. Objective and Scope
เพิ่มชุด token โทนมืด `.stand-root .stand-studio-dark` ใน `styles/stand.css` ตาม `ADR-015` / `UI-SPEC.md` §2.1 และยกระดับ `RehearsalSeatGrid.vue` ด้วย `v-memo`, `onionColors`, `showZoneOverlay` และการแก้คอนทราสต์ในโหมดมืดโดยไม่กระทบผู้เรียกโทนสว่างเดิม

#### 2. Affected Files
- `[MODIFY]` `frontend/src/styles/stand.css`
- `[MODIFY]` `frontend/src/components/stand/RehearsalSeatGrid.vue`
- `[NEW]` `frontend/src/__tests__/standSeatGridMemo.spec.ts`

#### 3. Exact Changes
1. **`frontend/src/styles/stand.css`:**
   - เพิ่มบล็อก `.stand-root .stand-studio-dark` ต่อท้ายส่วน token ของ `.stand-root` ด้วยค่าตรงตาม `UI-SPEC.md` §2.1 ทุกตัว (`--st-bg: #09090b`, `--st-panel: #121214`, `--st-panel-2: #0f0f11`, `--st-hover: #18181b`, `--st-line: #27272a`, `--st-line-strong: #3f3f46`, `--st-text: #f4f4f5`, `--st-text-2: #a1a1aa`, `--st-text-3: #71717a`, `--st-white: #fafafa`, `--st-accent: #548235`, `--st-accent-ink: #f4f4f5`, `--st-ok: #4ade80`, `--st-warn: #fbbf24`, `--st-danger: #f87171`, `--st-info: #60a5fa`, `--st-draft: #71717a`, `--st-staff: #fbbf24`, `--st-published: #4ade80`, `background: var(--st-bg)`, `color: var(--st-text)`, `color-scheme: dark`).
   - เพิ่มกฎเฉพาะใต้ `.stand-root .stand-studio-dark`:
     - scrollbar 8px `#27272a` (`scrollbar-width: thin; scrollbar-color: #27272a transparent` + `::-webkit-scrollbar*`)
     - `.st-tab--active` ใช้ `color-mix(in srgb, var(--st-accent) 22%, transparent)` แทน `rgba(185, 28, 28, 0.08)` เพื่อรองรับสีคณะใดก็ได้ในโหมดมืด
     - `.st-menu-pop` ใช้เงาโทนมืดและเส้นขอบ `--st-line-strong`
2. **`frontend/src/components/stand/RehearsalSeatGrid.vue`:**
   - เพิ่ม optional props (backward-compatible 100%):
     - `onionColors?: Record<string, string>` (default `() => ({})`) — แสดงชั้นเงา `.rsg-onion` (`opacity: 0.18`, `pointer-events: none`) จากสีเฟรมก่อนหน้าใต้ช่องที่ยังไม่มีสีปัจจุบัน (หรือซ้อนขอบใน)
     - `showZoneOverlay?: boolean` (default `false`) — สร้าง `computed` map `seatZoneColor: Map<string, string>` จาก `props.zones` แล้วแสดงเส้นขอบ/มุมบอกโซนเมื่อเปิดใช้งาน
   - เพิ่ม **`v-memo`** บน `<button>` ของแต่ละที่นั่ง (`rsg-seat`) โดยระบุ dependency array ครบทุกตัวแปรที่มีผลต่อ DOM ของช่องนั้น:
     `[colors[key], onionColors[key], selectedSet.has(key), issueSeats.has(key), badges[key], focusSeat === key, Boolean(focusSeat), reverse, blocked.has(key), allowBlockedSelect, showZoneOverlay ? seatZoneColor.get(key) : '']`
     *(ห้ามละเว้น `reverse`, `allowBlockedSelect`, `Boolean(focusSeat)` หรือ `onionColors[key]` เพื่อไม่ให้ Vue ข้ามการอัปเดตเมื่อสลับมุมมองหรือโฟกัส)*
   - แก้คอนทราสต์ใน `.stand-studio-dark` ด้วย `:global(.stand-studio-dark) .rsg-*`:
     - `.rsg-pill` / `.rsg-pill--student` ใช้พื้นโปร่งแสงคอนทราสต์สูง (ผ่าน WCAG AA)
     - `.rsg-seat-label` และ `.rsg-seat-badge` ใช้พื้นเข้มอ่านชัด (`rgba(9, 9, 11, 0.78)` + `#f4f4f5` / `#d4d4d8`) บนโหมดมืด และคงโทนสว่างเดิมเมื่ออยู่นอก `.stand-studio-dark`
     - `.rsg-seat--selected` ใช้ `color-mix(in srgb, var(--st-accent) 35%, transparent)` แทนค่าแดงฮาร์ดโค้ด

#### 4. Required Tests
- `frontend/src/__tests__/standSeatGridMemo.spec.ts`:
  - `onionColors` แสดงชั้น `.rsg-onion` ที่ `opacity: 0.18` เมื่อส่งค่า และหายไปเมื่อล้างค่า (ทดสอบผ่าน `v-memo` update จริง)
  - `showZoneOverlay` แสดงตัวบ่งชี้สีโซนเฉพาะเมื่อ `true` และซ่อนเมื่อ `false`
  - ตรวจ reactivity ครบทุกช่องใน `v-memo`: เปลี่ยน `colors`, `reverse`, `modelValue` (selected), `issueSeats`, `badges`, `focusSeat`, `allowBlockedSelect` แล้ว DOM ของช่องนั้นอัปเดตตรงทุกครั้ง
  - ยืนยัน backward-compatibility เมื่อไม่ส่ง props ใหม่เลย

#### 5. Verification Commands
```bash
cd frontend && npm run type-check && npm run lint && npm run test:unit -- standSeatGridMemo standViewModes && npm run build
```

#### 6. Acceptance Criteria
- `.stand-studio-dark` มี token ครบตาม `UI-SPEC.md` §2.1 และจำกัดขอบเขตใต้ `.stand-root .stand-studio-dark` เท่านั้น
- `RehearsalSeatGrid.vue` ใช้ `v-memo` โดยไม่มี stale cell bug และรองรับ `onionColors` + `showZoneOverlay` + dark contrast
- `lint:colors`, `lint:palette`, `eslint` (รวม `stand/no-pixel-imports`) และเทสต์เดิม (`standViewModes`, `songbookMeta`, `standManagementViews`) ผ่าน 100%

#### 7. Rollback Considerations
- การเพิ่ม CSS scope ใหม่และ optional props บน `RehearsalSeatGrid.vue` เป็น additive 100% — revert ได้ทันทีโดยไม่กระทบหน้าจัดการเดิม

---

### Subphase 3B — Pure NLE Studio Operations (`studioOps.ts`) & Crash-Recovery Draft Cache (`studioDraftCache.ts`)

#### 1. Objective and Scope
แยกตรรกะการแก้ไข `TimelineSourceDoc v1` (`BaseStateClip` + `LyricTimelineBlock`) และตรรกะแคชกู้คืนร่างท้องถิ่นออกจาก Vue component เพื่อให้ทดสอบกฎ NLE ทุกข้อใน `TIMELINE-SPEC.md` §4.2 และ `ADR-019` Finding `#5/#8` ได้แบบ deterministic 100%

#### 2. Affected Files
- `[NEW]` `frontend/src/lib/stand/studioOps.ts`
- `[NEW]` `frontend/src/services/stand/studioDraftCache.ts`
- `[NEW]` `frontend/src/__tests__/standStudioOps.spec.ts`

#### 3. Exact Changes
1. **`frontend/src/lib/stand/studioOps.ts`:**
   - **Range & Lookup Helpers:**
     - `BaseClipRange { clip: BaseStateClip; index: number; startBeat: number; endBeat: number }`
     - `computeBaseClipRanges(mainClips): BaseClipRange[]`
     - `findBaseClipAtBeat(mainClips, beat): BaseClipRange | null`
     - `findSliceIndexAtBeat(compiled, beat): number` (คืน `-1` เมื่อ `cues.length === 0`; clamp `[0, cues.length - 1]`; สำหรับ `beat < 0` ช่วง count-in คืน `0` เพื่อแสดงท่าเตรียมของคิวแรก)
     - `createInitialStudioDoc(defaultBeats?: number): TimelineSourceDoc` (สร้าง `schema_version: 1`, `ticks_per_beat: 1`, 1 `BaseStateClip` เริ่มต้นความยาว `clamp(defaultBeats ?? 8, 1, 512)`, `signal: 'คิว 1'`, `kind: 'นับ'`, `lyric_blocks: []`, `overlay_tracks: []`, `sections: []`)
   - **Canonical NLE Operations (`TIMELINE-SPEC.md` §4.2 — ทุกฟังก์ชันเป็น pure/immutable คืน doc ใหม่พร้อมรักษา `overlay_tracks`, `sections`, `lyric_sync_locked` ครบถ้วน):**
     - `splitBaseClipAtBeat(doc, clipId, splitBeat, idFactory?)`:
       - บังคับ `clip.startBeat < splitBeat < clip.endBeat` ($1 \le k < d$); หากไม่เข้าเงื่อนไขคืน `{ ok: false, reason }`
       - $A_1$: คง `id`, `duration_beats = k`, คง `moves` และ `targets` เดิมทั้งหมด
       - $A_2$: `id = idFactory()`, `duration_beats = d - k`, **`moves = {}`** (กันคำสั่งท่าซ้ำ), คง `targets`, `signal`, `kind`, `line`, `highlight`, `movement_confirmed`
     - `computeBaseHeldAfterClip(mainClips, clipIndex, kit)`:
       - รันกฎ hand register ของ `rehearsal.py` / `TIMELINE-SPEC.md` §4.1 ตั้งแต่คลิป `0..clipIndex` (`"สองมือ"` ล้างมือเดี่ยวทั้งสอง, มือเดี่ยวล้าง `"สองมือ"`, `visible: false` ล้างช่องมือข้างนั้น) เพื่อหา persistent `base_held` ณ ท้ายคลิป `clipIndex`
     - `duplicateBaseClip(doc, clipId, kit, idFactory?)`:
       - คัดลอกคลิป $A$ แทรกถัดจาก $A$ โดยสร้าง `moves` จาก snapshot `computeBaseHeldAfterClip(doc.main_clips, idx, kit)` (`retrigger: false`) สำหรับทุกที่นั่งที่ถือของอยู่ ณ ท้ายคลิป $A$ พร้อมคัดลอก `targets` และ cue metadata (เมื่อวางติดกับ $A$ Delta Normalization ของ Compiler จะไม่สั่งท่าซ้ำ และเมื่อย้ายไปตำแหน่งอื่นจะได้ภาพเต็มครบเหมือนต้นฉบับ)
     - `canMergeBaseClips(first, second)` & `mergeBaseClips(doc, firstClipId)`:
       - บังคับเงื่อนไข **ADR-019 Finding #5** ครบทุกข้อ:
         1. มีคลิปถัดไป `second = main_clips[idx + 1]`
         2. `Object.keys(second.moves).length === 0` (ห้ามรวมหากคลิปหลังมี authored move แม้แต่ที่นั่งเดียว!)
         3. `signal`, `kind`, `line`, `highlight`, `movement_confirmed` ตรงกันทั้งหมด
         4. `targets` เท่ากันทุกที่นั่ง (deep key/value equality)
         5. `first.duration_beats + second.duration_beats <= 512`
       - หากผ่าน: รวมเป็นคลิปเดียวคง `first.id`, `duration_beats = d1 + d2`, คง `first.moves` และ `first.targets`
       - หากไม่ผ่าน: คืน `{ ok: false, reason: '<คำอธิบายภาษาไทยชัดเจน>' }` โดยไม่แก้ `doc`
     - `trimBaseClip(doc, clipId, nextDurationBeats)`: clamp `1..512` โดยไม่แตะ `moves`
     - `reorderBaseClip(doc, clipId, targetIndex)`, `addBaseClip(doc, opts?, idFactory?)`, `updateBaseClipMeta(doc, clipId, patch)`, `deleteBaseClip(doc, clipId)` (ห้ามลบคลิปสุดท้ายหากเหลือ 1 คลิป หรือปล่อยลบพร้อมแจ้ง `EMPTY_TIMELINE`? → ให้ลบได้เฉพาะเมื่อ `main_clips.length > 1` หรือยอมลบแล้ว compiler แสดง `EMPTY_TIMELINE` — เลือก **อนุญาตให้ลบและให้ `compileTimeline` แสดง `EMPTY_TIMELINE` พร้อมปุ่ม `+ เพิ่มคิว`** เพื่อไม่ล็อกผู้ใช้)
     - `addLyricBlock`, `moveLyricBlock` (`start_beat >= 0`), `trimLyricBlock` (`duration_beats` ใน `1..512`), `updateLyricBlock`, `deleteLyricBlock`
     - **Seat Move & Target Helpers บน `BaseStateClip`:**
       - `applyMoveToBaseClip(doc, clipId, seats, move)` (แทนที่มือเดิมที่ขัดกันตรงตามกฎมือเดี่ยว/`"สองมือ"`)
       - `clearMovesOnBaseClip(doc, clipId, seats)`
       - `paintTargetsOnBaseClip(doc, clipId, seats, colorHex)` / `clearTargetsOnBaseClip(doc, clipId, seats)`
       - `matchTargetsOnBaseClip(doc, clipId, seats, kit)` → คืน `{ doc, autoMatched, ambiguous: { seat: string; options: CompilerMove[] }[], impossible }` (parity กับ `LegacyCueSheetDrawer.vue:340-386`)
2. **`frontend/src/services/stand/studioDraftCache.ts`:**
   - ใช้ `STUDIO_DRAFT_PREFIX` (`'stand:studio:draft:'`) และ `REVIEW_CACHE_TTL_MS` (`12h`) จาก `@/services/stand/reviewCache`
   - Key format ตาม `ADR-017` / `UI-SPEC.md` §11: `stand:studio:draft:v1:u${userId}:s${songId}`
   - Interface `StudioRecoveryDraft`:
     ```ts
     export interface StudioRecoveryDraft {
       savedAt: number
       expiresAt: number
       userId: number
       projectId: number
       layoutId: number
       songId: number
       baseSongVersion: number
       baseEquipmentVersion: number
       baseZonesVersion: number
       title: string
       bpm: number
       meter: string
       countInBeats: number
       lyrics: string[]
       timeline: TimelineSourceDoc
     }
     ```
   - Functions: `studioDraftKey(userId, songId)`, `writeStudioDraft(draft, now?, storage?)`, `readStudioDraft(userId, songId, now?, storage?)` (ตรวจ schema + TTL `12h` + ลบทิ้งหากหมดอายุหรือ corrupt), `clearStudioDraft(userId, songId, storage?)`
   - `classifyStudioDraft(draft, server: { layoutId, version, equipmentVersion, zonesVersion })`:
     - คืน `'mismatch_layout'` ถ้า `draft.layoutId !== server.layoutId`
     - คืน `'stale_song_version'` ถ้า `draft.baseSongVersion !== server.version`
     - คืน `'recoverable_with_drift'` ถ้า `draft.baseSongVersion === server.version` และ (`draft.baseEquipmentVersion !== server.equipmentVersion || draft.baseZonesVersion !== server.zonesVersion`)
     - คืน `'recoverable'` ถ้า version ทั้ง 3 ตรงกัน

#### 4. Required Tests
- `frontend/src/__tests__/standStudioOps.spec.ts`:
  - `splitBaseClipAtBeat`: ยืนยัน $A_1$ คง `moves`, $A_2$ มี `moves === {}`, และหลัง `compileTimeline` แล้วจำนวนคำสั่งท่าไม่เพิ่มซ้ำและ `total_ms` คงเดิม (split invariance)
  - `duplicateBaseClip`: คลิปที่ 1 ยกป้าย, คลิปที่ 2 ค้างท่า → `duplicateBaseClip(คลิป 2)` ได้ snapshot `base_held` ครบ; วางติดกันแล้ว compile ไม่มีคำสั่งซ้ำ; ย้ายไปวางหลังคลิปที่เก็บป้ายแล้ว compile ได้ภาพเต็มถูกต้อง
  - `mergeBaseClips`: ผ่านเมื่อคลิปหลัง `moves === {}` และ meta/targets ตรงกันและรวม `<= 512`; **ปฏิเสธพร้อมเหตุผลและคง doc เดิม** ใน 4 กรณี: (ก) คลิปหลังมี move แม้ต่างที่นั่ง, (ข) `signal`/`kind` ต่างกัน, (ค) `targets` ต่างกัน, (ง) ผลรวม `> 512`
  - `trimBaseClip`, `moveLyricBlock`, `trimLyricBlock`, `applyMoveToBaseClip` (`"สองมือ"` แทนที่ซ้าย+ขวา), `matchTargetsOnBaseClip` (auto/ambiguous/impossible)
  - Preserving `overlay_tracks` & `sections` untouched across every Phase 3 operation
  - `studioDraftCache`: write/read/clear, key format `stand:studio:draft:v1:u{id}:s{song}`, `12h` TTL expiry, `purgeAllStandClientCaches()` ล้าง Studio draft หมด, และ `classifyStudioDraft` ครบทั้ง 4 สถานะ (รวม `recoverable_with_drift` เมื่อ `equipmentVersion` หรือ `zonesVersion` เปลี่ยน)

#### 5. Verification Commands
```bash
cd frontend && npm run type-check && npm run lint && npm run test:unit -- standStudioOps standReviewCache
```

#### 6. Acceptance Criteria
- ทุก NLE operation ใน `studioOps.ts` ผ่าน unit tests 100% รวมการคอมไพล์ยืนยันผ่าน `compileTimeline` จริง
- `studioDraftCache.ts` ผูกกับ `STUDIO_DRAFT_PREFIX` ของ `reviewCache.ts` เพื่อให้ `auth.logout()` / account switch ล้างได้ครบ 100%

#### 7. Rollback Considerations
- โมดูล pure library/cache ใหม่ทั้งหมด ยังไม่ผูกกับ view ใดๆ — revert ได้อิสระ

---

### Subphase 3C — 3-Layer Studio Editor Composable (`useStudioEditor.ts`)

#### 1. Objective and Scope
สร้าง `frontend/src/composables/stand/useStudioEditor.ts` เป็นตัวจัดการ state 3 ชั้น (`documentState` → `compiledTimeline` → `previewState`/`editorState`), Playhead 60fps + `LookaheadMetronome`, Undo/Redo 50 ขั้นพร้อม transaction coalescing ตอนลากเมาส์, Crash-Recovery Autosave `1.5s`, และ Save/Publish OCC lifecycle

#### 2. Affected Files
- `[NEW]` `frontend/src/composables/stand/useStudioEditor.ts`
- `[NEW]` `frontend/src/__tests__/standStudioEditor.spec.ts`

#### 3. Exact Changes
1. **3-Layer Reactive Architecture (`UI-SPEC.md` §11, `ARCHITECTURE.md` §6):**
   - **Layer 1 (`documentState`):**
     - `songId`, `songVersion`, `creationKey`, `isTimelinePersisted`, `upgradeBlocker`
     - `title`, `showCode`, `bpm`, `meter`, `countInBeats`, `lyrics`, `defaultBeats`
     - `doc: Ref<TimelineSourceDoc>` (mutated via controlled actions เท่านั้น)
     - `reviewedRevisions: Ref<{ equipmentVersion: number; zonesVersion: number; layoutUpdatedAt: string } | null>`
     - `hasPublishedRelease` / `hasUnpublishedChanges` (จาก dashboard/publish response)
   - **Layer 2 (`compiledTimeline`):**
     - `computed` เรียก `compileTimeline(doc.value, { bpm, meter, count_in_beats, lyrics, layout, zones_by_id, kit })`
     - แยก `compileFatalError: Ref<string>` เมื่อ `compileTimeline` โยน `TimelineCompilerError` (เช่น เกิน `MAX_COMPILED_SLICES` / `MAX_WORK_OPS`) โดยคืน `compiled = null` อย่างปลอดภัยไม่ให้ UI พัง
     - `activeSliceIndex = computed(() => findSliceIndexAtBeat(compiled.value, Math.floor(playheadBeat.value)))`
     - `currentFrameColors = computed(() => ...)` และ `previousFrameColors = computed(() => activeSliceIndex.value > 0 ? frames[activeSliceIndex.value - 1] : {})` (สำหรับ `onionColors`)
   - **Layer 3 (`previewState` & `editorState`):**
     - `playheadBeat` (float สำหรับเลื่อนหัวอ่าน 60fps ด้วย `translate3d` โดยไม่ trigger `compileTimeline`), `isPlaying`, `metronomeEnabled`, `metronomeAudioState`
     - `selectedClipId`, `selectedLyricBlockId`, `selectedSeats`, `colorLayer` (`'resolved' | 'target'`), `reverse`, `onionSkin`, `showZoneOverlay`, `editorMode` (`'timeline' | 'quick-table'`)
     - `saveStatus: Ref<'saved' | 'dirty' | 'saving' | 'conflict'>`, `dirty`, `errorMsg`, `statusMsg`, `publishWarnings: Ref<CompiledIssue[]>`, `dependencyDriftNotice: Ref<string>`
     - `recoveryState: Ref<{ draft: StudioRecoveryDraft; status: 'recoverable' | 'recoverable_with_drift' | 'stale_song_version' } | null>`
2. **Undo/Redo (`50` ขั้น) & Drag Transaction Coalescing:**
   - `MAX_UNDO_STEPS = 50`
   - เก็บ snapshot ของ `{ title, bpm, meter, countInBeats, lyrics, doc }` (JSON string)
   - `applyMutation(mutator)`: หากไม่อยู่ใน drag transaction → push snapshot เข้า `undoStack` (trim เกิน 50), ล้าง `redoStack`, ตั้ง `dirty = true`, schedule crash-recovery debounce `1,500ms`
   - `beginTransaction()`: บันทึก `transactionBeforeSnapshot` (ถ้ายังไม่มี); การเรียก `applyMutation` ระหว่างลากจะแก้ `doc` ทันทีเพื่อแสดงพรีวิวสดโดยไม่ push หลายขั้น
   - `commitTransaction()`: เทียบ snapshot ปัจจุบันกับ `transactionBeforeSnapshot` — ถ้าเปลี่ยนให้ push `transactionBeforeSnapshot` เข้า `undoStack` เพียง **1 ขั้น** และ schedule autosave; ถ้าไม่เปลี่ยนไม่ทำสกปรก
   - `cancelTransaction()` (ผูกกับ `Esc`): คืนค่า `doc` กลับเป็น `transactionBeforeSnapshot` ทันทีโดยไม่เพิ่ม Undo step
3. **Playback 60fps & Web Audio Metronome:**
   - เมื่อกด `play()`:
     - หาก `playheadBeat >= totalBeats` ให้รีเซ็ตเริ่มจาก `-countInBeats` (ถ้ามี count-in) หรือ `0`
     - ใช้ `requestAnimationFrame` คำนวณ `playheadBeat = startBeat + ((now - startMs) * bpm) / 60_000` จนถึง `totalBeats` แล้วหยุดสะอาด
     - เมื่อ `metronomeEnabled` เปิดอยู่ ผูก `LookaheadMetronome` (`setTempo(bpm, meter)`, `start(...)`, `unlockAudio()`) และ sync `metronomeAudioState` สำหรับปุ่ม `"🔇 แตะเพื่อเปิดเสียงเคาะจังหวะ"`
     - หยุดสะอาดใน `dispose()` / `onBeforeUnmount` และเมื่อเปลี่ยนเพลง
   - `stepCue(delta: -1 | 1)`: ข้ามไปยัง `start_beat` ของ `compiled.cues[activeSliceIndex + delta]`
4. **Load, Crash-Recovery, Save & Publish Flow:**
   - `loadExistingSong(layout, dashboard, songId)`:
     - เรียก `fetchSong(layout.id, songId)` (ป้องกัน stale response ด้วย request counter)
     - ตั้ง `reviewedRevisions = { equipmentVersion: r.equipment_version, zonesVersion: r.zones_version, layoutUpdatedAt: r.layout_updated_at }`
     - หาก `r.timeline_upgrade_blocker` หรือ (!`r.is_timeline_persisted` && !`r.timeline`) → เข้าโหมด **Oversized/Non-Convertible Legacy** (`isBlockedLegacy = true`, ปิดปุ่มบันทึก/เผยแพร่ใน Studio)
     - หาก `r.timeline` พร้อมใช้ → โหลดเข้า `doc`, ตั้ง `selectedClipId = doc.main_clips[0]?.id ?? ''`
     - ตรวจ `readStudioDraft(userId, songId)` → ตั้ง `recoveryState` ตาม `classifyStudioDraft` (ไม่ทับ server state อัตโนมัติ!)
   - `initNewSong(layout, dashboard)`:
     - `songId = 0`, `songVersion = 0`, `creationKey = crypto.randomUUID()`, `doc = createInitialStudioDoc()`, `title = 'เพลงใหม่'`, `isTimelinePersisted = false`, `reviewedRevisions = null`
   - `saveDraft()`:
     - บล็อกหาก `!canEdit || isBlockedLegacy || saveStatus === 'saving'`
     - ตรวจ `title.trim()` ไม่ว่าง และทุก `main_clip.signal.trim()` ไม่ว่าง
     - ส่ง `saveSong(layout.id, songId, { version: songVersion, creation_key: songId === 0 ? creationKey : undefined, sheet: { title, bpm, meter, lyrics, cues: [] }, timeline: doc, count_in_beats: countInBeats })`
     - สำเร็จ: อัปเดต `songId = r.id`, `songVersion = r.version`, `isTimelinePersisted = true`, `dirty = false`, `saveStatus = 'saved'`, ล้าง `clearStudioDraft(userId, songId)`. หากเดิมเป็น `songId === 0` เรียก `fetchSong(layout.id, r.id)` เพื่อรับ `reviewedRevisions` ล่าสุด
     - Error handling:
       - `409 ERR-STAND-VERSION-CONFLICT` → ตั้ง `saveStatus = 'conflict'` + แจ้งให้โหลดฉบับล่าสุด
       - `422` / `413` / `503` (`ERR-STAND-V1-WRITES-DISABLED`) → แสดงข้อความภาษาไทยจาก `StandApiError` โดย **ไม่ล้าง `dirty` และไม่ลบ local draft**
   - `publishDraft()`:
     - บล็อกหาก `compiled?.has_errors || !compiled?.cues.length || isBlockedLegacy`
     - หาก `dirty || !isTimelinePersisted || songId === 0`: บันทึกร่าง (`saveDraft()`) ก่อน หากบันทึกล้มเหลวให้หยุด
     - เรียก `publishSong(layout.id, songId, songVersion, { equipment_version: reviewedRevisions.equipmentVersion, zones_version: reviewedRevisions.zonesVersion, layout_updated_at: reviewedRevisions.layoutUpdatedAt })`
     - สำเร็จ: ตั้ง `publishWarnings = res.warnings ?? []`, แจ้งสถานะ `เผยแพร่แล้ว`
     - หากได้ `409 ERR-STAND-VERSION-CONFLICT` (dependency drift): โหลด `fetchSong(layout.id, songId)` ใหม่และตั้ง `dependencyDriftNotice` ให้ผู้ใช้ตรวจพรีวิวใหม่ก่อนกดยืนยันเผยแพร่อีกครั้ง (ห้าม auto-retry เผยแพร่โดยไม่ให้ผู้ใช้ตรวจทาน!)
     - หากได้ `409 ERR-STAND-LIVE-SONG-ACTIVE`: แสดงคำเตือนชัดเจนว่าเพลงกำลังรันซ้อมสดอยู่

#### 4. Required Tests
- `frontend/src/__tests__/standStudioEditor.spec.ts`:
  - Load hydrated legacy song (`is_timeline_persisted: false`, `timeline` populated) → ตรวจ `compiledTimeline` ทำงานและไม่ยิง `PUT` ระหว่างโหลด
  - Load oversized legacy song (`timeline_upgrade_blocker` set) → ตรวจ `isBlockedLegacy === true` และ `saveDraft()` ไม่ยิง API
  - Undo/Redo 50 ขั้น (push 55 ครั้ง → undo ได้สูงสุด 50 ขั้น) + `beginTransaction()`/`commitTransaction()` รวม 10 mutations เป็น 1 Undo step + `cancelTransaction()` คืนค่าเดิมโดยไม่เพิ่ม Undo step
  - Crash-Recovery Draft: debounce `1.5s` เขียนลง `localStorage` ด้วย key `stand:studio:draft:v1:u{uid}:s{sid}` พร้อม `{baseSongVersion, baseEquipmentVersion, baseZonesVersion}`; โหลดซ้ำเมื่อ `equipment_version` เปลี่ยน → แสดง `recoveryState.status === 'recoverable_with_drift'`; กด `applyRecoveryDraft()` กู้คืนได้และแจ้งเตือน drift; กด `saveDraft()` สำเร็จแล้วล้าง local draft
  - Publish dependency drift (`409 ERR-STAND-VERSION-CONFLICT`) → รีโหลด `fetchSong` และตั้ง `dependencyDriftNotice` โดยไม่ยิง `publishSong` ซ้ำอัตโนมัติ
  - Publish with `BAR_ALIGNMENT_WARNING` → สำเร็จพร้อมแสดง warning non-blocking
  - Save error `503` / `409` → คง local draft และตั้ง `saveStatus` ถูกต้อง

#### 5. Verification Commands
```bash
cd frontend && npm run type-check && npm run lint && npm run test:unit -- standStudioEditor
```

#### 6. Acceptance Criteria
- `useStudioEditor.ts` แยก 3 layers ชัดเจน, ไม่มี `any`, ผ่าน `vue-tsc` (`noUncheckedIndexedAccess: true`) และ `stand/no-pixel-imports`
- ผ่าน unit tests ครบทุกพฤติกรรม (Undo/Redo 50 ขั้น, drag transaction + Esc cancel, crash-recovery drift, publish 409 review, oversized blocker, metronome cleanup)

#### 7. Rollback Considerations
- Composable ใหม่ยังไม่ถูกเรียกใช้โดยหน้าใดๆ ในแอป — revert ได้อิสระ

---

### Subphase 3D — Studio Sub-Panels (`StudioAssetBin.vue`, `StudioInspector.vue`, `StudioTimeline.vue`)

#### 1. Objective and Scope
สร้างคอมโพเนนต์พาเนลย่อยทั้ง 3 ตัวใต้ `frontend/src/components/stand/studio/` ที่รับ state/callbacks จาก `useStudioEditor` และทำงานภายใต้ `.stand-studio-dark`

#### 2. Affected Files
- `[NEW]` `frontend/src/components/stand/studio/StudioAssetBin.vue`
- `[NEW]` `frontend/src/components/stand/studio/StudioInspector.vue`
- `[NEW]` `frontend/src/components/stand/studio/StudioTimeline.vue`
- `[NEW]` `frontend/src/__tests__/standStudioPanels.spec.ts`

#### 3. Exact Changes
1. **`frontend/src/components/stand/studio/StudioAssetBin.vue` (Left Panel — พับได้ `[`):**
   - 3 แท็บย่อยสะอาดตา:
     - **อุปกรณ์/สี (`equipment`):** รายการอุปกรณ์และหน้าสีจาก `dashboard.equipment.items` (แสดงสวอตช์สีจริง), ตัวเลือกมือ (`ซ้าย`/`ขวา`/`สองมือ`), คลิก 1 ครั้งตั้งค่า preset ไปยัง Move Authoring ใน Inspector หรือสั่งใส่ท่าให้ที่นั่งที่เลือกได้ทันที
     - **โซน & ท่า (`zones`):** ชิปโซนจาก `dashboard.zones` (คลิกเพื่อเลือกที่นั่งทั้งโซนบน Program Monitor) + ชิปคำสั่งท่าที่ใช้บ่อย (`ยก`, `พลิก`, `ลง`, `เก็บ`, `โบก`, `ตบมือ`, `ชู`) + toggle `retrigger` (`สั่งท่าซ้ำแม้สีเดิม`)
     - **เนื้อร้อง (`lyrics`):** รายการบรรทัดเนื้อร้องของเพลง (`1..N`) พร้อมปุ่มลัด `ผูกกับคิวที่เลือก` หรือ `+ วางบนแทร็กคำร้องที่หัวอ่าน`
   - แสดงหมายเหตุ Phase 4 แบบสั้นๆ ไม่เกะกะสำหรับคลังแพทเทิร์น/ท่าเวฟเฉพาะกรณีที่ผู้ใช้ค้นหาหรือไม่มีอุปกรณ์ (หรือซ่อนไว้ไม่ใส่ปุ่มหลอก)
2. **`frontend/src/components/stand/studio/StudioInspector.vue` (Right Panel — พับได้ `]`):**
   - **โหมดแก้ไข `BaseStateClip` (เมื่อเลือกคลิปหลัก):**
     - ฟอร์มคุณสมบัติคลิป: `signal` (สัญญาณเริ่ม), `kind` (`นับ`/`คำร้อง`/`กลอง`/`กลองเปลี่ยนเพลง`), `duration_beats` (`1..512`, `tabular-nums`), `line` (ผูกบรรทัดเนื้อร้อง), `highlight`, checkbox `movement_confirmed` (`ยืนยันท่าแล้ว`)
     - **ส่วนใส่ท่าให้ที่นั่งที่เลือก (`selectedSeats.length` ที่นั่ง):** เลือกมือ, อุปกรณ์/หน้าสี (หรือท่าไม่มีอุปกรณ์ + `appearance`), คำสั่งท่า (`action`), `visible`, `retrigger`, ปุ่ม `ใส่ท่าให้ที่เลือก` และ `ตั้งเป็นค้างท่าเดิม`
     - **ส่วนสีเป้าหมาย (`targets`):** สีเป้าหมาย + `ระบายสีเป้าหมาย`, `ล้างสีเป้าหมาย`, ปุ่ม **`จับคู่สีกับอุปกรณ์`** พร้อมตัวเลือกแก้ `ambiguousSeats` (รักษาความสะดวกเดิมจาก `LegacyCueSheetDrawer` ครบถ้วน)
     - รายการสรุปท่าของที่นั่งที่เลือกในคลิปปัจจุบัน
   - **โหมดแก้ไข `LyricTimelineBlock` (เมื่อเลือกบล็อกคำร้อง):**
     - `start_beat`, `duration_beats`, `kind`, `line_no`, `text`, `highlight`, ปุ่ม `ลบบล็อกคำร้อง`
   - **ส่วนตรวจสอบ Issues (`compiled.issues`):**
     - แยกหมวด **ข้อผิดพลาด (บล็อกเผยแพร่)** vs **คำเตือน (ไม่บล็อก)** พร้อมนับจำนวนและป้าย `+N รายการที่ถูกตัดแสดง` เมื่อ `truncated_issues_count > 0`
     - คลิก issue ใดๆ → emit `jump-to-issue(issue)` เพื่อเลื่อน Playhead ไป `issue.beat`, เลือกคลิปที่ครอบบีตนั้น และเลือกที่นั่ง `issue.seat` บน Program Monitor
   - ปิดทุก input/ปุ่มแก้ไขเมื่อ `readOnly === true` (`!canEditRehearsal || isBlockedLegacy`)
3. **`frontend/src/components/stand/studio/StudioTimeline.vue` (Bottom Panel — ปรับความสูงได้):**
   - **Toolbar ด้านบน:**
     - สลับโหมด: **`ไทม์ไลน์ (NLE)`** ↔ **`ตารางคิวอย่างง่าย (Quick Step Table)`**
     - ปุ่มลัด: `+ เพิ่มคิวต่อท้าย`, `คัดลอกคิวนี้`, `✂ แบ่งครึ่งที่หัวอ่าน`, `รวมกับคิวถัดไป` (แสดงข้อความเหตุผลเมื่อ Merge ถูกปฏิเสธตาม ADR-019 Finding `#5`), `ลบคิว`, `+ เพิ่มบล็อกคำร้อง`
     - ซูมไทม์ไลน์ (`-` / slider `16..64 px/beat` / `+`) และแสดง `รวม N บีต (MM:SS)` (`tabular-nums`)
   - **โหมด NLE Multi-Track Timeline:**
     - **Beat Ruler:** แสดงหมายเลขห้อง/บีตตาม `beatsPerBar(meter)` + พื้นที่ Pre-roll `[-countInBeats, 0)` เมื่อ `countInBeats > 0`; คลิกหรือลากบน ruler เพื่อ scrub `playheadBeat`
     - **Lyrics Track (`lyric_blocks`):** แสดงบล็อกคำร้องตาม `(start_beat, duration_beats)`; ลากตัวบล็อกเพื่อเปลี่ยน `start_beat` (เรียก `beginTransaction` → `moveLyricBlock` → `commitTransaction`), ลากขอบขวาเพื่อยืด/หด `duration_beats`, กด `Esc` ระหว่างลากเพื่อ `cancelTransaction`
     - **Main Track (`main_clips`):** แสดงคลิปหลักเรียงต่อกันแบบ gapless; แสดงรหัสคิว, `signal`, `duration_beats`, จุดเตือน issue, จำนวนที่นั่งที่มี move; คลิกเลือกคลิป + กระโดดหัวอ่าน, ลากขอบขวาเพื่อยืด/หด `duration_beats` (coalesced เป็น 1 Undo step; `Esc` ยกเลิก), ปุ่ม `← / →` สลับลำดับคลิป
     - **Existing Overlays Read-Only Indicator:** หาก `doc.overlay_tracks.length > 0` แสดงแถบสรุป read-only (`แทร็กท่าเสริมที่มีอยู่: N แทร็ก — คงค่าอัตโนมัติเมื่อบันทึก · แก้ไขได้ใน Phase 4`) เพื่อความโปร่งใส
     - **60fps Playhead:** `<div class="stl-playhead" :style="{ transform: \`translate3d(${playheadX}px, 0, 0)\` }" />` (ใช้ `translate3d` เท่านั้น ห้ามใช้ `left` ระหว่าง playback)
   - **โหมดผู้เริ่มต้น (`Quick Step Table`):**
     - ตารางเรียบง่ายแก้ `doc.main_clips` ชุดเดียวกันโดยตรง: คอลัมน์ `#`, `ช่วงบีต`, `ความยาว (บีต)` (inline number input), `ประเภท` (select), `สัญญาณ / คำร้อง` (inline text input), `สั่งท่า (ที่นั่ง)`, ปุ่ม `คัดลอก` / `✂` / `↑` / `↓` / `ลบ`
     - คลิกแถว → เลือกคลิปและย้าย `playheadBeat` ไปต้นคลิปนั้น (อัปเดต Program Monitor และ Inspector ทันที)

#### 4. Required Tests
- `frontend/src/__tests__/standStudioPanels.spec.ts`:
  - `StudioTimeline`: สลับโหมด `NLE Timeline` ↔ `Quick Step Table` แล้วแก้ `signal`/`duration_beats` ในตาราง → emit/update `main_clips` ชุดเดียวกัน; ตรวจ style ของ `.stl-playhead` ใช้ `translate3d(...)`; ปุ่ม `✂ แบ่งครึ่ง` และ `รวมกับคิวถัดไป` (ทั้งกรณีผ่านและกรณีถูกปฏิเสธ); drag-trim บนขอบคลิปเรียก `beginTransaction` → update → `commitTransaction` และ `Esc` เรียก `cancelTransaction`
  - `StudioInspector`: แสดงฟอร์ม `BaseStateClip` vs `LyricTimelineBlock` ตามรายการที่เลือก; คลิก issue ในรายการเรียก `jump-to-issue` พร้อม `beat`/`seat`; แสดง `truncated_issues_count` เมื่อ `> 0`; ปิดแก้ไขเมื่อ `readOnly=true`
  - `StudioAssetBin`: คลิกโซน emit select seats ของโซนนั้น; คลิกบรรทัดเนื้อร้องเพิ่มบล็อกคำร้องได้

#### 5. Verification Commands
```bash
cd frontend && npm run type-check && npm run lint && npm run test:unit -- standStudioPanels
```

#### 6. Acceptance Criteria
- ทั้ง 3 พาเนลทำงานครบภายใต้ `.stand-studio-dark`, ไม่มี Tailwind Pixel tokens, ผ่าน `stand/no-pixel-imports` และ `vue-tsc` 0 errors
- `Quick Step Table` และ `NLE Timeline` แก้ข้อมูลชุดเดียวกันแบบ real-time และ Playhead ใช้ `translate3d`

#### 7. Rollback Considerations
- คอมโพเนนต์ใหม่ใต้ `components/stand/studio/` ยังไม่ผูกกับ route — revert ได้อิสระ

---

### Subphase 3E — Fullscreen `StandStudioView.vue`, Route Registration & `SongbookView.vue` Integration

#### 1. Objective and Scope
ประกอบหน้าเต็มจอ `StandStudioView.vue` (`/stand/:projectId/studio/:songId`), ลงทะเบียน route ใน `router/stand.ts`, และเปิดทางเข้า Studio เป็น editor หลักจาก `SongbookView.vue` พร้อมคงทางเข้า `LegacyCueSheetDrawer.vue` สำหรับเพลงที่ยังไม่แปลง/เกินเพดาน

#### 2. Affected Files
- `[NEW]` `frontend/src/views/stand/StandStudioView.vue`
- `[MODIFY]` `frontend/src/router/stand.ts`
- `[MODIFY]` `frontend/src/views/stand/SongbookView.vue`
- `[NEW]` `frontend/src/__tests__/standStudioView.spec.ts`
- `[MODIFY]` `frontend/src/__tests__/songbookMeta.spec.ts`

#### 3. Exact Changes
1. **`frontend/src/router/stand.ts`:**
   - เพิ่ม top-level sibling route (อยู่นอก `StandShell.vue` เพื่อให้เป็นหน้าเต็มจอไร้ sidebar/bottom-nav):
     ```ts
     {
       path: '/stand/:projectId/studio/:songId',
       name: 'stand-studio',
       component: () => import('@/views/stand/StandStudioView.vue'),
       meta: { requiresAuth: true, stand: true },
     }
     ```
2. **`frontend/src/views/stand/StandStudioView.vue`:**
   - Root wrapper: `<div class="stand-root"><div class="stand-studio-dark st-studio-screen" :style="accentStyle">` (ตั้ง `--st-accent` จาก `project.color_hex` เมื่อมีค่าตาม `UI-SPEC.md` §2.1)
   - **Layout Resolution สำหรับ Direct Deep-Link / F5:**
     - อ่าน `projectId = Number(route.params.projectId)`, `songId = Number(route.params.songId)`, และ optional `queryLayoutId = Number(route.query.layout || 0)`
     - เรียก `ws.ensureLoaded()`; หาก `queryLayoutId` มีอยู่ใน `ws.layouts` ให้เลือกผังนั้น; มิฉะนั้นถ้า `songId > 0` ให้เช็คผังปัจจุบันก่อน และหากไม่พบ `songId` ใน `dashboard.songs` ให้ไล่ตรวจ `fetchDashboard(l.id)` ในผังอื่นของโปรเจกต์เพื่อหาผังเจ้าของเพลง (แสดง error state ชัดเจนพร้อมปุ่มกลับ `ใบเพลง` หากไม่พบเพลงหรือไม่มีสิทธิ์)
   - **48px Studio Header:**
     - ปุ่ม `← ใบเพลง` (นำทางกลับ `/stand/:projectId/songs`), `[show_code]`, ชื่อเพลง (แก้ได้เมื่อ `songId === 0` หรือแสดงแบบ inline), ป้ายสถานะ (`บันทึกแล้ว vN` / `ยังไม่บันทึก` / `กำลังบันทึก...` / `ข้อมูลชนกัน` / `อ่านอย่างเดียว`)
     - ปุ่ม `↶ ย้อนกลับ` / `↷ ทำซ้ำ` (แสดงจำนวนขั้นและ disabled เมื่อว่าง), ปุ่ม `บันทึก`, ปุ่ม `เผยแพร่` (disabled เมื่อมี blocking error หรือ read-only หรือ blocked legacy)
     - ปุ่มสลับพาเนลซ้าย `[` และขวา `]` (แปลงเป็น slide-over drawer อัตโนมัติที่ `< 1024px`)
   - **Contextual Banners ใต้ Header:**
     - **Oversized / Non-Convertible Legacy Banner:** แสดงเมื่อ `editor.isBlockedLegacy` เป็น `true` — ระบุเหตุผลจาก `upgradeBlocker.message` + ปุ่ม **`กลับไปแก้ใน Legacy Drawer`** (`/stand/:projectId/songs?legacySong=${songId}&layout=${layoutId}`)
     - **Hydrated Legacy Info Banner:** แสดงเมื่อ `!isTimelinePersisted && !isBlockedLegacy && songId > 0` — แจ้งว่าเป็นการพรีวิวเพลง legacy และการกด `บันทึก` จะอัปเกรดเป็น Studio v1 ถาวรโดยยังไม่ทับฉบับเผยแพร่จนกว่าจะกด `เผยแพร่`
     - **Crash-Recovery Banner:** แสดงเมื่อ `recoveryState !== null` — ปุ่ม `กู้คืนร่าง` / `ทิ้งร่างนี้`; หาก `status === 'recoverable_with_drift'` แสดงคำเตือนเด่นชัดว่าอุปกรณ์หรือโซนบนเซิร์ฟเวอร์เปลี่ยนแปลงหลังบันทึกร่างนี้ ให้ตรวจทานใหม่ก่อนเผยแพร่; หาก `status === 'stale_song_version'` แจ้งว่าเซิร์ฟเวอร์มีเวอร์ชันใหม่กว่าและให้ปุ่ม `ทิ้งร่างเก่า`
     - **Dependency Drift / Conflict Banner:** แสดงเมื่อ publish ได้ `409 ERR-STAND-VERSION-CONFLICT` (โหลดพรีวิวใหม่แล้ว รอผู้ใช้ตรวจทานและกดยืนยัน) หรือ save ได้ `409` (ปุ่ม `โหลดฉบับล่าสุดจากเซิร์ฟเวอร์`)
   - **Program Monitor (Center):**
     - Toolbar ย่อ: โหมดสี (`ภาพจริงจากท่า` / `สีเป้าหมาย`), `👁 เงาเฟรมก่อน` (`onionSkin`), `🗺️ กรอบโซน` (`showZoneOverlay`), ปุ่มสลับมุมมองพี่สตาฟ/มุมเด็ก
     - `RehearsalSeatGrid` ส่ง `:colors`, `:onion-colors`, `:show-zone-overlay`, `:issue-seats`, `:zones`, `:reverse`, `v-model="selectedSeats"`
     - Transport Bar: `⏮`, `▶ เล่น / ⏸ หยุด`, `⏭`, ไทม์โค้ด `MM:SS · Beat N / Total` (`tabular-nums`), `BPM · meter` (พร้อมคำอธิบาย `6/8`), สวิตช์เมโทรนอม + ปุ่ม **`🔇 แตะเพื่อเปิดเสียงเคาะจังหวะ`** เมื่อ `metronomeAudioState === 'suspended'`
   - **Resizable Bottom Splitter:** ลากแถบคั่นแนวตั้งเพื่อปรับ `timelineHeight` (`180px..520px`)
   - **Dirty Guards & Keyboard Shortcuts:**
     - `onBeforeRouteLeave`: แสดง confirmation modal/dialog เมื่อ `dirty === true` (เลือก `อยู่ต่อ` หรือ `ออกโดยไม่บันทึก`)
     - `window.addEventListener('beforeunload', ...)` เมื่อ `dirty === true` (ถอดออกใน `onBeforeUnmount`)
     - คีย์ลัด `[`, `]`, `Space`, `Ctrl/Cmd+Z`, `Ctrl/Cmd+Shift+Z`, `Ctrl/Cmd+Y`, `Ctrl/Cmd+S`, `Esc` (ข้ามเมื่อ focus อยู่ใน `<input>`, `<textarea>`, `<select>`, `[contenteditable]`)
3. **`frontend/src/views/stand/SongbookView.vue`:**
   - เปลี่ยนปุ่มหลักบนแถบสรุปเป็น **`+ สร้างเพลงใหม่ (Studio)`** (นำทางไป `stand-studio` ที่ `songId: 0, query: { layout: String(ws.layoutId.value) }`) และคงปุ่ม **`+ สร้างเพลงใหม่ (Legacy)`** (variant `outline`) ไว้ข้างๆ เพื่อรักษา legacy continuity และไม่กระทบเทสต์ legacy เดิม
   - **เปิดใช้งานปุ่ม `เปิดใน Studio`** บนทุกแถวเพลง (และในส่วนหัวรายละเอียดเพลง) ให้ `router.push({ name: 'stand-studio', params: { projectId, songId: s.id }, query: { layout: String(ws.layoutId.value) } })`
   - คงปุ่ม **`แก้คิว (Legacy)`** (`v-if="!s.is_timeline_persisted"`) ไว้ถาวรสำหรับเพลงที่ยังไม่แปลง และแสดงป้ายแจ้งเตือนเมื่อ `songDetail.timeline_upgrade_blocker` มีค่า
   - รองรับ query param `?legacySong=<id>` (และ optional `?layout=<id>`): เมื่อนำทางกลับมาจาก Oversized Legacy Banner ใน Studio ให้เลือกผังนั้นและเปิด `LegacyCueSheetDrawer` ของเพลงนั้นอัตโนมัติ (แล้วเคลียร์ query เพื่อไม่ให้เด้งซ้ำตอน reload)

#### 4. Required Tests
- `frontend/src/__tests__/standStudioView.spec.ts`:
  - Render `StandStudioView` ภายใต้ `.stand-root .stand-studio-dark` พร้อม 4 พาเนลครบ, พับ/กางพาเนลด้วย `[` / `]`
  - Hydrated legacy song แสดง banner แจ้งเตือนก่อนอัปเกรด → แก้ไข → กด `บันทึก` ส่ง `saveSong` พร้อม `timeline` และ `sheet.cues = []` → กด `เผยแพร่` ส่ง `publishSong` พร้อม 4 dependency revisions
  - Oversized legacy song แสดง Oversized Banner, ปุ่ม `บันทึก`/`เผยแพร่` disabled, คลิก `กลับไปแก้ใน Legacy Drawer` นำทางไป `stand-songs` พร้อม `?legacySong=`
  - Crash-Recovery Banner เมื่อ `equipment_version` เปลี่ยน แสดงคำเตือน drift และกู้คืนได้เมื่อกด `กู้คืนร่าง`
  - Read-only enforcement เมื่อ `lifecycle === 'lockdown'` + role `staff` (ปิดปุ่มแก้ไข/บันทึก/เผยแพร่)
  - Dirty `onBeforeRouteLeave` ป้องกันการออกโดยไม่ตั้งใจเมื่อมีการแก้ไขค้างอยู่
- `frontend/src/__tests__/songbookMeta.spec.ts` (อัปเดตเพิ่ม):
  - ยืนยันปุ่ม `เปิดใน Studio` เปิดใช้งานแล้วและนำทางไป `/stand/10/studio/7?layout=101`
  - ยืนยัน `?legacySong=7` เปิด `LegacyCueSheetDrawer` ของเพลง 7 อัตโนมัติ
  - คงทุกเทสต์เดิมของ `SongbookView` และ `LegacyCueSheetDrawer` ให้เขียว 100%

#### 5. Verification Commands
```bash
cd frontend && npm run type-check && npm run lint && npm run test:unit -- standStudioView songbookMeta && npm run build
```

#### 6. Acceptance Criteria
- เข้าถึง `/stand/:projectId/studio/:songId` ได้ทั้งจากการกดปุ่มใน `SongbookView` และการเปิด URL ตรง (F5)
- `.stand-studio-dark` ทำงานเฉพาะใน `StandStudioView` โดยหน้าจัดการ 5 แท็บยังคงโทนสว่าง `.stand-root` 100%
- ทุก state (loading / error / read-only / hydrated legacy / oversized legacy / recovery / conflict) แสดงผลชัดเจนตาม `docs/rules/frontend.md`

#### 7. Rollback Considerations
- ปิด route `stand-studio` ใน `router/stand.ts` และคืนปุ่ม `เปิดใน Studio` เป็น disabled ใน `SongbookView.vue` จะกลับสู่พฤติกรรม Phase 2 ทันทีโดยไม่กระทบข้อมูล DB หรือ `LegacyCueSheetDrawer`

---

### Subphase 3F — Mocked & Real-Backend Playwright E2E Gates (Convertible + Oversized Legacy Continuity)

#### 1. Objective and Scope
เพิ่มชุดทดสอบ Playwright E2E ทั้งแบบ mocked (`stand-review.spec.ts`) และแบบ real-backend (`stand-real-backend.spec.ts` บน FastAPI `031` + PostgreSQL จริงที่เปิด `STAND_STUDIO_V1_WRITES_ENABLED=true`) เพื่อปิดเกณฑ์รับงานสำคัญของ Phase 3 และ Findings `#5`, `#6`, `#8`, `#16`

#### 2. Affected Files
- `[MODIFY]` `frontend/e2e/stand-review.spec.ts`
- `[MODIFY]` `frontend/e2e/stand-real-backend.spec.ts`

#### 3. Exact Changes
1. **`frontend/e2e/stand-review.spec.ts`:**
   - คง 11 เคสเดิมของ Phase 1–2 ให้ผ่านครบ 100%
   - เพิ่ม Mocked E2E scenarios สำหรับ Phase 3 Studio MVP:
     1. **Studio Editing, Split `✂`, Quick Step Table & Undo/Redo:** เปิด Studio จาก `SongbookView` → หั่นคลิปด้วย `✂ แบ่งครึ่ง` ตรวจว่าคลิปหลังไม่มีคำสั่งท่าซ้ำ → สลับไป `ตารางคิวอย่างง่าย` แก้ชื่อสัญญาณ → กด Undo/Redo → บันทึกและเผยแพร่ (`PUT` พร้อม `timeline` + `POST .../publish` พร้อม `equipment_version`/`zones_version`/`layout_updated_at`)
     2. **Crash-Recovery with Dependency Drift Warning:** เติม local draft ใน `localStorage` (`stand:studio:draft:v1:u{id}:s{songId}`) ที่ `baseSongVersion` ตรงแต่ `baseEquipmentVersion` ต่างจาก server → เปิด Studio → ยืนยันว่าแสดงแบนเนอร์กู้คืนพร้อมคำเตือนอุปกรณ์/โซนเปลี่ยนแปลง → กด `กู้คืนร่าง` แล้วเห็นเนื้อหาร่างเดิมกลับมา
     3. **Oversized Legacy Banner → Legacy Drawer Fallback:** โหลดเพลงที่ server คืน `timeline_upgrade_blocker` → ยืนยันว่า Studio แสดงแบนเนอร์และปิดปุ่มบันทึก → คลิก `กลับไปแก้ใน Legacy Drawer` → ยืนยันว่า `LegacyCueSheetDrawer` เปิดขึ้นมาบน `SongbookView`
2. **`frontend/e2e/stand-real-backend.spec.ts`:**
   - คง Flow Phase 1–2 เดิมทั้งหมด และเพิ่ม **Phase 3 Real-Backend Legacy Continuity Gates** (รันบน FastAPI `031` + PostgreSQL จริงด้วย `STAND_STUDIO_V1_WRITES_ENABLED=true`):
     - **Gate A — Convertible Legacy Song Round-Trip (`ROADMAP.md` Phase 3):**
       1. ใช้เพลง legacy ที่เผยแพร่แล้ว (นักเรียน `SeatReview` เห็นคิว `"นับรอบใหม่"` อยู่)
       2. พี่สตาฟกด **`เปิดใน Studio`** จาก `SongbookView` → ตรวจว่า `StandStudioView` hydrate คิวเดิมขึ้นมาแสดง (`Legacy` info banner แสดงอยู่, ไม่เขียน DB ก่อนกดบันทึก)
       3. แก้สัญญาณใน Studio เป็น `"คิวใหม่จาก Studio"` + แบ่งครึ่งคิว `✂` → กด **`บันทึก`** (`PUT` v1 สำเร็จ, `is_timeline_persisted = true`)
       4. **ตรวจฝั่งนักเรียน (`SeatReview`) ซ้ำทันที:** นักเรียนต้อง **ยังคงเห็น release เดิม (`"นับรอบใหม่"`)** ไม่ใช่ร่าง v1 ที่ยังไม่เผยแพร่!
       5. พี่สตาฟกด **`เผยแพร่`** ใน Studio → **ตรวจฝั่งนักเรียน (`SeatReview`) อีกครั้ง:** นักเรียนเห็นคิวใหม่ **`"คิวใหม่จาก Studio"`** ครบถ้วน!
     - **Gate B — Oversized / Non-Convertible Legacy Continuity (`ROADMAP.md` Phase 3, ADR-019 Finding #6 & #16):**
       1. สร้างเพลง legacy เกินเพดาน NLE (`260` คิว > `MAX_MAIN_CLIPS = 256`) ผ่าน `PUT /api/v1/stand/layouts/{layout}/songs/0` (`timeline: null` — เส้นทาง legacy ยอมรับได้ตาม `TIMELINE-SPEC.md` §6 #4)
       2. พี่สตาฟเปิดเพลงนี้ใน `StandStudioView` → ยืนยันว่าเห็น **Oversized Legacy Banner** และปุ่มบันทึก NLE ถูกปิด
       3. คลิก **`กลับไปแก้ใน Legacy Drawer`** → ยืนยันว่า `LegacyCueSheetDrawer` เปิดขึ้นบน `SongbookView`
       4. แก้ไขสัญญาณคิวแรกใน `LegacyCueSheetDrawer` และกด **`บันทึกและเผยแพร่`** บน real backend → ยืนยันว่า `200 OK` เผยแพร่สำเร็จและนักเรียน `SeatReview` เห็นเพลงนั้นได้จริง!

#### 4. Verification Commands
```bash
# 1. Mocked Playwright (Stand + Full Repo)
cd frontend && npm run test:e2e -- stand-review.spec.ts
cd frontend && npm run test:e2e

# 2. Backend Compiler, Rehearsal & Boundary Regression
docker compose -f docker-compose.test.yml up -d test_db test_redis
docker compose -f docker-compose.test.yml run --rm test_runner pytest \
  tests/test_stand_timeline_compiler.py tests/test_stand_rehearsal.py tests/test_stand_boundary.py

# 3. Real-Backend Phase 3 Browser Gate (ต้องตั้ง STAND_STUDIO_V1_WRITES_ENABLED=true บน FastAPI 031 test server)
#    รัน uvicorn 031 + disposable test DB (STAND_STUDIO_V1_WRITES_ENABLED=true) แล้วรัน:
cd frontend && STAND_REAL_BACKEND_URL=http://localhost:8000 \
  STAND_E2E_HEAD_USER_ID=<head_id> \
  STAND_E2E_STUDENT_USER_ID=<stu1_id> \
  STAND_E2E_SECOND_STUDENT_USER_ID=<stu2_id> \
  npx playwright test e2e/stand-real-backend.spec.ts
```

#### 5. Acceptance Criteria
- `stand-review.spec.ts` ผ่าน 100% (11 เคสเดิม + เคส Studio MVP ใหม่ทั้งหมด)
- `npm run test:e2e` ทั้ง repo ผ่านโดยไม่มี Pixel regression
- `stand-real-backend.spec.ts` ผ่านครบทั้ง Gate A (hydrate → save v1 → prior release unchanged → publish → student sees new cues) และ Gate B (oversized legacy → Studio blocker banner → `LegacyCueSheetDrawer` edit & publish → student sees cues) บน FastAPI `031` + PostgreSQL จริง

#### 6. Rollback Considerations
- การเพิ่ม E2E specs ไม่กระทบ runtime production; หาก gate ใดไม่ผ่านให้หยุดก่อนปิด Phase 3 และคง `LegacyCueSheetDrawer` เป็น editor หลักไว้จนกว่า gate จะเขียว 100%

---

### Subphase 3G — Final Verification Sweep & Canonical Doc-Sync

#### 1. Objective and Scope
รันด่านตรวจสอบบังคับครบทุกชุดหลังจบ `3F` ตรวจ `git diff --stat` และอัปเดตสถานะเอกสาร canonical ตาม `implementation/README.md` §3.3

#### 2. Affected Files
- `[MODIFY]` `docs/5-cheer-stand/ROADMAP.md`
- `[MODIFY]` `docs/5-cheer-stand/README.md`
- `[MODIFY]` `docs/5-cheer-stand/UI-SPEC.md`
- `[MODIFY]` `docs/5-cheer-stand/ARCHITECTURE.md`
- `[MODIFY]` `docs/5-cheer-stand/TIMELINE-SPEC.md`
- `[MODIFY]` `docs/5-cheer-stand/implementation/phase-3-studio-mvp.md` (บันทึกผล verification log)

#### 3. Exact Verification Commands (Mandatory Phase 3 Exit Gate)
```bash
# 1. Frontend 4 Mandatory Gates + Stand E2E (ROADMAP.md Phase 3 Gate)
cd frontend && npm run type-check && npm run lint && npm run test:unit && npm run build && npm run test:e2e -- stand-review.spec.ts

# 2. Full Frontend Mocked E2E Regression
cd frontend && npm run test:e2e

# 3. Backend Compiler & Rehearsal Regression (ROADMAP.md Phase 3 Gate)
docker compose -f docker-compose.test.yml up -d test_db test_redis
docker compose -f docker-compose.test.yml run --rm test_runner pytest \
  tests/test_stand_timeline_compiler.py tests/test_stand_rehearsal.py tests/test_stand_boundary.py

# 4. Real-Backend Legacy Continuity Gate (STAND_STUDIO_V1_WRITES_ENABLED=true)
#    cd frontend && STAND_REAL_BACKEND_URL=http://localhost:8000 ... npx playwright test e2e/stand-real-backend.spec.ts

# 5. Diff hygiene check
git diff --stat && git diff --check
```

#### 4. Acceptance Criteria
- ทุกคำสั่งด้านบนผ่าน 100% (0 type errors, 0 lint errors, 0 failed unit/E2E/pytest tests)
- `git diff --stat` มีเฉพาะไฟล์ในรายการ §5.2 ไม่มีไฟล์ Pixel หรือไฟล์ชั่วคราวหลุดเข้ามา
- Doc-Sync Checklist ใน `implementation/README.md` §3.3 ครบถ้วนทุกข้อ

---

## 7. Continuity & Rollback Considerations

1. **Permanent Legacy Continuity Fallback (`ADR-019` Findings `#6` & `#16`):**
   - `LegacyCueSheetDrawer.vue` **ไม่ถูกลบใน Phase 3** — หลังผ่าน Real-Backend Gates (`3F`) แล้ว Studio จะเป็น editor หลักสำหรับเพลงใหม่และเพลงที่แปลงได้ แต่ทุกเพลงที่ยังไม่แปลง (`!is_timeline_persisted`) รวมทั้งเพลงที่เกินเพดาน NLE หรือแปลงไม่ปลอดภัยยังคงเปิด แก้ไข และเผยแพร่ผ่าน `LegacyCueSheetDrawer.vue` จาก `SongbookView` ได้ตลอดเวลา
2. **Backend & Rollout Flag Compatibility (`ARCHITECTURE.md` §10):**
   - Phase 3 ไม่แก้ backend/DB schema และไม่เปลี่ยนนโยบาย rollout `031`
   - หาก frontend Phase 3 ถูก deploy ในขณะที่ `STAND_STUDIO_V1_WRITES_ENABLED=false` (ช่วง Expand ของ Phase 1), `StandStudioView` ยังเปิดพรีวิว read-only/hydrated ได้ และหากผู้ใช้กดบันทึกจะได้รับ `503 ERR-STAND-V1-WRITES-DISABLED` ซึ่ง UI จะแสดงคำอธิบายชัดเจนโดยไม่ลบ local draft และผู้ใช้ยังกลับไปใช้ `LegacyCueSheetDrawer` ได้ทันที
3. **Instant Frontend Rollback Safety:**
   - สามารถ rollback frontend bundle กลับไปยัง commit Phase 2 (`91986c5`) ได้ทันทีโดยไม่กระทบข้อมูล DB หรือแคช `stand:review:v2:*` ของนักเรียน (`SeatReview.vue` และ `reviewCache.ts` ไม่ถูกแก้ไขใน Phase 3)
   - *หมายเหตุหลังมีเพลงที่บันทึกเป็น Studio v1 แล้ว:* เพลงที่ถูกบันทึก `timeline_meta.schema_version == 1` แล้วจะยังคงเผยแพร่/แสดงผลให้นักเรียนได้ปกติแม้ rollback frontend (และ backend จะยังคงกัน `LegacyCueSheetDrawer` ไม่ให้เขียนทับด้วย `409 ERR-STAND-TIMELINE-UPGRADED` ตามสัญญา `ADR-018` #3)
4. **Stop Conditions ระหว่างลงมือทำ:**
   - หากพบกรณีที่ `timelineCompiler.ts` และ `timeline_compiler.py` ให้ผลต่างกัน หรือพบว่าฟีเจอร์ใดใน Phase 3 ต้องแก้สัญญา API/schema ฝั่ง backend → **หยุดและแจ้งผู้ดูแลก่อนแก้ไข** (ห้ามแก้ backend นอกแผนโดยไม่ขออนุมัติ)

---

## 8. Execution Progress Log

### Subphase 3A — Verified (`✅ Complete`)
- **Files changed:**
  - `frontend/src/styles/stand.css` — added `.stand-root .stand-studio-dark` canonical dark tokens (`UI-SPEC.md` §2.1, `ADR-015`), 8px `#27272a` scrollbar styling, dark-safe active tab/nav highlight (`color-mix`), and dark menu shadow strictly scoped under `.stand-root .stand-studio-dark`.
  - `frontend/src/components/stand/RehearsalSeatGrid.vue` — added backward-compatible `onionColors` (`0.18` opacity ghost layer) and `showZoneOverlay` (`zones` border/title overlay), refactored seat rendering from nested `v-for` to a single flat `seatCells` `v-for` with explicit CSS Grid `gridColumn`/`gridRow` placement so Vue 3 `v-memo` compiles cleanly without violating `vue/valid-v-memo`, and added `:global(.stand-studio-dark)` WCAG AA contrast overrides for pills, seat labels, seat badges, selection ring, and issue dots.
  - `frontend/src/__tests__/standSeatGridMemo.spec.ts` — 5 unit tests covering backward compatibility, `onionColors` (including `reverse` dual-color flip & `gridColumn` update), `showZoneOverlay` (custom hex + fallback `#60a5fa`), full `v-memo` dependency reactivity + sibling DOM stability, and `.stand-root .stand-studio-dark` token/scope assertions.
  - `docs/5-cheer-stand/UI-SPEC.md` (§2.1), `docs/5-cheer-stand/ARCHITECTURE.md` (§2.2) — updated implemented status for `.stand-studio-dark` CSS tokens and `RehearsalSeatGrid.vue` `v-memo`/`onionColors`/`showZoneOverlay`.
- **Verification results:**
  - Baseline check: `cd frontend && npm run type-check && npm run lint && npm run test:unit && npm run build` → passed (`29` test files, `0` errors).
  - Subphase 3A gate: `cd frontend && npm run type-check && npm run lint && npm run test:unit -- standSeatGridMemo standViewModes && npm run build` → `vue-tsc` `0` errors, `oxlint` `0/0` (`204` files), `eslint` `0` errors (`1` pre-existing `playwright/no-skipped-test` warning in `e2e/stand-real-backend.spec.ts`), `lint:colors` (`187` files) & `lint:palette` (`186` files) passed, Vitest `standSeatGridMemo.spec.ts` (`5/5`) + `standViewModes.spec.ts` (`3/3`) passed, `vite build` passed (`5.85s`).
  - Full unit suite + diff hygiene: `cd frontend && npm run test:unit && cd .. && git diff --check` → **`30` test files / `354` tests passed**, `git diff --check` clean.

### Subphase 3B — Verified (`✅ Complete`)
- **Files created:**
  - `frontend/src/lib/stand/studioOps.ts` — Pure immutable NLE operations for `BaseStateClip` and `LyricTimelineBlock` (`computeBaseClipRanges`, `findBaseClipAtBeat`, `findSliceIndexAtBeat`, `createInitialStudioDoc`, `addBaseClip`, `updateBaseClipMeta`, `trimBaseClip`, `reorderBaseClip`, `deleteBaseClip`, `splitBaseClipAtBeat`, `computeBaseHeldAfterClip`, `duplicateBaseClip`, `canMergeBaseClips`, `mergeBaseClips`, `addLyricBlock`, `updateLyricBlock`, `moveLyricBlock`, `trimLyricBlock`, `deleteLyricBlock`, `applyMoveToBaseClip`, `clearMovesOnBaseClip`, `paintTargetsOnBaseClip`, `clearTargetsOnBaseClip`, `matchTargetsOnBaseClip`) while preserving `overlay_tracks`, `sections`, and `lyric_sync_locked` untouched.
  - `frontend/src/services/stand/studioDraftCache.ts` — User-scoped `localStorage` crash-recovery cache using `STUDIO_DRAFT_PREFIX` (`stand:studio:draft:v1:u{userId}:s{songId}`), `REVIEW_CACHE_TTL_MS` (12h), `writeStudioDraft`, `readStudioDraft`, `clearStudioDraft`, and `classifyStudioDraft` (`recoverable` | `recoverable_with_drift` | `stale_song_version` | `mismatch_layout`) aligned with `purgeAllStandClientCaches()`.
  - `frontend/src/__tests__/standStudioOps.spec.ts` — 8 unit tests verifying `Split` (no repeated moves, verified via real `compileTimeline`), `Duplicate` (snapshots `base_held` with `retrigger: false`), strict `Merge` guard (`ADR-019` Finding #5 — safe merge + all 4 unsafe rejections), lossless `overlay_tracks`/`sections`/`lyric_sync_locked` preservation, move/target authoring & auto-match, and `studioDraftCache` user isolation, TTL expiry, logout purge, and drift classification.
- **Docs updated:**
  - `docs/5-cheer-stand/ARCHITECTURE.md` (§2.2) — listed `lib/stand/studioOps.ts` and `services/stand/studioDraftCache.ts`.
- **Verification results:**
  - Subphase 3B gate: `cd frontend && npm run type-check && npm run lint && npm run test:unit -- standStudioOps standReviewCache && npm run build` → `vue-tsc` `0` errors, `oxlint` `0/0` (`207` files), `eslint` `0` errors (`1` pre-existing `playwright/no-skipped-test` warning in `e2e/stand-real-backend.spec.ts`), `lint:colors` (`190` files) & `lint:palette` (`189` files) passed, Vitest `standStudioOps.spec.ts` (`8/8`) + `standReviewCache.spec.ts` (`7/7`) passed, `vite build` passed (`6.76s`).
  - Full unit suite + diff hygiene: `cd frontend && npm run test:unit && cd .. && git diff --check` → **`31` test files / `362` tests passed**, `git diff --check` clean.

### Subphase 3C — Verified (`✅ Complete`)
- **Files created:**
  - `frontend/src/composables/stand/useStudioEditor.ts` — 3-layer Studio composable (`documentState` → pure `compiledTimeline` decoupled from `playheadBeat` → `previewState`/`editorState`), 60fps `rAF` playback + `LookaheadMetronome` (`setTempo`/`start`/`unlockAudio`/`dispose`), 50-step Undo/Redo with drag transaction coalescing (`beginTransaction`/`commitTransaction`/`cancelTransaction`), `1.5s` debounced crash-recovery autosave + drift classification, oversized/non-convertible legacy read-only blocking, `saveDraft` (`sheet.cues: []`, OCC `409` / feature flag `503` handling while preserving local draft), and `publishDraft` (4 reviewed dependency revisions, `409 ERR-STAND-VERSION-CONFLICT` reload-without-auto-retry per `ADR-019` Finding `#8`, `409 ERR-STAND-LIVE-SONG-ACTIVE`, non-blocking `BAR_ALIGNMENT_WARNING`).
  - `frontend/src/__tests__/standStudioEditor.spec.ts` — 8 unit tests covering pure legacy hydration (zero `PUT` on load), oversized legacy blocker, 50-step Undo/Redo cap + drag transaction coalescing + `Esc` cancel, `1.5s` debounced crash-recovery + dependency drift detection/apply/clear-on-save, publish `409` dependency drift reload without auto-retry, publish with `BAR_ALIGNMENT_WARNING` + live-song `409`, `503`/`409` save error local draft preservation, and new-song `creation_key` + `reviewedRevisions` hydration + playback/metronome disposal.
- **Docs updated:**
  - `docs/5-cheer-stand/ARCHITECTURE.md` (§2.2) — marked `composables/stand/useStudioEditor.ts` as `✅ Implemented (Phase 3C)`.
- **Verification results:**
  - Subphase 3C gate: `cd frontend && npm run type-check && npm run lint && npm run test:unit -- standStudioEditor && npm run build` → `vue-tsc` `0` errors, `oxlint` `0/0` (`209` files), `eslint` `0` errors (`1` pre-existing `playwright/no-skipped-test` warning in `e2e/stand-real-backend.spec.ts`), `lint:colors` (`192` files) & `lint:palette` (`191` files) passed, Vitest `standStudioEditor.spec.ts` (`8/8`) passed, `vite build` passed (`5.76s`).
  - Full unit suite + diff hygiene: `cd frontend && npm run test:unit && cd .. && git diff --check` → **`32` test files / `370` tests passed**, `git diff --check` clean.

### Subphase 3D — Verified (`✅ Complete`)
- **Files created:**
  - `frontend/src/components/stand/studio/StudioAssetBin.vue` — Collapsible left panel with 3 tabs (`อุปกรณ์/สี` with live color swatches, hand selector, search, and quick preset/apply; `โซน & ท่า` with zone seat selector chips, common action chips, and `retrigger` toggle; `เนื้อร้อง` with line binding and `+ วางบนแทร็กคำร้องที่หัวอ่าน`).
  - `frontend/src/components/stand/studio/StudioInspector.vue` — Collapsible right panel switching between `BaseStateClip` editing (metadata, move authoring for selected seats, `targets` paint/clear/auto-match with ambiguous option picker, and selected seat move summary) and `LyricTimelineBlock` editing, plus categorized `compiled.issues` (Errors vs Warnings, `+N รายการที่ถูกตัดแสดง` truncation badge, click-to-jump) and full `readOnly` edit locking.
  - `frontend/src/components/stand/studio/StudioTimeline.vue` — Resizable bottom panel with toolbar toggling `ไทม์ไลน์ (NLE)` ↔ `ตารางคิวอย่างง่าย (Quick Step Table)` over shared `main_clips`, Beat Ruler with pre-roll `[-countInBeats, 0)` and pointer scrubbing, Lyrics Track & Main Track drag/trim coalesced via `begin-transaction`/`commit-transaction`/`Esc` `cancel-transaction`, Split & strict Merge (`ADR-019` Finding `#5` rejection feedback), read-only summary strip when `overlay_tracks.length > 0`, zoom `16..64 px/beat`, and 60fps Playhead using `transform: translate3d(...)` only.
  - `frontend/src/__tests__/standStudioPanels.spec.ts` — 8 unit tests covering NLE ↔ Quick Step Table shared `main_clips` editing, `.stl-playhead` `translate3d(...)` positioning (no inline `left`), Split & Merge (allowed + ADR-019 Finding `#5` rejected), right-edge drag trim transaction commit & `Esc` cancel, read-only overlay indicator, `StudioInspector` clip vs lyric forms / issue jump / `truncated_issues_count` / `readOnly`, and `StudioAssetBin` equipment/zone/lyric actions.
- **Docs updated:**
  - `docs/5-cheer-stand/ARCHITECTURE.md` (§2.2) — marked `StudioAssetBin.vue`, `StudioInspector.vue`, and `StudioTimeline.vue` as `✅ Implemented (Phase 3D)`.
- **Verification results:**
  - Subphase 3D gate: `cd frontend && npm run type-check && npm run lint && npm run test:unit -- standStudioPanels && npm run build` → `vue-tsc` `0` errors, `oxlint` `0/0` (`213` files), `eslint` `0` errors (`1` pre-existing `playwright/no-skipped-test` warning in `e2e/stand-real-backend.spec.ts`), `lint:colors` (`196` files) & `lint:palette` (`195` files) passed, Vitest `standStudioPanels.spec.ts` (`8/8`) passed, `vite build` passed (`6.11s`).
  - Full unit suite + diff hygiene: `cd frontend && npm run test:unit && cd .. && git diff --check` → **`33` test files / `378` tests passed**, `git diff --check` clean.

### Subphase 3E — Verified (`✅ Complete`)
- **Files created/modified:**
  - `frontend/src/views/stand/StandStudioView.vue` — Fullscreen Studio wrapped in `.stand-root .stand-studio-dark` with project `--st-accent` override, direct deep-link/F5 multi-layout resolution, 48px Studio header (back to Songbook, `[`/`]` panel toggles, `[show_code]`, editable title, save-status pill, Undo/Redo, Save, Publish), contextual banners (Oversized/Non-Convertible Legacy blocker with fallback link, Hydrated Legacy info banner, Crash-Recovery with drift/stale details, Dependency Drift/OCC conflict reload, non-blocking publish warnings), Program Monitor (`RehearsalSeatGrid` with `onionColors`, `showZoneOverlay`, `resolved`/`target` color layer, `reverse`, transport bar with `MM:SS · บีต`, BPM/`meter`/`countInBeats` controls, Web Audio metronome toggle + autoplay unlock button), resizable bottom `StudioTimeline` (`180px..520px`), responsive `<1024px` slide-over drawers, keyboard shortcuts (`Space`, `J`/`K`/`L`, `[`/`]`, `Ctrl/Cmd+Z/Shift+Z/Y/S`, `Esc`), and dirty leave guards (`onBeforeRouteLeave` confirmation modal + `beforeunload` autosave flush).
  - `frontend/src/router/stand.ts` — Registered top-level fullscreen route `stand-studio` at `/stand/:projectId/studio/:songId` with `meta: { requiresAuth: true, stand: true }`.
  - `frontend/src/views/stand/SongbookView.vue` — Enabled primary **`เปิดใน Studio`** buttons (setlist rows + detail header) and **`+ สร้างเพลงใหม่ (Studio)`**, preserved **`+ สร้างเพลงใหม่ (Legacy)`** and **`แก้คิว (Legacy)`** permanently for `!is_timeline_persisted` songs, surfaced `timeline_upgrade_blocker` notice, and added `?legacySong=<id>&layout=<id>` auto-open support for `LegacyCueSheetDrawer`.
  - `frontend/src/layouts/stand/StandShell.vue` — Changed `<RouterView :key="route.fullPath" />` → `<RouterView :key="route.path" />` (1-line fix discovered during E2E: prevents query-param cleanup via `router.replace` from unmounting `SongbookView` and closing `LegacyCueSheetDrawer` immediately after auto-open, while preserving full remount across project/tab switches).
  - `frontend/src/__tests__/standStudioView.spec.ts` (6 tests) & `frontend/src/__tests__/songbookMeta.spec.ts` (+2 tests → 12 tests).
- **Verification results:**
  - Subphase 3E gate: `cd frontend && npm run type-check && npm run lint && npm run test:unit -- standStudioView songbookMeta && npm run build` → `vue-tsc` `0` errors, `oxlint` `0/0` (`215` files), `eslint` `0` errors (`1` pre-existing `playwright/no-skipped-test` warning in `e2e/stand-real-backend.spec.ts`), `lint:colors` (`198` files) & `lint:palette` (`197` files) passed, Vitest `standStudioView.spec.ts` (`6/6`) + `songbookMeta.spec.ts` (`12/12`) = `18/18` passed, `vite build` passed (`6.59s`, `StandStudioView` lazy chunk `29.46 kB` gzip).

### Subphase 3F — Verified (`✅ Complete`)
- **Files modified:**
  - `frontend/e2e/stand-review.spec.ts` — Preserved all 11 Phase 1–2 tests and added 3 mocked Phase 3 Studio MVP E2E tests (Songbook → Studio `.stand-studio-dark` → `✂` Split without repeated moves → `Quick Step Table` → Undo/Redo → `PUT` v1 + `POST .../publish` with 4 dependency revisions; Crash-Recovery with dependency drift warning + restore; Oversized Legacy Banner → `LegacyCueSheetDrawer` fallback on `SongbookView`).
  - `frontend/e2e/stand-real-backend.spec.ts` — Preserved Phase 1–2 compatibility test and added Phase 3 Real-Backend Legacy Continuity Gate covering both **Gate A** (convertible legacy hydrate → split & edit → save v1 → confirm student `SeatReview` still sees prior release `"นับรอบใหม่"` → publish → confirm student `SeatReview` sees `"คิวใหม่จาก Studio"`) and **Gate B** (oversized `260`-cue legacy song `> MAX_MAIN_CLIPS = 256` → Studio blocker banner & disabled Save/Publish → fallback to `LegacyCueSheetDrawer` → edit & publish `200 OK` → confirm student `SeatReview` reads updated cue `"คิวเกินเพดานแก้แล้ว"`).
- **Verification results:**
  - Mocked Stand E2E: `cd frontend && npm run test:e2e -- stand-review.spec.ts` → **`14 passed`** (`34.9s`).
  - Full Mocked Repo E2E: `cd frontend && npm run test:e2e` → **`44 passed, 2 skipped`** (`1.3m`, zero Pixel regressions).
  - Backend Stand Regression: `docker compose -f docker-compose.test.yml run --rm test_runner pytest tests/test_stand_timeline_compiler.py tests/test_stand_rehearsal.py tests/test_stand_boundary.py` → **`102 passed, 1 skipped`** (`0` backend code changes).
  - Real-Backend Phase 3 Browser Gate (live FastAPI `031` + disposable PostgreSQL `e2e_phase3_db` + test Redis with `ENV=test` & `STAND_STUDIO_V1_WRITES_ENABLED=true`): `STAND_REAL_BACKEND_URL=http://localhost:8000 ... npx playwright test e2e/stand-real-backend.spec.ts` → **`2 passed`** (`28.9s`: Phase 1–2 compatibility `16.2s` + Phase 3 Gate A & B `7.7s`). Disposable DB dropped cleanly after run.

### Subphase 3G — Final Verification Sweep & Canonical Doc-Sync (`✅ Complete`)
- **Canonical Docs Synced:**
  - `docs/5-cheer-stand/ROADMAP.md` (Phase 3 marked `✅ Implemented & Verified` with observed gate numbers)
  - `docs/5-cheer-stand/README.md` (status updated to Phase 1–3 Implemented & Verified)
  - `docs/5-cheer-stand/ARCHITECTURE.md` (§2.2 updated for `stand.ts`, `StandShell.vue`, `SongbookView.vue`, `StandStudioView.vue`, `LegacyCueSheetDrawer.vue`)
  - `docs/5-cheer-stand/UI-SPEC.md` (`.stand-studio-dark`, `/stand/:projectId/studio/:songId`, §11 Studio MVP, and component matrix updated)
  - `docs/5-cheer-stand/TIMELINE-SPEC.md` (header status updated for Phase 3 Studio MVP)
  - `docs/5-cheer-stand/implementation/README.md` (linked `phase-3-studio-mvp.md`)
- **Final Exit Gate Sweep (`cd frontend && npm run type-check && npm run lint && npm run test:unit && npm run build && npm run test:e2e -- stand-review.spec.ts && cd .. && git diff --stat && git diff --check`):**
  - `vue-tsc --build`: `0` errors
  - `oxlint`: `0` warnings / `0` errors (`215` files)
  - `eslint`: `0` errors (`1` pre-existing `playwright/no-skipped-test` warning in `e2e/stand-real-backend.spec.ts:12`)
  - `lint:colors` (`198` files) & `lint:palette` (`197` files): passed
  - Full Vitest unit suite: **`34` test files / `386` tests passed** (`0` failures)
  - `vite build`: passed (`7.29s`)
  - `stand-review.spec.ts`: **`14 passed`** (`26.1s`)
  - `git diff --check`: clean (`0` issues); `git status --short`: 0 backend files touched, 0 Pixel domain files touched.


## 9. Independent Review Resolution

**Status:** All eight confirmed blockers addressed and verified in the Phase 3 working tree. No backend source, migration, or timeline wire format changes.

| Severity | Finding | Resolution and regression coverage |
| --- | --- | --- |
| High | Account switch leaked recovery data | Bind editor state and recovery writes to the account that loaded the document. Invalidate in-flight work and clear editor state on a session change. Editor test changes identity during a rejected save. |
| High | Pending save lost later edits | Lock document edits and overlapping writes until Save or Publish settles. Editor test holds a save open, attempts an edit and a second write, and verifies editing resumes safely. |
| High | Publish retried against an unreviewed preview | Reload layout, equipment, zones and song after a publish conflict. Accept revision tokens only when all preview inputs match. Editor tests cover matching and mismatched inputs. The real browser gate changes the equipment and reviews the refreshed monitor before retrying. |
| High | Stale recovery replaced newer data | Stale song versions offer discard only. Matching song versions still support recovery with a dependency drift warning. Editor test seeds an older recovery draft over a newer server song. |
| High | Saving shortened a valid count-in | Preserve the canonical 0–64 beat range in the editor and input. Editor and real browser tests save an untouched 48-beat count-in. |
| High | Newly created song opened a stale dashboard | Refresh the workspace on Studio boot before resolving the song. View test uses the actual keyed RouterView. The real browser gate covers creation and navigation to the stored ID. |
| Medium | Failed load could create a song | Make successful document initialization a write prerequisite. View test rejects the existing-song read and checks both buttons and the save shortcut. |
| Medium | Duplicate repeated an itemless instruction or inherited the wrong picture | Inherit itemless state on adjacent duplication. On reorder, retain the moved clip's picture with the v1 hand moves needed at its destination. Compiler-backed test checks the original, adjacent and moved frames and the emitted moves. |

**Remediation verification (2026-12-06):**
- Frontend `npm run type-check`, `npm run lint`, `npm run test:unit` and `npm run build` passed. Vitest ran 34 files and 394 tests. Lint reported one existing warning for the conditional real-backend skip and no errors.
- `npm run test:e2e` ran 44 passing tests, including all 14 Stand browser tests. The 2 real-backend cases were skipped in the mocked run and both passed separately against local FastAPI with migration 031, the Studio writes flag enabled, and disposable PostgreSQL test data.
- Backend pytest for the Stand compiler, rehearsal and module boundary ran 102 passing tests and 1 skip. `git diff --check` passed.

**Deferred:** Pointer cancellation still commits the partial drag. Escape continues to cancel; touch-interruption behavior is outside this remediation.

---

## 10. Final Phase 3 Completion Summary, Limitations & Phase 4 Dependencies

- **Final Verified State (Post-§9 Remediation, Branch `main` over `91986c5`, 0 Backend / 0 Migration / 0 Pixel Changes):**
  - **Frontend 4 Mandatory Gates:** `vue-tsc --build` (`0` errors), `npm run lint` (`oxlint` `0/0`, `eslint` including `stand/no-pixel-imports` `0` errors + `1` pre-existing conditional Playwright skip warning in `e2e/stand-real-backend.spec.ts:12`, `lint:colors` & `lint:palette` passed), Vitest **`34` test files / `394` tests passed** (Phase 3 coverage: `standSeatGridMemo` `5`, `standStudioOps` `9`, `standStudioEditor` `13`, `standStudioPanels` `8`, `standStudioView` `8`, `songbookMeta` `12` — `+45` net new tests over Phase 2 baseline `29` files / `349` tests), production `vite build` passed (`StandStudioView` lazy chunk `29.46 kB` gzip).
  - **Browser & Real-Backend Gates:** `stand-review.spec.ts` (`14/14` passed), full mocked Playwright suite `npm run test:e2e` (`44 passed, 2 skipped` — zero Pixel regressions), Real-Backend Phase 3 Browser Gate (`stand-real-backend.spec.ts` `2/2` passed on live FastAPI `031` + disposable PostgreSQL + test Redis with `STAND_STUDIO_V1_WRITES_ENABLED=true`, proving Gate A convertible legacy round-trip, Gate B oversized 260-cue fallback to `LegacyCueSheetDrawer`, 48-beat `count_in_beats` round-trip, new-song creation, and publish dependency-drift reload/re-review).
  - **Backend Regression:** `pytest tests/test_stand_timeline_compiler.py tests/test_stand_rehearsal.py tests/test_stand_boundary.py` (`102 passed, 1 skipped` — optional local `STAND_GREEN_TEST_DATA` pilot skipped).
  - **Diff Hygiene:** `git diff --check` clean; all changes strictly confined to `frontend/src/{views,components,composables,lib,services,layouts,router,styles,__tests__}`, `frontend/e2e/stand-*.spec.ts`, and `docs/5-cheer-stand/**`.
- **ADR-019 Findings Closed at Phase 3 Runtime Level:**
  - **Finding `#5` (Split / Duplicate / Strict Merge):** Verified in `studioOps.ts` + `StudioTimeline.vue` + compiler-backed unit & E2E tests (Split emits no repeated moves; Duplicate preserves itemless/base_held state including reorder destination moves; unsafe Merge rejected with explicit Thai reason).
  - **Finding `#6` & `#16` (Legacy Continuity & Permanent Fallback):** Verified end-to-end on real `031` backend (Gate A prior release intact until Studio publish; Gate B oversized 260-cue song blocked in Studio with 1-click fallback to `LegacyCueSheetDrawer` edit & publish).
  - **Finding `#8` (Reviewed Dependency Revisions & Drift Recovery):** Verified in `useStudioEditor.ts`, `studioDraftCache.ts`, `StandStudioView.vue`, and both unit + real-backend browser gates (4-revision publish check, full preview input reload on `409 ERR-STAND-VERSION-CONFLICT` without auto-retry, drift-warned recovery for matching song versions, and discard-only handling for stale song versions).
- **Remaining Limitations & Deferred Items:**
  1. `pointercancel` on touch/pointer timeline drags still commits the partial drag (`Esc` cancels normally; deferred per `§9`).
  2. `LegacyCueSheetDrawer.vue` keyboard focus entry/trap/restoration remains deferred from Phase 2 (`phase-2-frontend-parity-management-ui.md` §9).
  3. Unbuilt Phase 4 Studio authoring (`overlay_tracks` editing, Wave Generator, Bake Wave, `saved_patterns` CRUD UI, `sections` markers, Ripple Edit / Rolling Trim) is intentionally out of scope for Phase 3; pre-existing `overlay_tracks`, `sections`, and `lyric_sync_locked` are preserved losslessly on save and indicated read-only on `StudioTimeline.vue`.
  4. Unbuilt Phase 5 surfaces (`LiveConductorView` `/stand/:projectId/live`, `SeatReview` live polling upgrade, `GalleryView` 3-mode A4 printing) remain untouched.
  5. Rollout note: `STAND_STUDIO_V1_WRITES_ENABLED` remains `False` by default in `backend/core/config.py`; production activation follows the Phase 1 runbook in `ARCHITECTURE.md` §10 (`503 ERR-STAND-V1-WRITES-DISABLED` is handled safely without dropping local drafts).
- **Phase 4 (Advanced Studio) Dependencies Ready:** `.stand-studio-dark`, 3-layer `useStudioEditor`, lossless `studioOps` foundation, 4-panel `StandStudioView` + `StudioAssetBin`/`StudioInspector`/`StudioTimeline`, `RehearsalSeatGrid` (`v-memo` + `onionColors` + `showZoneOverlay`), and real-backend Phase 3 E2E harness are verified and ready for Phase 4 planning.
