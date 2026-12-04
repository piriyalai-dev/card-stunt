# ระบบแสตนเชียร์ (Cheer Stand) — ชุดเอกสารสเปก v1

> **สถานะ:** Draft เพื่อรีวิว · **เจ้าของ:** ทีมพัฒนา Pixel Stand / เจ้าของเครื่อง
> **ขอบเขต:** ระบบแสตนเชียร์แบบมีหลังบ้าน อยู่ในระบบเดียวกับ Pixel Stand (API เดียวกัน)
> แต่แยก **ตารางข้อมูล**, **service ฝั่ง backend** และ **หน้าเว็บ/หน้าตา** ของตัวเอง
> **ที่มา:** แทนที่โหมด `events.project_mode = 'cheering_stand'` (migrations 014–021) ด้วยโมดูล `stand` ที่แยกขาด

---

## 1. ชุดเอกสารนี้คืออะไร

ชุดเอกสารนี้เป็น **แหล่งอ้างอิงเดียว (source of truth)** สำหรับลงมือสร้างโมดูลแสตนเชียร์ในรอบถัดไป
ครอบคลุม: สถาปัตยกรรม, data model, API, UI, exports, import ข้อมูลเดิม และ roadmap

หลักการใหญ่ที่ทุกฉบับต้องสอดคล้องกัน:

1. **ระบบเดียว** — FastAPI app เดิม, JWT/session เดิม, `/api/v1` เดิม, compose/stack เดิม
2. **ตารางแยก** — ข้อมูล stand ทั้งหมดอยู่ใน Postgres schema `stand` ไม่แตะตารางโดเมนของ Pixel
3. **service แยก** — backend เป็นโมดูล `stand` ของตัวเอง (`routers/stand/`, `services/stand/`, ...)
4. **หน้าใหม่** — frontend เป็นชุดหน้า/ธีม/คอมโพเนนต์ของ stand เอง ไม่ใช้ UI ตั้งค่า/แสดงผลของ Pixel
5. **UI ต้องเหมือนระบบแสตน** — ยึด 5 แท็บ + โรงหนัง + ฟิล์มเฟรมของ `stand-green.singto1597.xyz`

## 2. ลำดับการอ่าน

| ลำดับ | ไฟล์ | ใช้ทำอะไร |
|---|---|---|
| 1 | `README.md` (ไฟล์นี้) | ดัชนี + glossary + กติกา |
| 2 | `DECISIONS.md` | บันทึกการตัดสินใจ (ADR) ที่ปิดประเด็นค้าง |
| 3 | `SPEC.md` | ขอบเขต, lifecycle, FR/NFR, timing, anti-leak, acceptance |
| 4 | `ARCHITECTURE.md` | โครงโมดูลในระบบเดิม, boundary rules, auth, รัน/ทดสอบ |
| 5 | `DATA-MODEL.md` | schema `stand` ฉบับ canonical (ตาราง/enum/constraint) |
| 6 | `API-SPEC.md` | resource catalogue `/api/v1/stand/*` + error codes |
| 7 | `UI-SPEC.md` | Dark Stage design tokens, ทุกหน้าจอ, component inventory |
| 8 | `EXPORTS.md` | ไฟล์ส่งออก 5 ชุด (storyboard, ของ, packing, ป้าย, ใบเพลง) |
| 9 | `IMPORT-AND-MIGRATION.md` | mapping ข้อมูล legacy + ตารางเดิม → `stand.*`, cutover |
| 10 | `ROADMAP.md` | ลำดับเฟส, exit criteria, test strategy |

## 3. ระบบรหัส requirement

| Prefix | ความหมาย | นิยามที่ |
|---|---|---|
| `SEP-*` | Separation contract (เส้นแบ่งระบบ) | `SPEC.md` §5 |
| `FR-<กลุ่ม>-<n>` | Functional requirement | `SPEC.md` §7 |
| `NFR-*` | Non-functional requirement | `SPEC.md` §8 |
| `ADR-*` | Architecture decision | `DECISIONS.md` |
| `ERR-*` | Error code | `API-SPEC.md` §3 |
| `EXP-*` | Export family | `EXPORTS.md` |
| `IMP-*` | Import rule | `IMPORT-AND-MIGRATION.md` |

กลุ่ม FR: `SYS`, `PROJ`, `MEMBER`, `LAYOUT`, `ZONE`, `PROP`, `ACTION`, `SONG`, `FRAME`, `PAT`,
`TRACK`, `LYRIC`, `ROSTER`, `SWAP`, `LIVE`, `VIEWER`, `GAL`, `ANLZ`, `EXP`, `IMP`, `UI`, `SEC`

> กติกา: **enum นิยามครั้งเดียวใน `DATA-MODEL.md` §9** · **endpoint นิยามครั้งเดียวใน `API-SPEC.md`** ·
> **visual token นิยามครั้งเดียวใน `UI-SPEC.md` §2** · ฉบับอื่นอ้างอิง ไม่ copy นิยามซ้ำ

## 4. Glossary (ศัพท์กลาง)

