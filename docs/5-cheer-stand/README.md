# ระบบแสตนเชียร์ (Cheer Stand & Stand Studio) — ชุดเอกสารสเปก

> **สถานะ:** Phases 1–3 Implemented & Verified · Phases 4–6 Implemented, pending final approval and Git checkpoint. Phase 6 performance and visual sign-off remain open. · **เจ้าของ:** ทีมพัฒนา Pixel Stand. ดูผลตรวจรับใน [ROADMAP.md](ROADMAP.md).
> **ขอบเขต:** ระบบแสตนเชียร์แบบมีหลังบ้าน อยู่ในระบบเดียวกับ Pixel Stand (API เดียวกัน)
> แต่แยก **ตารางข้อมูล**, **service ฝั่ง backend** และ **หน้าเว็บ/หน้าตา** ของตัวเอง
> **ที่มา:** แทนที่โหมด `events.project_mode = 'cheering_stand'` (migrations 014–021) ด้วยโมดูล `stand` ที่แยกขาด และต่อยอดสู่ **Stand Studio Redesign (Premiere Pro NLE + Hybrid Theme + Live Conductor)** ตาม ADR-015..019

---

## 1. ชุดเอกสารนี้คืออะไร

ชุดเอกสารนี้เป็น **แหล่งอ้างอิงเดียว (source of truth)** สำหรับลงมือสร้างโมดูลแสตนเชียร์ในรอบถัดไป
ครอบคลุม: สถาปัตยกรรม, data model, API, UI, exports, import ข้อมูลเดิม และ roadmap

หลักการใหญ่ที่ทุกฉบับต้องสอดคล้องกัน:

1. **ระบบเดียว** — FastAPI app เดิม, JWT/session เดิม, `/api/v1` เดิม, compose/stack เดิม
2. **ตารางแยก** — ข้อมูล stand ทั้งหมดอยู่ใน Postgres schema `stand` ไม่แตะตารางโดเมนของ Pixel
3. **service แยก** — backend เป็นโมดูล `stand` ของตัวเอง (`routers/stand/`, `services/stand/`, ...)
4. **หน้าใหม่** — frontend เป็นชุดหน้า/ธีม/คอมโพเนนต์ของ stand เอง ไม่ใช้ UI ตั้งค่า/แสดงผลของ Pixel (`SEP-5`)
5. **Hybrid Theme + NLE Studio (ADR-015, ADR-016)** — หน้าจัดการ/พิมพ์/มือถือน้องใช้โทนสว่าง `.stand-root` สบายตา; หน้าเต็มจอ `StandStudioView` และ `LiveConductorView` ใช้ `.stand-studio-dark` ระดับสตูดิโอตัดต่อ

