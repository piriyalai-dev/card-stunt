# ROADMAP — ลงมือสร้างระบบแสตน v1

> ทุกเฟสต้องรักษา SEP-1..8 · ไม่แตะตาราง/หน้า Pixel · ทดสอบบน host (Docker ไม่มี DNS)
> เกณฑ์ "เสร็จ" ของแต่ละเฟส = โค้ด + test + UI ใช้งานได้จริงบน staging

---

## Phase 0 — Spec freeze (รอบนี้)

**ส่งมอบ:** ชุดเอกสาร `docs/5-cheer-stand/` ครบ 10 ไฟล์ + traceability matrix ไม่มีช่องว่าง

**Exit:** เจ้าของ/ผู้ใช้อ่านและอนุมัติ; ไม่มี TBD ที่กระทบ v1

---

## Phase 1 — Skeleton & foundation

**ส่งมอบ**
- migrations `023_stand_core` … `026_stand_roster` (schema `stand` + ตารางครบตาม `DATA-MODEL.md`)
  — ⚠️ 022 ถูกใช้โดย `022_remove_houses` แล้ว; ops (import/export) ต้องมาก่อน roster เพราะ FK
- `core/stand/{constants,grid,timing,rbac}.py`, `models/stand/*`, `config/stand_roles.json`
- `routers/stand/{projects,layouts,props,actions}.py` + services
- ลงทะเบียน `stand_router` ใต้ `/api/v1/stand` (ไม่แตะ router เดิม)
- frontend: `router/stand.ts`, `StandShell`, `ProjectHome`, `styles/stand.css` (tokens §2), layout 5 แท็บ (placeholder)
- app launcher Pixel/Stand สำหรับ non-student ครั้งแรก (จำ choice ต่อผู้ใช้ + สลับได้จากเมนู)
- `test_stand_boundary.py` + `test_stand_projects.py`

**Exit criteria**
- สร้าง/ดู/แก้ project + members ได้; lifecycle เริ่ม `preparation`
- boundary tests ผ่าน (ไม่มี import ตาราง/โมดูล Pixel)
- หน้า `/stand` โหลดได้ด้วยธีม dark, 5 แท็บวางโครง

**ความเสี่ยง:** ชนชื่อ route/guard กับ student redirect ของ Pixel → แก้ guard ให้ route `stand-*` ผ่าน

---

## Phase 2 — ใบเพลง + Studio (single-hand)

**ส่งมอบ**
- layouts CRUD/resize/blocked + label preset; zones (backend)
- props/actions CRUD + delete guard
- songs CRUD/reorder/status/publish validation + audio upload/signed URL + duplicate
- frames CRUD/reorder/duplicate + `grid_data` single + timing endpoint
- Import CSV frames (legacy subset)
- UI: `SongbookView` (drag reorder, transition indicator, publish warnings)
- UI: `StudioView` v1 (paint/erase/undo/filmstrip/beat grid/metronome/tap tempo/waveform/audio, frame meta)
- `SeatGrid` canvas/DOM + label rails + zoom/pan

**Exit criteria**
- สร้างงาน 15×10 → เพลง → 20 เฟรม → ทาสี → ดู timing ถูกต้อง
- publish ที่ `SUM%4 != 0` ถูกบล็อก; head force ได้ + audit
- Playwright: studio paint/undo/audio upload

**ความเสี่ยง:** performance ผัง >1,000 ช่อง → ใช้ canvas + rAF coalescing

---

## Phase 3 — Zones UI, dual-hand, patterns, tracks/lyrics

**ส่งมอบ**
- zones UIใน Settings/Studio + zone paint overlay
- dual-hand: edit `grid_l/grid_r`, สลับ L/R/both, viewer flip
- Pattern Library: CRUD, attach/detach/promote, `×N`, usage endpoint, duplicate hash groups
- Action tracks/clips: global/zone/individual UI + time range; lyric lines/clips CRUD; cue/lyric highlight editing
- Studio tools: mirror, fill row/col, onion, ripple, clone/loop, duplicate
- Gallery (basic cards + filters "เฉพาะเฟรมมีสี"/"ซ่อนซ้ำ")

