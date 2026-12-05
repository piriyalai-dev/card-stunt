# DECISIONS — Architecture Decision Records (ADR)

> ทุก ADR มีผลกับ v1 · การเปลี่ยนใจให้เพิ่ม ADR ใหม่ที่ supersede ฉบับเดิม (ห้ามแก้เนื้อหาเดิม)

---

## ADR-001 — ระบบเดียว แยกแค่ตาราง/service/หน้า UI (supersedes แนวทางแยกแอป)

**Context.** โหมด cheering เดิมฝังอยู่ใน `events.project_mode` และใช้ UI/ตารางของ Pixel Stand
ร่วมกัน ทำให้หน้าจอไม่เหมือนระบบแสตนและแก้ฝั่งหนึ่งกระทบอีกฝั่ง แต่การแยก process/DB/stack ใหม่
เพิ่มต้นทุน deploy และทำให้ auth/session ซ้ำซ้อนโดยไม่จำเป็น

**Decision.** ระบบแสตนเชียร์อยู่ใน **ระบบเดิมทั้งหมด**:
- FastAPI app เดียว, connection pool เดียว, JWT/refresh cookie เดียว, `/api/v1` เดียว, compose/stack เดียว
- แยก **ตารางข้อมูล** (schema `stand`), **โมดูล backend** (`routers/stand`, `services/stand`, `models/stand`, `core/stand`)
- แยก **หน้าเว็บ/ธีม/คอมโพเนนต์** ของ stand (`frontend/src/{views,components,layouts,styles,services}/stand/**`)
- ใช้ร่วมได้เฉพาะ infrastructure: auth dependency, `public.users` (เฉพาะ identity), AuditLogger, media signed URL, ARQ worker, Redis

**Consequences.** Deploy เดียว, rollback เดียว, session เดียว · ต้องมี boundary rules + test กันการหลุดไปใช้ตาราง/UI ของ Pixel (SEP-1..8)

---

## ADR-002 — ข้อมูล stand อยู่ใน Postgres schema `stand`

**Context.** ต้องแยกตารางให้ชัด แต่ยังใช้ DB เดียว/connection pool เดียว

**Decision.** สร้าง `CREATE SCHEMA stand` และวางทุกตารางโดเมนของแสตนใน schema นี้
- FK ภายใน schema `stand` เท่านั้น
- อ้าง `public.users(id)` ได้เฉพาะคอลัมน์ identity เช่น `created_by`, `members.user_id` (ไม่ join ตารางโดเมนอื่นของ Pixel)
- ห้าม FK ไป `public.events`, `public.stands`, `public.sections`, `public.frames`, ฯลฯ
- migration ใหม่ใช้ runner เดิม เริ่มที่ `023_stand_*.py` (022 ถูกใช้โดย Pixel แล้ว)
- queries ใช้ชื่อ qualified `stand.<table>` เสมอ

**Consequences.** ลบ/ย้ายระบบทีหลังทำได้ด้วย `DROP SCHEMA stand CASCADE` · ต้องแก้ `init_db.py`/runner ให้สร้าง schema ก่อนตาราง · backup/restore ยังเป็น DB เดียว

---

## ADR-003 — หลายแสตนย่อยต่อโปรเจกต์ (`projects → layouts 1..N`)

**Context.** คณะสีหนึ่งอาจมีสแตนย่อยมากกว่าหนึ่ง (ฝั่งซ้าย/ขวา/เวทีหน้า) แต่ข้อมูล legacy เป็นผังเดียว 15×10

**Decision.**
- `stand.projects` 1 → N `stand.layouts` (แต่ละ layout มี rows/cols/ทิศทาง/ป้าย/blocked seats ของตัวเอง)
- `stand.songs.layout_id NOT NULL` ยกเว้น `kind='choreography'` (project-wide) ที่ `layout_id` เป็น NULL ได้
- เพลงเดียวกันที่แสดงหลายผัง = หลาย `songs` ที่มี `song_group_id` เดียวกัน (ไม่ shared-edit ข้ามผังใน v1)
- `songs.slot_mode`, `patterns.rows/cols` ต้องตรงกับ layout เป้าหมาย; ผังต่างขนาดต้อง "adapt/resize" อย่างชัดเจน ไม่ scale เงียบ
- `live_state` PK `(project_id, layout_id)` — คนคุมสั่งแต่ละผังแยกกัน
- Exports/analytics แยกกลุ่มตาม layout และ group by `song_group_id` ได้

**Consequences.** รองรับหลายสแตนโดยไม่ทำ schema ซับซ้อน · การทำเพลงข้ามผังต้องสร้าง section ซ้ำ (ใช้ pattern library ช่วย)

---

## ADR-004 — แยก "คน" ออกจาก "ที่นั่ง" + ประวัติการสลับ

**Context.** เด็กอาจย้าย/สลับที่นั่งใกล้แข่ง และคำสั่งท่าต้องอยู่กับ "พิกัดที่นั่ง" ไม่ใช่ตัวคน

**Decision.**
- `stand.roster_members` = ตัวคน (ชื่อเล่น/ชื่อจริง/ชั้น/เลขที่/student_code/user_id) — PDPA whitelist 9 คีย์
- `stand.seat_assignments` = append-only: `valid_from`, `valid_to` (NULL = ปัจจุบัน), `swap_batch_id`, `reason`, `assigned_by`
- `stand.swap_batches` = ธุรกรรมสลับหนึ่งครั้ง (preview → commit)
- Partial unique index: 1 ที่นั่ง active ต่อ `(layout_id, row_index, col_index)` และ 1 ที่นั่ง active ต่อ `(layout_id, roster_member_id)`
- `action_clips.target_type='individual'` เก็บ **พิกัดที่นั่ง** (`{row,col}`) ไม่ใช่ member_id
- Viewer/badge/packing list ใช้ assignment ที่ active ณ เวลาที่เรียก

