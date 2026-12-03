# UI-SPEC — ระบบแสตนเชียร์

> ⚠️ **อัปเดต 2026-12-02 (เจ้าของสั่ง):** implementation จริงใช้ **ธีมขาวชุดเดียวกับ Pixel**
> (token `canvas/surface/line/ink-*/brand`) ตาม ADR-013 — ตาราง "Dark Stage" ด้านล่างเป็นสเปกเดิม
> ที่ถูก supersede แล้ว เก็บไว้เป็น reference · ยังแยก component/layout ของ stand ตาม SEP-5
>
> **เป้าหมาย:** หน้าจอต้อง "เหมือนระบบแสตน" ไม่ใช่หน้าฟอร์มแอดมินของ Pixel Stand
> ยึดภาษาภาพเดิมจาก `stand-green.singto1597.xyz` (zinc dark, แบนเรียบ, hairline, mono metadata)
> **ขอบเขต:** หน้าใหม่ทั้งหมดใต้ `/stand/**` — ห้ามใช้ layout/component ของ Pixel (SEP-5)
> (ธีมสี/ฟอนต์ใช้ชุดเดียวกับ Pixel ได้ตาม ADR-013)

---

## 1. หลักการออกแบบ

1. **เวทีมืดเป็นค่าเริ่มต้น** — พื้น `#09090b`, panel `#121214`, เส้น hairline; สีอุปกรณ์ (เขียวสด/แดง/ขาว/เหลือง/ม่วง) จึงเด่นเหมือนดูแสตนจริง
2. **แบนเรียบ ไม่มี gradient/glow** — เงาใช้ได้แค่ 1px hairline; สีคณะเป็น accent เดียว
3. **ผังคือพระเอก** — เปิดแท็บ "แสตน" ต้องเห็นผัง+ป้าย 4 ด้าน+ตัวเล่นทันที ไม่ใช่หน้ารายการฟอร์ม
4. **ตัวเลข/รหัสใช้ mono** — เวลา, BPM, beats, รหัสเฟรม, ป้ายที่นั่ง
5. **แก้ไขในบริบท** — สลับ "ดู ↔ แก้ไข" ในหน้าแสตนเดิม; ไม่ออกจากหน้าไปหน้าตั้งค่า
6. **มือถือก่อนสำหรับ viewer** — ปุ่ม ≥44px, bottom nav, กันการซูมพลาด (double-tap zoom ในผัง)

---

## 2. Design tokens (เจ้าของนิยาม: ที่นี่)

### 2.1 สี

```css
.stand-root {
  /* พื้น/เส้น/ตัวอักษร (จาก stand-green/assets/css/app.css) */
  --st-bg: #09090b;
  --st-panel: #121214;
  --st-panel-2: #0f0f11;      /* พื้นรองในpanel */
  --st-hover: #18181b;
  --st-line: #27272a;
  --st-line-strong: #3f3f46;
  --st-text: #f4f4f5;
  --st-text-2: #a1a1aa;
  --st-text-3: #71717a;
  --st-white: #fafafa;

  /* accent: สีคณะ (มาจาก projects.color_hex); ค่า fallback */
  --st-accent: #548235;
  --st-accent-ink: #f4f4f5;   /* ตัวอักษรบน accent (คำนวณ contrast) */

  /* สถานะ (ผ่าน AA บน --st-bg) */
  --st-ok: #4ade80;
  --st-warn: #fbbf24;
  --st-danger: #f87171;
  --st-info: #60a5fa;
  --st-draft: #71717a;
  --st-staff: #fbbf24;
  --st-published: #4ade80;

  /* รัศมี/ระยะ */
  --st-r-panel: 8px;
  --st-r-ctl: 6px;
  --st-r-tag: 4px;
  --st-space: 4px;            /* ฐาน 4px grid */

  /* motion */
  --st-ease: cubic-bezier(.2,.7,.3,1);
  --st-fast: 120ms;
  --st-normal: 180ms;
}
```

- **สีช่องผัง** มาจาก `props.color_hex` ตรงๆ; ตัวอักษรบนช่องคำนวณจาก luminance (`text_color` = `#000`/`#fff`)
- **สีคณะ** ใช้เฉพาะ accent (active tab, ปุ่มหลัก, badge, progress) — ห้ามใช้เป็นพื้นทั้งหน้า
- **ห้าม** ใช้ token ของ Pixel (`--brand`, `bg-canvas`, `ink-*`) ในหน้า stand

