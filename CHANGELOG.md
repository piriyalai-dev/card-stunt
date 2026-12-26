# Changelog

> **บันทึกการนับเวอร์ชันย้อนหลัง (26 ธ.ค. 2026):** ปรับนับเวอร์ชันย้อนหลังจาก Git commits & PRs ให้ครบทุก patch/fix/feature ตั้งแต่ `0.1.0` จนถึงปิดงาน Pixel Stand (`1.27.2`) พร้อมอัปเดตเลขของ Release เดิมและปล่อย Release รอบใหม่ให้ครบถ้วน

## [Unreleased] — ยังไม่ตัดเวอร์ชัน

## [1.27.3] — 2026-12-27 — เปลี่ยนชื่อ repo เป็น piripixel และอัปเดตลิงก์อ้างอิง

- เปลี่ยนชื่อ repository จาก `piriyalai-dev/card-stunt` เป็น `piriyalai-dev/piripixel`
- อัปเดต `REPO_SLUG` ใน `release.sh`, ลิงก์เปรียบเทียบใน `CHANGELOG.md` และเอกสารอ้างอิงในโปรเจค

**Migration:** ไม่มี

## [1.27.2] — 2026-12-26 — ปิดงาน Pixel Stand + นับเวอร์ชันย้อนหลังละเอียดจาก Git commits & ปล่อย Release รอบ ธ.ค. 2026

- ปิดงาน Pixel Stand รอบปัจจุบัน พร้อมนับเวอร์ชันย้อนหลังละเอียดครบทุก commit/PR
- อัปเดต `scripts/version-manifest.tsv`, `CHANGELOG.md`, tags และ GitHub Releases ให้เป็นปัจจุบัน

**Migration:** ไม่มี

## [1.27.1] — 2026-12-26 — test(e2e): verify stunt PNG download from list and detail dialog

- test(e2e): verify stunt PNG download from list and detail dialog (main · commit `d2134b6`)

**Migration:** ไม่มี

## [1.27.0] — 2026-12-25 — feat(checkin): add reserve-only round mode

