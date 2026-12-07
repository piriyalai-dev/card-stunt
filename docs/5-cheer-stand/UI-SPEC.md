# UI-SPEC — ระบบแสตนเชียร์ & Stand Studio

> **อัปเดต 2026-12-05 (ADR-015 Hybrid Theme):**
> - **โทนสว่าง (`.stand-root`, `✅ Implemented` ตาม ADR-013):** ใช้สำหรับหน้าจัดการข้อมูล เอกสารพิมพ์ และหน้าทบทวนน้องทั้งหมด (`ProjectHome`, `StandView`, `SongbookView`, `GalleryView`, `AnalyticsView`, `BadgesView`, `SettingsView`, `SeatReview`)
> - **โทนมืดระดับสตูดิโอ (`.stand-studio-dark` ภายใน `.stand-root`, ADR-015):** ใช้ในหน้าเต็มจอ **`StandStudioView`** (`✅ Implemented Phase 3`) และ **`LiveConductorView`** (`✅ Implemented Phase 5`) เพื่อให้สีอุปกรณ์บนผังแสตนและไทม์ไลน์หลายแทร็กคมชัด
> - **ขอบเขต:** หน้าใหม่ทั้งหมดใต้ `/stand/**` — ห้ามใช้ layout/component ของ Pixel (`SEP-5`)
> - **สถานะ:** `✅ Implemented` (มีในโค้ดปัจจุบัน) · `📋 Accepted (Phase N)` (แผน Redesign v2.1) · `⏸️ Deferred`

---

## 1. หลักการออกแบบ

1. **Hybrid Theme ตามบริบทงาน (ADR-015)** — โทนสว่างสะอาดตาสำหรับงานจัดการ/พิมพ์ A4/มือถือน้อง และโทนมืด (`.stand-studio-dark`: `#09090b` / `#121214`) เฉพาะจอ Studio ตัดต่อโชว์และจอกำกับซ้อมสด
2. **แบนเรียบ ไม่มี gradient/glow** — เงาใช้ได้แค่ 1px hairline; สีคณะเป็น accent เดียว
3. **แยกหน้าที่แต่ละหน้าอย่างเด็ดขาด** — ผังภาพรวม/แจกของ/โซนอยู่ที่ `StandView`, ลำดับเพลง/BPM/เนื้อร้องอยู่ที่ `SongbookView`, การตัดต่อไทม์ไลน์และคิวอยู่ที่ `StandStudioView` เต็มจอ (ไม่มีผังและฟอร์มใส่ท่าปะปนในหน้าใบเพลง)
4. **ตัวเลข/รหัสใช้ mono (`tabular-nums`)** — เวลา, BPM, beats, รหัสเฟรม, ป้ายที่นั่ง
5. **รองรับทั้งมืออาชีพและมือใหม่** — Studio มีทั้ง Multi-track NLE Timeline และโหมดตารางคิวอย่างง่าย (`Quick Step Table`)
6. **มือถือก่อนสำหรับ `SeatReview`** — ปุ่ม ≥44px, โหมดตามคิวสดแยกจาก Auto-BPM ในเครื่อง, กันซูมพลาด

---

## 2. Design tokens (เจ้าของนิยาม: ที่นี่)

### 2.1 สี (Hybrid Theme: `.stand-root` Light + `.stand-studio-dark` Dark)

**1) ฐานโทนสว่าง (`.stand-root` — `✅ Implemented` ใน `frontend/src/styles/stand.css`, ADR-013 + PIRIvoice Clean Workspace):**
```css
.stand-root {
  --st-bg: #f5f6f8;
  --st-panel: #ffffff;
  --st-panel-2: #f0f2f5;
  --st-hover: #f0f2f5;
  --st-line: #dce0e6;
  --st-line-strong: #a4acb7;
  --st-text: #20242c;
  --st-text-2: #626b78;
  --st-text-3: #626b78;
  --st-white: #ffffff;
  --st-brand: #a92132;
  --st-brand-hover: #891a29;
  --st-brand-soft: #fcebed;
  --st-brand-text: #a92132;
  --st-brand-ink: #ffffff;
  --st-accent: #a92132;
  --st-accent-ink: #ffffff;
  --st-selection: #2563eb;
  --st-selection-soft: #eaf2ff;
  --st-ok: #237a50;
  --st-ok-soft: #e8f5ed;
  --st-warn: #a66313;
  --st-warn-soft: #fff4df;
  --st-danger: #b42332;
  --st-danger-soft: #fdecee;
  --st-info: #2563eb;
  --st-draft: #626b78;
  --st-staff: #a66313;
  --st-published: #237a50;
  --st-r-panel: 10px;
  --st-r-ctl: 8px;
  --st-r-tag: 6px;
  --st-space: 4px;
  --st-ease: cubic-bezier(.2,.7,.3,1);
  --st-fast: 120ms;
  --st-normal: 180ms;
}
```

**2) Scope โทนมืดสำหรับ Studio & Live Conductor (`.stand-root .stand-studio-dark` — `✅ Implemented (Phase 3A)` ใน `frontend/src/styles/stand.css`, ADR-015 + Clean Workspace Charcoal):**
```css
.stand-root .stand-studio-dark {
  --st-bg: #1b1e25;
  --st-panel: #272b34;
  --st-panel-2: #191c22;      /* พื้นรองใน panel / timeline track */
  --st-hover: #303641;
  --st-line: #424956;
  --st-line-strong: #76808f;
  --st-text: #f0f2f5;
  --st-text-2: #aeb6c5;
  --st-text-3: #aeb6c5;
  --st-white: #f0f2f5;
  --st-brand: #a92132;
  --st-brand-hover: #b8283b;
  --st-brand-soft: #422b36;
  --st-brand-text: #d13b4e;
  --st-brand-ink: #ffffff;
  --st-accent: #a92132;       /* project accent override ใช้เฉพาะ badge/dot ไม่ทับ brand/selection/status */
  --st-accent-ink: #ffffff;
  --st-selection: #77a9ff;
  --st-selection-soft: #233753;
  --st-ok: #9be3bd;
  --st-ok-soft: #253c33;
  --st-warn: #ffd08a;
  --st-warn-soft: #45351f;
  --st-danger: #ff9da9;
  --st-danger-soft: #472a33;
  --st-info: #77a9ff;
  --st-draft: #aeb6c5;
  --st-staff: #ffd08a;
  --st-published: #9be3bd;
}
```

- **สีช่องผัง** มาจากสีอุปกรณ์/หน้าสี (`equipment.items[*].states` / `props.color_hex`); ตัวอักษรบนช่องคำนวณ contrast (`#000`/`#fff`)
- **สีคณะ** ใช้เฉพาะ accent (active tab, ปุ่มหลัก, badge, progress) — ห้ามใช้เป็นพื้นทั้งหน้า
- **ห้าม** ใช้ Tailwind token ของ Pixel (`bg-brand`, `bg-canvas`, `text-ink-*`) ในหน้า stand

### 2.2 ฟอนต์

