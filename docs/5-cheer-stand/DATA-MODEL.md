# DATA-MODEL — schema `stand` (canonical)

> **ไฟล์นี้เป็นเจ้าของนิยามตาราง/enum/constraint ทั้งหมด** ฉบับอื่นอ้างอิง ไม่นิยามซ้ำ
> DB: Postgres เดิม · schema `stand` · driver: asyncpg (ไม่มี ORM) · migration runner เดิม (`backend/core/migrations.py`)
> convention: snake_case, timestamp `TIMESTAMPTZ`, soft delete ด้วย `deleted_at`, id `BIGSERIAL`
>
> **สถานะ Migration:** `023`–`026` (`✅ Implemented`) · `030_stand_rehearsal` (`✅ Implemented`) · `031_stand_studio_timeline` (`✅ Implemented: Phase 1`)
> **กฎ Migration Runner (`core/migrations.py`):** รันทุกไฟล์ใน `conn.transaction()` เดียวร่วมกับ `pg_advisory_xact_lock` → **ห้ามใช้ `CREATE INDEX CONCURRENTLY`** ในไฟล์ migration เด็ดขาด
> **สคีมา `timeline_meta`:** นิยามฉบับเดียวอยู่ที่ [TIMELINE-SPEC.md](TIMELINE-SPEC.md) (ADR-016)

---

## 1. หลักการ

1. ทุกตารางโดเมนอยู่ใน schema `stand` — query ต้อง qualified เสมอ (`stand.<table>`)
2. FK ภายใน `stand` เท่านั้น; อ้าง `public.users(id)` ได้เฉพาะคอลัมน์ identity (`created_by`, `updated_by`, `members.user_id`, `assigned_by`, `actor_user_id`, `requested_by`) — **ห้าม FK ไปตารางโดเมนของ Pixel**
3. ผังเก็บเป็น flat array ขนาด `rows × cols` (index = `row_index * cols + col_index`) ค่าเป็น prop id หรือ `null` (ว่าง)
4. แกน: `row_index` 0 = แถวล่างสุดของผัง, `col_index` 0 = ซ้ายสุด (มุมกรรมการ) — ป้ายที่แสดงแปลงตาม `row_direction`/`col_direction` + label style
5. `version` ของ project bump ทุก mutation ใน subtree (ใช้กับ ETag/cache)
6. JSONB ต้องผ่าน validation ฝั่ง service ก่อนเขียน (ดู §13)

### 1.1 พิกัดและป้าย

| ค่า | ความหมาย |
|---|---|
| `row_index = 0` | แถวล่างสุด (นักแสดงยืนแถวหน้า) |
| `row_index = rows-1` | แถวบนสุด |
| `col_index = 0` | หลักซ้ายสุดเมื่อมองจากมุมกรรมการ |
| `row_direction = bottom_to_top` | ป้ายแถว 1 = ล่างสุด (ค่าเริ่มต้น) |
| `col_direction = left_to_right` | ป้ายหลักเพิ่มจากซ้ายไปขวา (ค่าเริ่มต้น) |
| `row_label_style = numeric` | แถวเป็น 1..N (ค่าเริ่มต้นของระบบแสตน) |
| `col_label_style = alpha` | หลักเป็น A, B, C, … (ค่าเริ่มต้นของระบบแสตน) |

> ⚠️ **legacy stand-green:** คอลัมน์ A–O (15) และแถว 10→1 (10) ⇒ import ต้องตั้ง
> `row_label_style='numeric'`, `col_label_style='alpha'`, `row_direction='bottom_to_top'`, `rows=10`, `cols=15`
> (ป้ายแถว 10 อยู่บน, 1 อยู่ล่าง; ป้ายหลัก A ซ้าย → O ขวา)
> พิกัด `position: "A1"` ของ legacy = `col_index 0, row_index 0` (ล่างซ้าย)

---

## 2. ER ย่อ

```
projects 1─* members
projects 1─* layouts 1─* zones
projects 1─* props
projects 1─* actions
projects 1─* patterns
projects 1─* songs (layout_id nullable สำหรับ choreography) 1─* frames
songs 1─* action_tracks 1─* action_clips
songs 1─* lyric_lines
songs 1─* lyric_clips
projects 1─* roster_members 1─* seat_assignments *─1 layouts
projects/layouts 1─* swap_batches (seat_assignments.swap_batch_id)
projects/layouts 1─* live_state
projects 1─* import_batches 1─* import_rows
projects 1─* export_jobs
frames *─1 patterns (optional)
```

---

## 3. ตาราง: งานและสมาชิก

### 3.1 `stand.projects`

| column | type | notes |
|---|---|---|
| id | BIGSERIAL PK | |
| slug | TEXT NOT NULL UNIQUE | `^[a-z0-9][a-z0-9-]{0,79}$` |
| name | TEXT NOT NULL | ชื่องาน |
| house_name | TEXT | คณะสี เช่น `เขียว พิริยาลัย` |
| color_hex | TEXT | `^#[0-9A-Fa-f]{6}$` — สีธีม/accent |
| academic_year | TEXT | เช่น `2569` |
| lifecycle | TEXT NOT NULL DEFAULT 'preparation' | enum §9.1 |
| celebration_message | TEXT | ข้อความหลังจบงาน (showcase) |
| watermark_enabled | BOOLEAN NOT NULL DEFAULT TRUE | ลายน้ำฝั่งสตาฟ/export |
| viewer_access_start | TIMESTAMPTZ NULL | guard เสริม (ถ้าตั้ง) |
| viewer_access_end | TIMESTAMPTZ NULL | guard เสริม |
| version | INT NOT NULL DEFAULT 1 | optimistic/ETag |
| legacy_extras | JSONB NOT NULL DEFAULT '{}' | ข้อมูล extras ที่ map ไม่ครบ (admin-only) |
| created_by / updated_by | INT NULL REFERENCES public.users(id) ON DELETE SET NULL | |
| created_at / updated_at | TIMESTAMPTZ NOT NULL DEFAULT now() | |
| deleted_at | TIMESTAMPTZ NULL | soft delete |

Index: `uniq_projects_slug (slug)`, `idx_projects_active (deleted_at) WHERE deleted_at IS NULL`

### 3.2 `stand.members`

| column | type | notes |
|---|---|---|
| project_id | BIGINT NOT NULL REFERENCES stand.projects(id) ON DELETE CASCADE | |
| user_id | INT NOT NULL REFERENCES public.users(id) ON DELETE CASCADE | |
| role | TEXT NOT NULL DEFAULT 'student' | enum §9.9 (`head`/`designer`/`staff`/`student`) |
| assigned_by | INT NULL REFERENCES public.users(id) ON DELETE SET NULL | |
| created_at / updated_at | TIMESTAMPTZ NOT NULL DEFAULT now() | |
| **PK** | (project_id, user_id) | |

