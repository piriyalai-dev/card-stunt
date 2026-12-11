# Phase 2 Feature Retention Matrix & Approval Gate A Product Decisions

**Status:** Phase 2 Deliverable (Zero-Loss Feature Accounting & Owner Decision Register for Gate A)

---

## 1. PIRIvoice Stand (`ระบบแสตนเชียร์`) — Feature Retention Matrix

Every existing user-facing capability verified in `frontend/src/views/stand/` and `components/stand/` is preserved:

| Existing Feature & Current Location | New Location in Redesign | Action | Notes / Dependencies |
|---|---|---|---|
| App picker (`AppLauncher.vue`) & route memory | `/launcher` + sidebar footer switcher + **`กลับสู่ PIRIvoice`** | **Keep & Refine** | Adds missing `PIXEL_EXIT` host button (`BUG-ST-11`) |
| Project list & create (`ProjectHome.vue`) | `งานของฉัน` | **Keep & Refine** | Adds visual color swatch picker alongside hex; real mini-grid art |
| 4 readiness counters (`StandView.vue`) | `ภาพรวมงาน` | **Keep & Clarify** | Shows exact denominators + next-step banner (`2 จาก 4 รายการ`) |
| Draft show preview + seat search (`StandView.vue` Mode 1) | `ตรวจสอบและซ้อม` (+ compact preview link on `ภาพรวมงาน`) | **Move & Clarify** | Adds explicit `ฉบับร่าง` vs `ฉบับเผยแพร่` source badge & `count_in_beats` support |
| Seat prop drag-painting (`StandView.vue` Mode 2) | `จัดการอุปกรณ์` → Tab 2 `จัดอุปกรณ์ประจำที่นั่ง` | **Consolidate** | Grouped with prop catalog & packing; explicit Add / Replace / Clear |
| Zones & blocked seats (`StandView.vue` Mode 3) | `ผังแสตน` | **Consolidate** | Dedicated layout/zone workspace with impact summary |
| Prop type CRUD (`AnalyticsView.vue` Sec 1) | `จัดการอุปกรณ์` → Tab 1 `ชนิดอุปกรณ์` | **Keep & Fix** | Fixes clone-on-edit trap (`BUG-ST-06`); hex input tucked into advanced details |
| `Buffer %` reserve & row packing (`AnalyticsView.vue` Sec 2–3) | `จัดการอุปกรณ์` → Tab 3 `สรุปจำนวนและจัดของ` | **Keep & Fix** | Uses integer math `Math.ceil((total * (100 + pct)) / 100)` (`BUG-ST-05`) |
| Seat assign, 2-seat swap, CSV import, swap history (`BadgesView.vue`) | `รายชื่อนักเรียน` | **Keep & Refine** | Adds CSV dry-run preview, optional `ชื่อเล่น` input (`BUG-ST-04`), collapsible swap history |
| Printable QR student badges (`BadgesView.vue`) | `รายชื่อนักเรียน` (or `พิมพ์เอกสาร` shortcut) | **Keep & Fix** | Explicit `พิมพ์ทั้งแสตน (297 คน)` vs `เฉพาะที่เลือก` — fixes silent 12-card slice (`BUG-ST-03`) |
| Setlist drag-reorder & cross-song prop transition warning (`SongbookView.vue`) | `เพลงและท่าเชียร์` | **Keep** | Preserves `PUT /song-order` and `analyze_show_transitions` warnings |
| Separate `+ สร้างเพลงใหม่ (Legacy)` vs `(Studio)` (`SongbookView.vue`) | Single **`+ เพิ่มเพลง`** button | **Simplify** | Creates canonical Studio v1 song; `LegacyCueSheetDrawer` stays accessible for existing unmigrated `030` songs |
| Song metadata, `Tap Tempo`, `6/8` metronome, `count_in_beats` (`SongbookView.vue`) | `เพลงและท่าเชียร์` → `ตั้งค่าเพลงและจังหวะ` + Studio topbar/settings | **Keep & Clean** | Removes `PATCH /meta` & raw field names; adds dirty-switch guard (`BUG-ST-08`) |
| Lyrics editor + `lyric_line_map` remap dialog (`SongbookView.vue`) | Shared `เนื้อร้องของเพลง` in `เพลงและท่าเชียร์` & Studio | **Keep** | Preserves `ERR-STAND-LYRIC-LINE-IN-USE` safe remap flow |
| Song Trash & Restore (`SongbookView.vue`) | `เพลงและท่าเชียร์` → `ถังขยะเพลง` | **Keep & Clean** | Formats `deleted_at` in Thai locale date/time |
| `overview_enabled` student full-stand opt-in (`SongbookView.vue`) | `ตรวจและเผยแพร่` dialog & song settings | **Keep** | Preserves `PUT /songs/{id}/overview` security contract |
| Studio `main_clips` editing & `Quick Step Table` (`StandStudioView.vue`) | **`Stand Studio — โหมดทั่วไป`** (+ optional table view) & **`โหมดไทม์ไลน์`** | **Upgrade** | Cue-card presentation flow in Default; full timeline in Advanced |
| Target colors (`สีเป้าหมาย`) & `จับคู่สีกับอุปกรณ์` (`StudioInspector.vue`) | Both Studio modes (`ภาพที่ต้องการ` + `จับคู่กับอุปกรณ์` + ambiguity picker) | **Keep** | No new image importer added per Locked Owner Decision #2 |
| Saved Patterns Copy-on-Apply (`StudioAssetBin.vue`) | Default quick-apply menu + Advanced `ท่าที่บันทึกไว้` tab | **Keep** | Preserves `patterns_version` OCC |
| `lyric_blocks`, `sections`, `overlay_tracks`, `Wave Generator`, `Bake Wave`, `Normal`/`Ripple`/`Rolling`, `Sync-Lock` | Full controls in **`โหมดไทม์ไลน์`**; non-destructive badge + safe-edit prompt in **`โหมดทั่วไป`** | **Keep & Progressive Disclosure** | Zero data loss across mode switches |
| `retrigger` & `movement_confirmed` (`StudioInspector.vue`) | Collapsible `รายละเอียดเพิ่มเติม` in cue/move inspector | **Progressive Disclosure** | Hidden from beginner primary flow; preserved 100% for legacy/repeat moves |
| 3 A4 Print Modes (`GalleryView.vue`: Student, Row Staff, Conductor) | `พิมพ์เอกสาร` (organized by recipient: `สำหรับนักเรียน`, `สำหรับพี่สตาฟ`, `สำหรับผู้คุมจังหวะ`) | **Keep & Reorganize** | Preserves `published` default + explicit `DRAFT` watermark banner |
| Fullscreen `LiveConductorView.vue` (`Manual/Hold` & `Auto-BPM`) | `ควบคุมการแสดงสด` | **Keep & Safeguard** | Hides raw `seq`; adds prominent banner when `lockdown` blocks student phones (`BUG-ST-07`) |
| Student mobile `SeatReview.vue` (`/stand/e/:slug`) | `หน้าทบทวนคิวมือถือนักเรียน` | **Keep & Polish** | Clean Workspace mobile cards, named layouts instead of `ผัง #id`, print color preservation |
| Lifecycle, members, add layout, `stand-green` import (`SettingsView.vue`) | `ตั้งค่างาน` (+ layout tools in `ผังแสตน`) | **Keep & Complete** | Replaces raw numeric `User ID` with PIRIvoice user search; surfaces backend-supported member/layout management |