| บทบาท | ฟอนต์ | น้ำหนัก | ขนาด |
|---|---|---|---|
| UI หลัก (`✅ Implemented`) | `Noto Sans Thai` (ระบบ) | 400/500/600 | 12/13/14/16 px |
| หัวข้อ/ตัวเลขใหญ่ | `Noto Sans Thai` 600 | | 20/28 px |
| รหัส/เวลา/BPM/ป้ายที่นั่ง (`✅ Implemented`) | `JetBrains Mono` (self-host) | 400/500 | 10/11/12 px |
| fallback | `system-ui, sans-serif` / `ui-monospace, monospace` | | |

- self-host `JetBrains Mono` woff2 ใต้ `frontend/public/fonts/stand/` — ไม่พึ่ง CDN ภายนอก (`Prompt` เก็บเป็น reference เดิมสำหรับ PDF worker)
- **ห้าม** `text-transform: uppercase` กับข้อความไทย; letter-spacing 0
- line-height 1.45 (UI), 1.2 (หัวข้อ), `tabular-nums` กับเวลา/beat/รหัสที่นั่ง

### 2.3 ระยะ/รัศมี/เส้น

- spacing: 4/8/12/16/24/32; panel padding 12; gap 8
- radius: panel 8, control 6, tag 4
- border 1px `--st-line`; hover `--st-line-strong`
- focus ring: `outline: 1px solid var(--st-text-2); outline-offset: 2px`
- scrollbar 8px `#27272a`

---

## 3. App shell & navigation

### 3.1 โครง (desktop ≥1024px)

```
┌──────────── 264px ────────────┬─────────────────────────────────────────────┐
│ ● ชื่องาน · คณะสี              │  header 48px: [งาน ▾] [lifecycle badge]     │
│                               │               [ดูภาพรวม | แก้ไข] [โรงหนัง]  │
│  แสตนเชียร์                    │                                             │
│  ใบเพลง                        │                                             │
│  แกลเลอรี                      │       main (max-width 1440, padding 16)     │
│  วิเคราะห์                     │                                             │
│  ป้ายประจำตัว                  │                                             │
│                               │                                             │
│  ─────────────                │                                             │
│  ตั้งค่าแสตน                    │                                             │
│  สมาชิก · สิทธิ์                │                                             │
│  (ผู้ใช้ + role)               │                                             │
└───────────────────────────────┴─────────────────────────────────────────────┘
```

### 3.2 โครง (mobile <768px)

- top bar 48px: back/project name, lifecycle badge, ⋮
- bottom nav 5 แท็บ (icon + label 10px); "ตั้งค่า" อยู่ใน ⋮
- หน้า studio/cinema/conductor = fullscreen ไม่มี nav

### 3.3 Routes

