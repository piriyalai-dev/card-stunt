# Phase 2 Interaction Specification, Shared Mode Contract & Refinements from Reference

**Status:** Phase 2 Deliverable (Workflow & Interaction Contract for Approval Gate A)  
**Scope:** Stand Studio (`โหมดทั่วไป` ↔ `โหมดไทม์ไลน์`), Stand Operational Pages, and Pixel Stand Workflows

---

## 1. Stand Studio Dual-Mode Contract (`โหมดทั่วไป` ↔ `โหมดไทม์ไลน์`)

### 1.1 One Canonical Choreography Document (`TimelineSourceDoc v1`)
Default Mode and Advanced Mode are **two synchronized editing projections over the exact same `TimelineSourceDoc v1` in-memory store** (`main_clips`, `lyric_blocks`, `lyric_sync_locked`, `overlay_tracks`, `sections`, song `bpm`/`meter`/`count_in_beats`/`lyrics`, and layout `equipment`/`zones`).

```mermaid
flowchart TB
  DOC["Shared Choreography Document (TimelineSourceDoc v1)"]
  COMP["Deterministic Beat Compiler (Two-Register Hand Reducer)"]
  DEF["โหมดทั่วไป (Default Cue-Card Workspace)"]
  ADV["โหมดไทม์ไลน์ (Advanced CapCut/Premiere Workspace)"]

  DOC --> COMP
  COMP --> DEF
  COMP --> ADV
  DEF -- "Shared Undoable Ops + Complex-Timing Guard" --> DOC
  ADV -- "Full Precision NLE + Overlay/Wave/Lyric Ops" --> DOC
```

### 1.2 Lossless Mode-Switching Invariants (`[PROPOSED UX FIX]`)
1. **Zero Data Mutation on Switch:** Clicking `ทั่วไป | ไทม์ไลน์` in the Studio topbar never writes to the server, never publishes, never deletes or flattens `overlay_tracks` / `lyric_blocks` / `sections`, and never clears Undo/Redo history.
2. **Preserved Context:** Switching modes preserves:
   - Active `selectedClipId` (`BaseStateClip` on `main_clips`),
   - Current `playheadBeat` and play/pause state,
   - Selected physical seats (`selectedSeats`),
   - Active view toggles (`ภาพที่แสดงได้จริง | ภาพที่ต้องการ`, `มุมมองผู้ชม | มุมมองนักเรียน`),
   - Shared 50-step Undo/Redo stack (`Ctrl/Cmd+Z`, `Ctrl/Cmd+Shift+Z`) and dirty/save status.
3. **Truthful Preview in Default Mode:** Even when `โหมดทั่วไป` hides multitrack lanes, its central stand monitor and cue thumbnails render the **canonical merged compiler output** (including any active `overlay_tracks` wave/zone actions and `lyric_blocks` signals at that beat).
4. **Plain-Thai Complex-Timing Guardrail in Default Mode (Requirement 3):**
   - If a cue overlaps or precedes independently timed `lyric_blocks` or `overlay_tracks`, the cue card and right inspector show a calm pill: `มีท่าเสริม/จังหวะคำร้องเชื่อมอยู่ · ดูในไทม์ไลน์`.
   - When a user in Default Mode changes `ระยะเวลา (จังหวะ)`, deletes, or reorders a cue whose boundary change (`Δ beats` at `pivotEnd`) would affect existing `lyric_blocks` or `overlay_tracks`, the editor presents a clear 3-button Thai confirmation dialog **before** applying:
     1. **`เลื่อนคำร้องและท่าเสริมตามไปด้วย (แนะนำ)`** — Applies `rippleTrimBaseClip` / `rippleDeleteBaseClip` so synced lyrics and waves stay aligned with subsequent cues.
     2. **`ขยับเฉพาะท่าเชียร์หลัก`** — Applies `trimBaseClip` (`Normal`), keeping timed lyrics/overlays at their original beat numbers (with warning if any clip would exceed song end).
     3. **`เปิดดูในโหมดไทม์ไลน์`** — Cancels the edit and switches directly to `โหมดไทม์ไลน์` focused on that cue boundary.
   - When the song has **only** `main_clips` (typical beginner/teacher workflow), duration/add/delete edits apply immediately in 1 click with zero popups!

