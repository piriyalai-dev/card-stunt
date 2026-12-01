# API-SPEC — `/api/v1/stand/*`

> **ระบบเดียว**: ใช้ FastAPI app เดิม, auth/JWT เดิม, connection pool เดิม, rate limiter เดิม
> **namespace แยก**: `/api/v1/stand` (ลงทะเบียน `stand_router` ใน `main.py`)
> **เจ้าของนิยาม endpoint/error**: ไฟล์นี้เท่านั้น

---

## 1. Conventions

| หัวข้อ | กติกา |
|---|---|
| Base path | `/api/v1/stand` |
| Auth | `Authorization: Bearer <access>` เดิม หรือ refresh cookie เดิม — ไม่มี login ใหม่ |
| Content | JSON UTF-8; upload ใช้ `multipart/form-data` |
| Time | ทุก `*_at` เป็น ISO-8601 UTC; `start_ms`/`duration_ms` เป็นจำนวนเต็ม ms |
| id | จำนวนเต็ม (BIGSERIAL) |
| ตัวเลขบีต | `beats` 1–128; `bpm` 40–240 |
| Pagination | `?limit=` (default 50, max 200) + `?cursor=` (opaque, id-based) |
| Version/ETag | `stand.projects.version`; viewer cues ตอบ `ETag` + รองรับ `If-None-Match` (304) |
| Optimistic | PATCH ที่แก้ song/frame ส่ง `If-Match` เป็น version ของ song (optional); 409 ถ้าไม่ตรง |
| Error | `HTTPException(status, detail={"code": "ERR-STAND-...", "message": "..."})` |
| Audit | ทุก mutation เขียน `public.audit_logs` ผ่าน `AuditLogger` (entity_type `stand.*`) |
| OpenAPI | เปิดเฉพาะ dev; prod ปิด `/docs`/`/openapi.json` ตามเดิม |

> รูปแบบ error: `{ "detail": { "code": "ERR-STAND-PATTERN-IN-USE", "message": "แพทเทิร์นนี้ถูกใช้ใน 5 เฟรม" } }`

---

## 2. Auth & permission

### 2.1 หลัก

- ใช้ `get_current_user` เดิม → ได้ `user_id`, role ระบบ
- **Membership ระดับโปรเจกต์** จาก `stand.members(project_id, user_id, role)`
- Pixel role `admin` (system admin) bypass membership ทุก endpoint ของ stand
- Student viewer ไม่ใช้ permission — ตรวจ `stand.roster_members.user_id`/`student_code` + lifecycle

### 2.2 Permission catalogue (`backend/config/stand_roles.json`)

| permission | head | designer | staff | student |
|---|:--:|:--:|:--:|:--:|
| `STAND_VIEW` | ✅ | ✅ | ✅ | — |
| `STAND_DESIGN` | ✅ | ✅ | — | — |
| `STAND_ROSTER` | ✅ | ✅ | — | — |
| `STAND_LIVE` | ✅ | — | ✅ | — |
| `STAND_EXPORT` | ✅ | ✅ | ✅ | — |
| `STAND_ADMIN` | ✅ | — | — | — |

> `STAND_ADMIN` = ตั้งค่าโปรเจกต์, lifecycle, สมาชิก, import, ลบ; system admin ทำได้ทั้งหมด

### 2.3 การตรวจ

```
require_project_permission(conn, user_id, project_id, perm):
  if system_admin(user_id): return
  role = SELECT role FROM stand.members WHERE project_id=$1 AND user_id=$2
  if role and perm in ROLE_PERMS[role]: return
  raise 403 ERR-STAND-FORBIDDEN
```

---

## 3. Error codes

