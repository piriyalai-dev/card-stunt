# SPEC — ระบบแสตนเชียร์ v1 (authoritative)

| | |
|---|---|
| สถานะ | Draft เพื่อรีวิว |
| ขอบเขต | โมดูล `stand` ในระบบ Pixel Stand เดิม (API/deploy/auth เดียวกัน) |
| เอกสารประกอบ | `ARCHITECTURE.md` · `DATA-MODEL.md` · `API-SPEC.md` · `UI-SPEC.md` · `EXPORTS.md` · `IMPORT-AND-MIGRATION.md` · `ROADMAP.md` |
| นิยาม enum | `DATA-MODEL.md` §9 |

---

## 1. ปัญหาและที่มา

1. โหมด cheering เดิมใช้ตาราง `events`/`stands`/`sections` ร่วมกับ Pixel Stand → แก้ฝั่งหนึ่งกระทบอีกฝั่ง
2. UI ใช้ layout/ฟอร์ม/ธีมของ Pixel → **ไม่เหมือนระบบแสตน** และใช้งานหน้างานจริงไม่ลื่น
3. ระบบเดิมไม่มี pattern library, export, gallery/cinema ของแสตน, zones UI, การวาด 2 มือ, การสลับที่นั่งพร้อมประวัติ
4. ข้อมูลจริงของสีเขียว (16 เพลง/151 เฟรม) ยังอยู่ในเว็บ static (Google Sheets→CSV→HTML) — ต้อง import เข้ามาแก้ได้

## 2. เป้าหมาย / ไม่ใช่เป้าหมาย

**เป้าหมาย v1**
- ระบบแสตนครบวงจรในระบบเดิม: ออกแบบผัง+ไทม์ไลน์, ใบเพลง, แกลเลอรี/โรงหนัง, วิเคราะห์/ของ, คน/ที่นั่ง/ป้าย, viewer นักเรียน, anti-leak
- ข้อมูลแยก tabla: `stand.*` ไม่แตะตาราง Pixel; โค้ดแยกโมดูล; หน้าใหม่ธีม Dark Stage
- import ข้อมูล legacy ได้ทั้งชุด และแก้ต่อได้ใน Studio

**ไม่ใช่เป้าหมาย v1**
- แยก process/DB/stack (ADR-001) · OAuth Google (ADR-006) · real-time multiplayer editing
- แอป native · per-frame explicit ms (ใช้ beats + tap tempo แทน) · decommission โหมดเดิมในรอบนี้

## 3. Personas

| Persona | สิทธิ์หลัก | ใช้หน้าจอ |
|---|---|---|
| Head (หัวหน้าคณะสี) | ทุกอย่างในโปรเจกต์ | ทุกแท็บ + Settings + Studio |
| Designer (ทีมออกแบบ) | ออกแบบ/roster/export | ทุกแท็บ + Studio, ไม่เห็น member admin lifecycle |
| Staff / Conductor | ดู + คุมสด + export | แสตน (โหมดคุม), ใบเพลง, วิเคราะห์ |
| Student | viewer ของตัวเอง + badge | `/stand/e/:slug` 3 แท็บ |
| System admin | bypass ทุกโปรเจกต์ | ทุกหน้า |

## 4. ขอบเขตโดเมน

```
Project (งาน/คณะสี/ปี)
 ├─ Members (head/designer/staff/student)
 ├─ Layouts 1..N (ผัง, rows/cols, ทิศทาง, ป้าย, blocked)
 │   └─ Zones (โซนตั้งชื่อ)
 ├─ Props (คลังอุปกรณ์)   Actions (คลังท่าทาง)
 ├─ Songs 1..N (ใบเพลง/โค้ด)
 │   ├─ Frames (เฟรม; own grid หรือ Pattern)
 │   ├─ Patterns (คลังแพทเทิร์น ใช้ซ้ำ ×N)
 │   ├─ Action tracks → clips (global/zone/individual)
 │   └─ Lyric lines / lyric clips
 ├─ Roster members → Seat assignments (history) / Swap batches
 └─ Live state (ต่อ layout) · Import batches · Export jobs
```

---

## 5. Separation contract (SEP)

