# IMPORT-AND-MIGRATION — ข้อมูล legacy → `stand.*` + cutover

> **แหล่งจริงของงานสีเขียว:** `~/ops/deploy/piriyalai-green-cheer-stand/tools/data/`
> (`songs.csv` 13 คอลัมน์ · `frames.csv` 9 · `grids.csv` 17 · `lyrics.csv` 3 · `students.json` 9 คีย์ · `extras.json`)
> **ระบบเดิมที่ต้องแทน:** migrations 014–021 (ตาราง cheering ใน `public.*`)
> กติกา import: ADR-006 (ไฟล์อัปโหลด + published CSV; ไม่มี OAuth; server ไม่ fetch URL)
>
> **สถานะปัจจุบัน & การเชื่อมกับ Stand Studio Redesign (ADR-016, ADR-018):**
> - **Implemented (`✅ 030` — Single-Layout Rehearsal Importer):** ระบบนำเข้าชุดแสตนเขียวสำหรับซ้อมใช้งานแล้วที่ `backend/core/stand/green_import.py` และ `POST /api/v1/stand/layouts/{layout}/import-green` (dry-run/commit ใน transaction เดียวต่อ request, สร้าง `code = 'green-{layout_id}-{sid}'` เป็น immutable internal key; **หมายเหตุโค้ด `030` ปัจจุบัน:** แปลงตัวเลขนำหน้า `show_code` เป็น `order_index` และยังไม่ได้บันทึกค่า `show_code` ดิบลงคอลัมน์ `stand.songs.show_code`)
> - **Phase 1 Update (`📋 Phase 1`):** ปรับ `green_import.py` + `import_green_bundle` ให้บันทึกค่า `row["show_code"]` ดิบลง `stand.songs.show_code` ด้วย (สำหรับแถวเดิมที่ `show_code IS NULL` หน้าจอแสดง `order_index + 1` แทน) และหาก `code` ชนแถวที่ถูก soft-delete (`deleted_at IS NOT NULL`) ให้รายงาน `deleted_song_exists` ชัดเจนให้ผู้ใช้เลือกกู้คืนจากถังขยะแทนการข้ามเงียบ; ยืนยันว่า **`order_index` (tie-break ด้วย `id`)** คือลำดับการแสดงจริงที่บันทึกไว้ ส่วน `show_code` คือป้ายรหัสหน้าใบเพลง/import seed
> - **Studio Read-Time Auto-Hydration (`📋 Phase 1`):** ใช้ projection และรักษา legacy cue edges ตาม TIMELINE-SPEC §6. เพลงที่เกินเพดานหรือแปลงไม่ปลอดภัยยัง edit/publish ผ่าน legacy path. การแก้ metadata และ import ไม่แปลง source เป็น v1 อัตโนมัติ.
> - **Full Legacy Batch Import (`stand.import_batches`, §4–§6) & `public.*` Migration (§7–§9 ด้านล่าง):** แยกเป็นงาน **`⏸️ Post-Redesign`** (คนละ transaction/retry contract กับ `import-green` และต้องปิด Finding #17 ก่อนเริ่มเฟส cutover ของตาราง cheering เดิม `ADR-014`)

---

## 1. ช่องทาง import (v1)

| ช่องทาง | ใช้เมื่อ | หมายเหตุ |
|---|---|---|
| `file_upload` | อัปโหลด `.zip` (มีทั้ง 6 ไฟล์) หรือเลือกไฟล์ทีละไฟล์ | หลัก; รองรับ UTF-8/UTF-8 BOM |
| `published_sheet` | Google Sheets (Publish to web → CSV) | **เบราว์เซอร์**ดึง CSV แล้วส่งเนื้อหาให้ server (server ไม่มี DNS) |

- ขนาดสูงสุด 20 MB; ตรวจชนิดไฟล์; เก็บ `import_rows.raw` เพื่อ audit
- ไม่เก็บ Google credential ใดๆ (OAuth/Service Account = post-v1, ADR-006)

---

## 2. Bundle contract

```
legacy-bundle.zip
├─ songs.csv
├─ frames.csv
├─ grids.csv
├─ lyrics.csv
├─ students.json
└─ extras.json
```

- CSV: UTF-8 (BOM ได้), comma, header ตาม legacy
- JSON: UTF-8
- ชื่อไฟล์ต้องตรง (ไม่สนตัวพิมพ์ใหญ่/เล็ก) หรือผู้ใช้ map ใน UI
- ค่า `sheetImport`/`typos` ใน `extras.json` ไม่ถูกใช้ — เก็บใน `projects.legacy_extras`

---

## 3. Field mapping

### 3.1 `songs.csv` → `stand.songs`

| legacy column | new field | กติกา |
|---|---|---|
| `song_id` | `external_key = 'song:'+song_id` | identity ถาวร; ห้ามสลับ |
| `code` | `code` (immutable internal key เช่น `green-{layout_id}-{sid}` สำหรับ `green_import.py`) | unique ต่อ project (`uq_songs_project_code` ไม่มี `WHERE deleted_at IS NULL` — ดู `DATA-MODEL.md` §6.1) |
| `show_code` | `show_code` | รหัสที่ผู้ใช้แก้ไขได้และใช้เรียงลำดับแสดง (parse เลขนำหน้า) |
| `title` | `title` | |
| `subtitle` | `subtitle` | |
| `bpm` | `bpm` | ว่าง = 180; 40–240 |
| `default_beats` | `default_beats` | ว่าง = 16; 1–128 |
| `theme_a` / `theme_b` | `theme_a` / `theme_b` | เก็บไว้ทำสี UI |
| `desc` | `notes` | |
| `notation`, `raw_blocks`, `file` | `legacy_extras.songs[song_id]` | ไม่ map ตรง (เก็บอ้างอิง) |

- `kind='grid_timeline'`, `status='draft'`, `slot_mode='single'`, `layout_id = layout ที่ import`
- `order_index` = อันดับจาก `show_code` (ดู §3.7)

### 3.2 `frames.csv` → `stand.frames`

| legacy | new | กติกา |
|---|---|---|
| `song_id` + `frame_no` | `external_key = 'frame:'+song_id+':'+frame_no` | |
| `frame_no` | `order_index = frame_no - 1` | ต้องต่อเนื่อง 1..N |
| `code` | `code` | ว่าง = `song_id.frame_no` |
| `name` | `name` | |
| `cue` | `cue` | |
| `insight` | `insight` | |
| `beats` | `beats` | ว่าง = NULL (ใช้ default) |
| `lyric_line` | `lyric_line` | `-1`/ว่าง = NULL |
| `lyric_highlight` | `lyric_highlight` | เก็บรูปแบบเดิม (`|`, `#2`, `#all`) |

### 3.3 `grids.csv` → `frames.grid_data` + `stand.props`

- 1 เฟรม = 10 แถว (`row_no` 10→1)
- `row_index = row_no - 1` (row_no 1 = แถวล่าง = index 0)
- `col_index`: A=0 … O=14
- `flat_index = row_index * 15 + col_index`
- **cell = 1 ตัวอักษร** จาก palette → prop id; **ช่องว่าง/`0` = ขาว (prop ขาว) ไม่ใช่ `null`**
- สร้าง prop ต่อรหัสสีที่ใช้จริง (idempotent `external_key='color:<code>'`):

| code | สี (hex) | code | สี (hex) |
|---|---|---|---|
| 0 | ขาว `#ffffff` | a | เขียว `#6aa84f` |
| 1 | ดำ `#000000` | b | เขียวเข้ม `#548235` |
| 2 | แดง `#ff0000` | c | แดงเข้ม `#cc0000` |
| 3 | เขียว `#00ff00` | d | ฟ้า `#00ffff` |
| 4 | เหลือง `#ffff00` | e | ม่วง `#9900ff` |
| 5 | ชมพู/ม่วงแดง `#ff00ff` | f | ม่วงอ่อน `#9933ff` |
| 6 | ม่วง `#7030a0` | g | ส้ม `#ff9900` |
| 7 | น้ำเงิน `#0000ff` | h | เหลืองทอง `#f1c232` |
| 8 | แดงเลือดหมู `#980000` | i | เทา `#999999` |
| 9 | ส้มเหลือง `#ffc000` | j | เทาอ่อน `#b7b7b7` |
| | | k | สะบัดมือ `#d9ead3` |

- prop ที่สร้าง: `kind='other'`, `hold_type='single'`, name จาก `extras.colors` ถ้ามี ไม่งั้นใช้ชื่อสีในตาราง
- ถ้า `extras.colors` ให้ hex ต่างจากตาราง → ใช้ค่าจาก `extras.colors` (source of truth ของผู้ใช้) และเตือนในรายงาน

### 3.4 `lyrics.csv` → `stand.lyric_lines`

| legacy | new |
|---|---|
| `song_id` | song |
| `line_no` | `line_no` (1-based, ต่อเนื่อง) |
| `text` | `text` |

`external_key = 'lyric:'+song_id+':'+line_no`

### 3.5 `students.json` → `stand.roster_members` + `seat_assignments`

| legacy key | new |
|---|---|
| `position` | `external_key='seat:'+position` + แปลงเป็น (row,col) |
| `nickname` | `nickname` |
| `title` | `title` |
| `first_name` / `last_name` | `first_name` / `last_name` |
| `fullname` | `fullname` |
| `classroom_code` | `classroom_code` |
| `grade` | `grade` |
| `student_number` | `student_number` |
| `note` | — (legacy ไม่มี) |

- ต้องมีครบ 150 object และ `position` ครบ A–O × 1–10 (ตาม README)
- แปลง position: ตัวอักษร = `col_index` (A=0), ตัวเลข = row label → `row_index = number - 1`
- สร้าง `roster_members` + `seat_assignments` (`valid_from=now`, `valid_to=NULL`, `reason='legacy import'`)
- whitelist 9 คีย์เท่านั้น; เจอคีย์อื่น → error (PDPA)

### 3.6 `extras.json` → props/project

| key | ปลายทาง |
|---|---|
| `meta` | ชื่อ/ปี/งาน → `projects` (ถ้ามี); ที่เหลือ `legacy_extras.meta` |
| `colors` | ชื่อ/hex → `props` (§3.3) |
| `show` | `projects.house_name`/`color_hex` ถ้ามี; ที่เหลือ `legacy_extras.show` |
| `songbook`, `program` | ใช้ `code`/ชื่อเพื่อเติม `show_code`/order; ที่เหลือ `legacy_extras` |
| `equipment` | `legacy_extras.equipment` (+ ใช้เป็น note ใน inventory ถ้าตรงชื่อ prop) |
| `typos`, `sheetImport` | `legacy_extras` (ไม่ใช้) |

### 3.7 ลำดับแสดง (show order)

- parse เลขนำหน้าของ `show_code` (`14–15` → 14); ถ้าว่างใช้ `song_id`
- เรียง ascending (ถ้าเลขเท่ากัน tie-break ด้วย `song_id`) แล้วกำหนด `order_index = 0..N-1`
- project: **สร้างโปรเจกต์ก่อน** (UI ใช้ชื่อ/สีจาก `extras.meta` เป็นค่าเริ่มต้น); import เข้า project ที่มีอยู่; ถ้า import ซ้ำต้องเลือก `mode=merge|replace` อย่างชัดเจน
- ตัวอย่าง legacy: 13, 1, 2, 3, 14, 4, 5, 6, 7, 8, 11, 12, 15, 9, 16, 10
- `song_group_id` = NULL (import เป็น layout เดียว)

---

## 4. Validation & dry-run report

### 4.1 Error (block commit)

| code | เงื่อนไข |
|---|---|
| `IMP-E001` | ไม่มีไฟล์/คอลัมน์บังคับ |
| `IMP-E002` | parse CSV/JSON ไม่ได้/encoding ผิด |
| `IMP-E003` | `song_id`/`code` ซ้ำ |
| `IMP-E004` | `frame_no` ซ้ำ/ข้าม/ไม่เริ่ม 1 |
| `IMP-E005` | grids: row_no ไม่ครบ 10→1 หรือซ้ำต่อเฟรม |
| `IMP-E006` | cell ไม่ใช่ 1 ตัวอักษรใน palette |
| `IMP-E007` | `beats`/`bpm` นอกช่วง |
| `IMP-E008` | `lyric_line` ไม่มีใน lyrics ของ song |
| `IMP-E009` | `students.position` ซ้ำ |
| `IMP-E010` | `students.position` ไม่ครบ 150 ช่อง |
| `IMP-E011` | students มีคีย์ต้องห้าม/เกิน whitelist |
| `IMP-E012` | `fullname ≠ title + first + ' ' + last` |
| `IMP-E013` | grids: จำนวนช่องต่อเฟรม ≠ 150 (rows×cols) |

### 4.2 Warning (commit ได้)

| code | เงื่อนไข |
|---|---|
| `IMP-W01` | `SUM(beats) % 4 != 0` (publish จะถูกบล็อกจนแก้/force) |
| `IMP-W02` | frame duration < 1s หรือ > 16s |
| `IMP-W03` | ชื่อเล่นซ้ำ (17 ชื่อ/35 ที่นั่งใน legacy) |
| `IMP-W04` | `grade` ไม่ตรง `classroom_code` |
| `IMP-W05` | `show_code` parse ไม่ได้ → fallback `song_id` |
| `IMP-W06` | สีใน `extras.colors` ต่างจาก palette มาตรฐาน |
| `IMP-W07` | เฟรมผังซ้ำกัน ≥2 (จะสร้าง pattern ให้ — ดู §5) |

### 4.3 Report

```json
{
  "batch_id": 12, "status": "validated",
  "stats": {"songs":16,"frames":151,"lyrics":58,"students":150,"props":21,"patterns":6},
  "errors": [{"sheet":"grids","row":44,"code":"IMP-E006","message":"cell 'z' ไม่รู้จัก"}],
  "warnings": [{"sheet":"frames","row":9,"code":"IMP-W01","message":"song 1 รวม 66 บีต (ไม่ %4)"}],
  "timing_report": [{"song_code":"1","frame_no":1,"frame_ms":2152,"start_mmss":"00:00"}]
}
```

- UI แสดงตารางรายแถว + ปุ่มดาวน์โหลด report (CSV)
- commit ต้อง `status='validated'`

---

## 5. Commit / idempotency / provenance

1. ตรวจ `status='validated'` และไม่มี error
2. **transaction เดียวทั้ง batch** (ใช้ project ที่มีอยู่ → สร้าง/อัปเดต layout → props → songs/lyrics/frames → roster/assignments)
3. สร้าง **pattern อัตโนมัติ** สำหรับกลุ่มเฟรมที่ `grid_hash` เดียวกันและมี ≥2 เฟรม (ชื่อ `Pattern {n}`) แล้วเชื่อม `frames.pattern_id`; ตั้ง `×N` อัตโนมัติ (ปิดได้ด้วย `scope.auto_patterns=false`)
4. เขียน `import_batch_id` + `external_key` ทุกแถว; `status='done'`; audit
5. **re-import** (mode):
   - `merge` (default): upsert ตาม `external_key` (อัปเดตค่าจากไฟล์); ไม่ลบของที่หายไป
   - `replace`: soft delete song/frame/lyric ที่ไม่อยู่ในไฟล์ (ไม่แตะ pattern ที่ไม่เกี่ยวข้อง)
   - เตือนผู้ใช้ว่า **การ re-import จะทับการแก้ไขของแถวที่ map ด้วย external_key**
6. ข้อมูลดิบเก็บ `import_rows` (90 วัน)

---

## 6. Google Sheets (published CSV)

1. ใน Google Sheets: `File → Share → Publish to web` เลือกแต่ละ tab เป็น CSV
2. UI รับ URL 6 ช่อง (songs/frames/grids/lyrics/students/extras)
3. UI พยายาม `fetch(url)` ในเบราว์เซอร์ (Google gviz รองรับ CORS ในหลายกรณี)
4. ถ้า CORS/เน็ตเวิร์กไม่ผ่าน → แสดงปุ่ม "ดาวน์โหลด CSV" ให้ผู้ใช้ดาวน์โหลดแล้วอัปโหลดแทน
5. ส่ง `{sheets:{songs:"...",...}}` ไป `POST /imports/dry-run` (JSON) หรือ multipart

> ❗ server **ไม่ fetch URL** (Docker บนเครื่องนี้ไม่มี DNS — ADR-006) · ไม่เก็บ URL เต็มใน DB (เก็บ hash)

---

## 7. Mapping จากระบบ cheering เดิม (`public.*`)

### 7.1 ตาราง

| เดิม | ใหม่ | กติกา |
|---|---|---|
| `events` (`project_mode='cheering_stand'`) | `stand.projects` | slug/name; lifecycle map: draft→preparation, active→rehearsal, archived→showcase; watermark/viewer flags |
| `houses` | `projects.house_name`/`color_hex` | ถ้ามีหลาย event ของ house → เลือกตาม event |
| `house_members` | `stand.members` | role เดิม (head/designer/staff/student) |
| `stands` | `stand.layouts` | rows/cols/labels/direction/blocked |
| `stands.zones` (JSONB) | `stand.zones` | normalize cells |
| `props` | `stand.props` | `hold_type='single'` |
| `actions` | `stand.actions` | |
| `sections` | `stand.songs` | kind/status/bpm/default_beats/time_signature/slot_mode/audio/notes; layout จาก stand_id |
| `frames` | `stand.frames` | grid_data/grid_l/grid_r/cue/insight/lyric_*/beats; `pattern_id=NULL` |
| `action_tracks` | `stand.action_tracks` | |
| `action_clips` | `stand.action_clips` | แปลง `target` (zone/individual) เป็นรูปแบบใหม่ |
| `lyric_clips` | `stand.lyric_clips` | |
| `seat_rosters` | `roster_members` + `seat_assignments` | ไม่มี history → `valid_from=now` |
| `cheering_live` | `stand.live_state` | key ต่อ (project, layout) |
| `frames.grid_hash` (ไม่มี) | คำนวณใหม่ | ใช้ dedupe/pattern |

### 7.2 Endpoint/UI เดิม → สถานะ

| ของเดิม | สถานะในระบบใหม่ |
|---|---|
| `routers/{houses,sections,props,actions,timeline}.py` | **rebuilt** เป็น `routers/stand/*` |
| `viewer_router.my-cues` | **rebuilt** เป็น `/stand/viewer/...` (เข้มขึ้น: ไม่ส่งผังเต็ม/ชื่อเพื่อน) |
| `events/{id}/cheering-live` | **rebuilt** เป็น `/stand/projects/{id}/layouts/{layout}/live` |
| `analytics_service` (JSON) | **kept semantics** + export 5 ชุด |
| `exports_*` (ไม่รองรับ cheering) | **new** `workers/stand_export.py` |
| `TimelineStudio.vue` | **rebuilt** `StudioView.vue` (ห้าม reuse SFC) |
| `SectionManager/PropManager/ActionManager` | **rebuilt** ใน `SongbookView`/`SettingsView` |
| `EventAnalyticsView.vue` | **rebuilt** `AnalyticsView.vue` |
| `ConductorView.vue` / `ShowcaseView.vue` | **rebuilt** |
| `CheeringPractice.vue` / `WatermarkOverlay.vue` | **rebuilt** เป็น `StudentStandView` / `StageWatermark` |
| pure libs `timing/metronome/waveform/perspective/timeline` | copy เป็นไฟล์ใหม่ + test ใหม่ (ADR-008) |

---

## 8. Cutover plan

| ขั้น | สิ่งที่ทำ | เกณฑ์ผ่าน |
|---|---|---|
| A | สร้างโมดูล `stand` + หน้า UI ใหม่ (ระบบเดิมยังรัน) | tests/SEP ผ่าน |
| B | import legacy (dry-run → commit) เข้า staging | 0 error; counts ตรง |
| C | ซ้อมจริง 1 รอบบน staging (5 แท็บ + viewer) | acceptance §11 SPEC ข้อ 1–10 |
| D | เปิดใช้จริงกับงานถัดไป | head ยืนยัน; audit |
| E | หลังงาน: lifecycle `showcase`; เก็บ legacy read-only | — |
| F | decommission cheering เดิม (แยก task/ADR) | ไม่มีผู้ใช้; backup แล้ว |

- **Rollback:** ระหว่าง A–D ระบบเดิมไม่ถูกแก้ → สลับ entry กลับได้ทันที
- **ห้าม** drop ตาราง cheering เดิมในรอบ v1; ทำหลังมี ADR + backup

---

## 9. Decommission (หลัง v1)

1. ประกาศ freeze โหมด cheering เดิม
2. export ตารางเดิมเป็น archive (pg_dump เฉพาะตาราง)
3. ลบ routes/UI เดิม (`events.project_mode` cheering paths, cheering views)
4. drop ตาราง 014–021 ตามลำดับ FK (หรือเก็บ read-only)
5. อัปเดต `CLAUDE.md`/docs ให้ชี้ระบบใหม่

---

## 10. Acceptance

- [ ] dry-run legacy bundle → 0 error, warning list ครบ (beats/%4, duration, ชื่อซ้ำ)
- [ ] commit → project 1, layout 1 (15×10), songs 16, frames 151, lyric_lines ครบ, props 21, roster 150
- [ ] timing report ตรงกับ `tools/out/timing-report.csv` (±1ms ต่อเฟรม)
- [ ] pattern อัตโนมัติ: กลุ่มซ้ำได้ `×N` และแก้ครั้งเดียวอัปเดตทุกเฟรม
- [ ] re-import merge → ไม่มีข้อมูลซ้ำ; replace → ลบเฉพาะที่หาย
- [ ] published sheet flow (fetch หรือ download/upload) ทำงาน
- [ ] mapping ตาราง cheering เดิม → `stand.*` ครบ; student viewer ทำงานกับ roster เดิม
- [ ] audit import/commit ครบ; import_rows เก็บ 90 วัน