**Consequences.** สลับคนได้โดยคำสั่งท่าไม่เปลี่ยน · ประวัติตรวจย้อนหลังได้ · ต้องมี index/partial unique กันชนกัน

---

## ADR-005 — Pattern Library แบบ live reference + detach

**Context.** ผังสีซ้ำกันหลายเฟรม (เช่น ตัวอักษร PR ×5) แก้จุดเดียวควรอัปเดตทุกเฟรม แต่บางครั้งต้องดัดแปลงเฉพาะจุด

**Decision.**
- `stand.patterns` เก็บผัง (single: `grid_data`; dual: `grid_l`/`grid_r`) + `content_hash`
- `stand.frames.pattern_id` NOT NULL = เฟรมอ้าง pattern (grid ของเฟรมเป็น NULL); NULL = เฟรมถือ grid เอง หรือเป็นเฟรมทำท่าไม่มีสี
- แก้ pattern → ทุกเฟรมที่อ้างเห็นผลทันที; จำนวนใช้ซ้ำ `×N` = `COUNT(frames WHERE pattern_id = p.id AND deleted_at IS NULL)`
- **Detach**: copy ผังที่ resolve แล้วลง `frames.grid_*` แล้วตั้ง `pattern_id = NULL`
- **Duplicate detection**: เทียบ `content_hash` ของ pattern และ hash ของผังที่ resolve แล้ว (ใช้ป้าย "ซ่อนเฟรมซ้ำ")
- Pattern ใช้ได้กับ layout ที่ rows/cols ตรงกัน (validate ตอน attach) · ห้ามลบ pattern ที่มีเฟรมอ้าง (guard)

**Consequences.** ลดข้อมูลซ้ำ · แก้ครั้งเดียวอัปเดตทุกที่ · ต้องมี guard และ hash ที่ deterministic (canonical JSON)

---

## ADR-006 — Import legacy: ไฟล์อัปโหลดเป็นหลัก + published CSV (ไม่มี OAuth)

**Context.** ข้อมูลจริง 16 เพลง/151 เฟรม อยู่ใน CSV/JSON ของ `stand-green` และอาจอยู่ใน Google Sheets
แต่ Docker บนเครื่องนี้ **ไม่มี DNS/อินเทอร์เน็ต** (memory `docker-env-gotcha`) ⇒ backend ดึง URL ภายนอกไม่ได้เสมอ

**Decision.**
- v1 รับ:
  1. **อัปโหลดชุดไฟล์** `.zip` หรือเลือกไฟล์ CSV/JSON (songs/frames/grids/lyrics/students/extras)
  2. **published Google Sheets CSV URL** — เบราว์เซอร์เป็นผู้ดึง CSV แล้ว POST เนื้อหาให้ server (ไม่ให้ server fetch)
- ไม่ใช้ OAuth/Service Account/API key ของ Google ใน v1
- ทุก import เป็น **two-phase**: `dry-run` (รายงานรายแถว) → `commit` (transaction ต่อ song, provenance `import_batch_id` + `external_key`)
- Re-import idempotent: unique `(project_id, external_key)` + `import_batch_id`
- ข้อมูลดินของ import เก็บใน `stand.import_rows` เพื่อ audit เท่านั้น ไม่เสิร์ฟให้นักเรียน

**Consequences.** ใช้ได้ในเครื่องที่ไม่มี DNS · ผู้ใช้ต้องมีสิทธิ์อ่าน sheet แบบ published · ถ้าต้องการดึงตรงจาก Google ให้เพิ่ม ADR ใหม่

---

## ADR-007 — Lifecycle 4 โหมด + สิทธิ์แก้ไขแยกจากสถานะ

**Context.** ต้องคุมการเห็นของนักเรียนและกันโค้ดหลุด โดยไม่ทำให้คนคุมซ้อมใช้งานไม่ได้

**Decision.**
- `stand.projects.lifecycle`: `preparation` | `rehearsal` | `lockdown` | `showcase`
- Lifecycle คุม **การเข้าถึงฝั่งนักเรียน** เป็นหลัก:
  | โหมด | Student access |
  |---|---|
  | preparation | ปิดทั้งหมด (403) |
  | rehearsal | เห็นเฉพาะ song `status='published'` และเฉพาะที่นั่งตัวเอง |
  | lockdown | ปิดทั้งหมด (403) |
  | showcase | เปิด showcase/gallery/cinema + song ที่ published + badge |
- สิทธิ์แก้ไขคุมด้วย role/membership (head/designer) ไม่ผูกกับ lifecycle
- ใน `showcase` ค่าเริ่มต้นเป็น read-only สำหรับ designer; head เปิด patch mode ได้ (audit)
- `projects.viewer_access_start/end` เป็น guard เสริม (ถ้าตั้ง ต้องอยู่ในช่วงเวลา)
- Section status: `draft` (designer เท่านั้น) / `staff` (staff+designer) / `published` (นักเรียนเห็นได้ใน rehearsal/showcase)

**Consequences.** คนคุมยังสั่ง live ได้ทุกโหมด · นักเรียนถูกตัดจากข้อมูลตั้งแต่ API ไม่ใช่แค่ซ่อน UI · ต้องมี matrix test ทุกคู่ lifecycle × role

---

## ADR-008 — Reuse vs Rewrite (ขอบเขตที่ใช้ร่วมได้)

**Context.** ต้องแยกให้ขาด แต่ยังอยู่ในระบบเดียวและมี helper ที่เป็น pure logic