| ID | ข้อบังคับ | ตรวจด้วย |
|---|---|---|
| SEP-1 | แอป/process/auth/deploy เดียวกัน (`main.py`, `/api/v1`, JWT เดิม) | `test_stand_boundary.py` |
| SEP-2 | ข้อมูล stand ทั้งหมดใน schema `stand`; ห้าม FK ไปตารางโดเมน Pixel | schema inspection test |
| SEP-3 | backend เป็นโมดูล `routers|services|models|core/stand`; ห้าม import service/router Pixel | import-grep test |
| SEP-4 | API อยู่ใต้ `/api/v1/stand`; ไม่เพิ่ม path stand ใน router เดิม | OpenAPI snapshot |
| SEP-5 | frontend หน้า stand ใหม่ทั้งหมด; ห้าม import views/admin/components/ui/layouts เดิม | ESLint `no-restricted-imports` |
| SEP-6 | ธีม stand ใช้ `.stand-root` + `styles/stand.css`; ไม่ใช้ token light ของ Pixel | style grep test |
| SEP-7 | ใช้ร่วมได้เฉพาะ: auth dependency, `public.users` identity, AuditLogger, media, Redis, worker | code review |
| SEP-8 | audit ใช้ `AuditLogger` เดิม โดย `entity_type` ขึ้นต้น `stand.` | audit test |

> รายละเอียดเส้นแบ่ง/ไฟล์: `ARCHITECTURE.md` §7, §12

---

## 6. Lifecycle (วงจรชีวิตงาน)

ค่า: `preparation` → `rehearsal` → `lockdown` → `showcase`
(ย้อน `lockdown → rehearsal` ได้; `showcase → rehearsal` เฉพาะ head)

| โหมด | ความหมาย | นักเรียน | สตาฟ/ดีไซเนอร์ |
|---|---|---|---|
| `preparation` | เตรียมงาน | ปิดทั้งหมด (403) | แก้ได้เต็มที่ |
| `rehearsal` | ซ้อม | เห็นเฉพาะ song `published` และที่นั่งตัวเอง | แก้ได้ + คุม live |
| `lockdown` | ล็อกก่อนแข่ง/หน้าแข่ง | ปิดทั้งหมด (403) | ดู/คุม live; แก้ได้เฉพาะ head/designer (audit) |
| `showcase` | หลังจบงาน | เปิด gallery/cinema/badge + song published | read-only เป็นค่าเริ่มต้น (head เปิด patch) |

- `viewer_access_start/end` (ถ้าตั้ง) ต้องอยู่ในช่วงเวลาเสมอ
- Section status: `draft` (designer) / `staff` (staff+) / `published` (นักเรียน)
- ทุกการเปลี่ยน lifecycle → audit + bump `projects.version`

---

## 7. Functional requirements

### FR-SYS — ระบบ
- **FR-SYS-1** ระบบ/API/deploy/auth เดียวกัน; student ใช้ SSO เดิม
- **FR-SYS-2** โมดูล `stand` ตาม `ARCHITECTURE.md` §2; route `/stand/**`
- **FR-SYS-3** ข้อมูลใน schema `stand`; ใช้ `public.users` เฉพาะ identity
- **FR-SYS-4** boundary/consistency tests ตาม SEP

### FR-PROJ — งาน
- **FR-PROJ-1** ผู้ใช้ที่ล็อกอินสร้างงานได้ (กลายเป็น head); เห็นเฉพาะงานที่ตนเป็นสมาชิก (admin เห็นทั้งหมด)
- **FR-PROJ-2** ตั้งค่า: ชื่อ, คณะสี, สีธีม, ปีการศึกษา, ข้อความฉลอง
- **FR-PROJ-3** lifecycle 4 โหมด + transition rules (§6)
- **FR-PROJ-4** watermark เปิด/ปิด; viewer access window
- **FR-PROJ-5** สรุปงาน: จำนวน song/frame, เวลารวม, จำนวน published