---

## 2. Teacher-Friendly Default Studio (`โหมดทั่วไป`) — Common Tasks Without Jargon

### Task A: "พอร้องถึงคำนี้ ให้น้อง 30 คนยกป้ายสีแดงมือซ้าย 8 จังหวะ" (< 45 seconds)
1. Click **`+ เพิ่มท่าเชียร์`** in the cue list → creates a new cue (`8 จังหวะ` default) and selects it.
2. Drag across the desired region on the full `9 × 33` fit-to-view stand (or click a Row/Column header or Zone chip). Toolbar confirms: `เลือก 30 จาก 297 ที่นั่ง`.
3. Choose **มือของนักเรียน: `ซ้าย`**, click the **`แพลกขาว-แดง · ด้านสีแดง`** swatch below the monitor (or in the right panel), and confirm action **`ยกป้ายขึ้น`**.
4. **Live Pre-Apply Compatibility Check:** Before or upon applying, the inspector states:
   - If all 30 seats hold `แพลกขาว-แดง` in the left hand → `✓ ทั้ง 30 ที่นั่งมีอุปกรณ์ตรงกัน` → click **`ใช้กับ 30 ที่นั่ง`** (or paint directly in `ระบายสี` brush mode).
   - If 3 seats lack the prop → `ทำได้ 27 ที่นั่ง · อีก 3 ที่นั่งไม่มีแพลกขาว-แดงที่มือซ้าย [เลือกเฉพาะ 27 ที่นั่งที่ทำได้] [ดู 3 ที่นั่งที่มีปัญหา]`.
5. Under **ตั้งค่าท่าเชียร์**, set **เริ่มเมื่อ: `ถึงคำร้อง`** → select `"โรงเรียนพิริยาลัยนั้นใหญ่ยิ่ง"`, and keep **ระยะเวลา: `8 จังหวะ`** (`≈ 4.0 วินาที ที่ 120 BPM`).
6. Press **`▶ เล่น`** to watch the full 297-seat stand play with optional metronome clicks.

### Task B: Resolving an Equipment Mismatch (`73 รายการ`) Without Technical Codes
1. Status bar below the stand shows: `⚠ พบปัญหาอุปกรณ์ไม่ตรง 73 ที่นั่งในท่าที่ 1 — ต้องแก้ก่อนเผยแพร่` + button **`ดูและแก้ไขปัญหา`**.
2. Clicking opens the **Grouped Issue Drawer** (grouped by root cause instead of 73 repetitive lines):
   - **Root cause summary:** `ท่าที่ 1 สั่งยก "สมุดชมพู-เขียว (ด้านสีชมพู)" มือซ้าย แต่ที่นั่ง A1–K7 (73 ที่นั่ง) ถือเฉพาะ "แพลกขาว-แดง" ที่มือซ้าย`
   - **Safe recovery actions:**
     1. **`เลือกทั้ง 73 ที่นั่งเพื่อเปลี่ยนท่าในคิวนี้`** (selects the exact 73 seats so the teacher can switch them to a valid prop/hand in 1 click),
     2. **`ไปหน้าจัดการอุปกรณ์ประจำที่นั่ง`** (if the physical prop distribution needs updating),
     3. Expandable `รายละเอียดทางเทคนิค ▾` (`EQUIPMENT_MISMATCH · slice 0 · beat 0`) tucked away for admins.

---

## 3. Approachable Professional Advanced Studio (`โหมดไทม์ไลน์`)

