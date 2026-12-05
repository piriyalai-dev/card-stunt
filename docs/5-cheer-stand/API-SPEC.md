# API-SPEC — `/api/v1/stand/*`

> **ระบบเดียว**: ใช้ FastAPI app เดิม, auth/JWT เดิม, connection pool เดิม, rate limiter เดิม
> **namespace แยก**: `/api/v1/stand` (ลงทะเบียน `stand_router` ใน `main.py`)
> **เจ้าของนิยาม endpoint/error**: ไฟล์นี้เท่านั้น
> **เครื่องหมายสถานะ:** `✅ Implemented` (มีในโค้ดปัจจุบัน `feat/stand-rehearsal`) · `📋 Accepted (Phase N)` (อนุมัติใน Plan V2.1 รอลงมือทำ) · `⏸️ Deferred` · `🔁 Superseded`

---

## 1. Conventions

| หัวข้อ | กติกา |
|---|---|
| Base path | `/api/v1/stand` |
| Auth | `Authorization: Bearer <access>` เดิม หรือ refresh cookie เดิม — ไม่มี login ใหม่ |
| Content | JSON UTF-8; upload ใช้ `multipart/form-data` |
| Time | ทุก `*_at` เป็น ISO-8601 UTC; `start_ms`/`duration_ms` เป็นจำนวนเต็ม ms |
| id | จำนวนเต็ม (BIGSERIAL) |
| ตัวเลขบีต | `beats` 1–128 (ระดับเฟรม); `count_in_beats` 0–64; `bpm` 40–240; `total_beats <= 4,096` ([TIMELINE-SPEC.md](TIMELINE-SPEC.md)) |
| ขนาด Request Body จริง | NLE request `<= 2 MiB` (`2,097,152` bytes) ตาม TIMELINE-SPEC §7.2. Legacy SongEdit, Green import และ legacy writes ใช้ ingress ceiling ที่ตั้งไว้เดิม (`MAX_REQUEST_BODY_MB`, default `20 MiB`). นับ bytes จริงรวม chunked. Shared `PUT .../songs/{song}` รับได้ถึง legacy ceiling เพื่อจำแนก payload แล้วบังคับเพดาน NLE เมื่อมี `timeline != null` ก่อน compile. เกินเพดานของเส้นทางคืน `413`. |
| Pagination | `?limit=` (default 50, max 200) + `?cursor=` (opaque, id-based) |
| Version/ETag | `stand.projects.version`; viewer cues เดิมระบุ `ETag` · `/review/{slug}` ใช้ `Cache-Control: private, no-store` (`✅ Implemented`) |
| Optimistic (OCC) & Lock Order | ใช้ project → layout → song/live ตาม §2.3. ตรวจ version ของ resource และ live tokens ตาม endpoint. สำหรับ v1 publish ตรวจ revisions ที่ใช้ preview ตาม §4.14. Version conflict คืน `409`. |
| Validation | แยก Hard Validation `422` (ปฏิเสธการบันทึก) ออกจาก Recoverable `CompiledIssue` (บันทึกเป็น Draft ได้ แต่บล็อก `publish` ด้วย `422 ERR-STAND-PUBLISH-BLOCKED`) |
| Response filtering | ทุก Endpoint (ยกเว้น download/204) ต้องระบุ `response_model=` ชัดเจนตาม `docs/rules/backend.md` (`📋 Phase 1` อัปเดตใน `rehearsal_router.py`) |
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

| permission | head | designer | staff | student | สถานะ |
|---|:--:|:--:|:--:|:--:|---|
| `STAND_VIEW` | ✅ | ✅ | ✅ | — | `✅ Implemented` |
| `STAND_DESIGN` | ✅ | ✅ | — | — | `✅ Implemented` |
| `STAND_ROSTER` | ✅ | ✅ | — | — | `✅ Implemented` |
| `STAND_LIVE` | ✅ | 📋 (Phase 1) | ✅ | — | `✅ Implemented` (`head`/`staff`) · `📋 Phase 1` เพิ่มให้ `designer` |
| `STAND_EXPORT` | ✅ | ✅ | ✅ | — | `✅ Implemented` |
| `STAND_ADMIN` | ✅ | — | — | — | `✅ Implemented` |
| `STAND_REHEARSAL_EDIT` | ✅ | ✅ | ✅ | — | `✅ Implemented` (`030`) |