### 2.2 ฟอนต์

| บทบาท | ฟอนต์ | น้ำหนัก | ขนาด |
|---|---|---|---|
| UI หลัก | `Prompt` (self-host) | 400/500/600 | 12/13/14/16 px |
| หัวข้อ/ตัวเลขใหญ่ | `Prompt` 600 | | 20/28 px |
| รหัส/เวลา/BPM/ป้ายที่นั่ง | `JetBrains Mono` | 400/500 | 10/11/12 px |
| fallback | `system-ui, sans-serif` | | |

- self-host woff2 ใต้ `frontend/public/fonts/stand/` (ADR-012) — ไม่พึ่ง Google Fonts
- **ห้าม** `text-transform: uppercase` กับข้อความไทย; letter-spacing 0
- line-height 1.45 (UI), 1.2 (หัวข้อ), `tabular-nums` กับเวลา/beat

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

| path | หน้า | ใคร |
|---|---|---|
| `/launcher` | App picker (Pixel / Stand) | non-student — ครั้งแรก + เปิดจากเมนูได้ตลอด |
| `/stand` | ProjectHome (งานของฉัน) | ทุกคนที่ล็อกอิน |
| `/stand/:projectId/stand` | StandView (แท็บ 1) | membership |
| `/stand/:projectId/songs` | SongbookView (แท็บ 2) | membership |
| `/stand/:projectId/gallery` | GalleryView (แท็บ 3) | membership |
| `/stand/:projectId/analytics` | AnalyticsView (แท็บ 4) | membership |
| `/stand/:projectId/badges` | BadgesView (แท็บ 5) | membership |
| `/stand/:projectId/settings` | SettingsView | STAND_ADMIN/DESIGN |
| `/stand/studio/:songId` | StudioView (fullscreen) | STAND_DESIGN |
| `/stand/:projectId/live` | ConductorView (fullscreen) | STAND_LIVE |
| `/stand/:projectId/cinema` | CinemaPlayer (fullscreen) | membership |
| `/stand/e/:slug` | StudentStandView (3 แท็บ) | student |
| `/stand/showcase/:slug` | ShowcaseView | student (lifecycle showcase) |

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

## 5. แท็บ 1: แสตนเชียร์ (`StandView`)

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

### 5.4 Conductor (โหมดคุม) — สำหรับ staff

- เปิดจากปุ่ม `คุมสด` (เฉพาะ STAND_LIVE)
- จอเต็ม: NOW ขนาดใหญ่ (ชื่อเพลง/เฟรม/ผังย่อ), NEXT, cue/lyric, ปุ่มก้าวเฟรม, เลือกเพลง, toggle live
- แสดงจำนวนเครื่องที่ follow (ถ้ามี) + สถานะ broadcast

---

## 6. แท็บ 2: ใบเพลง (`SongbookView`)

- แถบสรุป: จำนวนเพลง, เฟรม, เวลารวม, published count, "เปิดใน Studio"
- รายการ song (drag-reorder):
  `[code] [title] [kind badge] [status chip] [duration] [12 เฟรม] [🎵 audio] [3 thumbnails] [เปิด Studio]`
- **transition indicator** ระหว่าง song: `จบ 2.4 = แดง → 3.1 = เขียว` + เตือนถ้าเปลี่ยน prop ชุดแต่ไม่มี `transition` คั่น
- song `choreography`/`transition`: การ์ดแสดง steps (ชื่อ+จังหวะ), วิดีโอ (ถ้ามี), ไฟล์กลอง
- ปุ่มเปลี่ยน status: `draft → staff → published` (validate ตอน publish; แสดง warning `beats %4`)
- คลิกการ์ด → Studio เพลงนั้น

---

## 7. แท็บ 3: แกลเลอรี (`GalleryView`) + โรงหนัง

### 7.1 Gallery

- Filter bar: `[layout ▾] [song ▾] [☑ เฉพาะเฟรมมีสี] [☑ ซ่อนเฟรมซ้ำ] [ค้นหา cue/คำร้อง]`
- Grid การ์ด (responsive 2–5 คอลัมน์):
  - ผังย่อ (mini grid), รหัส+ชื่อ, beats/เวลา, pattern badge `×N`, duplicate badge (เช่น `ซ้ำ ×4`), `สี n%` (สัดส่วนช่องที่มีสี), ท่าที่มี (chips)
  - ปุ่ม `แก้ไข` (ไป Studio), `เลือก` (multi-select สำหรับ storyboard)