สมาชิก `.user_id` คือ "สตาฟ/ผู้ใหญ่" หรือนักเรียนที่มีบัญชี; นักเรียนที่ยังไม่มีบัญชีอยู่ใน `roster_members` (ไม่มี user_id)

---

## 4. ตาราง: ผังและโซน

### 4.1 `stand.layouts`

| column | type | notes |
|---|---|---|
| id | BIGSERIAL PK | |
| project_id | BIGINT NOT NULL REFERENCES stand.projects(id) ON DELETE CASCADE | |
| name | TEXT NOT NULL | เช่น `แสตนหลัก`, `ฝั่งซ้าย` |
| rows | INT NOT NULL CHECK (rows BETWEEN 1 AND 100) | |
| cols | INT NOT NULL CHECK (cols BETWEEN 1 AND 100) | |
| row_direction | TEXT NOT NULL DEFAULT 'bottom_to_top' | `bottom_to_top`/`top_to_bottom` |
| col_direction | TEXT NOT NULL DEFAULT 'left_to_right' | `left_to_right`/`right_to_left` |
| row_label_style | TEXT NOT NULL DEFAULT 'numeric' | `numeric`/`alpha` (ค่าเริ่มต้นแสตน = ตัวเลข) |
| col_label_style | TEXT NOT NULL DEFAULT 'alpha' | `numeric`/`alpha` (ค่าเริ่มต้นแสตน = ตัวอักษร) |
| row_label_prefix / col_label_prefix | TEXT NOT NULL DEFAULT '' | |
| seat_aspect_ratio | DOUBLE PRECISION NOT NULL DEFAULT 1.0 CHECK (0.4–2.5) | |
| blocked_seats | JSONB NOT NULL DEFAULT '[]' | array `[{row:int,col:int}]` 0-based |
| order_index | INT NOT NULL DEFAULT 0 | |
| equipment | JSONB NOT NULL DEFAULT '{"items":{},"seats":{}}' | `✅ 030` คลังอุปกรณ์ของผังและการถือประจำที่นั่ง (`Equipment`) |
| equipment_version | INT NOT NULL DEFAULT 1 | `✅ 030` OCC ป้องกันแก้ equipment ชนกัน (`409 ERR-STAND-VERSION-CONFLICT`) |
| saved_patterns | JSONB NOT NULL DEFAULT '[]' | `📋 031` คลังแพทเทิร์นใช้ซ้ำใน Studio ของผัง (`<= 64` แพทเทิร์น, Copy-on-Apply Snapshot ดู [TIMELINE-SPEC.md](TIMELINE-SPEC.md) §3) |
| patterns_version | INT NOT NULL DEFAULT 1 | `📋 031` OCC ป้องกันแก้ `saved_patterns` ชนกัน |
| zones_version | INT NOT NULL DEFAULT 1 | `📋 031` bump ทุกครั้งที่สร้าง/แก้/ลบ `stand.zones` ของผัง (ใช้ใน `has_unpublished_changes` และ Studio local draft recovery) |
| created_at / updated_at / deleted_at | | |

Constraints: `CHECK (rows * cols <= 10000)`, `UNIQUE (project_id, name) WHERE deleted_at IS NULL`,
`UNIQUE (id, project_id)` (target ของ composite FK)

### 4.2 `stand.zones`

| column | type | notes |
|---|---|---|
| id | BIGSERIAL PK | |
| layout_id | BIGINT NOT NULL REFERENCES stand.layouts(id) ON DELETE CASCADE | |
| name | TEXT NOT NULL | เช่น `แถวบน 6–10`, `ฝั่งซ้าย A–G` |
| cells | JSONB NOT NULL DEFAULT '[]' | array `[{row:int,col:int}]` 0-based, ห้ามซ้ำในโซนเดียว |
| color_hex | TEXT NULL | สีไฮไลต์ overlay |
| order_index | INT NOT NULL DEFAULT 0 | |
| created_at / updated_at | | |

Constraints: `UNIQUE (layout_id, name)`; validation ฝั่ง service: cells อยู่ใน bounds, ไม่ซ้ำภายในโซน (โซนต่างกันทับกันได้)
> ⚠️ `stand.zones` **ไม่มีคอลัมน์ `deleted_at`** (ลบจริงด้วย `DELETE`): ทุก mutation ของ `stand.zones` (`create`/`update`/`delete`) ใช้ project → layout lock ตาม API-SPEC §2.3 (`📋 Phase 1`, ADR-018) เพื่อ serialize กับ `rehearsal_service.py`, bump `layouts.zones_version += 1`, และตรวจการใช้งานทั้งในตารางเดิม (`✅ Implemented`) และ **`stand.songs.timeline_meta`** (`📋 Phase 1`, ดู [TIMELINE-SPEC.md](TIMELINE-SPEC.md) §7.1) เพื่อป้องกัน dangling reference

---

## 5. ตาราง: คลังอุปกรณ์/ท่าทาง

### 5.1 `stand.props`

| column | type | notes |
|---|---|---|
| id | BIGSERIAL PK | |
| project_id | BIGINT NOT NULL REFERENCES stand.projects(id) ON DELETE CASCADE | |
| name | TEXT NOT NULL | เช่น `ถุงมือเขียวสด` |
| short | TEXT NULL | รหัสสั้นบนผัง |
| color_hex | TEXT NULL | |
| icon | TEXT NULL | ชื่อไอคอน/emoji |
| kind | TEXT NOT NULL DEFAULT 'other' | enum §9.4 |
| hold_type | TEXT NOT NULL DEFAULT 'single' | enum §9.5 (`single`/`pair`) |
| is_default | BOOLEAN NOT NULL DEFAULT FALSE | ใช้เมื่อสร้างเฟรมใหม่ |
| order_index | INT NOT NULL DEFAULT 0 | |
| created_at / updated_at / deleted_at | | |

Constraints: `UNIQUE (project_id, name) WHERE deleted_at IS NULL`; `CHECK color_hex ~ '^#[0-9A-Fa-f]{6}$'` (เมื่อไม่ null)
**"ว่าง/ไม่มีสี" ไม่ใช่ prop** — ใช้ `null` ใน grid

### 5.2 `stand.actions`