---

## 2. Pixel Stand (`ระบบแปรอักษรแผ่นป้าย`) — Feature Retention Matrix

Every existing user-facing capability verified in `frontend/src/views/admin/`, `views/staff/`, and `views/viewer/` is preserved within Pixel Stand's `5×5` plate domain:

| Existing Feature & Current Location | New Location in Redesign | Action | Notes / Dependencies |
|---|---|---|---|
| Event list, status chips, inline create (`AdminHome.vue`) | `รายการกิจกรรม` | **Keep & Restyle** | Unified Clean Workspace cards, typography & `8–10px` radii |
| Departments/classrooms (`PositionManager.vue`), Users (`UserManagement.vue`, `UserCreateView.vue`), Audit (`AuditLogView.vue`) | Global Admin sidebar (`ฝ่ายและห้องเรียน`, `ผู้ใช้งานระบบ`, `บันทึกการใช้งาน`) | **Keep & Fix** | Adds search debounce on AuditLog (`BUG-PX-05`); consistent `PageHeader` |
| Event Overview, publish strip, QR (`EventOverview.vue`) | `ภาพรวมกิจกรรม` | **Keep & Enhance** | Adds `Side A / Side B` palette readiness status & consistent page header |
| Stand & `5×5` plate geometry + blocked seats (`StandConfigurator.vue`) | `ผังแสตนและเพลท 5×5` | **Keep & Clarify** | Consistent `แถว` / `หลัก` labels & dynamic axis hints |
| Palette CRUD, 12-color preset, JSON I/O (`PaletteManager.vue`) | `ชุดสีแผ่นป้าย Side A / B` | **Keep & Unblock** | Surfaces active `Side A` / `Side B` assignment directly (resolving `BUG-PX-01`) |
| Scene cards, section/flat reorder, `is_main` (`StuntManager.vue`) | `ฉากแปรอักษร` | **Keep & Clarify** | Replaces `window.prompt`/`confirm` with `AppModal`; clarifies 6-scene vs 16-scene print impact |
| Image-to-pixel (`StuntUploadWizard.vue` + `ImageConverter.vue`) | Integrated **`แปลงรูปภาพเป็นพิกเซล`** inside `EventWorkspaceLayout` | **Consolidate** | Eliminates shell jump (`BUG-PX-02`), merges allowlist/bg-tolerance features, wires drag-drop (`BUG-PX-03`) |
| Fullscreen `PixelStudio.vue` (8 tools, brush rail, stylus mode, text stamp, ref image, revisions) | `Pixel Studio` (Clean Workspace chrome + optional Charcoal mode) | **Keep & Polish** | Preserves RLE draft cache, diff undo, and `#C2C9D2` inset border on white pixels |
| Fullscreen 3D WebGL preview (`StadiumPreview.vue`) | `มุมมองสนาม 3D` | **Keep & Restyle** | Aligns topbar/controls with Clean Workspace Charcoal tokens |
| 3-tab Roster Hub (`EventRosterHub.vue`) + `SeatAssignPage.vue` | `จัดที่นั่งและห้องเรียน` (with inline seat-assign drawer) | **Consolidate** | Keeps user inside `EventWorkspaceLayout` (`BUG-PX-02`) |
| Live Control & Queue (`LiveControl.vue`) + Staff Seat Viewer (`AdminSeatViewer.vue`) | `ควบคุมคิวสด` & `ตรวจป้ายรายที่นั่ง` | **Keep & Restyle** | Preserves explicit safe `แสดง` trigger and unpublished toggle |
| Async ARQ Exports + Classroom Excel (`ExportCenter.vue`) | `ส่งออกเอกสาร` | **Keep & Clarify** | Explains `ใบป้ายประจำที่นั่ง/โพยรายที่นั่ง PDF` และ `แผ่นโค้ด A4 3×4` ใช้รายการโค้ด/ลำดับร่วมกัน (12 โค้ด/แผ่น) |
| Event Settings, Watermark, Kill-Switch (`EventSettingsView.vue`) | `ตั้งค่ากิจกรรม` | **Keep & Clean** | Removes leftover cheer-stand text (`แกลเลอรีหลังจบงาน`) |
| Student Mobile Viewer (`StudentViewer.vue`, `CueList`, `FocusMode`, `PlateGrid`) | `หน้าจอมือถือนักเรียน (/e/:slug)` | **Keep & Fix** | Adds `#C2C9D2` white-cell inset borders & fixes sticky `liveActive` toggle (`BUG-PX-04`) |
| Unrouted dead files (`StudentRoomManager`, `PositionExportView`, `StaffSeatManager`) | *(Flagged for removal in Phase 5+)* | **Archive/Remove Later** | Untouched in Phase 1–2 |