> `STAND_ADMIN` = ตั้งค่าโปรเจกต์, lifecycle, สมาชิก, import, ลบ; system admin ทำได้ทั้งหมด
> **Object-level RBAC & Unified Role × Lifecycle Write Matrix (`📋 Phase 1`, ADR-018):**
> ทุก endpoint ต้องตรวจ ownership chain จาก resource จริงจนถึง active project. Mutation ใช้ shared project write authorization ตาม §2.3 ทั้งใน `_workspace()` และ service ที่รับ project/resource โดยตรง.
>
> | กลุ่ม Mutation | `preparation` | `rehearsal` | `lockdown` | `showcase` |
> |---|---|---|---|---|
> | แก้ไขเนื้อหา/อุปกรณ์/เพลง/แพทเทิร์น/เผยแพร่/`overview`/`import-green` (`STAND_REHEARSAL_EDIT`) | `head`, `designer`, `staff` | `head`, `designer`, `staff` | **`head`, `designer` เท่านั้น** (`staff` → `403`, audit) | **`head` / `system_admin` เท่านั้น** (`403`, audit) |
> | จัดรายชื่อ/สลับที่นั่ง (`STAND_ROSTER`) | `head`, `designer` | `head`, `designer` | `head`, `designer` (audit) | `head` / `system_admin` เท่านั้น |
> | แก้ผัง/โซน/อุปกรณ์กลาง/ท่า (`STAND_DESIGN`) | `head`, `designer` | `head`, `designer` | `head`, `designer` (audit) | `head` / `system_admin` เท่านั้น |
> | คุมซ้อมสด (`STAND_LIVE`: `PUT /live`, `POST /live/heartbeat`) | `head`, `designer` (P1), `staff` | `head`, `designer` (P1), `staff` | `head`, `designer` (P1), `staff` | `head` / `system_admin` เท่านั้น |
> | ตั้งค่าโปรเจกต์/เปลี่ยน lifecycle/สมาชิก (`STAND_ADMIN`) | `head` | `head` | `head` | `head` (`showcase → rehearsal` เฉพาะ `head`) |

### 2.3 การตรวจ

- **Read:** ใช้ permission check เดิมสำหรับ staff และ active-seat + lifecycle/window สำหรับ student ตาม §4.14/§5.
- **Write (Phase 1):** ใช้ shared project-scoped guard ใน Stand service. ใช้โดย `rehearsal_service.py` (เพลง/overview/import/equipment/roster/swap/pattern/live), `layouts_service.py` (รวม zones), `props_service.py`, `actions_service.py` และ `projects_service.py` (update/delete/lifecycle/members). การสร้างโปรเจกต์ยังใช้ eligibility เดิมก่อนมีแถวโปรเจกต์.
- เริ่ม transaction โดย resolve project จาก resource แล้วล็อกแถว active `stand.projects` ก่อน (write lock เช่น `FOR NO KEY UPDATE`), อ่าน role/lifecycle และตรวจ matrix หลังได้ lock. ถ้าต้องใช้ layout ให้ล็อก `stand.layouts` ต่อ ก่อน song/live/dependency rows. ตรวจ ownership/active state ซ้ำหลัง lock. Lifecycle และ member mutations ใช้ project lock เดียวกัน. ดังนั้น write ที่ได้ project lock ก่อน transition ตรวจตามสถานะก่อนเปลี่ยน ส่วน write ที่ได้หลัง transition ตรวจตามสถานะใหม่. ใช้ลำดับเดียวกันกับทุก write ที่ระบุเพื่อไม่จับ layout ก่อนแล้วรอ project. System admin bypass membership ตาม §2.1 และยังผ่าน object checks.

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
| `ERR-STAND-VERSION-CONFLICT` | 409 | `edit.version` / `If-Match` ไม่ตรง (เพลง/อุปกรณ์/แพทเทิร์นถูกแก้จากเครื่องอื่น) |
| `ERR-STAND-IMPORT-INVALID` | 422 | dry-run พบ error (ไม่ commit) หรือไฟล์นำเข้าแสตนเขียวไม่ถูกต้อง |
| `ERR-STAND-IMPORT-GEOMETRY` | 422 | `✅ Implemented` ผังขนาดไม่ตรงชุดนำเข้าแสตนเขียว |
| `ERR-STAND-IMPORT-STATE` | 409 | commit batch ที่ยังไม่ validated/ซ้ำ |
| `ERR-STAND-EXPORT-FAILED` | 500 | worker ล้มเหลว |
| `ERR-STAND-RATE-LIMITED` | 429 | |
| `ERR-STAND-PROJECT-SLUG-TAKEN` | 409 | `✅ Implemented` slug ซ้ำ |
| `ERR-STAND-MEMBER-EXISTS` / `ERR-STAND-LAST-HEAD` | 409 | `✅ Implemented` สมาชิกซ้ำ / ต้องเหลือ head อย่างน้อย 1 คน |
| `ERR-STAND-LAYOUT-INVALID` / `ERR-STAND-LAYOUT-NAME-TAKEN` | 422 / 409 | `✅ Implemented` ขนาดผังผิดกฎ / ชื่อผังซ้ำ |
| `ERR-STAND-LAYOUT-RESIZE` / `ERR-STAND-LAYOUT-BLOCKED` / `ERR-STAND-LAYOUT-IN-USE` | 409 | `✅ Implemented` (`📋 Phase 1` ขยายตรวจ `timeline_meta`) ย่อผัง/ปิดที่นั่ง/ลบผังที่ยังถูกใช้งาน |
| `ERR-STAND-ZONE-INVALID` / `ERR-STAND-ZONE-NAME-TAKEN` / `ERR-STAND-ZONE-IN-USE` | 422 / 409 / 409 | `✅ Implemented` (`📋 Phase 1` ขยายตรวจ `timeline_meta`) โซนไม่ถูกต้อง / ชื่อซ้ำ / โซนถูกใช้อยู่ |
| `ERR-STAND-PROP-NAME-TAKEN` / `ERR-STAND-PROP-INVALID` / `ERR-STAND-ACTION-NAME-TAKEN` | 409 / 422 / 409 | `✅ Implemented` |
| `ERR-STAND-REHEARSAL-INVALID` / `ERR-STAND-PUBLISH-BLOCKED` / `ERR-STAND-DUPLICATE-DRAFT` | 422 / 422 / 409 | `✅ Implemented` ข้อมูลซ้อมไม่ผ่านกฎ / มี issue บล็อกเผยแพร่ / สร้างร่างซ้ำด้วย `creation_key` |
| `ERR-STAND-SEAT-INVALID` / `ERR-STAND-ASSIGN-INVALID` / `ERR-STAND-SWAP-SAME` / `ERR-STAND-SWAP-EMPTY` / `ERR-STAND-ROSTER-IMPORT` | 422 | `✅ Implemented` ความผิดพลาดการผูก/สลับที่นั่งและนำเข้ารายชื่อ |
| `ERR-STAND-ORDER-CONFLICT` | 409 | `✅ Implemented` ลำดับเพลงเปลี่ยนก่อนบันทึก |
| `ERR-STAND-LIVE-SONG-ACTIVE` | 409 | `📋 Phase 1` (ADR-017) ห้ามเผยแพร่เพลงที่กำลังเปิดรันซ้อมสดอยู่ใน `stand.live_state` |
| `ERR-STAND-LIVE-CONTROLLED-BY-OTHER` | 409 | `📋 Phase 1` (ADR-017) มีผู้กำกับคนอื่นกำลังคุมซ้อมสดอยู่ (ต้องยืนยัน `takeover=True`) |
| `ERR-STAND-LIVE-SEQ-CONFLICT` | 409 | `📋 Phase 1` (ADR-017) `expected_seq` ไม่ตรงกับ `stand.live_state.seq` (คืนสถานะล่าสุดให้สลับเป็นโหมดดู) |
| `ERR-STAND-LIVE-RELEASE-MISMATCH` | 409 | `📋 Phase 1` (ADR-018) `expected_release_id` ใน `PUT /live` หรือ `POST /live/heartbeat` ไม่ตรงกับ `release_id` ปัจจุบันของเพลง (ต้องโหลดฉบับล่าสุดก่อนสั่งคิว) |
| `ERR-STAND-TIMELINE-UPGRADED` | 409 | `📋 Phase 1` (ADR-016, ADR-018) ปฏิเสธ Legacy `PUT` ที่ `timeline=None` เมื่อเพลงมี `timeline_meta.schema_version == 1` แล้ว (ไม่มี flag downgrade ใน v1) |
| `ERR-STAND-TIMELINE-LIMIT-EXCEEDED` | 422 | `📋 Phase 1` (ADR-018) เอกสารหรือปริมาณการขยายของ Compiler เกินเพดานใน `TIMELINE-SPEC.md` §7.2 |
| `ERR-STAND-LYRIC-LINE-IN-USE` | 422 | `PATCH .../meta` เปลี่ยน `lyrics` โดยไม่มี mapping ครบถ้วนหรือ mapping ไม่ถูกต้องตาม TIMELINE-SPEC §6 รวมกรณี reorder ที่จำนวนเท่าเดิม |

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

