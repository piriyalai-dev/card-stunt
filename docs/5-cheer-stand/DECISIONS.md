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