| code | HTTP | ความหมาย |
|---|---|---|
| `ERR-STAND-PROJECT-NOT-FOUND` | 404 | |
| `ERR-STAND-LAYOUT-NOT-FOUND` | 404 | |
| `ERR-STAND-SONG-NOT-FOUND` | 404 | |
| `ERR-STAND-FRAME-NOT-FOUND` | 404 | |
| `ERR-STAND-PATTERN-NOT-FOUND` | 404 | |
| `ERR-STAND-MEMBER-NOT-FOUND` | 404 | |
| `ERR-STAND-SEAT-NOT-FOUND` | 404 | ไม่มี assignment ที่ active |
| `ERR-STAND-FORBIDDEN` | 403 | ไม่มีสิทธิ์/ไม่ใช่สมาชิก |
| `ERR-STAND-VIEWER-CLOSED` | 403 | lifecycle `preparation`/`lockdown` |
| `ERR-STAND-VIEWER-WINDOW` | 403 | อยู่นอก `viewer_access_start/end` |
| `ERR-STAND-SONG-NOT-PUBLISHED` | 403 | ขอ song ที่ยังไม่ published |
| `ERR-STAND-SEAT-OCCUPIED` | 409 | ที่นั่งมีคนอยู่ (ต้องใช้ swap) |
| `ERR-STAND-MEMBER-SEATED` | 409 | คนนี้มีที่นั่งแล้ว (ต้องย้าย/swap) |
| `ERR-STAND-SEAT-BLOCKED` | 422 | ที่นั่งถูก block (บันได) |
| `ERR-STAND-GRID-INVALID` | 422 | ยาวไม่ตรง/ค่า prop ไม่ถูก |
| `ERR-STAND-PATTERN-GEOMETRY-MISMATCH` | 422 | rows/cols/slot_mode ไม่ตรง layout |
| `ERR-STAND-PATTERN-IN-USE` | 409 | ลบ pattern ที่ถูกใช้ |
| `ERR-STAND-PROP-IN-USE` | 409 | ลบ prop ที่ถูกใช้ (ต้องส่ง replacement) |
| `ERR-STAND-ACTION-IN-USE` | 409 | ลบ action ที่ถูกใช้ |
| `ERR-STAND-BEATS-INVALID` | 422 | beats/bpm นอกช่วง |
| `ERR-STAND-BEATS-NOT-MULTIPLE-OF-4` | 422 | publish แล้วยอดบีตไม่ลงตัว (ใช้ `force` ได้เฉพาะ head) |
| `ERR-STAND-CLIP-TARGET-INVALID` | 422 | zone/seat ไม่อยู่ใน layout |
| `ERR-STAND-LIVE-INVALID` | 422 | song/frame ไม่ตรง layout/เพลง |
| `ERR-STAND-LIFECYCLE-TRANSITION` | 422 | เปลี่ยน lifecycle ผิดกติกา |
| `ERR-STAND-VERSION-CONFLICT` | 409 | `If-Match` ไม่ตรง |
| `ERR-STAND-IMPORT-INVALID` | 422 | dry-run พบ error (ไม่ commit) |
| `ERR-STAND-IMPORT-STATE` | 409 | commit batch ที่ยังไม่ validated/ซ้ำ |
| `ERR-STAND-EXPORT-FAILED` | 500 | worker ล้มเหลว |
| `ERR-STAND-RATE-LIMITED` | 429 | |

---

## 4. Resource catalogue

> ทุก endpoint ต้อง auth · permission ระบุในคอลัมน์ · `{id}` = project/layout/song/frame/… ตาม prefix

### 4.1 Projects & members

| Method | Path | Permission | หมายเหตุ |
|---|---|---|---|
| GET | `/projects` | — (self) | โปรเจกต์ที่ฉันเป็นสมาชิก; system admin เห็นทั้งหมด |
| POST | `/projects` | — (self) | สร้างใหม่ ผู้สร้างกลายเป็น `head` |
| GET | `/projects/{id}` | STAND_VIEW | |
| PATCH | `/projects/{id}` | STAND_ADMIN | name/color/academic_year/celebration/watermark/window/lifecycle |
| DELETE | `/projects/{id}` | STAND_ADMIN | soft delete |
| GET | `/projects/{id}/members` | STAND_VIEW | |
| POST | `/projects/{id}/members` | STAND_ADMIN | `{user_id, role}` |
| PATCH | `/projects/{id}/members/{userId}` | STAND_ADMIN | เปลี่ยน role |
| DELETE | `/projects/{id}/members/{userId}` | STAND_ADMIN | |