| ไทย | English / identifier | ความหมาย |
|---|---|---|
| งาน / โปรเจกต์ | Project `stand.projects` | งานแสตนของคณะสีหนึ่งปี (เป็น tenant) |
| สแตนย่อย / ผัง | Layout `stand.layouts` | ผังกายภาพหนึ่งชุด (แถว × หลัก) — 1 งานมีได้หลายผัง |
| โซน | Zone `stand.zones` | กลุ่มพิกัดที่ตั้งชื่อ (เช่น แถวบน 6–10, ฝั่งซ้าย A–G) |
| อุปกรณ์ | Prop `stand.props` | ของที่ถือ (ถุงมือ/พู่/ป้าย/ผ้า/มือเปล่า) |
| ท่าทาง | Action `stand.actions` | คำสั่งท่าที่ใช้ซ้ำได้ |
| เพลง / โค้ด | Song `stand.songs` | หน่วยของใบเพลง (grid_timeline / choreography / transition) |
| แพทเทิร์น | Pattern `stand.patterns` | ผังสีที่ใช้ซ้ำได้หลายเฟรม (แก้ครั้งเดียวอัปเดตทุกที่) |
| เฟรม | Frame `stand.frames` | ภาพหนึ่งจังหวะในเพลง |
| เลเยอร์ท่า | Action track/clip | ชั้นคำสั่งท่าทาง + ช่วงเวลาในเพลง |
| บรรทัดเนื้อร้อง | Lyric line | เนื้อเพลง 1-based ต่อเพลง |
| คลิปเนื้อร้อง | Lyric clip | ข้อความ/นับ/คิวกลองที่ผูกเวลา (ไม่บังคับ) |
| สมาชิก | Roster member | เด็ก 1 คน (ปลอดข้อมูลติดต่อ/สุขภาพ) |
| การจับที่นั่ง | Seat assignment | การผูกคน ↔ พิกัดที่นั่ง ณ ช่วงเวลา |
| รอบสลับที่นั่ง | Swap batch | ธุรกรรมสลับ/ย้ายที่นั่งหนึ่งครั้ง |
| สถานะคุมสด | Live state | เพลง/เฟรมที่คนคุมกำลังสั่งอยู่ |
| วงจรชีวิตงาน | Lifecycle | `preparation` / `rehearsal` / `lockdown` / `showcase` |

**แกนที่นั่ง (ระบบแสตน):** ค่าเริ่มต้น **แถว (Y) = ตัวเลข 1–10** (`row_label_style='numeric'`, ล่าง→บน)
และ **หลัก (X) = ตัวอักษร A–O** (`col_label_style='alpha'`, ซ้าย→ขวา) — ตาม `stand-green`
⇒ "A1" = **หลัก A + แถว 1** (ล่างซ้าย) · แกน/ทิศทางปรับได้ต่อ layout แต่ต้องตรงกันระหว่าง UI/API/import

> ⚠️ อย่าสับสนกับแกนของ Pixel card-stunt (แถว=ตัวอักษร · หลัก=ตัวเลข) — ระบบแสตนใช้คนละแกนตาม reference

**พิกัดภายใน:** เก็บเป็น index 0-based `row_index` (0 = แถวล่างสุด) และ `col_index` (0 = ซ้ายสุด)
ส่วนป้ายที่มนุษย์เห็นแปลงจาก `row_direction`/`col_direction` และสไตล์ป้าย (ดู `DATA-MODEL.md` §1.1)

## 5. กติกา change-control

- เพิ่ม/แก้ requirement ต้องอัปเดต `SPEC.md` §7 และ traceability matrix ใน §12
- เปลี่ยนตาราง/enum → แก้ `DATA-MODEL.md` ก่อน แล้วตามด้วย API/UI ที่อ้างถึง
- เปลี่ยน endpoint/error → `API-SPEC.md` เท่านั้น
- เปลี่ยนสี/ฟอนต์/ขนาด/องค์ประกอบ → `UI-SPEC.md` §2 เท่านั้น
- ทุกการตัดสินใจเชิงสถาปัตยกรรมใหม่ → เพิ่ม ADR ต่อท้าย `DECISIONS.md` (ห้ามแก้ ADR เก่า ให้ supersede)
- ฉบับนี้ **docs-only** — ไม่มีโค้ดแอป/ migration/ compose ถูกแก้ในรอบนี้

## 6. แหล่งอ้างอิง

| แหล่ง | ใช้เป็น |
|---|---|
| `stand-green.singto1597.xyz` | UX เป้าหมาย (5 แท็บ, โรงหนัง, ฟิล์มเฟรม, แกลเลอรี) |
| `~/ops/deploy/piriyalai-green-cheer-stand/` | ข้อมูล legacy และบทเรียนกติกาเวลาใน repo `piriyalai-green-cheer-stand` (ดูหัวข้อ 9 ใน [สเปกแสตนเชียร์](SPEC.md)) พร้อม `CLAUDE.md`, `tools/data/README.md` และ `assets/css/app.css` |
| `backend/core/init_db.py` (014–021) | ตาราง cheering เดิมที่ต้อง map/แทนที่ |
| `backend/services/viewer_service.py`, `backend/core/cheering.py` | พฤติกรรม seat-scoped/dual-hand ที่ต้องรักษา |
| `frontend/src/views/admin/TimelineStudio.vue`, `views/viewer/*` | ฟีเจอร์แก้ไข/viewer เดิมที่ต้องเขียนใหม่ |

> **อัปเดต 2026-12-02 (ADR-014):** legacy cheering ถูกถอดออกจาก **UI/API ของ Pixel** แล้ว
> (สร้างไม่ได้/แสดงไม่ได้/เรียนไม่ได้) แต่ **คงตารางและข้อมูลใน `public.*` ไว้** เพื่อรอ importer
> ใน Phase 7 · ห้าม drop โดยไม่มี backup

## 7. Non-goals ของ v1

- ไม่แยก process/DB/stack ใหม่ (ตาม ADR-001)
- ไม่รองรับ OAuth/Service Account ของ Google (ADR-006)
- ไม่ทำ real-time multiplayer editing (optimistic version + refresh เท่านั้น)
- ไม่มีแอปมือถือ native — PWA/เว็บตอบสนองเท่านั้น
- ไม่ย้าย/decommission โหมด cheering เดิมในรอบนี้ (แผนอยู่ใน `IMPORT-AND-MIGRATION.md`)