**Decision.**
| ใช้ร่วมได้ (infrastructure/pure) | ห้ามใช้/ห้าม import |
|---|---|
| `core/dependencies.py` (auth), `core/logger.py` (audit), `core/media.py` (signed URL), `core/ratelimit.py` | ตาราง `events`, `stands`, `sections`, `frames`, `props`, `actions`, `cheering_live`, `seat_rosters`, `export_jobs`, `import_*` |
| `public.users` เฉพาะ identity/role ระบบ | service/router ของ Pixel DOMAIN (`services/timeline_service.py`, `services/viewer_service.py`, ...) |
| Redis, ARQ worker (เพิ่ม job ใหม่) | frontend `views/admin/**`, `components/ui/**`, `layouts/DashboardLayout|EventWorkspaceLayout` |
| pure helper แบบ copy เป็นไฟล์ใหม่ + test ใหม่: timing, metronome, waveform, perspective, grid hash | Tailwind brand tokens/ธีม light ของ Pixel, `router/index.ts` (เพิ่ม route ได้ แต่ไม่ reuse หน้า) |
| `components/stand/**` (ใหม่ทั้งหมด) | CSS/ฟอนต์/สีของ Pixel ในหน้า stand |

**Consequences.** โมดูล stand อ่านง่ายและลบได้ทั้งก้อน · pure helper ต้องถูก copy พร้อม test ไม่ import ข้ามโมดูล

---

## ADR-009 — API namespace `/api/v1/stand` + RBAC ของ stand

**Context.** ต้องอยู่ API เดียวกัน แต่ไม่ปน resource กับ event ของ Pixel

**Decision.**
- register `stand_router` ใน `main.py` ด้วย prefix `/api/v1/stand`
- ใช้ auth dependency เดิม (`get_current_user`) — ไม่มี login ใหม่
- permission catalogue ของ stand อยู่ใน `backend/config/stand_roles.json` + `core/stand/rbac.py`
- Membership ระดับ project: `head` / `designer` / `staff` / `student`
- Permission: `STAND_VIEW`, `STAND_DESIGN`, `STAND_ROSTER`, `STAND_LIVE`, `STAND_EXPORT`, `STAND_ADMIN`
- Pixel role `admin` (system admin) bypass membership (ตามพฤติกรรมเดิม)
- Student viewer ไม่ใช้ permission — ตรวจจาก roster membership + lifecycle

**Consequences.** ไม่แตะ `config/roles.json`/`core/rbac.py` ของ Pixel · endpoint Pixel ตอบ 404 กับ path stand (และกลับกัน)

---

## ADR-010 — Live/SSE + version/ETag

**Context.** คนคุมต้องสั่งทุกเครื่องให้ตรงกัน และ viewer ต้อง cache ได้เมื่อออฟไลน์

**Decision.**
- `stand.live_state` เก็บ `(project_id, layout_id) → song_id, frame_index, is_active, updated_by, updated_at`
- เปลี่ยนสถานะ → publish Redis channel `stand:live:{project_id}:{layout_id}` → SSE `/api/v1/stand/viewer/projects/{slug}/live`
- `stand.projects.version` bump ทุก mutation ของ subtree; viewer cues ตอบ `ETag` และรองรับ `If-None-Match` (304)
- Client เก็บ cache key `stand:cache:v1:{slug}` (localStorage) + แสดงแบนเนอร์ stale/offline; **ห้าม cache `/api` ใน service worker**

**Consequences.** ทุกเครื่องเห็นสถานะเดียวกันภายใน ~1 วินาที · viewer เปิดได้แม้เน็ตหลุด · ต้องระวัง reconnect/backoff

---

## ADR-011 — Export ใช้ worker เดิม แต่ job/ตาราง/โฟลเดอร์ของ stand

**Context.** มี ARQ worker อยู่แล้ว (Pixel exports) และ Gotenberg/Pillow/Raqm ถูกใช้อยู่

**Decision.**
- เพิ่ม job `generate_stand_export` ใน worker (โมดูล `workers/stand_export.py`)
- ตาราง `stand.export_jobs` แยกจาก `public.export_jobs`
- ไฟล์เก็บใต้ `{EXPORT_DATA_DIR}/stand/{project_id}/{job_id}/...`
- ดาวน์โหลดผ่าน signed URL ของ `core/media.py` (TTL 15 นาที) · retention 7 วัน (purge job)
- PDF ใช้ Pillow + Raqm (ฟอนต์ไทย) หรือ Gotenberg สำหรับ HTML→PDF; เลือกตามชนิด (รายละเอียด `EXPORTS.md`)

**Consequences.** ไม่ต้องเพิ่ม service ใหม่ · export หนักไม่บล็อก request · ต้องมี purge และ limit ขนาด

---

## ADR-012 — ฟอนต์และธีมของ stand

**Context.** ต้องได้หน้าตาเหมือน `stand-green` (Prompt + JetBrains Mono, zinc dark) แต่ห้ามใช้ธีม light ของ Pixel

**Decision.**
- self-host ฟอนต์ `Prompt` (400/500/600) และ `JetBrains Mono` (400/500) ใต้ `frontend/public/fonts/stand/` (woff2)
- ฝั่ง PDF worker ใช้สำเนา `.ttf` ของ Prompt ใต้ `backend/assets/stand-fonts/` (Pillow ต้องการ TTF)
- token ทั้งหมดอยู่ใน `frontend/src/styles/stand.css` ภายใต้ selector `.stand-root` (ไม่ตั้ง global)
- ไม่ import tailwind config ของ Pixel ในหน้า stand — ใช้ CSS variables + utility เฉพาะ stand
- ฟอนต์ fallback: `system-ui, sans-serif` / `ui-monospace, monospace`