| column | type | notes |
|---|---|---|
| id | BIGSERIAL PK | |
| project_id | BIGINT NOT NULL REFERENCES stand.projects(id) ON DELETE CASCADE | |
| name | TEXT NOT NULL | เช่น `ก้มซ่อนตัว`, `ยกสูง`, `พนมมือ` |
| icon | TEXT NULL | |
| description | TEXT NULL | คำอธิบายมาตรฐาน |
| order_index | INT NOT NULL DEFAULT 0 | |
| created_at / updated_at / deleted_at | | |

Constraints: `UNIQUE (project_id, name) WHERE deleted_at IS NULL`

---

## 6. ตาราง: ใบเพลง — songs / patterns / frames / tracks / lyrics

### 6.1 `stand.songs` (ใบเพลง/โค้ด)

| column | type | notes |
|---|---|---|
| id | BIGSERIAL PK | |
| project_id | BIGINT NOT NULL REFERENCES stand.projects(id) ON DELETE CASCADE | |
| layout_id | BIGINT NULL | composite FK ด้านล่าง; NULL เฉพาะ choreography |
| song_group_id | UUID NULL | เพลงเดียวกันข้ามผัง |
| order_index | INT NOT NULL DEFAULT 0 | **ลำดับการแสดงจริงในใบเพลง (canonical saved order)** เรียงร่วมกับ `id` และอัปเดตเมื่อ drag-reorder |
| code | TEXT NOT NULL | **immutable internal key** (`uuid4().hex` หรือ `green-{layout_id}-{sid}`) — ห้ามใช้เก็บรหัสที่ผู้ใช้พิมพ์เองเพราะ `uq_songs_project_code` ไม่มี `WHERE deleted_at IS NULL` |
| show_code | TEXT NULL | **ป้ายรหัสหน้าใบเพลงที่ผู้ใช้แก้ได้** (ซ้ำได้, ใช้เป็น import seed สำหรับ `order_index` — หาก `NULL` UI แสดง `order_index + 1`) |
| kind | TEXT NOT NULL DEFAULT 'grid_timeline' | enum §9.2 |
| title | TEXT NOT NULL | |
| subtitle | TEXT NULL | |
| status | TEXT NOT NULL DEFAULT 'draft' | enum §9.3 |
| bpm | INT NOT NULL DEFAULT 180 CHECK (bpm BETWEEN 40 AND 240) | จำนวนพัลส์ (บีตบนไทม์ไลน์) ต่อนาทีเสมอ |
| default_beats | INT NOT NULL DEFAULT 16 CHECK (default_beats BETWEEN 1 AND 128) | |
| count_in_beats | INT NOT NULL DEFAULT 0 CHECK (count_in_beats BETWEEN 0 AND 64) | `📋 031` จังหวะเคาะนำช่วง pre-roll `[-count_in_beats, 0)` (ไม่เลื่อน `start_beat`) |
| time_signature | TEXT NOT NULL DEFAULT '4/4' | รองรับหลัก `4/4`, `3/4`, `2/4`, `6/8` (pattern `^[1-9][0-9]?/(2\|4\|8\|16)$`) |
| slot_mode | TEXT NOT NULL DEFAULT 'single' | enum §9.6 |
| audio_path | TEXT NULL | `⏸️ Deferred` (ADR-016: Studio v1 ยังไม่ใช้ไฟล์เสียงอัปโหลด) |
| video_path | TEXT NULL | `⏸️ Deferred` (optional) |
| theme_a / theme_b | TEXT NULL | สีไล่ระดับของ UI (legacy) |
| notes | TEXT NULL | คู่มือวิธีใช้เพลง / หมายเหตุ |
| release | JSONB NULL | `✅ 030` (อัปเกรดโครงสร้าง `📋 Phase 1`) Snapshot ที่เผยแพร่ล่าสุดฉบับเดียว (ดูโครงสร้างด้านล่าง) |
| overview_enabled | BOOLEAN NOT NULL DEFAULT FALSE | `✅ 030` เปิดให้นักเรียนดูภาพรวมผังของเพลงนี้ |
| timeline_meta | JSONB NOT NULL DEFAULT '{}'::jsonb | `📋 031` Canonical `TimelineSourceDoc v1` — ดูสเปกเต็มที่ [TIMELINE-SPEC.md](TIMELINE-SPEC.md) |
| version | INT NOT NULL DEFAULT 1 | bump ทุก mutation ของ song/frames/timeline_meta (OCC) |
| created_by / updated_by | INT NULL REFERENCES public.users(id) ON DELETE SET NULL | |
| created_at / updated_at / deleted_at | | |

Constraints:
- `UNIQUE (project_id, code)` (`uq_songs_project_code` — **ไม่มี `WHERE deleted_at IS NULL`** จึงต้องคง `code` เป็น immutable internal key เสมอ และใช้ `show_code` สำหรับรหัสที่ผู้ใช้แก้ไข/นำกลับมาใช้ซ้ำได้หลัง soft-delete)
- `CHECK (kind = 'choreography' OR layout_id IS NOT NULL)` (`songs_layout_required`)
- `FOREIGN KEY (layout_id, project_id) REFERENCES stand.layouts(id, project_id)` (composite; NULL allowed)
- `idx_songs_project_order (project_id, order_index)`

**โครงสร้าง `stand.songs.release` (Immutable Release Snapshot — `📋 Phase 1`, ADR-017, ADR-018):**
- เก็บ Snapshot ล่าสุดฉบับเดียวต่อเพลง (backward-compatible กับ `030` โดยคง top-level `rows, cols, row_direction, col_direction` สำหรับ `SeatReview` overview adapter ไว้คู่กับ `layout_meta`):
  `{release_id, published_version, equipment_version, zones_version, layout_updated_at, published_at, published_by, rows, cols, row_direction, col_direction, layout_meta, show_code, count_in_beats, timing_mode, equipment, sheet, frames}`