---

## 3. Unresolved Product Decisions for Approval Gate A (`[OWNER DECISION — GATE A]`)

Only genuine product, workflow, and permission choices that cannot be decided from code alone are listed below for your Gate A review:

1. **Default Studio Layout Choice (`Layout A: แถบคิวด้านซ้าย` vs `Layout B: แถบฟิล์มด้านล่าง`):**
   - *Recommendation:* Use **Layout A (Left Cue Rail)** as the default at `>= 1280×820` (matching your preferred reference and PowerPoint/Canva familiarity), and automatically offer or switch to **Layout B (Compact Bottom Filmstrip)** on short laptop viewports (`<= 800px` height) or via a 1-click layout toggle so all 33 columns gain ~28% larger cell size. *(Test both live in the prototype!)*
2. **Stand Project Sidebar Structure (8 Task-Grouped Links vs. Current 5 Tabs):**
   - *Recommendation:* Adopt the **8-item task-grouped sidebar** from `pirivoice-stand-visual-direction.html` (`ภาพรวมงาน` · `ผังแสตน` · `รายชื่อนักเรียน` · `จัดการอุปกรณ์` · `เพลงและท่าเชียร์` · `ตรวจสอบและซ้อม` · `พิมพ์เอกสาร` · `ตั้งค่างาน` + `ควบคุมการแสดงสด`), keeping backward-compatible redirects from existing `/stand/:projectId/(gallery|analytics|badges)` URLs in Phase 3+.