**Consequences.** หน้า stand มี visual identity ของตัวเอง · ต้องโหลดฟอนต์จาก origin ตัวเอง (ออฟไลน์ได้) · ห้ามใช้ `bg-brand`/`ink-*` ของ Pixel ใน stand

---

## ADR-013 — ธีม stand ใช้ชุดเดียวกับ Pixel (supersedes ADR-012 ส่วนธีม)

**Date.** 2026-12-02 · **Status.** Accepted (เจ้าของสั่ง)

**Context.** เจ้าของต้องการให้สองระบบ "มีธีมเดียวกัน แค่แยกกันเข้าคนละระบบ"
ไม่ต้องมี visual identity คนละชุด (Dark Stage) — ใช้หน้าตาขาวของ Pixel ทั้งคู่

**Decision.**
- `styles/stand.css` ใช้ค่า token ชุดเดียวกับ `tailwind.config.js`:
  `canvas #F7F7F8`, `surface #FFF`, `line #E7E7EA`, `ink-1/2/3`, `brand #B91C1C`
- ฟอนต์ UI ใช้ `Noto Sans Thai` ของระบบ · `JetBrains Mono` เก็บไว้เฉพาะตัวเลข/รหัส (mono)
- ยังคง **แยก component/layout** ของ stand (SEP-5) — ไม่ import `views/admin/**`,
  `components/ui/**`, `DashboardLayout`, `EventWorkspaceLayout`
- App launcher (`/launcher`) และทางเข้า (`/`) ก็ใช้ธีมขาว

**Consequences.** UI-SPEC §2 (Dark Stage tokens) เป็น reference เดิม ไม่ใช้กับ implementation
· หน้า stand ดูกลมกลืนกับ Pixel แต่ยังแยก route/API/schema/entry โดยสมบูรณ์

---

## ADR-014 — ถอด cheering เดิมออกจาก Pixel (เก็บตาราง/ข้อมูลไว้)

**Date.** 2026-12-02 · **Status.** Accepted (เจ้าของสั่ง)

**Context.** หลังแยก Stand ใหม่แล้ว Pixel ยังมี creation option (`project_mode='cheering_stand'`),
route/หน้า/endpoint/viewer ของ cheering เดิมค้างอยู่ ทำให้ผู้ใช้สับสนว่าเป็นระบบเดียวกัน

**Decision.**
- Pixel สร้าง/อ่าน/แก้ event เฉพาะ `project_mode='card_stunt'` (filter ที่ service)
- ลบ route/หน้า/nav/service/endpoint/test ของ cheering ออกจาก Pixel
  (`event-sections/props/actions/analytics/conductor`, `section-studio`,
  viewer `my-cues`/`showcase`/`cheering-live`)
- **ไม่ drop** ตาราง `public.*` ของ cheering และไม่ลบข้อมูล — รอ importer ใน Phase 7
- generic viewer security (watermark/kill switch/access window) คงไว้กับ Pixel viewer
- `events.project_mode` คงใน DB เพื่อให้ข้อมูลเก่าระบุได้ แต่ API ไม่รับ/ไม่ส่งค่านี้

**Consequences.** Pixel เป็น Pixel-only; ข้อมูล cheering เก่าเข้าถึงผ่าน UI/API ไม่ได้ชั่วคราว
· ถ้าจะ drop ตารางในอนาคตต้อง `pg_dump` + สำรองไฟล์เสียงก่อน · importer ต้องอ่านจาก `public.*` ตรง ๆ

---

## ADR-015 — Hybrid Theme: Light Workspace + Scoped Dark Studio (extends ADR-013)

**Date.** 2026-12-05 · **Status.** 📋 Accepted (Planned: Phase 3 & Phase 5)

**Context.** หลังเปลี่ยนมาใช้ธีมขาวชุดเดียวกับ Pixel ตาม ADR-013 พบว่าหน้าจัดการข้อมูล เอกสารพิมพ์ และหน้าทบทวนน้องทำงานได้สบายตาและกลมกลืนดี แต่เมื่อขยายสู่หน้า **Studio ตัดต่อโชว์แบบ Premiere Pro NLE** และหน้า **กำกับซ้อมสด (Live Conductor)** ซึ่งต้องเพ่งสีอุปกรณ์บนผังแสตนและไทม์ไลน์หลายแทร็กเป็นเวลานาน พื้นสว่างลดความเด่นของสีอุปกรณ์และทำให้อ่านแถบสี/คิวยากในสภาพแสงสนาม

**Decision.**
- คง `.stand-root` โทนสว่าง (ค่า token เดียวกับ Pixel ตาม ADR-013) สำหรับหน้าจัดการข้อมูลและเอกสารพิมพ์ทั้งหมด (`ProjectHome`, `StandView`, `SongbookView`, `GalleryView`, `AnalyticsView`, `BadgesView`, `SettingsView`, `SeatReview`)
- เพิ่ม scope `.stand-studio-dark` ภายใต้ `.stand-root` ใน `frontend/src/styles/stand.css` **เฉพาะหน้าเต็มจอ 2 หน้าเท่านั้น**: `StandStudioView` และ `LiveConductorView`
- คงกฎแยก component/layout ของ stand อย่างเคร่งครัดตาม SEP-5 และคงฟอนต์ UI `Noto Sans Thai` + `JetBrains Mono` (`tabular-nums`) สำหรับตัวเลข/รหัส/ไทม์โค้ด

**Trade-offs & Residual Risks.** ต้องดูแลคอนทราสต์ WCAG AA ทั้งสองชุดสี (`.stand-root` และ `.stand-studio-dark`) และทดสอบ visual regression แยกกัน · ความเสี่ยงเรื่อง CSS token รั่วออกนอกหน้า Studio ถูกควบคุมด้วยการจำกัดไว้ภายใต้ `.stand-root .stand-studio-dark`