### FR-MEMBER — สมาชิก/สิทธิ์
- **FR-MEMBER-1** เพิ่ม/ลบ/เปลี่ยน role (head/designer/staff/student) จากผู้ใช้ระบบเดิม
- **FR-MEMBER-2** permission matrix ตาม `API-SPEC.md` §2; system admin bypass
- **FR-MEMBER-3** นักเรียนที่ยังไม่มีบัญชีอยู่ใน roster (ไม่ต้องมี user)

### FR-LAYOUT — ผัง
- **FR-LAYOUT-1** 1 งานมีหลาย layout; ตั้งชื่อ/ลำดับ
- **FR-LAYOUT-2** rows/cols (≤10,000 ช่อง), ทิศทางแถว/หลัก, สไตล์ป้าย (numeric/alpha), prefix, aspect
- **FR-LAYOUT-3** resize (ห้ามเล็กกว่าขอบเขตที่มีคน/โซน/blocked)
- **FR-LAYOUT-4** blocked seats (บันได/ทางเดิน) — ห้ามจับคน
- **FR-LAYOUT-5** preset legacy: 15 หลัก A–O, 10 แถว 10→1 (import)
- **FR-LAYOUT-6** แสดงป้ายรอบผังทั้ง 4 ด้าน (ตาม reference)

### FR-ZONE — โซน
- **FR-ZONE-1** สร้าง/แก้/ลบโซน (ชื่อ, cells, สี)
- **FR-ZONE-2** ใช้เป็น target ของ action clip และ "แปะท่า" ใน Studio
- **FR-ZONE-3** overlay แสดงกรอบโซนในผัง/Studio
- **FR-ZONE-4** โซนต่างกันทับกันได้; ภายในโซนห้าม cells ซ้ำ

### FR-PROP — อุปกรณ์
- **FR-PROP-1** CRUD: ชื่อ, short, สี, icon, kind, hold_type (single/pair), default
- **FR-PROP-2** สีประจำ prop แสดงบนช่องผัง; `null` = ว่าง
- **FR-PROP-3** ลบ prop ที่ถูกใช้ต้องส่ง replacement (อัปเดต grid/clip) หรือถูกปฏิเสธ
- **FR-PROP-4** pair = นับเป็นคู่ใน analytics; single = ชิ้น

### FR-ACTION — ท่าทาง
- **FR-ACTION-1** CRUD ท่า (ชื่อ, icon, description)
- **FR-ACTION-2** ใช้ใน clip ได้; ลบถ้าถูกใช้ → ปฏิเสธ
- **FR-ACTION-3** แสดงสรุปท่าต่อเฟรม/ต่อที่นั่งใน viewer

### FR-SONG — ใบเพลง
- **FR-SONG-1** CRUD ใบเพลง: code, title, subtitle, kind (`grid_timeline`/`choreography`/`transition`), layout_id, order
- **FR-SONG-2** status `draft`/`staff`/`published`; publish ตรวจ beats/bpm/geometry
- **FR-SONG-3** bpm 40–240, default_beats 1–128, time_signature, slot_mode single/dual
- **FR-SONG-4** `song_group_id` สำหรับเพลงเดียวกันหลาย layout
- **FR-SONG-5** audio upload (mp3/wav/m4a ≤30MB) + signed URL; video สาธิต (optional, ถ้ามี)
- **FR-SONG-6** duplicate song (frames/cues ใหม่) + reorder
- **FR-SONG-7** timing: `frame_ms = beats×60000/bpm`; `SUM(beats)%4==0` ตอน publish
- **FR-SONG-8** ใบเพลง drag-reorder; แสดง transition indicator ระหว่าง song (อุปกรณ์เปลี่ยนแต่ไม่มี transition block → เตือน)

### FR-FRAME — เฟรม
- **FR-FRAME-1** CRUD/reorder/duplicate; order ต่อเนื่อง
- **FR-FRAME-2** `beats` (NULL→default), cue, insight, name, code
- **FR-FRAME-3** lyric_line (1-based) + lyric_highlight (รูปแบบ `คำ|คำ#2`)
- **FR-FRAME-4** ผัง: `pattern_id` (อ้าง pattern) หรือ grid ของตัวเอง; single/dual (`grid_data` / `grid_l`+`grid_r`)
- **FR-FRAME-5** เฟรมทำท่าไม่มีสี = grid ว่างทั้งหมด (ถูกต้อง)
- **FR-FRAME-6** import CSV เฟรม (frame_no/name/cue/insight/beats/lyric_line)
- **FR-FRAME-7** คำนวณ `grid_hash` (resolved) สำหรับ dedupe/เปลี่ยนสี
- **FR-FRAME-8** แก้ cue/lyric_highlight ได้ใน Studio (ไม่ใช่แค่ name/beats)

