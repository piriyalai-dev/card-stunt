# Phase 2 Visual Design System, Information Architecture & Thai Terminology — PIRIvoice Clean Workspace

**Status:** Phase 2 Deliverable (Design Baseline & Unified System for Approval Gate A)  
**Visual Baseline:** [`pirivoice-stand-visual-direction.html`](file:///home/singto1597/reports/pirivoice-stand-visual-direction.html) & Specification §11.5  
**Scope:** Shared Entry (`AppLauncher`), **PIRIvoice Stand** (`ระบบแสตนเชียร์`), and **Pixel Stand** (`ระบบแปรอักษรแผ่นป้าย`)

---

## 1. Visual Identity & Design Tokens (`PIRIvoice Clean Workspace`)

Both applications share one calm, high-legibility operational aesthetic: soft neutral-gray workspace (`#F5F6F8`), clean white panels (`#FFFFFF`), thin `1px` structural borders (`#DCE0E6`), single-family Thai UI typography (`Noto Sans Thai`) paired with tabular monospace (`JetBrains Mono`) for beats/timecodes/coordinates, and restrained PIRIvoice crimson (`#A92132`) reserved for one primary CTA per task area and active product navigation.

### 1.1 Approved Semantic Token Contract (`[PROPOSED UX FIX]`)

| Token | Light Workspace (Default) | Charcoal Studio (`[data-theme="dark"]`) | Role & Accessibility Rule |
|---|---|---|---|
| `--brand` | `#A92132` | `#D13B4E` (text/outline) · `#A92132` (filled CTA with `#FFF`) | Primary CTA button, brand logo mark, active cue indicator (Locked Owner Decision #1) |
| `--brand-hover` | `#891A29` | `#B8283B` | Hover state on primary CTA |
| `--brand-soft` | `#FCEBED` | `#422B36` | Active sidebar item / active cue card background tint |
| `--bg` | `#F5F6F8` | `#1B1E25` | Application canvas background (layered charcoal in dark mode, never pure `#000`) |
| `--surface` | `#FFFFFF` | `#272B34` | Cards, sidebars, inspector panels, modals |
| `--surface-subtle` | `#F0F2F5` | `#191C22` | Table headers, secondary tags, light monitor surround |
| `--monitor-bg` | `#EAEEF3` | `#111318` | Stand / Pixel monitor surround so white & colored cells pop cleanly |
| `--text` | `#20242C` | `#F0F2F5` | Primary body & heading text (`> 11:1` contrast) |
| `--text-muted` | `#626B78` | `#AEB6C5` | Secondary metadata & field hints (`>= 4.8:1` WCAG AA contrast on `--surface`) |
| `--border` | `#DCE0E6` | `#424956` | Standard `1px` panel and table dividers |
| `--border-strong` | `#A4ACB7` | `#76808F` | Input hover, swatch boundaries, empty cell borders |
| `--selection` | `#2563EB` | `#77A9FF` | **UI seat/plate selection & keyboard focus ring** — never reused for prop fill or errors |
| `--selection-soft` | `#EAF2FF` | `#233753` | Selected row/seat summary pill background |
| `--success` / `-soft` | `#237A50` / `#E8F5ED` | `#9BE3BD` / `#253C33` | Verified readiness, saved/published badge (`✓` + text) |
| `--warning` / `-soft` | `#A66313` / `#FFF4DF` | `#FFD08A` / `#45351F` | Non-blocking warnings, unpublished draft changes (`⚠` + text) |
| `--danger` / `-soft` | `#B42332` / `#FDECEE` | `#FF9DA9` / `#472A33` | Blocking errors & destructive actions (`!` + text; **never** a bare `#f87171` dot) |

### 1.2 Typography, Radii & Component Geometry
- **UI Font:** `'Noto Sans Thai', 'Leelawadee UI', Tahoma, system-ui, sans-serif` — replaces Pixel Stand's mixed `Anuphan` heading font so both apps feel unmistakably like one PIRIvoice suite. Never apply `uppercase` or positive `letter-spacing` to Thai text.
- **Numeric / Coordinate Font:** `'JetBrains Mono', ui-monospace, monospace` with `font-variant-numeric: tabular-nums` for `BPM`, `00:04`, beat counts, `A1`–`AG9` seat labels, and `5×5` plate coordinates.
- **Type Scale:** Page title `24px / 650` (`line-height: 1.35`), Studio cue/section title `17px / 650`, Panel heading `15px / 650`, Body & inputs `14px / 400–500` (`line-height: 1.5`; `16px` on `<768px` inputs to prevent iOS Safari auto-zoom), Compact timeline/secondary labels `12px / 500`.
- **Restrained Geometry:** Panel radius `10px`, button/input radius `8px`, tag/swatch radius `6px`, pixel cell radius `2px`. Eliminates Pixel Stand's oversized `16px–24px` / `rounded-full` pill clutter while keeping `>= 36–40px` desktop targets and `>= 44px` mobile touch targets.

### 1.3 Orthogonal Visual State Grammar (Solving the Pink-Dot & White-Cell Bugs)
Every stand seat (`1×1` in Cheer Stand) and plate sub-cell (`5×5` in Pixel Stand) separates five visual channels so they **never** overwrite or impersonate one another:
1. **Prop / Plate Fill (`background`):** Exact user-defined equipment/palette hex. Dual-hand props in Cheer Stand render as a crisp `50% / 50%` vertical split (`ขวา | ซ้าย` in audience view; reversed in student view). **White (`#FFFFFF`) always renders `box-shadow: inset 0 0 0 1px #C2C9D2`** so white cards/cells never vanish into white cards or light backgrounds.
2. **Lowered / Empty State:** Neutral `--monitor-cell-empty` (`#DFE3EA` in light, `#323741` in dark) — visually distinct from `#FFFFFF` white equipment.
3. **Blocked / Inactive Seat:** Diagonal hatch pattern + muted opacity (`ปิดใช้งาน`), skipped by paint/selection unless editing physical layout.
4. **UI Selection:** `2px` inset/outset `#2563EB` (`--selection`) outline + selection count pill (`เลือก 30 ที่นั่ง`), leaving the underlying red/pink/green/white fill 100% intact.
5. **Validation Issue Badge:** Corner high-contrast `!` badge (`#FFCF86` fill, `#5F3600` glyph, `1px` dark border) toggleable in clean audience preview, paired with a grouped plain-Thai explanation in the issue drawer.

---

## 2. Unified Information Architecture & Navigation

### 2.1 Shared Entry & Host Shell (`/launcher` & Sidebar Footer)
- **Unified App Launcher (`/launcher`):** Clean two-card PIRIvoice workspace selector with distinct iconography and plain-Thai purpose descriptions:
  1. **ระบบแสตนเชียร์ (PIRIvoice Stand):** จัดผังที่นั่ง แจกอุปกรณ์ซ้าย-ขวา ออกแบบท่าเชียร์ตามจังหวะเพลง ซ้อม และพิมพ์ใบคิวรายแถว/รายคน
  2. **ระบบแปรอักษรแผ่นป้าย (Pixel Stand):** ออกแบบภาพพิกเซลบนป้าย 5×5 แปลงรูปภาพเป็นรหัสสี ซ้อมเปิดแผ่นป้าย และส่งออกสมุดโค้ดรายที่นั่ง
- **Symmetric Host & App Switcher:** Every sidebar footer in both Stand and Pixel Stand provides consistent access to `สลับแอป (แสตนเชียร์ ↔ แปรอักษร)` and **`กลับสู่ PIRIvoice`** (`PIXEL_EXIT` iframe bridge, fixing `BUG-ST-11`).
- **Student Entry Clarity:** When a student visits `/`, if assigned to both systems (or via Stand QR `/stand/e/:slug` vs Pixel `/e/:slug`), the header clearly identifies whether they are viewing **คิวท่าเชียร์ประจำที่นั่ง** or **สมุดแผ่นป้ายแปรอักษร 5×5**.

### 2.2 PIRIvoice Stand Navigation — Task-Grouped Sidebar vs. Current 5 Tabs
In the current app, `StandView` cramming readiness counters + draft playback + equipment painting + zone/blocked editing into one screen (`ภาพรวมแสตน`), while `AnalyticsView` (`คลังอุปกรณ์ & จัดของ`) holds equipment types + packing in a separate tab, forces teachers to hunt across two tabs to set up props and across two tabs (`ใบเพลง` vs `ตรวจคิว & ใบพิมพ์`) to rehearse vs. print.

Following your preferred `pirivoice-stand-visual-direction.html` sidebar (`224px`), we organize project navigation around clear school preparation stages:

```mermaid
flowchart TD
  H["งานของฉัน (/stand)"] --> D["ภาพรวมงาน (Readiness & Next Step)"]
  D --> P1["เตรียมงาน · ผังแสตน (ขนาด โซน ที่นั่งปิดกั้น)"]
  D --> P2["เตรียมงาน · รายชื่อนักเรียน (จัดที่นั่ง สลับคน นำเข้า CSV ป้าย QR)"]
  D --> P3["เตรียมงาน · จัดการอุปกรณ์ (ชนิดอุปกรณ์ · แจกประจำที่นั่ง · ยอดสั่งและใบจัดของ)"]
  D --> S1["การแสดง · เพลงและท่าเชียร์ (ลำดับเพลง เนื้อร้อง ตั้งค่าจังหวะ)"]
  S1 --> ST["Stand Studio เต็มจอ (โหมดทั่วไป ↔ โหมดไทม์ไลน์)"]
  D --> S2["การแสดง · ตรวจสอบและซ้อม (ซ้อมดูภาพรวม/รายแถว & แก้ปัญหา)"]
  D --> S3["การแสดง · ควบคุมการแสดงสด (Live Conductor เต็มจอ)"]
  D --> DOC["เอกสาร · พิมพ์เอกสาร (สำหรับนักเรียน · พี่สตาฟ · ผู้คุมจังหวะ)"]
  D --> SET["ตั้งค่างาน (ข้อมูลงาน สมาชิก สถานะการเปิดให้นักเรียนดู นำเข้าข้อมูลเดิม)"]
```

**Why this 8-item grouped sidebar improves on the current 5-tab bar:**
1. **Zero extra clicks (flat single-level links with quiet group labels):** Every item is a 1-click destination—no nested accordions.
2. **Unifies all Equipment tasks in one place (`จัดการอุปกรณ์`):** Equipment types, per-seat hand assignment, and Buffer % packing lists live as 3 coherent tabs on one page instead of splitting seat painting into `StandView` and catalog/packing into `AnalyticsView`.
3. **Gives `ผังแสตน` its own calm workspace:** Physical dimensions, seat axis labels, blocked seats, and zones are configured once without risking accidental edits during show preview.
4. **Separates `ตรวจสอบและซ้อม` from `พิมพ์เอกสาร`:** Rehearsing with playback/metronome and printing A4 sheets for three different recipients are distinct jobs with different controls.

### 2.3 Pixel Stand Navigation — Same Visual System, Preserved Card-Stunt Workflow
Pixel Stand keeps its two-level structure (**Global Admin** vs **Event Workspace**) styled in the exact same `224px` PIRIvoice Clean Workspace shell, while fixing its shell-jumping and RBAC friction:

```text
Global Admin (/admin/*)
  รายการกิจกรรม (AdminHome)
  การจัดการกลาง
    ฝ่ายและห้องเรียน (PositionManager)
    ผู้ใช้งานและสิทธิ์ (UserManagement + inline/drawer UserCreate)
    บันทึกการใช้งาน (AuditLogView — debounced search)

Selected Event (/admin/events/:eventId/*)
  ← รายการกิจกรรม / [ชื่อกิจกรรม]
  ภาพรวมกิจกรรม (EventOverview — readiness + Side A/B status + QR)
  เตรียมผังและสี
    ผังแสตนและเพลท 5×5 (StandConfigurator)
    ชุดสีแผ่นป้าย Side A / B (PaletteManager — includes Side A/B binding!)
    จัดที่นั่งและห้องเรียน (EventRosterHub — inline drawer seat assign, no shell jump!)
  ออกแบบและควบคุมโชว์
    ฉากแปรอักษร (StuntManager — integrated "แปลงรูปเป็นพิกเซล" inside Event shell!)
      ↳ Pixel Studio เต็มจอ (/admin/stunts/:id/studio)
      ↳ มุมมองสนาม 3D เต็มจอ (/admin/events/:id/stadium)
    ควบคุมคิวสด (LiveControl)
    ตรวจป้ายรายที่นั่ง (AdminSeatViewer)
  เอกสารและตั้งค่า
    ส่งออกเอกสาร (ExportCenter — 12-code 3×4 sheet + per-seat PDF sharing one selectable/orderable code list)
    ตั้งค่ากิจกรรม (EventSettingsView)
```

---

## 3. Standardized Thai Terminology Dictionary

### 3.1 PIRIvoice Stand (`ระบบแสตนเชียร์`)
| Current / Internal Term | Standardized Thai UI Copy | Context & Rationale |
|---|---|---|
| `Studio v1` / `Legacy` song buttons | **`+ เพิ่มเพลง`** (single button) | Users never choose internal schema versions; existing unmigrated `030` songs show a subtle `เพลงรูปแบบเดิม` badge with a safe edit link |
| `โหมดไทม์ไลน์ (NLE)` / `Quick Step Table` | Segmented switch: **`ทั่วไป`** \| **`ไทม์ไลน์`** | Topbar mode switch on shared document (`โหมดทั่วไป` replaces separate Quick Step Table for beginners, while quick table view remains an optional list toggle if desired) |
| `ผ่าน PATCH /meta`, `(show_code)`, `(count_in_beats)` | **`ตั้งค่าเพลงและจังหวะ`**, **`รหัสลำดับโชว์`**, **`จังหวะนับเข้าก่อนเริ่ม`** | Zero HTTP verbs or DB column names in user forms |
| `ภาพจริงจากท่า` / `สีเป้าหมาย` | **`ภาพที่แสดงได้จริง`** / **`ภาพที่ต้องการ`** | Clarifies physical resolved reality vs. intended target design |
| `มุมพี่สตาฟ` / `มุมเด็ก` | **`มุมมองผู้ชม (หน้าแสตน)`** / **`มุมมองนักเรียน (บนแสตน)`** | Explicit physical vantage point + front-of-stand orientation bar |
| `ผูกกับคิวที่เลือก` / `วางบนแทรกคำร้องที่หัวอ่าน` | **`ใช้คำร้องนี้เป็นสัญญาณเริ่มท่า`** / **`วางคำร้องลงไทม์ไลน์ที่จังหวะปัจจุบัน`** | Distinguishes cue trigger association from independent timed lyric blocks |
| `ปกติ` / `Ripple` / `Rolling` | **`รูปแบบแก้เวลา: ปกติ (เลื่อนเฉพาะท่าหลัก)`** / **`ซิงก์คำร้องและท่าเสริมตาม`** / **`ขยับรอยต่อสองท่า`** | Truthful to gapless `main_clips` engine semantics |
| `Overlay Track` / `Sections` / `Saved Pattern` | **`แทรกท่าเสริม`** / **`ท่อนเพลง`** / **`ท่าที่บันทึกไว้`** | Plain Thai choreography terms |
| `retrigger` / `movement_confirmed` | **`สั่งทำท่าซ้ำในคิวนี้`** / **`ตรวจทานท่านี้แล้ว`** | Placed under `รายละเอียดเพิ่มเติม` so beginners are not overloaded |
| `EQUIPMENT_MISMATCH` | **`อุปกรณ์ประจำที่นั่งไม่ตรงกับท่าที่สั่ง`** | Technical code shown only inside expandable diagnostic details |
| `ล็อก` (`lockdown`) | **`ปิดไม่ให้นักเรียนดูชั่วคราว (ล็อกก่อนแสดง)`** | Explains actual effect (blocks student `/stand/e/:slug` & staff edits; head/designer can still edit) |
| `Manual / Hold` · `Local Auto-BPM` · `seq 14` | **`กดเลื่อนคิวเอง`** · **`เดินคิวอัตโนมัติตาม BPM`** · *(hide raw `seq`)* | Clear live-deck transport controls |

### 3.2 Pixel Stand (`ระบบแปรอักษรแผ่นป้าย`)
| Current Mixed Terms | Standardized Thai UI Copy | Context & Rationale |
|---|---|---|
| `ฉาก (Stunts)` / `โค้ด` / `แผ่นโค้ด` | **`ฉากแปรอักษร`** (scene) · **`ฉากหลัก (พิมพ์ลงใบประจำที่นั่ง)`** (`is_main`) | Consistent scene noun; explains what `is_main` controls |
| `เพลท` / `ช่องย่อย/แถว` / `ป้าย 5×5` | **`แผ่นป้ายพิกเซล (5×5 ช่องย่อยต่อที่นั่ง)`** | Clarifies how 1 student seat maps to 25 pixel sub-cells |
| `ที่นั่งต่อแถว` vs `หลัก` | **`หลัก (คอลัมน์)`** & **`แถว`** | Matches `StandSeatTab`, `AdminSeatViewer`, and `StadiumPreview` |
| `Side A` / `Side B` | **`ชุดสีด้านหน้า (Side A)`** / **`ชุดสีด้านหลัง (Side B)`** | Connects abstract palette slots to physical two-sided card plates |