**Lifecycle transition rules** (ERR-STAND-LIFECYCLE-TRANSITION):
`preparation → rehearsal → lockdown → showcase` และ `lockdown → rehearsal` (ย้อนได้), `showcase → rehearsal` (head เท่านั้น)
ทุกครั้ง audit + bump version; `showcase` ตั้ง project เป็น read-only สำหรับ designer (head bypass ด้วย `force`)

### 4.2 Layouts & zones

| Method | Path | Permission | หมายเหตุ |
|---|---|---|---|
| GET | `/projects/{id}/layouts` | STAND_VIEW | |
| POST | `/projects/{id}/layouts` | STAND_DESIGN | `{name, rows, cols, ...}` |
| GET | `/layouts/{id}` | STAND_VIEW | |
| PATCH | `/layouts/{id}` | STAND_DESIGN | ชื่อ/ทิศทาง/ป้าย/aspect |
| DELETE | `/layouts/{id}` | STAND_DESIGN | 409 ถ้ามี song/assignment |
| POST | `/layouts/{id}/resize` | STAND_DESIGN | `{rows, cols}` — ห้ามเล็กกว่าขอบเขตที่มีคน/โซน/blocked และต้องไม่ทำให้ frames/pattern geometry ผิด (409) |
| PATCH | `/layouts/{id}/blocked-seats` | STAND_DESIGN | `{seats:[{row,col}]}` |
| GET | `/layouts/{id}/zones` | STAND_VIEW | |
| POST | `/layouts/{id}/zones` | STAND_DESIGN | `{name, cells, color_hex?}` |
| PATCH | `/zones/{id}` | STAND_DESIGN | |
| DELETE | `/zones/{id}` | STAND_DESIGN | 409 ถ้ามี action clip อ้างโซนนี้ |

### 4.3 Props & actions

| Method | Path | Permission | หมายเหตุ |
|---|---|---|---|
| GET | `/projects/{id}/props` | STAND_VIEW | |
| POST | `/projects/{id}/props` | STAND_DESIGN | `{name, short?, color_hex?, icon?, kind, hold_type, is_default?}` |
| PATCH | `/props/{id}` | STAND_DESIGN | |
| DELETE | `/props/{id}` | STAND_DESIGN | body `{replacement_prop_id?}`; ถ้าใช้อยู่ต้องส่ง replacement |
| GET | `/projects/{id}/actions` | STAND_VIEW | |
| POST | `/projects/{id}/actions` | STAND_DESIGN | `{name, icon?, description?}` |
| PATCH | `/actions/{id}` | STAND_DESIGN | |
| DELETE | `/actions/{id}` | STAND_DESIGN | 409 ถ้าใช้อยู่ |

### 4.4 Songs (ใบเพลง) & audio

| Method | Path | Permission | หมายเหตุ |
|---|---|---|---|
| GET | `/projects/{id}/songs` | STAND_VIEW | join สรุป frames/time; `?layout_id=` |
| POST | `/projects/{id}/songs` | STAND_DESIGN | `{code, title, kind, layout_id?, bpm?, default_beats?, slot_mode?, song_group_id?}` |
| GET | `/songs/{id}` | STAND_VIEW | รวม timing summary |
| PATCH | `/songs/{id}` | STAND_DESIGN | status/bpm/beats/title/...; publish มี validation |
| DELETE | `/songs/{id}` | STAND_DESIGN | soft delete |
| PATCH | `/projects/{id}/songs/reorder` | STAND_DESIGN | `{song_ids:[...]}` |
| GET | `/songs/{id}/timing` | STAND_VIEW | frames + `start_ms`/`duration_ms`/ยอดรวม |
| POST | `/songs/{id}/audio` | STAND_DESIGN | multipart; ≤ 30 MB; mp3/wav/m4a |
| GET | `/songs/{id}/audio-url` | STAND_VIEW | signed URL (TTL 15 นาที) |
| POST | `/songs/{id}/video` | STAND_DESIGN | multipart คลิปสาธิต (optional; mp4/webm ≤ 100 MB) |
| GET | `/songs/{id}/video-url` | STAND_VIEW | signed URL (TTL 15 นาที) |
| POST | `/songs/{id}/duplicate` | STAND_DESIGN | duplicate song + frames (ใหม่) |