### 4.4 Songs (ใบเพลง) & audio — `⏸️ Deferred / Not Mounted in Studio v1`

> ⚠️ **Single Active Write Path (ADR-016, ADR-018):** กลุ่ม Endpoint §4.4–§4.8 ด้านล่างเป็นสเปก v1 เดิมที่ **ยังไม่ถูก mount** ใน `routers/stand/__init__.py` · เส้นทางเขียน/อ่านที่ใช้งานจริงทั้งหมดของระบบซ้อมและ Stand Studio Redesign อยู่ที่ **§4.14 (`rehearsal_router.py`)** เพียงชุดเดียว เพื่อไม่ให้เกิด competing write path และห้ามเขียนแก้ `stand.frames` โดยตรงสำหรับเพลง `TimelineSourceDoc v1`

| Method | Path | Permission | หมายเหตุ |
|---|---|---|---|
| GET | `/projects/{id}/songs` | STAND_VIEW | `⏸️ Deferred` (ใช้ `/layouts/{layout}/rehearsal` ใน §4.14) |
| POST | `/projects/{id}/songs` | STAND_DESIGN | `⏸️ Deferred` (ใช้ `PUT /layouts/{layout}/songs/0` ใน §4.14) |
| GET | `/songs/{id}` | STAND_VIEW | `⏸️ Deferred` |
| PATCH | `/songs/{id}` | STAND_DESIGN | `⏸️ Deferred` (ใช้ `PATCH /layouts/{layout}/songs/{song}/meta` และ `POST .../publish` ใน §4.14) |
| DELETE | `/songs/{id}` | STAND_DESIGN | `⏸️ Deferred` (ใช้ `DELETE /layouts/{layout}/songs/{song}` ใน §4.14) |
| PATCH | `/projects/{id}/songs/reorder` | STAND_DESIGN | `⏸️ Deferred` (ใช้ `PUT /layouts/{layout}/song-order` ใน §4.14) |
| GET | `/songs/{id}/timing` | STAND_VIEW | `⏸️ Deferred` |
| POST | `/songs/{id}/audio` | STAND_DESIGN | `⏸️ Deferred` (ADR-016) multipart; ≤ 30 MB; mp3/wav/m4a |
| GET | `/songs/{id}/audio-url` | STAND_VIEW | `⏸️ Deferred` (ADR-016) signed URL (TTL 15 นาที) |
| POST | `/songs/{id}/video` | STAND_DESIGN | `⏸️ Deferred` (ADR-016) multipart คลิปสาธิต (optional; mp4/webm ≤ 100 MB) |
| GET | `/songs/{id}/video-url` | STAND_VIEW | `⏸️ Deferred` (ADR-016) signed URL (TTL 15 นาที) |
| POST | `/songs/{id}/duplicate` | STAND_DESIGN | `⏸️ Deferred` |