**Consequences.** ผู้ใช้ได้ความกลมกลืนในหน้าจัดการ/ใบพิมพ์ และได้ความคมชัดระดับสตูดิโอตัดต่อในหน้า Studio และหน้าคุมซ้อมสด · ดูนิยาม token ที่ `UI-SPEC.md` §2

---

## ADR-016 — Canonical Beat Timeline (`TimelineSourceDoc v1`) & Dual-Runtime Compiler

**Date.** 2026-12-05 · **Status.** 📋 Accepted (Planned: Phase 1–4)

**Context.** ระบบซ้อมที่พัฒนาแล้วใน Migration `030_stand_rehearsal.py` เก็บคิวเป็นรายการ `Sheet.cues` แบบแบนลงใน `stand.frames` (`instructions`, `targets`, `movement_confirmed`, `signal_type`) และ `stand.songs.release` เมื่อขยายสู่ NLE Studio หลายแทร็กที่มีแทร็กคำร้อง แทร็กท่าเสริม (Overlay) ท่าเวฟ (Wave) และการหั่น/ยืด/คัดลอกคลิป หากแก้ไข `stand.frames` โดยตรงจะสูญเสียโครงสร้างแทร็กและเสี่ยงเกิดคำสั่งท่าซ้ำโดยไม่ตั้งใจ นอกจากนี้ `uq_songs_project_code` (`024_stand_songs.py`) ไม่มี `WHERE deleted_at IS NULL` และ `stand.frames.beats` มีเพดาน `CHECK (beats BETWEEN 1 AND 128)`

**Decision.**
- กำหนด **`TimelineSourceDoc v1`** เก็บใน `stand.songs.timeline_meta` (Migration `031_stand_studio_timeline.py`) เป็น **Single Source of Truth** ของเพลงแบบ NLE โดยแยก 3 Primitives ชัดเจน (`BaseStateClip`, `OverlayClip` บน `OverlayTrack`, `LyricTimelineBlock`) + `SongSectionMarker` (สเปกฉบับเต็มใน [TIMELINE-SPEC.md](TIMELINE-SPEC.md))
- ใช้หน่วยเวลา **Integer Beat (`ticks_per_beat = 1`)** รองรับสัดส่วนจังหวะ `4/4`, `3/4`, `2/4`, `6/8` (`bpm` = พัลส์ต่อนาทีเสมอ) และ `count_in_beats` (`0..64`) ในช่วง pre-roll `[-count_in_beats, 0)`
- ใช้ **Dual-Runtime Compiler** ที่ให้ผลตรงกันทุกตัวอักษร: Python Authoritative Compiler (`backend/core/stand/timeline_compiler.py`) และ TypeScript Preview Compiler (`frontend/src/lib/stand/timelineCompiler.ts`) ตรวจความตรงกันผ่านชุดทดสอบกลาง `backend/tests/fixtures/stand_timeline_golden.json` (8 เคส)
- `stand.frames` และ `stand.songs.release` เป็น **Derived Output ทางเดียว** จาก Compiler (ห้ามคอมไพล์ย้อนกลับ) พร้อม Auto-chunking ช่วงที่ยาวเกิน `128` บีต และ Delta Normalization Pass เพื่อกันคำสั่งซ้ำเมื่อ Split/Duplicate
- คง `stand.songs.code` เป็น immutable internal key (`uuid4().hex` หรือ `green-{layout_id}-{sid}`) เพื่อไม่ชน `uq_songs_project_code` หลัง soft delete และใช้ `stand.songs.show_code` สำหรับรหัสเพลงที่ผู้ใช้แก้ไขได้
- แยก Endpoint แก้ข้อมูลหัวเพลงเป็น `PATCH /layouts/{layout}/songs/{song}/meta` และบล็อก Legacy `PUT` ที่ `timeline=None` เมื่อเพลงอัปเกรดเป็น NLE แล้ว (`409 ERR-STAND-TIMELINE-UPGRADED`)
- **Deferred ใน Studio v1**: การอัปโหลดไฟล์เสียง/วิดีโอ (`POST /songs/{id}/audio`, `video`) และตาราง `stand.action_tracks`/`action_clips`/`lyric_clips` ยังไม่ถูกใช้งานใน Studio v1 (คงตาราง `024` ไว้โดยไม่ drop); ใช้ Web Audio Lookahead Metronome + Tap Tempo เป็นตัวขับจังหวะแทน
- **การเรนเดอร์ผังที่นั่ง**: ใช้ `RehearsalSeatGrid.vue` เดิมเสริม `v-memo`, `onionColors` และ CSS `translate3d` playhead 60fps โดยจะพิจารณาแยก `<canvas>` renderer เฉพาะเมื่อวัดผลจริงบนผัง `> 1,000` ที่นั่งแล้วเวลาสลับเฟรมเกิน `16ms`

**Trade-offs & Residual Risks.**
- Integer Beat ไม่รองรับการวางคลิประดับเสี้ยวบีต (`0.25` บีต) โดยตรง แต่แลกกับความเข้ากันได้ 100% กับ `stand.frames.beats` (INT) และใบเพลงที่นักเรียนอ่านง่าย (กรณีเพลงเร็วครึ่งจังหวะสามารถเพิ่ม BPM เป็น 2 เท่าได้)
- การคง `RehearsalSeatGrid.vue` DOM + `v-memo` ลดภาระดูแลโค้ด Canvas ซ้ำสองชุดสำหรับแสตนโรงเรียนทั่วไป (`150–500` ที่นั่ง) และมีเกณฑ์ Benchmark `16ms` รองรับหากผังโตเกิน `1,000` ช่อง
- ต้องรักษา parity ระหว่าง Python และ TypeScript compiler ทุกครั้งที่แก้กติกา (บังคับผ่าน `stand_timeline_golden.json` ในทั้ง `pytest` และ `vitest`)

