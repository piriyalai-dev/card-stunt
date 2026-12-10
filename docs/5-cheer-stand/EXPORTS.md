# EXPORTS — ไฟล์ส่งออกของระบบแสตน (5 ชุด)

> worker: ARQ เดิม + job `generate_stand_export` (`backend/workers/stand_export.py`)
> ตาราง: `stand.export_jobs` · ไฟล์: `{EXPORT_DATA_DIR}/stand/{project_id}/{job_id}/`
> ดาวน์โหลด: signed URL TTL 15 นาที · retention 7 วัน (purge job เดิม)
>
> **ความสัมพันธ์ระหว่างการพิมพ์หน้าเว็บ (Stand Studio Redesign) กับ ARQ Worker Export:**
> - **ใบพิมพ์ A4 ผ่านเบราว์เซอร์ (`✅ Implemented` พื้นฐาน · `📋 Upgraded Phase 2 & Phase 5`):** ใช้งานได้ทันทีหน้างานโดยไม่ต้องรอคิว worker ได้แก่
>   - `GalleryView` (3 มุมมอง: รายที่นั่งมุมน้อง, ใบเช็กแถวพี่สตาฟ, ใบคิวพี่กลองและต้นเสียงทั้งโชว์ — ดึงจาก `seat-preview` และ `GET /layouts/{layout}/row-sheet`)
>   - `AnalyticsView` (ยอดสั่งซื้ออุปกรณ์พร้อม `Buffer %` และใบจัดของวางตามที่นั่งรายแถว)
>   - `BadgesView` (ป้ายประจำตัวพร้อม QR `/stand/e/{slug}`)
> - **ARQ Worker Export 5 ชุดด้านล่าง (`⏸️ Post-Redesign`):** คงสเปกครบถ้วนสำหรับการสร้างไฟล์ PDF/CSV/ZIP ขนาดใหญ่พร้อม Watermark และ signed download TTL 15 นาทีฝั่ง server ในรอบถัดไป

---

## 1. กรอบกลาง

| หัวข้อ | กติกา |
|---|---|
| ชนิด (`kind`) | `storyboard` · `inventory` · `packing` · `badge` · `songsheet` |
| รูปแบบ (`format`) | `pdf` · `csv` · `zip` · `png` |
| Enqueue | `POST /api/v1/stand/projects/{id}/exports` → `stand.export_jobs(status='queued')` → ARQ |
| Scope | `{song_ids?:[], frame_ids?:[], layout_ids?:[], seat_filter?:{rows?:[],cols?:[]}, buffer_pct?:10, include_watermark?:true}` |
| Progress | `status` queued/running/done/failed + `error`; 1 running job/project |
| Naming | `stand-{project_slug}-{kind}-{yyyyMMdd-HHmm}.{ext}` |
| Limit | ≤ 1,000 เฟรม/งาน, ไฟล์ ≤ 200 MB, หมดเวลา 10 นาที/job |
| Font | Prompt (Regular/Medium/SemiBold) `.ttf` ใต้ `backend/assets/stand-fonts/` + Raqm |
| Watermark | ตรง/เฉียง 8% opacity: `{actor_identifier} · {timestamp}` + footer; ปิดได้เมื่อ lifecycle=`showcase` หรือ scope.include_watermark=false (สิทธิ์ STAND_EXPORT) |
| Audit | `stand.export.create`, `stand.export.download` (ทุกครั้ง) |

**สูตรกลาง**
- `effective_beats = COALESCE(frame.beats, song.default_beats)`
- `frame_ms = ROUND(effective_beats * 60000 / song.bpm)`
- `start_ms` = prefix sum ตาม `order_index`
- ผัง resolved = pattern (ถ้า `pattern_id`) หรือ grid ตัวเอง
- prop ของที่นั่ง = ค่าใน resolved grid ที่ index นั้น

---

## 2. `storyboard` (PDF)

**ใช้:** ทีมกลอง/เฮดถือใบคุมซ้อม, ตรวจภาพรวมทั้งโชว์