### 4.5 Frames & grid — `⏸️ Deferred / Disabled for TimelineSourceDoc v1`

> ⚠️ ปิด direct per-frame write สำหรับเพลง `TimelineSourceDoc v1` (`stand.frames` เป็น Derived Output ทางเดียวจาก Compiler ตาม ADR-016)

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

### 4.6 Patterns (`024` live-ref) — `⏸️ Deferred / Not Mounted in Studio v1`

> Studio v1 ใช้ `GET/PUT /layouts/{layout}/patterns` (`stand.layouts.saved_patterns`, Copy-on-Apply Snapshot) ใน §4.14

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

### 4.7 Action tracks, clips, lyrics (`024`) — `⏸️ Deferred / Not Mounted in Studio v1`

> Studio v1 เก็บแทร็กท่าเสริมและคำร้องใน `TimelineSourceDoc v1` (`PUT /layouts/{layout}/songs/{song}` ใน §4.14)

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

### 4.8 Roster & seats (v1 project-level) — `⏸️ Deferred / Not Mounted in Studio v1`

> เส้นทางที่ใช้งานจริงอยู่ใน §4.14 (`assignment`, `swap-seats`, `swap-history`, `roster-import`)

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

### 4.9 Live Sync (Adaptive HTTP Polling — ADR-017, ADR-018)

> ⚠️ **Adaptive polling (ADR-017–019):** ใช้ HTTP ผ่าน `standApi` (`2s` active, latest-wins). ส่งเฉพาะตำแหน่งคิวของ release ที่เผยแพร่ใน layout เดียวกัน. Live writes ใช้ lock order §2.3 และเปิดหลัง activation invariant ใน ARCHITECTURE §10.

| Method | Path | Permission | สถานะ | หมายเหตุ |
|---|---|---|---|---|
| GET | `/layouts/{layout}/live` | STAND_VIEW | `✅ Implemented (P1)` | สถานะ `stand.live_state` ปัจจุบัน (ถ้ายังไม่มีแถวคืน `{is_active:false, is_stale:false, seq:0, song_id:null, release_id:null, frame_index:0, mode:"manual", controller_id:null}`) + `is_stale` (`> 120s`) + ชื่อผู้กำกับ |
| PUT | `/layouts/{layout}/live` | STAND_LIVE | `✅ Implemented (P1)` | `{song_id, expected_release_id, frame_index, is_active, mode, expected_seq, takeover?}`. ตรวจ `expected_seq` และ controller/takeover ทุก write. Start/cue/switch ต้องใช้ UUID ของ snapshot ที่จะรันและ index ในช่วง `0 <= frame_index < len(frames)`. Stop ใช้ UUID ของ live row ปัจจุบัน (null ได้เฉพาะ row ที่ยังว่าง) แล้วล้าง active/song/release. เมื่อสำเร็จเพิ่ม `seq`. Token ไม่ตรงใช้ `409` ตาม §3. |
| POST | `/layouts/{layout}/live/heartbeat` | STAND_LIVE | `✅ Implemented (P1)` | `{expected_seq, expected_release_id}` ทุก `30s`. ภายใต้ lock เดียวกันตรวจ `expected_seq == live_state.seq`, `expected_release_id == live_state.release_id == song.release.release_id`, active และ `updated_by == actor_id`. ถ้า token ผิดคืน `409` ตาม §3 โดยไม่เปลี่ยน heartbeat. สำเร็จอัปเดต `heartbeat_at` และคง `seq` เดิม. |
| GET | `/layouts/{layout}/songs/{song}/release` | STAND_VIEW | `✅ Implemented (P1)` | Read-only snapshot สำหรับ conductor (Phase 5). คืน `{layout_id, song_id, release_id, published_version, layout_meta, count_in_beats, timing_mode, sheet, frames}` จาก release เดียวกัน. `sheet.cues[i]` และ `frames[i]` ใช้ index เดียวกับ Live. ตรวจ ownership, active rows และ release ที่มี ID. ไม่มี release ที่ใช้ได้คืน `404 ERR-STAND-SONG-NOT-FOUND`. ห้ามประกอบจาก draft หรือใช้ ID ใน dashboard คู่กับ draft GET. `Cache-Control: private, no-store`. |
| GET | `/review/{slug}/live` | student (auth) | `✅ Implemented (P1)` | **⚠️ ต้องลงทะเบียน route ก่อน `/review/{slug}/{song:int}` เสมอ** · `?layout_id={id}` (optional): ถ้าระบุ ตรวจสิทธิ์ที่นั่ง active บนผังนั้น (`403` ถ้าไม่มีสิทธิ์) คืน `{layout_id, my_seat_key, is_active, is_stale, song_id, release_id, frame_index, seq}`; ถ้าไม่ระบุ คืน `{layouts: {<layout_id>: LivePollState}}` เฉพาะผังที่นักเรียนมีที่นั่ง active อยู่เท่านั้น (repeatable-read + lifecycle/window เดียวกับ `/review/{slug}`) |
| GET | `/projects/{id}/layouts/{layoutId}/live/stream` | STAND_VIEW | `🔁 Superseded` | ถูกแทนที่ด้วย Adaptive HTTP Polling ตาม ADR-017 |