**Exit criteria**
- Acceptance ข้อ 2 (pattern ×5 แก้ครั้งเดียว) และข้อ 3 (dual-hand) ผ่าน
- pattern geometry mismatch ถูกปฏิเสธ; detach ไม่กระทบเฟรมอื่น
- e2e: pattern attach/update/detach

**ความเสี่ยง:** hash canonical JSON ไม่ stable → กำหนด canonicalization + test fixture

---

## Phase 4 — Roster, seats, swaps, badges

**ส่งมอบ**
- roster CRUD + import xlsx/csv/json (whitelist) + search
- seat assignment: assign/move/unassign; swap preview/commit/history; audit
- `BadgesView`: roster table, swap dialog, badge preview (IG 9:16 + PDF print), QR
- packing data endpoint (ต่อที่นั่ง)
- viewer resolution groundwork (`roster_members.user_id/student_code`)

**Exit criteria**
- สลับ A1↔B2 แล้ว cue individual ยังอยู่ที่พิกัดเดิม; ประวัติ + batch ถูกต้อง
- badge PDF ไทยไม่ล้น; QR เปิด `/stand/e/{slug}`
- partial unique กันชน: 1 คน/ที่นั่ง และ 1 ที่นั่ง/คน

**ความเสี่ยง:** ข้อมูล roster ซ้ำ/ขาด → import report ชัดเจน + UI แก้รายคน

---

## Phase 5 — Lifecycle, anti-leak, live, student viewer

**ส่งมอบ**
- lifecycle transitions + matrix enforcement ทุก endpoint
- viewer: `/stand/e/:slug` 3 แท็บ (ที่นั่งของฉัน / คิวของฉัน / โชว์ของเรา)
- seat-scoped `my-cues` (own + neighbors สีเท่านั้น), hand flip, change highlight, gear checklist, what's changed
- practice player NOW/NEXT, speed, A-B loop, metronome/audio, live follow
- offline cache + stale banner
- Conductor + live_state + SSE + fallback polling
- watermark (หน้าสตาฟ + viewer ตาม policy) + audit

**Exit criteria**
- Acceptance ข้อ 4 (lifecycle), ข้อ 5 (swap), ข้อ 6 (live), ข้อ 9 (anti-leak) ผ่าน
- security matrix test: lifecycle × role ครบ
- Network payload ของ student ไม่มีผังเต็ม/roster/ชื่อเพื่อน

**ความเสี่ยง:** SSE หลุดในโรงเรียน → heartbeat + reconnect + polling fallback

---

## Phase 6 — Gallery, cinema, analytics, exports

**ส่งมอบ**
- Gallery เต็ม: filters, duplicate hide, `×N` badges, multi-select, reorder, open studio
- Cinema player: whole show/song, subtitle, filmstrip, focus seat, fullscreen, BPM/metronome
- Analytics: inventory (+buffer), packing list, impossible swaps, heatmap, readiness; exports
- Export 5 ชุดตาม `EXPORTS.md` + worker job + watermark + retention/purge

**Exit criteria**
- Acceptance ข้อ 7 (exports) ผ่าน; PDF ไทย/QR/ตารางถูก
- inventory/packing ตรงกับ analytics JSON
- export job ไม่บล็อก request; download signed; purge 7 วัน

**ความเสี่ยง:** PDF 151 เฟรมช้า/ไฟล์ใหญ่ → cap 200MB, render เป็นหน้า, progress

---

## Phase 7 — Import legacy & cutover