- คลิกการ์ด → เปิด frame ใน Studio (หรือ preview overlay บนมือถือ)
- เรียงลำดับได้ (drag) เฉพาะเมื่อกรอง song เดียว

### 7.2 Cinema player (fullscreen)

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

## 8. แท็บ 4: วิเคราะห์ (`AnalyticsView`)

- การ์ดสรุป: เวลารวม, prop ทั้งหมด, ที่นั่งที่มีคน, readiness %
- **Inventory table**: prop, kind, single/pair, จำนวนที่นั่งที่ต้องใช้, buffer slider (%), จำนวนสั่งซื้อ
- **Packing list**: ตารางต่อที่นั่ง (seat label, ชื่อ, items + ฝั่งมือ) — group by row; export PDF/CSV
- **Sanity checker**: rapid swap (<2s), prop ที่หายาก, เฟรมทำท่าไม่มีสี, pattern ที่ใช้เกิน, ที่นั่งว่าง
- **Heatmap**: ผังสีความร้อนจำนวนการเปลี่ยนต่อที่นั่ง
- **Readiness**: progress + รายชื่อคนที่ยังไม่เปิด (เฉพาะ staff)
- ปุ่ม export: inventory / packing / storyboard

---

## 9. แท็บ 5: ป้ายประจำตัว (`BadgesView`)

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
2. **ผัง**: list layouts → rows/cols/ทิศทาง/ป้าย/blocked seats (ตัวแก้ผังเดียวกับ Studio but no painting)
3. **โซน**: ต่อ layout (ชื่อ, เลือก cells ด้วยคลิก/ลาก, สี)
4. **อุปกรณ์**: prop catalog (ตาราง + สี + kind + hold type)
5. **ท่าทาง**: action catalog
6. **สมาชิก**: user + role; ค้นหาจากระบบเดิม
7. **Import**: อัปโหลดชุด legacy / published sheet → dry-run report → commit
8. **Danger**: ลบงาน (soft)

ทุกฟอร์ม: label ด้านบน, input dark, ปุ่มบันทึก sticky; validation inline (ข้อความไทย)

---

## 11. Stage Studio (`StudioView`, fullscreen)

```
┌─ toolbar ──────────────────────────────────────────────────────────────┐
│ ← ใบเพลง | song 03: กลอนโรงเรียน | [ดูภาพรวม|โหมดแก้ไข] [บันทึก] [⋮]    │
├────────────────────────────────────────────────────────────────────────┤
│  A B C D E F G H I J K L M N O   (ป้ายบน)                              │
│ 10 ▢ ▢ ▢ ▢ ▢ ▢ ▢ ▢ ▢ ▢ ▢ ▢ ▢ ▢ ▢                                      │
│  …                        ผัง (zoom/pan)          …                     │
│  1 ▢ ▢ ▢ ▢ ▢ ▢ ▢ ▢ ▢ ▢ ▢ ▢ ▢ ▢ ▢                                      │
│ [แปรง][ลบ][เติมแถว/หลัก][สมมาตร][โซน][pattern][onion][undo][redo]        │
├────────────────────────────────────────────────────────────────────────┤
│ อุปกรณ์: [● เขียว][● ขาว][● แดง][● เหลือง][∅ ว่าง]  | [1|2|L|R]        │
├────────────────────────────────────────────────────────────────────────┤
│ [⏮][▶][⏭] 0:42 / 1:30 [BPM 157] [tap] [metronome] [🎵 waveform]        │
├────────────────────────────────────────────────────────────────────────┤
│ ฟิล์มเฟรม: [3.1][3.2 ×4][[3.3]][3.4]   + เพิ่มเฟรม                       │
│ กล่องเฟรม: ชื่อ [___] cue [___] lyric [___] beats [8] highlight [___]   │
│ ท่า: [แถว 6–10: ยกขึ้น] [+ เพิ่มคลิป]  track [ท่าทาง ▾]                 │
└────────────────────────────────────────────────────────────────────────┘
```

- **Mobile**: สลับ "ผัง | ไทม์ไลน์" ด้วย segmented control; toolbar เลื่อนแนวนอน
- **Pattern panel** (drawer): ค้นหา, การ์ด pattern (ผังย่อ, ×N, ใช้, แยกเป็นใหม่, แก้ pattern)
- **Zone paint**: เลือกโซนจาก dropdown → คลิกช่องในโซน หรือลากทั้งโซน
- **Action clip editor**: target = ทั้งผัง / โซน / ที่นั่ง (multi-select บนผัง), start/duration (ms หรือ beats → แปลง)
- **Audio**: upload, waveform, playhead, tap tempo (กด space/ปุ่มตามเสียง), metronome
- **Undo/redo**: 60 steps (diff), draft autosave
- **Read-only ตาม lifecycle**: showcase → read-only (head เปิด patch)