### 4.10 Analytics & gallery (v1 project-level) — `⏸️ Deferred / Not Mounted in Studio v1`

> ฝั่ง Studio/Rehearsal ใช้ `/layouts/{layout}/rehearsal`, `/layouts/{layout}/row-sheet` และ `/layouts/{layout}/songs/{song}/seat-preview` ใน §4.14

| Method | Path | Permission | หมายเหตุ |
|---|---|---|---|
| GET | `/projects/{id}/analytics` | STAND_VIEW | `?layout_id=` — inventory/packing/swaps/heatmap/readiness |
| GET | `/projects/{id}/gallery` | STAND_VIEW | `?layout_id=&song_id=&only_colored=1&hide_duplicates=1` |
| GET | `/projects/{id}/readiness` | STAND_VIEW | สัดส่วนนักเรียนที่เปิด viewer/ล่าสุด (จาก audit) |

### 4.11 Exports (ARQ Worker) — `⏸️ Deferred / Post-Redesign`

| Method | Path | Permission | หมายเหตุ |
|---|---|---|---|
| GET | `/projects/{id}/exports` | STAND_VIEW | job list (paginated) |
| POST | `/projects/{id}/exports` | STAND_EXPORT | `{kind, format, layout_id?, scope}` → queued job |
| GET | `/exports/{jobId}` | STAND_VIEW | status |
| GET | `/exports/{jobId}/download` | STAND_EXPORT | 302/signed URL (TTL 15 นาที) |
| DELETE | `/exports/{jobId}` | STAND_EXPORT | ลบไฟล์ + job |