### FR-PAT — Pattern Library
- **FR-PAT-1** สร้าง/แก้/ลบ pattern (single/dual, rows/cols)
- **FR-PAT-2** frame อ้าง pattern → แก้ pattern อัปเดตทุกเฟรมทันที
- **FR-PAT-3** ป้าย `×N` = จำนวนเฟรมที่อ้าง
- **FR-PAT-4** detach: copy ผังลงเฟรม + ตัดการอ้าง; promote: สร้าง pattern จากเฟรม
- **FR-PAT-5** duplicate detection ด้วย hash (ซ่อนเฟรมซ้ำ/กลุ่มแพทเทิร์นซ้ำ)
- **FR-PAT-6** ตรวจ geometry ตอน attach; ห้ามลบ pattern ที่ถูกใช้
- **FR-PAT-7** pattern ใช้ข้าม layout ได้เมื่อ rows/cols/slot_mode ตรง

### FR-TRACK — ชั้นคำสั่งท่า
- **FR-TRACK-1** track ต่อ song (ชื่อ/ลำดับ)
- **FR-TRACK-2** clip: action, target global/zone/individual(seats), start_ms/duration_ms
- **FR-TRACK-3** ตรวจ target อยู่ใน layout; ช่วงเวลาไม่เกิน song
- **FR-TRACK-4** viewer คืนเฉพาะ clip ที่โดนที่นั่งตัวเอง (individual/zone/global)
- **FR-TRACK-5** สรุปท่าใต้การ์ดเฟรม (gallery/songbook)

### FR-LYRIC — เนื้อร้อง
- **FR-LYRIC-1** lyric lines ต่อ song (line_no 1-based ต่อเนื่อง)
- **FR-LYRIC-2** lyric highlight รองรับ `#2`, `#1-3`, `#2,4`, `#all`, หลายคำด้วย `|`
- **FR-LYRIC-3** lyric clips (lyric/count/drum_cue) ผูกเวลา (optional)
- **FR-LYRIC-4** viewer/ใบเพลง/โรงหนังแสดงคำร้อง+highlight

### FR-ROSTER — รายชื่อ
- **FR-ROSTER-1** CRUD สมาชิก (PDPA whitelist 9 คีย์); ปฏิเสธ field ต้องห้าม
- **FR-ROSTER-2** import xlsx/csv/json; ตรวจ fullname/grade/เลขที่
- **FR-ROSTER-3** ค้นหาชื่อเล่น/ชื่อจริง/ที่นั่ง/ชั้น; ชื่อเล่นซ้ำต้องเลือกด้วยที่นั่ง/ห้อง
- **FR-ROSTER-4** ผูกกับ user (ถ้ามี) เพื่อ SSO viewer
- **FR-ROSTER-5** แสดง assignment ปัจจุบัน + สถานะว่าง

### FR-SWAP — ที่นั่ง/สลับ
- **FR-SWAP-1** จับที่นั่ง (assign), ย้าย, ถอด (unassign) พร้อมเหตุผล
- **FR-SWAP-2** swap preview → commit (transaction เดียว, batch)
- **FR-SWAP-3** ประวัติย้อนหลัง (แบ่งหน้า) + audit ผู้ทำ/เวลา
- **FR-SWAP-4** clip individual ผูกพิกัดที่นั่ง → สลับคนแล้วคำสั่งคงที่
- **FR-SWAP-5** badge/packing/viewer ใช้ assignment ปัจจุบัน