**Publish validation** (`PATCH /songs/{id}` เปลี่ยน `status` เป็น `published`/`staff`):
- `bpm` 40–240, `beats` 1–128, frames ต่อเนื่อง
- `SUM(effective_beats) % 4 == 0` (ถ้าไม่ผ่าน: 422; head ส่ง `{"force": true}` ได้ + audit)
- layout geometry/square ครบ (frames อ้าง pattern ที่ rows/cols ตรง)

### 4.5 Frames & grid

| Method | Path | Permission | หมายเหตุ |
|---|---|---|---|
| GET | `/songs/{id}/frames` | STAND_VIEW | list + resolved hash + pattern usage |
| POST | `/songs/{id}/frames` | STAND_DESIGN | `{order_index, name?, cue?, beats?, pattern_id?, grid_*?}` |
| PATCH | `/songs/{id}/frames/reorder` | STAND_DESIGN | `{frame_ids:[...]}` |
| POST | `/songs/{id}/frames/import` | STAND_DESIGN | CSV subset: `frame_no,name,cue,insight,beats,lyric_line` |
| GET | `/frames/{id}` | STAND_VIEW | |
| PATCH | `/frames/{id}` | STAND_DESIGN | name/cue/insight/beats/lyric_*/pattern_id; attach ตรวจ geometry |
| DELETE | `/frames/{id}` | STAND_DESIGN | |
| GET | `/frames/{id}/grid` | STAND_VIEW | resolved grids + pattern/own metadata |
| PUT | `/frames/{id}/grid` | STAND_DESIGN | `{slot_mode, grid_data?|grid_l?/grid_r?}`; auto-detach ถ้า pattern_id ไม่ null |
| POST | `/frames/{id}/detach-pattern` | STAND_DESIGN | copy resolved grid → own grid, `pattern_id=NULL` |
| POST | `/frames/{id}/duplicate` | STAND_DESIGN | clone + แทรกถัดไป |
| POST | `/frames/{id}/promote-to-pattern` | STAND_DESIGN | สร้าง pattern ใหม่จากผังเฟรม (optional) |

### 4.6 Patterns

| Method | Path | Permission | หมายเหตุ |
|---|---|---|---|
| GET | `/projects/{id}/patterns` | STAND_VIEW | + `usage_count` (×N) + content_hash |
| POST | `/projects/{id}/patterns` | STAND_DESIGN | `{name, code?, rows, cols, slot_mode, grid_*}` |
| GET | `/patterns/{id}` | STAND_VIEW | |
| PATCH | `/patterns/{id}` | STAND_DESIGN | name/code/notes |
| PUT | `/patterns/{id}/grid` | STAND_DESIGN | แทนผังทั้งก้อน (bump version) |
| DELETE | `/patterns/{id}` | STAND_DESIGN | 409 ถ้าใช้อยู่ |
| POST | `/patterns/{id}/duplicate` | STAND_DESIGN | |
| GET | `/patterns/{id}/usage` | STAND_VIEW | `{count, frames:[{id,song_id,order_index}]}` |
| GET | `/projects/{id}/patterns/duplicates` | STAND_VIEW | group by `content_hash` (สำหรับซ่อนซ้ำ) |

### 4.7 Action tracks, clips, lyrics

| Method | Path | Permission | หมายเหตุ |
|---|---|---|---|
| GET | `/songs/{id}/tracks` | STAND_VIEW | |
| POST | `/songs/{id}/tracks` | STAND_DESIGN | `{name, order_index}` |
| PATCH | `/tracks/{id}` | STAND_DESIGN | |
| DELETE | `/tracks/{id}` | STAND_DESIGN | CASCADE clips |
| GET | `/tracks/{id}/clips` | STAND_VIEW | |
| POST | `/tracks/{id}/clips` | STAND_DESIGN | `{action_id, target_type, target, start_ms, duration_ms}` |
| PATCH | `/clips/{id}` | STAND_DESIGN | |
| DELETE | `/clips/{id}` | STAND_DESIGN | |
| GET | `/songs/{id}/lyrics/lines` | STAND_VIEW | |
| PUT | `/songs/{id}/lyrics/lines` | STAND_DESIGN | replace ทั้งชุด `{lines:[{line_no,text}]}` |
| GET | `/songs/{id}/lyrics/clips` | STAND_VIEW | |
| POST | `/songs/{id}/lyrics/clips` | STAND_DESIGN | `{start_ms,duration_ms,text,kind}` |
| PATCH | `/lyrics/clips/{id}` | STAND_DESIGN | |
| DELETE | `/lyrics/clips/{id}` | STAND_DESIGN | |

