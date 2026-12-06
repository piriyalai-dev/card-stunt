# SPEC — ระบบแสตนเชียร์ & Stand Studio (authoritative)

| | |
|---|---|
| สถานะ | Phases 1–3 Implemented & Verified · Phases 4–6 implemented, pending final approval and Git checkpoint · Phase 6 performance and visual sign-off remain open. See [Phase 6 report](implementation/phase-6-regression-benchmark-signoff.md#11-completion-report-after-independent-review). |
| ขอบเขต | โมดูล `stand` ในระบบ Pixel Stand เดิม (API/deploy/auth เดียวกัน) |
| เอกสารประกอบ | `TIMELINE-SPEC.md` · `ARCHITECTURE.md` · `DATA-MODEL.md` · `API-SPEC.md` · `UI-SPEC.md` · `EXPORTS.md` · `IMPORT-AND-MIGRATION.md` · `ROADMAP.md` |
| นิยาม enum | `DATA-MODEL.md` §9 |
| นิยาม Timeline & Compiler | `TIMELINE-SPEC.md` (ADR-016) |

---

## 1. ปัญหาและที่มา

1. โหมด cheering เดิมใช้ตาราง `events`/`stands`/`sections` ร่วมกับ Pixel Stand → แก้ฝั่งหนึ่งกระทบอีกฝั่ง
2. UI ใช้ layout/ฟอร์ม/ธีมของ Pixel → **ไม่เหมือนระบบแสตน** และใช้งานหน้างานจริงไม่ลื่น
3. ระบบเดิมไม่มี pattern library, export, gallery/cinema ของแสตน, zones UI, การวาด 2 มือ, การสลับที่นั่งพร้อมประวัติ
4. ข้อมูลจริงของสีเขียว (16 เพลง/151 เฟรม) ยังอยู่ในเว็บ static (Google Sheets→CSV→HTML) — ต้อง import เข้ามาแก้ได้

## 2. เป้าหมาย / ไม่ใช่เป้าหมาย

**เป้าหมาย v1 & Stand Studio Redesign v2.1**
- ระบบแสตนครบวงจรในระบบเดิม: ตั้งผัง/แจกอุปกรณ์/โซน, ใบเพลง & จังหวะ (`4/4`..`6/8` + `count_in_beats`), Studio ตัดต่อโชว์แบบ Premiere Pro NLE (Multi-track Timeline + Wave Generator + Quick Step Table), ตรวจคิว & ใบพิมพ์ 3 มุมมอง, คลังอุปกรณ์ & จัดของ, จัดคน & ป้ายชื่อ, กำกับซ้อมสด (`Manual/Hold` & `Local Auto-BPM`), หน้าทบทวนนักเรียน และ anti-leak
- ข้อมูลแยกตาราง `stand.*` ไม่แตะตาราง Pixel; โค้ดแยกโมดูล; หน้าใหม่ใช้ Hybrid Theme (`.stand-root` สว่าง + `.stand-studio-dark` เฉพาะ Studio/Live Conductor ตาม ADR-015)
- import ข้อมูล legacy (`green_import.py`) ได้ทั้งชุด และ auto-hydrate เป็น `TimelineSourceDoc v1` เมื่อเปิดแก้ใน Studio (ADR-016)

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
| SEP-3 | backend เป็นโมดูล `routers\|services\|models\|core/stand`; ห้าม import service/router Pixel | `test_stand_boundary.py` (`📋 Phase 1` AST + case-insensitive SQL) |
| SEP-4 | API อยู่ใต้ `/api/v1/stand`; ไม่เพิ่ม path stand ใน router เดิม | OpenAPI snapshot |
| SEP-5 | frontend หน้า stand ใหม่ทั้งหมด; ห้าม import views/admin/components/ui/layouts เดิม | ESLint `no-restricted-imports` (`📋 Phase 2` ครอบ `lib/stand` & `composables/stand`) |
| SEP-6 | ธีม stand ใช้ `.stand-root` (สว่าง, ADR-013) + `.stand-studio-dark` ภายใน `.stand-root` (Studio/Live, ADR-015) ใน `styles/stand.css`; ไม่ใช้ Tailwind token ของ Pixel | style grep test |
| SEP-7 | ใช้ร่วมได้เฉพาะ: auth dependency, `public.users` identity, AuditLogger, media, Redis, worker | code review |
| SEP-8 | audit ใช้ `AuditLogger` เดิม โดย `entity_type` ขึ้นต้น `stand.` | audit test |

> รายละเอียดเส้นแบ่ง/ไฟล์: `ARCHITECTURE.md` §7, §12

---

## 6. Lifecycle (วงจรชีวิตงาน)

ค่า: `preparation` → `rehearsal` → `lockdown` → `showcase`
(ย้อน `lockdown → rehearsal` ได้; `showcase → rehearsal` เฉพาะ head)

| โหมด | ความหมาย | นักเรียน | สตาฟ/ดีไซเนอร์ |
|---|---|---|---|
| `preparation` | เตรียมงาน | ปิดทั้งหมด (`403`) | แก้ได้เต็มที่ตาม permission (`head`/`designer`/`staff`) |
| `rehearsal` | ซ้อม | เห็นเฉพาะ song `published` และที่นั่งตัวเอง (+ `overview_enabled` opt-in ดู §10) | แก้ได้เต็มที่ + คุม live |
| `lockdown` | ล็อกก่อนแข่ง/หน้าแข่ง | ปิดทั้งหมด (`403`) | **`staff`: ดู/คุม live เท่านั้น (`403` เมื่อพยายามแก้)**; แก้ไข/เผยแพร่/นำเข้าได้เฉพาะ **`head`/`designer`** (audit) |
| `showcase` | หลังจบงาน | เปิด song `published` (+ `overview_enabled` opt-in; gallery/cinema `⏸️ Deferred`) | read-only สำหรับ `designer`/`staff`; แก้ไข/คุม live ได้เฉพาะ **`head` / `system_admin`** (audit) |

- บังคับ Role × Lifecycle Write Matrix เดียวใน `_workspace()` ฝั่ง server ครอบคลุมทุก mutation (รวม `overview`, `import-green`, `assignment`/`swap-seats`, `live`, `layouts`/`zones`/`props`/`actions`) — ดูตารางเต็มใน `API-SPEC.md` §2.2 (ADR-018)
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
- **FR-SONG-1** CRUD ใบเพลง: `code` (immutable internal key), `show_code` (ป้ายรหัสที่ผู้ใช้แก้ได้), `order_index` (ลำดับการแสดงจริง), title, subtitle, kind (`grid_timeline`/`choreography`/`transition`), layout_id (`✅ Implemented` พื้นฐาน · `📋 Phase 1` เพิ่ม `PATCH .../meta`, `GET .../trash`, `DELETE` soft-delete + clear release + live reset, `POST .../restore` กู้เฉพาะ draft)
- **FR-SONG-2** status `draft`/`staff`/`published`; เผยแพร่สร้าง Immutable Release Snapshot (`stand.songs.release`, UUIDv4 `release_id`); บล็อกเผยแพร่ด้วย `409 ERR-STAND-LIVE-SONG-ACTIVE` หากเพลงกำลังรันซ้อมสด และบล็อกเฉพาะ `CompiledIssue(severity="error")` (bar alignment เป็น warning ไม่บล็อก, ADR-018)
- **FR-SONG-3** bpm 40–240, default_beats 1–128, `time_signature` (`4/4`, `3/4`, `2/4`, **`6/8`**), **`count_in_beats`** (`0..64` pre-roll), slot_mode single/dual ([TIMELINE-SPEC.md](TIMELINE-SPEC.md))
- **FR-SONG-4** `song_group_id` สำหรับเพลงเดียวกันหลาย layout
- **FR-SONG-5** `⏸️ Deferred` (ADR-016) audio upload (mp3/wav/m4a ≤30MB) + signed URL; video สาธิต (optional) — Studio v1 ใช้ Web Audio Lookahead Metronome + Tap Tempo แทน
- **FR-SONG-6** duplicate song (frames/cues ใหม่) + reorder (`order_index` ด้วย OCC `ERR-STAND-ORDER-CONFLICT`)
- **FR-SONG-7** timing: Integer half-up boundary-difference `beat_to_ms(b, bpm) = (b * 60_000 + bpm // 2) // bpm` และ `duration_ms = end_ms - start_ms` ([TIMELINE-SPEC.md](TIMELINE-SPEC.md) §1.2, ADR-018)
- **FR-SONG-8** ใบเพลง drag-reorder; แสดง transition indicator เตือนรอยต่ออุปกรณ์ข้ามเพลง; `SongbookView` จัดการเฉพาะลำดับ/จังหวะ/วิธีใช้เพลง/เนื้อร้อง พร้อมปุ่มเปิด `StandStudioView` (`📋 Phase 2`)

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

### FR-LIVE — คุมสด (ADR-017)
- **FR-LIVE-1** live state ต่อ `(project, layout)`: `(song_id, release_id, frame_index, is_active, mode, seq, heartbeat_at)` (`📋 Phase 1`)
- **FR-LIVE-2** `LiveConductorView` (`.stand-studio-dark`): เลือก song, แสดง NOW/NEXT + cue/lyric, รองรับ `Manual Step / Hold` (ค่าเริ่มต้น + ปุ่มนับเข้า 1-2-3-4) และ `Local Auto-BPM` (`✅ Implemented Phase 5`)
- **FR-LIVE-3** **Adaptive HTTP Polling** (`2s` active ผ่าน `standApi`, latest-wins coalescing) แทน SSE (`🔁 Superseded` ADR-017); ซิงก์เฉพาะตำแหน่งคิวแบบไม่ต่อเนื่อง `(layout_id, song_id, release_id, frame_index, is_active, seq)` ไม่ซิงก์นาฬิกาบีตข้ามเครือข่าย; บังคับ `expected_seq` + `expected_release_id` + `takeover`, heartbeat `30s` (ไม่เพิ่ม `seq`), stale detection `120s`, และจำกัด Live v1 เฉพาะเพลงที่ผูก `layout_id` (`ADR-018`)
- **FR-LIVE-4** `SeatReview` แยกโหมดตามคิวซ้อมสด (layout-scoped `/review/{slug}/live?layout_id=`, ปิด Auto-BPM ในเครื่อง, โหลด `/review/{slug}/{song}` ใหม่เมื่อ `release_id` เปลี่ยน, ตรวจ `my_seat_key` กันข้อมูลค้างหลังสลับที่นั่ง) ออกจากโหมดซ้อมเอง (`✅ Implemented Phase 5`). [Phase 5 acceptance](implementation/phase-5-live-conductor-review-printing.md#102-acceptance-criteria-and-remaining-gaps)
- **FR-LIVE-5** เมื่อ `is_stale == true` หรือเน็ตหลุด แจ้งเตือนให้นักเรียนสลับซ้อมเองต่อได้ และเมื่อกลับมาออนไลน์/active จะปรับคิวตรงตามเซิร์ฟเวอร์ทันที (แม้ `seq` ไม่เปลี่ยน, `ADR-018`)

### FR-VIEWER — นักเรียน (`SeatReview` `/stand/e/:slug`)
- **FR-VIEWER-1** นักเรียนเข้า `/stand/e/:slug` ผ่าน PIRIvoice SSO (QR ปราศจาก Token/PII); ผู้ที่ไม่มีที่นั่ง active ในโปรเจกต์ถูกปฏิเสธด้วย `403 ERR-STAND-FORBIDDEN` (`📋 Phase 1`); เมื่อสลับที่นั่งได้คิวพิกัดใหม่จาก `seat_assignments WHERE valid_to IS NULL` ทันที (`✅ Implemented`)
- **FR-VIEWER-2** ระบุที่นั่งอัตโนมัติ; ไม่มีช่องค้นหาคนอื่น (`✅ Implemented`)
- **FR-VIEWER-3** แสดงพิกัดที่นั่ง, รายการอุปกรณ์ประจำมือ, และคิวของเพลงที่เผยแพร่ (`stand.songs.release`) พร้อม `release_id` (`✅ Implemented` / `📋 Phase 1`)
- **FR-VIEWER-4** แสดงสัญญาณ/คำร้อง/คิวกลอง, ท่ามือซ้าย/ขวาจากมุมเด็ก, change highlight, toggle กรองเฉพาะคิวที่เปลี่ยน (`✅ Implemented` รวมตัวกรอง Phase 5)
- **FR-VIEWER-5** practice player: Web Audio Lookahead Metronome (พร้อมปุ่ม Autoplay fallback), NOW/NEXT, ความเร็ว `0.5/0.75/1.0/1.15`, `wakeLock`, โหมดตามคิวสดแยกจาก Auto-BPM (`✅ Implemented Phase 5`)
- **FR-VIEWER-6** **Warm-Cache / In-Session Offline (`📋 Phase 1 Rollout Prerequisite`, ADR-017, ADR-018)**: ล้างคีย์ `stand:review:v1:*`, แยกคีย์ `localStorage` ตาม `userId` (`stand:review:v2:u{userId}:{slug}:*`) + ผูก in-flight identity, **Hard TTL 12 ชั่วโมง** (ตรวจทั้งตอนอ่านและระหว่าง render), ใช้แคชเฉพาะ Network Error/`5xx`, **ล้าง storage + state + หยุด playback ทันทีเมื่อ `401/403/404`/logout/สลับบัญชี**, และ revalidate ออนไลน์เมื่อ `visibilitychange`/`online`/เปลี่ยนเพลง/ทุก `60s` (ไม่รองรับ Cold Reload ขณะไร้เน็ตเพราะ `public/sw.js` ปลด SW)
- **FR-VIEWER-7** `⏸️ Deferred` แท็บ "โชว์ของเรา" (showcase): gallery/cinema หลัง lifecycle `showcase`
- **FR-VIEWER-8** `⏸️ Deferred` badge IG Story 9:16 ฝั่ง client (ป้ายชื่อ QR พิมพ์ฝั่งสตาฟอยู่ใน `BadgesView`)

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
- **FR-UI-1** 5 แท็บหลักแยกหน้าที่ชัดเจน: ภาพรวมแสตน (`StandView`) • ใบเพลง (`SongbookView`) • ตรวจคิว & ใบพิมพ์ (`GalleryView`, 3 ใบพิมพ์ A4) • คลังอุปกรณ์ & จัดของ (`AnalyticsView`) • จัดคน & ป้ายชื่อ (`BadgesView`)
- **FR-UI-2** Hybrid Theme ตาม `UI-SPEC.md` §2 & ADR-015 (`.stand-root` โทนสว่าง + `.stand-studio-dark` เฉพาะ `StandStudioView` และ `LiveConductorView`, แบนเรียบไม่มี gradient/glow)
- **FR-UI-3** `StandStudioView` เต็มจอแบบ Premiere Pro NLE + โหมดผู้เริ่มต้น `Quick Step Table` (`📋 Phase 3`)
- **FR-UI-4** `SettingsView` ของ stand — หน้าใหม่ ไม่ใช้ฟอร์ม Pixel (`✅ Implemented` · `📋 Phase 2` แก้ปุ่ม lifecycle ตาม `LIFECYCLE_ALLOWED`)
- **FR-UI-5** `SeatReview` (`/stand/e/:slug`) สำหรับนักเรียน (`✅ Implemented` รวม Phase 1 Offline TTL และ Phase 5 Live/Practice). [ROADMAP.md](ROADMAP.md)
- **FR-UI-6** responsive 360px+ สำหรับหน้าจัดการ/น้อง และ `1280×720+` (พร้อม `< 1024px` Slide-over Drawer) สำหรับ Studio
- **FR-UI-7** Studio tools (`✅ Implemented Phase 3–4`): Multi-track timeline (`main_clips`, `lyric_blocks`, `overlay_tracks`, `sections`), Split `✂` ไม่สั่งท่าซ้ำ, Duplicate/Merge/Trim, Ripple/Rolling Trim + Sync-Lock, `Wave Generator` + `Bake Wave`, `saved_patterns` (OCC), onionColors, Tap Tempo, Web Audio Metronome, Undo/Redo 50 steps (รวมจังหวะลาก), Local Crash-Recovery Draft + Dirty Guards. [TIMELINE-SPEC.md](TIMELINE-SPEC.md) · [UI-SPEC.md](UI-SPEC.md)
- **FR-UI-8** `⏸️ Deferred` (stretch) pixel text stamp (ฟอนต์ bitmap 5×7)

### FR-SEC — ความปลอดภัย/กันหลุด
- **FR-SEC-1** whitelist สมาชิกคณะสีผ่าน roster/membership + SSO; ผู้ที่ไม่มีที่นั่ง active ในโปรเจกต์ถูกปฏิเสธด้วย `403 ERR-STAND-FORBIDDEN` บน `/review/{slug}` (`📋 Phase 1`)
- **FR-SEC-2** seat-scoped API ค่าเริ่มต้น (`/review/{slug}/{song}` คืนเฉพาะคิวและอุปกรณ์ที่นั่งตัวเอง ไม่มีข้อมูลที่นั่งอื่น/roster/draft)
- **FR-SEC-3** ไม่ส่งผังเต็ม/roster/เพลงไม่ published ให้นักเรียน — **ข้อยกเว้นควบคุมแบบ opt-in รายเพลง (`overview_enabled`, ADR-018):** อนุญาตเฉพาะเมื่อสตาฟเปิด `overview_enabled = TRUE` ใน `rehearsal`/`showcase` คืนเฉพาะ allowlist `{release_id, published_version, rows, cols, row_direction, col_direction, frames, my_seat}` (สีผังเท่านั้น ห้ามมี `sheet`/`equipment`/`moves` ของคนอื่น/ชื่อคน/draft) และเพิกถอนได้ทันที
- **FR-SEC-4** lifecycle 4 โหมด + unified Role × Lifecycle write matrix (`API-SPEC.md` §2.2)
- **FR-SEC-5** watermark ไดนามิก (รหัส/ชื่อ/เวลา) บนหน้าสตาฟและ export ก่อน showcase
- **FR-SEC-6** audit ทุก mutation + export/download + lifecycle + import
- **FR-SEC-7** signed URL (export) TTL 15 นาที; rate limit (แยก Live budget `API-SPEC.md` §6); prod ปิด OpenAPI

---

## 8. Non-functional requirements

| ID | ข้อกำหนด |
|---|---|
| NFR-PERF-1 | Studio playhead 60fps (`transform: translate3d`), interactive TypeScript compile median `< 3 ms` for 150 seats, and Chromium cue-switch median `< 16 ms` for 150–500 seats with `RehearsalSeatGrid.vue` + `v-memo`. The authoritative Python compile benchmark uses the approved `< 15 ms` server median alongside NFR-PERF-2. พิจารณา `<canvas>` เฉพาะเมื่อผัง `> 1,000` ช่องวัดได้เกิน `16ms` (ADR-016). |
| NFR-PERF-2 | API admin p95 < 300ms (ไม่รวม export); student review p95 < 400ms |
| NFR-PERF-3 | Student seat-scoped payload target ≤ 200 KB. NLE/legacy ingress และ v1 compiler/release budgets ใช้ API-SPEC §1 และ TIMELINE-SPEC §7.2. |
| NFR-PERF-4 | Live Sync ผ่าน Adaptive HTTP Polling (`2s` active, latest-wins coalescing): **p95 ≤ `2.5s`** (หน่วงเฉลี่ย ~`1.0s`, ADR-017/018); คิวถี่ระดับ `< 1s` ให้ซ้อมด้วยเมโทรนอมในเครื่อง |
| NFR-OFFLINE-1 | `SeatReview` รองรับ **Warm-Cache / In-Session** (`📋 Phase 1 Rollout Prerequisite`): ล้าง `v1` keys, แยกคีย์ + in-flight ตาม `userId`, Hard TTL `12h` (ตรวจทั้งตอนอ่านและ render), ล้าง storage+state+playback ทันทีเมื่อ `401/403/404`/logout/สลับบัญชี, revalidate ออนไลน์เมื่อ `visibilitychange`/`online`/เปลี่ยนเพลง/ทุก `60s`; กรณีเครื่องตัดเน็ตแล้ว `lockdown` มีผล **เมื่อเชื่อมต่อตรวจสิทธิ์ครั้งถัดไป หรือเมื่อครบ Hard TTL `12h`** (ADR-017, ADR-018) |
| NFR-A11Y-1 | คอนทราสต์ WCAG AA ทั้งพื้นสว่าง `.stand-root` และพื้นมืด `.stand-studio-dark`; ปุ่ม ≥44px (มือถือ); keyboard ครบใน Studio |
| NFR-TYPO-1 | ภาษาไทยไม่บังคับ uppercase/letter-spacing; ตัดบรรทัดตามพยางค์ |
| NFR-AUDIT-1 | audit ครบตาม FR-SEC-6; entity_type `stand.*` |
| NFR-COMPAT-1 | Chrome/Safari มือถือปี 2023+; จอ 360px |
| NFR-SEC-1 | ไม่มีข้อมูล PDPA เกิน whitelist; ไม่มี path ภายในใน payload |

---

## 9. กติกาเวลาและบีต

ที่มา: บทเรียนกติกาเวลาใน repo `piriyalai-green-cheer-stand` (stand-green) และปิดสัญญาใน [TIMELINE-SPEC.md](TIMELINE-SPEC.md) §1 (ADR-016, ADR-018):

1. **Integer Half-Up Boundary-Difference Timing:** `beat_to_ms(b, bpm) = (b * 60_000 + bpm // 2) // bpm` และ `duration_ms = beat_to_ms(end_beat) - beat_to_ms(start_beat)` — หน่วยเวลาเป็น **Integer Beat (`ticks_per_beat = 1`)**, `bpm` (`40..240`) คือจำนวนพัลส์ต่อนาทีเสมอ และรับประกัน Split/Overlay/Auto-Chunk Invariance (คง `core/stand/timing.py` เดิมเฉพาะรายงาน timing legacy)
2. สัดส่วนจังหวะที่รองรับหลัก: **`4/4`** (4 บีต/ห้อง), **`3/4`** (3), **`2/4`** (2), และ **`6/8`** (6 บีตย่อย/ห้อง เน้นบีต 1 และ 4); ความไม่ลงตัวของห้อง (`SUM(beats) % beats_per_bar != 0`) ออกเป็น **non-blocking `BAR_ALIGNMENT_WARNING`** บน `POST .../publish` (ADR-018)
3. **`count_in_beats`** (`0..64`): อยู่ในช่วง pre-roll `[-count_in_beats, 0)` (`pre_roll_ms = beat_to_ms(count_in_beats, bpm)`) — การแก้ค่านี้ไม่เลื่อน `start_beat` ของคลิปใดๆ
4. `stand.frames.beats` มีเพดาน DB `1..128` (คลิปใน `TimelineSourceDoc` ยาวได้ถึง `512` บีตและถูก Auto-chunk ≤ `128` บีตตอนคอมไพล์); `total_beats <= 4,096`
5. ลำดับแสดงจริงยึด **`order_index` (tie-break ด้วย `id`)** ที่บันทึกจากการเรียงลำดับ ส่วน `show_code` เป็นป้ายรหัสที่ผู้ใช้แก้ได้และเป็น import seed (`code` เป็น immutable internal key)
6. intro/outro ที่ไม่มีภาพ: พับเวลาเข้า `beats` ของเฟรมแรก/สุดท้าย หรือวางคลิปค้างท่าบน `main_clips`
7. ช่วงพักระหว่างเพลงไม่ถูกจำลอง (ข้าม) และมีตัวเตือนรอยต่ออุปกรณ์ข้ามเพลงใน `SongbookView`
8. ซ้อมช้า: ปรับความเร็วเล่น (`0.5x`, `0.75x`, `1.0x`, `1.15x`) ใน Web Audio Lookahead Metronome (`lib/stand/metronome.ts`) หรือเพิ่ม `beats` รายคิว
9. Tap Tempo: รีเซ็ตเมื่อเว้นช่วง `> 2,500ms`, เก็บสูงสุด `8` ช่วง (ขั้นต่ำ `3` ครั้ง), ตัด outlier นอก `[0.65 × median, 1.35 × median]`, ปัดเป็น `40..240 BPM`
10. ค่า BPM ที่แก้ชั่วคราวในหน้าซ้อมไม่บันทึกทับเพลงอัตโนมัติ · per-frame explicit ms และไฟล์เสียงอัปโหลดถูก defer ออกจาก Studio v1 (ADR-016)

---

## 10. Anti-leak / data classification

| ข้อมูล | ระดับ | นักเรียนเห็น | สตาฟเห็น |
|---|---|---|---|
| ผังเต็ม (คำสั่งท่า/เป้าหมาย/draft) | confidential | ❌ | ✅ |
| ผังสีรวมรายเพลงเมื่อเปิด `overview_enabled=TRUE` | restricted (opt-in) | ✅ เฉพาะ allowlist (`frames` สี + geometry + `my_seat`, ไม่มีชื่อ/ท่า/equipment/draft) ใน `rehearsal`/`showcase` | ✅ |
| roster (ชื่อ/ชั้น) | confidential | เฉพาะตัวเอง | ✅ |
| song ที่ `draft`/`staff` | confidential | ❌ | ✅ |
| song `published` (ใน rehearsal/showcase) | restricted | ✅ เฉพาะ cue + equipment ตัวเอง (`403` ถ้าไม่มีที่นั่ง active) | ✅ |
| gallery/cinema ทั้งงาน (`⏸️ Deferred`) | restricted | เฉพาะ `showcase` | ✅ |
| export/audio path/audit | confidential | ❌ | ตามสิทธิ์ |
| ป้ายประจำตัวตัวเอง | personal | ✅ | ✅ |

**Watermark:** หน้าสตาฟ + export ทุกชนิดก่อน `showcase` แสดง `รหัสนักเรียน/ชื่อผู้ใช้ + เวลา` จางๆ; ปิดได้เมื่อ lifecycle=`showcase` (ตาม project setting)

---

## 11. Acceptance scenarios

### 11.1 Stand Studio Redesign Sign-Off Scenarios (ต้องผ่านใน Phase 1–6)
1. **Seeded Upgrade & Writer Compatibility (Phase 1)**: apply additive 031 to seeded 030 DB and rerun. Exercise a 030 publish after expansion, drain old writers, then repair and verify stable IDs while writes are paused. Verify 030 browser wire compatibility, activation and rollback under ROADMAP Phase 1.
2. **Green Import & Legacy Round-Trip (Phase 1 & 3)**: Synthetic Green 10×15 fixture (และ optional `STAND_GREEN_TEST_DATA`) นำเข้าได้พร้อม `show_code`, `movement_confirmed=False`, และ `signal` ต่างกันบน `targets` เดียวกัน; เปิดใน Studio (read-time hydration) → แก้และบันทึก → นักเรียนยังเห็น release เดิมจนกว่าจะกด `publish`
3. **Studio NLE & Dual-Runtime Parity (Phases 1–4)**: pass the golden cases and edge cases in TIMELINE-SPEC §8. Verify legacy cue edges and the continued edit/publish path for songs that cannot convert.
4. **Publish & Unified Role × Lifecycle Matrix (Phase 1)**: `POST .../publish` ตรวจ draft และ dependency revisions สำหรับ v1, บล็อก empty output/`has_errors` (`BAR_ALIGNMENT_WARNING` ไม่บล็อก); `staff` ถูกปฏิเสธ `403` เมื่อแก้ใน `lockdown`; `designer`/`staff` ถูกปฏิเสธ `403` ใน `showcase`; `overview_enabled` allowlist ทำงานและเพิกถอนได้ทันที; caller ที่ไม่มีที่นั่งได้ `403` บน `/review/{slug}`
5. **Seat Swap & Multi-Layout Isolation (Phase 1–2 & 5)**: สลับ A1↔B2 → คิวพิกัดคงที่ + `swap-history` แสดงประวัติครบ; นักเรียนที่มีที่นั่ง 2 ผังรับ polling เฉพาะผังที่ได้รับอนุญาต (`?layout_id=`) และทิ้ง stale response เมื่อถูกสลับ/ถอดที่นั่ง
6. **Live Sync, Single-Release Lock & Concurrency (Phase 1 & 5)**: บล็อก `publish` ขณะรันซ้อมสด (`409 ERR-STAND-LIVE-SONG-ACTIVE`); บังคับ `expected_release_id` (`409 ERR-STAND-LIVE-RELEASE-MISMATCH`) และ `expected_seq`/`takeover`; conductor ใช้ ID+cues จาก snapshot เดียวและ heartbeat ตรวจทั้งสอง token; `SeatReview` รับคิวล่าสุดภายใน **p95 ≤ `2.5s`** (latest-wins coalescing) และโหลด `/review/{slug}/{song}` ใหม่เมื่อ `release_id` เปลี่ยน
7. **Cache Security & Honest Offline Boundary (Phase 1 Gate & Phase 5)**: ล้าง `v1` keys; คีย์ + in-flight ผูก `userId`; logout/สลับบัญชี/`401`/`403`/`404` ล้าง storage + state + หยุด playback ทันที; แท็บที่เปิดค้าง revalidate ออนไลน์ได้จริง รวม overview ที่เพิกถอนขณะ live poll ยังสำเร็จใน Phase 5; เครื่องที่ออฟไลน์แล้วหมดอายุที่ Hard TTL `12h`
8. **3-Mode A4 Printing & Performance Benchmark (Phase 5–6)** — `GalleryView` prints all three views using the selected source and marks draft output. Verify both 150-seat compiler budgets, Chromium cue switching and playhead cadence under NFR-PERF-1, worst-case expansion, and applicable ingress limits.

### 11.2 Post-Redesign / Deferred Acceptance Scenarios (`⏸️ Deferred Gate`)
- **D1 (`024` Live-Ref Pattern ×N)**: สร้าง pattern ใน `stand.patterns`, attach 5 เฟรม → ×5, detach 1 เฟรม
- **D2 (ARQ Worker Exports 5 ชุด — ปิด Finding #18 ก่อนเริ่ม)**: สร้าง storyboard/inventory/packing/badge/songsheet พร้อม watermark ตาม lifecycle + retention 7 วัน
- **D3 (Full `public.*` Cutover & Showcase 3 แท็บ — ปิด Finding #17 ก่อนเริ่ม)**: ย้ายข้อมูล cheering เดิมทั้งหมดและเปิด Showcase Gallery/Cinema/IG Story badge

---

## 12. Traceability matrix

| Requirement | Spec / Model | API (`API-SPEC`) | UI (`UI-SPEC`) | Export / Print | Redesign Phase |
|---|---|---|---|---|---|
| FR-SYS-1..4 | `DATA-MODEL` §3–§8 | §1 conventions | — | — | Baseline (`✅`) + P1/P2 boundary |
| FR-PROJ-1..5 | projects/members | 4.1 | ProjectHome/Settings | — | Baseline (`✅`) + P2 Settings fix |
| FR-MEMBER-1..3 | members | 4.1, §2.2 | Settings | — | Baseline (`✅`) + P1 `STAND_LIVE` |
| FR-LAYOUT-1..6 | layouts (`023/030/031`) | 4.2, 4.14 | StandView/Settings | — | Baseline (`✅`) + P1/P2 |
| FR-ZONE-1..4 | zones + `TIMELINE-SPEC` §7.1 | 4.2 | StandView/Studio | — | Baseline (`✅`) + P1 guard / P2–P4 |
| FR-PROP-1..4 | props / `layouts.equipment` | 4.3, 4.14 | StandView/Analytics | inventory / print | Baseline (`✅`) + P2 |
| FR-ACTION-1..3 | actions / `TIMELINE-SPEC` §3–§4 | 4.3, 4.14 | Studio | storyboard | Baseline (`✅`) + P1–P4 |
| FR-SONG-1..8 | songs + `TIMELINE-SPEC` §1, §6 | 4.4, 4.14 | SongbookView/Studio | songsheet / print | Baseline (`✅`) + P1–P3 |
| FR-FRAME-1..8 | frames (derived) + `TIMELINE-SPEC` | 4.5, 4.14 | Studio/Gallery | storyboard / print | Baseline (`✅`) + P1–P4 |
| FR-PAT-1..7 | `layouts.saved_patterns` (+ `patterns` 024) | 4.6, 4.14 | StudioAssetBin | — | P1 (OCC) + P4 |
| FR-TRACK-1..5 | `TIMELINE-SPEC` (`OverlayTrack`/Wave) | 4.7, 4.14 | StudioTimeline | — | P1 + P4 |
| FR-LYRIC-1..4 | `lyric_lines` + `TIMELINE-SPEC` (`LyricTimelineBlock`) | 4.7, 4.14 | Songbook/Studio/Print | songsheet / print | Baseline (`✅`) + P1–P3 |
| FR-ROSTER-1..5 | roster_members | 4.8, 4.14 | BadgesView | packing/badge | Baseline (`✅`) + P2 |
| FR-SWAP-1..5 | seat_assignments/swaps | 4.8, 4.14 | BadgesView | packing | Baseline (`✅`) + P2 |
| FR-LIVE-1..5 | `live_state` (`031`) + ADR-017 | 4.9 | LiveConductorView/SeatReview | — | P1 + P5 |
| FR-VIEWER-1..8 | `songs.release` (derived) + ADR-017 | 4.13, 4.14 | SeatReview | print / badge | Baseline (`✅`) + P5 |
| FR-GAL-1..5 | `row-sheet` / `seat-preview` | 4.10, 4.14 | GalleryView (3 A4 prints) | print / storyboard | Baseline (`✅`) + P5 |
| FR-ANLZ-1..6 | derived from `equipment` | 4.10, 4.14 | AnalyticsView | print / inventory | Baseline (`✅`) + P2 |
| FR-EXP-1..6 | export_jobs | 4.11 | EXPORTS.md | ARQ worker 5 sets | Post-Redesign (`⏸️`) |
| FR-IMP-1..6 | `green_import` + `import_batches` | 4.12, 4.14 | SettingsView | — | Baseline (`✅`) + P1 hydrate |
| FR-UI-1..8 | ADR-015/016 | — | §2–§13 | — | P2–P5 |
| FR-SEC-1..7 | projects/release/auth cache | 4.14, §5–§6 | all + `stores/auth.ts` | watermark | P1 + P2 + P5 |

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