### FR-LIVE — คุมสด
- **FR-LIVE-1** live state ต่อ (project, layout): song/frame/is_active
- **FR-LIVE-2** Conductor: เลือก song, ก้าวเฟรม, เปิด/ปิด, แสดง NOW/NEXT + cue/lyric
- **FR-LIVE-3** SSE แจกจ่าย <1s; snapshot แรก; heartbeat; reconnect
- **FR-LIVE-4** viewer follow live (กระโดดตามคนคุม) หรือปิด follow เพื่อซ้อมเอง
- **FR-LIVE-5** fallback polling เมื่อ SSE ขาด

### FR-VIEWER — นักเรียน
- **FR-VIEWER-1** landing `/stand/e` แสดงงานของฉัน (ตาม roster/membership + lifecycle)
- **FR-VIEWER-2** ระบุที่นั่งอัตโนมัติ; ไม่มีช่องค้นหาคนอื่น
- **FR-VIEWER-3** แท็บ "ที่นั่งของฉัน": การ์ดพิกัด + มินิแมพจุดเดียว + gear checklist (prop ที่ต้องใช้ตลอดโชว์) + what's changed
- **FR-VIEWER-4** แท็บ "คิวของฉัน": cue script ต่อ song, จังหวะ/คำร้อง/คิวกลอง, ท่าที่โดนที่นั่ง, มือซ้าย/ขวาจากมุมเด็ก (flip), neighbor colors, change highlight, toggle ซ่อนเฟรมไม่เปลี่ยน
- **FR-VIEWER-5** practice player: metronome/audio, NOW/NEXT, countdown, speed 0.5/0.75/1.0/1.15, A-B loop, wakelock, video ถ้ามี
- **FR-VIEWER-6** offline: cache cues ล่าสุด (localStorage), แบนเนอร์ stale/offline, retry
- **FR-VIEWER-7** แท็บ "โชว์ของเรา" (showcase): gallery/cinema หลัง lifecycle `showcase`
- **FR-VIEWER-8** badge: IG Story 9:16 + ป้ายชื่อพิมพ์ (client-side) + QR; PDPA-safe

### FR-GAL — แกลเลอรี/โรงหนัง
- **FR-GAL-1** gallery ต่อ project/layout/song; การ์ดเฟรม (ย่อผัง, ชื่อ, cue, beats, ท่า, ×N, เปอร์เซ็นต์การใช้สี)
- **FR-GAL-2** ตัวกรอง "เฉพาะเฟรมมีสี" / "ซ่อนเฟรมซ้ำ"
- **FR-GAL-3** คลิกการ์ด → Studio เฟรมนั้น; ลากเรียงลำดับเฟรม
- **FR-GAL-4** cinema player: play ทั้งโชว์/เฉพาะ song, subtitle (คำร้อง+คิวกลอง+ท่า), BPM/metronome, filmstrip, fullscreen, focus seat
- **FR-GAL-5** ส่งออก storyboard จาก gallery

### FR-ANLZ — วิเคราะห์/ของ
- **FR-ANLZ-1** inventory: prop × จำนวนที่ต้องเตรียม (+buffer%), แยก single/pair
- **FR-ANLZ-2** seat packing list: ต่อที่นั่ง (prop+ฝั่งมือ) เรียงตามแถว
- **FR-ANLZ-3** impossible/rapid swaps: เปลี่ยน prop เร็วเกิน (<2s) หรือท่าในเฟรมติดกัน
- **FR-ANLZ-4** heatmap ความถี่การเปลี่ยนต่อที่นั่ง
- **FR-ANLZ-5** readiness: จำนวนนักเรียนที่เปิด viewer ล่าสุด (จาก audit)
- **FR-ANLZ-6** export จากหน้านี้ (inventory/packing)

### FR-EXP — Export
- **FR-EXP-1** storyboard PDF (watermark, ทีละ song/ทั้งงาน)
- **FR-EXP-2** inventory/order list (PDF/CSV)
- **FR-EXP-3** seat packing list (PDF/CSV)
- **FR-EXP-4** badge: IG Story PNG + name badge PDF
- **FR-EXP-5** song sheet PDF (เนื้อร้อง/cue/ท่า/ผังย่อ)
- **FR-EXP-6** async job + signed download + retention 7 วัน (ดู `EXPORTS.md`)