### 4.8 Roster & seats

| Method | Path | Permission | หมายเหตุ |
|---|---|---|---|
| GET | `/projects/{id}/roster` | STAND_VIEW | `?layout_id=` + assignment ปัจจุบัน |
| POST | `/projects/{id}/roster` | STAND_ROSTER | สร้างสมาชิก (whitelist 9 คีย์) |
| PATCH | `/roster-members/{id}` | STAND_ROSTER | |
| DELETE | `/roster-members/{id}` | STAND_ROSTER | ปิด assignment active ก่อน soft delete |
| POST | `/projects/{id}/roster/import` | STAND_ROSTER | xlsx/csv/json (roster อย่างเดียว) |
| GET | `/layouts/{id}/seats` | STAND_VIEW | `{blocked:[], assignments:[...]}` |
| PUT | `/layouts/{id}/seats/{row}/{col}` | STAND_ROSTER | `{roster_member_id, reason?}` — ถ้าที่นั่ง/คนไม่ว่าง → 409 (ต้องใช้ swap) |
| DELETE | `/layouts/{id}/seats/{row}/{col}` | STAND_ROSTER | `{reason?}` — ปิด assignment (unassign) |
| POST | `/layouts/{id}/swaps/preview` | STAND_ROSTER | `{moves:[{member_id?, from?:{row,col}, to:{row,col}}]}` → ผลลัพธ์ก่อน commit |
| POST | `/layouts/{id}/swaps` | STAND_ROSTER | commit เดียว → `{swap_batch_id}` |
| GET | `/layouts/{id}/swaps` | STAND_VIEW | ประวัติ (paginated) |
| GET | `/roster-members/{id}/seats/history` | STAND_VIEW | ประวัติที่นั่งของคน |

**กติกา swap:**
- ทุก move ต้องได้ 1:1 หลัง commit (ไม่ชน partial unique)
- `from` ไม่ระบุ = ย้ายคนจากที่นั่งปัจจุบันไป `to`
- เก็บบันทึกใน `swap_batches` + ปิด/เปิด `seat_assignments` ใน transaction เดียว
- preview ต้องคืน conflict list (occupied/blocked/duplicate)

### 4.9 Live & SSE

| Method | Path | Permission | หมายเหตุ |
|---|---|---|---|
| GET | `/projects/{id}/layouts/{layoutId}/live` | STAND_VIEW | สถานะปัจจุบัน |
| PUT | `/projects/{id}/layouts/{layoutId}/live` | STAND_LIVE | `{song_id, frame_index, is_active}` |
| GET | `/projects/{id}/layouts/{layoutId}/live/stream` | STAND_VIEW | SSE (staff ดู) |
| — | ดู viewer SSE ที่ §4.13 | student | `/viewer/projects/{slug}/live` |

**SSE event:** `event: live`, `data: {"song_id":..,"frame_index":..,"is_active":..,"updated_at":"..."}` ทุกครั้งที่เปลี่ยน; ส่ง snapshot แรกทันทีตอน connect; heartbeat ทุก 20s

### 4.10 Analytics & gallery

| Method | Path | Permission | หมายเหตุ |
|---|---|---|---|
| GET | `/projects/{id}/analytics` | STAND_VIEW | `?layout_id=` — inventory/packing/swaps/heatmap/readiness |
| GET | `/projects/{id}/gallery` | STAND_VIEW | `?layout_id=&song_id=&only_colored=1&hide_duplicates=1` |
| GET | `/projects/{id}/readiness` | STAND_VIEW | สัดส่วนนักเรียนที่เปิด viewer/ล่าสุด (จาก audit) |