**Consequences.** แก้ไข NLE ได้เต็มรูปแบบโดยไม่ทำลายความเข้ากันได้กับข้อมูล `030` และชุดนำเข้าแสตนเขียว · สเปก compiler อยู่ที่ [TIMELINE-SPEC.md](TIMELINE-SPEC.md) เพียงแห่งเดียว

---

## ADR-017 — Live Cue Sync via Adaptive HTTP Polling, Single-Release Live Lock & Realistic Offline TTL (supersedes SSE transport & unbounded offline cache in ADR-010)

**Date.** 2026-12-05 · **Status.** 📋 Accepted (Planned: Phase 1 & Phase 5)

**Context.** ADR-010 เดิมกำหนดให้ใช้ Redis Pub/Sub + SSE (`/live/stream`, `/viewer/projects/{slug}/live`) และแคช `localStorage` แบบไม่มี TTL แต่ในโค้ดจริง API ฝั่ง `/api/v1/stand/**` ใช้ `Authorization: Bearer <accessToken>` ในหน่วยความจำซึ่ง `EventSource` มาตรฐานแนบ Header ไม่ได้และต้องรันข้ามหลาย Replica บน Docker Swarm อีกทั้ง `frontend/public/sw.js` ปลด Service Worker ทั้งหมด ทำให้ไม่สามารถทำ Cold Offline Reload ได้ และเซิร์ฟเวอร์ไม่สามารถสั่งลบแคชบนเครื่องที่ปิดเน็ตไปแล้วได้

**Decision.**
- **Live Sync Transport**: ใช้ **Authenticated Adaptive HTTP Polling** (`2s` เมื่อ active) ผ่าน `standApi` อ่าน/เขียนที่ `stand.live_state` แทน SSE (supersedes ส่วน SSE ของ ADR-010)
- **Discrete Cue-Only Sync**: ซิงก์ผ่านเครือข่ายเฉพาะตำแหน่งคิว `(song_id, release_id, frame_index, is_active, seq)` เท่านั้น **ไม่ซิงก์นาฬิกาบีตข้ามเครือข่าย**; ผู้กำกับเลือก `Manual / Hold` (ค่าเริ่มต้น) หรือ `Local Auto-BPM` (ยิง `PUT /live` เฉพาะตอนเปลี่ยนคิว, throttle ≥ `500ms`); มือถือน้องเมื่อเปิด "ตามคิวซ้อมสด" จะปิดตัวเดินเวลาอัตโนมัติในเครื่อง
- **Concurrent Conductor & Stale Safety**: ขยาย `stand.live_state` ใน Migration `031` ด้วย `release_id`, `mode` (`manual`/`hold`/`auto`), `seq`, `heartbeat_at`; บังคับ `expected_seq` ภายใต้ `FOR UPDATE` (`409 ERR-STAND-LIVE-SEQ-CONFLICT`), กันผู้กำกับหลายคนชนกัน (`409 ERR-STAND-LIVE-CONTROLLED-BY-OTHER` + `takeover=True`), heartbeat ทุก `30s`, และ stale detection ที่ `120s` (`LIVE_STALE_SECONDS = 120`)
- **Single-Release Live Lock & UUIDv4 `release_id`**: คง Snapshot เผยแพร่ไว้ฉบับเดียวที่ `stand.songs.release` โดยสร้าง `release_id = str(uuid4())` ใหม่ทุกครั้งที่เผยแพร่ และ **บล็อก `publish_song` ด้วย `409 ERR-STAND-LIVE-SONG-ACTIVE`** หากเพลงนั้นกำลังรันซ้อมสดอยู่ใน `stand.live_state` (และยังไม่ stale); หาก soft-delete เพลงที่กำลังรันสด ให้ปิด `live_state` ใน transaction เดียวกัน
- **Realistic Offline Scope & Cache Revocation**: จำกัดขอบเขตออฟไลน์ของ `SeatReview` เป็น **Warm-Cache / In-Session** เท่านั้น (ไม่รองรับ Cold Reload ขณะไร้เน็ต); แยกคีย์ `localStorage` ตาม `userId` (`stand:review:v2:u{userId}:{slug}:*`, `stand:studio:draft:v1:u{userId}:s{songId}`) พร้อม `stand:active-user-id`, บังคับ **Hard TTL = 12 ชั่วโมง**, ใช้แคชเฉพาะกรณี Network Error หรือ `5xx`, และ **ล้างแคชทันที** เมื่อ `logout()`, สลับบัญชี (`stores/auth.ts`), หรือได้รับ `401`/`403`/`404`

**Trade-offs & Residual Risks.**
- Adaptive HTTP Polling มีความหน่วงเฉลี่ย ~`1.0s` (เทียบกับ SSE `<0.2s`) แต่ตัดความเสี่ยง Bearer Token หมดอายุกลางสาย SSE และลดความซับซ้อนข้าม Swarm Replicas ได้เด็ดขาด
- เครื่องที่ตัดเน็ตก่อนสตาฟสลับเป็น `lockdown` จะไม่ถูกลบแคชจากเซิร์ฟเวอร์จนกว่าจะต่อเน็ตใหม่หรือครบ TTL `12h` จึงต้องสื่อสารให้เปิด `lockdown` ล่วงหน้าก่อนวันแข่ง