### FR-IMP — Import
- **FR-IMP-1** อัปโหลดชุด legacy (songs/frames/grids/lyrics/students/extras) เป็น zip/ไฟล์
- **FR-IMP-2** published Google Sheets CSV: เบราว์เซอร์ดึงแล้วส่งเนื้อหา (ไม่ให้ server fetch)
- **FR-IMP-3** dry-run report รายแถว → commit (transaction ต่อ song)
- **FR-IMP-4** idempotent re-import ด้วย `external_key` + `import_batch_id`
- **FR-IMP-5** map สี legacy (0–9, a–k) → props + ตั้ง layout 15×10 (A–O, 10→1)
- **FR-IMP-6** import roster จาก xlsx/csv/json (whitelist)

### FR-UI — หน้าจอ
- **FR-UI-1** 5 แท็บ: แสตนเชียร์ • ใบเพลง • แกลเลอรี • วิเคราะห์ • ป้ายประจำตัว
- **FR-UI-2** Dark Stage theme ตาม `UI-SPEC.md` §2 (แบนเรียบ ไม่มี gradient/glow)
- **FR-UI-3** Studio เต็มจอ + สลับโหมดดู/แก้ไขในหน้าเดิม
- **FR-UI-4** Settings ของ stand (layout/zone/prop/action/member/import) — หน้าใหม่ ไม่ใช้ฟอร์ม Pixel
- **FR-UI-5** Student 3 แท็บตาม FR-VIEWER
- **FR-UI-6** responsive 360px+; mobile bottom nav
- **FR-UI-7** Studio tools: วาด L/R/both, mirror, fill row/col, zone paint, pattern panel, onion, ripple, clone, duplicate, tap tempo, metronome, waveform, undo/redo, detach
- **FR-UI-8** (stretch) pixel text stamp (ฟอนต์ bitmap 5×7) — ถ้าไม่ทันให้เป็น v1.1

### FR-SEC — ความปลอดภัย/กันหลุด
- **FR-SEC-1** whitelist สมาชิกคณะสีผ่าน roster/membership + SSO
- **FR-SEC-2** seat-scoped API (เฉพาะที่นั่งตัวเอง+เพื่อนซ้าย/ขวา สีเท่านั้น)
- **FR-SEC-3** ไม่ส่งผังเต็ม/roster/เพลงไม่ published ให้นักเรียน
- **FR-SEC-4** lifecycle 4 โหมด + progressive unlock (`draft/staff/published`)
- **FR-SEC-5** watermark ไดนามิก (รหัส/ชื่อ/เวลา) บนหน้าสตาฟและ export ก่อน showcase
- **FR-SEC-6** audit ทุก mutation + export/download + lifecycle + import
- **FR-SEC-7** signed URL (audio/export) TTL 15 นาที; rate limit; prod ปิด OpenAPI

---

## 8. Non-functional requirements

| ID | ข้อกำหนด |
|---|---|
| NFR-PERF-1 | ผัง 1,000 ช่อง เล่น/วาด ≥ 55fps บนโน้ตบุ๊กกลางๆ; ใช้ canvas/typed array ไม่ใช่ DOM ต่อช่องในจอเล่น |
| NFR-PERF-2 | API admin p95 < 300ms (ไม่รวม export); viewer cues p95 < 400ms |
| NFR-PERF-3 | viewer cues payload ≤ 200KB ต่องาน (published, seat-scoped) |
| NFR-PERF-4 | SSE latency < 1s ภายใน LAN/โรงเรียน |
| NFR-OFFLINE-1 | viewer เปิดซ้ำได้จาก cache เมื่อออฟไลน์; แจ้ง stale + เวลา sync |
| NFR-A11Y-1 | คอนทราสต์ WCAG AA บนพื้น dark; ปุ่ม ≥44px; keyboard ครบใน Studio |
| NFR-TYPO-1 | ภาษาไทยไม่บังคับ uppercase/letter-spacing; ตัดบรรทัดตามพยางค์ |
| NFR-AUDIT-1 | audit ครบตาม FR-SEC-6; entity_type `stand.*` |
| NFR-COMPAT-1 | Chrome/Safari มือถือปี 2023+; จอ 360px |
| NFR-SEC-1 | ไม่มีข้อมูล PDPA เกิน whitelist; ไม่มี path ภายในใน payload |