| path | หน้า | ธีม | ใคร | สถานะ |
|---|---|---|---|---|
| `/launcher` | App picker (Pixel / Stand) | Light | non-student — ครั้งแรก + เปิดจากเมนูได้ตลอด | `✅ Implemented` |
| `/stand` | `ProjectHome` (งานของฉัน) | Light | ทุกคนที่ล็อกอิน | `✅ Implemented` |
| `/stand/:projectId/stand` | `StandView` (แท็บ 1: ภาพรวมแสตน) | Light | membership | `✅ Implemented (Phase 2)` (4 การ์ด + 3 โหมดผัง) |
| `/stand/:projectId/songs` | `SongbookView` (แท็บ 2: ใบเพลง) | Light | membership | `✅ Implemented (Phase 2)` (แยกเฉพาะลำดับ/BPM/เนื้อร้อง + `LegacyCueSheetDrawer`) |
| `/stand/:projectId/gallery` | `GalleryView` (แท็บ 3: ตรวจคิว & ใบพิมพ์) | Light | membership | `✅ Implemented (Phase 5)` (ครบ 3 มุมมองพิมพ์ A4 + `published`/`draft`) |
| `/stand/:projectId/analytics` | `AnalyticsView` (แท็บ 4: คลังอุปกรณ์ & จัดของ) | Light | membership | `✅ Implemented (Phase 2)` (คลังอุปกรณ์ + Buffer % & จัดของรายแถว) |
| `/stand/:projectId/badges` | `BadgesView` (แท็บ 5: จัดคน & ป้ายชื่อ) | Light | membership | `✅ Implemented (Phase 2)` (ประวัติสลับ + QR ปลอด PII) |
| `/stand/:projectId/settings` | `SettingsView` (ตั้งค่าแสตน) | Light | STAND_ADMIN/DESIGN/staff | `✅ Implemented (Phase 2)` (ปุ่ม lifecycle ตรง `LIFECYCLE_ALLOWED`) |
| `/stand/:projectId/studio/:songId` | `StandStudioView` (fullscreen NLE) | Dark (`.stand-studio-dark`) | STAND_REHEARSAL_EDIT / STAND_DESIGN | `✅ Implemented (Phase 3)` |
| `/stand/:projectId/live` | `LiveConductorView` (fullscreen) | Dark (`.stand-studio-dark`) | STAND_LIVE | `✅ Implemented (Phase 5)` |
| `/stand/e/:slug` | `SeatReview` (หน้าทบทวนน้อง) | Light | student | `✅ Implemented (Phase 5)` (Live sync + Finding #2 overview recheck + Practice `0.5x..1.15x` + TTL 12h) |
| `/stand/:projectId/cinema` | `CinemaPlayer` (fullscreen) | Dark | membership | `⏸️ Deferred` |
| `/stand/showcase/:slug` | `ShowcaseView` | Light | student (lifecycle showcase) | `⏸️ Deferred` |

> **ชื่อ 5 แท็บใน `StandShell.vue` (`✅ Implemented Phase 2`):** **`ภาพรวมแสตน · ใบเพลง · ตรวจคิว & ใบพิมพ์ · คลังอุปกรณ์ & จัดของ · จัดคน & ป้ายชื่อ`** (คง path และ 5 แท็บเดิม)

> **App picker:** ผู้ใช้ admin/designer/staff เห็นหน้าเลือก Pixel vs Stand ครั้งแรกหลังล็อกอิน
> จำ choice ต่อบัญชีใน localStorage (ครั้งแรกครั้งเดียว) และสลับได้จากเมนูของทั้งสองฝั่ง
> `/` จะพาไปฝั่งที่จำไว้ · `/admin` และ `/stand` เข้าฝั่งนั้นตรง ๆ ได้

### 3.4 Lifecycle badge (ทุกหน้า)

| lifecycle | ป้าย | สี |
|---|---|---|
| preparation | `เตรียมงาน` | `--st-draft` |
| rehearsal | `ซ้อม` | `--st-warn` |
| lockdown | `ล็อก` | `--st-danger` |
| showcase | `หลังจบงาน` | `--st-published` |

---

## 4. หน้าจอ: ProjectHome (`/stand`)

- การ์ดงาน: ชื่อ, คณะสี (dot สี), ปี, lifecycle badge, จำนวนเพลง/เฟรม
- ปุ่ม `เปิดงาน` / `สร้างงานใหม่` (ถ้ามีสิทธิ์)
- empty state: "ยังไม่มีงาน — สร้างงานแรก" + คำอธิบายสั้น
- loading: skeleton 3 การ์ด; error: retry

---

## 5. แท็บ 1: ภาพรวมแสตน (`StandView`)

> **สถานะ:** `✅ Implemented (Phase 2)` — แถบสรุปความพร้อมโชว์ 4 การ์ด + ผังแสตนขนาดใหญ่สลับได้ **3 โหมดในบริบทเดียว**:
> 1. `▶ เล่นพรีวิวโชว์` — พรีวิวลำดับเพลง/คิว/สีอุปกรณ์บนผังพร้อมป้าย 4 ด้านและ focus ที่นั่ง
> 2. `🎒 ระบายแจกอุปกรณ์` — เลือกอุปกรณ์และมือ (`ซ้าย`/`ขวา`/`สองมือ`) แล้วลากระบายแจกให้แต่ละที่นั่ง (บันทึกพร้อม OCC `equipment_version`)
> 3. `🗺️ ตั้งโซน & ที่นั่งปิดกั้น` — สร้าง/แก้โซนและสลับที่นั่งปิดกั้น (`blocked_seats`) บนผังเดียวกัน
> พร้อมปุ่มลัดเปิด **`LiveConductorView`** (`/stand/:projectId/live`, สำหรับ `STAND_LIVE`)

### 5.1 โหมดดู (Preview) — ค่าเริ่มต้น

```
┌─ Song tabs (scroll) ──────────────────────────────────────────────┐
│ [OPEN] [1 ขึ้นมือ G] [2 กลอน] [3 …]        [▶ โรงหนัง] [✎ แก้ไข]  │
├───────────────────────────────────────────────────────────────────┤
│        A  B  C  D  E  F  G  H  I  J  K  L  M  N  O                │
│    10  ▢ ▢ ▢ ▢ ▢ ▢ ▢ ▢ ▢ ▢ ▢ ▢ ▢ ▢ ▢  10                        │
│     9  ▢ ▢ ▢ ▢ ▢ ▢ ▢ ▢ ▢ ▢ ▢ ▢ ▢ ▢ ▢   9                        │
│    …            (ผังกลางจอ; สีอุปกรณ์เต็มช่อง)          …          │
│     1  ▢ ▢ ▢ ▢ ▢ ▢ ▢ ▢ ▢ ▢ ▢ ▢ ▢ ▢ ▢   1                        │
│        A  B  C  D  E  F  G  H  I  J  K  L  M  N  O                │
├───────────────────────────────────────────────────────────────────┤
│ [⏮][▶][⏭] 1:42 / 6:58  ▓▓▓▓▓▓▓░░░░░  [BPM 157] [♩4/4] [🔊]      │
├───────────────────────────────────────────────────────────────────┤
│ ฟิล์มเฟรม: [2.1 ยกขาว 6-10 · 4♩] [2.2 ×4 · 8♩] [[2.3]] [2.4 …]    │
└───────────────────────────────────────────────────────────────────┘
```

- **ป้าย 4 ด้าน**: แถวซ้าย/ขวา + หลักบน/ล่าง; ป้ายจาง `--st-text-3`, mono
- **รหัสที่นั่ง** แสดงเฉพาะเมื่อ zoom ≥ 1.4x (ตั้งค่าได้)
- **ค้นหาที่นั่ง**: ช่องค้นหา (ชื่อเล่น/ชื่อจริง/รหัส/ชั้น) → autocomplete; เลือกแล้ว focus
- **focus ที่นั่ง**: ที่นั่งอื่น opacity .25; การ์ดที่นั่ง (ชื่อ/ชั้น/gear) มุมขวา
- **zone overlay**: toggle แสดงกรอบโซน (ชื่อ+muted color)
- **คลิกช่อง**: เปิดการ์ดที่นั่ง (ไม่เปิดแก้ไข)
- **คีย์ลัด**: ←/→ เฟรม, Space เล่น, F เต็มจอ, 1–5 สลับแท็บ, Esc ปิด overlay

### 5.2 โหมดแก้ไข (Edit) — สลับในหน้าเดิม

Toolbar ใต้ผัง:
`[🖌 แปรง] [🧽 ลบ] [▭ เติมแถว/หลัก] [⇋ สมมาตร] [▦ แปะโซน] [🧩 แพทเทิร์น] [👁 เงาเฟรมก่อน] [↶][↷]`
แถบ prop: ชิปสี + ชื่อสั้น + `[1 มือ | 2 มือ | L | R]` (dual)
แถบ pattern: การ์ดแพทเทิร์น + `×N` + `ใช้` / `แยกเป็นเฟรมใหม่`
- ทาได้ลากต่อเนื่อง (pointer events); แตะช่องเดียวก็ได้
- กดป้ายแถว/หลักเพื่อเติมทั้งแถว/หลัก (พร้อมยืนยันถ้าช่องมีของ)
- mirror: วาดซ้ายแล้วสะท้อนขวา (หรือบน-ล่าง)
- zone paint: เลือกโซน → คลิกหนึ่งครั้งเติมทุกช่องในโซน
- onion: แสดงผังเฟรมก่อนหน้า opacity .18 ใต้ผัง
- autosave draft ลง localStorage (`stand:draft:{frameId}`) + ปุ่มบันทึก
- ปุ่ม `แยกเป็นเฟรมใหม่` บน pattern card → detach แล้วแก้ต่อ
- ปุ่ม `+ ทำซ้ำเฟรมนี้`, `+ เพิ่มเฟรม`

### 5.3 ฟิล์มเฟรม

- การ์ดแนวนอน: ผังย่อ 15×10, รหัส/ชื่อ, beats, pattern badge `×N`, ท่าที่มี
- เฟรมที่ถูกเลือกมีเส้น accent 2px; ลากเรียงลำดับได้
- สถานะ: loading skeleton / empty ("ยังไม่มีเฟรม — เพิ่มเฟรมแรก")

### 5.4 Live Conductor (`LiveConductorView` — fullscreen `.stand-studio-dark`, `✅ Implemented Phase 5`)

- เปิดจากปุ่มลัด `คุมซ้อมสด` บน `StandView` (เฉพาะ `STAND_LIVE`: `head`, `staff`, และ `designer` ใน Phase 1)
- โทนมืด (`.stand-studio-dark`) แสดง **NOW** ขนาดใหญ่ (ชื่อเพลง, คิวปัจจุบัน, คำร้อง/สัญญาณ, ผังย่อ) คู่กับ **NEXT**
- โหลด ID, sheet และ frames จาก published snapshot endpoint ตาม API-SPEC §4.9 ก่อนแสดง NOW/NEXT. ใช้ index และ ID จาก response เดียวกันในการสั่งคิว.
- **2 โหมดการเดินคิว (ADR-017):**
  - **`Manual Step / Hold` (ค่าเริ่มต้น):** กดเลื่อนทีละคิวด้วยมือ + ปุ่ม **"เคาะนับเข้า 1-2-3-4"** สำหรับหยุดจัดระเบียบแถวหน้าอัฒจันทร์
  - **`Local Auto-BPM`:** รันตามเมโทรนอม Web Audio บนเครื่องผู้กำกับ ยิง `PUT /layouts/{layout}/live` เฉพาะเมื่อข้ามคิวใหม่ (throttle `>= 500ms`) + ปุ่ม `⏸ ค้างท่านี้ไว้ก่อน (Hold)`
- **ป้องกันผู้กำกับชนกันและ release pinning:** แนบทั้ง `expected_seq` และ **`expected_release_id`** ใน `PUT /live` และ `POST /live/heartbeat` (`30s`, heartbeat ไม่เพิ่ม `seq`); หากได้รับ `409 ERR-STAND-LIVE-RELEASE-MISMATCH` ให้โหลดฉบับล่าสุดก่อนสั่งคิว; หากมีผู้กำกับคนอื่นคุมอยู่แสดงปุ่มยืนยันรับช่วงคุมต่อ (`takeover=True`); หากได้รับ `409 ERR-STAND-LIVE-SEQ-CONFLICT` สลับเป็นโหมดดูอย่างเดียวพร้อมสถานะล่าสุดทันที

---

## 6. แท็บ 2: ใบเพลง (`SongbookView`)

> **สถานะ:** `✅ Phase 3`: `StandStudioView` เปิดเป็น editor หลักจาก `SongbookView` และคง `LegacyCueSheetDrawer.vue` เป็นเส้นทางแก้/เผยแพร่ถาวรสำหรับเพลงที่ยังไม่แปลง รวมเพลงที่แปลงไม่ได้หรือเกินเพดาน (TIMELINE-SPEC §6, ADR-019 #6/#16).

- **แถบสรุป:** จำนวนเพลง, คิว/เฟรม, เวลารวม, สถานะเผยแพร่ (`has_unpublished_changes` ใช้กฎ revisions/legacy fallback ใน DATA-MODEL §6.1)
- **Setlist (drag-reorder) + ตัวเตือนรอยต่ออุปกรณ์ข้ามเพลง:** แสดง `[show_code]`, `title`, `kind`, `status`, ความยาว, และเตือนอัตโนมัติเมื่ออุปกรณ์ระหว่างเพลงติดกันเปลี่ยนโดยไม่มีช่วงเปลี่ยนอุปกรณ์
- **ตั้งค่าจังหวะและวิธีใช้เพลง (บันทึกผ่าน `PATCH /layouts/{layout}/songs/{song}/meta`):**
  - `show_code` (รหัสที่ผู้ใช้แก้ได้), `title`, `subtitle`, `kind`, `notes` (คู่มือวิธีใช้เพลง)
  - `bpm` (`40..240`), `meter` (`4/4`, `3/4`, `2/4`, **`6/8`** พร้อมคำอธิบายพัลส์ต่อห้อง), `default_beats`, **`count_in_beats`** (`0..64`, ช่วง pre-roll)
  - **`Tap Tempo`**: รีเซ็ตเมื่อเว้นช่วง `> 2,500ms`, เก็บสูงสุด `8` ช่วงล่าสุด (ขั้นต่ำ `3` ครั้ง), ตัดค่า outlier นอก `[0.65 × median, 1.35 × median]`, ปัดเป็นจำนวนเต็ม `40..240`
  - **ทดลองฟังคลิกเมโทรนอม** (Web Audio Lookahead Clock เน้นบีต 1 และบีต 4 สำหรับ `6/8`)
  - **โครงสร้างท่อนและเนื้อร้อง (`lyrics`)** (หากลบ/ย่อบรรทัดที่มีคลิปอ้างอยู่ ระบบแจ้ง `422 ERR-STAND-LYRIC-LINE-IN-USE` ให้ยืนยัน remap หรือล้างเลขบรรทัดอ้างอิง)
- **ปุ่มหลัก:** **`🎬 เปิดใน Studio ตัดต่อท่าและโค้ด`** → `/stand/:projectId/studio/:songId`
- **ถังขยะกู้คืนเพลง:** ลิ้นชักดึงรายการจาก `GET /layouts/{layout}/songs/trash` พร้อมปุ่ม `กู้คืน` (`POST .../restore` กู้เป็น draft แล้วค่อยกดเผยแพร่ใหม่)

---

## 7. แท็บ 3: ตรวจคิว & ใบพิมพ์ (`GalleryView`)

> **สถานะ:** `✅ Implemented (Phase 5)` — สลับตรวจและพิมพ์ A4 ได้ครบ **3 มุมมอง** (ดึงข้อมูลจาก `seat-preview` และ `row-sheet` โดยให้ Gallery ส่ง `source=published|draft` ตามตัวเลือกเดียวกัน. ค่าเริ่มต้นใน Gallery คือ `published` เพื่อให้ตรงกับมือถือน้อง; หากสลับดู `draft` แสดงแบนเนอร์ `"DRAFT — ยังไม่เผยแพร่"` บนใบพิมพ์ชัดเจน):
> 1. `👤 รายที่นั่งมุมน้อง` — พรีวิวใบคิวมุมมองเด็ก 1 ที่นั่งพร้อมอุปกรณ์และคำสั่งเปลี่ยนท่า
> 2. `📋 ใบเช็กแถวพี่สตาฟ` — ตารางตรวจความถูกต้องรายแถวสำหรับพี่สตาฟคุมแถว
> 3. `🥁 ใบคิวพี่กลองและต้นเสียงทั้งโชว์` — สรุปลำดับเพลง, BPM, `count_in_beats`, คำร้องไฮไลต์ และคิวกลองทั้งโชว์พร้อมสั่งพิมพ์ A4

### 7.1 Gallery (มุมมองการ์ดเฟรม v1 — `⏸️ Deferred` ส่วน pattern ×N / duplicate hide)

- Filter bar: `[layout ▾] [song ▾] [☑ เฉพาะเฟรมมีสี] [☑ ซ่อนเฟรมซ้ำ] [ค้นหา cue/คำร้อง]`
- Grid การ์ด (responsive 2–5 คอลัมน์):
  - ผังย่อ (mini grid), รหัส+ชื่อ, beats/เวลา, pattern badge `×N`, duplicate badge (เช่น `ซ้ำ ×4`), `สี n%` (สัดส่วนช่องที่มีสี), ท่าที่มี (chips)
  - ปุ่ม `แก้ไข` (ไป Studio), `เลือก` (multi-select สำหรับ storyboard)
- คลิกการ์ด → เปิด frame ใน Studio (หรือ preview overlay บนมือถือ)
- เรียงลำดับได้ (drag) เฉพาะเมื่อกรอง song เดียว

### 7.2 Cinema player (fullscreen — `⏸️ Deferred`)

```
┌───────────────────────────── 16:9 ─────────────────────────────┐
│                         ผังกลางเวที                              │
│                                                                 │
│  subtitle: “พิริ|ยาลัย” · นับ 12345678 · ตึง ตึง ตึง 4           │
├─────────────────────────────────────────────────────────────────┤
│ [▶] 3:48 / 6:58  ▓▓▓▓░░░░  [song ▾] [BPM 157] [♩] [🎯 focus]   │
│ filmstrip: [f1][f2][f3][f4][f5] …                               │
└─────────────────────────────────────────────────────────────────┘
```

- เล่นทั้งโชว์ (ต่อเนื่องข้ามเพลง) หรือเฉพาะ song
- subtitle: คำร้อง (highlight), นับ, คิวกลอง, ท่า (เฉพาะ global/zone ทั้งผัง)
- focus seat: เลือกที่นั่ง → dim ที่อื่น
- keyboard: Space, ←/→, F; mobile: tap กลางจอเพื่อซ่อน controls

---

## 8. แท็บ 4: คลังอุปกรณ์ & จัดของ (`AnalyticsView`)

> **สถานะ:** `✅ Implemented` (สรุปรายการจัดของพื้นฐาน) · **Redesign (`📋 Phase 2`):** ศูนย์สร้าง/แก้ไขชนิดอุปกรณ์ของผัง (`equipment.items`, รองรับ `หน้าเดียว`/`สองหน้า`/`เปิดปิด`) + คำนวณยอดสั่งของพร้อม **เปอร์เซ็นต์เผื่อสำรอง (`Buffer %`)** + **ใบจัดของวางตามที่นั่งรายแถว** สำหรับสั่งพิมพ์ A4 (ส่วน Heatmap/Readiness รายคนและ ARQ export ดู `EXPORTS.md` เป็น Post-Redesign)

- การ์ดสรุป: เวลารวม, อุปกรณ์ทั้งหมด, ที่นั่งที่มีคน, readiness %
- **Inventory table**: prop, kind, single/pair, จำนวนที่นั่งที่ต้องใช้, buffer slider (%), จำนวนสั่งซื้อ
- **Packing list**: ตารางต่อที่นั่ง (seat label, ชื่อ, items + ฝั่งมือ) — group by row; export PDF/CSV
- **Sanity checker**: rapid swap (<2s), prop ที่หายาก, เฟรมทำท่าไม่มีสี, pattern ที่ใช้เกิน, ที่นั่งว่าง
- **Heatmap**: ผังสีความร้อนจำนวนการเปลี่ยนต่อที่นั่ง
- **Readiness**: progress + รายชื่อคนที่ยังไม่เปิด (เฉพาะ staff)
- ปุ่ม export: inventory / packing / storyboard

---

## 9. แท็บ 5: จัดคน & ป้ายชื่อ (`BadgesView`)

> **สถานะ:** `✅ Implemented` (ผูกคน, สลับ 2 ที่นั่ง, นำเข้า CSV) · **Redesign (`📋 Phase 2`):** เพิ่มแสดงประวัติการสลับพร้อมเหตุผล (ดึงจาก `GET /layouts/{layout}/swap-history`) และพิมพ์ป้ายประจำตัวพร้อม QR (`/stand/e/{slug}` ปราศจาก Token/PII)

- ค้นหา: ชื่อเล่น/ชื่อจริง/รหัส/ที่นั่ง/ชั้น; ชื่อเล่นซ้ำ → แสดงที่นั่ง+ห้องให้เลือก
- ตาราง roster: ที่นั่ง, ชื่อเล่น, ชื่อจริง, ชั้น, สถานะ (มี/ว่าง), ปุ่ม `ย้าย/สลับ`
- ปุ่ม `นำเข้ารายชื่อ` (xlsx/csv/json) + report แถวผิด; ปุ่ม `เพิ่มคน`
- ปุ่ม `ย้าย/สลับ/นำเข้า` แสดงเฉพาะเมื่อมี `STAND_ROSTER` (staff เห็นตารางได้แต่แก้ไม่ได้)
- **swap dialog**: เลือกคน/ที่นั่งปลายทาง → preview (ตาราง from/to) → ยืนยัน; แสดงประวัติล่าสุด
- **badge preview**: การ์ด IG Story 9:16 (ชื่อ, ที่นั่ง, layout, QR, ข้อความฉลอง) + ปุ่มดาวน์โหลด PNG / ปริ๊นต์ PDF
- ปุ่ม `สร้างป้ายทั้งทีม` (export job)

---

## 10. ตั้งค่าแสตน (`SettingsView`) — หน้าใหม่ ไม่ใช้ฟอร์ม Pixel

Sections (sidebar ในหน้า):
1. **งาน**: ชื่อ/คณะสี/สี/ปี/ข้อความฉลอง/lifecycle/watermark/window
   > ⚠️ **Known Fix (`📋 Phase 2`):** ปุ่มเปลี่ยน lifecycle ใน `SettingsView.vue` ต้องแสดงเฉพาะ transition ที่ตรงกับ `LIFECYCLE_ALLOWED` ใน `core/stand/constants.py` เท่านั้น (`preparation → rehearsal → lockdown → showcase`, `lockdown → rehearsal`, `showcase → rehearsal` เฉพาะ head) — **ห้ามแสดงปุ่ม `rehearsal → preparation`** ซึ่งเซิร์ฟเวอร์คืน `422`
2. **ผัง**: list layouts → rows/cols/ทิศทาง/ป้าย/blocked seats (ตัวแก้ผังเดียวกับ Studio but no painting)
3. **โซน**: ต่อ layout (ชื่อ, เลือก cells ด้วยคลิก/ลาก, สี)
4. **อุปกรณ์**: prop catalog (ตาราง + สี + kind + hold type)
5. **ท่าทาง**: action catalog
6. **สมาชิก**: user + role; ค้นหาจากระบบเดิม
7. **Import**: อัปโหลดชุด legacy / published sheet → dry-run report → commit
8. **Danger**: ลบงาน (soft)

ทุกฟอร์ม: label ด้านบน, input dark, ปุ่มบันทึก sticky; validation inline (ข้อความไทย)

---

## 11. Premiere Pro NLE Studio (`StandStudioView`, fullscreen `.stand-studio-dark`, `✅ Phase 3–4 Implemented`)

> หน้าเต็มจอโทนมืด (`.stand-studio-dark` ภายใน `.stand-root`, ADR-015) สำหรับตัดต่อโชว์เพลงบน `TimelineSourceDoc v1` ([TIMELINE-SPEC.md](TIMELINE-SPEC.md)) — รองรับจอโน้ตบุ๊กตั้งแต่ `1280×720` ขึ้นไป (และ `< 1024px` แปลงแผงซ้าย/ขวาเป็น Slide-over Drawer)

```
┌─ Studio Header (48px) ──────────────────────────────────────────────────────────────────────┐
│ ← ใบเพลง | [show_code] ชื่อเพลง | [บันทึกแล้ว v3 / ยังไม่บันทึก] [↶][↷] [บันทึก] [เผยแพร่]  │
├───────────────┬───────────────────────────────────────────────────────┬─────────────────────┤
│ StudioAssetBin│                 Program Monitor                       │   StudioInspector   │
│  (พับได้ `[`) │   RehearsalSeatGrid (+ onionColors + zone overlay)    │     (พับได้ `]`)    │
│ • อุปกรณ์/สี  │   [⏮][▶][⏸][⏭] 00:42 · Beat 32 · [BPM][4/4|6/8][🔊]  │ • คุณสมบัติคลิป     │
│ • แพทเทิร์น   │   [โหมดเลือกสี→มือ | ระบายโซน | โหมดตารางคิวอย่างง่าย] │ • เป้าหมาย/โซน/เวฟ  │
│ • โซน/ท่า     │                                                       │ • ตัวตรวจ Issues    │
├───────────────┴───────────────────────────────────────────────────────┴─────────────────────┤
│ StudioTimeline (ปรับความสูงได้)                                                             │
│ [+ เพิ่มคิวต่อท้าย] [คัดลอกคิวนี้] [✂ แบ่งครึ่ง] [⚡ สร้างท่าเวฟ] [ตารางคิวอย่างง่าย]       │
│  Sections : [ Intro (8) ][ ท่อน 1 (16) ][ Hook (32) ]                                       │
│  Lyrics   : [ คำร้อง 1 ][ คำร้อง 2 ][ คิวกลอง ]                     [🔒 Sync-Lock]          │
│  Main     : [ คิว 1 (8♩) ][ คิว 2 (8♩) ][ คิว 3 (16♩) ]  ◀── Playhead (translate3d 60fps)  │
│  Overlay 1:           [ ⚡ เวฟแถวบน (8♩) ]                          [🔒 Sync-Lock] [🔇]     │
└─────────────────────────────────────────────────────────────────────────────────────────────┘
```

- **Phase 3 (Studio MVP):**
  - 4 พาเนล (`StudioAssetBin`, Program Monitor, `StudioInspector`, `StudioTimeline` สำหรับ `main_clips` + `lyric_blocks`)
  - พับพาเนลซ้าย/ขวาด้วย `[` และ `]`, ปรับสัดส่วนความสูงจอมอนิเตอร์กับไทม์ไลน์ได้
  - Playhead scrubbing + Web Audio Lookahead Metronome (`lib/stand/metronome.ts`, Autoplay fallback button `"🔇 แตะเพื่อเปิดเสียงเคาะจังหวะ"`)
  - ลากเลื่อน/ยืดหด/หั่นคลิป `✂` โดยไม่สั่งท่าซ้ำตามกฎ 6 ข้อใน [TIMELINE-SPEC.md](TIMELINE-SPEC.md) §4
  - **โหมดผู้เริ่มต้น (`Quick Step Table`)**: สวิตช์สลับมุมมองตารางคิวอย่างง่ายที่แก้ไข `main_clips` ชุดเดียวกันได้ตรงๆ + ปุ่มลัด `+ เพิ่มคิวต่อท้าย`, `คัดลอกคิวนี้`, `แบ่งครึ่งคิวนี้`
  - **State 3 ชั้น & 60fps**: `documentState` → `compiledTimeline` (`< 3ms` สำหรับ 150 ที่นั่ง) → `previewState` (`playheadBeat`, `activeSliceIndex`) + `editorState`; หัวอ่านเลื่อนด้วย CSS `transform: translate3d(...)`, อัปเดต `RehearsalSeatGrid` เฉพาะเมื่อ `activeSliceIndex` เปลี่ยน
  - **Undo/Redo (`50` ขั้น)**: รวมการลากเมาส์ต่อเนื่อง (เลื่อน/ยืด-หด/ระบาย) เป็น **1 Undo Step** ตอน `pointerup`; กด `Esc` ระหว่างลากเพื่อยกเลิกทันที
  - **Autosave & Dirty Guards**: บันทึกร่างกู้คืนลง `localStorage` (`stand:studio:draft:v1:u{userId}:s{songId}`) แบบ debounce `1.5s` พร้อม **`{baseSongVersion, baseEquipmentVersion, baseZonesVersion}`** (ไม่เขียนทับ DB อัตโนมัติ; แสดงแถบถามกู้คืนเมื่อ `baseSongVersion == server.version` พร้อมเตือนให้ตรวจทานใหม่หาก `equipment_version` หรือ `zones_version` เปลี่ยน), แสดงสถานะบนหัวจอ (`บันทึกแล้ว vN` / `ยังไม่บันทึก` / `กำลังบันทึก...` / `ข้อมูลชนกัน`), ป้องกันออกโดยไม่ตั้งใจด้วย `onBeforeRouteLeave` และ `beforeunload`
  - **Oversized Legacy Song Banner**: หากเพลง `030` เดิมเกินเพดาน `TIMELINE-SPEC.md` §7.2 แสดงแบนเนอร์แจ้งข้อจำกัดที่เกินและให้แก้/ตัดทอนบน legacy path ก่อนอัปเกรดเป็น NLE
- **Phase 4 (Advanced Studio):**
  - เปิด `overlay_tracks` เต็มรูปแบบ (แทร็กโซน, คลิปชั่วคราวคืนค่าอัตโนมัติ, แจ้งชนกันของมือข้ามโซน)
  - **`⚡ Wave Generator` + `Bake Wave`**: บล็อก Split กลาง wave โดยตรง. Bake Wave ลงแทร็กที่ไม่ซ้อนทับ (≤16). Merge อนุญาตเฉพาะกรณีรักษาคำสั่งและสัญญาณตาม TIMELINE-SPEC §4.2; ถ้าผิดเงื่อนไขให้ปฏิเสธพร้อมอธิบาย.
  - คลังแพทเทิร์นใช้ซ้ำ (`saved_patterns` แบบ Copy-on-Apply พร้อม OCC `patterns_version`), มาร์กเกอร์ท่อนเพลง (`sections`), โหมด Ripple Edit / Rolling Trim / Sync-Lock
- **Publish review:** ใช้ versions จาก draft ที่ตรวจทานตาม API-SPEC §4.14. หาก song/equipment/zones/layout เปลี่ยนจนได้ `409` ให้โหลด preview และตรวจทานใหม่ก่อนยืนยัน. เพลง legacy ที่เปิด Studio ไม่ได้ให้แสดงเหตุผลและลิงก์เข้า Legacy Drawer จาก Songbook.
- **Read-only ตาม lifecycle:** `lockdown` แก้ได้เฉพาะ `head`/`designer`; `showcase` แก้ได้เฉพาะ `head` / `system_admin`

---

## 12. หน้าทบทวนน้อง (`SeatReview`, `/stand/e/:slug`)

> **สถานะ:** `✅ Implemented` (ทบทวนที่นั่งและคิวของตัวเองจาก `stand.songs.release`)
> - **Cache Security Patch (`📋 Phase 1 Rollout Prerequisite`, ADR-017, ADR-018):** ล้างคีย์เก่า `stand:review:v1:*`; ย้ายไปใช้คีย์ `localStorage` แยกตาม `userId` (`stand:review:v2:u{userId}:{slug}:*`) + ผูก in-flight request identity กับ `userId`; บังคับ **Hard TTL 12 ชั่วโมง** ทั้งตอนอ่านและระหว่าง render/playback; ใช้แคชเฉพาะกรณี Network Error (`status === undefined`) หรือ `5xx` เท่านั้น; **ล้าง storage + state (`home`/`sheet`/`overview`) + หยุด playback ทันที** เมื่อ `logout()`, สลับบัญชี (`stores/auth.ts`), หรือได้รับ `401`/`403`/`404`; และ revalidate ออนไลน์เมื่อ `visibilitychange`, `online`, เปลี่ยนเพลง, และทุก `60s` ขณะซ้อมเอง (ไม่รองรับ Cold Reload ขณะไร้เน็ตเพราะ `public/sw.js` ปลด SW)
> - **Live Sync & Practice Upgrade (`✅ Implemented Phase 5`, ADR-017, ADR-018):**
>   - เมื่อเปลี่ยนผังระหว่างรอ live poll หรือการโหลดใบเพลงของผังเดิม ให้ทิ้งผลจากผังเดิมแล้วเริ่มโพลผังล่าสุดหลังงานเดิมสิ้นสุด. [ผลทดสอบการสลับผัง](implementation/phase-5-live-conductor-review-printing.md#104-review-resolution)
>   - **แยกโหมดตามคิวซ้อมสดออกจาก Auto-BPM เด็ดขาด:** เมื่อเปิดสวิตช์ `"ตามคิวซ้อมสด"` จะปิดตัวเดินเวลาอัตโนมัติในเครื่องและ polling `GET /api/v1/stand/review/{slug}/live?layout_id={id}` (`2s` active, latest-wins p95 ≤ `2.5s`) แสดงคิวตาม `(layout_id, song_id, release_id, frame_index)` หลังตรวจว่า `layout_id`/`song_id`/`release_id` ตรงกับใบเพลงที่โหลดอยู่; หาก `release_id` เปลี่ยนจะโหลด **`GET /review/{slug}/{song}`** ใหม่ทันที; หาก `my_seat_key` เปลี่ยนจะทิ้ง state เก่าและโหลดใหม่; หาก `is_stale == true` (`> 120s`) แจ้งเตือนให้สลับไปซ้อมเองต่อได้
>   - **Phase 5 overview recheck (Finding #2):** ระหว่างตามคิวสดให้ตรวจสิทธิ์ภาพรวมที่เปิดค้างแยกจาก live poll ตาม ARCHITECTURE §6.
>   - **โหมดซ้อมเอง:** Web Audio Lookahead Metronome (ใช้ timing ตาม `timing_mode` ของ release + ปุ่ม `"🔇 แตะเพื่อเปิดเสียงเคาะจังหวะ"` เมื่อ Autoplay ถูกบล็อก), ความเร็ว `0.5x / 0.75x / 1.0x / 1.15x`, สวิตช์กรองเฉพาะคิวที่เปลี่ยน, `lib/wakeLock.ts`
>   - **QR Lifecycle:** QR เก็บเฉพาะ `{origin}/stand/e/{slug}` ปราศจาก Token/PII; ผู้ที่ไม่มีที่นั่ง active ถูกปฏิเสธ `403`; เมื่อสตาฟสลับที่นั่ง น้องเปิด QR เดิมจะได้คิวพิกัดใหม่จาก `seat_assignments WHERE valid_to IS NULL` ทันที

### 12.1–12.5 โครงสร้างมุมมองนักเรียน (v1 reference / แผนระยะถัดไปสำหรับ Showcase 3 แท็บ)
- top: ชื่องาน · คณะสี · lifecycle; 3 bottom tabs: `ที่นั่งของฉัน` · `คิวของฉัน` · `โชว์ของเรา`
- offline/stale banner (ใต้ top) เมื่อ cache เก่าหรือ fetch ล้ม

### 12.2 แท็บ 1 — ที่นั่งของฉัน
- การ์ดใหญ่: `G07` (mono 28px), `แถว 7 · หลัก G · โซนแถวบน / ฝั่งซ้าย`
- มินิแมพ: ผังว่าง + จุด accent ที่นั่งเดียว
- **gear checklist**: prop ที่ต้องใช้ตลอดโชว์ (single/pair + ฝั่งมือ) + checkbox ติ๊กในเครื่อง
- **what's changed**: ป้ายจากการอัปเดตล่าสุด (`song/เฟรม X เปลี่ยนสีที่นั่งคุณ`)
- ปุ่ม `ดูป้ายของฉัน`

### 12.3 แท็บ 2 — คิวของฉัน
- song list (published เท่านั้น) → cue script
- cue card:
  - `3.6 · beats 8 · พิริ (พนมมือ) / ยาลัย (ตี...)`
  - อุปกรณ์มุมตัวเอง: `มือซ้ายของคุณ: เขียว` / `มือขวาของคุณ: ขาว` (single = `ถือเดี่ยว`)
  - ท่าที่โดนที่นั่ง (เช่น `แถว 6–10: ยกขึ้น`)
  - change highlight: `เปลี่ยน → ยกแดงสด` หรือ `ค้างท่าเดิม`
  - neighbor strip: `F07 ● แดง | H07 ● ขาว` (ไม่มีชื่อ)
- toggle `ดูเฉพาะจุดที่ต้องเปลี่ยน`
- **practice player**: NOW / NEXT + countdown 1–2s; metronome/audio; speed 0.5/0.75/1.0/1.15; A-B loop; wakelock; live-follow toggle
- video สาธิต (ถ้ามี) แสดงในการ์ด song

### 12.4 แท็บ 3 — โชว์ของเรา (showcase)
- ล็อกจน lifecycle=`showcase`
- gallery + cinema (โหมดดูอย่างเดียว), ข้อความฉลองแชมป์, ปุ่มดาวน์โหลด badge

### 12.5 Badge
- IG Story 9:16: ชื่อเล่น, ที่นั่ง, layout, QR (deep link งาน), ข้อความฉลอง
- ปุ่มดาวน์โหลด PNG (canvas) + ปริ๊นต์ PDF (window.print, A4)
- PDPA: ไม่มีเบอร์/สุขภาพ — ถ้าไม่มีข้อมูลแสดง "ไม่ระบุ"

---

## 13. Component inventory (สร้างใหม่ทั้งหมดใต้ `components/stand/`)

| component | สถานะ | หน้าที่ |
|---|---|---|
| `StageButton` / `StagePanel` / `StageTabs` / `StageMenu` | `✅ Implemented` | UI primitives พื้นฐานของ stand (แยกจาก Pixel `components/ui/`) |
| `LifecycleBadge` / `StandProjectCard` / `LayoutBar` | `✅ Implemented` | ป้ายสถานะ lifecycle, การ์ดโปรเจกต์, แถบเลือกผัง |
| `RehearsalSeatGrid` | `✅ Implemented (Phase 3A: v-memo + onionColors + showZoneOverlay)` | ผังแสตนหลัก ใช้ทั้งใน `StandView` และ Program Monitor ของ `StandStudioView` |
| `LegacyCueSheetDrawer` | `✅ Implemented (Permanent Legacy Fallback)` | ลิ้นชักแก้คิวแบบเดิมจากหน้าใบเพลง คงไว้ถาวรสำหรับเพลงที่ยังไม่แปลง/เกินเพดาน (ADR-019 #6/#16) |
| `StudioAssetBin` (`components/stand/studio/`) | `✅ Implemented (Phase 3D–4D)` | แผงซ้าย Studio: คลังอุปกรณ์/สี, แพทเทิร์น Copy-on-Apply (OCC `patterns_version`), โซน & ท่า, เนื้อร้อง (พับได้ `[`) |
| `StudioInspector` (`components/stand/studio/`) | `✅ Implemented (Phase 3D–4E)` | แผงขวา Studio: คุณสมบัติคลิปหลัก/คำร้อง/คลิปเสริม+Wave+Bake Wave/มาร์กเกอร์ท่อนเพลง, ท่า/สีเป้าหมาย, รายการ issues (พับได้ `]`) |
| `StudioTimeline` (`components/stand/studio/`) | `✅ Implemented (Phase 3D–4E)` | Multi-track NLE Timeline (`sections`, `lyrics`, `main_clips`, interactive `overlay_tracks`, `Ripple`/`Rolling`/`Sync-Lock`) + `Quick Step Table` |
| `StudioWaveModal` (`components/stand/studio/`) | `✅ Implemented (Phase 4D)` | หน้าต่าง `⚡ Wave Generator` (6 ทิศทาง, `global`/`zone`/`seats`, live preview จาก compiler) |
| `CinemaPlayer` / `Waveform` / `BadgePreview` | `⏸️ Deferred` | ฟีเจอร์ v1 ระยะหลัง (Cinema/Audio/IG Story export) |

### 13.1 SeatGrid performance (ADR-016)
- ใช้ **`RehearsalSeatGrid.vue`** เดิมที่เสริม **`v-memo` รายช่อง**, **`onionColors`**, และ **Pre-compiled Slices** เป็นหลัก
- ขณะเล่นพรีวิว 60fps หัวอ่านขยับด้วย CSS `transform: translate3d(...)` บนเลเยอร์แยก; `RehearsalSeatGrid` อัปเดตเฉพาะเมื่อ `activeSliceIndex` เปลี่ยนคิวจริงๆ เท่านั้น (**ไม่มีการ re-compile ไทม์ไลน์หรือ re-render ทุกที่นั่งในทุก animation frame**)
- **เกณฑ์ Benchmark ก่อนพิจารณา `<canvas>`** — ใช้ DOM + `v-memo` สำหรับ `150–500` ที่นั่ง โดยตั้งเป้า median `< 16 ms` ผ่านรอบเรนเดอร์ของ Chromium. เกณฑ์ `500` ที่นั่งยังเปิดอยู่ตาม [ผลตรวจรับล่าสุด](implementation/phase-6-regression-benchmark-signoff.md#11-completion-report-after-independent-review). ADR-016 กำหนดให้พิจารณา `<canvas>` เมื่อวัดผลจริงบนผัง `> 1,000` ที่นั่งแล้วเกิน `16 ms`.

---

## 14. States & errors

| สถานะ | UI |
|---|---|
| Loading | skeleton (panel shimmer 1.2s) |
| Empty | ข้อความ + ปุ่ม action (เช่น "เพิ่มเฟรมแรก") |
| Error | การ์ด error + `ลองใหม่` + code (`ERR-STAND-*`) |
| Offline/stale (viewer) | แบนเนอร์ `ออฟไลน์ — แสดงข้อมูลล่าสุด {เวลา}` |
| Viewer closed | หน้า 403 สวยงาม: "ยังไม่เปิดให้ดู" (ไม่เผยข้อมูล) |
| Permission denied | หน้า 403 + ปุ่มกลับ |
| Version conflict | dialog "มีคนแก้ล่าสุด" → โหลดใหม่/บันทึกทับ (head) |

---

## 15. Responsive

| breakpoint | พฤติกรรม |
|---|---|
| <640 | 1 คอลัมน์, bottom nav, toolbar scroll, ผัง fit ความกว้าง |
| 640–1023 | 2 คอลัมน์การ์ด, sidebar ซ่อน |
| ≥1024 | sidebar 264px, content max 1440 |
| Fullscreen pages | ใช้ `100dvh`, ซ่อน browser chrome ได้ (PWA) |

---

## 16. Accessibility & Thai typography

- contrast ≥ 4.5:1 (ข้อความ), ≥ 3:1 (เส้น/ไอคอนสำคัญ) ทั้งบนพื้นสว่าง `.stand-root` (`#f7f7f8`/`#ffffff`) และพื้นมืด `.stand-studio-dark` (`#09090b`/`#121214`)
- focus ring ทุก interactive; ไม่มี focus trap ใน dialog
- aria-label ที่นั่ง: `"ที่นั่ง G07 แถว 7 หลัก G"`; ผังมี role="grid"
- keyboard: Tab ไล่ช่อง, ลูกศรเลื่อน, Space เลือก/เล่น, `[` / `]` พับแผง Studio, Esc ยกเลิกการลาก/ปิด overlay
- `prefers-reduced-motion` → ปิด animation
- ภาษาไทย: ไม่บังคับ uppercase; `word-break: normal`; หลีกเลี่ยงการตัดกลางคำด้วย `line-break: loose` เฉพาะที่จำเป็น
- ตัวเลข/เวลาใช้ `font-variant-numeric: tabular-nums`

---

## 17. Visual QA checklist

The [Phase 6 report](implementation/phase-6-regression-benchmark-signoff.md#112-verification) records the browser and PDF evidence. Mobile touch-target sizing remains open.

- [ ] หน้าจัดการ/พิมพ์/น้องใช้โทนสว่าง `.stand-root`; หน้า `StandStudioView` และ `LiveConductorView` ใช้ `.stand-studio-dark` (ADR-015)
- [ ] ผังมีป้าย 4 ด้าน; แถว 10→1, หลัก A–O (ในงาน legacy)
- [ ] สีอุปกรณ์คมชัดบนพื้นมืด Studio; ไม่มี gradient/glow
- [ ] `StandStudioView` ใช้งานได้บนจอ `1280×720` (พับแผง `[` `]` และปรับความสูงไทม์ไลน์ได้) และ `< 1024px` (Slide-over Drawer)
- [ ] `SongbookView` แยกชัดเจน ไม่มีผังที่นั่ง/ฟอร์มใส่ท่าปะปน มีปุ่มเข้า Studio และถังขยะกู้คืนเพลง
- [ ] `GalleryView` สั่งพิมพ์ A4 ได้ครบ 3 มุมมอง (มุมน้อง / ใบเช็กแถว / ใบคิวพี่กลองทั้งโชว์)
- [ ] `SeatReview` แยกโหมดตามคิวสดออกจาก Auto-BPM, ล้างแคชทันทีเมื่อ logout/สลับบัญชี/`401/403/404`, และตรวจ TTL 12h
- [ ] ฟอนต์ `JetBrains Mono` โหลดจาก origin ตัวเอง (`frontend/public/fonts/stand/`)
- [ ] mobile 360px ไม่ล้นแนวนอน; ปุ่ม ≥44px