`analytics` คืน (ดูสูตรใน `DATA-MODEL.md` §10):
```json
{
  "inventory": [{"prop_id":1,"name":"ถุงมือเขียว","quantity":150,"unit":"pair","buffer_pct":10}],
  "packing": [{"seat":{"row":0,"col":0,"label":"A1"},"member":{...},"items":[...]}],
  "impossible_swaps": [{"seat":{"row":3,"col":5},"from_prop_id":2,"to_prop_id":7,"gap_ms":800}],
  "heatmap": [{"row":0,"col":0,"changes":42}],
  "readiness": {"total":150,"opened":120,"pct":80.0}
}
```

### 4.11 Exports

| Method | Path | Permission | หมายเหตุ |
|---|---|---|---|
| GET | `/projects/{id}/exports` | STAND_VIEW | job list (paginated) |
| POST | `/projects/{id}/exports` | STAND_EXPORT | `{kind, format, layout_id?, scope}` → queued job |
| GET | `/exports/{jobId}` | STAND_VIEW | status |
| GET | `/exports/{jobId}/download` | STAND_EXPORT | 302/signed URL (TTL 15 นาที) |
| DELETE | `/exports/{jobId}` | STAND_EXPORT | ลบไฟล์ + job |

`kind`: `storyboard`/`inventory`/`packing`/`badge`/`songsheet` — รายละเอียด `EXPORTS.md`
ข้อจำกัด: 1 export job ที่ `running` ต่อ project (queue); ไฟล์สูงสุด 200 MB

### 4.12 Imports

| Method | Path | Permission | หมายเหตุ |
|---|---|---|---|
| POST | `/projects/{id}/imports/dry-run` | STAND_ADMIN | multipart zip/files หรือ JSON `{sheets:{name:csv_text}}` |
| GET | `/imports/{batchId}` | STAND_ADMIN | report รายแถว (paginated) |
| POST | `/imports/{batchId}/commit` | STAND_ADMIN | ต้อง `status='validated'` |
| GET | `/projects/{id}/imports` | STAND_ADMIN | ประวัติ |

`published_sheet`: เบราว์เซอร์ดึง CSV จาก Google Sheets แล้วส่งเป็น `sheets` ใน JSON (server ไม่ fetch URL — ADR-006)
รายละเอียด mapping/validation: `IMPORT-AND-MIGRATION.md`

### 4.13 Viewer (student)

| Method | Path | Auth | หมายเหตุ |
|---|---|---|---|
| GET | `/viewer/projects` | student | งานที่ฉันมีชื่อใน roster/สมาชิก |
| GET | `/viewer/projects/{slug}/meta` | student | ชื่อ/สี/lifecycle (ไม่รวมข้อมูลภายใน) |
| GET | `/viewer/projects/{slug}/me` | student | ที่นั่ง + layout + เพื่อนซ้าย/ขวา (สีเท่านั้น) |
| GET | `/viewer/projects/{slug}/cues` | student | published songs, seat-scoped, ETag |
| GET | `/viewer/projects/{slug}/songs/{songId}/audio-url` | student | signed URL เฉพาะ song ที่ published + ฉันเป็นสมาชิก |
| GET | `/viewer/projects/{slug}/songs/{songId}/video-url` | student | signed URL (ถ้ามีวิดีโอ) |
| GET | `/viewer/projects/{slug}/live` | student | SSE |
| GET | `/viewer/projects/{slug}/showcase` | student | เฉพาะ lifecycle `showcase` — gallery/cinema |

**ลำดับการตรวจ viewer:** auth → membership → lifecycle/window → song status → seat match

---

## 5. Viewer anti-leak contract

`GET /viewer/projects/{slug}/cues` **ต้องไม่มี**:
- ผังเต็มของ layout (grid ทุกที่นั่ง)
- รายชื่อนักเรียน/roster ทั้งหมด
- ข้อมูลที่นั่งอื่นนอกจากเพื่อนติดซ้าย/ขวา (และห้ามมีชื่อเพื่อน — คืนเฉพาะสี/รหัสอุปกรณ์)
- ข้อมูล `songs` ที่ไม่ published
- `audio_path`/path ภายใน — ใช้ signed URL เท่านั้น
- ข้อมูล export/import/audit