---

## 9. กติกาเวลาและบีต

ที่มา: บทเรียนกติกาเวลาใน repo `piriyalai-green-cheer-stand` (stand-green)

1. `frame_ms = beats × 60000 / bpm` (beats ระดับเฟรม, bpm ระดับเพลง)
2. `SUM(effective_beats) % 4 == 0` ต่อ song (บาร์ไม่เลื่อนข้ามเพลง) — บังคับตอน publish
3. `beats` 1–128; `default_beats` 1–128; bpm 40–240
4. ลำดับแสดงยึด `show_code` (ถ้ามี) ไม่ใช่ id
5. intro/outro ที่ไม่มีภาพ: พับเวลาเข้า `beats` ของเฟรมแรก/สุดท้าย (ไม่เพิ่มเฟรม)
6. ช่วงพักระหว่างเพลงไม่ถูกจำลอง (ข้าม)
7. ซ้อมช้า: เพิ่ม `beats` รายเฟรม (ไม่ลด bpm) — ค่า 1.5x เป็นกรอบ ไม่ใช่ตัวคูณตายตัว
8. tap tempo ใช้ตั้ง bpm จากเสียงจริง; เมโทรนอมเน้นบีต 1 ของห้อง 4/4
9. ค่า BPM ที่แก้ใน UI ระหว่างซ้อมเป็น override ชั่วคราว ไม่บันทึกอัตโนมัติ
10. per-frame explicit ms **ไม่อยู่ใน v1** — ใช้ beats/tap tempo ให้ได้ความแม่นระดับ ±0.5 วิ

---

## 10. Anti-leak / data classification

| ข้อมูล | ระดับ | นักเรียนเห็น | สตาฟเห็น |
|---|---|---|---|
| ผังเต็มทุกที่นั่ง | confidential | ❌ (เฉพาะที่นั่งตัวเอง+เพื่อนสี) | ✅ |
| roster (ชื่อ/ชั้น) | confidential | เฉพาะตัวเอง | ✅ |
| song ที่ `draft`/`staff` | confidential | ❌ | ✅ |
| song `published` (ใน rehearsal/showcase) | restricted | ✅ เฉพาะ cue ตัวเอง | ✅ |
| gallery/cinema ทั้งงาน | restricted | เฉพาะ `showcase` | ✅ |
| export/audio path/audit | confidential | ❌ | ตามสิทธิ์ |
| ป้ายประจำตัวตัวเอง | personal | ✅ | ✅ |

**Watermark:** หน้าสตาฟ + export ทุกชนิดก่อน `showcase` แสดง `รหัสนักเรียน/ชื่อผู้ใช้ + เวลา` จางๆ; ปิดได้เมื่อ lifecycle=`showcase` (ตาม project setting)

---

## 11. Acceptance scenarios (ต้องผ่านก่อนปิด v1)

1. **Import legacy**: import ชุด stand-green → ได้ 1 project, layout 15×10 (A–O, 10→1), 16 songs/151 frames, 21 props, roster 150 คน; gallery แสดงครบ; timing report ตรงกับ `tools/out/timing-report.csv` (±1 เฟรม)
2. **Pattern**: สร้าง pattern `PR`, attach 5 เฟรม → ได้ ×5; แก้ 1 ช่อง → ทั้ง 5 เปลี่ยน; detach 1 เฟรม → เฟรมนั้นไม่เปลี่ยนตาม
3. **Dual-hand**: song slot_mode=dual; วาดมือซ้าย/ขวาแยก; viewer เห็นมือกลับด้านถูกต้องพร้อมป้าย "มือซ้าย/ขวาของคุณ"
4. **Publish/lifecycle**: publish song ที่ยอดบีตไม่ %4 → ถูกปฏิเสธ (head force ได้); เปลี่ยน lifecycle preparation→rehearsal→lockdown→showcase; นักเรียนเห็น/ไม่เห็นตาม matrix
5. **Seat swap**: สลับ A1↔B2; cue ของที่นั่งไม่เปลี่ยน; ประวัติแสดง 2 รายการ + batch; packing list ใช้คนใหม่
6. **Live**: Conductor เปลี่ยน song/frame → viewer ทุกเครื่องตามภายใน 1s; ตัดเน็ต → fallback polling/cache
7. **Exports**: สร้าง storyboard/inventory/packing/badge/songsheet → ไฟล์ดาวน์โหลดได้, มี watermark ก่อน showcase, หมดอายุ 7 วัน
8. **Multi-layout**: สร้าง layout ที่ 2 (rows/cols ต่าง) + song ผูก layout; pattern ที่ geometry ไม่ตรงถูกปฏิเสธ
9. **Anti-leak**: student เรียก API ดูผังเต็ม/roster/song draft → 403/404; Network payload ไม่มีข้อมูลเกิน contract
10. **Permission**: designer/staff/head/student ทำได้ตาม matrix; system admin bypass; audit ครบ