**โครงไฟล์**
1. **Cover**: ชื่อโปรเจกต์, คณะสี, ปี, lifecycle, วันที่ export, จำนวน song/frame, เวลารวม, watermark
2. **ต่อ song** (ตาม `order_index`):
   - header: `[code] title` · bpm · beats รวม · เวลา · slot_mode · pattern count
   - ตารางเฟรม (A4 landscape 6 การ์ด/หน้า = 3×2):
     - ผังย่อ (15×10 หรือตาม layout) พร้อมสี prop
     - `frame code · name`, `beats · start time`
     - cue / lyric highlight
     - pattern badge `×N` (ถ้ามี)
     - ท่า (global/zone summary)
3. **Footer ทุกหน้า**: `หน้า n/N · watermark`

**Scope:** `song_ids`/`frame_ids` (ถ้าไม่ระบุ = ทุก song/frame ที่ไม่ deleted) · เลือก layout (`layout_ids`)

**Acceptance:** 151 เฟรม legacy → ไฟล์ไม่เกิน 200MB; ลำดับ/เวลา ±0 ต่อ timing report; ฟอนต์ไทยไม่แตก

---

## 3. `inventory` (PDF + CSV)

**ใช้:** ฝ่ายสวัสดิการสั่งซื้อ/เตรียมของ

**กติกาคำนวณ**
- ต่อ prop: จำนวนที่นั่งที่ต้องใช้ prop นั้น **อย่างน้อยหนึ่งครั้ง** ตลอดงาน (union ของ resolved grid ทุก song ที่เลือก)
- `single` → จำนวน = ที่นั่ง; `pair` → จำนวน = ที่นั่ง (นับเป็นคู่)
- `order_qty = ceil(quantity * (1 + buffer_pct/100))`
- แยกตาม layout และรวมทั้งโปรเจกต์

**คอลัมน์**
`prop · kind · hold_type · สี · ที่นั่งที่ต้องใช้ · จำนวน · buffer% · จำนวนสั่งซื้อ · หมายเหตุ`

**CSV:** header เดียวกัน, UTF-8 BOM (Excel)

**Acceptance:** ตรงกับ `GET /analytics.inventory`; pair แสดงหน่วย "คู่"

---

## 4. `packing` (PDF + CSV)

**ใช้:** เดินแจกของตามแถว/ที่นั่งก่อนขึ้นแสตน

**ต่อที่นั่ง (assignment active)**
- `seat label` · `row` · `ชื่อเล่น` · ชั้น
- `items`: prop + ฝั่งมือ (single = `ถือเดี่ยว`; pair = `ซ้าย`/`ขวา` ถ้าทราบ)
- prop ที่ไม่ใช้ = ไม่แสดง
- จัดกลุ่มตาม layout → แถว (จากบนลงล่างตาม `row_direction`) → หลัก

**PDF:** A4 portrait, ตาราง 1 แถว/ที่นั่ง, หัวกลุ่ม `แถว 10 (10 คน)` (บน→ล่างตาม `row_direction`); watermark
**CSV:** 1 แถว/ที่นั่ง, คอลัมน์ `layout,seat,row,col,member,item,hold,side`

**Acceptance:** ที่นั่งว่างไม่ปรากฏใน packing (แต่มีบรรทัดสรุป "ว่าง N ที่นั่ง")

---

## 5. `badge` (PNG + PDF)

**ใช้:** ป้ายประจำตัว/PDPA-safe

**PNG (IG Story)**: 1080×1920
- ชื่อเล่น (ใหญ่), ชื่อจริง/ชั้น/เลขที่
- ที่นั่ง + layout + โซน
- QR → `https://<origin>/stand/e/{slug}` (ลิงก์งาน ไม่ผูกที่นั่ง)
- ข้อความฉลอง (ถ้ามี) + สีคณะ
- ไม่มีข้อมูลติดต่อ/สุขภาพ — ถ้าไม่มีให้แสดง `ไม่ระบุ`