`kind`: `storyboard`/`inventory`/`packing`/`badge`/`songsheet` — รายละเอียด `EXPORTS.md` (ต้องปิด Finding #18 ก่อนเริ่มเฟส ARQ)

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

> **เส้นทางที่ใช้งานจริงปัจจุบัน:** ระบบซ้อมใช้ `GET /api/v1/stand/review/{slug}[/{song}]` (`✅ Implemented`, ดู §4.14) และ `GET /api/v1/stand/review/{slug}/live` (`✅ Implemented (P1)`) · ตาราง `/viewer/projects/*` ด้านล่างเป็นโครงสร้าง v1 เดิมที่เก็บไว้เป็นอ้างอิงสำหรับส่วน showcase/audio ในอนาคต (ส่วน `/viewer/projects/{slug}/live` SSE ถูก supersede โดย ADR-017)

| Method | Path | Auth | สถานะ | หมายเหตุ |
|---|---|---|---|---|
| GET | `/viewer/projects` | student | `⏸️ Deferred` | งานที่ฉันมีชื่อใน roster/สมาชิก |
| GET | `/viewer/projects/{slug}/meta` | student | `⏸️ Deferred` | ชื่อ/สี/lifecycle (ไม่รวมข้อมูลภายใน) |
| GET | `/viewer/projects/{slug}/me` | student | `⏸️ Deferred` | ที่นั่ง + layout + เพื่อนซ้าย/ขวา (สีเท่านั้น) |
| GET | `/viewer/projects/{slug}/cues` | student | `⏸️ Deferred` | published songs, seat-scoped (แทนที่ในรอบซ้อมด้วย `/review/{slug}`) |
| GET | `/viewer/projects/{slug}/songs/{songId}/audio-url` | student | `⏸️ Deferred` | (ADR-016) signed URL |
| GET | `/viewer/projects/{slug}/songs/{songId}/video-url` | student | `⏸️ Deferred` | (ADR-016) signed URL |
| GET | `/viewer/projects/{slug}/live` | student | `🔁 Superseded` | แทนที่ด้วย `GET /review/{slug}/live` (ADR-017) |
| GET | `/viewer/projects/{slug}/showcase` | student | `⏸️ Deferred` | เฉพาะ lifecycle `showcase` — gallery/cinema |

**ลำดับการตรวจ viewer:** auth → membership → lifecycle/window → song status → seat match

### 4.14 Rehearsal, Studio & Student Review (`rehearsal_router.py`) — **Active API Surface**

> **Backward-compatible wire contract (ADR-019):** ใส่ response models และตรวจ ownership/permission ตาม §2.3. ชื่อ field, รูปแบบ value, query/body และ status ฝั่ง 030 คงตามตารางและ compatibility contract ด้านล่าง ยกเว้น authorization ที่ Phase 1 ตั้งใจเข้มขึ้น.

| Method | Path | Permission | สถานะ | หมายเหตุ |
|---|---|---|---|---|
| GET | `/layouts/{layout}/rehearsal` | STAND_VIEW | `✅ Implemented (P1)` | คง `{equipment, version, songs, roster, zones}`. เพิ่ม `equipment_version` เป็น alias ค่าเดียวกับ `version` และเพิ่ม `zones_version`, `patterns_version`. เพิ่ม song metadata ตาม DATA-MODEL โดยคง `published` และ `has_unpublished_changes`. |
| PUT | `/layouts/{layout}/equipment` | STAND_REHEARSAL_EDIT | `✅ Implemented` | บันทึก `KitEdit` (`equipment` + OCC `version == equipment_version`) |
| GET | `/layouts/{layout}/songs/trash` | STAND_VIEW | `✅ Implemented (P1)` | รายการ tombstone ในผัง `{id, show_code, title, version, deleted_at, deleted_by}`. `deleted_by` มาจาก `updated_by` ที่ตั้งเป็น actor ตอน soft delete (nullable สำหรับแถวเก่า). ลงทะเบียน route ก่อน dynamic song GET หรือใช้ integer converter. |
| GET | `/layouts/{layout}/songs/{song}` | STAND_VIEW | `✅ Implemented (P1)` | Draft read-only. คง `{sheet, version, issues, frames, suggestions}`. เพิ่ม `equipment_version, zones_version, layout_updated_at, show_code, count_in_beats, is_timeline_persisted, timeline, compiled, timeline_upgrade_blocker`. `timeline`/`compiled` เป็น nullable สำหรับ legacy projection ที่ทำไม่ได้. Draft v1 ที่ compile ไม่ผ่านระหว่างอ่านคืน source กับ issues และ preview ว่างตาม TIMELINE-SPEC. `timeline_upgrade_blocker` เป็น `{code, message}` หรือ null. เพลง v1 อ่านจาก compiler และ dependency ปัจจุบัน (DATA-MODEL §6.1). |
| GET | `/layouts/{layout}/songs/{song}/seat-preview` | STAND_VIEW | `✅ Implemented (P1)` | `?seat=row,col` พรีวิวใบคิวรายที่นั่ง. ค่าเริ่มต้น `source=draft` คงพฤติกรรมเดิม. `source=published` สำหรับใบพิมพ์อ่าน snapshot; ถ้าไม่มี release คืน `404` และยังเลือก draft ที่มีป้ายกำกับได้. |
| PUT | `/layouts/{layout}/songs/{song}` | STAND_REHEARSAL_EDIT | `✅ Implemented (P1)` | Legacy body `{sheet, version?, creation_key?}` คงเดิม, `song=0` ใช้สร้าง. NLE body เพิ่ม `timeline` โดยยังส่ง `sheet` สำหรับ metadata (ไม่ใช้ cues เป็น source). ตรวจ version เพลงเดิมแล้ว bump และเขียน source/derived rows แบบ atomic. คง response `{id, version, issues, frames, suggestions}`. Tombstone creation-key collision คืน `409 ERR-STAND-DUPLICATE-DRAFT`. สำหรับเพลง v1, Legacy PUT คืน `409 ERR-STAND-TIMELINE-UPGRADED`. |
| PATCH | `/layouts/{layout}/songs/{song}/meta` | STAND_REHEARSAL_EDIT | `✅ Implemented (P1)` | ส่ง `version` + metadata patch (`title, show_code, kind, subtitle, notes, bpm, meter, default_beats, count_in_beats, lyrics`). เมื่อแก้เนื้อร้องที่มี reference ให้ส่ง `lyric_line_map` และ optional `clear_orphan_line_refs` ตาม TIMELINE-SPEC §6. ตรวจ/bump version และเขียน atomically โดยคง authoring mode เดิม. |
| DELETE | `/layouts/{layout}/songs/{song}` | STAND_REHEARSAL_EDIT | `✅ Implemented (P1)` | ต้องแนบ `version` (OCC) + bump `version`; ตั้ง `deleted_at = now()`, ล้าง `release = NULL, status = 'draft', overview_enabled = FALSE`; ใน transaction เดียวกันหาก `live_state.song_id == song` ปิด `is_active = FALSE, song_id = NULL, release_id = NULL, seq = seq + 1` ทันที |
| POST | `/layouts/{layout}/songs/{song}/restore` | STAND_REHEARSAL_EDIT | `✅ Implemented (P1)` | ต้องแนบ `version` (OCC ของ tombstone) + bump `version`; ล้าง `deleted_at = NULL`, revalidate `timeline_meta` กับ `layout`/`zones`/`equipment` ปัจจุบัน และคืนเป็น **draft** (`status='draft', release=NULL` — ต้องกด `publish` ใหม่เพื่อเปิดให้นักเรียน) |
| POST | `/layouts/{layout}/songs/{song}/publish` | STAND_REHEARSAL_EDIT | `✅ Implemented (P1)` | คง query `?version=N`, body ว่างและ response `{published: true}`. v1 เพิ่ม query `equipment_version`, `zones_version`, `layout_updated_at` จาก draft GET ที่ตรวจทานแล้ว (ต้องครบสำหรับ v1). เทียบทั้งสี่ค่าภายใต้ lock, ขาด v1 dependency fields คืน `422`, ค่าเปลี่ยนคืน `409 ERR-STAND-VERSION-CONFLICT` ให้โหลด/review ใหม่. Legacy publish ใช้ `version` เดิม. บล็อก active non-stale live, empty output หรือ compiler errors. ใช้ release policy ของ DATA-MODEL §6.1 และคง release ก่อนหน้าหากล้มเหลว. |
| PUT | `/layouts/{layout}/songs/{song}/overview` | STAND_REHEARSAL_EDIT | `✅ Implemented (P1)` | เปิด/ปิด `overview_enabled` ของเพลง (บังคับ Role × Lifecycle Matrix §2.2 ใน Phase 1) |
| PUT | `/layouts/{layout}/song-order` | STAND_REHEARSAL_EDIT | `✅ Implemented` | จัดเรียงลำดับเพลง (`order_index` ด้วย `ids`, `previous` — คืน `409 ERR-STAND-ORDER-CONFLICT`) |
| GET | `/layouts/{layout}/row-sheet` | STAND_VIEW | `✅ Implemented (P1)` | `?source=published\|draft` (ค่าเริ่มต้น `published` เพื่อให้ใบพิมพ์หน้างานตรงกับมือถือน้อง; `draft` ติดป้าย `"DRAFT — ยังไม่เผยแพร่"`): คืน `{layout_meta, source, generated_at, rows:[{row_index, row_label, seats:[{seat_key, seat_label, member, equipment}]}], songs:[{song_id, show_code, title, bpm, meter, count_in_beats, release_id, is_published, layout_meta, cues:[{index, start_ms, duration_ms, beats, kind, signal, line, highlight, row_summary}]}]}`. `rows` คือ roster/packing ปัจจุบัน. Song slice ในโหมด published ใช้ metadata, equipment และ cues ของ release เพลงนั้น; โหมด draft ใช้ current inputs. |
| GET | `/layouts/{layout}/patterns` | STAND_VIEW | `✅ Implemented (P1)` | อ่าน `{patterns: SavedPattern[], patterns_version}` ของผัง (Copy-on-Apply Snapshot ดู `TIMELINE-SPEC.md` §3) |
| PUT | `/layouts/{layout}/patterns` | STAND_REHEARSAL_EDIT | `✅ Implemented (P1)` | บันทึก `{version, patterns}` (`<= 64` แพทเทิร์น) ตรวจ OCC `patterns_version` |
| PUT | `/layouts/{layout}/assignment` | STAND_ROSTER | `✅ Implemented` | ผูกคนลงที่นั่ง (`Assignment`) |
| DELETE | `/layouts/{layout}/assignment` | STAND_ROSTER | `✅ Implemented` | `?seat=row,col` ถอดคนออกจากที่นั่ง |
| POST | `/layouts/{layout}/swap-seats` | STAND_ROSTER | `✅ Implemented` | สลับ 2 ที่นั่งพร้อม `reason` ใน transaction เดียว (เขียน `swap_batches` + `seat_assignments`) |
| GET | `/layouts/{layout}/swap-history` | STAND_VIEW | `✅ Implemented (P1)` | `?limit=50&cursor=` ประวัติการสลับที่นั่งของผังจาก `stand.swap_batches` + `stand.seat_assignments` สำหรับ `BadgesView` (Phase 2) |
| POST | `/layouts/{layout}/roster-import` | STAND_ROSTER | `✅ Implemented` | นำเข้ารายชื่อ CSV เป็นชุด |
| POST | `/layouts/{layout}/import-green` | STAND_REHEARSAL_EDIT (+ `STAND_ROSTER` เมื่อมี roster) | `✅ Implemented (P1)` | `?commit=&pilot=` นำเข้าชุดข้อมูลแสตนเขียว (`green_import.py`); Phase 1 บันทึก `show_code` ดิบและรายงานแถวที่ชน soft-deleted song ชัดเจน |
| GET | `/review/{slug}` | student (auth) | `✅ Implemented (P1)` | `Cache-Control: private, no-store`; Phase 1: **ปฏิเสธ caller ที่ไม่มีที่นั่ง active ในโปรเจกต์ด้วย `403 ERR-STAND-FORBIDDEN`** (ไม่เผย `project.name`); คืน `name`, `seats`, `seat_keys`, `equipment`, `songs` (รวม `release_id`, `layout_id`, `overview_enabled`) |
| GET | `/review/{slug}/live` | student (auth) | `✅ Implemented (P1)` | **ลงทะเบียนก่อน `/review/{slug}/{song:int}` เสมอ** — ดูรายละเอียดใน §4.9 |
| GET | `/review/{slug}/{song:int}` | student (auth) | `✅ Implemented (P1)` | `Cache-Control: private, no-store`; ค่าเริ่มต้น (`overview=false`) คืน `seat_sheet` เฉพาะที่นั่งตัวเองพร้อม `release_id`, `layout_id`, `my_seat_key`, `seat_label`, `count_in_beats` และ `timing_mode` จาก release/fallback ตาม DATA-MODEL §6.1; เมื่อ `?overview=true` อนุญาตเฉพาะเพลงที่ `overview_enabled=TRUE` ตาม allowlist ใน §5 |

---

**030 compatibility requirements for typed responses (Phase 1).** The dashboard's `version` is the equipment OCC version used by `PUT .../equipment` (which still returns an integer). It is independent of each song summary's `version`. Retain song summary `{id, title, version, published, overview_enabled, has_unpublished_changes}`, the existing roster and zone items, and the top-level song response fields shown above. `issues` remains a string list, `frames` a list of seat-to-color maps, and `suggestions` a list of seat-to-move-list maps. Use separate models for read and save. Put typed issues and timing in the additive `compiled` field. Legacy GET/PUT use the 030 representation and order even when an NLE projection is available. For v1, project the compiled cues to `Sheet` (`duration_beats → beats`) and issues to messages for the compatibility fields.

Keep the existing equipment and song mutations, seat-preview/review sheet fields (including cue `beats, moves, held, until`), overview geometry and `my_seat` on the wire. New release, seat or compiler metadata is additive. The intentional student authorization changes (zero-seat `403` and overview allowlist) apply as specified below. Test the returned JSON from FastAPI with the 030 frontend on the real backend before Phase 1 rollout.

## 5. Student Review Anti-Leak Contract (Active `/review/{slug}` + Controlled `overview_enabled`, ADR-018)

### 5.1 Default Review (`GET /review/{slug}` และ `GET /review/{slug}/{song}` เมื่อ `overview=false`) **ต้องไม่มี**:
- ข้อมูลที่นั่งอื่น ผังเต็มของ layout หรือ `targets` / `moves` ของคนอื่น
- รายชื่อนักเรียน/roster หรือชื่อเพื่อน
- ข้อมูล `songs` ที่ไม่ published หรือ draft ที่ยังไม่เผยแพร่
- ข้อมูล `project.name` สำหรับผู้ที่ไม่มีที่นั่ง active ในโปรเจกต์ (`403 ERR-STAND-FORBIDDEN`, `✅ Implemented (P1)`)
- path ภายใน, export/import/audit

### 5.2 Controlled Opt-In Exception (`GET /review/{slug}/{song}?overview=true` — `✅ Implemented` ใน `test_stand_rehearsal.py`)
- **เงื่อนไขอนุญาตครบทุกข้อ:** ผู้เรียกต้องเป็นนักเรียนที่มีที่นั่ง active ใน `layout_id` ของเพลงนั้น, `project.lifecycle` อยู่ใน `rehearsal` หรือ `showcase` และอยู่ใน `viewer_access_start/end`, เพลงมี `release IS NOT NULL`, **และ** สตาฟเปิด `song.overview_enabled == TRUE` เฉพาะเพลงนั้น (ค่าเริ่มต้น `FALSE`, เพิกถอนได้ทันที)
- Phase 5 recheck ของ overview ที่เปิดค้างขณะตามคิวสดใช้ consumer contract ใน [ARCHITECTURE.md §6](ARCHITECTURE.md#6-frontend-integration).
- **Explicit Field Allowlist เท่านั้น:** `{release_id, published_version, rows, cols, row_direction, col_direction, frames, my_seat}`
- **ห้ามคืนเด็ดขาดแม้เปิด `overview=true`:** `sheet`, `equipment`, `moves`/คำสั่งท่าของที่นั่งอื่น, รายชื่อ/รหัสนักเรียน, หรือข้อมูล draft ที่ยังไม่เผยแพร่

*(หมายเหตุ: โครงสร้าง payload เดิมของ `/viewer/projects/{slug}/cues` ด้านล่างคงไว้เป็น reference สำหรับส่วน `⏸️ Deferred` Showcase v1)*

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
| Mutations (ทั่วไป) | 60 req/min/user/project (ใช้ `core/ratelimit.py`) |
| Live Conductor (`PUT /live` + `POST /live/heartbeat`) | **180 req/min/user/layout** (รองรับ coalesced cue updates ทุก `500ms` = สูงสุด 120/min + heartbeat 2/min อย่างมี headroom, ADR-018) |
| Student Live Polling (`GET /review/{slug}/live`) | **60 req/min/user** (รองรับ active poll `2s` = 30/min + reconnect 2× headroom) |
| Student Review Reads (`/review/{slug}*`) | 120 req/min/user |
| Admin GET | `ETag` + `Cache-Control: private, no-cache` |
| Student review (`/review/{slug}`) | `Cache-Control: private, no-store` (`✅ Implemented`); **`✅ Implemented (Phase 1 Rollout Prerequisite — FE Security Patch)`**: ล้าง `stand:review:v1:*`, แคช Warm-Cache แยก `userId` (`stand:review:v2:u{userId}:{slug}:*`) + ผูก in-flight identity, Hard TTL `12h` (ตรวจทั้งตอนอ่านและตอน render), fallback เฉพาะ Network Error/`5xx`, ล้างทันทีพร้อม state/playback เมื่อ `401/403/404`/logout/สลับบัญชี, และ revalidate ออนไลน์เมื่อ `visibilitychange`/`online`/เปลี่ยนเพลง/ทุก `60s` (ADR-017, ADR-018) |
| Audio URL | `⏸️ Deferred` (ADR-016) HMAC signed, TTL 15 นาที (`core/media.py`) |
| Export download | HMAC signed, TTL 15 นาที |
| Request Body Size | ดู §1 สำหรับ NLE `2 MiB` และ legacy ingress ceiling. Deferred batch import zip `<= 20 MB`. |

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
| projects/members/layouts/zones/props/actions | `SettingsView` + `StandView` (โหมดตั้งโซน & ที่นั่งปิดกั้น) |
| rehearsal / equipment / songs / meta / restore / patterns | `StandView` + `SongbookView` + `StandStudioView` + `AnalyticsView` |
| assignment / swap-seats / roster-import | `BadgesView` |
| live / live/heartbeat | `LiveConductorView` + `StandView` (ปุ่มลัดคุมสด) |
| row-sheet / seat-preview / analytics / gallery | `GalleryView` (ตรวจคิว & ใบพิมพ์ 3 มุมมอง) + `AnalyticsView` |
| exports (ARQ worker) | `EXPORTS.md` (Post-Redesign) |
| import-green / imports | `SettingsView` |
| review/{slug}* | `SeatReview` (`/stand/e/:slug`) |