---

## 12. Traceability matrix

| Requirement | Tables (`DATA-MODEL`) | API (`API-SPEC`) | UI (`UI-SPEC`) | Export | Phase |
|---|---|---|---|---|---|
| FR-SYS-1..4 | `DATA-MODEL` §3–§8 | §1 conventions | — | — | 1 |
| FR-PROJ-1..5 | projects/members | 4.1 | ProjectHome/Settings | — | 1 |
| FR-MEMBER-1..3 | members | 4.1 | Settings | — | 1 |
| FR-LAYOUT-1..6 | layouts | 4.2 | Stand/Settings | — | 1–2 |
| FR-ZONE-1..4 | zones | 4.2 | Studio/Settings | — | 3 |
| FR-PROP-1..4 | props | 4.3 | Studio/Settings | inventory | 2 |
| FR-ACTION-1..3 | actions | 4.3 | Studio/Settings | storyboard | 2 |
| FR-SONG-1..8 | songs | 4.4 | Songbook/Studio | songsheet | 2 |
| FR-FRAME-1..8 | frames | 4.5 | Studio/Gallery | storyboard | 2–3 |
| FR-PAT-1..7 | patterns | 4.6 | Studio/PatternPicker | storyboard | 3 |
| FR-TRACK-1..5 | tracks/clips | 4.7 | Studio/Conductor | storyboard | 3 |
| FR-LYRIC-1..4 | lyric_lines/clips | 4.7 | Songbook/Cinema | songsheet | 2–3 |
| FR-ROSTER-1..5 | roster_members | 4.8 | Badges/Settings | packing/badge | 4 |
| FR-SWAP-1..5 | seat_assignments/swaps | 4.8 | Badges/Stand | packing | 4 |
| FR-LIVE-1..5 | live_state | 4.9 | Stand/Conductor | — | 5 |
| FR-VIEWER-1..8 | — (derived) | 4.13 | StudentStandView | badge | 5–6 |
| FR-GAL-1..5 | frames/patterns | 4.10 | Gallery/Cinema | storyboard | 6 |
| FR-ANLZ-1..6 | — (derived) | 4.10 | Analytics | inventory/packing | 6 |
| FR-EXP-1..6 | export_jobs | 4.11 | Analytics/Gallery/Badges | all | 6 |
| FR-IMP-1..6 | import_batches/rows | 4.12 | Settings | — | 7 |
| FR-UI-1..8 | — | — | §3–§12 | — | 1–6 |
| FR-SEC-1..7 | projects/frames | 4.13, §5 | all | watermark | 5–6 |

---

## 13. Risks / deferred

| เรื่อง | สถานะ |
|---|---|
| Pixel text stamp | stretch (FR-UI-8) |
| Video สาธิตต่อ song | optional; ถ้าไม่มี UI แสดงเฉพาะเมื่อมีไฟล์ |
| Per-frame explicit ms (ผูกไฟล์เสียงตรงๆ) | deferred — ใช้ beats/tap tempo |
| OAuth Google Sheets | deferred (ADR-006) |
| Pattern version pinning | deferred — v1 live reference + detach |
| Real-time multiplayer editing | deferred |
| Decommission cheering เดิม | ตาม `IMPORT-AND-MIGRATION.md` §7 |