**PDF (ป้ายชื่อ)**: A4 landscape · 1 ป้าย/หน้า
- ดีไซน์ Pixel Crew สีเต็ม: ฉาก pixel art (ท้องฟ้า, อาคารพิริยาลัย, สนามกีฬา/ลู่วิ่ง),
  กรอบมุมหมากรุก, ริบบิ้น PIXEL CREW, กรอบชื่อนักเรียน, แถบชั้น/เลขที่
- ฟิลด์: รหัสที่นั่ง (pixel glyph ไล่เฉดขาว→แดง) หรือ “สำรอง” (โหมด RESERVE) หรือชื่อฝ่าย,
  ชื่อ-นามสกุล, ชั้น, เลขที่, ชื่องาน
- ฟอนต์ Prompt (ไทย) + Chakra Petch (อังกฤษ) ฝังในไฟล์ · ไม่มี QR/ชื่อเล่น/watermark/รูเจาะ
- เรนเดอร์ HTML → PDF ผ่าน Gotenberg (`services/badge_render.py`, งานศิลป์ใน `badge_art.py`);
  ข้อความยาวตัด/ย่อ ไม่ล้นกรอบ

**Batch:** `seat_filter` หรือทุกที่นั่ง active; `format=zip` (PNG) หรือ `pdf`

**Acceptance:** ชื่อไทยยาวไม่ล้น; QR เปิด `/stand/e/{slug}`; watermark เฉพาะ batch สตาฟ (ป้ายเดี่ยวของนักเรียนไม่มี watermark สตาฟ)

---

## 6. `songsheet` (PDF)

**ใช้:** ใบเพลงสำหรับนักดนตรี/กลอง/ทีมร้อง

**ต่อ song**
- header: code/title/subtitle, bpm, time signature, beats รวม, เวลา
- **lyric lines** พร้อม highlight (ใช้รูปแบบ `#2`, `#1-3`, `#all`)
- **ตารางเฟรม**: code, name, cue, beats, start (mm:ss), lyric line, actions
- **action tracks**: ชื่อ track + clip (ท่า, target, ช่วงเวลา)
- **grid thumbnails**: ทุกเฟรม (หรือทุก N ตาม scope) — small, mono labels
- notes

**Acceptance:** เนื้อร้อง/ไฮไลต์ตรงกับ `lyric_lines`/`frames.lyric_highlight`; เวลาตรง timing

---

## 7. Implementation notes

| เรื่อง | กติกา |
|---|---|
| PDF engine | Pillow + Raqm (เหมือน `services/export_builders.py` เดิม) — รองรับฟอนต์ไทย |
| Image render | วาดผังย่อจาก `grid_*` + prop color ฝั่ง server (ไม่พึ่ง browser) |
| Thai wrap | วัดความกว้างด้วย font metrics; ตัดบรรทัดที่ช่องว่าง/อักขระไทย; ห้าม overflow |
| Watermark | ข้อความเอียง -30° 8% opacity กลางหน้า + footer mono 9px |
| Zip | PNG badge/thumbnails; ชื่อไฟล์ sanitize (slug + seat) |
| Failure | retry ARQ 3 ครั้ง; ผิดถาวร → `failed` + `error`; audit |
| Cleanup | purge ไฟล์เมื่อ age > 7d; ลบ job เมื่อสั่ง DELETE |

---

## 8. Acceptance (ภาพรวม)

- [ ] สร้าง export ได้ทั้ง 5 ชนิดจากข้อมูล legacy 151 เฟรม
- [ ] ไฟล์เปิดได้, ฟอนต์ไทยถูก, ไม่ล้นกรอบ
- [ ] watermark ตาม lifecycle; ปิดได้เฉพาะ showcase/สิทธิ์
- [ ] download URL หมดอายุ 15 นาที; ไฟล์หายหลัง 7 วัน
- [ ] audit ครบ create/download
- [ ] ไม่มีข้อมูล PDPA เกิน whitelist (badge/packing)