### สถานะปัจจุบัน (Implemented vs Accepted)
- **`✅ Implemented` (Baseline `023`–`030` + Phases 1–6):** Schema `stand` (`023`–`026`, `030_stand_rehearsal.py`, `031_stand_studio_timeline.py`), Rollout/Deploy Guards (`rollout.py`, `stand_rollout_031.py`, `stand-deploy-guard.sh`), Dual-Runtime Python↔TypeScript Timeline Compiler + 18 Shared Golden Fixtures + 150-Seat Performance Benchmark (`timeline_compiler.py`, `timelineCompiler.ts`, `stand_timeline_golden.json`, `stand_benchmark_150.json`), Web Audio Lookahead Metronome (`playbackRate` `0.5x..1.15x`) & Tap Tempo (`metronome.ts`), Normalized ESLint Stand/Pixel Boundary (`stand/no-pixel-imports`), Shared Write Guard/Lock Order & Typed `030`-Compatible Rehearsal/Live/Row-Sheet/Patterns/Trash/Swap-History APIs, Hardened Student Review + Early Frontend Cache Security Patch (`reviewCache.ts`, `auth.ts`, `SeatReview.vue`), `green_import.py`, App Launcher (`/launcher`), Clean 5-Tab Management UI (`StandShell`, `StandView`, `SongbookView`, `GalleryView` 3-Mode A4 Print, `AnalyticsView`, `BadgesView`, `SettingsView`), Full-screen **Stand Studio MVP + Advanced Phase 4** (`/stand/:projectId/studio/:songId`, `.stand-studio-dark`, `StandStudioView`, `useStudioEditor`, `studioOps`, `studioAdvancedOps`, `studioDraftCache`, `StudioAssetBin` + แท็บแพทเทิร์น Copy-on-Apply OCC, `StudioInspector`, `StudioTimeline` + `Quick Step Table` + interactive `overlay_tracks`/`sections`/`Ripple`/`Rolling`/`Sync-Lock`, `StudioWaveModal` + `Bake Wave`), Full-screen **Live Conductor** (`/stand/:projectId/live`, `.stand-studio-dark`, `LiveConductorView`, `useLiveConductor`, `liveHelpers`), Student Review Live Sync + Open-Overview Recheck (`useStudentLiveSync`, `SeatReview`), Permanent Legacy Fallback (`LegacyCueSheetDrawer.vue`), และ **Phase 6 Cross-Module Regression, Performance Benchmarks & 5-Role Sign-Off** ([รายงานผล](implementation/phase-6-regression-benchmark-signoff.md))
- **`⏸️ Deferred (Post-Redesign Gate)`:** ดูรายการที่แยกเกณฑ์รับงานใน [ROADMAP.md §4](ROADMAP.md#4-post-redesign--deferred-gate-%EF%B8%8F-deferred) และ [SPEC.md §11.2](SPEC.md#112-post-redesign--deferred-acceptance-scenarios-%EF%B8%8F-deferred-gate)

## 2. ลำดับการอ่าน

| ลำดับ | ไฟล์ | ใช้ทำอะไร |
|---|---|---|
| 1 | `README.md` (ไฟล์นี้) | ดัชนี + glossary + กติกา + ภาพรวมสถานะ |
| 2 | `DECISIONS.md` | บันทึกการตัดสินใจ (ADR-001..019) ที่ปิดประเด็นสถาปัตยกรรมและผลการ Review |
| 3 | `SPEC.md` | ขอบเขต, lifecycle, FR/NFR, timing, anti-leak, acceptance, traceability |
| 4 | `TIMELINE-SPEC.md` | **Canonical Contract** ของ `TimelineSourceDoc v1`, กติกา NLE, Compiler Python↔TS และ Golden Fixtures |
| 5 | `ARCHITECTURE.md` | โครงโมดูลในระบบเดิม, Live Sync Polling, Offline Cache, boundary rules, รัน/ทดสอบ |
| 6 | `DATA-MODEL.md` | schema `stand` ฉบับ canonical (ตาราง `023`–`026`, `030`, `031` / enum / constraint) |
| 7 | `API-SPEC.md` | resource catalogue `/api/v1/stand/*` + permissions + error codes |
| 8 | `UI-SPEC.md` | Hybrid Theme tokens (`.stand-root` + `.stand-studio-dark`), 5 แท็บ, NLE Studio, Live Conductor, `SeatReview` |
| 9 | `EXPORTS.md` | ใบพิมพ์ A4 หน้าเว็บ + แผนไฟล์ส่งออก ARQ Worker 5 ชุด |
| 10 | `IMPORT-AND-MIGRATION.md` | `green_import.py`, Studio auto-hydration, mapping legacy + ตารางเดิม → `stand.*`, cutover |
| 11 | `ROADMAP.md` | ลำดับเฟส Redesign Phase 0–6, baseline ที่เสร็จแล้ว, exit criteria, test strategy |
| 12 | `implementation/README.md` | กติกาการเขียนแผนรายเฟสแบบ Just-In-Time และการตรวจรับแต่ละเฟส |
| 13 | `implementation/architecture-review-resolution.md` | ผล review/re-review ทั้ง 18 Findings และ phase gates ตาม ADR-019 |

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

> กติกา: **enum/ตาราง นิยามครั้งเดียวใน `DATA-MODEL.md`** · **Timeline/Compiler นิยามครั้งเดียวใน `TIMELINE-SPEC.md`** ·
> **endpoint/error นิยามครั้งเดียวใน `API-SPEC.md`** · **visual token นิยามครั้งเดียวใน `UI-SPEC.md` §2** · ฉบับอื่นอ้างอิง ไม่ copy นิยามซ้ำ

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
| สถานะคุมสด | Live state `stand.live_state` | เพลง/release/คิว/mode/seq ที่ผู้กำกับกำลังรันอยู่ (`ADR-017`) |
| วงจรชีวิตงาน | Lifecycle | `preparation` / `rehearsal` / `lockdown` / `showcase` |
| เอกสารไทม์ไลน์ต้นฉบับ | `TimelineSourceDoc v1` | Source of Truth ใน `stand.songs.timeline_meta` คอมไพล์ทางเดียวสู่ `frames` + `release` (`TIMELINE-SPEC.md`) |
| ฉบับเผยแพร่ | Release Snapshot `stand.songs.release` | Snapshot เดียวต่อเพลงพร้อม UUIDv4 `release_id` ที่ `SeatReview` อ่าน (ห้าม publish ทับระหว่างซ้อมสด) |
| จอกำกับซ้อมสด | Live Conductor `LiveConductorView` | หน้าเต็มจอโทนมืดสำหรับรันคิว `NOW/NEXT` แบบ `Manual/Hold` หรือ `Local Auto-BPM` |

**แกนที่นั่ง (ระบบแสตน):** ค่าเริ่มต้น **แถว (Y) = ตัวเลข 1–10** (`row_label_style='numeric'`, ล่าง→บน)
และ **หลัก (X) = ตัวอักษร A–O** (`col_label_style='alpha'`, ซ้าย→ขวา) — ตาม `stand-green`
⇒ "A1" = **หลัก A + แถว 1** (ล่างซ้าย) · แกน/ทิศทางปรับได้ต่อ layout แต่ต้องตรงกันระหว่าง UI/API/import

> ⚠️ อย่าสับสนกับแกนของ Pixel card-stunt (แถว=ตัวอักษร · หลัก=ตัวเลข) — ระบบแสตนใช้คนละแกนตาม reference

**พิกัดภายใน:** เก็บเป็น index 0-based `row_index` (0 = แถวล่างสุด) และ `col_index` (0 = ซ้ายสุด)
ส่วนป้ายที่มนุษย์เห็นแปลงจาก `row_direction`/`col_direction` และสไตล์ป้าย (ดู `DATA-MODEL.md` §1.1)

## 5. กติกา change-control

- เพิ่ม/แก้ requirement ต้องอัปเดต `SPEC.md` §7 และ traceability matrix ใน §12
- เปลี่ยนสคีมาไทม์ไลน์/กฎคอมไพล์/เพดานเอกสาร → แก้ `TIMELINE-SPEC.md` ก่อน แล้วตามด้วย golden fixtures
- เปลี่ยนตาราง/enum → แก้ `DATA-MODEL.md` ก่อน แล้วตามด้วย API/UI ที่อ้างถึง
- เปลี่ยน endpoint/error → `API-SPEC.md` เท่านั้น
- เปลี่ยนสี/ฟอนต์/ขนาด/องค์ประกอบ → `UI-SPEC.md` §2 เท่านั้น
- ทุกการตัดสินใจเชิงสถาปัตยกรรมใหม่ → เพิ่ม ADR ต่อท้าย `DECISIONS.md` (ห้ามแก้ ADR เก่า ให้ supersede)
- รายละเอียดการลงมือทำแต่ละเฟสให้ยึดกติกาใน `implementation/README.md` (สร้างแผนรายเฟสแบบ Just-In-Time ก่อนเริ่มเฟสนั้น)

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