Inspired by **Premiere Pro's** clear 4-zone spatial layout (Left Tools/Assets · Central Program Monitor · Right Context Inspector · Bottom Multitrack Timeline) and **CapCut's** readable labels, magnetic snapping, and approachable clip controls:
- **Left Tool & Asset Bin (collapsible `[`):** 4 clean tabs (`อุปกรณ์และสี`, `ท่าที่บันทึกไว้`, `เนื้อร้อง`, `โซนที่นั่ง`). In `เนื้อร้อง`, the two actions are explicitly differentiated:
  - `ใช้เป็นสัญญาณของคิวที่เลือก` (sets `BaseStateClip.line` & `signal` without creating a timeline block),
  - `+ วางบล็อกคำร้องที่จังหวะปัจจุบัน` (places an independent `LyricTimelineBlock` on the `คำร้องตามจังหวะ` track).
- **Central Stand Monitor:** Same full 9×33 fit-to-view canvas + zoom (`100%` / `150%` / `200%`), `แสดงจริง | ภาพที่ต้องการ`, `มุมมองผู้ชม | มุมมองนักเรียน`, `เงาท่าก่อนหน้า` (onion skin), and synchronized beat/timecode transport (`00:04 · จังหวะ 8 / 24 · 120 BPM · 4/4`).
- **Context-Sensitive Right Inspector (collapsible `]`):** Adapts cleanly to whichever object is selected (`คิวหลัก`, `บล็อกคำร้อง`, `คลิปท่าเสริม / ท่าเวฟ`, or `ท่อนเพลง`), with a dedicated `ปัญหา (Issues)` drawer toggle so validation lists never crowd out clip properties.
- **Multitrack Beat Timeline (resizable height):**
  - Clean toolbar: `↖ เลือก` · `✂ แบ่งคิวที่หัวอ่าน` · `ทำซ้ำ` · `รวมคิว` · `ลบ` · `+ เพิ่มคิว` · `⚡ สร้างท่าเวฟ` · **`รูปแบบแก้เวลา: ปกติ ▾`** (plain-Thai dropdown explaining Normal / Ripple / Rolling) · `แม่เหล็กจังหวะ` · Timeline Zoom `− / +`.
  - Collapsible semantic lanes: `ท่อนเพลง` (`#665480`), `คำร้องตามจังหวะ` (`#304E7C` + Sync-Lock toggle), `ท่าเชียร์หลัก` (`#284A40`, selected `#336B58` with `#9BE3BD` outline), and `แทรกท่าเสริม 1..N` (`#805C3C` + Mute & Sync-Lock toggles, Wave `⚡` badge, and `แตกเวฟเป็นคลิปแยก` support).

---

## 4. Significant Refinements from `pirivoice-stand-visual-direction.html` & Why They Are Better

We preserved the exact visual identity, palette, typography, card style, and calm composition of `pirivoice-stand-visual-direction.html`, while making **seven evidence-backed improvements**:

| # | Area | Supplied HTML Reference (`v1.1`) | Proposed Refinement (`Phase 2`) | Why It Is Better (Usability / Space / Accuracy) |
|---|---|---|---|---|
| 1 | **Dual-hand & white prop rendering** | Single flat CSS color per `.pixel` cell | Split `50% / 50%` cell fill (`ขวา \| ซ้าย` from audience view; reversed in student view) + `#C2C9D2` inset border on white + diagonal hatch on blocked seats | Accurately represents real students holding two different props simultaneously (`rehearsal.py:133-138`) and keeps white props visible on light surfaces |
| 2 | **Outer coordinate axes & semantic zoom** | Bare `9 × 33` pixel matrix with no row/column labels | Compact outer axis headers (`แถว 9..1` + `หลัก A..AG`) at `พอดีแสตน` (`100%`), revealing per-seat codes (`A1`) at `150%+` zoom or on hover/click | Lets teachers and row staff locate physical rows/columns (`แถว 9`, `A1`) without cluttering the `19px` overview cells or clipping 33 columns at `1280px` |
| 3 | **Short-laptop viewport (`1280×760` / `1366×650`)** | Left Cue Rail (`208px`) shrinks monitor width or hides cue thumbnails via media query | Retains **Layout A (Left Cue Rail)** as baseline *and* provides **Layout B (Compact Bottom Cue Filmstrip)** for side-by-side comparison | On `1280×760` / `1366×650` screens, Layout B reclaims `208px` of horizontal width so all 33 columns render ~28% larger (`~25px` vs `~19px` cells) while keeping cue thumbnails visible |
| 4 | **Truthful gapless `Main` & Complex-Cue Guard** | Static mock timing labels | Live `TimelineSourceDoc v1` evaluator + plain-Thai confirmation when editing a Default cue that overlaps timed lyrics/overlays | Prevents silent desynchronization of waves/lyrics while keeping simple songs 100% popup-free |
| 5 | **Orthogonal Theme × Mode** | Default = Light only, Advanced = Dark only | Default defaults to **Light** and Advanced defaults to **Charcoal**, while both support clean Light & Charcoal rendering | Satisfies Spec §11.1 & §11.5.1 (*"dark mode must not be a prerequisite for using Advanced"*) for bright outdoor bleachers vs. indoor editing |
| 6 | **Complete Stand operational pages** | Only 3 management screens mocked (`Projects`, `Dashboard`, `Songs`) | Complete interactive designs for `ผังแสตน`, `รายชื่อนักเรียน` (swap + CSV + full QR print), `จัดการอุปกรณ์` (3 tabs + exact integer Buffer %), `ตรวจสอบและซ้อม`, `พิมพ์เอกสาร` (3 recipient modes), `ควบคุมการแสดงสด` (with lockdown student alert), `SeatReview`, and `ตั้งค่างาน` | Covers every real route in `router/stand.ts` and eliminates the verified silent-12-badge and `Buffer %` traps |
| 7 | **Pixel Stand (`card_stunt`) unification** | Not included in HTML reference | Full PIRIvoice Clean Workspace suite for Pixel Stand (`5×5` plate geometry, direct Side A/B palette binding on `PaletteManager`, in-shell unified Image Converter, `Pixel Studio`, `LiveControl`, `ExportCenter`, `StudentViewer`) | Fixes shell-jumping (`BUG-PX-02`), designer palette deadlock (`BUG-PX-01`), and invisible white plate cells (`BUG-PX-04`) without forcing Pixel Stand into a song/beat timeline |

---

## 5. Pixel Stand Distinct Workflows Preserved & Improved

Pixel Stand is **not** forced into Cheer Stand's beat timeline or dual-hand prop model. Its distinct **card-stunt (`5×5` sub-cell plate)** workflows are preserved and streamlined:
1. **Direct Side A / Side B Binding in `ชุดสีแผ่นป้าย` (`PaletteManager`):** Displays two prominent top slots (`ชุดสีด้านหน้า Side A` and `ชุดสีด้านหลัง Side B`) right inside `PaletteManager` so designers can see and bind (or request binding depending on Gate A RBAC decision) without hunting in `EventSettingsView`.
2. **In-Shell Unified `แปลงรูปภาพเป็นพิกเซล`:** Merges the divergent `StuntUploadWizard` and `ImageConverter` workflows inside `EventWorkspaceLayout` (preserving sidebar context), featuring working drag-and-drop, locked stand aspect crop, CIELAB ΔE2000 + Floyd–Steinberg/Bayer dither preview, color allowlist checkboxes, and 1-click handoff into `Pixel Studio`.
3. **In-Shell Seat Assignment Drawer (`จัดที่นั่งและห้องเรียน`):** Clicking a seat on `StandSeatTab` opens a contextual right drawer / modal with PIRIvoice student search and 409 move/swap resolution instead of jumping out to `DashboardLayout`.
4. **Clear Print Limits in `ฉากแปรอักษร` & `ส่งออกเอกสาร`:** Explicitly labels `ฉากหลัก` (`is_main`) with live counters showing suitability for **ใบป้ายประจำที่นั่ง/โพยรายที่นั่ง A4 (12 โค้ด/แผ่น · 3 คอลัมน์ × 4 แถว · เกินขึ้นแผ่นใหม่รายคน)** vs **แผ่นโค้ด 3×4 + QR (12 โค้ด/หน้า · ใช้รายการและลำดับร่วมกัน)**.