**ส่งมอบ**
- import dry-run/commit + report (file upload + published CSV ผ่านเบราว์เซอร์)
- mapping ครบ `songs/frames/grids/lyrics/students/extras` + auto pattern
- import ตาราง cheering เดิม (`public.*`) → `stand.*` ตาม `IMPORT-AND-MIGRATION.md` §7
- cutover staging → ใช้งานจริง; เก็บ legacy read-only
- แผน decommission (+ ADR แยก)

**Exit criteria**
- Acceptance `IMPORT-AND-MIGRATION.md` §10 ครบ
- staging ซ้อมจริง 1 รอบผ่าน acceptance SPEC §11 ทั้ง 10 ข้อ
- rollback path ทดสอบแล้ว (สลับ entry)

**ความเสี่ยง:** ข้อมูล legacy มีแถวเพี้ยน → dry-run report ก่อน; ห้าม commit ถ้ามี error

---

## Test strategy

| ชั้น | เครื่องมือ | ครอบอะไร |
|---|---|---|
| Backend unit | pytest | grid validation/hash, timing (frame_ms/start/total/%4), perspective flip, pattern resolution, lifecycle visibility |
| Backend integration | pytest + test DB (5436) | ทุก router: CRUD, permission matrix, seat-scoped payload, swap transaction, live state, import commit, export job enqueue |
| Security | pytest | lifecycle × role matrix; student payload snapshot (ไม่มี field ต้องห้าม); 403/404; rate limit |
| Boundary | pytest + grep | import ห้ามข้ามโมดูล; SQL ห้ามตาราง Pixel; OpenAPI path ไม่ทับ |
| Data import | fixtures | bundle ย่อ + full 151; error/warning codes ครบ; idempotent re-import |
| Exports | pytest + pdf text extract / image diff | 5 ชนิด, watermark, PDPA, signed URL, purge |
| Frontend unit | vitest | timing/metronome/perspective/pattern store/seatView, SeatGrid geometry |
| Frontend e2e | Playwright (mock API) | 5 แท็บ, studio paint/pattern, viewer 3 แท็บ, lifecycle gating, cinema |
| Performance | benchmark | ผัง 1,000 ช่อง ≥55fps; viewer payload ≤200KB; SSE <1s |
| Docs | manual checklist | traceability ไม่มีช่องว่าง; enum/permission ตรงกัน 3 ฉบับ; link ถูก |

### Test fixtures (ขั้นต่ำ)
- project 15×10 + 2 songs × 5 frames
- props 4 สี + actions 3
- pattern 1 ตัวใช้ 3 เฟรม
- roster 10 คน + assignments + 1 swap batch
- student user ผูก roster

---

## v1 Definition of Done

1. Acceptance SPEC §11 ข้อ 1–10 ผ่านบน staging
2. SEP-1..8 มี test/ตรวจอัตโนมัติ
3. Import legacy 151 เฟรมได้ 0 error และ timing ตรง
4. หน้า stand ทั้ง 5 แท็บ + student 3 แท็บ ใช้งานจริงได้ด้วยธีม Dark Stage
5. Exports 5 ชุดดาวน์โหลดได้ + watermark + retention
6. ไม่มีการแก้ตาราง/หน้า Pixel; rollback ได้
7. เอกสารอัปเดตตามจริง (ถ้าเปลี่ยนแปลงระหว่างทำ → ADR + แก้ spec)

---

## Post-v1 backlog

- Video สาธิตต่อ song (upload/stream) — ตอนนี้ optional field
- Google Sheets OAuth/Service Account + scheduled sync
- Pattern version pinning/history
- Pixel text stamp (ถ้าไม่ทันใน Phase 3)
- Per-frame explicit ms (ผูกไฟล์เสียงตรง)
- Real-time multiplayer editing (CRDT/OT)
- Multi-layout shared-edit ผ่าน `song_group_id`
- Decommission cheering เดิม + archive
- Student readiness analytics เชิงลึก (รายคน)
- PWA offline เต็มรูปแบบ (cache static + assets)
