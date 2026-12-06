# Stand Studio Implementation — Phase Execution & Review Conventions

> โฟลเดอร์นี้เก็บแผนการลงมือทำรายเฟสของ **Stand Studio Redesign (Phase 1–6)** ตาม [ROADMAP.md](../ROADMAP.md)
> **กฎ Just-In-Time Planning:** **ห้าม**สร้างไฟล์แผนละเอียดของทุกเฟสล่วงหน้า ให้สร้างไฟล์ `phase-<N>-<slug>.md` เฉพาะตอนกำลังจะเริ่มลงมือทำเฟส `N` หลังตรวจโค้ดจริงของ revision ปัจจุบันแล้วเท่านั้น เพื่อไม่ให้แผนคลาดเคลื่อนจากโค้ด (ตาม `CLAUDE.md` กฎข้อ 4)

---

## 1. โครงสร้างและชื่อไฟล์แผนรายเฟส

เมื่อเริ่มแต่ละเฟส ให้สร้างไฟล์เดียวในโฟลเดอร์นี้ตามชื่อมาตรฐาน:
- [`phase-01-backend.md`](phase-01-backend.md)
- [`phase-2-frontend-parity-management-ui.md`](phase-2-frontend-parity-management-ui.md)
- [`phase-3-studio-mvp.md`](phase-3-studio-mvp.md)
- [`phase-4-advanced-studio.md`](phase-4-advanced-studio.md) — ดำเนินการแล้ว รออนุมัติและ Git checkpoint. ดู [รายงานปิดเฟส](phase-4-advanced-studio.md#10-phase-completion-and-handoff).
- [`phase-5-live-conductor-review-printing.md`](phase-5-live-conductor-review-printing.md) — ชุดตรวจ local ผ่านแล้ว รออนุมัติและ Git checkpoint. ดู [รายงานตรวจรับ](phase-5-live-conductor-review-printing.md#10-phase-completion-and-handoff).
- [`phase-6-regression-benchmark-signoff.md`](phase-6-regression-benchmark-signoff.md) — ดำเนินการแล้วและแก้ข้อบกพร่องจาก independent review. เกณฑ์เรนเดอร์ 500 ที่นั่งและ visual acceptance ยังเปิดอยู่ รอ targeted re-review, final approval และ Git checkpoint. ดู [รายงานปิดงาน](phase-6-regression-benchmark-signoff.md#11-completion-report-after-independent-review).

---

## 2. หัวข้อบังคับในทุกไฟล์ `phase-<N>-*.md`

1. **Goal & Entry Criteria** — เป้าหมายของเฟสและยืนยันว่าเฟสก่อนหน้า (`N-1`) ผ่าน Acceptance Gate ครบแล้ว
2. **Codebase Verification (Rule 4 Check)** — ระบุ commit/branch ฐาน พร้อมตรวจสอบชื่อตาราง, คอลัมน์, route, permission และ test files จริงก่อนเขียนแผน
3. **Canonical Spec References** — อ้างอิงหัวข้อที่เกี่ยวข้องใน [TIMELINE-SPEC.md](../TIMELINE-SPEC.md), [DATA-MODEL.md](../DATA-MODEL.md), [API-SPEC.md](../API-SPEC.md), [UI-SPEC.md](../UI-SPEC.md), [ARCHITECTURE.md](../ARCHITECTURE.md) และ [DECISIONS.md](../DECISIONS.md) (ห้ามคัดลอกสเปกซ้ำ)
4. **Exact File Change List** — แยก `[NEW]` / `[MODIFY]` / `[DELETE]` ครบทุกไฟล์ทั้งโค้ดและเทสต์
5. **Continuity & Rollback Notes** — อ้าง ARCHITECTURE §10 สำหรับ Phase 1 rollout/rollback และคง Legacy Drawer ให้เข้าถึงสำหรับเพลงที่ยังไม่แปลงตาม ROADMAP Phase 3.
6. **Acceptance Gate & Exact Verification Commands** — คำสั่งทดสอบที่ต้องรันจริงและผ่าน 100% ก่อนปิดเฟส

---

## 3. กติกาการลงมือทำและ Review Checklist

### 3.1 Execution Guardrails
- **ทำทีละเฟสอย่างเคร่งครัด:** ห้ามรื้อโค้ดทั้งระบบในครั้งเดียว และห้ามเริ่มเฟส `N+1` จนกว่าเฟส `N` จะผ่าน Verification Commands ทั้งหมด
- **รักษา Separation Contract (`SEP-1..8`):** ไม่แตะตาราง/service/UI โดเมนของ Pixel; ทุก SQL ของ stand ใช้ `stand.*` และทุก `entity_type` ของ audit ขึ้นต้นด้วย `stand.`
- **Migration Safety:** ห้ามใช้ `CREATE INDEX CONCURRENTLY` ใน migration ของ `core/migrations.py`; migration ใหม่ต้องเป็น additive และรันผ่าน test harness
- **Cross-Language Parity (เริ่มตั้งแต่ Phase 2 เป็นต้นไป):** ใน Phase 1 สร้าง Python Authoritative Compiler + `backend/tests/fixtures/stand_timeline_golden.json` (ตาม TIMELINE-SPEC §8); เมื่อ TypeScript Preview Compiler เข้าสู่ repo ใน **Phase 2** เป็นต้นไป ทุกการแก้กฎคอมไพล์ต้องอัปเดตทั้ง `timeline_compiler.py`, `timelineCompiler.ts` และ `stand_timeline_golden.json` ไปพร้อมกัน
- **Pre-Implementation Contract Closure vs Implementation:** เอกสารสัญญาใน `docs/5-cheer-stand/` ปิดเฉพาะข้อกำหนดทางสถาปัตยกรรม (**ห้ามอ้างว่าบั๊กหรือความเสี่ยงระดับ runtime ถูกแก้แล้วเพียงเพราะแก้เอกสาร**) — ทุกข้อกำหนดที่ปิดใน [architecture-review-resolution.md](architecture-review-resolution.md) ต้องผ่านโค้ดจริงและชุดทดสอบจริงตาม Target Phase ของข้อนั้น
- **Change Control:** หากค้นพบข้อจำกัดใหม่ที่เปลี่ยนการตัดสินใจสถาปัตยกรรม ให้เพิ่ม ADR ใหม่ต่อท้าย [DECISIONS.md](../DECISIONS.md) (ห้ามแก้ ADR เก่า) และอัปเดตเอกสาร canonical ก่อนหรือพร้อมโค้ด

### 3.2 Mandatory Verification Gates ก่อนปิดเฟส
- **Backend (เมื่อแก้ `backend/`):**
  ```bash
  docker compose -f docker-compose.test.yml up -d test_db test_redis
  docker compose -f docker-compose.test.yml run --rm test_runner pytest <target_tests>
  ```
- **Frontend (เมื่อแก้ `frontend/` — ต้องผ่านครบ 4 ด่าน + E2E ที่เกี่ยวข้อง):**
  ```bash
  cd frontend && npm run type-check && npm run lint && npm run test:unit && npm run build
  ```
- **Cross-Module Sign-Off (Phase 6):** รัน `pytest` ทั้งหมด + Frontend 4 ด่าน + `npm run test:e2e` ทั้งหมด + Manual Acceptance Checklist ครบ 5 บทบาท

### 3.3 Doc-Sync Checklist หลังปิดแต่ละเฟส
- [ ] เปลี่ยนเครื่องหมายสถานะของรายการที่เสร็จแล้วจาก `📋 Accepted (Phase N)` เป็น `✅ Implemented` ใน `ROADMAP.md` และไฟล์สเปกที่เกี่ยวข้อง (`DATA-MODEL.md`, `API-SPEC.md`, `UI-SPEC.md`, `ARCHITECTURE.md`)
- [ ] ตรวจ `git diff --stat` ว่าไม่มีไฟล์นอกขอบเขตเฟสหรือซากไฟล์ชั่วคราวหลุดเข้ามา
- [ ] บันทึกผลคำสั่ง verification ที่รันจริงในสรุปปิดเฟส / PR
