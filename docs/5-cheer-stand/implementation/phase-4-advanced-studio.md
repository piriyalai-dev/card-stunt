# Phase 4 Implementation Plan — Advanced Studio Features (Overlay Tracks, Wave Generator, Patterns & Ripple/Rolling Trim)

> **สถานะ:** ลงมือทำ Phase 4 และแก้ข้อค้นพบจาก Independent Review แล้ว รออนุมัติขั้นสุดท้ายและ Git checkpoint ตาม [รายงานปิดเฟส](#10-phase-completion-and-handoff)
> **ฐานโค้ดอ้างอิง:** Branch `main` @ `d79d93c` (Merge PR #38 `feat/stand-phase3-studio-mvp` — Phase 3 Complete & Verified)
> **ขอบเขต:** ส่งมอบ **Phase 4** ตาม [ROADMAP.md](../ROADMAP.md) — `overlay_tracks` และ `OverlayClip` editing, Wave Generator และ Bake Wave, คลังแพทเทิร์น Copy-on-Apply พร้อม OCC, มาร์กเกอร์ท่อนเพลง และ Ripple Edit / Rolling Trim / Sync-Lock. ดูหลักฐานแยกตามเกณฑ์รับงานใน §10.1.
> **กฎ Anti-Bloat:** อ้างอิงสัญญาจากเอกสาร canonical (`TIMELINE-SPEC.md`, `DATA-MODEL.md`, `API-SPEC.md`, `UI-SPEC.md`, `ARCHITECTURE.md`, `DECISIONS.md`) โดยไม่คัดลอกนิยามซ้ำ · **0 Backend production code changes · 0 DB migrations**

---

## 1. Goal & Entry Criteria

### 1.1 เป้าหมายของ Phase 4
1. **เปิด `overlay_tracks` เต็มรูปแบบใน Stand Studio** (แทนที่แถบ read-only placeholder `timeline-overlay-readonly` จาก Phase 3):
   - เพิ่ม/แก้ชื่อ/เรียงลำดับความสำคัญ (`order_index` ↑/↓)/ปิดเสียง (`muted`)/ล็อกซิงก์ (`sync_locked`)/ลบแทร็กท่าเสริมได้สูงสุด `16` แทร็ก (`MAX_OVERLAY_TRACKS = 16`, `<= 128` คลิป/แทร็ก, รวม `<= 512` คลิป)
   - สร้าง/เลือก/ลากเลื่อน/ยืดหดขอบซ้าย-ขวา/แก้ไข/ลบ `OverlayClip` พร้อมเลือกเป้าหมาย (`global` / `zone` / `seats`), ท่า (`Move`), และแสดงผลคืนค่าอัตโนมัติรวม `"สองมือ"` ผ่าน `compileTimeline` ทันที
   - **Split (`✂`) บน `OverlayClip` ตาม `TIMELINE-SPEC.md` §4.2 #6:**
     - คลิปปกติ (`wave == null`): แบ่งเป็น `[start, split)` และ `[split, end)` โดยตั้ง `is_continuation = true` บนครึ่งหลังแม้ `retrigger = true` (ไม่ยิงคำสั่งซ้ำที่รอยต่อ) และปรับเคลียร์ `is_continuation = false` อัตโนมัติทันทีเมื่อการแก้ไขภายหลังทำให้เงื่อนไข continuation หลุด (ป้องกัน payload `422`)
     - คลิปเวฟ (`wave != null`): **บล็อกการหั่นครึ่งโดยตรง** พร้อมข้อความอธิบายภาษาไทยให้ปรับขอบหรือใช้ **Bake Wave**
   - **Bake Wave (`TIMELINE-SPEC.md` §4.2 #6):** แตกคลิปเวฟเป็นคลิปปกติลงแทร็กไม่ซ้อนทับจำนวนน้อยที่สุด (`<= 16` แทร็ก, `<= 128` คลิป/แทร็ก, `<= 512` คลิปรวม) รักษาลำดับความสำคัญเทียบกับแทร็กอื่นครบถ้วน และปฏิเสธก่อนแก้เอกสารหากเกินเพดาน
   - **Cross-Zone Hand Conflict (`HAND_CONFLICT`) & Track Issues:** แสดงสถานะผิดพลาด/คำเตือนบนหัวแทร็กและตัวคลิปเสริม พร้อม `jumpToIssue` กระโดดไปยังบีต ที่นั่ง และ `OverlayClip` ที่ชนกันโดยตรง
2. **เพิ่ม `⚡ Wave Generator` (`StudioWaveModal.vue`)**:
   - สร้างคลิปเวฟรองรับครบทั้ง 6 ทิศทาง (`left_to_right`, `right_to_left`, `bottom_to_top`, `top_to_bottom`, `center_out`, `edges_in`), ทั้ง 2 โหมดค้างท่า (`until_clip_end`, `fixed_beats`), เป้าหมาย (`global`/`zone`/`seats`), และพรีวิวจำนวนที่นั่ง/จำนวนกลุ่มเวฟ/คำเตือน `WAVE_TOO_SHORT`/`EMPTY_TARGET` แบบสดจากอัลกอริทึมเดียวกับ compiler
3. **เปิดคลังแพทเทิร์น Copy-on-Apply (`saved_patterns` + OCC `patterns_version`)**:
   - เพิ่มแท็บ **`แพทเทิร์น`** ใน `StudioAssetBin.vue` เชื่อมต่อ `GET/PUT /api/v1/stand/layouts/{layout}/patterns` (`<= 64` แพทเทิร์น)
   - บันทึกคิวปัจจุบันเป็น Snapshot แพทเทิร์น, วางลงคิวแบบ **Copy-on-Apply** (แยกขาดจากคลังหลังวาง), ลบ/แก้ชื่อพร้อมจัดการ OCC `409 ERR-STAND-VERSION-CONFLICT`, และซิงก์ `layout.updated_at` อย่างปลอดภัยหลังบันทึกแพทเทิร์นโดยไม่ละเมิด `ADR-019` Finding `#8`
4. **เพิ่มมาร์กเกอร์ท่อนเพลง (`sections: SongSectionMarker[]`)**:
   - แสดงแถว **Sections** ใต้ Beat Ruler บน `StudioTimeline.vue` (รองรับสูงสุด `32` มาร์กเกอร์, 5 ชุดสี `red`/`amber`/`blue`/`purple`/`slate`, ลากเลื่อน/ยืดหด/แก้ไขใน `StudioInspector.vue`) โดยคงสัญญาไม่สร้างจุดตัดเฟรมและไม่แก้สถานะมือ
5. **เปิดโหมด Ripple Edit, Rolling Trim & Sync-Lock (`TIMELINE-SPEC.md` §5.6)**:
   - สวิตช์สลับโหมดตัดต่อบน `StudioTimeline.vue`: **`ปกติ` / `Ripple` / `Rolling`**
   - ปุ่ม **`🔒 Sync-Lock`** บนแทร็กคำร้อง (`doc.lyric_sync_locked`) และทุกแทร็กท่าเสริม (`track.sync_locked`)
   - กฎคำนวณช่วงบีต Ripple Edit ครบทั้ง 3 เคส (ก่อนช่วงแก้ / หลังจุดอ้างอิง / คร่อมช่วงแก้ รวมการหดและลบคลิปที่เหลือความยาว `<= 0` ใน Undo snapshot เดียวกัน) และ Rolling Trim ขอบติดกันของ `main_clips` (`+Δ` ซ้าย, `-Δ` ขวา, ความยาวรวมคงเดิม แทร็กอื่นไม่ขยับ)

### 1.2 Entry Criteria (ยืนยันผ่านแล้วจาก Phase 1–3)
- [x] **Phase 1–3 Complete & Verified** บน `main` @ `d79d93c` (Frontend 4 Gates `34` test files / `394` unit tests, Mocked E2E `44 passed, 2 skipped` รวม `stand-review.spec.ts` `14/14`, Real-Backend Gate `stand-real-backend.spec.ts` `2/2`, Backend Stand Pytest `102 passed, 1 skipped`, Dual-Runtime Compiler Golden Parity `18/18`)
- [x] **Backend Phase 1 Advanced Studio APIs & Compiler พร้อมใช้งาน 100%:**
  - `TimelineSourceDoc v1` รองรับ `overlay_tracks`, `WaveSpec`, `is_continuation`, `sections`, `lyric_sync_locked` พร้อมการตรวจเพดานและ budget ครบถ้วนใน `backend/models/stand/timeline_schemas.py` และ `backend/core/stand/timeline_compiler.py`
  - `GET/PUT /api/v1/stand/layouts/{layout}/patterns` (`rehearsal_router.py:251-267`, `rehearsal_service.py:1225-1276`) พร้อม OCC `patterns_version`, `MAX_SAVED_PATTERNS = 64`, `STAND_STUDIO_V1_WRITES_ENABLED`, และ `413` body limit
- [x] **ก่อนเริ่มเขียนโค้ด Subphase `4A`:** รัน `cd frontend && npm run type-check && npm run lint && npm run test:unit && npm run build` ยืนยัน baseline เขียว 100%

---

## 2. Codebase Verification (`CLAUDE.md` Rule 4 Check)

ผลการตรวจโค้ดจริงและชุดทดสอบบน `main` @ `d79d93c`:

| ส่วนระบบ | ไฟล์จริงใน repo | ข้อเท็จจริงที่ยืนยันแล้วซึ่งกำหนดดีไซน์ Phase 4 |
|---|---|---|
| Backend Patterns Endpoint & `layouts.updated_at` | `backend/routers/stand/rehearsal_router.py:251-267`, `backend/services/stand/rehearsal_service.py:1100-1109, 1225-1276`, `backend/models/stand/timeline_schemas.py:133-141` | **(ข้อค้นพบสำคัญ #1):** `GET/PUT /layouts/{layout}/patterns` ใช้งานได้แล้ว (`PatternsEdit: {version, patterns}` → `PatternsOut: {patterns, patterns_version}`). แต่ `save_patterns()` รัน `UPDATE stand.layouts SET saved_patterns = ..., patterns_version = patterns_version + 1, updated_at = NOW()`, ขณะที่ `publish_song()` (`rehearsal_service.py:1104`) ตรวจ `layout_updated_at == row["updated_at"]`. ดังนั้นหลัง `savePatterns()` สำเร็จ Studio ต้องเรียก `getLayout(layout.id)` แล้วซิงก์ `layout.value` + `reviewedRevisions.layoutUpdatedAt` **เฉพาะเมื่อ** ฟิลด์เรขาคณิต/ทิศทาง/ป้าย/`blocked_seats` ของผังไม่เปลี่ยนแปลง (คง `equipmentVersion` และ `zonesVersion` เดิมไว้) และหากพบว่าผังถูกแก้จากเครื่องอื่นให้ล้าง `reviewedRevisions` + แจ้ง `dependencyDriftNotice` ตาม `ADR-019` Finding `#8` เพื่อไม่ให้ publish ติด `409` ปลอมและไม่ข้ามการตรวจ drift จริง |
| Continuation Validation (`422` Guard) | `backend/core/stand/timeline_compiler.py:262-275`, `frontend/src/lib/stand/timelineCompiler.ts:896-910` | **(ข้อค้นพบสำคัญ #2):** ทั้ง Python และ TS compiler โยน `422 ERR-STAND-REHEARSAL-INVALID` ทันทีหากพบ `OverlayClip.is_continuation === true` ที่ไม่ตรงเงื่อนไขครบทั้ง 6 ข้อเทียบกับคลิปก่อนหน้าตามลำดับ `(start_beat, id)` (`prev !== null`, ชิดขอบ `prev.end === clip.start`, ไม่มี wave ทั้งคู่, `target` และ `move` เท่ากันทุกฟิลด์). ดังนั้นทุก mutation บน `OverlayTrack` (เลื่อน/ยืดหด/แก้ target/แก้ move/ตั้ง wave/ลบคลิป/Ripple Edit) ต้องรัน `reconcileTrackContinuations(track)` เพื่อเคลียร์ `is_continuation = false` บนคลิปที่หลุดเงื่อนไขโดยอัตโนมัติ |
| Wave Expansion Parity for Bake Wave | `frontend/src/lib/stand/timelineCompiler.ts:1096-1168, 1331-1375`, `backend/core/stand/timeline_compiler.py:424-480` | `expandWaveGroups` และตรรกะ resolve `TargetSelector` อยู่ใน `timelineCompiler.ts` แล้ว (ยังเป็น private). การ export helper แบบ pure read-only (`resolveOverlayTargetSeats`, `expandWaveGroups`) โดยไม่แก้กฎคอมไพล์แม้แต่บรรทัดเดียวจะทำให้ `StudioWaveModal` และ `bakeWaveOverlayClip` ใช้สูตรเดียวกับ Python/TS compiler 100% |
| Frontend Service Gap (`rehearsal.ts`) | `frontend/src/services/stand/rehearsal.ts` (676 บรรทัด) | มี `Dashboard.patterns_version` แล้ว (บรรทัด 93) แต่ยังไม่มี `SavedPattern`, `PatternsResponse`, `fetchPatterns`, และ `savePatterns` — ต้องเพิ่มใน Subphase `4A` |
| Existing Studio Modules & Placeholders | `frontend/src/lib/stand/studioOps.ts` (843 บรรทัด), `frontend/src/composables/stand/useStudioEditor.ts` (1,768 บรรทัด), `frontend/src/components/stand/studio/{StudioAssetBin,StudioInspector,StudioTimeline}.vue`, `frontend/src/views/stand/StandStudioView.vue` (1,636 บรรทัด) | 1. `StudioTimeline.vue:782-800` มี placeholder `data-testid="timeline-overlay-readonly"` พร้อมข้อความ `"แก้ไขได้ใน Phase 4"` (และมีเทสต์ใน `standStudioPanels.spec.ts:403-437`) — ต้องแทนที่ด้วยแทร็ก `overlay_tracks` จริงและอัปเดตเทสต์นั้น<br>2. `StudioAssetBin.vue:325,331` มีข้อความ placeholder Phase 4 — ลบออกเมื่อเพิ่มแท็บ `แพทเทิร์น`<br>3. `StudioTimeline.vue:300,308` ผูก `pointercancel` เข้ากับ `onWindowPointerUp` (บันทึกใน Phase 3 §9/§10 ว่าเป็น deferred item) — แก้ให้ `pointercancel` เรียก `cancel-transaction` อย่างสะอาดระหว่างขยาย drag handler ของ Phase 4<br>4. `standStudioView.spec.ts:34-43` และ `e2e/stand-review.spec.ts:712-900` mock `@/services/stand/rehearsal` และ route `/stand/**` — เมื่อ `StandStudioView` โหลด `fetchPatterns` ตอน boot ต้องเพิ่ม mock สำหรับ `fetchPatterns`/`savePatterns` และ `**/stand/layouts/*/patterns` เพื่อไม่ให้เทสต์ Phase 3 เดิมสะดุด |
| Shared Golden Fixtures & Compiler Limits | `backend/tests/fixtures/stand_timeline_golden.json` (18 เคส), `backend/tests/test_stand_timeline_compiler.py`, `frontend/src/__tests__/standTimelineCompiler.spec.ts` | ครบทั้ง 18 เคส (รวม overlay restoration, `"สองมือ"`, `is_continuation` split, `HAND_CONFLICT` tie-break, wave domino/pulse/reversed/sparse, short wave discard, `TRACK_OVERLAP`, `TRACK_MUTED`, `CLIP_TRUNCATED`, `CLIP_OUT_OF_RANGE`). Constants ตรงกันทั้งสองภาษา: `MAX_OVERLAY_TRACKS = 16`, `MAX_OVERLAY_CLIPS_PER_TRACK = 128`, `MAX_TOTAL_OVERLAY_CLIPS = 512`, `MAX_SECTIONS = 32`, `MAX_SAVED_PATTERNS = 64` |
| ESLint & CSS Boundary Guards | `frontend/eslint.config.ts`, `frontend/scripts/check-brand-colors.mjs`, `frontend/scripts/check-status-palette.mjs` | กฎ `stand/no-pixel-imports` ครอบ `frontend/src/{views,components,layouts,services,lib,composables}/stand/**/*.{vue,ts,mts,tsx}` อัตโนมัติ (รวม `studioAdvancedOps.ts` และ `StudioWaveModal.vue`). ห้ามใช้ hex แบรนด์ Pixel หรือ Tailwind status palette ต้องห้าม (`emerald/green/teal/lime-\d+`) |

---

## 3. Canonical Spec References

| เอกสาร | หัวข้อที่เป็นแหล่งอ้างอิงหลักสำหรับ Phase 4 |
|---|---|
| [ROADMAP.md](../ROADMAP.md) | Phase 4 Scope & Verification Commands, §3 Test Strategy |
| [TIMELINE-SPEC.md](../TIMELINE-SPEC.md) | §3 (`TargetSelector`, `WaveSpec`, `OverlayClip`, `OverlayTrack`, `SongSectionMarker`, `SavedPattern`), §4.1 (Two-Register Reducer & `"สองมือ"` restoration), §4.2 (#3 Strict Merge, #4 Trim, #6 Split `OverlayClip` / `is_continuation` / `Bake Wave <= 16`), §5.1 (Non-slicing `SongSectionMarker`), §5.2 (Wave Expansion 6 directions + dense sparse grouping + `WAVE_TOO_SHORT`), §5.4 (Track Precedence `(order_index, id)`, `HAND_CONFLICT`, `TRACK_OVERLAP`, `TRACK_MUTED`, `CLIP_TRUNCATED`, `CLIP_OUT_OF_RANGE`), §5.6 (Ripple Edit & Rolling Trim exact math + `sync_locked`), §7.1–§7.2 (Limits: `16`/`128`/`512`/`32`/`64`), §8 (18 Golden Fixtures) |
| [DATA-MODEL.md](../DATA-MODEL.md) | §4.1 (`stand.layouts.saved_patterns`, `patterns_version`, `zones_version`), §6.1 (`timeline_meta`, `has_unpublished_changes`) |
| [API-SPEC.md](../API-SPEC.md) | §1 (2 MiB NLE body ceiling), §2.2 (Role × Lifecycle Write Matrix), §3 (`ERR-STAND-VERSION-CONFLICT`, `ERR-STAND-TIMELINE-LIMIT-EXCEEDED`, `ERR-STAND-CLIP-TARGET-INVALID`, `ERR-STAND-REHEARSAL-INVALID`, `ERR-STAND-V1-WRITES-DISABLED`), §4.14 (`GET/PUT /layouts/{layout}/patterns`, `PUT /layouts/{layout}/songs/{song}`, `POST .../publish`) |
| [UI-SPEC.md](../UI-SPEC.md) | §2.1 (`.stand-root .stand-studio-dark` tokens), §11 (`StandStudioView` Phase 4: `overlay_tracks`, `⚡ Wave Generator`, `Bake Wave`, `saved_patterns`, `sections`, Ripple Edit / Rolling Trim / Sync-Lock) |
| [ARCHITECTURE.md](../ARCHITECTURE.md) | §2.2 (Frontend Directory Layout), §6 (3-Layer Studio Model), §7.2 (Frontend Boundary `stand/no-pixel-imports`) |
| [DECISIONS.md](../DECISIONS.md) | `ADR-015` (`.stand-studio-dark`), `ADR-016` (`TimelineSourceDoc v1` & Dual-Runtime Compiler), `ADR-018` (#2 Two-Register Reducer / Bake Wave / `is_continuation`, #5 Lock Order), `ADR-019` (Findings `#4`, `#5`, `#8`, `#13`) |
| [architecture-review-resolution.md](architecture-review-resolution.md) | Finding `#4` (empty wave interval discard, `TRACK_OVERLAP`), Finding `#5` (Two-register hand restoration, `is_continuation`, strict Merge, `Bake Wave <= 16`), Finding `#8` (reviewed dependency revisions), Finding `#13` (`SavedPattern` Copy-on-Apply + `patterns_version` OCC) |

---

## 4. Scope Boundaries (In-Scope vs Deferred to Phase 5–6)

| รายการ | Phase 4 (แผนนี้) | อยู่นอก Phase 4 (ห้ามทำในรอบนี้) |
|---|---|---|
| Studio Authoring | `overlay_tracks` CRUD/Mute/Sync-Lock/Reorder, `OverlayClip` CRUD/Drag/Trim/Split (`is_continuation`), `⚡ Wave Generator`, `Bake Wave` (`<= 16`), `saved_patterns` Copy-on-Apply UI (+ OCC `patterns_version`), `sections` markers (`<= 32`), Ripple Edit / Rolling Trim / Sync-Lock | `LiveConductorView` (`/stand/:projectId/live`), `SeatReview` live polling / overview recheck, `GalleryView` 3-mode A4 printing (Phase 5) |
| Backend & DB | **ไม่มีการแก้โค้ด backend production หรือ DB migration** (ใช้สัญญา Phase 1–2 เดิม 100%; รัน backend pytest regression เพื่อยืนยันความเข้ากันได้) | ห้ามแก้ `backend/routers/**`, `backend/services/**`, `backend/models/**`, `backend/core/**`, `backend/migrations/**` (เว้นแต่พบ defect จริงซึ่งต้องหยุดขออนุมัติก่อนตาม §7.4) |
| Compiler Rules | Export helper read-only (`resolveOverlayTargetSeats`, `expandWaveGroups`) ใน `frontend/src/lib/stand/timelineCompiler.ts` โดย **ไม่เปลี่ยนผลคอมไพล์แม้แต่ตัวอักษรเดียว** (`18/18` golden parity เดิมครบ) | ห้ามเปลี่ยนกฎคำนวณเวลา/reducer/output schema ใน compiler หรือแก้ `stand_timeline_golden.json` |
| Pixel & Other Stand Views | จำกัดการแก้เฉพาะโมดูล Studio (`lib/stand`, `services/stand/rehearsal.ts`, `composables/stand/useStudioEditor.ts`, `components/stand/studio/*`, `views/stand/StandStudioView.vue`, tests) | ห้ามแตะไฟล์ Pixel (`views/admin/**`, `components/ui/**`, `SeatMapEditor.vue`), ห้ามแตะ `SongbookView`, `StandView`, `SeatReview`, `GalleryView`, `LegacyCueSheetDrawer` |

---

## 5. Subphase Dependency Graph & Exact File Change Summary

### 5.1 Dependency Graph (`4A` → `4G`)

```mermaid
flowchart TD
    S4A["4A: Read-Only Wave/Target Compiler Exports & Patterns API Client"]
    S4B["4B: Pure Advanced NLE Ops (studioAdvancedOps.ts): Overlays, Bake Wave, Patterns, Sections, Ripple/Rolling"]
    S4C["4C: Studio Editor Composable (useStudioEditor.ts): Selection, Patterns OCC, Advanced Actions & Undo"]
    S4D["4D: StudioWaveModal.vue & StudioAssetBin.vue Patterns Library Tab"]
    S4E["4E: StudioTimeline.vue (Overlay/Sections Lanes, Ripple/Rolling) & StudioInspector.vue (Overlay/Wave/Section)"]
    S4F["4F: StandStudioView.vue Wiring + Mocked & Real-Backend Playwright E2E Gates"]
    S4G["4G: Final 4-Gate + Backend Regression Sweep & Canonical Doc-Sync"]

    S4A --> S4B
    S4A --> S4C
    S4A --> S4D
    S4B --> S4C
    S4B --> S4E
    S4C --> S4D
    S4C --> S4E
    S4C --> S4F
    S4D --> S4F
    S4E --> S4F
    S4F --> S4G
```

### 5.2 Exact File Change List (Phase 4 Scope Only)

**Frontend `[NEW]`:**
- `frontend/src/lib/stand/studioAdvancedOps.ts` (`4B`)
- `frontend/src/components/stand/studio/StudioWaveModal.vue` (`4D`)
- `frontend/src/__tests__/standStudioAdvancedOps.spec.ts` (`4B`)
- `frontend/src/__tests__/standStudioWaveAndPatterns.spec.ts` (`4D`)

**Frontend `[MODIFY]`:**
- `frontend/src/lib/stand/timelineCompiler.ts` (`4A` — pure read-only exports only, zero compiler rule changes)
- `frontend/src/services/stand/rehearsal.ts` (`4A` — `SavedPattern`, `PatternsResponse`, `fetchPatterns`, `savePatterns`)
- `frontend/src/composables/stand/useStudioEditor.ts` (`4C`)
- `frontend/src/components/stand/studio/StudioAssetBin.vue` (`4D`)
- `frontend/src/components/stand/studio/StudioTimeline.vue` (`4E`)
- `frontend/src/components/stand/studio/StudioInspector.vue` (`4E`)
- `frontend/src/views/stand/StandStudioView.vue` (`4F`)
- `frontend/src/__tests__/standTimelineCompiler.spec.ts` (`4A`)
- `frontend/src/__tests__/standStudioEditor.spec.ts` (`4C`)
- `frontend/src/__tests__/standStudioPanels.spec.ts` (`4E`)
- `frontend/src/__tests__/standStudioView.spec.ts` (`4F`)
- `frontend/e2e/stand-review.spec.ts` (`4F`)
- `frontend/e2e/stand-real-backend.spec.ts` (`4F`)

**Docs `[NEW]`:**
- `docs/5-cheer-stand/implementation/phase-4-advanced-studio.md`

**Docs `[MODIFY]`:**
- `docs/5-cheer-stand/ROADMAP.md`
- `docs/5-cheer-stand/README.md`
- `docs/5-cheer-stand/UI-SPEC.md`
- `docs/5-cheer-stand/ARCHITECTURE.md`
- `docs/5-cheer-stand/TIMELINE-SPEC.md`
- `docs/5-cheer-stand/implementation/README.md`

> **ไม่มีไฟล์ `[DELETE]` และไม่มีไฟล์ใน `backend/` ที่ถูกแก้ไขใน Phase 4**

---

## 6. Detailed Subphases (`4A`–`4G`)

---

### Subphase 4A — Read-Only Wave/Target Compiler Exports & Patterns API Client (`✅ Complete`)

#### 1. Objective and Scope
เปิด export ฟังก์ชัน pure ที่ใช้คำนวณชุดที่นั่งเป้าหมายและกลุ่มเวฟจาก `timelineCompiler.ts` (เพื่อให้ Wave Generator preview และ Bake Wave ใช้ตรรกะเดียวกับ Python/TS compiler ทุกประการโดยไม่แก้กฎคอมไพล์) และเพิ่ม typed client สำหรับ `GET/PUT /api/v1/stand/layouts/{layout}/patterns` ใน `services/stand/rehearsal.ts`

#### 2. Affected Files
- `[MODIFY]` `frontend/src/lib/stand/timelineCompiler.ts`
- `[MODIFY]` `frontend/src/services/stand/rehearsal.ts`
- `[MODIFY]` `frontend/src/__tests__/standTimelineCompiler.spec.ts`

#### 3. Exact Changes
1. **`frontend/src/lib/stand/timelineCompiler.ts`:**
   - แยกตรรกะ resolve ที่นั่งเป้าหมายจาก `compileTimeline` (บรรทัด `1331–1347`) เป็นฟังก์ชัน pure ที่ export ออกมา:
     - `export function resolveOverlayTargetSeats(target: TargetSelector, layout: CompilerLayout, zonesById?: Record<number, ZoneCellInput[]>): string[]` (คืนพิกัด active ที่ตัด `blocked_seats` และนอกผังแล้ว เรียงตาม `(row, col)`)
   - Export ฟังก์ชัน `expandWaveGroups(clip: OverlayClip, targetSeats: readonly string[], layout: CompilerLayout): Array<[number, number, string[]]>` (ใช้ตัวเดิมที่บรรทัด `1096–1168` ไม่เปลี่ยนสูตรหรือพฤติกรรมใดๆ)
   - เรียกใช้ `resolveOverlayTargetSeats` ภายใน `compileTimeline` แทนบล็อก inline เดิม (ผลลัพธ์ของ `compileTimeline` คงเดิม 100%)
   - Export `MAX_OVERLAY_CLIPS_PER_TRACK` (`128`), `MAX_TOTAL_OVERLAY_CLIPS` (`512`) หากยังไม่ได้ export (ตรวจร่วมกับ `MAX_OVERLAY_TRACKS = 16`, `MAX_SECTIONS = 32`, `MAX_SAVED_PATTERNS = 64`)
2. **`frontend/src/services/stand/rehearsal.ts`:**
   - เพิ่ม types ตรงตาม `backend/models/stand/timeline_schemas.py:133-141` และ `rehearsal_schemas.py:107-108, 290-292`:
     ```ts
     export interface SavedPattern {
       id: string
       name: string
       category: string
       moves: Record<string, Move[]>
       targets: Record<string, string>
       created_at: string
     }

     export interface PatternsResponse {
       patterns: SavedPattern[]
       patterns_version: number
     }
     ```
   - เพิ่ม API wrappers:
     - `fetchPatterns(layoutId: number): Promise<PatternsResponse>` → `api.get('/layouts/${layoutId}/patterns')`
     - `savePatterns(layoutId: number, version: number, patterns: SavedPattern[]): Promise<PatternsResponse>` → `api.put('/layouts/${layoutId}/patterns', { version, patterns })`

#### 4. Required Tests
- `frontend/src/__tests__/standTimelineCompiler.spec.ts`:
  - ยืนยัน 18/18 shared golden fixtures ผ่านครบ 100% โดยไม่เปลี่ยนแปลง
  - เพิ่ม unit tests สำหรับ `resolveOverlayTargetSeats` (`global` ตัด `blocked_seats`, `zone` กรองเฉพาะ active seats, `seats` เรียง `(row, col)`) และ `expandWaveGroups` (ครบทั้ง 6 ทิศทาง, `until_clip_end` vs `fixed_beats`, reversed layout และ sparse `center_out`/`edges_in` dense grouping)

#### 5. Verification Commands
```bash
cd frontend && npm run type-check && npm run lint && npm run test:unit -- standTimelineCompiler && npm run build
```

#### 6. Acceptance Criteria
- 18/18 golden fixtures และ unit tests ทั้งหมดใน `standTimelineCompiler.spec.ts` ผ่าน 100%
- `fetchPatterns` / `savePatterns` ตรงสัญญา `rehearsal_router.py:251-267` ทุกชื่อฟิลด์และชนิดข้อมูล (ไม่มี `any`)

#### 7. Rollback Considerations
- เป็น additive exports และ API client wrappers เท่านั้น ไม่มีผลข้างเคียงต่อ component อื่น — revert ได้ทันที

---

### Subphase 4B — Pure Advanced NLE Operations (`studioAdvancedOps.ts`) (`✅ Complete`)

#### 1. Objective and Scope
สร้างโมดูล pure/immutable `frontend/src/lib/stand/studioAdvancedOps.ts` สำหรับตรรกะการตัดต่อขั้นสูงทั้งหมดของ Phase 4 แยกจาก Vue UI เพื่อทดสอบทุกกฎของ `TIMELINE-SPEC.md` §4.2, §5.2, §5.6 และ `ADR-019` Finding `#5/#13` ร่วมกับ `compileTimeline` จริงได้แบบ deterministic 100%

#### 2. Affected Files
- `[NEW]` `frontend/src/lib/stand/studioAdvancedOps.ts`
- `[NEW]` `frontend/src/__tests__/standStudioAdvancedOps.spec.ts`

#### 3. Exact Changes
1. **`frontend/src/lib/stand/studioAdvancedOps.ts`** (ทุกฟังก์ชันเป็น pure/immutable คืน `TimelineSourceDoc` ใหม่โดยไม่ mutate input):
   - **Continuation Invariant Reconciliation (`TIMELINE-SPEC.md` §4.2 #6):**
     - `reconcileTrackContinuations(track: OverlayTrack): { track: OverlayTrack; clearedIds: string[] }`:
       - เรียงคลิปตาม `(start_beat, id)` (code-point order เดียวกับ compiler)
       - ตรวจทุกคลิปที่ `is_continuation === true` ด้วยเงื่อนไขครบ 6 ข้อตรงกับ `timelineCompiler.ts:896-910` (`prev !== null`, `prev.start_beat + prev.duration_beats === clip.start_beat`, `prev.wave === null`, `clip.wave === null`, `sameTargetSelector`, `sameMove`)
       - หากไม่ครบ → ตั้ง `is_continuation = false` และคืน `clearedIds` เพื่อไม่ให้เอกสารตกค้างในสถานะผิดกฎ `422`
   - **Overlay Track Operations (`MAX_OVERLAY_TRACKS = 16`):**
     - `addOverlayTrack(doc, opts?, idFactory?)` → ปฏิเสธ `{ ok: false, reason }` หากครบ `16` แทร็ก; ตั้ง `order_index = max + 1`, `muted = false`, `sync_locked = true`
     - `updateOverlayTrack(doc, trackId, patch)` (`name`, `default_target`, `muted`, `sync_locked`; ตรวจ `name.trim().length` ใน `1..120` และ normalize `TargetSelector`)
     - `reorderOverlayTrack(doc, trackId, targetIndex)` (จัดลำดับในรายการที่เรียงตาม `(order_index, id)` แล้ว normalize `order_index = 0..n-1` ให้ลำดับภาพและลำดับชนะของ compiler ตรงกันชัดเจน)
     - `deleteOverlayTrack(doc, trackId)`
   - **Overlay Clip Operations (`<= 128` / แทร็ก, `<= 512` รวม, `1..512` บีต):**
     - `addOverlayClip(doc, trackId, input, idFactory?)` (ใช้ `input.target ?? track.default_target`, normalize `TargetSelector` และ `WaveSpec` — เช่น `until_clip_end` บังคับ `hold_beats: null`, `fixed_beats` บังคับ `hold_beats` `1..64`; รัน `reconcileTrackContinuations`)
     - `updateOverlayClip(doc, trackId, clipId, patch)` (รองรับแก้ `start_beat`, `duration_beats`, `label`, `target`, `move`, `wave`, `is_continuation`; รัน `reconcileTrackContinuations`)
     - `moveOverlayClip(doc, trackId, clipId, nextStartBeat)` (clamp `>= 0` + reconcile)
     - `trimOverlayClip(doc, trackId, clipId, nextDurationBeats)` (clamp `1..512` + reconcile; ไม่แตะ `move`)
     - `trimOverlayClipLeft(doc, trackId, clipId, nextStartBeat)` (เลื่อนขอบซ้ายโดยคง `endBeat` เดิม, clamp `start_beat >= 0` และ `duration_beats` ใน `1..512` + reconcile; ไม่แตะ `move`)
     - `deleteOverlayClip(doc, trackId, clipId)` (+ reconcile)
     - `splitOverlayClipAtBeat(doc, trackId, clipId, splitBeat, idFactory?)`:
       - **ถ้า `clip.wave !== null`:** คืน `{ ok: false, reason: 'ไม่สามารถแบ่งครึ่งคลิปเวฟโดยตรงได้ กรุณาปรับขอบคลิป หรือกด "แตกเวฟเป็นคลิปแยก (Bake Wave)" ก่อน' }`
       - **ถ้า `clip.wave === null`:** ตรวจ `clip.start_beat < splitBeat < clip.start_beat + clip.duration_beats` และเพดานคลิป `128`/`512`; แบ่งเป็นครึ่งแรก (`id` เดิม, `duration = k`) และครึ่งหลัง (`id` ใหม่, `start_beat = splitBeat`, `duration = d - k`, `target` & `move` เดิม, `wave = null`, **`is_continuation = true`**)
   - **Bake Wave (`TIMELINE-SPEC.md` §4.2 #6):**
     - `bakeWaveOverlayClip(doc, trackId, clipId, ctx: { layout: CompilerLayout; zonesById?: Record<number, ZoneCellInput[]> }, idFactory?)`:
       - ตรวจว่าคลิปมี `wave !== null`; ใช้ `resolveOverlayTargetSeats` + `expandWaveGroups` จาก `timelineCompiler.ts`
       - ทิ้งกลุ่มว่างที่ `subStart >= subEnd` (ตรงตาม `ADR-019` Finding `#4`); หากไม่มีกลุ่มที่ใช้งานได้คืน `{ ok: false, reason }`
       - จัดกลุ่มย่อยลงแทร็กไม่ซ้อนทับด้วย **Greedy First-Fit Interval Packing** ตามลำดับ `(subStart, groupIndex)`:
         - Lane 0 ใช้แทร็กต้นทางที่ถอดคลิปเวฟออกแล้ว (ตรวจไม่ทับ `otherClips` เดิมบนแทร็กนั้น)
         - Lane `1..K-1` สร้างเป็น `OverlayTrack` ใหม่ (ชื่อ `${sourceTrack.name} (เวฟ ${laneIndex + 1})`, คง `muted` และ `sync_locked` ของแทร็กต้นทาง)
       - **ตรวจเพดานก่อนแก้เอกสาร:** หาก `doc.overlay_tracks.length + (K - 1) > 16`, หรือแทร็กใดเกิน `128` คลิป, หรือรวมเกิน `512` คลิป → คืน `{ ok: false, reason }` โดยไม่แตะ `doc`
       - **รักษาลำดับความสำคัญเทียบแทร็กอื่น:** เรียงแทร็กเดิมตาม `(order_index, id)`, แทรกแทร็กใหม่ `K-1` ตัวติดกับแทร็กต้นทาง, แล้ว re-index `order_index = 0, 1, 2, ...` (แทร็กที่ต่ำกว่ายังต่ำกว่าทุก lane ของเวฟ และแทร็กที่สูงกว่ายังสูงกว่าทุก lane ของเวฟ)
       - แต่ละคลิปที่แตกออกมาตั้ง `target: { type: 'seats', zone_id: null, seats: [...groupSeats] }`, `wave: null`, `is_continuation: false`
   - **Section Markers (`MAX_SECTIONS = 32`, `duration_beats: 1..1024`):**
     - `addSectionMarker(doc, input?, idFactory?)`, `updateSectionMarker`, `moveSectionMarker`, `trimSectionMarker`, `deleteSectionMarker`
   - **SavedPattern Snapshot & Copy-on-Apply (`TIMELINE-SPEC.md` §3):**
     - `createPatternFromBaseClip(doc, clipId, opts: { name: string; category?: string; kit?: Partial<CompilerEquipment> | null; validSeats?: ReadonlySet<string> }, idFactory?, nowIso?)`:
       - Snapshot สถานะ `base_held` ณ ท้าย `clipId` (ผ่าน `computeBaseHeldAfterClip` ด้วย `retrigger: false`) + `clip.targets`, กรองเฉพาะพิกัดใน `validSeats` เพื่อผ่าน backend `save_patterns` validation เสมอ
     - `applyPatternToBaseClip(doc, clipId, pattern, opts?: { mode?: 'replace' | 'merge'; validSeats?: ReadonlySet<string> })`:
       - Deep-clone `pattern.moves` และ `pattern.targets` (Copy-on-Apply สมบูรณ์; แก้/ลบแพทเทิร์นภายหลังไม่กระทบคลิป)
   - **Ripple Edit, Rolling Trim & Sync-Lock (`TIMELINE-SPEC.md` §5.6):**
     - `applyRippleToInterval(startBeat, durationBeats, rangeStart, pivotEnd, deltaBeats, maxDuration)`:
       - ตรงตามสูตร §5.6 ครบทั้ง 3 เคส: ก่อนช่วงแก้คงเดิม, หลังจุดอ้างอิง `$s \ge P$` เลื่อนเป็น `[s + Δ, e + Δ)`, คร่อมช่วงแก้ขยาย (`+Δ`, clamp `<= maxDuration`) หรือหดส่วนทับซ้อน `$r = \max(0, \min(e, P) - \max(s, P + \Delta))$` เหลือ `$d' = (e - s) - r$` เริ่มที่ `$s' = \min(s, P + \Delta) \ge 0$` (คืน `null` เมื่อ `$d' \le 0$`)
     - `applyRippleToSyncedTracks(doc, rangeStart, pivotEnd, deltaBeats, { rippleSections?: boolean })`:
       - กระทำเฉพาะ `lyric_blocks` เมื่อ `doc.lyric_sync_locked === true`, เฉพาะ `OverlayTrack` ที่ `track.sync_locked === true` (พร้อม `reconcileTrackContinuations`), และ `sections` เมื่อ `rippleSections !== false`
     - `rippleTrimBaseClip(doc, clipId, nextDurationBeats)`
     - `rippleAddBaseClip(doc, opts?, idFactory?)`
     - `rippleDeleteBaseClip(doc, clipId)`
     - `rollingTrimBaseClips(doc, leftClipId, deltaBeats)` (ปรับซ้าย `+Δ` ขวา `-Δ` โดย clamp ให้ทั้งสองฝั่งอยู่ใน `1..512`, `total_beats` คงเดิม, ไม่ขยับแทร็กอื่นใดๆ)
     - `setLyricSyncLocked(doc, locked)`

#### 4. Required Tests
- `frontend/src/__tests__/standStudioAdvancedOps.spec.ts` (คอมไพล์ตรวจสอบจริงผ่าน `compileTimeline`):
  1. **Overlay Temporary Restoration & `"สองมือ"`:** สร้าง overlay มือเดี่ยวทับฐาน `"สองมือ"` → คอมไพล์ยืนยันคืนค่า `"สองมือ"` อัตโนมัติหลังจบ overlay
  2. **Split `retrigger=True` Overlay (`is_continuation=True`) & Reconcile:** หั่นคลิป overlay ที่ `retrigger=true` → ครึ่งหลังได้ `is_continuation=true` และ `compileTimeline` ไม่ยิงท่าซ้ำที่รอยต่อ; จากนั้นย้าย/แก้ท่า/ลบครึ่งแรก → `is_continuation` ถูกล้างอัตโนมัติและ `compileTimeline` ไม่โยน `422`
  3. **Wave Split Rejection & Bake Wave Equivalence:**
     - `splitOverlayClipAtBeat` บนคลิปเวฟคืน `{ ok: false }` และไม่แก้ `doc`
     - `bakeWaveOverlayClip` บนเวฟ `until_clip_end`, `fixed_beats`, และ sparse `center_out` บน reversed layout: ยืนยันว่าจำนวนแทร็กน้อยที่สุด, ไม่มี `TRACK_OVERLAP`, **ผล `compileTimeline` (`cues` และ `frames`) ของเอกสารก่อนและหลัง Bake ตรงกัน 100%**, รักษาลำดับความสำคัญเทียบแทร็กบน/ล่าง, และปฏิเสธก่อนแก้เอกสารเมื่อจำนวนแทร็กจะเกิน `16`
  4. **Cross-Zone `HAND_CONFLICT` & Precedence Reorder:** สองแทร็กทับมือเดียวกันบนที่นั่งเดียวกัน → คอมไพล์แจ้ง `HAND_CONFLICT`; สลับลำดับแทร็ก (`reorderOverlayTrack`) → ผู้ชนะเปลี่ยนตาม `order_index`
  5. **Ripple Edit & Sync-Lock (`TIMELINE-SPEC.md` §5.6):**
     - ขยายคลิปฐาน (`+4`), หดคลิปฐาน (`-4`), แทรกคลิปฐานกลางเพลง (`+8`), ลบคลิปฐาน (`-8`)
     - ทดสอบครบทั้ง 3 ตำแหน่งบล็อก (ก่อนช่วงแก้ / หลังจุดอ้างอิง / คร่อมช่วงแก้ที่ถูกหดและที่ถูกลบเมื่อ `d' <= 0`)
     - ยืนยันแทร็กที่ `sync_locked: false` (รวม `lyric_sync_locked: false`) ไม่ขยับเลย
     - ยืนยันคลิป `is_continuation` ที่คลิปก่อนหน้าถูกลบโดย Ripple ถูกล้าง `is_continuation` สะอาด
  6. **Rolling Trim:** ลากขอบร่วม `+3`/`-3`, ทดสอบชนขอบ `1` บีตและ `512` บีต, ยืนยัน `total_beats` เท่าเดิมและไม่มีบล็อกบน Lyrics/Overlay/Sections ขยับ
  7. **Section Markers:** CRUD + cap `32` + ยืนยัน `compileTimeline` ให้ `cues`/`frames` เท่าเดิมเป๊ะ (non-slicing)
  8. **SavedPattern Copy-on-Apply:** สร้าง snapshot จากคิว (กรอง blocked seat ออก) → แปะลงคิวอื่นทั้งโหมด `replace` และ `merge` → แก้ object แพทเทิร์นหลังแปะแล้วยืนยันว่าคลิปไม่เปลี่ยนแปลง

#### 5. Verification Commands
```bash
cd frontend && npm run type-check && npm run lint && npm run test:unit -- standStudioAdvancedOps standStudioOps standTimelineCompiler
```

#### 6. Acceptance Criteria
- ทุกฟังก์ชันใน `studioAdvancedOps.ts` เป็น pure/immutable 100% และผ่าน unit + compiler-backed tests ครบทุกเคส (รวม Wave vs Baked-Wave `cues`/`frames` equivalence)
- ไม่มีกรณีที่ editor operation ทิ้ง `is_continuation=true` ผิดกฎไว้จน compiler โยน `422`

#### 7. Rollback Considerations
- ไฟล์ pure library ใหม่ยังไม่ผูกกับ composable/view ใดๆ — revert ได้อิสระ 100%

---

### Subphase 4C — Studio Editor Composable Upgrades (`useStudioEditor.ts`) (`✅ Complete`)

#### 1. Objective and Scope
ขยาย `useStudioEditor.ts` ให้รองรับ selection ทั้ง 4 ประเภท (Base / Lyric / Overlay / Section), Edit Mode (`normal` / `ripple` / `rolling`), Patterns Library + OCC `patterns_version` (+ safe `layout.updated_at` sync), และ Undo-wrapped actions ของ Phase 4 ทั้งหมด

#### 2. Affected Files
- `[MODIFY]` `frontend/src/composables/stand/useStudioEditor.ts`
- `[MODIFY]` `frontend/src/__tests__/standStudioEditor.spec.ts`

#### 3. Exact Changes
1. **Selection & Edit Mode State (`useStudioEditor.ts`):**
   - เพิ่ม reactive refs:
     - `selectedOverlayTrackId: Ref<string>`
     - `selectedOverlayClipId: Ref<string>`
     - `selectedSectionId: Ref<string>`
     - `editMode: Ref<'normal' | 'ripple' | 'rolling'>` (ค่าเริ่มต้น `'normal'`)
   - เพิ่ม computed helpers: `selectedOverlayTrack`, `selectedOverlayClip`, `selectedSection`
   - ปรับ `selectClip`, `selectLyricBlock`, `selectOverlayClip(trackId, clipId, seekToStart?)`, `selectSection(sectionId, seekToStart?)` ให้เคลียร์ selection ชนิดอื่นอย่างสม่ำเสมอ และปรับ `reconcileSelection()` ให้ตรวจครบทั้ง 4 ชนิดหลัง `undo`/`redo`/delete/bake/ripple
   - อัปเกรด `jumpToIssue(issue)`: หาก `issue.track_ids` ตรงกับ `OverlayTrack` ที่มีอยู่ ให้เลือก `OverlayClip` ที่ครอบ `issue.beat` บนแทร็กนั้นด้วย (เพื่อให้ผู้ใช้แก้ `HAND_CONFLICT` / `TRACK_OVERLAP` / `WAVE_TOO_SHORT` / `CLIP_OUT_OF_RANGE` ได้ทันที)
2. **Patterns Library & OCC (`patterns_version`) + ADR-019 Safe `layout_updated_at` Sync:**
   - เพิ่ม refs: `savedPatterns: Ref<SavedPattern[]>`, `patternsVersion: Ref<number>`, `patternsLoading: Ref<boolean>`, `patternsSaving: Ref<boolean>`, `patternsError: Ref<string>`
   - เพิ่ม `loadPatterns(layoutId: number)` (ผูกกับ `loadSeq` และ `ownerUserId` เพื่อทิ้ง stale response เมื่อเปลี่ยนเพลงหรือสลับบัญชีผู้ใช้)
   - เพิ่ม `savePatternFromClip(clipId, name, category)` / `deleteSavedPattern(patternId)` / `renameSavedPattern(patternId, name, category)`:
     - ตรวจ `canWrite`, `patternsSaving`, `MAX_SAVED_PATTERNS = 64`
     - เรียก `savePatterns(activeLayout.id, patternsVersion.value, nextPatterns)`
     - หากได้ `409 ERR-STAND-VERSION-CONFLICT`: เรียก `loadPatterns(activeLayout.id)` เพื่อดึงชุดล่าสุดและตั้ง `patternsError` แจ้งให้ลองใหม่
     - **Safe `layout.updated_at` sync:** เมื่อ `savePatterns` สำเร็จ เรียก `getLayout(activeLayout.id)` (ตรวจ `seq === loadSeq` และ `ownerUserId === options.userId()`):
       - เทียบเรขาคณิต/ทิศทาง/สไตล์ป้าย/`blocked_seats` ของ `freshLayout` กับ `layout.value` ปัจจุบัน (helper `isSameLayoutGeometry(a, b)`)
       - หากตรงกันทุกฟิลด์ → อัปเดต `layout.value = freshLayout` และหาก `reviewedRevisions.value !== null` อัปเดตเฉพาะ `reviewedRevisions.value.layoutUpdatedAt = freshLayout.updated_at` (ไม่แตะ `equipmentVersion`/`zonesVersion`)
       - หากเรขาคณิต/ป้าย/`blocked_seats` เปลี่ยนจริง (ถูกแก้จากเครื่องอื่นพร้อมกัน) → ตั้ง `reviewedRevisions.value = null` และแจ้ง `dependencyDriftNotice` ตาม `ADR-019` Finding `#8`
   - เพิ่ม `applyPatternToClip(clipId, pattern, mode?: 'replace' | 'merge')` (Copy-on-Apply ภายใต้ `applyMutation` = 1 Undo step)
3. **Undo-Wrapped Phase 4 Actions:**
   - ปรับ `trimClip`, `addClip`, `deleteClip`: เมื่อ `editMode.value === 'ripple'` เรียก `rippleTrimBaseClip` / `rippleAddBaseClip` / `rippleDeleteBaseClip`; มิฉะนั้นคงพฤติกรรม Phase 3 เดิมทุกประการ
   - เพิ่ม `rollingTrimClips(leftClipId, deltaBeats)` (1 Undo step; รองรับ drag transaction coalescing)
   - เพิ่ม `toggleLyricSyncLock()`, `addOverlayTrackAction`, `updateOverlayTrackAction`, `reorderOverlayTrackAction`, `deleteOverlayTrackAction`, `toggleOverlayTrackMute`, `toggleOverlayTrackSyncLock`
   - เพิ่ม `addOverlayClipAction`, `updateOverlayClipAction`, `moveOverlayClipAction`, `trimOverlayClipAction`, `trimOverlayClipLeftAction`, `deleteOverlayClipAction`, `splitOverlayClipAction`, `bakeWaveClipAction`, `createWaveClipAction` (สร้างแทร็กใหม่ + คลิปเวฟใน 1 Undo step)
   - เพิ่ม `addSectionAction`, `updateSectionAction`, `moveSectionAction`, `trimSectionAction`, `deleteSectionAction`
   - ล้าง state ใหม่ทั้งหมดใน `loadExistingSong`, `initNewSong`, และ watcher เปลี่ยนบัญชีผู้ใช้ (`options.userId`)

#### 4. Required Tests
- `frontend/src/__tests__/standStudioEditor.spec.ts`:
  - คงทุกเทสต์ Phase 3 เดิม (`13/13`) ให้ผ่านครบ
  - เพิ่มเทสต์ Phase 4:
    1. `createWaveClipAction` → `bakeWaveClipAction` → `undo()` คืนกลับเป็นคลิปเวฟเดิมใน 1 ขั้น และ `redo()` แตกกลับเป็นแทร็กไม่ซ้อนทับครบถ้วน
    2. `splitOverlayClipAction` บนคลิปปกติ (ตั้ง `is_continuation=true`) vs บนคลิปเวฟ (ปฏิเสธและแจ้ง `errorMsg` โดยไม่ทำสกปรก)
    3. `editMode = 'ripple'` (`trimClip` / `deleteClip`) เลื่อนแทร็กที่ `sync_locked=true`, ไม่แตะแทร็กที่ `sync_locked=false`, และ `undo()` กู้คลิปที่ถูกลบจากการหดกลับมาครบ; `rollingTrimClips` คง `totalBeats` เดิม
    4. `savedPatterns` lifecycle: load, `savePatternFromClip`, `applyPatternToClip` (Copy-on-Apply + Undo), `409 ERR-STAND-VERSION-CONFLICT` auto-reload, `layout.updated_at` sync ทำให้ `publishDraft()` ผ่านเมื่อเรขาคณิตไม่เปลี่ยน vs ล้าง `reviewedRevisions` และตั้ง `dependencyDriftNotice` เมื่อเรขาคณิตเปลี่ยนจริง, และทิ้งผลลัพธ์ in-flight เมื่อเปลี่ยนบัญชีผู้ใช้
    5. `jumpToIssue` บน `HAND_CONFLICT` เลือก `OverlayClip` ที่เกี่ยวข้อง + seek playhead + select seat

#### 5. Verification Commands
```bash
cd frontend && npm run type-check && npm run lint && npm run test:unit -- standStudioEditor standStudioAdvancedOps
```

#### 6. Acceptance Criteria
- `useStudioEditor` ผ่านเทสต์เดิม + ใหม่ 100% และรักษา 3-layer separation (`playheadBeat` ไม่ trigger `compileTimeline`)
- ไม่มี race condition เมื่อเปลี่ยนบัญชีผู้ใช้หรือเปลี่ยนเพลงระหว่าง `loadPatterns` / `savePatterns`

#### 7. Rollback Considerations
- ปรับเฉพาะ `useStudioEditor.ts` ด้วยเมธอด/state ที่เป็น additive ต่อสัญญา Phase 3 — revert ได้สะอาดไม่กระทบ Phase 3 MVP

---

### Subphase 4D — Wave Generator Modal (`StudioWaveModal.vue`) & Patterns Tab (`StudioAssetBin.vue`)

#### 1. Objective and Scope
สร้างหน้าต่าง **`⚡ Wave Generator`** (`StudioWaveModal.vue`) และเปิดแท็บ **`แพทเทิร์น`** (Copy-on-Apply Library) ใน `StudioAssetBin.vue` ภายใต้ธีม `.stand-studio-dark`

#### 2. Affected Files
- `[NEW]` `frontend/src/components/stand/studio/StudioWaveModal.vue`
- `[MODIFY]` `frontend/src/components/stand/studio/StudioAssetBin.vue`
- `[NEW]` `frontend/src/__tests__/standStudioWaveAndPatterns.spec.ts`

#### 3. Exact Changes
1. **`frontend/src/components/stand/studio/StudioWaveModal.vue`:**
   - Props: `open`, `layout`, `dashboard`, `overlayTracks`, `selectedSeats`, `playheadBeat`, `totalBeats`, `activePreset`, `readOnly`
   - Emits: `close`, `create-wave` (payload `{ trackId: string | null; newTrackName?: string; clip: Omit<OverlayClip, 'id' | 'is_continuation'> }`)
   - ฟอร์มครบตาม `WaveSpec` + `OverlayClip`:
     - เลือกแทร็กปลายทาง: แทร็กที่มีอยู่ หรือ `+ สร้างแทร็กใหม่` (แจ้งและปิดตัวเลือกสร้างใหม่เมื่อครบ `16` แทร็ก)
     - เลือกเป้าหมาย (`TargetSelector`): `ทั้งผัง (global)` / `โซน (zone)` / `ที่นั่งที่เลือก (seats)` (แสดงจำนวนที่นั่ง)
     - เลือกทิศทางเวฟ 6 แบบ (`ซ้าย → ขวา`, `ขวา → ซ้าย`, `ล่าง → บน`, `บน → ล่าง`, `กลางออกข้าง`, `ข้างเข้ากลาง`)
     - ตั้งค่าเวลา: `start_beat`, `duration_beats` (`1..512`), `step_beats` (`1..16`), `hold_mode` (`until_clip_end` | `fixed_beats`), `hold_beats` (`1..64` เฉพาะเมื่อ `fixed_beats`)
     - ตั้งค่าท่า (`hand`, `action`, `item`, `state`, `visible`, `retrigger`) โดย pre-fill จาก `activePreset`
   - **Live Wave Preview Box** (คำนวณจาก `resolveOverlayTargetSeats` + `expandWaveGroups`):
     - แสดงจำนวนที่นั่งใช้งานได้, จำนวนกลุ่มเวฟ `G`, ความยาวแนะนำขั้นต่ำ `minBeats`, และคำเตือน inline (`EMPTY_TARGET`, `WAVE_TOO_SHORT`, หรือทับคลิปเดิมบนแทร็กที่เลือก)
     - ปุ่มลัด "ปรับความยาวให้พอดีเวฟ" ตั้ง `duration_beats` เป็นค่าที่พอดีทุกกลุ่มในคลิกเดียว
   - `Esc` ปิดหน้าต่าง, `role="dialog"`, `aria-modal="true"`, ใช้เฉพาะ `--st-*` tokens
2. **`frontend/src/components/stand/studio/StudioAssetBin.vue`:**
   - เพิ่ม props: `patterns?: readonly SavedPattern[]`, `patternsLoading?: boolean`, `patternsSaving?: boolean`, `patternsError?: string`, `maxPatterns?: number` (default `64`)
   - เพิ่ม emits: `save-pattern` (`name, category`), `apply-pattern` (`pattern, mode: 'replace' | 'merge'`), `delete-pattern` (`patternId`), `reload-patterns`
   - เพิ่มแท็บที่ 4 **`แพทเทิร์น`** (`data-testid="asset-tab-patterns"`) แสดงจำนวน `(N)`
   - แยกสถานะ `patternsLoading` / `patternsError` (พร้อมปุ่ม `ลองโหลดใหม่`) / `empty` (`!loading && !error && patterns.length === 0`) อย่างเคร่งครัดตาม `docs/rules/frontend.md`
   - ฟอร์ม "บันทึกคิวปัจจุบันเป็นแพทเทิร์น" (`name` บังคับไม่ว่าง `<= 120` ตัวอักษร, `category` ไม่บังคับ, แสดงตัวนับ `N / 64`, ปิดปุ่มเมื่อ `readOnly || !hasSelectedClip || patternsSaving || patterns.length >= 64`)
   - การ์ดแต่ละแพทเทิร์น: ชื่อ, หมวดหมู่, ตัวอย่างจุดสีจาก `targets`/`moves`, จำนวนที่นั่ง, ปุ่ม **`ใช้แทนคิวนี้`** (`replace`), **`แปะทับ`** (`merge`), และปุ่ม **`ลบ`**
   - ลบข้อความ placeholder `"คลังแพทเทิร์นและท่าเวฟจะเปิดใช้งานใน Phase 4"` ออกจากบรรทัด 325 และ 331

#### 4. Required Tests
- `frontend/src/__tests__/standStudioWaveAndPatterns.spec.ts`:
  - `StudioWaveModal`:
    - แสดงจำนวนที่นั่ง/กลุ่มเวฟจาก `resolveOverlayTargetSeats` + `expandWaveGroups` ถูกต้องบนผัง reversed + sparse zone
    - สลับ `hold_mode` ระหว่าง `until_clip_end` (`hold_beats: null`) กับ `fixed_beats` (`hold_beats` `1..64`) และ emit payload ตรง `WaveSpec`
    - แจ้งเตือน inline เมื่อ `WAVE_TOO_SHORT` / `EMPTY_TARGET` และบล็อกสร้างแทร็กใหม่เมื่อครบ `16` แทร็ก
  - `StudioAssetBin` (Patterns tab):
    - แยกสถานะ loading / error (ไม่แสดงข้อความ "ว่าง" ตอน error!) / empty ชัดเจน
    - บันทึกแพทเทิร์นใหม่, กด `ใช้แทนคิวนี้` / `แปะทับ`, ลบแพทเทิร์น, และปิดปุ่มบันทึกเมื่อครบ `64` แพทเทิร์นหรือ `readOnly`

#### 5. Verification Commands
```bash
cd frontend && npm run type-check && npm run lint && npm run test:unit -- standStudioWaveAndPatterns standStudioPanels && npm run build
```

#### 6. Acceptance Criteria
- `StudioWaveModal.vue` และแท็บ `แพทเทิร์น` ผ่าน lint (`stand/no-pixel-imports`, `lint:colors`, `lint:palette`), type-check และ unit tests 100%
- ไม่มี placeholder copy ของ Phase 3 หลงเหลือใน `StudioAssetBin.vue`

#### 7. Rollback Considerations
- `StudioWaveModal.vue` เป็นไฟล์ใหม่ และ props ของ `StudioAssetBin.vue` เป็น optional ทั้งหมด — ไม่ทำลาย caller เดิม

---

### Subphase 4E — Interactive Multi-Track `StudioTimeline.vue` & Overlay/Section `StudioInspector.vue`

#### 1. Objective and Scope
อัปเกรด `StudioTimeline.vue` จาก Phase 3 MVP ให้รองรับ `sections`, `overlay_tracks` เต็มรูปแบบ (แทนที่แถบ read-only), `🔒 Sync-Lock`, `🔇 Mute`, `⚡ Wave`, และโหมด `ปกติ / Ripple / Rolling`, พร้อมขยาย `StudioInspector.vue` ให้แก้ไข `OverlayClip` (รวม `WaveSpec`, `Bake Wave`, `is_continuation`) และ `SongSectionMarker` ได้ครบถ้วน

#### 2. Affected Files
- `[MODIFY]` `frontend/src/components/stand/studio/StudioTimeline.vue`
- `[MODIFY]` `frontend/src/components/stand/studio/StudioInspector.vue`
- `[MODIFY]` `frontend/src/__tests__/standStudioPanels.spec.ts`

#### 3. Exact Changes
1. **`frontend/src/components/stand/studio/StudioTimeline.vue`:**
   - **Props เพิ่มเติม (backward-compatible ด้วย defaults):**
     - `selectedOverlayTrackId?: string`, `selectedOverlayClipId?: string`, `selectedSectionId?: string`, `editMode?: 'normal' | 'ripple' | 'rolling'`, `zones?: readonly DashboardZone[]`
   - **Emits เพิ่มเติม:**
     - `update:editMode`, `open-wave-modal`, `toggle-lyric-sync-lock`, `rolling-trim` (`leftClipId, deltaBeats`)
     - Overlay track: `add-overlay-track`, `reorder-overlay-track`, `toggle-overlay-mute`, `toggle-overlay-sync-lock`, `delete-overlay-track`
     - Overlay clip: `select-overlay-clip`, `add-overlay-clip`, `move-overlay-clip`, `trim-overlay-clip`, `trim-overlay-clip-left`, `split-overlay-clip`, `delete-overlay-clip`
     - Sections: `select-section`, `add-section`, `move-section`, `trim-section`, `delete-section`
   - **Toolbar:**
     - เพิ่มกลุ่มปุ่มโหมดตัดต่อ **`ปกติ` / `Ripple` / `Rolling`** (`data-testid="timeline-edit-mode-normal|ripple|rolling"`)
     - เพิ่มปุ่ม **`⚡ สร้างท่าเวฟ`** (`data-testid="timeline-open-wave-modal"`), **`+ แทร็กท่าเสริม`** (`data-testid="timeline-add-overlay-track"`), **`+ ท่อนเพลง`** (`data-testid="timeline-add-section"`)
     - ปุ่ม **`✂ แบ่งครึ่งที่หัวอ่าน`** ทำงานตาม item ที่เลือก: หากเลือก `OverlayClip` จะ emit `split-overlay-clip` (และถ้าเป็นคลิปเวฟแสดง `actionFeedback` แจ้งให้ใช้ Bake Wave แทน)
   - **Sections Lane** (แถวใหม่ใต้ Beat Ruler):
     - เรนเดอร์ `doc.sections` ตามสี `color_key` (`red`/`amber`/`blue`/`purple`/`slate` ด้วย token โทนมืด), คลิกเพื่อเลือก+กระโดดหัวอ่าน, ลากเพื่อย้าย, ลากขอบขวาเพื่อยืดหด (1 Undo transaction)
   - **Lyrics Track Header:**
     - เพิ่มปุ่ม `🔒 Sync-Lock` (`doc.lyric_sync_locked`, `data-testid="timeline-lyric-synclock"`)
   - **Main Track Rolling Trim Handles:**
     - เมื่อ `editMode === 'rolling'` แสดงจุดจับรอยต่อระหว่าง `clipRanges[i]` กับ `clipRanges[i+1]` (`data-testid="timeline-rolling-handle-${r.clip.id}"`) ลากซ้าย/ขวาเพื่อปรับ `+Δ/-Δ` โดยคงความยาวเพลงรวม
   - **Full Interactive `overlay_tracks` Lanes** (แทนที่ `timeline-overlay-readonly`):
     - แสดงทุกแทร็กเรียงตามลำดับความสำคัญ (แทร็กความสำคัญสูงอยู่บน พร้อมป้ายลำดับ `↑`/`↓` สลับ `order_index`), ปุ่ม `🔒 Sync-Lock`, `🔇 Mute`, `+ คลิป`, `ลบแทร็ก`, และจุดแดง/เหลืองเมื่อแทร็กมี issue (`HAND_CONFLICT`, `TRACK_OVERLAP`, `CLIP_OUT_OF_RANGE`, `WAVE_TOO_SHORT`)
     - แสดงทุก `OverlayClip` ด้วยป้าย `⚡` (wave), `↳` (continuation), ชื่อเป้าหมาย (ชื่อโซน/ทั้งผัง/จำนวนที่นั่ง), ขอบแดงเมื่อชนมือหรือซ้อนทับ, รองรับลากเลื่อน + ลากขอบซ้าย/ขวาเพื่อ trim
   - **Drag `pointercancel` Safety:** แยก `onWindowPointerCancel` ให้เรียก `cancel-transaction` เหมือนกด `Esc` (ปิด deferred item จาก Phase 3 §9/§10 อย่างสะอาด)
   - รักษา Playhead `transform: translate3d(...)` 60fps บนทุกแถว (รวม Sections และ Overlay lanes)
2. **`frontend/src/components/stand/studio/StudioInspector.vue`:**
   - **Props เพิ่มเติม (optional):** `selectedOverlayTrack?: OverlayTrack | null`, `selectedOverlayClip?: OverlayClip | null`, `selectedSection?: SongSectionMarker | null`, `overlayTrackCount?: number`
   - **Emits เพิ่มเติม:** `update-overlay-track`, `update-overlay-clip`, `split-overlay-clip`, `bake-wave-clip`, `delete-overlay-clip`, `clear-overlay-selection`, `update-section`, `delete-section`, `clear-section-selection`, `save-clip-as-pattern`
   - **โหมด Overlay Clip Inspector (`data-testid="inspector-overlay-form"`):**
     - แก้ไข `label`, `start_beat`, `duration_beats`, `target` (`global` / `zone` / `seats` พร้อมปุ่ม `ใช้ที่นั่งที่เลือกบนผัง`), `move` (`hand`/`action`/`item`/`state`/`appearance`/`visible`/`retrigger`)
     - แสดงป้าย `คลิปต่อเนื่อง (is_continuation)` พร้อมปุ่ม `ยกเลิกสถานะต่อเนื่อง` เมื่อ `is_continuation === true`
     - สวิตช์เปิด/ปิดโหมดเวฟ + ฟอร์ม `WaveSpec` (`direction`, `step_beats`, `hold_mode`, `hold_beats`)
     - ปุ่ม **`⚡ แตกเวฟเป็นคลิปแยก (Bake Wave)`** (`data-testid="inspector-bake-wave"`, แสดงเมื่อ `wave !== null`), ปุ่ม **`✂ แบ่งครึ่ง`** (แสดงเหตุผลและปิดใช้งานเมื่อ `wave !== null`), และปุ่ม **`ลบคลิปเสริม`**
     - แผงแก้ชื่อแทร็ก / `muted` / `sync_locked` ของแทร็กที่คลิปนี้อยู่
   - **โหมด Section Marker Inspector (`data-testid="inspector-section-form"`):**
     - แก้ไข `label`, `start_beat`, `duration_beats` (`1..1024`), `color_key` (`red`/`amber`/`blue`/`purple`/`slate`), และปุ่ม **`ลบมาร์กเกอร์ท่อนเพลง`**
   - **โหมด BaseStateClip Inspector:** เพิ่มปุ่มลัด **`บันทึกเป็นแพทเทิร์น`** (`data-testid="inspector-save-pattern"`)
   - **Issues Section:** แสดงชื่อแทร็กที่เกี่ยวข้องบนการ์ด issue เมื่อมี `track_ids` (เช่น `HAND_CONFLICT` แสดงแทร็กที่ชนกันชัดเจน)

#### 4. Required Tests
- `frontend/src/__tests__/standStudioPanels.spec.ts`:
  - อัปเดตเทสต์ overlay ของ Phase 3 ให้ตรวจการเรนเดอร์แทร็ก `overlay_tracks` จริง (ชื่อแทร็ก, Mute, Sync-Lock, คลิปเวฟ `⚡`, คลิป continuation `↳`, ปุ่มเพิ่มแทร็ก/เพิ่มคลิป, การลากเลื่อน/trim คลิปเสริม + `Esc` และ `pointercancel` ยกเลิก transaction)
  - ทดสอบปุ่ม `✂` ขณะเลือกคลิปเวฟ → แสดงข้อความปฏิเสธภาษาไทยใน `timeline-action-feedback` และไม่ emit split
  - ทดสอบโหมด `Rolling` ลาก `timeline-rolling-handle-*` emit `rolling-trim` ใน transaction เดียว
  - ทดสอบแถว `Sections` และการคลิก/แก้ไข/ลบใน `StudioInspector`
  - ทดสอบ `StudioInspector` โหมด `OverlayClip` (รวมปุ่ม `inspector-bake-wave`, `is_continuation`, และ `readOnly` ล็อกครบทุกช่อง)

#### 5. Verification Commands
```bash
cd frontend && npm run type-check && npm run lint && npm run test:unit -- standStudioPanels standStudioWaveAndPatterns && npm run build
```

#### 6. Acceptance Criteria
- `StudioTimeline.vue` และ `StudioInspector.vue` แสดงและแก้ไข primitives ครบทั้ง 4 ชนิด (`BaseStateClip`, `LyricTimelineBlock`, `OverlayTrack`/`OverlayClip` + `WaveSpec`, `SongSectionMarker`)
- Playhead ทุกแถวใช้ `transform: translate3d(...)` เท่านั้น (ไม่มี inline `left`)
- `pointercancel` และ `Esc` ยกเลิก drag transaction โดยไม่ทิ้ง state ค้าง

#### 7. Rollback Considerations
- การเปลี่ยน `StudioTimeline.vue` และ `StudioInspector.vue` จำกัดในโฟลเดอร์ `components/stand/studio/` เท่านั้น ไม่กระทบ `LegacyCueSheetDrawer` หรือหน้าจัดการเดิม

---

### Subphase 4F — `StandStudioView.vue` Integration + Mocked & Real-Backend Playwright E2E Gates

#### 1. Objective and Scope
เชื่อมต่อองค์ประกอบ Phase 4 ทั้งหมดเข้ากับ `StandStudioView.vue` และยืนยัน end-to-end ครบทั้ง Unit (`standStudioView.spec.ts`), Mocked Playwright E2E (`stand-review.spec.ts`) และ Real-Backend Playwright E2E (`stand-real-backend.spec.ts` บน FastAPI `031` + PostgreSQL)

#### 2. Affected Files
- `[MODIFY]` `frontend/src/views/stand/StandStudioView.vue`
- `[MODIFY]` `frontend/src/__tests__/standStudioView.spec.ts`
- `[MODIFY]` `frontend/e2e/stand-review.spec.ts`
- `[MODIFY]` `frontend/e2e/stand-real-backend.spec.ts`

#### 3. Exact Changes
1. **`frontend/src/views/stand/StandStudioView.vue`:**
   - นำเข้าและ mount `StudioWaveModal.vue` (`waveModalOpen` ref; `Esc` ปิด modal ก่อนปิด drawer)
   - เรียก `editor.loadPatterns(activeLayout.id)` ระหว่าง `bootStudio` (non-blocking — ถ้าโหลดแพทเทิร์นไม่สำเร็จแสดง error ในแท็บแพทเทิร์นโดยไม่บล็อกการแก้เพลง)
   - เชื่อม props & events ของ:
     - `StudioAssetBin`: `patterns`, `patternsLoading`, `patternsSaving`, `patternsError`, `@save-pattern`, `@apply-pattern`, `@delete-pattern`, `@reload-patterns`
     - `StudioInspector`: `selectedOverlayTrack`, `selectedOverlayClip`, `selectedSection`, `overlayTrackCount`, `@update-overlay-track`, `@update-overlay-clip`, `@split-overlay-clip`, `@bake-wave-clip`, `@delete-overlay-clip`, `@update-section`, `@delete-section`, `@save-clip-as-pattern`
     - `StudioTimeline`: `selectedOverlayTrackId`, `selectedOverlayClipId`, `selectedSectionId`, `editMode`, `zones`, `@open-wave-modal`, `@toggle-lyric-sync-lock`, `@rolling-trim`, และ overlay/section events ทั้งหมด
   - ยืนยัน `onKeyDown` ไม่ intercept ปุ่มลัด (`Space`, `J/K/L`, `[`/`]`) ขณะ focus อยู่ใน input ของ `StudioWaveModal` หรือฟอร์มแพทเทิร์น
   - รักษา dirty leave guards (`onBeforeRouteLeave` + `beforeunload`) และ account-switch invalidation ครบถ้วน
2. **`frontend/src/__tests__/standStudioView.spec.ts`:**
   - เพิ่ม mock `fetchPatterns` / `savePatterns` และ `getLayout` ใน setup เดิมเพื่อให้เทสต์ Phase 3 (`8/8`) ผ่าน 100%
   - เพิ่ม integration tests Phase 4:
     - เปิด `StudioWaveModal` สร้างคลิปเวฟ → กด **Bake Wave** → ยืนยันแทร็กใหม่ถูกสร้างและ undo ได้
     - บันทึกแพทเทิร์น (`savePatterns`) และกด Copy-on-Apply ลงคิว → ยืนยัน `doc` dirty และพร้อมบันทึก
     - เพิ่ม Section Marker + สลับโหมด `Ripple` / `Rolling`
3. **`frontend/e2e/stand-review.spec.ts`:**
   - เพิ่ม route mock `**/stand/layouts/*/patterns` ให้เทสต์ Studio Phase 3 เดิม (`14/14` ผ่านครบ)
   - เพิ่ม mocked Phase 4 E2E tests (3 scenarios):
     1. **Wave Generator → Blocked Wave Split → Bake Wave → Split Continuation (`retrigger=true`) → Save:** ตรวจ payload `PUT /songs/{id}` ว่ามี `overlay_tracks` ที่แตกเวฟแล้วไม่มี overlap และคลิปหลังหั่นมี `is_continuation: true`
     2. **Cross-Zone `HAND_CONFLICT` Blocks Publish Until Resolved:** เพิ่มสองแทร็กชนมือเดียวกันบนที่นั่งเดียวกัน → ตรวจ `inspector-error-count` แสดงข้อผิดพลาดและ `studio-publish-btn` ถูกปิด → แก้ชนกัน (สลับมือหรือปิดเสียงแทร็ก) → `studio-publish-btn` เปิดใช้งานได้
     3. **Patterns Library (OCC `patterns_version`) + Copy-on-Apply + Sections + Ripple/Rolling Trim:** สร้างแพทเทิร์น (`PUT /patterns`), แปะลงคิวแบบ Copy-on-Apply, เพิ่มมาร์กเกอร์ท่อนเพลง, และยืดคิวในโหมด Ripple แล้วตรวจว่าบล็อกบนแทร็ก `sync_locked` เลื่อนตาม
4. **`frontend/e2e/stand-real-backend.spec.ts`:**
   - คง 2 เทสต์เดิม (Phase 1–2 compatibility + Phase 3 Gate A & B) ครบถ้วน
   - เพิ่ม **Phase 4 Real-Backend Advanced Studio Gate** (รันจริงกับ FastAPI `031` + PostgreSQL + `STAND_STUDIO_V1_WRITES_ENABLED=true`):
     - สร้าง layout `2×3` + อุปกรณ์ + โซน + ผูกนักเรียนที่ `0,0` และ `0,2` + เปิด `rehearsal`
     - เปิดเพลงใน Studio → ใส่ท่าคิว 1 → บันทึกเป็น **SavedPattern** (`PUT /layouts/{layout}/patterns`, ยืนยัน `patterns_version` เพิ่มเป็น `2`) → เพิ่มคิว 2 แล้ว **Copy-on-Apply** แพทเทิร์นลงคิว 2
     - เปิด **`⚡ Wave Generator`** สร้างเวฟ `left_to_right` (`step_beats=1`, `hold_mode='fixed_beats'`, `hold_beats=2`) → กด **Bake Wave** ลงแทร็กไม่ซ้อนทับ → เพิ่ม **Section Marker** (`Intro`) → ปรับความยาวในโหมด **Ripple** (ตรวจ `sync_locked` เลื่อนตาม)
     - กด **Save** (`PUT /songs/{id}` `200 OK`) และกด **Publish** (`POST /songs/{id}/publish` **`200 OK` โดยไม่ติด `409` แม้เพิ่งบันทึกแพทเทิร์น!**)
     - เปิด **`SeatReview` (`/stand/e/{slug}`)** ด้วยบัญชีนักเรียนจริง → ยืนยันเห็นคิวที่คอมไพล์จากแพทเทิร์นและเวฟที่แตกแล้วตรงตามที่นั่งจริง

#### 4. Required Tests
- `frontend/src/__tests__/standStudioView.spec.ts` (Phase 3 + Phase 4 tests)
- `frontend/e2e/stand-review.spec.ts` (Phase 1–3 + Phase 4 mocked E2E tests)
- `frontend/e2e/stand-real-backend.spec.ts` (Phase 1–3 + Phase 4 real-backend browser gate)

#### 5. Verification Commands
```bash
cd frontend && npm run type-check && npm run lint && npm run test:unit -- standStudioView && npm run build && npm run test:e2e -- stand-review.spec.ts
```

#### 6. Acceptance Criteria
- `StandStudioView` ทำงานครบทุกฟีเจอร์ Phase 4 ภายใต้ `.stand-root .stand-studio-dark` โดยไม่มี Pixel import หรือ CSS token รั่วไหล
- Real-Backend E2E พิสูจน์การทำงานร่วมกับ FastAPI `031` + PostgreSQL จริงครบทั้ง Patterns OCC, Wave Bake, Sections, Ripple, Save, Publish และ Student `SeatReview`

#### 7. Rollback Considerations
- หากพบปัญหาใน `StandStudioView` สามารถ revert commit Phase 4 กลับไปยัง Phase 3 (`d79d93c`) ได้ทันทีโดยไม่กระทบ DB หรือเพลงที่บันทึกไว้แล้ว (เพราะ Phase 3 `studioOps.ts` รักษา `overlay_tracks`, `sections`, `lyric_sync_locked` แบบ lossless อยู่แล้ว!)

---

### Subphase 4G — Final Verification Sweep & Canonical Doc-Sync

#### 1. Objective and Scope
รันชุดตรวจสอบบังคับทั้งหมด (Frontend 4 Gates + Mocked E2E + Full Repo E2E + Real-Backend Gate + Backend Pytest Regression), ตรวจความสะอาดของ diff และอัปเดตสถานะเอกสาร canonical ตาม `implementation/README.md` §3.3

#### 2. Affected Files
- `[MODIFY]` `docs/5-cheer-stand/ROADMAP.md`
- `[MODIFY]` `docs/5-cheer-stand/README.md`
- `[MODIFY]` `docs/5-cheer-stand/UI-SPEC.md`
- `[MODIFY]` `docs/5-cheer-stand/ARCHITECTURE.md`
- `[MODIFY]` `docs/5-cheer-stand/TIMELINE-SPEC.md`
- `[MODIFY]` `docs/5-cheer-stand/implementation/README.md`
- `[MODIFY]` `docs/5-cheer-stand/implementation/phase-4-advanced-studio.md` (บันทึกผล verification log)

#### 3. Exact Verification Commands (Mandatory Phase 4 Exit Gate)
```bash
# 1. Frontend 4 Mandatory Gates + Stand E2E (ROADMAP.md Phase 4 Gate)
(cd frontend && npm run type-check && npm run lint && npm run test:unit && npm run build && npm run test:e2e -- stand-review.spec.ts)

# 2. Full Frontend Mocked E2E Regression (zero Pixel regressions)
(cd frontend && npm run test:e2e)

# 3. Backend Compiler (18/18 Golden Parity), Rehearsal & Boundary Regression (ROADMAP.md Phase 4 Gate)
docker compose -f docker-compose.test.yml up -d test_db test_redis
docker compose -f docker-compose.test.yml run --rm test_runner pytest \
  tests/test_stand_timeline_compiler.py tests/test_stand_rehearsal.py tests/test_stand_boundary.py

# 4. Real-Backend Phase 4 Browser Gate (live FastAPI 031 + disposable PostgreSQL + STAND_STUDIO_V1_WRITES_ENABLED=true)
#    cd frontend && STAND_REAL_BACKEND_URL=http://localhost:8000 STAND_E2E_HEAD_USER_ID=... STAND_E2E_STUDENT_USER_ID=... STAND_E2E_SECOND_STUDENT_USER_ID=... npx playwright test e2e/stand-real-backend.spec.ts

# 5. Diff hygiene check
git diff HEAD --stat && git diff HEAD --check && git ls-files --others --exclude-standard
```

#### 4. Acceptance Criteria
- ทุกคำสั่งด้านบนผ่าน 100% (0 type errors, 0 lint errors, 0 failed unit/E2E/pytest tests)
- `git diff --stat` มีเฉพาะไฟล์ในรายการ §5.2 (`0` backend production files, `0` migrations, `0` Pixel domain files)
- Doc-Sync Checklist ใน `implementation/README.md` §3.3 ครบถ้วนทุกข้อ

---

## 7. Continuity & Rollback Considerations

1. **Permanent Legacy Continuity Fallback (`ADR-019` Findings `#6` & `#16`):**
   - Real-backend continuity gate ครอบคลุมทั้งการแปลงเพลง Legacy และ `LegacyCueSheetDrawer.vue` สำหรับเพลงเกินเพดาน NLE. ดูผลรันล่าสุดใน §10.2.
2. **Backend & Rollout Flag Compatibility (`ARCHITECTURE.md` §10):**
   - Phase 4 ไม่แก้ backend production code หรือ DB migration
   - หาก `STAND_STUDIO_V1_WRITES_ENABLED=false` ในช่วง Expand ของ Phase 1:
     - การบันทึกเพลง (`PUT /songs/{id}`) หรือบันทึกแพทเทิร์น (`PUT /patterns`) จะได้รับ `503 ERR-STAND-V1-WRITES-DISABLED` ซึ่ง UI แสดงข้อความสุภาพโดยไม่ลบ local crash-recovery draft และไม่ทำลาย state ปัจจุบัน
3. **Frontend Rollback Compatibility:**
   - Phase 3 (`d79d93c`) ใช้ `TimelineSourceDoc v1` และคง `overlay_tracks`, `sections` และ `lyric_sync_locked` เมื่อแก้ร่าง. หลักฐานนี้มาจากการตรวจโค้ดเทียบกับ revision ฐาน. การทดสอบ rollback ด้วย bundle Phase 3 ยังไม่ได้รัน.
4. **Stop Conditions ระหว่างลงมือทำ:**
   - หากพบว่า `timelineCompiler.ts` และ `timeline_compiler.py` ให้ผลต่างกันในกรณีขอบใดของ Phase 4 หรือพบ defect ใน `backend/services/stand/rehearsal_service.py` (เช่น `save_patterns` / `save_song` / `publish_song`) → **หยุดและแจ้งผู้ดูแลเพื่อขออนุมัติก่อนแก้ไขฝั่ง backend** (ห้ามแก้ backend นอกแผนโดยพลการ)

---

## 8. Execution Progress Log

### Subphase 4A — Verified (`✅ Complete`)
- **Files changed:**
  - `frontend/src/lib/stand/timelineCompiler.ts` — extracted `resolveOverlayTargetSeatsInternal` (used by `compileTimeline` with zero compilation behavior change), exported pure read-only `resolveOverlayTargetSeats(target, layout, zonesById?)` and `expandWaveGroups(clip, targetSeats, layout)` (returning `[]` on empty `targetSeats` while reusing exact integer rank and dense sparse grouping logic).
  - `frontend/src/services/stand/rehearsal.ts` — added `SavedPattern`, `PatternsResponse`, `fetchPatterns(layoutId)`, and `savePatterns(layoutId, version, patterns)` matching `GET/PUT /api/v1/stand/layouts/{layout}/patterns`.
  - `frontend/src/__tests__/standTimelineCompiler.spec.ts` — preserved all `18/18` shared golden fixtures and added 4 unit tests covering canonical Phase 4 limits (`16`/`128`/`512`/`32`/`64`), `resolveOverlayTargetSeats` (`global`/`zone`/`seats` + blocked/out-of-bounds/dedup filtering), `expandWaveGroups` (all 6 directions, `until_clip_end`/`fixed_beats`, standard & reversed layouts, sparse dense grouping, empty target guard), and `fetchPatterns`/`savePatterns` endpoint/payload contracts.
- **Verification results:**
  - Baseline 4-gate check: `cd frontend && npm run type-check && npm run lint && npm run test:unit && npm run build` → passed (`34` test files / `394` tests, `0` errors, `vite build` `6.90s`).
  - Subphase 4A gate: `cd frontend && npm run type-check && npm run lint && npm run test:unit -- standTimelineCompiler && npm run build` → `vue-tsc` `0` errors, `oxlint` `0` warnings / `0` errors (`215` files), `eslint` `0` errors (`1` pre-existing `playwright/no-skipped-test` warning in `e2e/stand-real-backend.spec.ts:12`), `lint:colors` (`198` files) & `lint:palette` (`197` files) passed, Vitest `standTimelineCompiler.spec.ts` **`34/34`** passed (`18/18` golden fixtures + `16` unit tests), `vite build` passed (`6.28s`).
  - Full unit suite + diff hygiene: `cd frontend && npm run test:unit && cd .. && git diff --check` → **`34` test files / `398` tests passed** (`+4` net new tests), `git diff --check` clean.

### Subphase 4B — Verified (`✅ Complete`)
- **Files created:**
  - `frontend/src/lib/stand/studioAdvancedOps.ts` — Pure immutable Phase 4 NLE operations: `reconcileTrackContinuations`, overlay track CRUD & precedence reorder (`addOverlayTrack`, `updateOverlayTrack`, `reorderOverlayTrack`, `deleteOverlayTrack`, `<= 16`), overlay clip CRUD/drag/left-right trim/split (`addOverlayClip`, `updateOverlayClip`, `moveOverlayClip`, `trimOverlayClip`, `trimOverlayClipLeft`, `deleteOverlayClip`, `splitOverlayClipAtBeat` blocking Wave clips and setting `is_continuation=true` on non-wave splits), `bakeWaveOverlayClip` (greedy first-fit non-overlapping lane packing `<= 16` tracks / `<= 128` clips per track / `<= 512` total with precedence re-indexing and exact compile parity), section marker CRUD (`<= 32`, `1..1024` beats), `createPatternFromBaseClip` / `applyPatternToBaseClip` (active-seat filtered Copy-on-Apply snapshot in `replace`/`merge` modes), and exact `TIMELINE-SPEC.md` §5.6 Ripple Edit (`applyRippleToInterval`, `applyRippleToSyncedTracks`, `rippleTrimBaseClip`, `rippleAddBaseClip`, `rippleDeleteBaseClip`, `setLyricSyncLocked`) & Rolling Trim (`rollingTrimBaseClips`).
  - `frontend/src/__tests__/standStudioAdvancedOps.spec.ts` — 8 compiler-backed unit tests verifying temporary single-hand overlay over `"สองมือ"` restoration, `retrigger=true` overlay split (`is_continuation=true` zero double-fire + automatic continuation reconciliation across move/trim/edit/delete), Wave split rejection & `bakeWaveOverlayClip` exact `compileTimeline` `cues`/`frames` equivalence + precedence preservation + `> 16` track rejection, cross-zone `HAND_CONFLICT` + precedence reorder, exact Ripple Edit 3-case interval math + `sync_locked=false` immunity + continuation cleanup, Rolling Trim `total_beats` invariance & clamping, `32`-section cap & non-slicing invariance, and `SavedPattern` active-seat filtering + Copy-on-Apply independence.
- **Docs updated:**
  - `docs/5-cheer-stand/ARCHITECTURE.md` (§2.2) — listed `lib/stand/studioAdvancedOps.ts`.
- **Verification results:**
  - Subphase 4B gate: `cd frontend && npm run type-check && npm run lint && npm run test:unit -- standStudioAdvancedOps standStudioOps standTimelineCompiler && npm run build` → `vue-tsc` `0` errors, `oxlint` `0` warnings / `0` errors (`217` files), `eslint` (`stand/no-pixel-imports`) `0` errors (`1` pre-existing `playwright/no-skipped-test` warning in `e2e/stand-real-backend.spec.ts:12`), `lint:colors` (`200` files) & `lint:palette` (`199` files) passed, Vitest `standStudioAdvancedOps.spec.ts` (`8/8`) + `standStudioOps.spec.ts` (`9/9`) + `standTimelineCompiler.spec.ts` (`34/34`) = **`51/51`** passed, `vite build` passed (`6.81s`).
  - Full unit suite + diff hygiene: `cd frontend && npm run test:unit && cd .. && git diff --check` → **`35` test files / `406` tests passed** (`+8` net new tests), `git diff --check` clean.

### Subphase 4C — Verified (`✅ Complete`)
- **Files modified:**
  - `frontend/src/composables/stand/useStudioEditor.ts` — added 4-type mutually exclusive timeline selection (`selectedClipId`, `selectedLyricBlockId`, `selectedOverlayTrackId`/`selectedOverlayClipId`, `selectedSectionId` + computed getters & `reconcileSelection`), `editMode` (`normal` / `ripple` / `rolling`), Ripple-aware `addClip`/`trimClip`/`deleteClip` + `rollingTrimClips` + `toggleLyricSyncLock`, Undo-wrapped overlay track/clip/wave/Bake Wave/section actions (including single-step `createWaveClipAction` and `bakeWaveClipAction`), `savedPatterns` OCC lifecycle (`loadPatterns`, `savePatternFromClip`, `renameSavedPattern`, `deleteSavedPattern`, `applyPatternToClip`) with separate `patternsLoadSeq`/`patternsSaveSeq` counters, `409 ERR-STAND-VERSION-CONFLICT` auto-reload preserving error text, ADR-019 Finding `#8` safe `layout.updated_at` sync vs concurrent geometry drift invalidation, account-switch cancellation, and overlay-aware `jumpToIssue`.
  - `frontend/src/__tests__/standStudioEditor.spec.ts` — preserved all `13/13` Phase 3 tests and added 5 Phase 4 tests (`18/18` total) covering single-step Wave creation + Bake Wave Undo/Redo, non-wave continuation split + section CRUD, Ripple Edit + Sync-Lock + Rolling Trim, `savedPatterns` OCC / Copy-on-Apply / safe `layout.updated_at` sync vs geometry drift / account-switch invalidation, and `jumpToIssue` on `HAND_CONFLICT`.
- **Docs updated:**
  - `docs/5-cheer-stand/ARCHITECTURE.md` (§2.2) — updated `composables/stand/useStudioEditor.ts` entry for Phase 4C.
- **Verification results:**
  - Subphase 4C gate: `cd frontend && npm run type-check && npm run lint && npm run test:unit -- standStudioEditor standStudioAdvancedOps && npm run build` → `vue-tsc` `0` errors, `oxlint` `0/0` (`217` files), `eslint` (`stand/no-pixel-imports`) `0` errors (`1` pre-existing `.skip()` warning in `e2e/stand-real-backend.spec.ts:12`), `lint:colors` (`200` files) & `lint:palette` (`199` files) passed, Vitest `standStudioEditor.spec.ts` (`18/18`) + `standStudioAdvancedOps.spec.ts` (`8/8`) = **`26/26`** passed, `vite build` passed (`7.39s`).
  - Full unit suite + diff hygiene: `cd frontend && npm run test:unit && cd .. && git diff --check` → **`35` test files / `411` tests passed** (`+5` net new tests), `git diff --check` clean.

### Subphase 4D — Verified (`✅ Complete`)
- **Files created/modified:**
  - `frontend/src/components/stand/studio/StudioWaveModal.vue` — Accessible `.stand-studio-dark` Wave Generator modal supporting all 6 `WaveDirection` options, `TargetSelector` (`global`/`zone`/`seats`), `start_beat`/`duration_beats`/`step_beats`/`hold_mode`/`hold_beats`, `Move` authoring pre-filled from `activePreset`, live compiler-exact preview via `resolveOverlayTargetSeats` + `expandWaveGroups`, inline warnings (`EMPTY_TARGET`, `WAVE_TOO_SHORT`, `TRACK_OVERLAP`, `16`-track cap), fit-duration shortcut, and `Esc` close.
  - `frontend/src/components/stand/studio/StudioAssetBin.vue` — Added 4th tab **`แพทเทิร์น`** (`data-testid="asset-tab-patterns"`) with `N / 64` save form, separate loading/error/empty states, search filter, Copy-on-Apply (`replace` & `merge`), delete, `openPatternsTab` expose, and removed Phase 3 placeholder copy.
  - `frontend/src/__tests__/standStudioWaveAndPatterns.spec.ts` — 4 unit tests covering `StudioWaveModal` live preview / warnings / `create-wave` payload and `StudioAssetBin` Patterns tab save / Copy-on-Apply / loading-error-empty states / `readOnly`.
- **Verification results:**
  - Subphase 4D gate: `cd frontend && npm run type-check && npm run lint && npm run test:unit -- standStudioWaveAndPatterns standStudioPanels && npm run build` → `vue-tsc` `0` errors, `lint` `0` errors (`1` pre-existing `.skip()` warning in `stand-real-backend.spec.ts:12`), Vitest **`12/12`** passed, `vite build` passed (`7.31s`).

### Subphase 4E — Verified (`✅ Complete`)
- **Files modified:**
  - `frontend/src/components/stand/studio/StudioTimeline.vue` — Replaced Phase 3 `timeline-overlay-readonly` placeholder with full interactive `overlay_tracks` lanes (descending precedence with `↑`/`↓`, `🔒 Sync-Lock`, `🔇 Mute`, `+`/`×`, `⚡`/`↳` badges, left/right trim & move drag), added `Sections` lane, added `ปกติ`/`Ripple`/`Rolling` edit mode toolbar (`aria-pressed`) + `⚡ สร้างท่าเวฟ` / `+ แทร็กเสริม` / `+ ท่อนเพลง`, added `🔒 Sync-Lock` on Lyrics track, added Rolling Trim boundary handles (`timeline-rolling-handle-*`), context-aware `✂` split (blocking Wave split with Thai feedback), and fixed `pointercancel` to cancel drag transactions.
  - `frontend/src/components/stand/studio/StudioInspector.vue` — Added `OverlayClip`/Wave/Bake Wave/Continuation inspector (`data-testid="inspector-overlay-form"`), `SongSectionMarker` inspector (`data-testid="inspector-section-form"`), `+ บันทึกแพทเทิร์น` shortcut on `BaseStateClip` header, and human-readable track names on Issue cards.
  - `frontend/src/__tests__/standStudioPanels.spec.ts` — Replaced read-only overlay assertion with full interactive overlay/Wave-split-block/`pointercancel`/Rolling/Sections test + `StudioInspector` Overlay/Bake Wave/Continuation/Section test (`9/9` passed).
- **Verification results:**
  - Subphase 4E gate: `cd frontend && npm run type-check && npm run lint && npm run test:unit -- standStudioPanels standStudioWaveAndPatterns && npm run build` → `vue-tsc` `0` errors, `lint` `0` errors, Vitest `standStudioWaveAndPatterns` (`4/4`) + `standStudioPanels` (`9/9`) = **`13/13`** passed, `vite build` passed (`6.63s`).

### Subphase 4F — Verified (`✅ Complete`)
- **Files modified:**
  - `frontend/src/views/stand/StandStudioView.vue` — Mounted `StudioWaveModal.vue` (`Esc` priority), called non-blocking `editor.loadPatterns(activeLayout.id)` on boot, wired all Phase 4 props/events across `StudioAssetBin`, `StudioInspector`, and `StudioTimeline`, and reset `waveModalOpen` on account switch.
  - `frontend/src/composables/stand/useStudioEditor.ts` — Made `updateClipMeta` respect `editMode === 'ripple'` when `duration_beats` changes (so numeric duration edits in Inspector / Quick Step Table behave consistently with timeline trim).
  - `frontend/src/__tests__/standStudioView.spec.ts` — Preserved all `8/8` Phase 3 tests and added 3 Phase 4 integration tests (`11/11` passed): Wave Modal → Bake Wave → 1-step Undo; SavedPattern OCC + safe `layout.updated_at` sync + Copy-on-Apply; Section marker + Ripple/Rolling toggle.
  - `frontend/e2e/stand-review.spec.ts` — Added `**/stand/layouts/*/patterns` mocks for Phase 3 tests and added 3 mocked Phase 4 E2E tests (`17/17` passed, `30.8s`).
  - `frontend/e2e/stand-real-backend.spec.ts` — Preserved Phase 1–2 and Phase 3 gates and added Phase 4 Real-Backend Advanced Studio Gate (`3/3` passed on live FastAPI `031` + PostgreSQL, `30.4s`).
- **Verification results:**
  - Subphase 4F gate: `cd frontend && npm run type-check && npm run lint && npm run test:unit -- standStudioView && npm run build && npm run test:e2e -- stand-review.spec.ts` → `vue-tsc` `0` errors, `lint` `0` errors, Vitest **`11/11`** passed, `vite build` passed, Playwright `stand-review.spec.ts` **`17/17`** passed.

### Subphase 4G — Initial Verification Sweep & Canonical Doc-Sync
- **Canonical Docs Synced:**
  - `docs/5-cheer-stand/ROADMAP.md`, `README.md`, `UI-SPEC.md`, `ARCHITECTURE.md`, `TIMELINE-SPEC.md`, `implementation/README.md`, and `implementation/phase-4-advanced-studio.md`.
- **Initial results before independent review** (see §10.2 for checkpoint evidence):
  1. **Frontend 4 Mandatory Gates + Full Mocked E2E (`cd frontend && npm run type-check && npm run lint && npm run test:unit && npm run build && npm run test:e2e`):**
     - `vue-tsc --build`: **`0` errors**
     - `oxlint`: **`0` warnings / `0` errors** (`219` files)
     - `eslint` (including `stand/no-pixel-imports`): **`0` errors** (`1` pre-existing conditional `.skip()` warning in `e2e/stand-real-backend.spec.ts:12`)
     - `lint:colors` (`202` files) & `lint:palette` (`201` files): **passed**
     - Full Vitest unit suite: **`36` test files / `419` tests passed** (`+25` net new tests over Phase 3 baseline `34` files / `394` tests)
     - `vite build`: **passed** (`StandStudioView` lazy chunk `49.26 kB` gzip)
     - Full Mocked Playwright E2E (`npm run test:e2e`): **`47 passed, 3 skipped`** (`17/17` in `stand-review.spec.ts`, zero Pixel regressions; 3 skipped are conditional real-backend tests)
  2. **Backend Compiler (`18/18` Golden Parity), Rehearsal & Boundary Regression (`pytest tests/test_stand_timeline_compiler.py tests/test_stand_rehearsal.py tests/test_stand_boundary.py`):**
     - **`102 passed, 1 skipped`** (optional local `STAND_GREEN_TEST_DATA` pilot skipped)
  3. **Real-Backend Browser Gate (`STAND_REAL_BACKEND_URL=http://localhost:8000 ... npx playwright test e2e/stand-real-backend.spec.ts` on live FastAPI `031` + disposable PostgreSQL `e2e_phase4_db` + test Redis with `ENV=test` & `STAND_STUDIO_V1_WRITES_ENABLED=true`):**
     - **`3 passed` (`30.4s`)** in the initial run. The Phase 4 test at this point did not assert the fixed hold, locked-track displacement, saved section or copied move in student output. The gate now includes those assertions (§9).

## 9. Independent Review Resolution

| Severity | Finding | Resolution and regression coverage |
|---|---|---|
| High | A pattern save could erase the library during a pending or failed GET | All pattern mutations require a successfully loaded library for the active layout. The regression simulates a pending GET, a failed GET, and a successful retry that preserves the existing pattern in the versioned PUT. |
| High | Reversing a drag could delete synced content or clear a continuation at its original position | Ripple and overlay drag previews use the drag-start document. Recovery autosave uses that same document until commit. Tests cover a deleted lyric returning during the same drag and a continuation surviving move and both trim reversals. |
| Medium | Reversing a Rolling drag after overshooting could move the boundary off its limit | The timeline emits the displacement from the starting boundary. The editor applies the bounds against the starting durations. Tests exercise the emitted displacement and the final durations. |
| Medium | Publishing while a pattern write was refreshing the layout could send the prior revision | Publish waits for the pattern write and layout refresh. A failed refresh requires a fresh preview. The regression checks the in-flight publish guard and the exact revision sent after refresh. |
| Medium | Duplicate bypassed Ripple Sync-Lock | Duplicate applies the same insertion rule to synced tracks in the existing Undo step. The regression checks both locked and unlocked overlays and the locked lyric. |
| Medium | Studio did not expose pattern rename | The Patterns tab submits the new name through the existing OCC write, preserving the category and pattern data. The view regression checks the version, payload and updated card. |
| Acceptance | The real-backend gate omitted required assertions | The gate uses a fixed hold wave, checks the saved section, copied moves and shifted baked intervals, then uses two independent student sessions to verify seat-specific wave timing and the copied command. |

## 10. Phase Completion and Handoff

### 10.1 Acceptance evidence

| Subphase | Evidence at the checkpoint |
|---|---|
| 4A | Both runtimes passed the same 18 golden fixtures. The TypeScript suite checks target filtering and sort order, all six Wave directions, both hold modes, sparse targets on reversed layouts, and the typed Patterns GET/PUT contract. The compiler diff shares the resolution/expansion helpers with the editor and preserves the validation and output paths. [Compiler and API tests](../../../frontend/src/__tests__/standTimelineCompiler.spec.ts) |
| 4B | Compiler-backed tests cover two-hand restoration, retrigger-safe Split and invalidated continuation cleanup, blocked Wave Split, fixed-hold Bake equivalence on a sparse reversed layout, lane precedence, track overflow rejection, cross-zone `HAND_CONFLICT`, Ripple interval and Sync-Lock behavior, Rolling, non-slicing section CRUD with the 32-marker cap, and Copy-on-Apply independence. Supplemental probes verified successful `until_clip_end` Bake cue/frame equivalence and minimum lanes for the four concurrent groups, Rolling at the 512-beat bound in both directions, and Ripple displacements of `+4`, `−4`, `+8` and `−8`. [Advanced operations tests](../../../frontend/src/__tests__/standStudioAdvancedOps.spec.ts) |
| 4C | The editor tests cover one-step Wave creation and Bake Undo/Redo, split rejection, issue navigation by beat, clip and seat, pattern library load/write/conflict/rename, dependency drift, drag reversal, and Ripple Duplicate. Supplemental probes checked that account and song switches discard pending pattern GET, PUT and post-PUT layout responses, and that seeking reuses the compiled result. [Editor tests](../../../frontend/src/__tests__/standStudioEditor.spec.ts) |
| 4D | Component tests cover the reverse-layout sparse-zone preview, both hold modes, inline warnings, the 16-track guard, and library loading/error/empty states, apply and delete, the 64-pattern cap and read-only controls. The view test exercises rename through OCC. [Wave and patterns tests](../../../frontend/src/__tests__/standStudioWaveAndPatterns.spec.ts) · [View tests](../../../frontend/src/__tests__/standStudioView.spec.ts) |
| 4E | Component tests cover all four editor primitives, Wave Split feedback, Rolling transactions, transform-based playhead positioning, Escape and `pointercancel`. Two supplemental component tests checked overlay add/lock/drag/edge-trim handlers, section selection and delete, playhead positioning across rendered lanes, and the fixed-hold Inspector fields and mutation buttons in read-only mode. [Panel tests](../../../frontend/src/__tests__/standStudioPanels.spec.ts) |
| 4F | Vue integration and mocked browser tests cover the dark Studio route, save payloads, `HAND_CONFLICT` publish blocking, Patterns and timing edits. The real-backend gate reloaded the persisted draft to check the copied move, section, fixed-hold Bake and Ripple displacement, published on the first request after the pattern write, and checked two students' seat-specific cues. The earlier legacy and cache-security browser gates also passed. [Mocked E2E](../../../frontend/e2e/stand-review.spec.ts) · [Real-backend E2E](../../../frontend/e2e/stand-real-backend.spec.ts) |
| 4G | The final changed paths match §5.2, including the five new files. The Phase 4 changes are confined to Stand frontend, tests and documentation. The 031 schema and API remain the existing contract. The roadmap, implementation progress and specification index use the same approval status. |

The supplemental probes were run against the earlier Phase 4-only working tree. Their assertions are separate from the tracked regression suite totals.

### 10.2 Final verification

| Check | Historical Phase 4-only working-tree result |
|---|---|
| `npm run type-check`, `npm run lint`, `npm run build` | Passed. ESLint reported one existing warning for the conditional real-backend test skip. |
| `npm run test:unit` | **427 passed across 36 files**, including all 18 TypeScript golden cases. |
| `npm run test:e2e` | **47 passed, 3 skipped**. All **17** tests in `stand-review.spec.ts` passed. The three conditional real-backend cases ran separately. |
| `playwright test e2e/stand-real-backend.spec.ts` | **3 passed** against local FastAPI `031`, a disposable PostgreSQL database, and test Redis with Studio v1 writes enabled. The test database was removed after the run. |
| `pytest -q -rs tests/test_stand_timeline_compiler.py tests/test_stand_rehearsal.py tests/test_stand_boundary.py` | **102 passed, 1 skipped**, including all 18 Python golden cases. Ran from the host virtual environment against the local test PostgreSQL and Redis services. The skip was the optional `STAND_GREEN_TEST_DATA` pilot import. |
| Final Git diff against `d79d93c` | `git diff HEAD --check` passed. The path audit matched all **24** entries in §5.2, with **19 modified files and five new files**. |

The final working tree combines Phases 4 and 5 on `d79d93c`. The Phase 4 compiler, advanced Studio, and legacy continuity gates passed in the [combined acceptance rerun](phase-5-live-conductor-review-printing.md#101-final-verification-matrix) after the Phase 5 polling fixes.

### 10.3 Limitations and Phase 5 dependencies

- **Deferred usability issue.** Section markers that start beyond the ruler can become inaccessible after deselection.
- **Verification limits.** The optional external Green data run, a deployed bundle rollback, and cross-module performance and five-role manual sign-off are outside the completed evidence. The synthetic Green fixture is included in the backend regression. The benchmark and sign-off remain Phase 6 work.
- **Git checkpoint.** Phase 5 changes are already present in the same working tree. Phase 4 final approval and its planned separate checkpoint are still pending. The combined diff is against the Phase 3 baseline. [Phase 5 completion report](phase-5-live-conductor-review-printing.md#10-phase-completion-and-handoff)
- **Phase 5 dependencies.** Live control and student polling depend on migration `031`, the Studio v1 activation guard, layout-scoped live state and published release IDs and snapshots. A4 printing depends on the existing row-sheet and seat-preview source contracts. [API contract](../API-SPEC.md#49-live-sync-adaptive-http-polling--adr-017-adr-018)