3. **Studio Theme Default & Independence:**
   - *Recommendation:* Open **Default Mode in Light** and **Advanced Mode in Charcoal** by default (matching your HTML reference), while keeping a small theme toggle (`☀ / ☾`) in the Studio header so teachers in dark auditoriums or choreographers in bright outdoor stands can switch themes without changing modes.
4. **Pixel Stand `designer` Permission for Binding `Side A` / `Side B` Palettes (`BUG-PX-01`):**
   - Currently, `designer` can create/edit palettes (`MANAGE_PALETTES`) and scenes (`MANAGE_STUNTS`) but **cannot** assign which palette is `Side A` or `Side B` on an event (`MANAGE_EVENTS` is admin-only).
   - *Options for Phase 3:* **(A — Recommended)** Allow `MANAGE_PALETTES` to bind `palette_a_id` / `palette_b_id` on an event (and optionally auto-bind Side A when creating the first palette on an unconfigured event), or **(B)** Keep Side A/B binding admin-only and show designers a clear *"รอผู้ดูแลกิจกรรมผูกชุดสี Side A / B"* status instead of a broken link.
5. **Behavior of `ล็อก` (`lockdown`) in Cheer Stand Live Rehearsals (`BUG-ST-07`):**
   - Currently, `lockdown` blocks students (`403`) while allowing staff to run `LiveConductorView`.
   - *Options for Phase 3:* **(A — Recommended)** Keep `lockdown` blocking student phones (anti-leak before competition) AND display a prominent warning banner in `LiveConductorView` with a 1-click link for `head` to switch back to `ซ้อม (rehearsal)` when running a student rehearsal, or **(B)** Also disable starting `LiveConductorView` while in `lockdown`.
6. **School-Specific Terminology Confirmation:**
   - Confirm whether teachers and cheer staff at Piriyalai prefer **`ท่าเชียร์`** (used in Default Mode headings) vs **`คิว`** (used in Advanced Timeline / Live Conductor), and whether equipment defaults should use **`ป้าย / แพลก / สมุด`** as examples only while always reading user-created item names from project data.
