# Phase 1 UX & System Discovery Audit — PIRIvoice Stand & Pixel Stand

**Status:** Phase 1 Deliverable (Read-Only Repository Discovery — Zero Production Modifications)  
**Baseline Git State Recorded Prior to Work:** Branch `main`, commit `a361c9f`, `git status --porcelain -uall` empty (clean working tree)  
**Evidence Taxonomy:**
- `[VERIFIED IN REPO]` — Confirmed directly in current source code with exact file and line citations.
- `[BUG IN REPO — RECORD ONLY]` — Implementation or UX defect confirmed in source code; documented here for Phase 3+, **not** patched in Phase 1–2.
- `[PROPOSED UX FIX]` — Design/workflow improvement demonstrated in Phase 2 prototypes, subject to Approval Gate A.
- `[PROTOTYPE SIMULATION]` — Simulated client-side behavior in `design/pirivoice-clean-workspace/` for UX evaluation (not authoritative backend compilation).
- `[OWNER DECISION — GATE A]` — Genuine product-owner choice left open for Gate A sign-off.

---

## 1. System Architecture & Product Boundaries (`[VERIFIED IN REPO]`)

Both **PIRIvoice Stand** (`ระบบแสตนเชียร์`) and **Pixel Stand** (`ระบบแปรอักษรแผ่นป้าย`) run inside a single FastAPI + PostgreSQL + Redis + Vue 3.5 deployment (`ADR-001`), sharing only infrastructure (`get_current_user` JWT/SSO, `public.users` identity, `AuditLogger`, `core/media.py` signed URLs, ARQ worker, and PIRIvoice iframe `hostBridge.ts`).