- feat(checkin): add reserve-only round mode (PR #72 · commit `27ded69`)

**Migration:** `053_checkin_round_mode`

## [1.26.0] — 2026-12-24 — feat(checkin): ต้องเลือกห้อง/หลักก่อนเช็กชื่อ

- feat(checkin): ต้องเลือกห้อง/หลักก่อนเช็กชื่อ (PR #70 · commit `0429494`)

**Migration:** ไม่มี

## [1.25.0] — 2026-12-24 — feat(activity): detailed Thai activity descriptions for Pixel Stand

- feat(activity): detailed Thai activity descriptions for Pixel Stand (PR #71 · commit `faf6444`)

**Migration:** `052_activity_detail`

## [1.24.0] — 2026-12-24 — Forward readable Pixel activity to PIRIvoice Live Logs

- Forward readable Pixel activity to PIRIvoice Live Logs (PR #69 · commit `36589cc`)

**Migration:** `051_activity_history`

## [1.23.2] — 2026-12-23 — Sync Dec 22 production hotfixes into main

- Sync Dec 22 production hotfixes into main (PR #68 · commit `ec5213a`)

**Migration:** `050_scene_pdf_export`

## [1.23.1] — 2026-12-23 — Include the whole classroom in Pixel room check-in

- Include the whole classroom in Pixel room check-in (PR #67 · commit `7e92d8b`)

**Migration:** `049_checkin_student_no`

## [1.23.0] — 2026-12-23 — Expose scoped Pixel Stand events for PIRIvoice Live Logs

- Expose scoped Pixel Stand events for PIRIvoice Live Logs (PR #66 · commit `d2f1e18`)

**Migration:** `047_ops_checkin_time_index`, `048_ops_viewer_samples`

## [1.22.0] — 2026-12-21 — feat(checkin): allow assigner to confirm reserve arrival

- feat(checkin): allow assigner to confirm reserve arrival (main · commit `ca2846d`)

**Migration:** ไม่มี

## [1.21.3] — 2026-12-20 — fix(checkin): staff role alone grants check-in access

- fix(checkin): staff role alone grants check-in access (PR #65 · commit `852f066`)

**Migration:** ไม่มี

## [1.21.2] — 2026-12-20 — perf(pixel): micro-batch field ready and help writes

- perf(pixel): micro-batch field ready and help writes (PR #64 · commit `548e1e6`)

**Migration:** ไม่มี

## [1.21.1] — 2026-12-20 — fix(pixel): parallelize field writes, filter hub fanout and meet 48px targets

- fix(pixel): parallelize field writes, filter hub fanout and meet 48px targets (PR #63 · commit `ece9452`)

**Migration:** ไม่มี

## [1.21.0] — 2026-12-19 — feat(pixel): final staff check-in, temporary substitution and reference UI

- feat(pixel): final staff check-in, temporary substitution and reference UI (PR #62 · commit `f3953b5`)

**Migration:** `045_checkin_core`, `046_checkin_workflow`

## [1.20.1] — 2026-12-18 — fix(ui): navigate directly to help workspace from LiveControl help card

- fix(ui): navigate directly to help workspace from LiveControl help card (main · commit `334dee9`)

**Migration:** ไม่มี

## [1.20.0] — 2026-12-18 — feat: pixel pilot field control (B2–B4) + B4 UI recovery from approved reference

- feat: pixel pilot field control (B2–B4) + B4 UI recovery from approved reference (PR #61 · commit `0f2cf6c`)

**Migration:** `041_field_grant_scopes`, `042_field_assignments`, `043_field_dispatch`, `044_field_help_cases`

## [1.19.0] — 2026-12-17 — Pixel B1b: guard status, effective dispatch queue, and editor guard UI

- Pixel B1b: guard status, effective dispatch queue, and editor guard UI (PR #60 · commit `ca2dde3`)

**Migration:** ไม่มี

## [1.18.0] — 2026-12-17 — Pixel B1b: publish review, field runs, and guarded release publish

- Pixel B1b: publish review, field runs, and guarded release publish (PR #59 · commit `40217ea`)

**Migration:** `038_field_runs`, `039_release_manifests`, `040_guarded_publish`

## [1.17.0] — 2026-12-17 — B1a: shell navigation, stand map/readiness/attendance, seat viewer & roster UX

- B1a: shell navigation, stand map/readiness/attendance, seat viewer & roster UX (PR #58 · commit `d575863`)

**Migration:** ไม่มี

## [1.16.0] — 2026-12-17 — B0: lock student viewers to the active live cue

- B0: lock student viewers to the active live cue (PR #57 · commit `66b742c`)

**Migration:** `037_live_viewer_lock`

## [1.15.1] — 2026-12-16 — fix: use white cells and black ink in monochrome cue sheets

- fix: use white cells and black ink in monochrome cue sheets (main · commit `9e0d590`)

**Migration:** ไม่มี

## [1.15.0] — 2026-12-16 — feat: support native export downloads and monochrome cue sheets

- feat: support native export downloads and monochrome cue sheets (main · commit `a4d1774`)

**Migration:** `036_export_pdf_color_mode`

## [1.14.1] — 2026-12-16 — fix: publish overview PDF through the export output path

- fix: publish overview PDF through the export output path (main · commit `ee907c6`)

**Migration:** ไม่มี

## [1.14.0] — 2026-12-16 — feat: show progress for export downloads

- feat: show progress for export downloads (main · commit `fe41253`)

**Migration:** ไม่มี

## [1.13.1] — 2026-12-16 — fix: merge large PDF exports locally on the worker

- fix: merge large PDF exports locally on the worker (main · commit `1f93634`)

**Migration:** ไม่มี

## [1.13.0] — 2026-12-16 — feat: export printable seat checklists by stand column

- feat: export printable seat checklists by stand column (main · commit `f699fa4`)

**Migration:** ไม่มี

## [1.12.0] — 2026-12-15 — Copy stunt images between projects

- Copy stunt images between projects (PR #56 · commit `2689e2a`)

**Migration:** ไม่มี

## [1.11.0] — 2026-12-15 — Fit fullscreen attendance maps in landscape

- Fit fullscreen attendance maps in landscape (PR #55 · commit `5473e85`)

**Migration:** ไม่มี

## [1.10.0] — 2026-12-15 — Show attendance and connection status on fullscreen stand maps

- Show attendance and connection status on fullscreen stand maps (PR #54 · commit `8b30c76`)

**Migration:** ไม่มี

## [1.9.0] — 2026-12-15 — Add Pixel attendance rounds and Excel export

- Add Pixel attendance rounds and Excel export (PR #53 · commit `d84c264`)

**Migration:** `035_attendance_rounds`

## [1.8.0] — 2026-12-14 — feat(stunts): auto-fill and auto-generate CODE_XX stunt codes

- feat(stunts): auto-fill and auto-generate CODE_XX stunt codes (PR #52 · commit `79a7f48`)

**Migration:** ไม่มี

## [1.7.1] — 2026-12-11 — fix(export): รหัสสีในทุกช่องชัดขึ้น + ขยาย QR

- fix(export): รหัสสีในทุกช่องชัดขึ้น + ขยาย QR (PR #51 · commit `58b2ca6`)

**Migration:** ไม่มี

## [1.7.0] — 2026-12-11 — feat(export): A4 print layouts ใหม่ + เอา watermark ออกจาก export

- **ใบโค้ดรายคน** (`format="pdf"`): A4 แนวตั้ง · 1 คน/แผ่นขึ้นไป · 3 คอลัมน์ × 4 แถว
  = 12 โค้ด/หน้า · การ์ดละ 1 โค้ดพร้อมตารางสีย่อยของที่นั่งนั้น · หัวมีชื่อผู้ถือ
  ช่องที่นั่ง (เช่น `A-01`) ชื่อแสตน และ QR
- **แผ่นรวมภาพโค้ด** (`format="sheet"`): A4 แนวตั้ง · 2 คอลัมน์ × 6 แถว = 12 โค้ด/หน้า
  · การ์ดละ 1 โค้ด + ภาพอ้างอิง (reference image) หรือภาพกริดสีเป็น fallback
- **ไม่มีลายน้ำในไฟล์ export ทุกชนิด** — ทั้ง PDF, แผ่นรวมภาพ และ
  `manifest.json`/`README.txt` ของ ZIP · ลายน้ำหน้าจอผู้ชมคงเดิม
- QR ของทั้งสองไฟล์ใช้ `viewer_origin` ของ job (frontend ส่ง origin ปัจจุบัน)
  แล้ว fallback `PUBLIC_WEB_ORIGIN`
- PDF งานใหญ่แบ่ง chunk แล้ว merge ผ่าน Gotenberg PDF engines · worker timeout 1200s
  และ `gotenberg --api-timeout=300s` (จาก 120s) สำหรับ request/merge ขนาดใหญ่
- `format`, `stunt_ids`, `export_jobs.sheet_stunt_ids` และ API เดิมไม่เปลี่ยน

**Migration:** ไม่มี

## [1.6.2] — 2026-12-11 — fix(export): format shirt size as "size M อก 38"

- fix(export): format shirt size as "size M อก 38" (main · commit `17cee22`)

**Migration:** ไม่มี

## [1.6.1] — 2026-12-11 — fix(export): flatten shirt-size name column and add running number

- fix(export): flatten shirt-size name column and add running number (main · commit `8fcb3d7`)

**Migration:** ไม่มี

## [1.6.0] — 2026-12-11 — feat(export): add shirt-size Excel export by seat row

- การ์ดใหม่ในหน้า **ส่งออกไฟล์**: **Excel ไซส์เสื้อตามแถวที่นั่ง** (ทั้งงาน ทุกระดับชั้น)
  · คอลัมน์ `ที่ (เลขที่รัน 1..N) | ตำแหน่ง (ที่นั่ง) | ชื่อ - สกุล | ห้อง | เลขที่ | ไซส์`
  · ไซส์แสดงเป็น `size M อก 38` · เอาเฉพาะคนที่ขึ้นแสตนแล้ว เรียง A1→A33, B1→B33
- **ชีทเดียว รวมทุกแถวที่นั่ง** — ด้านล่างมีสรุปไซส์ทั้งงาน + matrix สรุปแต่ละแถว
- ปุ่มลัด **Export ไซส์ทั้งงาน** ในแท็บ **สรุปไซส์เสื้อ** (พาไปการ์ด export)
- `POST /events/{id}/shirt-sizes/export` (synchronous — worker เข้าไม่ถึง PIRIvoice)

**Migration:** ไม่มี

## [1.5.1] — 2026-12-11 — fix(badge): remove diamond separator in badge meta bar

- fix(badge): remove diamond separator in badge meta bar (main · commit `adde3c3`)

**Migration:** ไม่มี

## [1.5.0] — 2026-12-11 — feat(export): แผ่นโค้ด/โพยรายที่นั่ง 3×4 + แบ่งหน้าต่อคน

- เปลี่ยน layout เป็น **3 คอลัมน์ × 4 แถว = 12 ช่อง/หน้า** (เดิม 4×3) · เกิน 12 ขึ้นหน้าใหม่ต่อเนื่อง
- **แผ่นโค้ด**: 1 ช่อง = 1 โค้ด
- **โพยรายที่นั่ง**: 1 คน/แผ่นขึ้นไป · 1 ช่อง = 1 โค้ดของเจ้าของแผ่น · เกิน 12 ขึ้นแผ่นใหม่
  ของคนเดิม (หัวแผ่นซ้ำชื่อ/ที่นั่ง + “แผ่น X/Y”)
- ใช้รายการโค้ด/ลำดับ **ชุดเดียวกัน** ทั้งสองไฟล์ · ปุ่ม “สร้างแผ่นโค้ด PDF” และ
  “สร้างโพยรายที่นั่ง PDF” อยู่ในแผง **“ลำดับบนแผ่น”** ของ `ExportCenter`
- `POST /events/{id}/exports` รับ `stunt_ids` (เรียงตามลำดับ) ทั้ง `format="sheet"` และ `"pdf"`;
  เก็บใน `export_jobs.sheet_stunt_ids` · job เก่าที่ยังไม่มีค่าใช้ fallback `is_main` + published
- เลือกโค้ดที่ยัง `draft`/`ready` ได้ และถูกพิมพ์จริง (worker ไม่กรอง published เมื่อระบุ `stunt_ids`)
- หัวแผ่น + QR แสดงทุกหน้า (แผ่นหน้า 2+ แจกให้ทุกคนเช่นกัน)
- เพิ่ม `core/export_layout.py` เป็นแหล่งค่าคงที่ 3×4 ร่วมกัน

**Migration:** `034_export_sheet_selection`

## [1.4.1] — 2026-12-11 — fix(ops): backup multi-env ให้เหมือน pirivoice

- fix(ops): backup multi-env ให้เหมือน pirivoice (PR #47 · commit `93264c1`)

**Migration:** ไม่มี

## [1.4.0] — 2026-12-11 — feat(badge): ป้ายชื่อ Pixel Crew ดีไซน์สีเต็ม (A4 แนวนอน)

- เปลี่ยนหน้าตาป้ายชื่อที่ export เป็น PDF ให้ตรงแบบ Pixel Crew ฉบับสีเต็ม: ฉาก pixel art
  (ท้องฟ้า/อาคารพิริยาลัย/สนามกีฬา/ลู่วิ่ง), กรอบมุมหมากรุก, ริบบิ้น PIXEL CREW + ช่อมะกอก,
  กรอบชื่อนักเรียน, แถบชั้น/เลขที่ และรหัสที่นั่งไล่เฉดขาว→แดง
- เพิ่ม `services/badge_art.py` — pixel engine + งานศิลป์ static (พอร์ตจาก HTML ต้นแบบ)
  · งานศิลป์ทุกชิ้นฝังเป็น CSS background data URI **ครั้งเดียวต่อเอกสาร** ไม่ซ้ำทุกหน้า
- ฟอนต์ **Prompt** + **Chakra Petch** (OFL) ฝัง base64 ใน PDF แทน Noto Sans Thai (ยังเก็บเป็น fallback)
- ไม่แสดงเส้นไกด์รูเจาะบนป้ายที่พิมพ์แล้ว
- ชื่อนักเรียน/ชื่อฝ่ายยาวถูกย่อฟอนต์อัตโนมัติ ไม่ล้นกรอบ
- แถบชั้น/เลขที่ใช้ช่องว่างคั่นระหว่างห้องกับเลขที่ (เอาเครื่องหมาย ◆ ออก)

**Migration:** ไม่มี

## [1.3.0] — 2026-12-10 — feat(export): แผ่นโค้ด A4 4×3 + เลือก/จัดลำดับโค้ดตอน export

- feat(export): แผ่นโค้ด A4 4×3 + เลือก/จัดลำดับโค้ดตอน export (PR #46 · commit `68dab29`)

**Migration:** `034_export_sheet_selection`

## [1.2.0] — 2026-12-10 — feat: render Pixel Crew badges via Gotenberg

- เปลี่ยนการเรนเดอร์ป้ายจาก Pillow raster → **HTML → PDF ผ่าน Gotenberg**
  (`services/badge_render.py`) · 1 ป้าย = 1 หน้า A4 แนวนอน
- badge payload เพิ่ม `kind` (`seat` / `reserve` / `position` / `none`)
- ⚠️ backend ต้องมี `GOTENBERG_URL` (ตั้งใน `docker-compose.app.yml` แล้ว) ·
  ถ้า Gotenberg ไม่พร้อม ผู้ใช้ได้ HTTP 503

**Migration:** ไม่มี

## [1.1.0] — 2026-12-09 — feat: shirt sizes + A4 landscape badge PDF

- feat: shirt sizes + A4 landscape badge PDF (PR #45 · commit `ab8075a`)

**Migration:** `033_shirt_sizes`

## [1.0.0] — 2026-12-09 — docs: record production presence rollout

- docs: record production presence rollout (PR #44 · commit `d0fc8f3`)

**Migration:** ไม่มี

## [0.36.0] — 2026-12-09 — feat(viewer): presence, sync/ACK, readiness, and Phase 5–6 hardening

- feat(viewer): presence, sync/ACK, readiness, and Phase 5–6 hardening (PR #43 · commit `e8e0a0e`)

**Migration:** `032_events_live_seq`

## [0.35.1] — 2026-12-09 — fix(export): เรียงเลขห้องแบบ natural ทั้ง API และไฟล์ Excel

- fix(export): เรียงเลขห้องแบบ natural ทั้ง API และไฟล์ Excel (PR #42 · commit `1fa8cd9`)

**Migration:** ไม่มี

## [0.35.0] — 2026-12-08 — feat(export): รวมตำแหน่งเป็นข้อความและสรุปตำแหน่งว่างรายห้อง

- feat(export): รวมตำแหน่งเป็นข้อความและสรุปตำแหน่งว่างรายห้อง (PR #41 · commit `5a2d89c`)

**Migration:** ไม่มี

## [0.34.0] — 2026-12-08 — Clean Workspace UX redesign and staging QA

- Clean Workspace UX redesign and staging QA (PR #40 · commit `746783c`)

**Migration:** ไม่มี

## [0.33.0] — 2026-12-06 — Complete Stand Studio phases 4–6

- Complete Stand Studio phases 4–6 (PR #39 · commit `a361c9f`)

**Migration:** ไม่มี

## [0.32.0] — 2026-12-06 — feat(stand): Phase 3 Stand Studio MVP & Legacy Continuity

- feat(stand): Phase 3 Stand Studio MVP & Legacy Continuity (PR #38 · commit `d79d93c`)

**Migration:** ไม่มี

## [0.31.0] — 2026-12-05 — feat(stand): Phase 2 — Frontend Compiler Parity, Normalized Boundary Lint & Clean Management UI

- feat(stand): Phase 2 — Frontend Compiler Parity, Normalized Boundary Lint & Clean Management UI (PR #37 · commit `91986c5`)

**Migration:** ไม่มี

## [0.30.0] — 2026-12-05 — feat(stand): rehearsal-first workflow + Stand Studio Redesign Phase 1 (Migration 031, compiler, live sync, cache security)

- feat(stand): rehearsal-first workflow + Stand Studio Redesign Phase 1 (Migration 031, compiler, live sync, cache security) (PR #36 · commit `54d8c23`)

**Migration:** `030_stand_rehearsal`, `031_stand_studio_timeline`

## [0.29.2] — 2026-12-05 — Type Pixel Studio test mocks for lint

- Type Pixel Studio test mocks for lint (main · commit `5da54a7`)

**Migration:** ไม่มี

## [0.29.1] — 2026-12-05 — Merge branch 'refactor/agent-skills' into HEAD

- Merge branch 'refactor/agent-skills' into HEAD (main · commit `77ad47f`)

**Migration:** ไม่มี

## [0.29.0] — 2026-12-05 — Merge branch 'feat/seat-print-export' into HEAD

- Merge branch 'feat/seat-print-export' into HEAD (main · commit `3060016`)

**Migration:** `029_export_viewer_origin`

## [0.28.1] — 2026-12-05 — feat(staff-seats): หน้าลงชื่อที่นั่งแยกแทน popup + แก้บั๊ก (PR #6)

- feat(staff-seats): หน้าลงชื่อที่นั่งแยกแทน popup + แก้บั๊ก (PR #6) (PR #6 · commit `f66d9ad`)

**Migration:** ไม่มี

## [0.28.0] — 2026-12-04 — Add stunt ownership and improve stadium preview

- Add stunt ownership and improve stadium preview (PR #35 · commit `38b2ef8`)

**Migration:** `028_stunt_owner_name`

## [0.27.0] — 2026-12-04 — feat(studio): Procreate-grade touch engine and UI consolidation

- feat(studio): Procreate-grade touch engine and UI consolidation (PR #34 · commit `73aa431`)

**Migration:** ไม่มี

## [0.26.1] — 2026-12-03 — fix(stadium): upright design for top_to_bottom / right_to_left

- fix(stadium): upright design for top_to_bottom / right_to_left (PR #33 · commit `d1300ad`)

**Migration:** ไม่มี

## [0.26.0] — 2026-12-03 — feat(stadium): JSON-driven 3D stadium preview

- feat(stadium): JSON-driven 3D stadium preview (PR #32 · commit `530c0e3`)

**Migration:** ไม่มี

## [0.25.1] — 2026-12-03 — refactor(ux): ปรับโครงสร้าง UX/UI แอดมิน + พรีวิว thumbnail กริดพิกเซล

- refactor(ux): ปรับโครงสร้าง UX/UI แอดมิน + พรีวิว thumbnail กริดพิกเซล (PR #31 · commit `98235d3`)

**Migration:** ไม่มี

## [0.25.0] — 2026-12-03 — feat(viewer): เพิ่มหน้าดูโพยรายที่นั่งในแต่ละงาน (admin/designer/staff)

- feat(viewer): เพิ่มหน้าดูโพยรายที่นั่งในแต่ละงาน (admin/designer/staff) (PR #30 · commit `fa3bfe1`)

**Migration:** ไม่มี

## [0.24.1] — 2026-12-03 — fix(sso): revive user ที่ soft-delete — กัน 500/Network Error

- fix(sso): revive user ที่ soft-delete — กัน 500/Network Error (PR #29 · commit `2e8624d`)

**Migration:** ไม่มี

## [0.24.0] — 2026-12-03 — feat: Stand Phase 1 + จัดการตำแหน่ง/ฝ่ายรายห้อง + Export Excel

- **ตำแหน่ง/ฝ่าย (global)**: `positions` + `position_assignments` (รายงาน) · 1 คนมีหลายตำแหน่งได้
  · seed **"ขึ้นนั่ง"** (derive จาก `seat_rosters`) + **"สำรอง"** (ตำแหน่งพิเศษ เพิ่ม/ถอดได้)
- **สลับสำรอง ↔ ขึ้นนั่ง**: `POST /events/{id}/positions/swap` — สลับแถวที่นั่ง + assignment
  ใน transaction เดียว (`FOR UPDATE`) · ฝ่ายอื่นของแต่ละคนคงเดิม · bump event version
- **หน้าจัดการนักเรียนรายห้อง** `/admin/students`: เลือกงาน → ระดับชั้น → ห้อง (จาก PIRIvoice)
  → รายชื่อ + เลขที่นั่ง + ติ๊กตำแหน่งรายคน (optimistic update)
- **หน้าจัดการตำแหน่ง/ฝ่าย** `/admin/positions`: CRUD global + สมาชิกรายงาน + ค้นหา/เพิ่มจาก PIRIvoice
- **Export Excel** `/admin/positions/export`: ฟอร์มเลือกคอลัมน์ (ยึด Classroom Management) →
  ชีต `สรุป` + 1 ชีตต่อห้อง · มีคอลัมน์ `ขึ้นนั่ง (เลขที่นั่ง)` · คอลัมน์ต่อตำแหน่งใส่ `✓`
  · ดาวน์โหลดตรงจาก backend (ไม่ผ่าน ARQ — worker เข้าไม่ถึง PIRIvoice)
- **PIRIvoice internal roster API** (repo `prsc_portal`): `GET /api/internal/roster/levels`,
  `GET /api/internal/roster/grade?level=` (shared-secret เดียวกับ SSO · คืน `has_account`)

**Migration:** `027_pixel_positions`

> ⚠️ deploy PIRIvoice ก่อน Pixel (Pixel เรียก internal roster endpoint ใหม่)

## [0.23.0] — 2026-12-02 — feat(cheering): ระบบแสตนเชียร์สมบูรณ์ — ตัดระบบคณะสี + RBAC role-based

- feat(cheering): ระบบแสตนเชียร์สมบูรณ์ — ตัดระบบคณะสี + RBAC role-based (PR #26-#27 · commit `ed75b08`)

**Migration:** `014_houses_tenant`, `015_stand_zones`, `016_sections`, `017_props`, `018_actions`, `019_cheering_timeline`, `020_cheering_live`, `021_security_hardening`, `022_remove_houses`

## [0.22.3] — 2026-12-02 — feat(rbac): designer ⊃ staff — จัดการรายชื่อ/ที่นั่ง + คุมคิว + export

- feat(rbac): designer ⊃ staff — จัดการรายชื่อ/ที่นั่ง + คุมคิว + export (main · commit `951dc19`)

**Migration:** ไม่มี

## [0.22.2] — 2026-12-01 — fix(stunt-wizard): พรีวิวด้าน B ว่างเปล่า — แยกคำตอบ quantize ด้วย request id

- fix(stunt-wizard): พรีวิวด้าน B ว่างเปล่า — แยกคำตอบ quantize ด้วย request id (main · commit `c04bfa4`)

**Migration:** ไม่มี

## [0.22.1] — 2026-12-01 — fix(ui): ปุ่มถอดที่นั่งเป็นเมนู 3 จุด แตะง่ายขึ้น

- fix(ui): ปุ่มถอดที่นั่งเป็นเมนู 3 จุด แตะง่ายขึ้น (PR #25 · commit `e71b272`)

**Migration:** ไม่มี

## [0.22.0] — 2026-11-30 — feat(rbac): สิทธิ์ตาม role ทุกงาน — ตัด event_members

- feat(rbac): สิทธิ์ตาม role ทุกงาน — ตัด event_members (PR #24 · commit `d0d7044`)

**Migration:** ไม่มี

## [0.21.3] — 2026-11-30 — fix(events): qualify created_at ใน list_events เมื่อ JOIN event_members

- fix(events): qualify created_at ใน list_events เมื่อ JOIN event_members (PR #23 · commit `1a04fca`)

**Migration:** ไม่มี

## [0.21.2] — 2026-11-30 — fix(ui): ช่องทางติดต่อเป็นอีเมลส่วนตัว + ฝังลิงก์ชื่อผู้พัฒนา

- fix(ui): ช่องทางติดต่อเป็นอีเมลส่วนตัว + ฝังลิงก์ชื่อผู้พัฒนา (PR #22 · commit `af7d3d4`)

**Migration:** ไม่มี

## [0.21.1] — 2026-11-30 — fix(ui): เครดิตท้ายหน้าแบบมินิมอล + แก้ header /e บนมือถือ

- fix(ui): เครดิตท้ายหน้าแบบมินิมอล + แก้ header /e บนมือถือ (PR #21 · commit `2f344f9`)

**Migration:** ไม่มี

## [0.21.0] — 2026-11-30 — feat(ui): เพิ่มเครดิตท้ายหน้าแดชบอร์ด + หน้าแรกนักเรียน

- feat(ui): เพิ่มเครดิตท้ายหน้าแดชบอร์ด + หน้าแรกนักเรียน (PR #20 · commit `bf217c1`)

**Migration:** ไม่มี

## [0.20.2] — 2026-11-30 — fix(ui): single-shell layouts + หน้าเพิ่มผู้ใช้ + แก้ modal/Studio

- fix(ui): single-shell layouts + หน้าเพิ่มผู้ใช้ + แก้ modal/Studio (PR #19 · commit `7c92964`)

**Migration:** ไม่มี

## [0.20.1] — 2026-11-29 — fix(staff-seats): ป้ายที่นั่งในลิสต์รายหลักแสดงเต็ม A1/B1/… ไม่ใช่แต่เลขหลัก

- fix(staff-seats): ป้ายที่นั่งในลิสต์รายหลักแสดงเต็ม A1/B1/… ไม่ใช่แต่เลขหลัก (main · commit `164412e`)

**Migration:** ไม่มี

## [0.20.0] — 2026-11-29 — feat(staff-seats): จัดที่นั่งรายหลัก — เลือกหลักแล้วไล่บน→ล่าง (E1, D1, …, A1)

- feat(staff-seats): จัดที่นั่งรายหลัก — เลือกหลักแล้วไล่บน→ล่าง (E1, D1, …, A1) (main · commit `0d0ff15`)

**Migration:** ไม่มี

## [0.19.4] — 2026-11-29 — revert(stand): คืนป้ายที่นั่ง — แถว=ตัวอักษร, หลัก/ที่นั่ง=ตัวเลข

- revert(stand): คืนป้ายที่นั่ง — แถว=ตัวอักษร, หลัก/ที่นั่ง=ตัวเลข (PR #18 · commit `8303b4a`)

**Migration:** ไม่มี

## [0.19.3] — 2026-11-29 — fix(stand): แถว=ตัวเลข, หลัก/ที่นั่ง=ตัวอักษร

- fix(stand): แถว=ตัวเลข, หลัก/ที่นั่ง=ตัวอักษร (PR #17 · commit `5a0e627`)

**Migration:** `012_numeric_rows_alpha_cols`

## [0.19.2] — 2026-11-29 — revert(stand): คืนป้ายที่นั่ง — แถว=ตัวอักษร, หลัก/ที่นั่ง=ตัวเลข

- revert(stand): คืนป้ายที่นั่ง — แถว=ตัวอักษร, หลัก/ที่นั่ง=ตัวเลข (PR #16 · commit `0501e06`)

**Migration:** `011_revert_label_axis`

## [0.19.1] — 2026-11-29 — fix(stand): สลับแกนป้ายที่นั่ง — แถว=ตัวเลข, หลัก/ที่นั่ง=ตัวอักษร

- fix(stand): สลับแกนป้ายที่นั่ง — แถว=ตัวเลข, หลัก/ที่นั่ง=ตัวอักษร (PR #15 · commit `dbf1ccd`)

**Migration:** `010_swap_label_axis`

## [0.19.0] — 2026-11-29 — feat(export): แผ่นโค้ดหลัก A4 4×4 + QR สแกนเข้าระบบ

- feat(export): แผ่นโค้ดหลัก A4 4×4 + QR สแกนเข้าระบบ (PR #14 · commit `5c3aed9`)

**Migration:** `009_stunt_main_flag`

## [0.18.0] — 2026-11-29 — feat(studio): ปรับขนาดพู่กันเป็น slider

- feat(studio): ปรับขนาดพู่กันเป็น slider (PR #13 · commit `d11f408`)

**Migration:** ไม่มี

## [0.17.0] — 2026-11-29 — feat(viewer): ปุ่ม "ออกจาก Pixel" + ล็อกการเลื่อนแบบ PIRIvoice MainLayout

- feat(viewer): ปุ่ม "ออกจาก Pixel" + ล็อกการเลื่อนแบบ PIRIvoice MainLayout (PR #12 · commit `c427372`)

**Migration:** ไม่มี

## [0.16.0] — 2026-11-29 — feat(viewer): หน้า /e แสดงทุกงาน + แถบล่าง fixed แบบ PIRIvoice MainLayout

- feat(viewer): หน้า /e แสดงทุกงาน + แถบล่าง fixed แบบ PIRIvoice MainLayout (PR #11 · commit `415a58b`)

**Migration:** ไม่มี

## [0.15.1] — 2026-11-29 — fix(ui): bottom nav จองพื้นที่ด้านล่าง + ทางลัดหน้าจัดนักเรียน

- fix(ui): bottom nav จองพื้นที่ด้านล่าง + ทางลัดหน้าจัดนักเรียน (PR #10 · commit `77b2318`)

**Migration:** ไม่มี

## [0.15.0] — 2026-11-29 — feat(ui): redesign UI/UX ทั้งระบบ — shell 3 ชั้น, มือถือก่อน, viewer

- feat(ui): redesign UI/UX ทั้งระบบ — shell 3 ชั้น, มือถือก่อน, viewer (PR #9 · commit `941c124`)

**Migration:** ไม่มี

## [0.14.3] — 2026-11-29 — fix(mobile): ลบแถบล่าง fixed + ล็อก overscroll (layout/browser bar ไม่ขยับ)

- fix(mobile): ลบแถบล่าง fixed + ล็อก overscroll (layout/browser bar ไม่ขยับ) (PR #8 · commit `53d91c4`)

**Migration:** ไม่มี

## [0.14.2] — 2026-11-29 — fix(viewer): กันจอขาวเมื่อโหลดที่นั่งไม่สำเร็จ (403/404)

- fix(viewer): กันจอขาวเมื่อโหลดที่นั่งไม่สำเร็จ (403/404) (PR #7 · commit `4459910`)

**Migration:** ไม่มี

## [0.14.1] — 2026-11-29 — fix(deploy): build arg WEB_ORIGIN + SSO secret ผ่าน env (multi-env)

- fix(deploy): build arg WEB_ORIGIN + SSO secret ผ่าน env (multi-env) (PR #5 · commit `fe686a8`)

**Migration:** ไม่มี

## [0.14.0] — 2026-11-29 — Pure PIRIvoice Module — Zero Local Login + No Standalone PWA + Staff Seat Manager

- Pure PIRIvoice Module — Zero Local Login + No Standalone PWA + Staff Seat Manager (PR #4 · commit `ca2c7b3`)

**Migration:** `008_pure_pirivoice`

## [0.13.1] — 2026-11-29 — feat(build): PIRIVOICE_ORIGIN เป็น build arg (VITE_PIRIVOICE_ORIGIN)

- feat(build): PIRIVOICE_ORIGIN เป็น build arg (VITE_PIRIVOICE_ORIGIN) (PR #3 · commit `3b61a01`)

**Migration:** ไม่มี

## [0.13.0] — 2026-11-29 — feat(sso): Seamless SSO + Anti-Dump + multi-env

- feat(sso): Seamless SSO + Anti-Dump + multi-env (PR #2 · commit `0b64723`)

**Migration:** `007_sso_rbac_antidump`

## [0.12.0] — 2026-11-28 — feat(viewer): ตามคิวสดแบบบังคับ — ผู้คุม advance แล้วทุกตำแหน่งตามทันที

- feat(viewer): ตามคิวสดแบบบังคับ — ผู้คุม advance แล้วทุกตำแหน่งตามทันที (main · commit `3bb3c07`)

**Migration:** ไม่มี

## [0.11.0] — 2026-11-28 — feat(viewer): focus mode แสดงรหัสสีบนทุกช่อง + ป้าย "ด้าน A/B" ใหญ่แทนสีเด่น

- feat(viewer): focus mode แสดงรหัสสีบนทุกช่อง + ป้าย "ด้าน A/B" ใหญ่แทนสีเด่น (main · commit `e32c42d`)

**Migration:** ไม่มี

## [0.10.0] — 2026-11-28 — feat: ระบบด้าน A/B + คิวแสดง + รหัสล็อกอินนักเรียน

- feat: ระบบด้าน A/B + คิวแสดง + รหัสล็อกอินนักเรียน (PR #1 · commit `b57fb9b`)

**Migration:** `006_single_side_queue`

## [0.9.3] — 2026-11-28 — fix(deploy): frontend healthcheck ใช้ 127.0.0.1 แทน localhost (alpine ::1 IPv6)

- fix(deploy): frontend healthcheck ใช้ 127.0.0.1 แทน localhost (alpine ::1 IPv6) (main · commit `723e42c`)

**Migration:** ไม่มี

## [0.9.2] — 2026-11-28 — Security & deploy hardening + JWT access/refresh + P3 features

### Fix — Wave 1 (บั๊ก + security) (2026-11-28)

- import roster: ปฏิเสธ `.xls` (BIFF/OLE ที่ openpyxl อ่านไม่ได้) → 400 ชัดเจนไม่ใช่ 500 · ตัด `.0` ของ `student_code` ที่ Excel เก็บเป็นตัวเลข
- `/health` คืน 503 เมื่อ DB ล่ม (เดิม 200 ปลอมทำให้ `curl -f` healthcheck เขียวทั้งที่ DB ตาย)
- auth: บังคับ `must_change_password` ฝั่ง server + token ของ user ที่ถูกลบใช้ต่อไม่ได้ (revalidate ต่อ DB ทุก request)
- export ZIP: เรนเดอร์ด้าน B (`stunts/*-b.png`) สำหรับแสตน 2 หน้า + ระบุ side ใน manifest
- `change_password` ลง audit log (action `CHANGE_PASSWORD`)
- rate limit login (per IP + username · Redis + in-memory fallback) — `LOGIN_RATE_LIMIT_MAX` / `LOGIN_RATE_LIMIT_WINDOW_SECONDS`
- ลบ dead auth code (`verify_api_key`, X-API-Key/`is_system` path ที่เป็นทางตัน)

**Migration:** ไม่มี migration ใหม่

### Fix — Wave 2 (security round 2) (2026-11-28)

- login ไม่ leak ว่า user มีจริงไหม (unify error message unknown-user ↔ wrong-password)
- password policy: รหัสผ่านใหม่ต้อง ≥8 ตัว + มีทั้งตัวอักษรและตัวเลข (change-password + create/update user)
- rate limit งาน bulk ต่อ user (upload reference image / import roster / สร้าง export) — `BULK_OP_RATE_LIMIT_MAX` / `BULK_OP_RATE_LIMIT_WINDOW_SECONDS`
- gateway body-size limit: ปฏิเสธ request ที่ body เกิน `MAX_REQUEST_BODY_MB` ด้วย 413 ก่อน buffer เข้า memory

**Migration:** ไม่มี migration ใหม่

### Chore — Wave 3 (deploy hardening) (2026-11-28)

- CI: workflow `ci-tests.yml` รัน backend pytest + frontend type-check/lint/unit/build + Playwright E2E (เดิม CI ทำแค่ version-manifest + `bash -n`)
- healthcheck: infra db (`pg_isready`) + redis (`redis-cli ping`) + frontend (nginx `wget`)
- `.env.example` ครบทุก Settings field ที่มีผล (JWT / cache TTL / media dimension / roster limits / seed file)
- docs: `production-hardening.md` — runbook สำหรับ HTTPS (แตะ shared traefik), Docker secrets, resource limits · เตรียม tls label (commented) ใน `docker-compose.app.yml`

**Migration:** ไม่มี migration ใหม่

### Fix — Wave 4 (JWT lifecycle: access + refresh) (2026-11-28)

- เปลี่ยนจาก access token เดียวอายุ 30 วันใน localStorage → **access token สั้น (15 นาที) ใน memory + refresh token (7 วัน) ใน httpOnly cookie** (`SameSite=Lax`)
- เพิ่ม `users.token_version` (migration 005) — bump ตอนเปลี่ยนรหัส ⇒ revoke ทุก session ทันที (access + refresh)
- endpoint ใหม่: `POST /auth/refresh` (ขอ access token ใหม่) · `POST /auth/logout` (ล้าง refresh cookie)
- `get_current_user` ตรวจ `type=access` + `ver` ตรง `token_version` (refresh token ใช้เป็น access ไม่ได้)
- frontend: token เก็บใน memory (`services/token.ts`) · axios `withCredentials` + 401 silent-refresh retry · router guard bootstrap · change-password หลัง revoke พา login ใหม่
- E2E: mock `POST /auth/refresh` (bootstrap)

**Migration:** `005_token_version` — เพิ่ม `users.token_version INT NOT NULL DEFAULT 0`

### Chore — Wave 5 (cleanup dead code) (2026-11-28)

- ลบ dead code: `core/cache.py` (`incr`/`delete`/`event_gen_key` ที่ไม่มีใครเรียก) · `core/queues.py` (`EXPORT_QUEUE` ไม่ถูกใช้ — enqueue/worker ใช้ job name `generate_export` ตรง ๆ) · `core/rbac.py::require_any_permission` · config `MAX_STAND_ROWS`/`MAX_STAND_COLS`/`MAX_SUB_SIZE` (ใช้จริงแค่ `MAX_TOTAL_CELLS`)
- รวม `UserOut` ที่ประกาศซ้ำ (`models/auth_schemas` + `models/user_schemas`) → ใช้ตัวเดียวจาก `user_schemas`
- `ExportCreate.scope` เป็น `Literal["event", "stand"]` (เดิม free-text) + tighten type ฝั่ง frontend (`services/exports.ts`, `types/domain.ts`)
- แก้ media orphan: `delete_stunt` ลบไฟล์ reference/thumb หลัง commit (เดิม `delete_stunt_files` ประกาศไว้แต่ไม่ถูกเรียก)
- setup.sh: ไม่สร้าง network `db-management` (เหลือจาก template classroom — pixelstand ใช้แค่ `pixelstand-internal` + `traefik-public`)
- ลบ dep `@vue/test-utils` (ไม่มี test ใช้) · แก้ stale comment/docstring ที่ระบุโปรเจกต์เป็น "PIRIvoice" (`core/migrations.py`, `vite.config.ts`)

**Migration:** ไม่มี migration ใหม่

### Feat — Wave 6 (docs port + P3 features) (2026-11-28)

#### Docs — ย้าย lessons + กฎจาก Pirivoice (กรองเอาเฉพาะของทั่วไป)

- `docs/skills.md` ใหม่: คลังบทเรียน **226 entries** จาก `prsc_portal/docs/skills.md` — ตัด domain เฉพาะ PIRIvoice 25 ตัว · แปลงตัวอย่าง domain ให้เป็นกลาง (rooms→lookup tables, issues→records) + ต่อท้ายด้วยบทเรียนเฉพาะ Pixel Stand (openpyxl `.xls` · Excel float `.0` · health 503 · JWT access+refresh+`token_version` · media orphan · login enumeration · docker no-DNS)
- `docs/rules/{backend,frontend,testing}.md` เสริมจาก Pirivoice: `FOR UPDATE` กัน race · `response_model` ทุก endpoint · error mapping ตาราง · audit ต้องใน transaction · "ว่าง ≠ พัง ≠ โหลดไม่เสร็จ" · deep DB verify · mock เฉพาะขอบ process · 400 vs 422 · กฎ "บันทึกบทเรียนลง skills.md"

#### P3 features

- **PWA install prompt**: `InstallPrompt.vue` (ชวนติดตั้ง + แจ้งเวอร์ชันใหม่ + iOS hint) ต่อกับ state machine ใน `pwa.ts` เดิม (เดิมมี logic ครบแต่ไม่มี component) — mount ที่ `App.vue`
- **จัดการผู้ใช้** (`MANAGE_USERS`): หน้า `/admin/users` + `services/users.ts` (สร้าง/แก้ role/ reset password/ลบ)
- **บันทึกการใช้งาน** (`VIEW_AUDIT_LOG`): หน้า `/admin/audit` + `services/audit.ts` (filter action/service/status/entity + ค้นหา + cursor pagination)
- **ดาวน์โหลด PNG ฉาก**: ปุ่มใน Pixel Studio — `lib/renderer.ts::exportGridPngDataUrl`
- **QR แชร์ลิงก์ผู้ชม**: `QrCode.vue` (lib `qrcode`) ใน EventOverview พร้อมคัดลอก/เปิดลิงก์

**Migration:** ไม่มี migration ใหม่

### Feat — Wave 7 (P5 deploy hardening) (2026-11-28)

- **Docker secrets**: ย้าย `POSTGRES_PASSWORD/API_KEY/SECRET_KEY/JWT_SECRET` ออกจาก env เป็น swarm secret — `core/config.py` เพิ่ม `_read_secret` + validator (`_secret_or_required`, `_inject_db_password`) · infra db ใช้ `POSTGRES_PASSWORD_FILE` · app backend/worker mount 4 secrets + `environment:` override ค่า sensitive เป็นว่าง · `setup.sh`/`pull_all.sh` สร้าง secret idempotent (`ensure_secret`)
- **Resource limits**: `deploy.resources.limits/reservations` ทั้ง 5 services (backend 1G · worker 2G · frontend 128M · db 1G · redis 256M)
- **Coverage**: test_runner รัน pytest `--cov=core --cov=services --cov=routers --cov=workers` (report ขึ้น CI log)
- test: `tests/test_config.py` — secret field ว่าง→error · URL password injection · URL ที่มี password ไม่ถูกแตะ

**Migration:** ไม่มี migration ใหม่

### Feat — Wave 8 (P6: quantize → Web Worker) (2026-11-28)

- ย้ายงาน CPU หนักตอนแปลงรูปเป็นพิกเซล (ปรับแสง + quantize ΔE2000 + despeckle) ออกจาก main thread
  ไป `src/workers/quantize.worker.ts` — UI ไม่กระตุกตอนแปลง (ImageConverter `compute()` ตอนนี้ `await runQuantize(...)`)
- worker รับ `Uint8ClampedArray` (transferable) → คืน `Grid` (Int32Array, transferable) · วาด canvas/`getImageData`
  ยังอยู่ main thread (ถูกมาก) เฉพาะ math หนักย้ายไป worker
- `skills.md`: บันทึกกับดัก `new URL(..., import.meta.url)` ใน Vue SFC (path สัมพัทธ์กับไฟล์ .vue ไม่ใช่ src/)

**ยังไม่ทำ (P6 ที่เหลือ — เหตุผล):** component test (ขัดปรัชญา pure-module testing — logic อยู่ใน `lib/` และ test แล้ว)
· list pagination (roster จำกัด `ROSTER_MAX_ROWS=5000` + frontend slice 200) · SSE multi-process (deploy เป็น single replica)

**Migration:** ไม่มี migration ใหม่

## [0.9.1] — 2026-11-28 — docs(hardening): HTTPS → Cloudflare edge TLS (ไม่แตะ shared traefik)

- docs(hardening): HTTPS → Cloudflare edge TLS (ไม่แตะ shared traefik) (main · commit `70e96a8`)

**Migration:** ไม่มี

## [0.9.0] — 2026-11-28 — feat(perf): wave 8 — P6 quantize off main thread (Web Worker)

- feat(perf): wave 8 — P6 quantize off main thread (Web Worker) (main · commit `5f6337d`)

**Migration:** ไม่มี

## [0.8.1] — 2026-11-28 — feat(deploy): wave 7 — P5 hardening (docker secrets + resource limits + coverage)

- feat(deploy): wave 7 — P5 hardening (docker secrets + resource limits + coverage) (main · commit `263b759`)

**Migration:** ไม่มี

## [0.8.0] — 2026-11-28 — feat(docs+p3): wave 6 — port Pirivoice lessons/rules + P3 admin features

- feat(docs+p3): wave 6 — port Pirivoice lessons/rules + P3 admin features (main · commit `9242ec4`)

**Migration:** ไม่มี

## [0.7.1] — 2026-11-28 — chore(cleanup): wave 5 — remove dead code + fix media orphan

- chore(cleanup): wave 5 — remove dead code + fix media orphan (main · commit `02b6005`)

**Migration:** ไม่มี

## [0.7.0] — 2026-11-28 — feat(auth): wave 4 — access+refresh token lifecycle

- feat(auth): wave 4 — access+refresh token lifecycle (main · commit `c73c46d`)

**Migration:** `005_token_version`

## [0.6.4] — 2026-11-28 — chore(deploy): wave 3 — deploy hardening

- chore(deploy): wave 3 — deploy hardening (main · commit `841c172`)

**Migration:** ไม่มี

## [0.6.3] — 2026-11-28 — fix(backend): wave 2 — security round 2

- fix(backend): wave 2 — security round 2 (main · commit `99ca173`)

**Migration:** ไม่มี

## [0.6.2] — 2026-11-28 — fix(backend): wave 1 — bugs + security hardening

- fix(backend): wave 1 — bugs + security hardening (main · commit `0dd8ce9`)

**Migration:** ไม่มี

## [0.6.1] — 2026-11-27 — Phase 5 Viewer PWA + Export + Media (+ deploy hotfixes)

### Phase 5 — Student Viewer PWA (2026-11-27)

- `/e/:slug` → 3 โหมด: seat picker (dropdown + ผังแสตน + ค้นหาเลขประจำตัว) → cue list (ทุกฉาก + เพลท 5×5) → focus/show mode
- Focus mode: กล่องสีใหญ่ + รหัสยักษ์ + ชื่อสี · next-cue preview · ปัด/ลูกศร · jump ฉาก · Screen Wake Lock · ตามคิวสด (SSE) ปิดได้
- Offline-first: cache meta/seat/selection ใน `localStorage` · เปิดออฟไลน์กลางสนามได้ · เช็คเวอร์ชันทุก 60 วิ + ตอนกลับมา online
- PWA manifest `start_url=/e` (กลับงานล่าสุด) · หน้า `/e` ไม่มี slug เปิดจาก home screen ได้
- Public API: `GET /public/events/{slug}/seat?student_code=` (ต้องเปิด `roster_lookup_enabled`) · meta เพิ่มสี `id`, ทิศทางแสตน, notes
- ความเป็นส่วนตัว: `seat?row&col` แสดงชื่อนักเรียนเฉพาะเมื่อเปิด `roster_lookup_enabled`

### Phase 5 — ARQ export worker (2026-11-27)

- `POST /events/{id}/exports` → คิว `pixelstand:queue:export` → worker สร้าง PDF/CSV/ZIP
- PDF: การ์ดโพยรายที่นั่ง 4 ใบ/A4 (Pillow + Raqm shaping ฟอนต์ไทย `Noto Sans Thai`)
- CSV: ทุกที่นั่ง × ฉาก (ด้าน A/B · รหัสสีทั้ง 25 ช่อง) · ZIP: ภาพกริดทุกฉาก + `seats.csv` + `manifest.json`
- `GET /events/{id}/exports` · `GET /exports/{id}/download` (FileResponse) · `POST /exports/{id}/retry`
- Compose: service `worker` + volume `pixelstand_export_data` · `arq==0.26.3`

### Phase 5 — Media signed URL (2026-11-27)

- `GET /api/v1/stunts/{id}/media-urls` → HMAC-signed URL (path + exp, TTL 15 นาที)
- `GET /api/v1/media/<path>?exp=&sig=` — `<img>` ใช้ได้โดยไม่แนบ Bearer · กัน path traversal
- Pixel Studio โหลดภาพอ้างอิงที่บันทึกไว้กลับมาเป็น overlay (`crossOrigin=anonymous` กัน canvas taint)

### Phase 5 — Admin staff tools (2026-11-27)

- แท็บ `event-exports` (สิทธิ์ `EXPORT`): import รายชื่อ CSV/XLSX · ตารางค้นหา/ลบ · สร้าง export + poll สถานะ + ดาวน์โหลด/ลองใหม่
- แท็บ `event-live` (สิทธิ์ `CONTROL_LIVE`): next/prev/goto · รายการฉาก published + LIVE badge
- `GET /events/{id}/live` สำหรับหน้า admin (บังคับ `CONTROL_LIVE`)

### Phase 5 — Docs + Playwright E2E (2026-11-27)

- Docs 4 เล่ม: user guide · staff operations · admin guide · developer playbook
- Playwright (`frontend/e2e/`) mock API: viewer (เลือกที่นั่ง/ค้นหา/โฟกัส/ออฟไลน์) + export center (poll จนเสร็จ) + live control
- Tests: backend 88 · frontend vitest 91 · Playwright 5

### Fix (2026-11-28)

- `SUPER_ADMIN_ID=` (เว้นว่าง) เคยทำให้ `Settings()` โยน `ValidationError` ตอน import
  → backend container crash-loop ตอน deploy แรก · เพิ่ม validator แปลงค่าว่างเป็น `0`
  และปรับ `.env.example` เป็น `SUPER_ADMIN_ID=0`
- Tests: regression สำหรับค่าว่าง/ค่าปกติ + CORS default

### API domain (2026-11-28)

- เปลี่ยน API host → `pixel-api.singto1597.xyz` (traefik Host rule + `VITE_API_BASE_URL`)
  — frontend ต้อง rebuild เพราะ URL ถูก bake ลง bundle
- CORS ยังอนุญาต origin ของ frontend `https://pixel.singto1597.xyz` (ไม่เปลี่ยน)

**Migration:** ไม่มี migration ใหม่

## [0.6.0] — 2026-11-27 — feat(frontend): staff export center, live control, saved reference overlay

- feat(frontend): staff export center, live control, saved reference overlay (main · commit `07dd476`)

**Migration:** ไม่มี

## [0.5.0] — 2026-11-27 — feat(frontend): Phase 5 student viewer PWA

- feat(frontend): Phase 5 student viewer PWA (main · commit `c44d3db`)

**Migration:** ไม่มี

## [0.4.0] — 2026-11-27 — feat(backend): Phase 5 media serving, seat lookup, ARQ export worker

- feat(backend): Phase 5 media serving, seat lookup, ARQ export worker (main · commit `e0b2857`)

**Migration:** ไม่มี

## [0.3.5] — 2026-11-27 — chore(deploy): API host -> pixel-api.singto1597.xyz

- chore(deploy): API host -> pixel-api.singto1597.xyz (main · commit `a18e400`)

**Migration:** ไม่มี

## [0.3.4] — 2026-11-27 — fix(config): treat blank SUPER_ADMIN_ID as 0

- fix(config): treat blank SUPER_ADMIN_ID as 0 (main · commit `e35ed93`)

**Migration:** ไม่มี

## [0.3.3] — 2026-11-27 — Docker build context hygiene

### Build (2026-11-28)

- เพิ่ม `.dockerignore` ทั้ง backend/frontend — กัน host `.venv`, `node_modules`, cache เข้า build context
  (สำคัญ: native esbuild/rollup ของ host เป็น glibc จะทับตัว musl ของ Alpine แล้ว build frontend พัง)

**Migration:** ไม่มี migration ใหม่

## [0.3.2] — 2026-11-27 — Deploy wiring: CORS + Redis + media volume

### Deploy wiring (2026-11-28)

- Backend: `CORS_ORIGINS` (config/env) แทน hardcode localhost — frontend ที่ `pixel.singto1597.xyz` เรียก API `api.pixel.singto1597.xyz` ได้
- Compose: backend `REDIS_URL` ชี้ `pixelstand_infra_redis:6379/1` ใน container + named volume `pixelstand_media_data` สำหรับ reference image
- Dockerfile: สร้าง `/data/media` เป็นของ `appuser` (named volume สืบทอด ownership)
- Tests: pytest preflight CORS (prod/dev ผ่าน, origin แปลกปลอมไม่ผ่าน)

**Migration:** ไม่มี migration ใหม่ — เตรียมความพร้อม deploy เท่านั้น

## [0.3.1] — 2026-11-27 — Phase 4 Frontend Admin + Engine

### Phase 4 — Frontend Admin + Engine (2026-11-27)

- Frontend: แดชบอร์ดงานจริง + Event Workspace (แท็บภาพรวม/แสตน/ชุดสี/ฉาก) + RBAC ตาม permission
- Stand Configurator: ตั้งค่าแถว/ที่นั่ง/ช่องย่อย/ทิศทาง/ป้าย + ผังคลิก-ลากมาร์กช่องบันได + ปรับขนาดพร้อมเตือน crop
- Palette Manager: CRUD ชุดสี/สี · auto-contrast ตัวอักษร · เรียงลำดับ · preset 12 สี · import/export JSON · ลบสีพร้อมสีทดแทน
- Stunt Manager: สร้าง/แก้/ทำสำเนา/ลบ/เรียง (drag + ปุ่ม) · กลุ่มตาม section · publish
- Image-to-Pixel: crop ล็อกอัตราส่วน · rotate/flip · brightness/contrast/saturation/sharpness · CIELAB ΔE2000 · dither (none/FS/Bayer) · despeckle · ส่งเข้า Studio เป็น 1 undo step
- Pixel Studio: canvas หลายชั้น + typed array · brush/eraser/bucket/eyedropper/shapes/text/select-move-copy-paste · nudge · undo/redo 60 ขั้น · pan/zoom · ภาพอ้างอิง · autosave draft · revisions · distance mode · ด้าน A/B
- Backend: `GET /api/v1/stunts/{id}/grid` (โหลด grid เต็มสำหรับ Studio) · แก้ `GET /stunts/{id}/stats` ที่เคย 500 (อ่าน grid_data จาก query ที่ไม่ได้ select)
- Tests: frontend vitest 78 (geometry/color CIEDE2000 อ้างอิง Sharma/grid/quantize/crop + สเกล 250×400 = 100,000 ช่อง) · backend pytest 68

**Migration:** ไม่มี migration ใหม่ — schema เดิมจาก Phase 3 (เพิ่มเฉพาะ endpoint `GET /stunts/{id}/grid` และแก้บั๊ก stats)

## [0.3.0] — 2026-11-27 — feat(frontend): Phase 4 admin tools + pixel studio engine

- feat(frontend): Phase 4 admin tools + pixel studio engine (main · commit `e0f830f`)

**Migration:** ไม่มี

## [0.2.1] — 2026-11-27 — Phase 3 Backend Core

- Backend: schema 9 ตาราง (events/stands/palettes/palette_colors/stunts/stunt_revisions/seat_rosters/export_jobs/audit_logs) + RBAC + domain APIs ครบตาม design §7
- Public: `/api/v1/public/*` meta/seat/version + Redis cache/ETag
- Live Sync: SSE + PG NOTIFY channel `pixelstand_live`
- Workflow: mirror pirivoice (pull_all/setup/rollback/release/CI/version-manifest/ops backup) + prefix `/api/v1`

**Migration:** `002_domain_indexes` · `003_audit_logs_indexes` · `004_live_sync_notify`

## [0.2.0] — 2026-11-27 — feat(backend): Phase 3 core + mirror pirivoice workflows

- feat(backend): Phase 3 core + mirror pirivoice workflows (main · commit `5d0cf04`)

**Migration:** `002_domain_indexes`, `003_audit_logs_indexes`, `004_live_sync_notify`

## [0.1.0] — 2026-11-27 — Phase 2 scaffold

- Backend: auth (login / me / change-password) + RBAC 3 roles + test harness
- Frontend: design system + login + admin shell (MainLayout) + route trees (`/admin/*` + `/e/:slug`)
- Infra: 4 docker-compose (infra / app / proxy / test) · `.env.example` · setup.sh

**Migration:** `001_init_auth` — DB schema เริ่มจาก `core/init_db.py` (users)

[Unreleased]: https://github.com/piriyalai-dev/piripixel/compare/v1.27.3...HEAD
[1.27.3]: https://github.com/piriyalai-dev/piripixel/compare/v1.27.2...v1.27.3
[1.27.2]: https://github.com/piriyalai-dev/piripixel/compare/v1.27.1...v1.27.2
[1.27.1]: https://github.com/piriyalai-dev/piripixel/compare/v1.27.0...v1.27.1
[1.27.0]: https://github.com/piriyalai-dev/piripixel/compare/v1.26.0...v1.27.0
[1.26.0]: https://github.com/piriyalai-dev/piripixel/compare/v1.25.0...v1.26.0
[1.25.0]: https://github.com/piriyalai-dev/piripixel/compare/v1.24.0...v1.25.0
[1.24.0]: https://github.com/piriyalai-dev/piripixel/compare/v1.23.2...v1.24.0
[1.23.2]: https://github.com/piriyalai-dev/piripixel/compare/v1.23.1...v1.23.2
[1.23.1]: https://github.com/piriyalai-dev/piripixel/compare/v1.23.0...v1.23.1
[1.23.0]: https://github.com/piriyalai-dev/piripixel/compare/v1.22.0...v1.23.0
[1.22.0]: https://github.com/piriyalai-dev/piripixel/compare/v1.21.3...v1.22.0
[1.21.3]: https://github.com/piriyalai-dev/piripixel/compare/v1.21.2...v1.21.3
[1.21.2]: https://github.com/piriyalai-dev/piripixel/compare/v1.21.1...v1.21.2
[1.21.1]: https://github.com/piriyalai-dev/piripixel/compare/v1.21.0...v1.21.1
[1.21.0]: https://github.com/piriyalai-dev/piripixel/compare/v1.20.1...v1.21.0
[1.20.1]: https://github.com/piriyalai-dev/piripixel/compare/v1.20.0...v1.20.1
[1.20.0]: https://github.com/piriyalai-dev/piripixel/compare/v1.19.0...v1.20.0
[1.19.0]: https://github.com/piriyalai-dev/piripixel/compare/v1.18.0...v1.19.0
[1.18.0]: https://github.com/piriyalai-dev/piripixel/compare/v1.17.0...v1.18.0
[1.17.0]: https://github.com/piriyalai-dev/piripixel/compare/v1.16.0...v1.17.0
[1.16.0]: https://github.com/piriyalai-dev/piripixel/compare/v1.15.1...v1.16.0
[1.15.1]: https://github.com/piriyalai-dev/piripixel/compare/v1.15.0...v1.15.1
[1.15.0]: https://github.com/piriyalai-dev/piripixel/compare/v1.14.1...v1.15.0
[1.14.1]: https://github.com/piriyalai-dev/piripixel/compare/v1.14.0...v1.14.1
[1.14.0]: https://github.com/piriyalai-dev/piripixel/compare/v1.13.1...v1.14.0
[1.13.1]: https://github.com/piriyalai-dev/piripixel/compare/v1.13.0...v1.13.1
[1.13.0]: https://github.com/piriyalai-dev/piripixel/compare/v1.12.0...v1.13.0
[1.12.0]: https://github.com/piriyalai-dev/piripixel/compare/v1.11.0...v1.12.0
[1.11.0]: https://github.com/piriyalai-dev/piripixel/compare/v1.10.0...v1.11.0
[1.10.0]: https://github.com/piriyalai-dev/piripixel/compare/v1.9.0...v1.10.0
[1.9.0]: https://github.com/piriyalai-dev/piripixel/compare/v1.8.0...v1.9.0
[1.8.0]: https://github.com/piriyalai-dev/piripixel/compare/v1.7.1...v1.8.0
[1.7.1]: https://github.com/piriyalai-dev/piripixel/compare/v1.7.0...v1.7.1
[1.7.0]: https://github.com/piriyalai-dev/piripixel/compare/v1.6.2...v1.7.0
[1.6.2]: https://github.com/piriyalai-dev/piripixel/compare/v1.6.1...v1.6.2
[1.6.1]: https://github.com/piriyalai-dev/piripixel/compare/v1.6.0...v1.6.1
[1.6.0]: https://github.com/piriyalai-dev/piripixel/compare/v1.5.1...v1.6.0
[1.5.1]: https://github.com/piriyalai-dev/piripixel/compare/v1.5.0...v1.5.1
[1.5.0]: https://github.com/piriyalai-dev/piripixel/compare/v1.4.1...v1.5.0
[1.4.1]: https://github.com/piriyalai-dev/piripixel/compare/v1.4.0...v1.4.1
[1.4.0]: https://github.com/piriyalai-dev/piripixel/compare/v1.3.0...v1.4.0
[1.3.0]: https://github.com/piriyalai-dev/piripixel/compare/v1.2.0...v1.3.0
[1.2.0]: https://github.com/piriyalai-dev/piripixel/compare/v1.1.0...v1.2.0
[1.1.0]: https://github.com/piriyalai-dev/piripixel/compare/v1.0.0...v1.1.0
[1.0.0]: https://github.com/piriyalai-dev/piripixel/compare/v0.36.0...v1.0.0
[0.36.0]: https://github.com/piriyalai-dev/piripixel/compare/v0.35.1...v0.36.0
[0.35.1]: https://github.com/piriyalai-dev/piripixel/compare/v0.35.0...v0.35.1
[0.35.0]: https://github.com/piriyalai-dev/piripixel/compare/v0.34.0...v0.35.0
[0.34.0]: https://github.com/piriyalai-dev/piripixel/compare/v0.33.0...v0.34.0
[0.33.0]: https://github.com/piriyalai-dev/piripixel/compare/v0.32.0...v0.33.0
[0.32.0]: https://github.com/piriyalai-dev/piripixel/compare/v0.31.0...v0.32.0
[0.31.0]: https://github.com/piriyalai-dev/piripixel/compare/v0.30.0...v0.31.0
[0.30.0]: https://github.com/piriyalai-dev/piripixel/compare/v0.29.2...v0.30.0
[0.29.2]: https://github.com/piriyalai-dev/piripixel/compare/v0.29.1...v0.29.2
[0.29.1]: https://github.com/piriyalai-dev/piripixel/compare/v0.29.0...v0.29.1
[0.29.0]: https://github.com/piriyalai-dev/piripixel/compare/v0.28.1...v0.29.0
[0.28.1]: https://github.com/piriyalai-dev/piripixel/compare/v0.28.0...v0.28.1
[0.28.0]: https://github.com/piriyalai-dev/piripixel/compare/v0.27.0...v0.28.0
[0.27.0]: https://github.com/piriyalai-dev/piripixel/compare/v0.26.1...v0.27.0
[0.26.1]: https://github.com/piriyalai-dev/piripixel/compare/v0.26.0...v0.26.1
[0.26.0]: https://github.com/piriyalai-dev/piripixel/compare/v0.25.1...v0.26.0
[0.25.1]: https://github.com/piriyalai-dev/piripixel/compare/v0.25.0...v0.25.1
[0.25.0]: https://github.com/piriyalai-dev/piripixel/compare/v0.24.1...v0.25.0
[0.24.1]: https://github.com/piriyalai-dev/piripixel/compare/v0.24.0...v0.24.1
[0.24.0]: https://github.com/piriyalai-dev/piripixel/compare/v0.23.0...v0.24.0
[0.23.0]: https://github.com/piriyalai-dev/piripixel/compare/v0.22.3...v0.23.0
[0.22.3]: https://github.com/piriyalai-dev/piripixel/compare/v0.22.2...v0.22.3
[0.22.2]: https://github.com/piriyalai-dev/piripixel/compare/v0.22.1...v0.22.2
[0.22.1]: https://github.com/piriyalai-dev/piripixel/compare/v0.22.0...v0.22.1
[0.22.0]: https://github.com/piriyalai-dev/piripixel/compare/v0.21.3...v0.22.0
[0.21.3]: https://github.com/piriyalai-dev/piripixel/compare/v0.21.2...v0.21.3
[0.21.2]: https://github.com/piriyalai-dev/piripixel/compare/v0.21.1...v0.21.2
[0.21.1]: https://github.com/piriyalai-dev/piripixel/compare/v0.21.0...v0.21.1
[0.21.0]: https://github.com/piriyalai-dev/piripixel/compare/v0.20.2...v0.21.0
[0.20.2]: https://github.com/piriyalai-dev/piripixel/compare/v0.20.1...v0.20.2
[0.20.1]: https://github.com/piriyalai-dev/piripixel/compare/v0.20.0...v0.20.1
[0.20.0]: https://github.com/piriyalai-dev/piripixel/compare/v0.19.4...v0.20.0
[0.19.4]: https://github.com/piriyalai-dev/piripixel/compare/v0.19.3...v0.19.4
[0.19.3]: https://github.com/piriyalai-dev/piripixel/compare/v0.19.2...v0.19.3
[0.19.2]: https://github.com/piriyalai-dev/piripixel/compare/v0.19.1...v0.19.2
[0.19.1]: https://github.com/piriyalai-dev/piripixel/compare/v0.19.0...v0.19.1
[0.19.0]: https://github.com/piriyalai-dev/piripixel/compare/v0.18.0...v0.19.0
[0.18.0]: https://github.com/piriyalai-dev/piripixel/compare/v0.17.0...v0.18.0
[0.17.0]: https://github.com/piriyalai-dev/piripixel/compare/v0.16.0...v0.17.0
[0.16.0]: https://github.com/piriyalai-dev/piripixel/compare/v0.15.1...v0.16.0
[0.15.1]: https://github.com/piriyalai-dev/piripixel/compare/v0.15.0...v0.15.1
[0.15.0]: https://github.com/piriyalai-dev/piripixel/compare/v0.14.3...v0.15.0
[0.14.3]: https://github.com/piriyalai-dev/piripixel/compare/v0.14.2...v0.14.3
[0.14.2]: https://github.com/piriyalai-dev/piripixel/compare/v0.14.1...v0.14.2
[0.14.1]: https://github.com/piriyalai-dev/piripixel/compare/v0.14.0...v0.14.1
[0.14.0]: https://github.com/piriyalai-dev/piripixel/compare/v0.13.1...v0.14.0
[0.13.1]: https://github.com/piriyalai-dev/piripixel/compare/v0.13.0...v0.13.1
[0.13.0]: https://github.com/piriyalai-dev/piripixel/compare/v0.12.0...v0.13.0
[0.12.0]: https://github.com/piriyalai-dev/piripixel/compare/v0.11.0...v0.12.0
[0.11.0]: https://github.com/piriyalai-dev/piripixel/compare/v0.10.0...v0.11.0
[0.10.0]: https://github.com/piriyalai-dev/piripixel/compare/v0.9.3...v0.10.0
[0.9.3]: https://github.com/piriyalai-dev/piripixel/compare/v0.9.2...v0.9.3
[0.9.2]: https://github.com/piriyalai-dev/piripixel/compare/v0.9.1...v0.9.2
[0.9.1]: https://github.com/piriyalai-dev/piripixel/compare/v0.9.0...v0.9.1
[0.9.0]: https://github.com/piriyalai-dev/piripixel/compare/v0.8.1...v0.9.0
[0.8.1]: https://github.com/piriyalai-dev/piripixel/compare/v0.8.0...v0.8.1
[0.8.0]: https://github.com/piriyalai-dev/piripixel/compare/v0.7.1...v0.8.0
[0.7.1]: https://github.com/piriyalai-dev/piripixel/compare/v0.7.0...v0.7.1
[0.7.0]: https://github.com/piriyalai-dev/piripixel/compare/v0.6.4...v0.7.0
[0.6.4]: https://github.com/piriyalai-dev/piripixel/compare/v0.6.3...v0.6.4
[0.6.3]: https://github.com/piriyalai-dev/piripixel/compare/v0.6.2...v0.6.3
[0.6.2]: https://github.com/piriyalai-dev/piripixel/compare/v0.6.1...v0.6.2
[0.6.1]: https://github.com/piriyalai-dev/piripixel/compare/v0.6.0...v0.6.1
[0.6.0]: https://github.com/piriyalai-dev/piripixel/compare/v0.5.0...v0.6.0
[0.5.0]: https://github.com/piriyalai-dev/piripixel/compare/v0.4.0...v0.5.0
[0.4.0]: https://github.com/piriyalai-dev/piripixel/compare/v0.3.5...v0.4.0
[0.3.5]: https://github.com/piriyalai-dev/piripixel/compare/v0.3.4...v0.3.5
[0.3.4]: https://github.com/piriyalai-dev/piripixel/compare/v0.3.3...v0.3.4
[0.3.3]: https://github.com/piriyalai-dev/piripixel/compare/v0.3.2...v0.3.3
[0.3.2]: https://github.com/piriyalai-dev/piripixel/compare/v0.3.1...v0.3.2
[0.3.1]: https://github.com/piriyalai-dev/piripixel/compare/v0.3.0...v0.3.1
[0.3.0]: https://github.com/piriyalai-dev/piripixel/compare/v0.2.1...v0.3.0
[0.2.1]: https://github.com/piriyalai-dev/piripixel/compare/v0.2.0...v0.2.1
[0.2.0]: https://github.com/piriyalai-dev/piripixel/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/piriyalai-dev/piripixel/compare/84bf061...v0.1.0