**Consequences.** ระบบคุมซ้อมสดเสถียรบน Swarm และ Auth เดิม 100%, ไม่มีปัญหา release ชนกันกลางการซ้อม, และนโยบายออฟไลน์ตรงกับข้อเท็จจริงทางเทคนิคของเบราว์เซอร์ · ดูรายละเอียดที่ `ARCHITECTURE.md` §5–§6 และ `API-SPEC.md` §4.9/§4.14

---

## ADR-018 — Stand Studio v2.1 Contract Closure (Timing Math, Reducer, Safe Rollout & Scoped Auth/Live/Cache)

**Date.** 2026-12-05 · **Status.** 📋 Accepted (Pre-Implementation Closure of Codex Review Findings #1–#16)

**Context.** จากการทำ Independent Architecture Review (`pirivoice-stand-studio-redesign-architecture-review.md`) พบช่องว่าง 16 ข้อในจุดเชื่อมต่อระหว่างโค้ด `030` ที่ใช้งานจริงกับสเปก Studio Redesign v2.1 ได้แก่ ความคลาดเคลื่อนของการปัดเศษมิลลิวินาทีระหว่าง Python/JS, ความหมายของการตัดคำสั่งซ้ำและการคืนค่ามือ `"สองมือ"`, ความเสี่ยงของ Swarm `start-first` rollout เมื่อมี `030` writer รันอยู่, การล็อก release ไม่ผูกกับคำสั่ง Live, ขอบเขต `layout_id` ของ student polling, ข้อขัดแย้งของ `overview_enabled` กับ Role × Lifecycle, และกำหนดการแก้ Cache Revocation ที่ช้าเกินไป

**Decision.** ปิดสัญญาทางสถาปัตยกรรมทั้ง 7 ด้านโดยคงโครงสร้างหลักของ `ADR-015`..`ADR-017`:
1. **Exact Integer Boundary-Difference Timing (ปิด #3):** คอมไพเลอร์ v1 และ `metronome.ts` ใช้สูตรจำนวนเต็ม half-up จากจุดตั้งต้น `beat = 0`: `beat_to_ms(b, bpm) = (b * 60_000 + bpm // 2) // bpm` (และ `Math.floor((b * 60_000 + Math.floor(bpm / 2)) / bpm)` ใน TypeScript) โดย `duration_ms = beat_to_ms(end_beat) - beat_to_ms(start_beat)` เพื่อให้การ Split/Overlay/Auto-chunk ไม่ทำให้เวลาปลายเพลงคลาดเคลื่อน (คง `core/stand/timing.py` เดิมไว้เฉพาะรายงาน timing legacy)
2. **Two-Register Reducer & Non-Destructive Normalization (ปิด #4, #5):** แยก register `base_held` กับ `effective_held` ต่อที่นั่ง; ไม่ตัดคำสั่ง action-only (`item == ""`) หรือคำสั่งที่เปลี่ยน `action` ที่ผู้ใช้ออกแบบเอง; จำกัด Delta Normalization เฉพาะการคัดลอกสถานะค้างซ้ำ (`item != ""`, `retrigger == False`); เพิ่ม `is_continuation` บน `OverlayClip` สำหรับ Split คลิป `retrigger=True`; คืนค่า `"สองมือ"` ครบถ้วนเมื่อ single-hand overlay จบ; diff ตรงๆ บนรอยต่อ overlay→overlay; ระงับการตรวจ `targets` ฐานเฉพาะที่นั่งที่ถูก overlay ทับอยู่; และให้ `Bake Wave` สร้างแทร็กไม่ซ้อนทับใหม่ (`<= 16` แทร็ก)
3. **Pure Read-Time Hydration & No Silent Downgrade (ปิด #6):** `GET /songs/{id}` ทำ read-time projection ด้วย ID เชิงกำหนดแน่นอน (`legacy-clip-{song_id}-{i}`) โดยไม่เขียน DB จนกว่าจะมีการบันทึก NLE แรกพร้อม OCC; บล็อก Legacy `PUT` ด้วย `409 ERR-STAND-TIMELINE-UPGRADED` กับทุกเพลงที่มี `timeline_meta.schema_version == 1`; ถอด flag `downgrade_to_legacy` ออกจาก v1; คงเพลง `030` ที่เกินเพดานขนาดใหม่ไว้ให้แก้ต่อบน path เดิมได้จนกว่าจะตัดทอนก่อนอัปเกรด (`422 ERR-STAND-TIMELINE-LIMIT-EXCEEDED`)
4. **Expand-Activate Writer-Compatibility Gate (ปิด #7):** deploy `031` ด้วย feature flag `STAND_STUDIO_V1_WRITES_ENABLED=false` จนกว่า replica `030` ทั้งหมดจะ drain หมดแล้วจึงเปิดใช้งาน; อนุญาต rollback กลับ image `030` ได้เฉพาะก่อนเปิด flag / ก่อนมีการเขียนข้อมูลรูปแบบ `031` เท่านั้น หลังจากนั้นใช้ forward-fix เท่านั้น
5. **Unified Lock Order, Release-Pinned Live & Layout-Scoped Student Polling (ปิด #8, #10, #11):** ทุก mutation ที่เกี่ยวกับ layout/zone/equipment/song/live/pattern ล็อกแถว `stand.layouts` (`FOR UPDATE OF l`) เป็นลำดับแรก; เพิ่ม `zones_version` ใน `031`; soft-delete ล้าง `release = NULL, status = 'draft', overview_enabled = FALSE` (restore กู้เฉพาะ draft หลัง revalidate); `PUT /live` และ `POST /live/heartbeat` ต้องแนบ `expected_release_id` (`409 ERR-STAND-LIVE-RELEASE-MISMATCH`) โดย heartbeat ไม่เพิ่ม `seq`; student polling ใช้ `GET /review/{slug}/live?layout_id={id}` (ประกาศ route ก่อน `/review/{slug}/{song:int}`) และจำกัด Live v1 เฉพาะเพลงที่ผูก `layout_id`
6. **Controlled `overview_enabled`, Unified Role×Lifecycle Matrix & Phase 1 Cache Security Patch (ปิด #1, #2, #9):** คง `overview_enabled` รายเพลงแบบ opt-in (allowlist เฉพาะ geometry + color `frames` + `my_seat`); ปฏิเสธ caller ที่ไม่มีที่นั่งบน `/review/{slug}` ด้วย `403 ERR-STAND-FORBIDDEN`; บังคับ Role × Lifecycle matrix เดียวทุก mutation ใน `_workspace()` (`staff` อ่าน+คุมสดเท่านั้นใน `lockdown`; `head`/admin เท่านั้นใน `showcase`); ดึงการแก้ Cache Revocation + ล้าง `v1` keys + `userId`-bound in-flight guard + `12h` TTL + online revalidation มาเป็น **Phase 1 Rollout Prerequisite**; และกำหนด bar-alignment (`% beats_per_bar`) เป็น non-blocking warning (`BAR_ALIGNMENT_WARNING`) บน `POST .../publish`
7. **Bounded Expansion & Coalescing Live Polling Budget (ปิด #12):** ตรวจขนาด body จริง `<= 2 MB` (`413`), จำกัด `<= 1,024` slices / `<= 250,000` seat-slice ops / `<= 200` issues / `<= 4 MB` release JSON, แยก rate limit ของ Live (`180 req/min/user/layout` สำหรับผู้กำกับ และ `60 req/min/user` สำหรับนักเรียน), และกำหนดสัญญาความหน่วงเป็น latest-wins coalescing `p95 <= 2.5s` (เฉลี่ย ~`1.0s` ที่รอบ `2s`)

**Trade-offs & Residual Risks.**
- การบังคับ Expand-Activate flag เพิ่ม 1 ขั้นตอนตอน deploy `031` แต่ตัดความเสี่ยงที่ replica `030` จะเขียนทับ `timeline_meta` และ `release` ใน Swarm `start-first` rollout ได้เด็ดขาด
- การล้าง `release` เมื่อ soft-delete ทำให้หลัง `restore` สตาฟต้องกด `publish` ใหม่ 1 ครั้ง แต่ป้องกันการเผลอปล่อยฉบับเก่าที่อุปกรณ์/โซนเปลี่ยนไปแล้วให้นักเรียน
- การคง `overview_enabled` เป็น opt-in รายเพลงรักษาฟีเจอร์ที่ผ่านการทดสอบแล้วโดยจำกัดข้อมูลเฉพาะสีผัง (ไม่มีชื่อ/คำสั่งท่า/ร่าง) · ดูตารางติดตามผลครบทั้ง 18 ข้อใน [implementation/architecture-review-resolution.md](implementation/architecture-review-resolution.md)

**Consequences.** สัญญาหลักใน `TIMELINE-SPEC.md`, `DATA-MODEL.md`, `API-SPEC.md`, `SPEC.md`, `ARCHITECTURE.md`, `UI-SPEC.md`, `IMPORT-AND-MIGRATION.md` และ `ROADMAP.md` สอดคล้องกันครบทุกข้อพร้อมส่งต่อให้ Independent Re-review ก่อนเริ่มวางแผน Phase 1

---

## ADR-019 — Phase 1 Readiness and Remaining Stand v2.1 Contracts

**Status.** Accepted at specification level. This decision supersedes conflicting details in ADR-016–018. See [architecture-review-resolution.md](implementation/architecture-review-resolution.md) for the review disposition and target-phase gates.

- **Deployment and API compatibility:** Expand the schema with new writes disabled. Drain 030 writers and pause mutations before repairing/verifying release IDs and enabling the new write contract. Every post-activation publication assigns a release ID, and rollback preserves that contract. Keep the 030 dashboard and song response fields, legacy request shapes and legacy editing path when adding typed response models. [ARCHITECTURE §10](ARCHITECTURE.md#10-deploy--writer-compatibility-rollout-gate-adr-019) · [API-SPEC §4.14](API-SPEC.md#414-rehearsal-studio--student-review-rehearsal_routerpy--active-api-surface)
- **Timeline and legacy editing:** Evaluate valid intervals and emit hand transitions that reproduce the desired state. Keep authored legacy cue edges, reject unsafe Merge, and bound expansion before materialization. Apply NLE-specific limits at conversion. Keep the legacy editor and legacy publication available for songs that cannot safely convert. [TIMELINE-SPEC](TIMELINE-SPEC.md)
- **Authorization and concurrency:** Apply the same project-scoped write guard to all Stand mutation families using a project → layout → child lock order. Recheck the song, equipment, zone and layout revisions used by the reviewed v1 draft before publishing. Read live-conductor cues and their ID from one published snapshot and compare both submitted heartbeat tokens under the same locks. [API-SPEC §2.3](API-SPEC.md#23-การตรวจ) · [DATA-MODEL §6.1](DATA-MODEL.md#61-standsongs-ใบเพลงโค้ด)
- **Scope:** Phase 1 planning can begin. The cache authorization patch is a Phase 1 rollout prerequisite. Verify already-open overview revocation during live following in Phase 5. Legacy cutover cleanup and ARQ export policy remain prerequisites of their respective deferred phases. [ROADMAP](ROADMAP.md)

**Verification.** This ADR records architecture choices. Phase acceptance requires implementation and the runtime gates in ROADMAP. The documentation changes do not constitute upgrade, browser or deployment verification.