---

## 12. Student viewer (`StudentStandView`, `/stand/e/:slug`)

### 12.1 Shell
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

## 13. Component inventory (สร้างใหม่ทั้งหมด)

| component | หน้าที่ |
|---|---|
| `StageButton` | ปุ่ม 3 แบบ (solid/outline/ghost) × 3 ขนาด |
| `StagePanel` | panel + title + meta |
| `StageTabs` | tab bar ในหน้า (segmented) |
| `SeatGrid` | ผัง canvas/DOM (ดู §13.1), pan/zoom, focus, zone overlay |
| `SeatCell` | ช่องเดียว (ใช้ใน mini-map/badge) |
| `LabelRail` | ป้ายแถว/หลัก 4 ด้าน |
| `Filmstrip` / `FilmCard` | ฟิล์มเฟรม |
| `BeatGrid` | เส้นบีต/playhead |
| `Waveform` | คลื่นเสียง (peaks) |
| `CinemaPlayer` / `SubtitleBar` | โรงหนัง |
| `PatternCard` / `PatternPicker` | pattern + ×N + detach |
| `ActionClipRow` / `ClipEditor` | เลนส์ท่า |
| `PropSwatch` | ชิปสีอุปกรณ์ |
| `BpmControl` / `MetronomeControl` | BPM/metronome |
| `Timecode` | mm:ss / beats (mono) |
| `BadgePreview` | IG Story + print |
| `ColorKey` | คำอธิบายสี/อุปกรณ์ |

### 13.1 SeatGrid performance
- จำนวนช่องทั่วไป ≤ 1,000 — วาดด้วย canvas 1 px/ช่องหรือ `<canvas>` + offscreen; **ห้าม** `v-for` div ต่อช่องในโหมดเล่น
- ในโหมดแก้ไขใช้ DOM event delegation บน canvas + hit-test
- zoom 0.5–4x, pan ลากด้วย pointer; ป้าย/rหัสแสดงตาม zoom threshold
- re-render หลังเปลี่ยน prop/frame เท่านั้น (requestAnimationFrame coalesce)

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

- contrast ≥ 4.5:1 (ข้อความ), ≥ 3:1 (เส้น/ไอคอนสำคัญ) บน `#09090b`
- focus ring ทุก interactive; ไม่มี focus trap ใน dialog
- aria-label ที่นั่ง: `"ที่นั่ง G07 แถว 7 หลัก G"`; ผังมี role="grid"
- keyboard: Tab ไล่ช่อง, ลูกศรเลื่อน, Space เลือก, Esc ออก
- `prefers-reduced-motion` → ปิด animation (ฟิล์มสตริป/cinema)
- ภาษาไทย: ไม่บังคับ uppercase; `word-break: normal`; หลีกเลี่ยงการตัดกลางคำด้วย `line-break: loose` เฉพาะที่จำเป็น
- ตัวเลข/เวลาใช้ `font-variant-numeric: tabular-nums`

---

## 17. Visual QA checklist (เทียบ stand-green)

- [ ] พื้น/panel/line/ตัวอักษรตรง token §2.1 (ไม่ใช่สีเทาของ Pixel)
- [ ] ผังมีป้าย 4 ด้าน; แถว 10→1, หลัก A–O (ในงาน legacy)
- [ ] สีอุปกรณ์สดบนพื้นมืด; ไม่มี gradient/glow/เงา
- [ ] ฟิล์มเฟรม scroll แนวนอน; การ์ดเลือกมี accent
- [ ] โรงหนัง 16:9 + subtitle + filmstrip + focus seat
- [ ] แกลเลอรีมี filter "เฉพาะเฟรมมีสี"/"ซ่อนเฟรมซ้ำ" + ป้าย ×N
- [ ] viewer 3 แท็บ + NOW/NEXT + มือกลับด้าน + neighbor strip
- [ ] ฟอนต์ Prompt/JetBrains Mono โหลดจาก origin ตัวเอง (offline ใช้งานได้)
- [ ] mobile 360px ไม่ล้นแนวนอน; ปุ่ม ≥44px