- **Release identity invariant (ADR-019):** 031 DDL is additive. After old writers drain, the activation repair in [ARCHITECTURE.md §10](ARCHITECTURE.md#10-deploy--writer-compatibility-rollout-gate-adr-019) fills missing/null/invalid IDs with UUIDv4 and verifies valid IDs are unique. Keep valid IDs and all existing snapshot content intact. Before activation the legacy reader tolerates a missing ID; live does not run against such a row.
- หลัง activation ทุกครั้งที่ `publish_song` สำเร็จสร้าง UUIDv4 ใหม่ใน transaction เดียว. Snapshot sheet/frames เป็นคู่ลำดับเดียวกัน, `sheet.cues[i]` ใช้ `beats` ตาม 030 shape. `timing_mode` คือ `integer_beat_v1` สำหรับ NLE หรือ `legacy` สำหรับ legacy. เพดาน release `4 MiB` ใช้เฉพาะ v1 ตาม TIMELINE-SPEC §7.2.
- `layout_meta` เก็บ `{rows, cols, row_direction, col_direction, row_label_style, col_label_style, row_label_prefix, col_label_prefix, blocked_seats}` ณ เวลาเผยแพร่
- อ่านข้อมูลเพลงจาก snapshot เดียว. `layout_meta` ของ snapshot v1/031 ใช้กับ geometry และป้ายที่นั่ง; student equipment ใช้ snapshot สำหรับ seat เดียว. Student home ใช้ assignment/gear ปัจจุบันเป็นข้อมูลของผัง. Student song/overview และ staff published reader คืน `release_id` ตาม API-SPEC.
- **Dirty detection:** ถ้าไม่มี release ให้ `has_unpublished_changes=false`. ถ้ามี release ให้ true เมื่อ `published_version`, `equipment_version`, `zones_version` หรือ `layout_updated_at` ตัวใดขาด หรือไม่เท่าค่าปัจจุบัน. การ repair ID ไม่เติม revisions ย้อนหลัง. Legacy release ที่ไม่มี revisions จึงขึ้นเตือนให้ตรวจและเผยแพร่ใหม่ แต่ยังใช้คิวเดิมได้.
- **Soft Delete & Restore Policy (ADR-018):** `DELETE /layouts/{layout}/songs/{song}` (ต้องตรวจ OCC `version` + bump `version`) ตั้ง `deleted_at = now()`, ล้าง `release = NULL, status = 'draft', overview_enabled = FALSE`, และปิด `live_state` หากกำลังรันเพลงนี้อยู่ใน transaction เดียวกัน; `POST .../restore` กู้คืนเฉพาะ **draft** หลัง revalidate กับ `layout`/`zones`/`equipment` ปัจจุบัน (ต้องกด `publish` ใหม่ก่อนเปิดให้นักเรียน)
- **Single-Release Live Lock:** ใช้ลำดับ lock ใน API-SPEC §2.3. `publish_song` คืน `409 ERR-STAND-LIVE-SONG-ACTIVE` หากเพลงกำลังรัน live และยังไม่ stale. เมื่อเผยแพร่แทน release ที่ live pin ค้างแบบ stale ให้ปิด live และเพิ่ม `seq` ใน transaction เดียวกับการเปลี่ยน release.

**Read fallback for releases written by 030.** Preserve `sheet`, `frames`, the top-level snapshot dimensions/directions and the seat-scoped view of saved `equipment`. If an old release lacks an equipment snapshot, retain the existing current-layout, seat-scoped fallback. Use the 030 label function with the student's current assignment and current label styles/prefixes if the snapshot lacks them. Staff published readers can combine the frozen geometry/directions with current label styles/prefixes, clearly treated as a legacy fallback. Missing blocked-seat metadata is unknown (nullable), rather than inferred from the live layout. Missing `count_in_beats` defaults to 0, `show_code` to null, and `timing_mode` to `legacy`. Practice uses the shipped legacy duration calculation; a report requiring integer durations uses `compute_frame_timings`. Missing publish audit and revision fields remain unknown. The ID repair changes none of these values.

**Draft revisions and reads (ADR-019).** Version tuple for reviewed v1 publish is `{version, equipment_version, zones_version, layout_updated_at}` from one draft GET. Use the exact returned timestamp value for comparison. Under the common write lock, recheck all four before compiling and replacing the release. For example, changing zone membership while `version=8` stays unchanged still invalidates the reviewed preview and returns `409`. Draft GET/seat-preview and draft print compile v1 from current source/dependencies in one consistent read. Persisted `stand.frames` is the projection of the last successful source write, not a current-input cache. Never use it as authored input or as fresh preview after a dependency change. Save/meta rewrite it atomically with source; published reads use the immutable release only. Legacy mode continues using its stored sheet/frames and the shipped publish version check.

**กฎ timing ตอน publish:** v1 บล็อกเมื่อ output ว่างหรือ `CompiledTimeline.has_errors` เป็น true. `BAR_ALIGNMENT_WARNING` ไม่บล็อก (TIMELINE-SPEC §5.5). Legacy `Sheet` ใช้ 030 validation ของคิว/อุปกรณ์ต่อไป.

### 6.2 `stand.patterns` (คลังแพทเทิร์น — `✅ 024 Schema` · `⏸️ Inactive ใน Studio v1`)

> หมายเหตุ (ADR-016): ตารางนี้คงอยู่ใน schema `stand` ตาม Migration `024` โดยไม่ drop · สำหรับ Stand Studio Redesign v1 ใช้ `stand.layouts.saved_patterns` (+ `patterns_version`) แทนเพื่อให้ทำงานร่วมกับ `TimelineSourceDoc v1` ได้ตรงๆ

| column | type | notes |
|---|---|---|
| id | BIGSERIAL PK | |
| project_id | BIGINT NOT NULL REFERENCES stand.projects(id) ON DELETE CASCADE | |
| code | TEXT NULL | รหัสมนุษย์ เช่น `PAT-PR` |
| name | TEXT NOT NULL | เช่น `ตัวอักษร PR`, `ขาว–แดงครึ่งแสตน` |
| slot_mode | TEXT NOT NULL DEFAULT 'single' | enum §9.6 |
| rows / cols | INT NOT NULL | ต้องตรงกับ layout ปลายทางตอน attach |
| grid_data | JSONB NULL | single: ยาว rows×cols |
| grid_l / grid_r | JSONB NULL | dual: ยาว rows×cols |
| content_hash | TEXT NOT NULL | sha256 ของ canonical JSON (ใช้ dedupe/ซ่อนซ้ำ) |
| notes | TEXT NULL | |
| created_by / updated_by | INT NULL REFERENCES public.users(id) ON DELETE SET NULL | |
| created_at / updated_at / deleted_at | | |

Constraints:
- `CHECK (slot_mode <> 'single' OR (grid_data IS NOT NULL AND jsonb_array_length(grid_data) = rows*cols))`
- `CHECK (slot_mode <> 'dual' OR (grid_l IS NOT NULL AND grid_r IS NOT NULL AND jsonb_array_length(grid_l) = rows*cols AND jsonb_array_length(grid_r) = rows*cols))`
- `UNIQUE (project_id, code) WHERE code IS NOT NULL AND deleted_at IS NULL`
- `idx_patterns_hash (project_id, content_hash)`

**Semantics (ADR-005):**
| การกระทำ | ผล |
|---|---|
| frame อ้าง `pattern_id` | ใช้ผังของ pattern; frame.grid_* ต้องเป็น NULL |
| แก้ pattern | ทุก frame ที่อ้างเห็นผลทันที (`version` ของ project bump) |
| `×N` | `COUNT(frames WHERE pattern_id = p.id AND deleted_at IS NULL)` |
| detach | copy ผัง resolved ลง `frame.grid_*`, ตั้ง `pattern_id = NULL` |
| attach | ตรวจ rows/cols/slot_mode ตรงกับ layout และ resolved grid ผ่าน validation |
| delete | ห้ามถ้ามี frame อ้าง (`ERR-STAND-PATTERN-IN-USE`) |

### 6.3 `stand.frames`

| column | type | notes |
|---|---|---|
| id | BIGSERIAL PK | |
| song_id | BIGINT NOT NULL REFERENCES stand.songs(id) ON DELETE CASCADE | |
| order_index | INT NOT NULL DEFAULT 0 | 0-based, ต้องต่อเนื่อง (validate) |
| code | TEXT NULL | เช่น `2.3` (unique per song) |
| name | TEXT NULL | ชื่อเฟรม |
| cue | TEXT NULL | คำสั่ง/คำร้องสั้น |
| insight | TEXT NULL | คำอธิบาย |
| beats | INT NULL CHECK (beats BETWEEN 1 AND 128) | NULL → `song.default_beats` |
| lyric_line | INT NULL | 1-based อ้าง `lyric_lines.line_no` |
| lyric_highlight | TEXT NULL | คำที่ไฮไลต์ (รูปแบบเดียวกับ legacy: `คำ|คำ#2`) |
| pattern_id | BIGINT NULL REFERENCES stand.patterns(id) ON DELETE RESTRICT | |
| grid_data / grid_l / grid_r | JSONB NULL | ใช้เมื่อ pattern_id IS NULL |
| grid_hash | TEXT NULL | sha256 ของผัง resolved (ใช้ gallery dedupe/เปลี่ยนสี) |
| instructions | JSONB NOT NULL DEFAULT '{}' | `✅ 030` คำสั่งท่าต่อที่นั่ง (`dict[seat_key, list[Move]]`) — เมื่อเพลงใช้ `TimelineSourceDoc v1` ค่านี้เป็น **Derived Compiled Output** |
| targets | JSONB NOT NULL DEFAULT '{}' | `✅ 030` สีภาพเป้าหมายต่อที่นั่ง (`dict[seat_key, hex_or_label]`) |
| movement_confirmed | BOOLEAN NOT NULL DEFAULT TRUE | `✅ 030` ยืนยันการเปลี่ยนท่าของคิวนี้แล้วหรือไม่ |
| signal_type | TEXT NOT NULL DEFAULT 'count' | `✅ 030` ประเภทสัญญาณคิว (map กับ `SignalKind`) |
| notes | TEXT NULL | |
| created_at / updated_at / deleted_at | | |

Constraints:
- `CHECK (pattern_id IS NULL OR (grid_data IS NULL AND grid_l IS NULL AND grid_r IS NULL))`
- `UNIQUE (song_id, code) WHERE code IS NOT NULL AND deleted_at IS NULL`
- `idx_frames_song_order (song_id, order_index)`
- `idx_frames_pattern (pattern_id) WHERE pattern_id IS NOT NULL`

> **หมายเหตุ (ADR-016):** เมื่อ `stand.songs.timeline_meta` มี `schema_version == 1`, `stand.frames` เป็น **One-Way Derived Output** จาก Compiler เท่านั้น ห้ามคอมไพล์ย้อนกลับ; ช่วงคิวที่ยาวเกิน `128` บีตจะถูก Auto-chunk ออกเป็นเฟรมต่อเนื่องไม่เกิน `128` บีต (ก้อนต่อเนื่องตั้ง `instructions = {}`) เพื่อให้ผ่าน `CHECK (beats BETWEEN 1 AND 128)` เสมอ (ดู [TIMELINE-SPEC.md](TIMELINE-SPEC.md) §4–§6)

**Validation (service):**
- grid length = layout.rows×layout.cols; ค่าอยู่ใน props ของ project หรือ NULL
- `slot_mode='dual'` → ใช้ grid_l/grid_r (ห้าม grid_data) ; single → grid_data
- เฟรมทำท่าไม่มีสี = grid ทุกตัว NULL (ถูกต้อง ไม่ใช่ error)
- `lyric_line` ต้องมีใน `lyric_lines` ของ song (ถ้ามีค่า)

### 6.4 `stand.action_tracks` (`✅ 024 Schema` · `⏸️ Inactive ใน Studio v1`)

> หมายเหตุ (ADR-016): คงตาราง `action_tracks`, `action_clips`, `lyric_clips` จาก Migration `024` ไว้โดยไม่ drop · ใน Studio Redesign v1 แทร็กท่าเสริมและบล็อกคำร้องเก็บใน `stand.songs.timeline_meta` (`OverlayTrack`, `LyricTimelineBlock`) แทน ดู [TIMELINE-SPEC.md](TIMELINE-SPEC.md) §3

| column | type | notes |
|---|---|---|
| id | BIGSERIAL PK | |
| song_id | BIGINT NOT NULL REFERENCES stand.songs(id) ON DELETE CASCADE | |
| name | TEXT NOT NULL | เช่น `ท่าทาง`, `สี`, `มือ` |
| order_index | INT NOT NULL DEFAULT 0 | |
| created_at / updated_at | | |

`idx_tracks_song_order (song_id, order_index)`

### 6.5 `stand.action_clips`

| column | type | notes |
|---|---|---|
| id | BIGSERIAL PK | |
| track_id | BIGINT NOT NULL REFERENCES stand.action_tracks(id) ON DELETE CASCADE | |
| action_id | BIGINT NOT NULL REFERENCES stand.actions(id) ON DELETE RESTRICT | |
| target_type | TEXT NOT NULL DEFAULT 'global' | enum §9.7 |
| target | JSONB NOT NULL DEFAULT '{}' | `global: {}` · `zone: {zone_id}` · `individual: {seats:[{row,col}]}` |
| start_ms | INT NOT NULL CHECK (start_ms >= 0) | |
| duration_ms | INT NOT NULL CHECK (duration_ms > 0) | |
| created_at / updated_at | | |

Validation (service): zone อยู่ใน layout ของ song; seats อยู่ใน bounds; ช่วงเวลาไม่เกินความยาว song (เมื่อรู้ beats)
`idx_clips_track_start (track_id, start_ms)`

### 6.6 `stand.lyric_lines`

| column | type | notes |
|---|---|---|
| id | BIGSERIAL PK | |
| song_id | BIGINT NOT NULL REFERENCES stand.songs(id) ON DELETE CASCADE | |
| line_no | INT NOT NULL CHECK (line_no >= 1) | 1-based ต่อเนื่อง |
| text | TEXT NOT NULL DEFAULT '' | |
| created_at / updated_at | | |

`UNIQUE (song_id, line_no)`

### 6.7 `stand.lyric_clips` (ไม่บังคับ — overlay ตามเวลา)

| column | type | notes |
|---|---|---|
| id | BIGSERIAL PK | |
| song_id | BIGINT NOT NULL REFERENCES stand.songs(id) ON DELETE CASCADE | |
| start_ms | INT NOT NULL CHECK (start_ms >= 0) | |
| duration_ms | INT NOT NULL CHECK (duration_ms >= 0) | |
| text | TEXT NOT NULL DEFAULT '' | |
| kind | TEXT NOT NULL DEFAULT 'lyric' | enum §9.8 |
| order_index | INT NOT NULL DEFAULT 0 | |
| created_at / updated_at | | |

`idx_lyric_clips_song_start (song_id, start_ms)`

---

## 7. ตาราง: คน ที่นั่ง และการสลับ

### 7.1 `stand.roster_members`

| column | type | notes |
|---|---|---|
| id | BIGSERIAL PK | |
| project_id | BIGINT NOT NULL REFERENCES stand.projects(id) ON DELETE CASCADE | |
| user_id | INT NULL REFERENCES public.users(id) ON DELETE SET NULL | ถ้ามีบัญชี SSO |
| student_code | TEXT NULL | รหัสนักเรียน |
| nickname | TEXT NOT NULL | ชื่อเล่น (unique ไม่บังคับ — ซ้ำได้) |
| title | TEXT NULL | เด็กชาย/เด็กหญิง |
| first_name / last_name | TEXT NULL | |
| fullname | TEXT NOT NULL | ต้องเท่ากับ `title + first_name + ' ' + last_name` เมื่อครบ |
| classroom_code | TEXT NULL | เช่น `104` |
| grade | TEXT NULL | เช่น `ม.1/4` |
| student_number | TEXT NULL | `1..99` |
| note | TEXT NULL | โน้ตภายใน |
| import_batch_id | BIGINT NULL REFERENCES stand.import_batches(id) ON DELETE SET NULL | |
| external_key | TEXT NULL | เช่น `position` เดิม |
| created_at / updated_at / deleted_at | | |

**PDPA:** ตารางนี้ **ห้าม** มีคอลัมน์ phone/contact/health/allerg*/disease/drug/congenital/guardian/parent/address/email
API ต้อง reject field แปลกปลอม (whitelist เท่านั้น)
Constraints: `UNIQUE (project_id, student_code) WHERE student_code IS NOT NULL AND deleted_at IS NULL`,
`UNIQUE (project_id, external_key) WHERE external_key IS NOT NULL AND deleted_at IS NULL`

### 7.2 `stand.swap_batches`

| column | type | notes |
|---|---|---|
| id | BIGSERIAL PK | |
| project_id | BIGINT NOT NULL REFERENCES stand.projects(id) ON DELETE CASCADE | |
| layout_id | BIGINT NOT NULL REFERENCES stand.layouts(id) ON DELETE CASCADE | |
| reason | TEXT NULL | |
| actor_user_id | INT NULL REFERENCES public.users(id) ON DELETE SET NULL | |
| created_at | TIMESTAMPTZ NOT NULL DEFAULT now() | |

`idx_swap_batches_layout (layout_id, created_at DESC)`

### 7.3 `stand.seat_assignments` (append-only history)

| column | type | notes |
|---|---|---|
| id | BIGSERIAL PK | |
| layout_id | BIGINT NOT NULL REFERENCES stand.layouts(id) ON DELETE CASCADE | |
| roster_member_id | BIGINT NOT NULL REFERENCES stand.roster_members(id) ON DELETE CASCADE | |
| row_index / col_index | INT NOT NULL CHECK >= 0 | |
| valid_from | TIMESTAMPTZ NOT NULL DEFAULT now() | |
| valid_to | TIMESTAMPTZ NULL | NULL = ปัจจุบัน |
| swap_batch_id | BIGINT NULL REFERENCES stand.swap_batches(id) ON DELETE SET NULL | |
| reason | TEXT NULL | |
| assigned_by | INT NULL REFERENCES public.users(id) ON DELETE SET NULL | |
| created_at | TIMESTAMPTZ NOT NULL DEFAULT now() | |

Constraints/Indexes (ADR-004):
- `CHECK (valid_to IS NULL OR valid_to > valid_from)`
- `UNIQUE INDEX ... (layout_id, row_index, col_index) WHERE valid_to IS NULL`
- `UNIQUE INDEX ... (layout_id, roster_member_id) WHERE valid_to IS NULL`
- `idx_seat_assign_layout_active (layout_id) WHERE valid_to IS NULL`

> `action_clips.target_type='individual'` ใช้ **พิกัดที่นั่ง** (row,col) ไม่ใช่ `roster_member_id`

### 7.4 `stand.live_state`

| column | type | notes |
|---|---|---|
| project_id | BIGINT NOT NULL REFERENCES stand.projects(id) ON DELETE CASCADE | |
| layout_id | BIGINT NOT NULL REFERENCES stand.layouts(id) ON DELETE CASCADE | |
| song_id | BIGINT NULL REFERENCES stand.songs(id) ON DELETE SET NULL | |
| release_id | TEXT NULL | `📋 031` UUIDv4 ของ `stand.songs.release` ที่กำลังรันอยู่ (ใช้ตรวจ mismatch ฝั่งน้อง) |
| frame_index | INT NOT NULL DEFAULT 0 | index คิวใน `release` (0-based, discrete sync เท่านั้น — ไม่ซิงก์นาฬิกาบีต) |
| is_active | BOOLEAN NOT NULL DEFAULT FALSE | |
| mode | TEXT NOT NULL DEFAULT 'manual' | `📋 031` `CHECK (mode IN ('manual','hold','auto'))` (enum §9.14) |
| seq | BIGINT NOT NULL DEFAULT 0 | `📋 031` monotonic sequence เพิ่มเฉพาะการเปลี่ยนสถานะ (`PUT /live` start/cue/mode/takeover/stop หรือลบเพลง; **heartbeat ไม่เพิ่ม `seq`**) |
| heartbeat_at | TIMESTAMPTZ NULL | `📋 031` เวลารายงานชีพจรล่าสุดของผู้กำกับ (`30s` interval; stale เมื่อเกิน `120s`; ตรวจ `expected_release_id` กันปลุก release เก่า) |
| updated_by | INT NULL REFERENCES public.users(id) ON DELETE SET NULL | ผู้กำกับที่ถือสิทธิ์คุมอยู่ปัจจุบัน |
| updated_at | TIMESTAMPTZ NOT NULL DEFAULT now() | |
| **PK** | (project_id, layout_id) | |

> **Serialization & Scope:** Live writes, heartbeat, publish และ delete ใช้ lock order project → layout → live/song ตาม API-SPEC §2.3. Live จำกัดเฉพาะเพลงที่ผูกกับ layout และมี published release ID; project-wide choreography ที่ layout เป็น null ยัง defer.

---

## 8. ตาราง: import / export

### 8.1 `stand.import_batches`

| column | type | notes |
|---|---|---|
| id | BIGSERIAL PK | |
| project_id | BIGINT NOT NULL REFERENCES stand.projects(id) ON DELETE CASCADE | |
| source_type | TEXT NOT NULL | enum §9.11 (`file_upload`/`published_sheet`) |
| source_ref | TEXT NULL | ชื่อไฟล์ หรือ hash ของ URL (ไม่เก็บ URL เต็มถ้าไม่จำเป็น) |
| status | TEXT NOT NULL DEFAULT 'dry_run' | enum §9.12 |
| stats | JSONB NOT NULL DEFAULT '{}' | จำนวนแถว/error/warning ต่อ sheet |
| created_by | INT NULL REFERENCES public.users(id) ON DELETE SET NULL | |
| created_at / completed_at | TIMESTAMPTZ | |

### 8.2 `stand.import_rows`

| column | type | notes |
|---|---|---|
| id | BIGSERIAL PK | |
| batch_id | BIGINT NOT NULL REFERENCES stand.import_batches(id) ON DELETE CASCADE | |
| sheet | TEXT NOT NULL | `songs`/`frames`/`grids`/`lyrics`/`students`/`extras` |
| row_no | INT NOT NULL | 1-based |
| raw | JSONB NOT NULL DEFAULT '{}' | ข้อมูลดิน (audit เท่านั้น) |
| error_code | TEXT NULL | |
| error_message | TEXT NULL | |
| created_at | TIMESTAMPTZ NOT NULL DEFAULT now() | |

`idx_import_rows_batch (batch_id, sheet, row_no)` · ลบเมื่อ batch เกิน 90 วัน (retention)

### 8.3 `stand.export_jobs`

| column | type | notes |
|---|---|---|
| id | BIGSERIAL PK | |
| project_id | BIGINT NOT NULL REFERENCES stand.projects(id) ON DELETE CASCADE | |
| layout_id | BIGINT NULL REFERENCES stand.layouts(id) ON DELETE SET NULL | |
| kind | TEXT NOT NULL | enum §9.10 |
| format | TEXT NOT NULL | `pdf`/`csv`/`zip`/`png` |
| scope | JSONB NOT NULL DEFAULT '{}' | `{song_ids?, layout_ids?, seat_filter?, buffer_pct?}` |
| status | TEXT NOT NULL DEFAULT 'queued' | `queued`/`running`/`done`/`failed` |
| file_path | TEXT NULL | ใต้ `{EXPORT_DATA_DIR}/stand/...` |
| error | TEXT NULL | |
| requested_by | INT NULL REFERENCES public.users(id) ON DELETE SET NULL | |
| created_at / completed_at | TIMESTAMPTZ | |

`idx_export_jobs_project (project_id, created_at DESC)`

---

## 9. Enum registry (นิยามเดียว)

### 9.1 `lifecycle`
`preparation` · `rehearsal` · `lockdown` · `showcase`

### 9.2 `song_kind`
`grid_timeline` (มีผังสี) · `choreography` (ท่า/สคริปต์ ไม่มีผัง) · `transition` (ช่วงเปลี่ยนอุปกรณ์)

### 9.3 `song_status`
`draft` (designer เท่านั้น) · `staff` (staff+designer) · `published` (นักเรียนเห็นได้ใน rehearsal/showcase)

### 9.4 `prop_kind`
`glove` · `pompom` · `placard` · `flag` · `hand` · `other`

### 9.5 `hold_type`
`single` (ถือเดี่ยว 1 ตำแหน่ง) · `pair` (ถือคู่ 2 มือ)

### 9.6 `slot_mode`
`single` · `dual`

### 9.7 `target_type`
`global` · `zone` · `individual`

### 9.8 `lyric_kind`
`lyric` · `count` · `drum_cue`

### 9.9 `member_role`
`head` · `designer` · `staff` · `student`

### 9.10 `export_kind`
`storyboard` · `inventory` · `packing` · `badge` · `songsheet`

### 9.11 `import_source`
`file_upload` · `published_sheet`

### 9.12 `import_status`
`dry_run` · `validated` · `committing` · `done` · `failed`

### 9.13 Lifecycle × student visibility (canonical matrix)

| lifecycle | Student เข้า viewer | เห็น song | Gallery/Cinema | Badge |
|---|---|---|---|---|
| `preparation` | ❌ 403 | — | ❌ | ❌ |
| `rehearsal` | ✅ | `status='published'` เท่านั้น | ❌ | ✅ (ป้ายตัวเอง) |
| `lockdown` | ❌ 403 | — | ❌ | ❌ |
| `showcase` | ✅ | `published` | ✅ | ✅ |

> `viewer_access_start/end` ถ้าตั้ง ต้องอยู่ในช่วงเวลาเสมอ (ทุกโหมดที่นักเรียนเข้าได้)

### 9.14 Rehearsal & Studio enums (`✅ 030` / `📋 031`)
- **`hand`** (`✅ 030`, `rehearsal_schemas.py`): `"ซ้าย"` · `"ขวา"` · `"สองมือ"` (หมายถึงมือของตัวนักเรียนเองเสมอ)
- **`item_kind`** (`✅ 030`, `rehearsal_schemas.py`): `"หน้าเดียว"` · `"สองหน้า"` · `"เปิดปิด"`
- **`signal_kind`** (`✅ 030`, `rehearsal_schemas.py`): `"คำร้อง"` · `"นับ"` · `"กลอง"` · `"กลองเปลี่ยนเพลง"`
- **`live_mode`** (`📋 031`, `stand.live_state.mode`): `manual` · `hold` · `auto`
- **`LIFECYCLE_ALLOWED`** (`✅ Implemented`, `core/stand/constants.py`): `preparation → rehearsal`, `rehearsal → lockdown`, `lockdown → showcase | rehearsal`, `showcase → rehearsal` (เฉพาะ `head` / system admin) — **ไม่อนุญาต `rehearsal → preparation`**

---

## 10. Derived queries / กติกาที่คำนวณ

| ข้อมูล | สูตร/กติกา |
|---|---|
| `effective_beats` ของเฟรม | `COALESCE(frame.beats, song.default_beats)` |
| `frame_ms` / `start_ms` (Legacy `timing.py`) | Legacy `024`/import report: `int(round(effective_beats * 60000 / bpm))` + prefix sum |
| `start_ms` / `duration_ms` (`TimelineSourceDoc v1`, ADR-018) | Integer half-up boundary-difference: `beat_to_ms(b, bpm) = (b * 60_000 + bpm // 2) // bpm`, `duration_ms = end_ms - start_ms` (ดู [TIMELINE-SPEC.md](TIMELINE-SPEC.md) §1.2) |
| ผัง resolved ของเฟรม | `pattern.grid_*` ถ้า `pattern_id` ไม่ null; ไม่งั้น `frame.grid_*` (NULL = ว่างทั้งหมด) |
| `grid_hash` | sha256 ของ canonical JSON ของผัง resolved (+ slot_mode) |
| จำนวนใช้ pattern `×N` | `COUNT(frames WHERE pattern_id=p.id AND deleted_at IS NULL)` |
| "ซ่อนเฟรมซ้ำ" | group by `grid_hash` (NULL ถูกแยกเป็นกลุ่ม "ไม่มีสี") |
| "เฉพาะเฟรมมีสี" | resolved grid มีค่าที่ไม่ null อย่างน้อย 1 ช่อง |
| prop ที่ที่นั่งต้องใช้ (ตลอดโชว์) | union ของ prop id ใน resolved grid ของทุก published song ณ พิกัดนั้น |
| จำนวนต้องเตรียม (inventory) | จำนวนที่นั่งที่มี prop นั้นใน union × (1 + buffer%) (pair = นับคู่) |
| packing list | ต่อที่นั่ง active: prop + ฝั่งมือ (single/pair) + layout/row |

---

## 11. Deletion & retention

| entity | policy |
|---|---|
| project | soft delete; ลูกทั้งหมดไม่ถูกลบจริง · purge เฉพาะ admin + audit |
| song/frame/pattern/prop/action/roster | soft delete (`deleted_at`) · pattern/prop/action ที่ถูกอ้าง: block หรือ replacement flow |
| action clip/lyric clip/track | hard delete ผ่าน CASCADE |
| seat assignment | ห้าม update ย้อนหลัง — ปิดด้วย `valid_to` เท่านั้น (append-only) |
| import_rows | purge 90 วันหลัง batch completed (configurable) |
| export files | purge 7 วัน · `stand.export_jobs` เก็บ metadata |
| audit | ตาม `public.audit_logs` ของระบบ (ไม่ลบจาก stand) |

---

## 12. Mapping จากตาราง cheering เดิม (ย่อ)

| เดิม (public) | ใหม่ (`stand`) | หมายเหตุ |
|---|---|---|
| `houses` + `house_members` | `projects` + `members` | คณะสี → 1 project (หรือหลายปี) |
| `events.project_mode='cheering_stand'` | `stand.projects` | ไม่ใช้ `events` อีก |
| `stands` | `stand.layouts` | 1 event มีหลาย stand ได้ |
| `stands.zones` (JSONB) | `stand.zones` | normalize เป็นตาราง |
| `props` | `stand.props` | เพิ่ม `hold_type` |
| `actions` | `stand.actions` | เหมือนเดิม |
| `sections` | `stand.songs` | เพิ่ม `song_group_id`, `show_code`, `theme_*`, `layout_id` |
| `frames` | `stand.frames` | เพิ่ม `pattern_id`, `grid_hash` |
| `action_tracks`/`action_clips` | `stand.action_tracks`/`stand.action_clips` | เหมือนเดิม |
| `lyric_clips` | `stand.lyric_clips` + `stand.lyric_lines` | แยก "บรรทัด" ออกจาก "คลิปเวลา" |
| `seat_rosters` | `stand.roster_members` + `stand.seat_assignments` | แยกคน/ที่นั่ง + history |
| `cheering_live` | `stand.live_state` | key ต่อ `(project, layout)` |
| `export_jobs` | `stand.export_jobs` | แยกตาราง |
| `audit_logs` | **ใช้ร่วม** (system) | ไม่ใช่ข้อมูลโดเมน |

รายละเอียด/cutover อยู่ใน `IMPORT-AND-MIGRATION.md`

---

## 13. Validation rules (สรุปให้ service ใช้ร่วมกัน)

1. grid: array ยาว `rows*cols`; ค่าเป็น `null` หรือ prop id ที่ `deleted_at IS NULL` ของ project; dual → grid_l/grid_r
2. frame: `pattern_id` + grid_* ห้ามมีพร้อมกัน; `lyric_line` ต้องมีจริง; `beats` 1–128
3. pattern: geometry ตรงกับ layout ตอน attach; hash คำนวณจาก canonical JSON (เรียง key, no whitespace)
4. seats: อยู่ใน bounds, ไม่ใช่ blocked seat, 1 active/ที่นั่ง, 1 active/คน; `roster_member.project_id` ต้องตรงกับ `layout.project_id`
5. target individual: seats อยู่ใน bounds; zone ต้องเป็น layout ของ song; `action.project_id` ต้องตรงกับ `song.project_id`
6. song publish: มีอย่างน้อย 1 คิว, ไม่มี `CompiledIssue` ที่ `severity == "error"`, `bpm` 40–240; unique constraint คือ `(project_id, code)` เท่านั้น (`title` และ `show_code` ซ้ำได้/นำกลับมาใช้ใหม่ได้); ความไม่ลงตัวของห้องเป็น non-blocking `BAR_ALIGNMENT_WARNING`
7. live (Studio v1, ADR-018): `song_id` ต้องเป็นเพลงของ `layout_id` เดียวกัน (`song.layout_id == layout.id`), ไม่ถูกลบ, มี `release` เผยแพร่แล้ว, และ `release->>'release_id' == expected_release_id` (project-wide `choreography` ที่ `layout_id IS NULL` ถูก defer ใน Live v1)
8. import: legacy bundle ต้องครบ 10 แถวต่อเฟรม, row 10→1, col A–O, cell 1 ตัวอักษรใน palette
9. roster: whitelist 9 คีย์; `fullname = title + first_name + ' ' + last_name`; `student_number` 1–99
10. pattern attach: `rows/cols/slot_mode` ตรงกับ layout และ resolved grid ผ่าน validation