| Dimension | PIRIvoice Stand (`ระบบแสตนเชียร์`) | Pixel Stand (`ระบบแปรอักษรแผ่นป้าย`) | Boundary Enforcement |
|---|---|---|---|
| **Domain unit** | `1 × 1` physical student seats holding left/right/two-hand props (`หน้าเดียว` / `สองหน้า` / `เปิดปิด`) across timed musical beats | `rows × cols` student seats, each holding a `sub_rows × sub_cols` (`5 × 5` default = 25 sub-cells) multi-scene color plate (`Side A` & `Side B`) | `SEP-1..8`, `ADR-008`, `ADR-014` |
| **Default seat axes** | Row (`Y`) = Numeric `1..10` (`bottom_to_top`), Col (`X`) = Alpha `A..O` (`left_to_right`) → `A1` = bottom-left ([docs/5-cheer-stand/README.md](../../5-cheer-stand/README.md#L87-L94)) | Row (`Y`) = Alpha `A..I`, Col (`X`) = Numeric `1..33` ([StandConfigurator.vue](../../../frontend/src/views/admin/StandConfigurator.vue#L62-L63)) | Independent per-app coordinate helpers |
| **Database schema** | Postgres schema `stand.*` (migrations `023–026`, `030`, `031`) | Postgres schema `public.*` (`events.project_mode = 'card_stunt'`) | [test_stand_boundary.py](../../../backend/tests/test_stand_boundary.py#L71-L193) AST + SQL checks |
| **Frontend routes & imports** | `/stand/**` (`views/stand/`, `components/stand/`, `styles/stand.css`) | `/admin/**`, `/e/:slug` (`views/admin/`, `views/viewer/`, `components/ui/`) | ESLint rule `stand/no-pixel-imports` ([eslint.config.ts](../../../frontend/eslint.config.ts#L102-L178)) |
| **RBAC model** | Project-scoped `stand.members.role` (`head`, `designer`, `staff`, `student`) × `projects.lifecycle` (`preparation`, `rehearsal`, `lockdown`, `showcase`) | System-wide `public.users.role` (`admin`, `designer`, `staff`, `student`) in [roles.json](../../../backend/config/roles.json#L1-L36) | Separate `core/stand/rbac.py` vs `core/rbac.py` |
| **Image-to-pixel converter** | **None exists** in Cheer Stand (`targets` hex paint + equipment matcher only) | Full CIELAB ΔE2000 + Floyd–Steinberg/Bayer Web Worker quantizer (`quantize.ts`, `ImageConverter.vue`, `StuntUploadWizard.vue`) | Locked Owner Decision #2: keep inside Pixel Stand |

> **Folder-name collision note (`[VERIFIED IN REPO]`):** `frontend/src/components/stand/SeatMapEditor.vue` is a **Pixel Stand** canvas component imported by [StandConfigurator.vue](../../../frontend/src/views/admin/StandConfigurator.vue#L6) and explicitly banned from Cheer Stand imports in [eslint.config.ts](../../../frontend/eslint.config.ts#L112-L114).

---

## 2. Verification of Specification Assumptions & Screenshot Mysteries

Every inferred item in `~/reports/pirivoice-stand-ux-ui-redesign-specification.md` (§2, §5, §7, §8, §16) was checked against actual frontend and backend code:

### 2.1 Root Cause of Screenshot 10's "Pink Dot" and Outlined Seats (`[VERIFIED IN REPO]`)
The UX specification warned (§2.3, §8.5) not to assume what the small pink dot meant without inspecting the renderer. Code inspection establishes the exact four-step mechanism:
1. **Compiler skips invalid prop moves:** In both [rehearsal.py](../../../backend/core/stand/rehearsal.py#L115-L123) and `frontend/src/lib/stand/timelineCompiler.ts`, when a cue commands a seat to use an item/face/hand not present in `kit.seats[seat]` (e.g., requesting `สมุดชมพู-เขียว` in the left hand when the seat holds `แพลกขาว-แดง`), the compiler emits `EQUIPMENT_MISMATCH` (`severity: "error"`) and `continue`s—leaving that seat's resolved color empty (`""`) rather than pink.
2. **Issue seat collection:** [useStudioEditor.ts](../../../frontend/src/composables/stand/useStudioEditor.ts#L650-L672) collects `issue.seat` for the active slice/beat into `activeIssueSeats: Set<string>`.
3. **DOM decoration in `RehearsalSeatGrid`:** [RehearsalSeatGrid.vue](../../../frontend/src/components/stand/RehearsalSeatGrid.vue#L555) applies `.rsg-seat--issue { border-color: var(--st-danger); }` and renders `<span v-if="issueSeats.has(cell.key)" class="rsg-issue-dot" />` (`7×7px` circle at `top: 2px; right: 2px; background: var(--st-danger)` — [RehearsalSeatGrid.vue](../../../frontend/src/components/stand/RehearsalSeatGrid.vue#L579), [L741-L751](../../../frontend/src/components/stand/RehearsalSeatGrid.vue#L741-L751)).
4. **Pastel-pink token collision in dark mode:** In [stand.css](../../../frontend/src/styles/stand.css#L74), `.stand-studio-dark` defines `--st-danger: #f87171` (Tailwind `red-400`, a light salmon/coral-pink on `#121214`). Simultaneously, `.rsg-seat--selected` uses `outline: 2px solid var(--st-accent)` ([RehearsalSeatGrid.vue](../../../frontend/src/components/stand/RehearsalSeatGrid.vue#L693-L697)), which [StandStudioView.vue](../../../frontend/src/views/stand/StandStudioView.vue#L68-L73) overrides with `project.color_hex` (frequently red).
- **Conclusion:** The pink dot **is** the validation issue indicator (`.rsg-issue-dot`), rendered in `#f87171` coral-pink so that when a user tests `สมุดชมพู-เขียว`, an invalid empty seat with a `#f87171` dot is visually indistinguishable from a tiny pink prop marker, while selected seats, red props, and error borders all share red/pink hues.
- **`[PROPOSED UX FIX]`:** Separate visual channels strictly per §11.5.3: exact prop fill inside the cell (with `#C2C9D2` inset border for white props), `#2563EB` blue outline for UI seat selection, and a high-contrast amber/red `!` badge + grouped plain-Thai recovery panel for validation issues.

### 2.2 Why Only ~17 of 33 Columns Were Visible in Studio (`[VERIFIED IN REPO]`)
- [RehearsalSeatGrid.vue](../../../frontend/src/components/stand/RehearsalSeatGrid.vue#L500-L501) sets `gridTemplateColumns: 2.4rem repeat(${layout.cols}, minmax(2.6rem, 1fr))` (`41.6px` min width + `3px` gap per column = `~1,510px` minimum width for a 33-column stand) and fixed `height: 38px` cells with permanent `.rsg-seat-label` text inside every cell ([RehearsalSeatGrid.vue](../../../frontend/src/components/stand/RehearsalSeatGrid.vue#L577), [L665](../../../frontend/src/components/stand/RehearsalSeatGrid.vue#L665)).
- At `1280px` desktop width, [StandStudioView.vue](../../../frontend/src/views/stand/StandStudioView.vue#L1565-L1573) reserves `268px` (left bin) + `320px` (right inspector) = `588px`, leaving `~692px` for the monitor (`692 / 44.6 ≈ 15.5–17` columns) inside `.rsg-scroll { overflow-x: auto }`, with no fit-to-view mode.
- **`[PROPOSED UX FIX]`:** Responsive CSS Grid fit-to-view (`พอดีแสตน`) displaying all `9 × 33 = 297` seats simultaneously with outer row/column headers, hiding interior seat-code text at `100%` overview scale so artwork is unobstructed, and revealing seat codes + per-hand split labels when zoomed (`150%` / `200%`) or inspected.

### 2.3 Canonical Timing, `Main` Gaplessness & `Normal` / `Ripple` / `Rolling` (`[VERIFIED IN REPO]`)
- **Timing unit:** Authoritative integer beats (`ticks_per_beat = 1`, `start_beat >= 0`, `duration_beats >= 1`) with half-up millisecond conversion `beat_to_ms(b, bpm) = (b * 60_000 + bpm // 2) // bpm` ([TIMELINE-SPEC.md](../../5-cheer-stand/TIMELINE-SPEC.md#L11-L39)). `count_in_beats` (`0..64`) occupies pre-roll `[-count_in_beats, 0)` and never shifts clip `start_beat`s.
- **`main_clips` is strictly gapless:** Unlike video NLEs, `BaseStateClip` has `duration_beats` and **no** `start_beat`; [computeBaseClipRanges](../../../frontend/src/lib/stand/studioOps.ts#L228-L238) sums durations sequentially from `beat = 0`. Empty gaps on `Main` cannot exist.
- **Actual meaning of the three edit modes in code:**
  - **`Normal` (`ปกติ`):** [trimBaseClip](../../../frontend/src/lib/stand/studioOps.ts#L363-L371) changes `clip.duration_beats`, which **does** shift later `main_clips` on the `Main` track while keeping `lyric_blocks`, `overlay_tracks`, and `sections` anchored at their absolute `start_beat`s!
  - **`Ripple`:** [rippleTrimBaseClip](../../../frontend/src/lib/stand/studioAdvancedOps.ts#L1286-L1301) shifts `main_clips` **and** shifts/stretches/shrinks `lyric_blocks` (if `lyric_sync_locked == true`), `overlay_tracks` (if `track.sync_locked == true`), and `sections`.
  - **`Rolling`:** [rollingTrimBaseClips](../../../frontend/src/lib/stand/studioAdvancedOps.ts#L1352-L1371) adjusts `main_clips[i]` (`+Δ`) and `main_clips[i+1]` (`-Δ`), keeping `total_beats` and all other tracks unchanged.
- **Design impact (`[PROPOSED UX FIX]`):** Naming `Normal` *"ปรับเฉพาะคิวโดยไม่เลื่อนคิวถัดไป"* (as hypothesized in Spec §7.34 before code check) would misstate engine behavior because `main_clips` is gapless. Instead, our redesigned labels accurately state:
  - `ปกติ (เลื่อนเฉพาะท่าหลัก)` — ขยับความยาวท่าหลักโดยตรึงเวลาคำร้องและท่าเสริมไว้ที่บีตเดิม
  - `ซิงก์ทุกแทร็กตาม (Ripple)` — เลื่อนคำร้องและท่าเสริมที่ล็อกซิงก์ตามการยืด/หดท่าหลัก
  - `ขยับรอยต่อสองท่า (Rolling)` — ปรับขอบร่วมระหว่างสองท่าติดกัน ความยาวเพลงรวมเท่าเดิม
  And in **Default Mode**, whenever a duration/delete/reorder edit touches a beat range with active `lyric_blocks` or `overlay_tracks`, a plain-Thai prompt asks the teacher whether to shift synced overlays/lyrics along with the cue or keep them at their musical beat before applying.

### 2.4 Dual-Hand State, `retrigger`, `movement_confirmed`, Orientation & Swaps (`[VERIFIED IN REPO]`)
- **Hands & Perspective:** `Move.hand` (`"ซ้าย"` | `"ขวา"` | `"สองมือ"`) always refers to the **student's physical body** ([TIMELINE-SPEC.md](../../5-cheer-stand/TIMELINE-SPEC.md#L50-L56)). From the audience/staff perspective facing the stand (`reverse = false`), the student's right hand appears on the **left** half of the cell and left hand on the **right** half (`colors[key] = "rightHex / leftHex"` in [rehearsal.py](../../../backend/core/stand/rehearsal.py#L133-L138), rendered via linear-gradient in [rehearsal.ts](../../../frontend/src/services/stand/rehearsal.ts#L501-L509)). Toggling `reverse = true` (`มุมมองนักเรียน`) mirrors the visual column order and reverses the split-swatch halves without mutating data.
- **`Two-Register Reducer` & `retrigger`:** Hand state persists across cues (`held[hand]`) until changed or lowered (`visible: false`). `retrigger: true` forces an edge instruction to be emitted again even when `(item, state, appearance, visible)` matches the previously held state (e.g., repeated claps/raises or hydrated `030` legacy cues — [TIMELINE-SPEC.md](../../5-cheer-stand/TIMELINE-SPEC.md#L169-L175)).
- **`movement_confirmed`:** Boolean on `BaseStateClip` / `Cue` originally created for imported `stand-green` sheets where movements needed human verification; when `false`, the compiler emits an error that blocks `publish` ([rehearsal.py](../../../backend/core/stand/rehearsal.py#L101-L102), [TIMELINE-SPEC.md](../../5-cheer-stand/TIMELINE-SPEC.md#L249)). New Studio clips default to `true`.
- **Seat swaps:** [rehearsal_service.py](../../../backend/services/stand/rehearsal_service.py#L2029-L2099) updates only `stand.seat_assignments` + `stand.swap_batches`; equipment (`stand.layouts.equipment`) and choreography (`timeline_meta` / `frames` / `release`) remain strictly bound to physical `(row, col)` coordinates.

### 2.5 Why `SongbookView` Showed `Legacy` vs `Studio` Creation and `PATCH /meta` (`[VERIFIED IN REPO]`)
- [SongbookView.vue](../../../frontend/src/views/stand/SongbookView.vue#L562-L576) exposes both `+ สร้างเพลงใหม่ (Legacy)` (`PUT /songs/0` without `timeline`) and `+ สร้างเพลงใหม่ (Studio)` (`/stand/:projectId/studio/0`) as an engineering rollout bridge. Once saved in Studio v1 (`is_timeline_persisted = true`), `LegacyCueSheetDrawer.vue` is permanently locked out (`409 ERR-STAND-TIMELINE-UPGRADED`).
- [SongbookView.vue](../../../frontend/src/views/stand/SongbookView.vue#L717) literally renders `meta="แก้ไขหัวเพลง, สัดส่วนจังหวะ, นับเข้า และเนื้อร้องผ่าน PATCH /meta"` and raw schema tokens `(show_code)`, `(subtitle)`, `(notes)`, `(count_in_beats)`.

### 2.6 Lifecycle, `lockdown` (`ล็อก`), Print Sources & Equipment Reserve Math (`[VERIFIED IN REPO]`)
- **`lockdown` (`ล็อก`) behavior:** Defined in [_common.py](../../../backend/services/stand/_common.py#L139-L156) and [rehearsal_service.py](../../../backend/services/stand/rehearsal_service.py#L2178-L2179). `lockdown` blocks **students** from `/stand/e/:slug` (`403 งานยังไม่เปิดให้ทบทวน`) and blocks `staff` from editing, while `head` and `designer` retain full write access and `staff`/`head`/`designer` can still run `LiveConductorView`.
- **Print & Live data sources:** `LiveConductorView` and `SeatReview` read **100% `published` release snapshots** (`stand.songs.release`). `GalleryView` defaults to `source = 'published'` with an explicit switch to `'draft'` (which stamps a `DRAFT` banner). In `get_row_sheet()` ([rehearsal_service.py](../../../backend/services/stand/rehearsal_service.py#L1380-L1450)), Part A (roster & seat equipment) always reads live `stand.layouts` / `seat_assignments`, while Part B (song cues) follows `source`.
- **Equipment reserve (`Buffer %`) math:** Client-only in [AnalyticsView.vue](../../../frontend/src/views/stand/AnalyticsView.vue#L65-L69): `orderTotal = Math.ceil(entry.total * (1 + clampedBuffer / 100))`, `extra = orderTotal - entry.total` (upward ceiling rounding per item type).

---

## 3. Complete Route & Surface Inventory (`[VERIFIED IN REPO]`)

### 3.1 Entry & PIRIvoice Stand (`/launcher`, `/stand/**`)
| Route | Current View | Current Role / Purpose | Key UX Audit Finding |
|---|---|---|---|
| `/` · `/launcher` | `AppEntry.vue` · `AppLauncher.vue` | Smart redirect & 2-app picker | Bespoke hardcoded hex styles; identical red icons; architecture-centric copy; students hardcoded to Pixel `/e` |
| `/stand` | `ProjectHome.vue` | Project list + inline create | Raw `#RRGGBB` text input (no color swatch picker); no project edit/delete UI |
| `/stand/:projectId/stand` | `StandView.vue` | 4 counters + 3-mode grid (Preview, Equipment paint, Zones/Blocked) | Crowds readiness overview, draft rehearsal, prop distribution, and physical layout editing into one screen |
| `/stand/:projectId/songs` | `SongbookView.vue` + `LegacyCueSheetDrawer.vue` | Setlist, metadata, Tap Tempo, lyrics, publish, trash | Exposes `Legacy` vs `Studio` creation, `PATCH /meta`, raw column names, and loses unsaved changes on song click |
| `/stand/:projectId/studio/:songId` | `StandStudioView.vue` | Fullscreen dark NLE + Quick Step Table | Overwhelming first-time UI; clips 33-col stand to ~17 cols; `#f87171` pink error dot; competing lyric buttons |
| `/stand/:projectId/gallery` | `GalleryView.vue` | 3 A4 print views (Student seat, Staff row, Drum/Conductor) | Useful reports hidden behind internal label `แกลเลอรี` / `ตรวจคิว & ใบพิมพ์`; combines rehearsal check with printing |
| `/stand/:projectId/analytics` | `AnalyticsView.vue` | Prop type CRUD + Buffer % order + per-row packing | Named `วิเคราะห์` in route but manages prop catalog & packing; separated from seat prop painting in `StandView` |
| `/stand/:projectId/badges` | `BadgesView.vue` | Seat assign, 2-seat swap, CSV import, swap history, QR badges | Silent 12-badge print truncation when no seats selected; duplicate student name when `nickname == fullname` |
| `/stand/:projectId/settings` | `SettingsView.vue` | Lifecycle, add member, create layout, `stand-green` import | Requires raw numeric `User ID`; lacks layout rename/resize/delete & member list UI; triple `ตั้งค่า` buttons in shell |
| `/stand/:projectId/live` | `LiveConductorView.vue` | Fullscreen dark live cue deck (`Manual/Hold` & `Local Auto-BPM`) | Exposes raw `seq`, `Snapshot`, `Local Auto-BPM`; duplicate Hold buttons; no warning when `lockdown` blocks students |
| `/stand/e/:slug` | `SeatReview.vue` | Student mobile cue sheet, live follow, self-practice (`0.5x..1.15x`) | Multi-layout dropdown renders raw `ผัง #id`; print CSS lacks `print-color-adjust: exact` |

### 3.2 Pixel Stand (`/admin/**`, `/e/:slug`)
| Route | Current View | Current Role / Purpose | Key UX Audit Finding |
|---|---|---|---|
| `/admin/home` | `AdminHome.vue` | Event list, status chips, inline create | Clean baseline, uses `Anuphan` + `16px/rounded-full` pills vs Clean Workspace `Noto Sans Thai` + `8–10px` radii |
| `/admin/positions` · `/admin/users` · `/admin/users/new` · `/admin/audit` | `PositionManager` · `UserManagement` · `UserCreateView` · `AuditLogView` | Global departments/rooms, user RBAC, audit log | `AuditLogView` fires un-debounced API calls per keystroke; mixed `<h1>`/`<h2>`/`PageHeader` hierarchy |
| `/admin/events/:eventId` | `EventOverview.vue` | Publish strip, 4 stats, 3-step checklist, QR | Missing page heading; does not surface whether `Side A` / `Side B` palettes are bound |
| `.../stands` | `StandConfigurator.vue` | Stand `rows × cols`, `5×5` plate geometry, blocked seats | Missing page heading; mixes `ที่นั่งต่อแถว` vs `หลัก`; hardcodes `แถว 1` hint even when alpha rows `A..I` |
| `.../palettes` | `PaletteManager.vue` | Palette CRUD, 12-color preset, JSON import/export | Creating a palette does **not** bind `Side A`/`Side B`, and `designer` lacks `MANAGE_EVENTS` to open `EventSettingsView` |
| `.../stunts` | `StuntManager.vue` | Scene cards, section/flat drag-order, `is_main` | Mixes `ฉาก`, `Stunts`, `โค้ดหลัก`; uses native `window.prompt` / `window.confirm` |
| `/admin/stunts/upload/:eventId` · `/admin/stunts/:stuntId/convert` | `StuntUploadWizard.vue` · `ImageConverter.vue` | Image-to-`5×5`-plate CIELAB/dither quantizer | `StuntUploadWizard` jumps out of `EventWorkspaceLayout` to `DashboardLayout`; ~350 LOC duplicated with feature drift; broken drag-drop |
| `/admin/stunts/:stuntId/studio` · `/admin/events/:eventId/stadium` | `PixelStudio.vue` · `StadiumPreview.vue` | Fullscreen `5×5` pixel editor & 3D WebGL preview | Empty-palette state points `designer` to inaccessible Settings route; hardcoded `#0b1220` in 3D view |
| `.../roster` · `/admin/staff-seats/assign/...` | `EventRosterHub.vue` · `SeatAssignPage.vue` | Seat map/table, classroom positions, CSV/XLSX import | Clicking `ลงชื่อ / เปลี่ยน` jumps out of `EventWorkspaceLayout` into `DashboardLayout` |
| `.../live` · `.../seat-viewer` · `.../exports` · `.../settings` | `LiveControl` · `AdminSeatViewer` · `ExportCenter` · `EventSettingsView` | Live queue/deck, staff seat check, ARQ PDF/Sheet/CSV/ZIP, event settings | `EventSettingsView` contains leftover cheer-stand copy (`แกลเลอรีหลังจบงาน`); `ExportCenter` vs `StuntManager` `is_main` limits (6 vs 16) unclear |
| `/e/:slug?` | `StudentViewer.vue` (`CueList`, `FocusMode`, `PlateGrid`) | Student mobile `5×5` plate cues + SSE live sync | `#FFFFFF` plate cells invisible on white cards (missing inset border); turning off live-follow leaves `liveActive` stuck |

> **Orphaned unrouted files (`[VERIFIED IN REPO]`):** `StudentRoomManager.vue` (574 LOC), `PositionExportView.vue` (309 LOC), and `StaffSeatManager.vue` (401 LOC) are completely unreferenced by any route or component.

---

## 4. Implementation Bug Register (`[BUG IN REPO — RECORD ONLY]`)

Per Authorization Rule 12, these bugs were verified in production source code and are recorded here for Phase 3 remediation planning (**none** are modified in Phase 1–2):

| ID | App | Location | Verified Defect | Impact |
|---|---|---|---|---|
| `BUG-ST-01` | Stand | [RehearsalSeatGrid.vue:579,749](../../../frontend/src/components/stand/RehearsalSeatGrid.vue#L579) + [stand.css:74](../../../frontend/src/styles/stand.css#L74) | `.rsg-issue-dot` (`7px`) uses `--st-danger: #f87171` (pastel pink) in dark Studio while `.rsg-seat--selected` uses `--st-accent` | Validation errors mimic pink prop indicators and collide with red selection/props |
| `BUG-ST-02` | Stand | [RehearsalSeatGrid.vue:500](../../../frontend/src/components/stand/RehearsalSeatGrid.vue#L500) | Fixed `minmax(2.6rem, 1fr)` column track width (`~1,510px` for 33 cols) with no fit-to-view mode | Clips 9×33 stand to ~17 columns in Studio at 1280px |
| `BUG-ST-03` | Stand | [BadgesView.vue:124-133,425](../../../frontend/src/views/stand/BadgesView.vue#L124-L133) | `badgePreviewList` slices `list.slice(0, 12)` when no seats are selected, with no `@media print` override or notice | Clicking `พิมพ์ป้าย A4` on a 297-seat stand silently prints only 12 badges |
| `BUG-ST-04` | Stand | [BadgesView.vue:434-435](../../../frontend/src/views/stand/BadgesView.vue#L434-L435) + [rehearsal_service.py:1949](../../../backend/services/stand/rehearsal_service.py#L1949) | Manual `assign_seat` sets `nickname = fullname`, and badge card renders both without `nickname !== fullname` guard | Student's full name prints twice on manual-assigned badges |
| `BUG-ST-05` | Stand | [AnalyticsView.vue:65-69](../../../frontend/src/views/stand/AnalyticsView.vue#L65-L69) | Floating-point multiplication `Math.ceil(entry.total * (1 + clampedBuffer / 100))` (`1 + 14/100 = 1.1400000000000001`) | `100` items at `14%` buffer rounds up to `115` (`+15`) instead of `114` (`+14`) |
| `BUG-ST-06` | Stand | [AnalyticsView.vue:126-151](../../../frontend/src/views/stand/AnalyticsView.vue#L126-L151) | Clicking `แก้` on a prop copies fields to create form; changing name creates a duplicate item, and changing `kind` mutates state keys without checking song references | Orphaned/broken state references in songs (`EQUIPMENT_MISMATCH`) |
| `BUG-ST-07` | Stand | [LiveConductorView.vue:167-240](../../../frontend/src/views/stand/LiveConductorView.vue#L167-L240) vs [rehearsal_service.py:2178](../../../backend/services/stand/rehearsal_service.py#L2178) | Conductor can run live cues during `lockdown`/`preparation` with zero warning that students get `403` on `/stand/e/:slug` | Staff conduct a live rehearsal while every student phone is locked out |
| `BUG-ST-08` | Stand | [SongbookView.vue:613](../../../frontend/src/views/stand/SongbookView.vue#L613) | Selecting another song in setlist overwrites right-hand metadata/lyrics form without a dirty-state check | Silent loss of unsaved tempo/lyrics edits |
| `BUG-ST-09` | Stand | [rehearsal_service.py:1538](../../../backend/services/stand/rehearsal_service.py#L1538) & [L1638](../../../backend/services/stand/rehearsal_service.py#L1638) | `get_row_sheet(source='draft')` lacks `try/except StandError` around `compile_timeline()`; `GalleryView` Mode 1 404s on pre-031 legacy published songs lacking `release_id` | One broken draft breaks layout-wide draft row/conductor sheets |
| `BUG-ST-10` | Stand | [LayoutBar.vue:53-69](../../../frontend/src/components/stand/LayoutBar.vue#L53-L69) & [SettingsView.vue:182-208](../../../frontend/src/views/stand/SettingsView.vue#L182-L208) | Duplicate layout creation forms when `layouts.length === 0`; missing `ws.canManageDesign` guard exposes submit button to `staff` (`403`) | Confusing duplicate UI and avoidable `403` errors |
| `BUG-ST-11` | Stand | [StandShell.vue:222-240](../../../frontend/src/layouts/stand/StandShell.vue#L222-L240) | Missing `กลับ PIRIvoice` (`exitToHost` `PIXEL_EXIT`) action in `StandShell` (present in Pixel shells) | Stand users inside PIRIvoice iframe have no host-exit button |
| `BUG-PX-01` | Pixel | [roles.json:14-21](../../../backend/config/roles.json#L14-L21) + [EventSettingsView.vue:171](../../../frontend/src/views/admin/EventSettingsView.vue#L171) + [PixelStudio.vue:1560](../../../frontend/src/views/admin/PixelStudio.vue#L1560) | `designer` has `MANAGE_PALETTES` & `MANAGE_STUNTS` but lacks `MANAGE_EVENTS` required to bind `palette_a_id` / `palette_b_id` in Settings | Designer deadlock when Admin has not bound Side A/B palettes; empty state points to inaccessible route |
| `BUG-PX-02` | Pixel | [router/index.ts:46-51,80-86](../../../frontend/src/router/index.ts#L46-L51) | `stunt-upload` and `staff-seat-assign` are nested under global `DashboardLayout` instead of `EventWorkspaceLayout` | Abruptly drops event sidebar and mobile `EventBottomNav` mid-workflow |
| `BUG-PX-03` | Pixel | [ImageConverter.vue:329,603](../../../frontend/src/views/admin/ImageConverter.vue#L603) & [StuntUploadWizard.vue](../../../frontend/src/views/admin/StuntUploadWizard.vue) | Dropzone copy says *"ลากวางหรือเลือกรูป"* without `@dragover.prevent` / `@drop.prevent`; `ImageConverter` worker listener lacks request-ID multiplexing | Dragging an image into browser navigates away from editor |
| `BUG-PX-04` | Pixel | [StudentViewer.vue:143-147](../../../frontend/src/views/viewer/StudentViewer.vue#L143-L147) & `PlateGrid.vue` | Turning off `ติดตามคิวสด` leaves `liveActive = true` passed into `FocusMode`; `#FFFFFF` plate cells have no inset border on white cards | `"คิวสด"` badge stays stuck & snaps cue; white plate patterns disappear on white background |
| `BUG-PX-05` | Pixel | [AuditLogView.vue:96](../../../frontend/src/views/admin/AuditLogView.vue#L96) & 10 admin views | Un-debounced `watch(q)` fires API request per keystroke; 13 native `window.confirm`/`window.prompt` calls across admin/studio views | Excess API load and jarring native browser dialogs inside iframe |