**payload ต่อเฟรม (ตัวอย่าง):**
```json
{
  "song_id": 12, "code": "3.6", "frame_index": 5, "beats": 8, "start_ms": 24000,
  "name": "พิริ (พนมมือ) / ยาลัย (ตี)", "cue": "พิริ|ยาลัย",
  "lyric": {"line_no": 4, "text": "พิริยาลัย", "highlight": "พิริ"},
  "count": "12345678", "drum_cue": "ตึง ตึง ตึง 4",
  "changed": true,
  "own": {"slot": "pair", "left": {"prop_id": 3, "name": "ถุงมือเขียว", "color_hex": "#00ff00"}, "right": null},
  "actions": [{"name": "ยกสูง", "start_ms": 0, "duration_ms": 2000}],
  "neighbors": {"left": {"seat_label": "F07", "color_hex": "#ff0000"}, "right": {"seat_label": "H07", "color_hex": "#ffffff"}}
}
```

- `own.slot` = `single` | `pair`; ถ้า dual ต้อง mirror ตามมุมนักเรียน (perspective flip) แล้วระบุ `left`/`right` จากมุมของเด็ก
- `changed` = true เมื่อผัง/ท่าของเฟรมนี้ต่างจากเฟรมก่อนหน้าของเพลงเดียวกัน
- ถ้าก่อนหน้าไม่มีเฟรม (เฟรมแรก) → `changed = false`
- `neighbors` มีเฉพาะสี ไม่มีชื่อ
- `GET /viewer/projects/{slug}/me` คืน `seat`, `layout`, `gear` (union ของ prop ที่ที่นั่งต้องใช้ตลอดโชว์ + ฝั่งมือ) และ `project.version`
- ทุก payload ของ viewer มี `version`/`updated_at` ของ project/song เพื่อให้ client เทียบกับค่าที่เห็นล่าสุดแล้วแสดง "What's changed" (เก็บ last-seen ใน localStorage)

---

## 6. Rate limits / caching / media

| หมวด | กติกา |
|---|---|
| Mutations | 60 req/min/user/project (ใช้ `core/ratelimit.py`) |
| Viewer reads | 120 req/min/user |
| SSE | 1 connection/นาที/user/event (reconnect ตาม contract) |
| Admin GET | `ETag` + `Cache-Control: private, no-cache` |
| Viewer cues | `ETag` + `Cache-Control: private, max-age=0, must-revalidate`; client cache ได้ (offline) |
| Audio URL | HMAC signed, TTL 15 นาที (`core/media.py`) |
| Export download | HMAC signed, TTL 15 นาที |
| Upload | audio ≤ 30 MB; import zip ≤ 20 MB |

---

## 7. Versioning & deprecation

- v1 = `/api/v1/stand` — ห้ามเปลี่ยน path/shape แบบ breaking ภายใน v1
- เพิ่ม field = allowed (additive); viewer client ต้อง ignore field แปลกปลอม
- ลบ/เปลี่ยน field = `/api/v2/stand` + maintain v1 ช่วงเปลี่ยน
- ทุก endpoint ใหม่ต้องมีอย่างน้อย 1 UI consumer หรือระบุ "API-only" ใน `UI-SPEC.md`

---

## 8. Endpoint ↔ UI consumer (ย่อ)

| กลุ่ม endpoint | UI หลัก |
|---|---|
| projects/members/layouts/zones/props/actions | Stand Settings (ของ stand เอง) + Studio |
| songs/frames/patterns/tracks/lyrics | ใบเพลง + Studio |
| roster/seat-assignments/swaps | ป้ายประจำตัว/Roster + Stand tab |
| live/stream | แสตน (โหมดคุม) + Conductor |
| analytics/gallery | วิเคราะห์ + แกลเลอรี |
| exports | วิเคราะห์/แกลเลอรี/ป้าย |
| imports | Stand Settings |
| viewer/* | `/stand/e/:slug` (3 แท็บ) |
