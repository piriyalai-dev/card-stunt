# Phase 6 Implementation Plan — Cross-Module Regression, Performance Benchmark & Stand Studio Sign-Off

> **สถานะ:** Implemented · Independent review fixes ready for targeted re-review · Sign-off open. See [completion report](#11-completion-report-after-independent-review).
> **ฐานโค้ดอ้างอิง:** Branch `main` @ `d79d93c` (Merge PR #38 `feat/stand-phase3-studio-mvp`) + combined Phase 4–5 working tree (`30` modified, `15` untracked = `45` paths; local checks passed per [phase-5-live-conductor-review-printing.md §10](phase-5-live-conductor-review-printing.md#10-phase-completion-and-handoff), final approval & Git checkpoint pending)
> **ขอบเขต:** ส่งมอบ **Phase 6** ตาม [ROADMAP.md](../ROADMAP.md) — Cross-Module Regression ทั้งระบบ (รวมฝั่ง Pixel Stand เดิมทั้งหมด), Dual-Runtime Compiler & DOM Frame-Switch Performance Benchmark (`< 3ms` / `< 16ms`), Real-Backend Sustained Live Polling Latency (`p95 <= 2.5s`), และ Stand Studio Redesign v2.1 Sign-Off ครบ **`SPEC.md` §11.1 (Scenarios 1–8)** + **5-Role Acceptance Checklist**
> **ขอบเขตที่อนุมัติ:** แผนเดิมจำกัดการแก้ไว้ที่ verification และเอกสาร. การปรับประสิทธิภาพที่ได้รับอนุมัติใน [§10.4](#104-approved-resolution-option-a-zero-architecture-change-optimizations--final-6b6c-results-2026-12-06) และการแก้ข้อบกพร่องใน [§11](#11-completion-report-after-independent-review) อยู่ในโมดูล Stand และใช้สถาปัตยกรรมเดิม.
> §§1–7 retain the original plan. §8 records the effective acceptance criteria including the approved Option A split between TypeScript preview and Python server timing.

---

## 1. Goal & Entry Criteria

### 1.1 เป้าหมายของ Phase 6

1. **Cross-Module Regression Assurance (Zero Pixel Impact — `SEP-1..8`):**
   - ยืนยันว่าการเปลี่ยนแปลงตลอด Stand Studio Redesign (Phases 1–5) ไม่ก่อให้เกิด regression ใดๆ ในระบบ Pixel Stand เดิม ทั้ง backend (`28` non-stand pytest files + `9` stand pytest files = `37` files), deploy/rollback guard (`scripts/test-stand-deploy-guard.sh`), frontend 4 mandatory gates (`vue-tsc`, `oxlint`+`eslint`+`stand/no-pixel-imports`+`lint:colors`+`lint:palette`, `41` Vitest files, `vite build`) และ frontend E2E (`7` Pixel Playwright specs + `stand-review.spec.ts` + `stand-real-backend.spec.ts`).
2. **Quantified Performance Benchmarks (`NFR-PERF-1..4`, `ADR-016`, `ADR-017`, `ADR-018`):**
   - **Dual-Runtime 150-Seat Compile (`< 3ms`):** วัดเวลาคอมไพล์ผัง `10×15` (`150` ที่นั่ง, อุปกรณ์ 2 มือ, โซน, หลาย base clips, lyrics, overlay tracks และ wave) บนทั้ง Python Authoritative Compiler (`compile_timeline`) และ TypeScript Preview Compiler (`compileTimeline`) จาก shared fixture เดียวกัน พร้อมตรวจ canonical output parity และตรวจ fast-fail ของ pre-materialization expansion caps (`<= 1,024` slices, `<= 250,000` ops, `TIMELINE-SPEC.md` §7.2).
   - **Browser Frame-Switch (`150–500` Seats `< 16ms`) & Playhead `60fps`:** วัดเวลาสลับคิวจริงใน Chromium บน `StandStudioView` (`RehearsalSeatGrid.vue` + `v-memo`) ที่ `150` ที่นั่ง (`10×15`) และ `500` ที่นั่ง (`20×25`) ให้ได้ `< 16ms`, ตรวจ `v-memo` DOM stability และ playhead `transform: translate3d(...)` 60fps โดยไม่ re-compile ระหว่าง playback, และเก็บค่า advisory probe ที่ `1,000+` ที่นั่ง (`25×40`) เพื่อยืนยันเกณฑ์ `ADR-016` (ไม่แยก `<canvas>` เว้นแต่ผัง `> 1,000` ช่องเกิน `16ms`).
   - **Sustained Live Polling Latency (`p95 <= 2.5s`) & API Budgets (`NFR-PERF-2..4`):** วัดความหน่วง end-to-end จาก Conductor `PUT /live` → FastAPI `031` + PostgreSQL + Redis → Student `SeatReview` (`2s` adaptive poll) ต่อเนื่องอย่างน้อย `20` การเปลี่ยนคิวบนผัง `150` ที่นั่ง ยืนยัน **`p95 <= 2,500ms`**, **0 `429` rate-limit errors**, และตรวจ `NFR-PERF-2` (`admin p95 < 300ms`, `student review p95 < 400ms`) + `NFR-PERF-3` (student payload `<= 200 KB`).
3. **Stand Studio Redesign v2.1 Sign-Off (`SPEC.md` §11.1 Scenarios 1–8 & 5 Roles):**
   - ปิดหลักฐานตรวจรับครบทุกข้อ 1–8 ใน `SPEC.md` §11.1 และครบทั้ง 5 บทบาทการใช้งานจริง (`Head`, `Designer`, `Drummer / Vocal Lead`, `Row Staff / Logistics`, `Student`) ทั้งแบบ Real-Backend E2E อัตโนมัติและ Manual / Visual QA Checklist (`UI-SPEC.md` §16–§17) พร้อมแยกขอบเขต Post-Redesign / Deferred (`ROADMAP.md` §4, `SPEC.md` §11.2, Findings `#17`–`#18`) อย่างชัดเจน.

### 1.2 Entry Criteria (ต้องครบก่อนเริ่ม Subphase `6A`)

- [ ] **Phase 4–5 Final Approval & Git Checkpoint:** บันทึกผล review ขั้นสุดท้าย, ได้รับอนุมัติ, และสร้าง Git checkpoint ของ working tree Phase 4–5 ปัจจุบัน (`45` paths บน `main` @ `d79d93c`) ก่อนเริ่มเพิ่มไฟล์ Phase 6 — เพื่อไม่ให้ diff ของ Phase 6 ปนกับโค้ดฟีเจอร์ Phase 4–5 และสามารถ revert Phase 6 ได้อิสระ 100% ([Phase 5 Handoff §10.3](phase-5-live-conductor-review-printing.md#103-handoff-to-phase-6))
- [ ] **Plan Approval:** ได้รับการอนุมัติแผน `phase-6-regression-benchmark-signoff.md` ฉบับนี้ (รวมการตัดสินใจเรื่อง CI vs Sign-Off timing threshold ใน §7.4)
- [ ] **Local Real-Backend Environment Ready:** PostgreSQL `test_db` (`5436`), Redis `test_redis` (`6380`), และ local FastAPI `031` (`ENV=test`, `STAND_STUDIO_V1_WRITES_ENABLED=true`) พร้อมสำหรับรัน real-backend sign-off และ sustained polling benchmark

---

## 2. Codebase Verification (`CLAUDE.md` Rule 4 Check)

ผลการตรวจโค้ดจริง ชุดทดสอบ และสถานะ repo ณ `main` @ `d79d93c` (+ Phase 4–5 working tree):

| ส่วนระบบ | ไฟล์จริงที่ตรวจสอบ | ข้อเท็จจริงที่ยืนยันแล้วซึ่งกำหนดดีไซน์ Phase 6 |
|---|---|---|
| Git Revision & Working Tree | `git status --short`, `git log -n 8 --oneline` | `HEAD` อยู่ที่ `d79d93c` (Merge PR #38 Phase 3). working tree มี `30` modified + `15` untracked = `45` paths ของ Phase 4–5 โดย **0 ไฟล์ backend production, 0 migrations และ 0 ไฟล์ Pixel domain ถูกแก้**. ต้อง checkpoint Phase 4–5 ก่อนลงมือทำ Phase 6 |
| Backend Test Suite Inventory | `backend/tests/test_*.py` (`37` files), `backend/tests/conftest.py`, `docker-compose.test.yml` | มี `37` ไฟล์เทสต์ทั้งหมด: **`9` Stand files** (`test_stand_boundary.py`, `test_stand_catalog.py`, `test_stand_concurrency.py`, `test_stand_layouts.py`, `test_stand_live.py`, `test_stand_migration_031.py`, `test_stand_projects.py`, `test_stand_rehearsal.py`, `test_stand_timeline_compiler.py`) + **`28` Pixel/core files**. `conftest.py` ตรวจ `_PUBLIC_TABLES` และ `_STAND_TABLES` (`20` ตาราง) พร้อม TRUNCATE ทุก test. รันได้ทั้ง `docker compose -f docker-compose.test.yml run --rm test_runner pytest` และ host `.venv` กับ `test_db:5436` + `test_redis:6380` (อ้าง `ARCHITECTURE.md` §8 เรื่อง Docker ไม่มี DNS บนเครื่องนี้) |
| Deploy & Rollback Guard | `scripts/stand-deploy-guard.sh`, `scripts/test-stand-deploy-guard.sh` | มีชุดทดสอบอัตโนมัติสำหรับตรวจ `STAND_STUDIO_V1_WRITES_ENABLED`, `STAND_WRITES_PAUSED`, `docker-compose.app.yml`, และ `rollback.sh` (reject image `030` หลัง activate, อนุญาต image `031` และ pre-activation `030`) — รวมเข้า Subphase `6A` |
| Dual-Runtime Compilers & Golden Fixtures | `backend/core/stand/timeline_compiler.py` (`compile_timeline`), `frontend/src/lib/stand/timelineCompiler.ts` (`compileTimeline`), `backend/tests/fixtures/stand_timeline_golden.json` (`18` cases) | ทั้ง Python และ TypeScript มี pure entry points ที่รับ `(doc, bpm, meter, count_in_beats, lyrics, layout, zones_by_id, kit)` และบังคับ caps เดียวกัน (`MAX_COMPILED_SLICES=1_024`, `MAX_WORK_OPS=250_000`, `MAX_ISSUES_RETURNED=200`, `MAX_RELEASE_BYTES=4 MiB`). ยังไม่มี shared **150-seat benchmark fixture** หรือ benchmark test ในทั้งสองภาษา → สร้างใน Subphase `6B` |
| SeatGrid DOM + `v-memo` & Playhead | `frontend/src/components/stand/RehearsalSeatGrid.vue` (`L315-360`), `frontend/src/__tests__/standSeatGridMemo.spec.ts`, `frontend/src/composables/stand/useStudioEditor.ts`, `frontend/src/components/stand/studio/StudioTimeline.vue` | `RehearsalSeatGrid.vue` ใช้ `v-memo` 15 dependencies ต่อปุ่มที่นั่ง (สี, onion, selection, issue, badge, focus, reverse, blocked, zone overlay). `standSeatGridMemo.spec.ts` ตรวจความถูกต้องบนผัง `2×2` เท่านั้น ยังไม่มี Chromium benchmark ที่ `150` (`10×15`), `500` (`20×25`), และ `1,000+` (`25×40`) ที่นั่ง → สร้างใน Subphase `6C` |
| Frontend Unit & E2E Inventory | `frontend/package.json`, `frontend/vitest.config.ts`, `frontend/playwright.config.ts`, `frontend/eslint.config.ts`, `frontend/src/__tests__/*.spec.ts` (`41`), `frontend/e2e/*.spec.ts` (`9`) | `41` Vitest files (`457` tests). `9` E2E specs: **`7` Pixel specs** (`admin-seat-viewer`, `admin`, `phase5`, `positions`, `stadium-preview`, `staff-seats`, `viewer`) + **`2` Stand specs** (`stand-review.spec.ts` `20` cases; `stand-real-backend.spec.ts` `4` real-backend cases). `eslint.config.ts` บังคับ `stand/no-pixel-imports` และ `playwright/no-skipped-test` (มี `1` pre-existing warning ที่ `e2e/stand-real-backend.spec.ts:13` — จึงควรเพิ่ม real-backend Phase 6 cases ใน `stand-real-backend.spec.ts` แทนการสร้างไฟล์ใหม่ที่มี `test.skip` เพิ่ม warning!) |
| Roles & Permission Mapping | `backend/config/stand_roles.json`, `backend/core/stand/constants.py`, `docs/5-cheer-stand/API-SPEC.md` §2.2 | DB `stand.members.role` มี 4 ค่า (`head`, `designer`, `staff`, `student`) โดย `designer` มี `STAND_LIVE` แล้วตั้งแต่ Phase 1. 5 บทบาทตรวจรับใน `ROADMAP.md` Phase 6 แมพเข้า role จริงดังนี้: `Head`→`head`, `Designer`→`designer`, `Drummer / Vocal Lead`→`staff` (ใช้ `STAND_LIVE` + Songbook + Gallery Mode 3), `Row Staff / Logistics`→`staff` (ใช้ Analytics + Badges read-only + Gallery Mode 2), `Student`→roster-assigned student (บวกบัญชีไม่มีที่นั่งสำหรับตรวจ zero-seat `403`) |
| Live Rate Limits & Sustained Polling | `backend/routers/stand/rehearsal_router.py`, `backend/tests/test_stand_live.py`, `frontend/src/composables/stand/useLiveConductor.ts`, `frontend/src/composables/stand/useStudentLiveSync.ts` | Live rate limits: `180 req/min/user/layout` (conductor `PUT /live` + heartbeat), `60 req/min/user` (student `/review/{slug}/live`). Phase 5 เก็บได้เพียง 1-shot timing (`281ms`). ยังไม่มี sustained multi-step `p95 <= 2.5s` measurement บน real backend → สร้างใน Subphase `6D` |

---

## 3. Canonical Spec References

| เอกสาร | หัวข้อที่เป็นแหล่งอ้างอิงหลักสำหรับ Phase 6 |
|---|---|
| [ROADMAP.md](../ROADMAP.md) | Phase 6 Scope, Dependencies, Verification Commands, §3 Test Strategy & Verification Matrix, §4 Post-Redesign / Deferred Gate |
| [SPEC.md](../SPEC.md) | §5 (`SEP-1..8`), §6 (Lifecycle 4 โหมด), §8 (`NFR-PERF-1..4`, `NFR-OFFLINE-1`, `NFR-A11Y-1`, `NFR-TYPO-1`, `NFR-AUDIT-1`, `NFR-COMPAT-1`, `NFR-SEC-1`), §10 (Anti-leak), **§11.1 (Stand Studio Redesign Sign-Off Scenarios 1–8)**, §11.2 (Deferred Gate) |
| [TIMELINE-SPEC.md](../TIMELINE-SPEC.md) | §1.2 (Integer Half-Up timing), §4 (Two-Register Reducer), §5 (Deterministic compiler), §7.2 (Document Size, Byte & Pre-Materialization Expansion Budgets), §8 (18 Shared Golden Fixtures) |
| [API-SPEC.md](../API-SPEC.md) | §1 (Ingress Limits), §2.2–§2.3 (Role × Lifecycle Matrix & Unified Lock Order), §4.9 (Live Sync & Published Snapshot), §4.14 (Active Rehearsal/Studio/Review/Row-Sheet API), §5 (Anti-Leak & `overview_enabled` Allowlist), §6 (Rate Limits & Cache Revocation) |
| [UI-SPEC.md](../UI-SPEC.md) | §2 (Hybrid Theme `.stand-root` + `.stand-studio-dark`), §5.4 (`LiveConductorView`), §7 (`GalleryView` 3-mode A4 printing), §11 (`StandStudioView`), §12 (`SeatReview`), §13.1 (SeatGrid Performance & `> 1,000` Seat `<canvas>` Gate), §16 (Accessibility & Thai Typography), §17 (Visual QA Checklist) |
| [ARCHITECTURE.md](../ARCHITECTURE.md) | §5 (Live Sync Adaptive Polling), §6 (Frontend 3-Layer Model & Cache Revocation / Finding #2), §7 (Backend & Frontend Boundary Enforcement), §8 (Local Dev & Test Harness), §10 (Deploy & Writer-Compatibility Rollout Gate) |
| [DECISIONS.md](../DECISIONS.md) | `ADR-001`..`ADR-019` (โดยเฉพาะ `ADR-014` Pixel separation, `ADR-015` Hybrid Theme, `ADR-016` Canonical Beat Timeline & `<canvas>` threshold, `ADR-017` Adaptive HTTP Polling & 12h Warm-Cache, `ADR-018`/`ADR-019` Contract Closure) |
| [architecture-review-resolution.md](architecture-review-resolution.md) | §2–§3 Disposition ของ Findings `#1`–`#16` (verify runtime evidence ครบทุกข้อ) และ Deferred re-entry gates ของ `#17`–`#18` |
| [implementation/README.md](README.md) | §2 โครงสร้างไฟล์แผน, §3.2 Mandatory Verification Gates (Phase 6 Cross-Module Sign-Off), §3.3 Doc-Sync Checklist |

---

## 4. Scope Boundaries (In-Scope vs Out-of-Scope & Deferred Gate)

| หมวดงาน | ในขอบเขต Phase 6 (แผนนี้) | นอกขอบเขต Phase 6 (ห้ามทำ / `⏸️ Deferred`) |
|---|---|---|
| Cross-Module Regression | รัน `pytest` ทั้ง `37` ไฟล์ (รวม Pixel ทั้งหมด), `test-stand-deploy-guard.sh`, Frontend 4 Gates, Full Mocked E2E (`9` ไฟล์รวม Pixel `7` ไฟล์), และ Real-Backend E2E (`031` + PG + Redis) | ห้ามแก้ logic/schema/UI ของ Pixel Stand เดิม หรือแก้ architecture ที่อนุมัติแล้ว |
| Performance Benchmark | 150-seat Dual-Runtime compile `< 3ms` (Python + TS shared fixture) + pre-materialization fast-fail; Chromium DOM frame-switch `< 16ms` ที่ `150` & `500` ที่นั่ง + `60fps` `translate3d` playhead + advisory `1,000+` seat probe; Real-Backend sustained live polling `p95 <= 2.5s` (`>= 20` transitions, `0` `429`) + `NFR-PERF-2/3` | ห้ามสร้าง `<canvas>` SeatGrid renderer ใน Phase 6 (หาก `150–500` เกิน `16ms` ให้ escalate; `<canvas>` พิจารณาเฉพาะเมื่อ `> 1,000` ที่นั่งเกิน `16ms` และต้องเปิด ADR ใหม่ตาม `ADR-016`) |
| 5-Role & Scenario 1–8 Sign-Off | ปิดหลักฐาน `SPEC.md` §11.1 ข้อ 1–8 ครบทั้งอัตโนมัติ (Real-Backend 5-Role Journey) และ Manual/Visual QA Checklist (`UI-SPEC.md` §16–§17) ครบ 5 บทบาท + Chromium A4 PDF verification | ไม่รวมฟีเจอร์ Deferred (`ROADMAP.md` §4 / `SPEC.md` §11.2): ARQ Worker 5-set exports (`Finding #18`), Full `public.*` cutover (`Finding #17`), Showcase 3 tabs/Cinema/IG Story 9:16, Audio/Video upload, Project-wide `layout_id IS NULL` live, Phase 4 deferred section-marker-beyond-ruler UX enhancement |
| Production Code | **0 planned production edits** (เฉพาะ test/benchmark fixtures, test files, และ docs) | หากพบบั๊กหรือ performance miss จริง → **STOP** และขออนุมัติขยายขอบเขตก่อนแก้ production code (§7.3) |

---

## 5. Subphase Dependency Graph & Exact File Change List

### 5.1 Dependency Graph (`6A` → `6F`)

```mermaid
flowchart TD
    GATE["Pre-Phase 6 Entry Gate: Phase 4-5 Approval & Git Checkpoint"]
    S6A["6A: Full Cross-Module Automated Regression Baseline (Backend + Pixel + Deploy Guard + FE + E2E)"]
    S6B["6B: Dual-Runtime 150-Seat Compiler Benchmark (< 3ms) & Budget Fast-Fail"]
    S6C["6C: Browser Frame-Switch Benchmark (150 & 500 Seats < 16ms, Playhead 60fps, 1000+ Probe)"]
    S6D["6D: Real-Backend Sustained Live Polling (p95 <= 2.5s), NFR-PERF-2/3 & 5-Role Sign-Off E2E"]
    S6E["6E: Manual Acceptance, Visual QA (UI-SPEC §16-17) & SPEC §11.1 Scenarios 1-8 Audit"]
    S6F["6F: Final Full-Repo Verification Sweep, Diff Hygiene & Canonical Doc-Sync"]

    GATE --> S6A
    S6A --> S6B
    S6A --> S6C
    S6A --> S6D
    S6B --> S6E
    S6C --> S6E
    S6D --> S6E
    S6E --> S6F
```

*(หมายเหตุ: หลัง `6A` ยืนยัน baseline ทั้งระบบเขียวแล้ว สามารถดำเนินงานและตรวจรับ `6B`, `6C`, และ `6D` แยกอิสระต่อกันได้ ก่อนรวมหลักฐานเข้า `6E` และปิดรอบด้วย `6F`)*

### 5.2 Exact File Change List

#### Production Application Code & Migrations
- **None (`0` files)** — ไม่แก้ไฟล์ใน `backend/core/`, `backend/models/`, `backend/services/`, `backend/routers/`, `backend/migrations/`, `frontend/src/views/`, `frontend/src/components/`, `frontend/src/composables/`, `frontend/src/lib/`, `frontend/src/services/`, `frontend/src/router/`, หรือฝั่ง Pixel Stand เดิม (เว้นแต่เข้าเงื่อนไข Defect Escalation §7.3 และได้รับอนุมัติ)

#### Benchmark Fixtures & Automated Tests

| Action | Path | Subphase | Summary |
|---|---|---|---|
| `[NEW]` | `backend/tests/fixtures/stand_benchmark_150.json` | `6B` | Shared realistic `10×15` (`150`-seat) benchmark fixture (dual-hand kit, zones, 12+ base clips, lyric blocks, 2–3 overlay tracks รวม Wave) ใช้ร่วมกันทั้ง Python และ TypeScript เพื่อความยุติธรรมและตรวจ canonical parity |
| `[NEW]` | `backend/tests/test_stand_benchmark.py` | `6B` | Python compiler benchmark (`150` seats `< 3ms`), canonical replay verification, pre-materialization fast-fail (`> 1,024` slices / `> 250,000` ops), release size (`<= 4 MiB`), และ seat-scoped payload size (`<= 200 KB`) |
| `[NEW]` | `frontend/src/__tests__/standBenchmark.spec.ts` | `6B` | TypeScript (`@vitest-environment node`) compiler benchmark (`150` seats `< 3ms`) จาก fixture เดียวกัน, canonical parity invariants, และ TS pre-materialization fast-fail |
| `[NEW]` | `frontend/e2e/stand-performance.spec.ts` | `6C` | Chromium browser rendering benchmark บน Vite production preview: `150` (`10×15`) และ `500` (`20×25`) seats frame-switch `< 16ms`, `v-memo` DOM node stability, playhead `translate3d` 60fps without re-compile, และ advisory `1,000+` (`25×40`) seat probe |
| `[MODIFY]` | `frontend/e2e/stand-real-backend.spec.ts` | `6D` | คง `4` real-backend tests เดิม (Phase 1–5) และเพิ่ม `2` Phase 6 real-backend gates: (1) Sustained Live Polling Latency `p95 <= 2.5s` (`>= 20` transitions, `0` `429`) + `NFR-PERF-2/3` บนผัง `150` ที่นั่ง, (2) 5-Role End-to-End Sign-Off Journey (`Head`, `Designer`, `Drummer/Vocal`, `Row Staff/Logistics`, `Student` + zero-seat `403`) |

#### Canonical Documentation & Sign-Off Records

| Action | Path | Subphase | Summary |
|---|---|---|---|
| `[MODIFY]` | `docs/5-cheer-stand/implementation/phase-6-regression-benchmark-signoff.md` | `6A–6F` | บันทึกผลรันจริง, ตารางตัวเลข benchmark, Scenario 1–8 traceability, 5-Role Sign-Off Matrix, และ Final Handoff |
| `[MODIFY]` | `docs/5-cheer-stand/ROADMAP.md` | `6F` | อัปเดตสถานะ Phase 6 เป็น `✅ Implemented & Verified` พร้อมผล benchmark และ sign-off summary |
| `[MODIFY]` | `docs/5-cheer-stand/README.md` | `6F` | อัปเดต header สถานะรวม Phase 1–6 Sign-Off (คงรายการ Deferred Gate ชัดเจน) |
| `[MODIFY]` | `docs/5-cheer-stand/SPEC.md` | `6F` | อัปเดตสถานะหัวเอกสารและลิงก์หลักฐานตรวจรับ §11.1 |
| `[MODIFY]` | `docs/5-cheer-stand/UI-SPEC.md` | `6F` | บันทึกผล Visual QA Checklist §17 และยืนยันเกณฑ์ §13.1 |
| `[MODIFY]` | `docs/5-cheer-stand/implementation/README.md` | `6F` | อัปเดตสถานะ `phase-6-regression-benchmark-signoff.md` ในดัชนีเฟส |

---

## 6. Detailed Subphases (`6A`–`6F`)

### Subphase `6A` — Entry Gate & Full Cross-Module Automated Regression Baseline

#### 1. Objective & Scope
ยืนยันว่าฐานโค้ดหลังสร้าง Phase 4–5 Git checkpoint ผ่านการทดสอบทั้งระบบ (**Pixel Stand + Cheer Stand**) ครบ 100% ก่อนเพิ่มชุด benchmark และ sign-off tests:
1. ตรวจ Git cleanliness หลัง checkpoint Phase 4–5 (`git status --short` ว่าง, `git diff --check` สะอาด)
2. รัน **Full Backend Pytest** ครบทั้ง `37` ไฟล์ (ครอบคลุม `28` Pixel/core suites: auth, SSO, RBAC, tenant RBAC, events, stands, grid, stunts, live, positions, rosters, viewer, anti-dump, exports, exports worker, audit, security, CORS, health + `9` Stand suites: boundary, projects, layouts, catalog, timeline compiler 18/18, rehearsal, live, concurrency, migration 031)
3. รัน **Deploy & Rollback Guard Test**: `bash scripts/test-stand-deploy-guard.sh`
4. รัน **Full Frontend 4 Mandatory Gates**: `type-check`, `lint` (`oxlint` + `eslint` + `stand/no-pixel-imports` + `lint:colors` + `lint:palette`), `test:unit` (`41` files / `457` tests), `build`
5. รัน **Full Frontend Mocked E2E**: `npm run test:e2e` ครบทั้ง `9` specs (`7` Pixel E2E specs + `stand-review.spec.ts` `20` cases)
6. รัน **Existing Real-Backend E2E Baseline**: `e2e/stand-real-backend.spec.ts` (`4` cases Phase 1–5) บน live FastAPI `031` + disposable PostgreSQL + test Redis (`ENV=test`, `STAND_STUDIO_V1_WRITES_ENABLED=true`) พร้อม optional `STAND_GREEN_TEST_DATA` หากมีชุดไฟล์บน host

#### 2. Affected Files
- `[MODIFY]` `docs/5-cheer-stand/implementation/phase-6-regression-benchmark-signoff.md` (บันทึกผล baseline)

#### 3. Required Tests & Exact Verification Commands
```bash
# 0. Verify clean Phase 4-5 checkpoint
git status --short && git diff --check

# 1. Full Backend Regression (all 37 test files — Pixel + Stand)
docker compose -f docker-compose.test.yml up -d test_db test_redis
docker compose -f docker-compose.test.yml run --rm test_runner pytest -q -rs
# (หมายเหตุ: หาก docker runner ติดข้อจำกัด build/DNS ตาม ARCHITECTURE.md §8 ให้รันจาก host backend/.venv
#  ชี้ DATABASE_URL=postgresql://test_admin:test_password@127.0.0.1:5436/test_pixelstand_db
#  และ REDIS_URL=redis://127.0.0.1:6380/15 และบันทึกคำสั่งที่ใช้จริงลงรายงาน)

# 2. Deploy/Rollback Guard
bash scripts/test-stand-deploy-guard.sh

# 3. Full Frontend 4 Gates + Full Mocked E2E (all 7 Pixel specs + Stand)
(cd frontend && npm run type-check && npm run lint && npm run test:unit && npm run build && npm run test:e2e)
```

#### 4. Acceptance Criteria
- `37/37` backend test files ผ่าน (มีเฉพาะ optional `STAND_GREEN_TEST_DATA` skip ได้หากไม่ได้ตั้ง env บน host) — **0 failures** ในทั้งฝั่ง Pixel และ Stand
- `test-stand-deploy-guard.sh` exit code `0`
- Frontend 4 Gates ผ่าน 0 errors (`stand/no-pixel-imports`, `lint:colors`, `lint:palette` ผ่าน 100%)
- Full Mocked E2E ผ่านครบทุก Pixel spec และ `stand-review.spec.ts` (`20/20`)
- Real-backend baseline `stand-real-backend.spec.ts` ผ่าน `4/4`

#### 5. Rollback Considerations
- ไม่มีการแก้โค้ดใน `6A` — ไม่ต้อง rollback ใดๆ; หากพบ regression ใน baseline ให้หยุดก่อนเริ่ม `6B` และแจ้งผลกระทบทันที

---

### Subphase `6B` — Dual-Runtime 150-Seat Compiler Benchmark (`< 3ms`) & Budget Fast-Fail

#### 1. Objective & Scope
พิสูจน์ข้อกำหนด `NFR-PERF-1` (`คอมไพล์ 150 ที่นั่ง < 3ms`), `NFR-PERF-3` (`student seat-scoped payload <= 200 KB`), และ `TIMELINE-SPEC.md` §7.2 (pre-materialization bounds & release JSON `<= 4 MiB`) บนทั้ง **Python Authoritative Compiler** และ **TypeScript Preview Compiler** โดยใช้ fixture เดียวกัน 100%:
1. **Shared Benchmark Fixture (`backend/tests/fixtures/stand_benchmark_150.json`):**
   - Geometry: `10 rows × 15 cols` (`150` active seats, `row_direction='bottom_to_top'`, `col_direction='left_to_right'`, legacy Green stand preset `10→1`, `A–O`).
   - Equipment (`kit`): อุปกรณ์ 2 มือ (เช่น เพลทสองหน้า 4 สี + พู่/ถุงมือ) ครบทั้ง `150` ที่นั่ง.
   - Zones: 3 โซน (`แถวบน 6–10`, `ฝั่งซ้าย A–G`, `ฝั่งขวา H–O`).
   - `TimelineSourceDoc v1`:
     - `16` `BaseStateClip`s (รวม `128` บีต, `bpm=132`, `meter='4/4'`, `count_in_beats=4`) มี moves + targets ครอบคลุมทุกที่นั่ง (ผสมผสานทั้งเปลี่ยนสีเต็มผัง, เปลี่ยนเฉพาะโซน, และค้างท่า).
     - `12` `LyricTimelineBlock`s (`lyrics` 12 บรรทัด).
     - `2` `OverlayTrack`s: Track 1 เป็น temporary zone overlay (`แถวบน`), Track 2 เป็น `WaveSpec` (`left_to_right`, `step_beats=1`, `hold_mode='fixed_beats'`, `hold_beats=2`) ที่คอมไพล์ขยายเป็น ~30–45 slices รวม (realistic show-song complexity).
     - `3` `SongSectionMarker`s (`Intro`, `Verse`, `Hook`).
2. **Python Benchmark Suite (`backend/tests/test_stand_benchmark.py`):**
   - โหลด `stand_benchmark_150.json` → validate ด้วย `TimelineSourceDoc` + `Equipment` → warmup `5` รอบ → จับเวลา `N = 50` รอบด้วย `time.perf_counter()` → พิมพ์สรุป `min / median / p95 / max` (ms) และจำนวน `slices` / `seat_ops`.
   - ตรวจความถูกต้อง: `compiled.has_errors is False`, `len(compiled.cues) == len(compiled.frames) > 0`, `_replay_frames_from_cues(cues) == frames`.
   - **Performance Assertion:** `median_ms < 3.0` (และตรวจตามนโยบาย §7.4 กรณี shared CI runner).
   - **Payload Size Check (`NFR-PERF-3` & `TIMELINE-SPEC.md` §7.2):**
     - `len(json.dumps(release_payload, separators=(",", ":")).encode("utf-8")) <= 4 * 1024 * 1024` (`4 MiB`).
     - ขนาด seat-scoped student payload (`project_compiled_to_sheet` + seat filter สำหรับ 1 ที่นั่งบนเพลง 150 ที่นั่งนี้) `<= 200 * 1024` (`200 KB`).
   - **Pre-Materialization Expansion Fast-Fail Check:**
     - ทดสอบ worst-case document ที่เกิน `MAX_COMPILED_SLICES` (`> 1,024`) และเกิน `MAX_WORK_OPS` (`> 250,000`) → ยืนยันว่า throw `StandError(ERR-STAND-TIMELINE-LIMIT-EXCEEDED)` ภายใน `< 50ms` ก่อนสร้าง frames.
3. **TypeScript Benchmark Suite (`frontend/src/__tests__/standBenchmark.spec.ts`):**
   - ประกาศ `// @vitest-environment node` (วัด V8 JIT จริง ไม่ติด overhead jsdom).
   - โหลด `backend/tests/fixtures/stand_benchmark_150.json` ไฟล์เดียวกับ Python → warmup `10` รอบ (ให้ V8 JIT warm) → จับเวลา `N = 50` รอบด้วย `performance.now()` → พิมพ์สรุป `min / median / p95 / max` (ms).
   - ตรวจความถูกต้อง: `has_errors === false`, `replayFramesFromCues(compiled.cues)` ตรงกับ `compiled.frames`, และตรวจ **Cross-Language Parity Checksum / Summary** (หรือตรวจเทียบ canonical SHA-256 hash ของ `CompiledTimeline` ระหว่าง Python กับ TypeScript ให้ตรงกัน 100% ทุกตัวอักษร!).
   - **Performance Assertion:** `median_ms < 3.0` (ตามนโยบาย §7.4).
   - **TS Pre-Materialization Fast-Fail Check:** ยืนยัน `TimelineCompilerError` code `ERR-STAND-TIMELINE-LIMIT-EXCEEDED` ภายใน `< 50ms`.

#### 2. Affected Files
- `[NEW]` `backend/tests/fixtures/stand_benchmark_150.json`
- `[NEW]` `backend/tests/test_stand_benchmark.py`
- `[NEW]` `frontend/src/__tests__/standBenchmark.spec.ts`

#### 3. Required Tests & Exact Verification Commands
```bash
# Backend 150-seat compile benchmark + parity + fast-fail
docker compose -f docker-compose.test.yml run --rm test_runner pytest -s -v tests/test_stand_benchmark.py tests/test_stand_timeline_compiler.py

# Frontend 150-seat compile benchmark + parity + fast-fail
(cd frontend && STAND_ENFORCE_PERF_BUDGET=1 npm run test:unit -- src/__tests__/standBenchmark.spec.ts src/__tests__/standTimelineCompiler.spec.ts)
(cd frontend && npm run type-check && npm run lint)
```

#### 4. Acceptance Criteria
- Python `compile_timeline` บน `150` ที่นั่งได้ `median < 3.0ms` (บันทึก `min/median/p95/max` ในรายงาน)
- TypeScript `compileTimeline` บน `150` ที่นั่งได้ `median < 3.0ms` (บันทึก `min/median/p95/max` ในรายงาน)
- Canonical JSON / SHA-256 ของ `CompiledTimeline` จาก Python และ TypeScript บน `stand_benchmark_150.json` ตรงกัน 100%
- Release JSON `<= 4 MiB`, seat-scoped student payload `<= 200 KB`, และ expansion cap fast-fail `< 50ms` ทั้งสองภาษา
- `vue-tsc` และ `eslint` (รวม `stand/no-pixel-imports`) ผ่าน 0 errors

#### 5. Rollback Considerations
- เป็นไฟล์ fixture + test ใหม่ทั้งหมด — ลบทั้ง 3 ไฟล์ได้ทันทีโดยไม่กระทบ production code หรือชุดทดสอบเดิม

---

### Subphase `6C` — Browser Rendering & Frame-Switch Benchmark (`150` & `500` Seats `< 16ms`, Playhead `60fps`, `1,000+` Probe)

#### 1. Objective & Scope
วัดประสิทธิภาพการเรนเดอร์จริงใน Chromium (ต่อ production Vite bundle `npm run preview`, ไม่ใช่ jsdom) ตาม `NFR-PERF-1`, `UI-SPEC.md` §13.1 และ `ADR-016`:
1. **สร้าง `frontend/e2e/stand-performance.spec.ts` (mocked Stand API เพื่อตัด network jitter และวัด DOM/Vue/Paint ล้วน):**
   - **Benchmark 1 — 150 Seats (`10×15`) Studio Cue Switch (`< 16ms`):**
     - เปิด `StandStudioView` (`/stand/1/studio/101`) บน desktop viewport `1280×800` ด้วย layout `10×15` (`150` ช่อง) และเพลง `20` คิวที่เปลี่ยนสีหลายรูปแบบ (รวม dual-color swatch และ partial-zone changes).
     - เก็บ DOM element reference ของปุ่มที่นั่งที่ไม่เปลี่ยนสีในคิวถัดไปเพื่อยืนยันว่า `v-memo` คง DOM node เดิม (ไม่ recreate nodes).
     - Warmup `3` switches จากนั้นสลับคิว `20` ครั้ง (ผ่าน keyboard shortcut / cue button ที่อัปเดต `activeSliceIndex`) โดยวัดเวลา `performance.now()` จากจังหวะ trigger จนถึง `requestAnimationFrame` commit (`t_commit - t_start`).
     - บันทึก `min / median / p95 / max` ms และ assert **`median < 16.0ms`**.
   - **Benchmark 2 — 500 Seats (`20×25`) Studio Cue Switch (`< 16ms`):**
     - เปิด `StandStudioView` ด้วย layout `20×25` (`500` ช่อง) และเพลง `20` คิว.
     - Warmup `3` switches + วัด `20` switches ในลักษณะเดียวกัน.
     - บันทึก `min / median / p95 / max` ms และ assert **`median < 16.0ms`** (หากวัดจริงบน Chromium เกิน `16ms` ให้หยุดและ escalate ตาม §7.3).
   - **Benchmark 3 — Playhead `60fps` (`translate3d`) & 3-Layer Isolation Check:**
     - กดเล่นพรีวิวบนผัง `150` ที่นั่งและสุ่มจับ `requestAnimationFrame` callback intervals (`>= 30` frames) + inspect computed `style.transform` ของ playhead line ใน `StudioTimeline`.
     - ยืนยันว่า playhead ใช้ `transform: translate3d(...)` / `matrix(...)` (ไม่มี inline `left` ที่เปลี่ยนระหว่างเล่น) และยืนยันว่า `RehearsalSeatGrid` ไม่ mutate style ของช่องที่นั่งในเฟรมที่ `activeSliceIndex` ไม่เปลี่ยน.
   - **Advisory Probe 4 — `1,050` Seats (`30×35`, `> 1,000` `ADR-016` `<canvas>` Gate):**
     - วัดเวลาสลับคิว `10` ครั้งบนผัง `30×35` (`1,050` ช่อง) เพื่อเก็บข้อมูลเชิงประจักษ์สำหรับ `ADR-016` / `UI-SPEC.md` §13.1 — **ไม่ fail build** แต่พิมพ์ผล `median / p95` ชัดเจนลงรายงาน Phase 6 เพื่อบันทึกข้อสรุปว่าต้องเปิด ADR `<canvas>` ในอนาคตหรือไม่.

#### 2. Affected Files
- `[NEW]` `frontend/e2e/stand-performance.spec.ts`

#### 3. Required Tests & Exact Verification Commands
```bash
# Run dedicated Chromium rendering benchmark on production Vite preview
(cd frontend && npm run type-check && npm run lint && STAND_ENFORCE_PERF_BUDGET=1 npm run test:e2e -- stand-performance.spec.ts)
```

#### 4. Acceptance Criteria
- `150`-seat (`10×15`) cue switch ใน Chromium ได้ `median < 16.0ms` (บันทึก `min/median/p95/max`)
- `500`-seat (`20×25`) cue switch ใน Chromium ได้ `median < 16.0ms` (บันทึก `min/median/p95/max`)
- `v-memo` รักษา DOM node identity ของที่นั่งที่สี/สถานะไม่เปลี่ยน
- Playhead ใช้ `transform: translate3d(...)` ไม่ใช้ `left` layout thrash และไม่มี `console.error` / `pageerror`
- บันทึกค่า advisory probe ของ `1,050` ที่นั่ง (`> 1,000`) ลงรายงานเพื่อยืนยันสถานะ `ADR-016`

#### 5. Rollback Considerations
- ไฟล์ Playwright test ใหม่เพียงไฟล์เดียว — ลบได้ทันทีโดยไม่กระทบ production code หรือเทสต์อื่น

---

### Subphase `6D` — Real-Backend Sustained Live Polling (`p95 <= 2.5s`), `NFR-PERF-2/3` & 5-Role Sign-Off E2E Gate

#### 1. Objective & Scope
เพิ่มการตรวจรับ end-to-end บน **Real FastAPI `031` + Disposable PostgreSQL + Test Redis (`ENV=test`, `STAND_STUDIO_V1_WRITES_ENABLED=true`)** ใน `frontend/e2e/stand-real-backend.spec.ts` (คง `4` เทสต์เดิม Phase 1–5 ครบถ้วน และไม่เพิ่ม ESLint `playwright/no-skipped-test` warning ใหม่):

1. **Test P6-RB1 — Sustained Live Polling Latency (`p95 <= 2.5s`), Coalescing & `NFR-PERF-2/3` on 150-Seat Show:**
   - Seed โปรเจกต์ + layout `10×15` (`150` ที่นั่ง) + equipment 2 มือ + เพลง `25` คิว (publish เป็น `TimelineSourceDoc v1` release) + assign นักเรียนที่ `0,0` + เปิด lifecycle `rehearsal`.
   - **API Latency & Payload Probe (`NFR-PERF-2`, `NFR-PERF-3`):**
     - ยิง real HTTP `N = 20` รอบต่อกลุ่ม: Admin (`GET /dashboard`, `GET /songs/{id}`, `GET /row-sheet?source=published`) และ Student (`GET /review/{slug}`, `GET /review/{slug}/{song}`, `GET /review/{slug}/live?layout_id=`).
     - คำนวณและบันทึก `p50 / p95 / max`: assert `admin p95 < 300ms`, `student p95 < 400ms`, และ `Buffer.byteLength(studentSheetBody, 'utf8') <= 200 * 1024` (`<= 200 KB`).
   - **Sustained Live Polling Measurement (`NFR-PERF-4`):**
     - เปิด 2 real browser contexts: Conductor (`LiveConductorView`, desktop `1280×800`) และ Student (`SeatReview`, mobile `390×844` เปิด `"ตามคิวซ้อมสด"`).
     - เริ่มคุมสดคิว 1 จากนั้นเดินคิวต่อเนื่อง **`20` transitions** (คิว `2 → 21`) โดยเว้นจังหวะแบบกระจาย phase (`800ms..1,400ms` หลัง sync เพื่อให้สุ่มจับทุกช่วงของรอบ `2s` polling จริง ไม่ล็อก phase เดียว) + เพิ่ม 1 ช่วง rapid double-step (`< 300ms`) เพื่อตรวจ latest-wins coalescing (`PUT /live` ไม่ยิงซ้อนและนักเรียนได้ปลายทางล่าสุด).
     - วัดเวลา wall-clock จริง `delta_ms = t_student_heading_visible - t_conductor_put_request` ครบทั้ง `20` ตัวอย่าง, ตรวจว่า **ไม่มี `429 Too Many Requests`** จากทั้งฝั่ง conductor (`180/min`) และ student (`60/min`), พิมพ์ `min / median / p95 / max`, และ assert **`p95 <= 2,500ms`**.

2. **Test P6-RB2 — 5-Role End-to-End Sign-Off Journey (`SPEC.md` §11.1 Scenarios 1–8):**
   - Seed 6 real users (ผ่าน env `STAND_E2E_HEAD_USER_ID`, `STAND_E2E_DESIGNER_USER_ID`, `STAND_E2E_STAFF_USER_ID`, `STAND_E2E_LOGISTICS_USER_ID`, `STAND_E2E_STUDENT_USER_ID`, `STAND_E2E_SECOND_STUDENT_USER_ID` — โดยให้ fallback อัตโนมัติหรือ skip เฉพาะกรณีขาด env เฉพาะ role ในโหมดรัน Phase 1–5 เดิม, แต่ใน Phase 6 runner seed ครบทั้ง 6 บัญชีจริง!).
   - ตรวจครบทุกบทบาทบนโปรเจกต์จริงเดียวกัน:
     - **Role 1 — `Head` (`role='head'`):** สร้างงาน/ผัง/โซน/สมาชิก, ตรวจ `SettingsView` ว่าปุ่ม lifecycle ตรง `LIFECYCLE_ALLOWED` (ไม่มี `rehearsal → preparation`), เปิด `rehearsal`, สลับ `lockdown` และกลับมา `rehearsal`, และทดสอบ `showcase` (แก้ไขได้เฉพาะ `head`).
     - **Role 2 — `Designer` (`role='designer'`):** เปิด `StandStudioView` (`.stand-studio-dark`) → ใส่ท่า, Split `✂` ไม่สั่งท่าซ้ำ, สร้าง Wave + Bake Wave, บันทึกและแปะ `SavedPattern` (OCC), ปรับ `6/8` + `count_in_beats` ใน `SongbookView`, Save & Publish สำเร็จ; เมื่อ `Head` สลับเป็น `showcase` ยืนยัน `Designer` ถูกบล็อก write ด้วย `403`.
     - **Role 3 — `Drummer / Vocal Lead` (`role='staff'`):** เปิด `SongbookView` ตรวจ BPM/meter/`count_in_beats`, เปิด `GalleryView` Mode 3 (`ใบคิวพี่กลองและต้นเสียงทั้งโชว์`, `published` default vs `draft` banner), เปิด `LiveConductorView` (`.stand-studio-dark`), กด Count-in `1-2-3-4`, เดินคิว `Manual/Hold`, และยืนยันว่าใน **`lockdown`**: `staff` ยังคุมสดได้ (`PUT /live` `200`) แต่แก้เพลง/อุปกรณ์ถูกปฏิเสธ (`403`)!
     - **Role 4 — `Row Staff / Logistics` (`role='staff'`):** เปิด `AnalyticsView` ตรวจยอดอุปกรณ์ + Buffer % + ตารางจัดของรายแถว, เปิด `BadgesView` ยืนยันว่าเห็นรายชื่อและ QR (`/stand/e/{slug}` ปราศจาก token/PII) แต่ปุ่มย้าย/สลับ/นำเข้า (`STAND_ROSTER`) ถูกซ่อน/ปฏิเสธ (`403`), และเปิด `GalleryView` Mode 2 (`ใบเช็กแถวพี่สตาฟ`, `published` vs `draft`).
     - **Role 5 — `Student` (mobile `360×740` viewport):**
       - บัญชีที่ไม่มีที่นั่ง active ยิง `GET /review/{slug}` ได้ **`403 ERR-STAND-FORBIDDEN`** (ไม่รั่ว `project.name`).
       - บัญชีที่มีที่นั่งเปิด `/stand/e/{slug}` → ตรวจ anti-leak (ไม่เห็นข้อมูลที่นั่งอื่น/roster/draft), ตรวจ Practice Mode (`0.5x / 0.75x / 1.0x / 1.15x` + `"กรองเฉพาะคิวที่เปลี่ยน"`), เปิด `"ตามคิวซ้อมสด"` รับคิวจาก `Drummer/Vocal Lead` และตรวจ `overview` opt-in + revocation, และเมื่อ `Head` เปิด `lockdown` ยืนยันแคช+UI ถูกล้างและ playback หยุดทันที.

#### 2. Affected Files
- `[MODIFY]` `frontend/e2e/stand-real-backend.spec.ts`

#### 3. Required Tests & Exact Verification Commands
```bash
# 1. Start disposable PostgreSQL DB + local FastAPI 031 (ENV=test, STAND_STUDIO_V1_WRITES_ENABLED=true)
#    and seed 6 users (head, designer, staff_drummer, staff_logistics, student_1, student_2_unassigned)
# 2. Run ALL real-backend browser gates (Phases 1-6: 6 tests total)
cd frontend && \
  STAND_REAL_BACKEND_URL=http://localhost:48086 \
  STAND_E2E_HEAD_USER_ID=<head_id> \
  STAND_E2E_DESIGNER_USER_ID=<designer_id> \
  STAND_E2E_STAFF_USER_ID=<drummer_staff_id> \
  STAND_E2E_LOGISTICS_USER_ID=<logistics_staff_id> \
  STAND_E2E_STUDENT_USER_ID=<student1_id> \
  STAND_E2E_SECOND_STUDENT_USER_ID=<student2_id> \
  STAND_E2E_STUDENT_CODE=E2E001 \
  STAND_E2E_SECOND_STUDENT_CODE=E2E002 \
  npx playwright test e2e/stand-real-backend.spec.ts
```

#### 4. Acceptance Criteria
- `stand-real-backend.spec.ts` ผ่านครบ `6/6` (Phases 1–5 เดิม `4/4` + Phase 6 ใหม่ `2/2`)
- Sustained live polling latency (20 transitions บนผัง 150 ที่นั่ง) ได้ **`p95 <= 2,500ms`** และ **`0` `429` errors**
- `NFR-PERF-2` (`admin p95 < 300ms`, `student p95 < 400ms`) และ `NFR-PERF-3` (`<= 200 KB`) ผ่านครบ
- ทั้ง 5 บทบาท + zero-seat `403` + Role × Lifecycle (`rehearsal`/`lockdown`/`showcase`) ผ่านจริงบน FastAPI `031` + PostgreSQL + Redis
- ไม่มี ESLint warning ใหม่เพิ่มจาก baseline เดิม (`1` pre-existing warning เท่านั้น)

#### 5. Rollback Considerations
- การเพิ่ม 2 test cases ใน `stand-real-backend.spec.ts` ไม่แก้โค้ด production และไม่แก้ 4 tests เดิม — revert chunk นั้นได้สะอาด 100%

---

### Subphase `6E` — Manual Acceptance, Visual QA (`UI-SPEC.md` §16–§17) & `SPEC.md` §11.1 Scenarios 1–8 Audit

#### 1. Objective & Scope
ตรวจรับเชิงคุณภาพและรวบรวมหลักฐานความสอดคล้องครบทุกข้อของ `SPEC.md` §11.1, `UI-SPEC.md` §16–§17, และ 5 บทบาท พร้อมระบุข้อจำกัดของสภาพแวดล้อมอย่างตรงไปตรงมา:
1. **Scenario 1–8 Traceability Audit (`SPEC.md` §11.1):** เติมตารางหลักฐานใน §9.1 โดยอ้างอิง test case, คำสั่งที่รันจริง, และผลลัพธ์ของทุกข้อ 1–8 (ตรวจซ้ำว่า Findings `#1`–`#16` ใน `architecture-review-resolution.md` §3 มีหลักฐาน runtime ครบ และ `#17`–`#18` ยังคง deferred gate ชัดเจน).
2. **Visual QA & Responsive Verification (`UI-SPEC.md` §16–§17):**
   - ตรวจ Hybrid Theme (`.stand-root` light vs `.stand-studio-dark` เฉพาะ `StandStudioView` & `LiveConductorView`, ไม่มี gradient/glow, `tabular-nums`, ไม่บังคับ uppercase ภาษาไทย).
   - ตรวจ `StandStudioView` ที่ `1280×720` (พับแผง `[`/`]`, ปรับความสูงไทม์ไลน์) และ `< 1024px` (Slide-over Drawer).
   - ตรวจ `SeatReview` ที่ `360px` mobile viewport (ปุ่มสัมผัส ≥ 44px, ไม่มี horizontal overflow).
   - ตรวจ Chromium A4 Portrait PDF Output ของ `GalleryView` ทั้ง 3 มุมมอง × 2 แหล่งข้อมูล (`published` ไม่มีคำว่า `DRAFT` / `draft` มีป้าย `DRAFT — ยังไม่เผยแพร่`, และ `.st-mobile-top` ถูกซ่อนใน `@media print`).
3. **5-Role Sign-Off Matrix (§9.2):** บันทึกผลตรวจรับแยกตามบทบาท (`Head`, `Designer`, `Drummer / Vocal Lead`, `Row Staff / Logistics`, `Student`) พร้อมแยกคอลัมน์ระหว่าง **Automated/Browser Verified** vs **Operator/Physical Device Checklist** (iOS Safari physical audio unlock, Wake Lock บนมือถือจริง, เครื่องพิมพ์ A4 จริง, และ live Swarm rolling deploy/rollback).

#### 2. Affected Files
- `[MODIFY]` `docs/5-cheer-stand/implementation/phase-6-regression-benchmark-signoff.md`

#### 3. Required Verification & Acceptance Criteria
- ทุกข้อใน `SPEC.md` §11.1 (1–8) และ `UI-SPEC.md` §17 มีหลักฐานยืนยันชัดเจน (หรือระบุเป็น operator physical-device item อย่างซื่อสัตย์หากตรวจใน headless Linux ไม่ได้)
- ไม่มี deferred item (`ROADMAP.md` §4 / `SPEC.md` §11.2) หลุดเข้ามาปนกับเกณฑ์รับงาน Phase 6

#### 4. Rollback Considerations
- อัปเดตเอกสารรายงานผลเท่านั้น — revert ได้อิสระ

---

### Subphase `6F` — Final Full-Repo Verification Sweep, Diff Hygiene & Canonical Doc-Sync

#### 1. Objective & Scope
รันชุด verification gate ฉบับเต็มครั้งสุดท้ายบน working tree สุดท้ายของ Phase 6 ตรวจความสะอาดของ diff และอัปเดตเอกสาร canonical ตาม `implementation/README.md` §3.3:
1. รัน Verification Commands ครบทั้งระบบ (Backend full `pytest` `38` files, `test-stand-deploy-guard.sh`, Frontend 4 Gates `42` unit files, Full Mocked E2E `10` specs รวม `stand-performance.spec.ts`, และ Real-Backend E2E `6/6`).
2. ตรวจ `git diff --stat`, `git diff --check`, และ `git ls-files --others --exclude-standard`:
   - **0 backend production files** เปลี่ยนแปลง
   - **0 frontend production files** เปลี่ยนแปลง
   - **0 Pixel domain files** เปลี่ยนแปลง
   - มีเฉพาะไฟล์ที่ระบุใน §5.2
3. อัปเดตสถานะในเอกสาร canonical (`ROADMAP.md`, `README.md`, `SPEC.md`, `UI-SPEC.md`, `implementation/README.md`, `phase-6-regression-benchmark-signoff.md`) ตามกฎ Anti-Bloat (`CLAUDE.md` — อ้างอิงหลักฐานจาก `phase-6-regression-benchmark-signoff.md` โดยไม่ copy ตารางผลซ้ำหลายที่).

#### 2. Affected Files
- `[MODIFY]` `docs/5-cheer-stand/ROADMAP.md`
- `[MODIFY]` `docs/5-cheer-stand/README.md`
- `[MODIFY]` `docs/5-cheer-stand/SPEC.md`
- `[MODIFY]` `docs/5-cheer-stand/UI-SPEC.md`
- `[MODIFY]` `docs/5-cheer-stand/implementation/README.md`
- `[MODIFY]` `docs/5-cheer-stand/implementation/phase-6-regression-benchmark-signoff.md`

#### 3. Exact Final Verification Commands
```bash
# 1. Full Backend Suite (Pixel + Stand + 150-seat Benchmark)
docker compose -f docker-compose.test.yml up -d test_db test_redis
docker compose -f docker-compose.test.yml run --rm test_runner pytest -q -rs

# 2. Deploy & Rollback Guard
bash scripts/test-stand-deploy-guard.sh

# 3. Full Frontend 4 Gates + Full E2E Suite (Pixel + Stand + Performance Benchmark)
(cd frontend && STAND_ENFORCE_PERF_BUDGET=1 npm run type-check && npm run lint && npm run test:unit && npm run build && npm run test:e2e)

# 4. Real-Backend E2E Gate (Phases 1-6: 6/6 on FastAPI 031 + disposable PG + Redis)
#    (คำสั่งเต็มตาม Subphase 6D)

# 5. Diff & Boundary Hygiene
git diff HEAD --stat && git diff HEAD --check && git ls-files --others --exclude-standard
```

#### 4. Acceptance Criteria
- ทุกคำสั่งในรายการด้านบนผ่าน 100% (0 failures, 0 type errors, 0 lint errors)
- `git diff --stat` ตรงกับ §5.2 ทุกไฟล์ (`0` production code / migration / Pixel domain diffs)
- Doc-Sync Checklist ใน `implementation/README.md` §3.3 ครบทุกข้อ

#### 5. Rollback Considerations
- Phase 6 เพิ่มเฉพาะ test/benchmark และอัปเดตเอกสาร sign-off จึง rollback กลับไปยัง Phase 4–5 Git checkpoint ได้ใน 1 commit โดยไม่กระทบ runtime behavior, API, หรือฐานข้อมูลใดๆ

---

## 7. Continuity, Rollback & Defect Escalation Considerations

### 7.1 Git Isolation & Clean Rollback Boundary
- **บังคับทำ Phase 4–5 Git Checkpoint ก่อนเริ่ม `6A`:** เพื่อแยก commit ของฟีเจอร์ (Phases 4–5) ออกจาก commit ของ verification/benchmark/sign-off (Phase 6). หากต้องย้อนกลับ Phase 6 สามารถ `git revert` commit Phase 6 ได้โดยไม่กระทบฟีเจอร์ Phase 4–5 และไม่กระทบ schema `031` หรือ deploy image.
- **Deploy/Rollback Guard Continuity (`ARCHITECTURE.md` §10):** `6A` และ `6F` รัน `scripts/test-stand-deploy-guard.sh` และ `test_stand_migration_031.py` เพื่อยืนยันว่ากฎ Expand → Drain/Repair → Activate และ pre/post-activation rollback guard ยังคงสมบูรณ์ 100%.

### 7.2 Legacy Continuity
- ยืนยันผ่าน `stand-real-backend.spec.ts` (Phase 1–5 tests) และ `test_stand_rehearsal.py` ว่า:
  - เพลง legacy `030` ที่แปลงได้ยัง hydrate/save/publish ได้โดยไม่ทำลาย release เก่าก่อนกด publish
  - เพลง legacy ที่เกินเพดาน NLE (`260` คิว) ยังคงแก้/เผยแพร่ได้ผ่าน `LegacyCueSheetDrawer.vue` ตาม `ADR-019` Findings `#6` และ `#16`
  - Synthetic Green `10×15` fixture ผ่าน 100% (และรัน optional `STAND_GREEN_TEST_DATA` pilot หากมีบน host)

### 7.3 Strict Defect Escalation Rule (Stop-on-Failure Policy)
- แผนนี้กำหนด **0 production code changes** ทั้งฝั่ง backend และ frontend.
- หากระหว่างรัน `6A`–`6D` พบ:
  1. Regression ใดๆ ในฝั่ง Pixel Stand หรือ Stand
  2. Dual-Runtime compile `150` ที่นั่งเกิน `3.0ms`
  3. Chromium frame switch บน `150` หรือ `500` ที่นั่งเกิน `16.0ms`
  4. Sustained live polling latency เกิน `p95 <= 2.5s` หรือเกิด `429` ภายใต้การใช้งานปกติ
  5. ความผิดพลาดด้าน RBAC/Lifecycle/Anti-Leak/Cache Revocation ใน 5-Role Sign-Off
- **ขั้นตอนบังคับ:** ให้ **หยุดการลงมือทำทันที**, บันทึก reproduction case + ตัวเลขที่วัดได้จริง, วิเคราะห์ root cause, และ **ขออนุมัติจากผู้ใช้ก่อนแก้ไขโค้ด production ใดๆ** (ห้ามแก้เงียบๆ หรือ redesign สถาปัตยกรรมโดยพลการ).

### 7.4 CI vs Sign-Off Performance Budget Enforcement (User Review Item)
- เนื่องจากเครื่อง GitHub Actions shared runner (`ubuntu-latest`) มีความผันผวนของ CPU มากกว่าเครื่องพัฒนาจริง การใส่ hard assertion `< 3ms` / `< 16ms` โดยไม่มีตัวเลือกอาจทำให้ CI flake ในอนาคต:
  - **ข้อเสนอแนะนำในแผนนี้:**
    - ให้ **correctness, parity, fast-fail, `v-memo` node stability, และ `translate3d` assertions รันและบังคับผ่านเสมอ 100%** ในทุกการรัน (ทั้ง local และ CI)
    - ให้ **strict wall-clock thresholds (`< 3ms` compile, `< 16ms` frame switch)** บังคับ fail ทันทีเมื่อตั้ง `STAND_ENFORCE_PERF_BUDGET=1` (ซึ่ง **บังคับเปิดในทุกคำสั่ง Phase 6 Sign-Off**!) และเมื่อไม่ได้ตั้ง env (CI ทั่วไป) ให้พิมพ์ตัวเลข `min/median/p95/max` พร้อมใช้ generous sanity ceiling (เช่น `< 30ms` compile / `< 100ms` DOM switch) เพื่อจับ catastrophic O(N²) regression โดยไม่ flake บน shared runner.
    - *(หากผู้ใช้ต้องการให้ fail ที่ `< 3ms` / `< 16ms` แบบ unconditional แม้บน CI สามารถปรับได้ก่อนเริ่ม `6B`)*

---

## 8. Acceptance Gate & Exact Verification Commands

| Gate | เกณฑ์ผ่าน | คำสั่งตรวจสอบ |
|---|---|---|
| **G1. Full Backend Regression** | Full pytest suite, `18/18` Python golden fixtures, and `150`-seat server compiler median `< 15 ms` under approved Option A (§10.4) | `docker compose -f docker-compose.test.yml up -d test_db test_redis && docker compose -f docker-compose.test.yml run --rm -e STAND_ENFORCE_PERF_BUDGET=1 test_runner pytest -q -rs` |
| **G2. Deploy/Rollback Guard** | `stand-deploy-guard.sh` & `rollback.sh` dry-run checks ผ่าน 100% | `bash scripts/test-stand-deploy-guard.sh` |
| **G3. Frontend 4 Mandatory Gates** | Type check, lint, full Vitest suite with TS goldens, production build, and isolated strict TypeScript compile median `< 3 ms` for 150 seats | `(cd frontend && npm run type-check && npm run lint && npm run test:unit && npm run build && STAND_ENFORCE_PERF_BUDGET=1 npx vitest run src/__tests__/standBenchmark.spec.ts)` |
| **G4. Full Mocked Playwright E2E + Browser Benchmark** | Full mocked browser suite and isolated strict Chromium frame-switch medians `< 16 ms` at 150 and 500 seats, plus the playhead cadence and advisory probe | `(cd frontend && npm run test:e2e && STAND_ENFORCE_PERF_BUDGET=1 npx playwright test e2e/stand-performance.spec.ts --workers=1)` |
| **G5. Real-Backend E2E (Phases 1–6)** | `6/6` tests ใน `stand-real-backend.spec.ts` ผ่านบน FastAPI `031` + disposable PG + Redis (`STAND_STUDIO_V1_WRITES_ENABLED=true`): รวม Sustained Live Polling `p95 <= 2.5s` (`>= 20` transitions, `0` `429`), `NFR-PERF-2/3`, และ 5-Role Journey | `STAND_REAL_BACKEND_URL=... STAND_E2E_*=... npx playwright test e2e/stand-real-backend.spec.ts` |
| **G6. SPEC §11.1 (1–8), 5-Role & Visual QA** | ครบทุกแถวใน §9.1–§9.3 พร้อมระบุ operator/physical-device verification limits อย่างโปร่งใส | บันทึกหลักฐานใน `phase-6-regression-benchmark-signoff.md` §9 |
| **G7. Diff & Doc-Sync Audit** | Stand feature code, approved optimizations and review fixes, tests and docs. No migrations or Pixel-domain changes. Record the Phase 4–5 rollback checkpoint separately. | `git diff HEAD --stat && git diff HEAD --check && git ls-files --others --exclude-standard` |

---

## 9. Sign-Off Templates (เติมผลจริงระหว่างรัน `6A`–`6F`)

### 9.1 `SPEC.md` §11.1 Scenarios 1–8 Traceability Matrix

| Scenario (`SPEC.md` §11.1) | Automated / Real-Backend Evidence | Status |
|---|---|---|
| **1. Seeded Upgrade & Writer Compatibility** | `test_stand_migration_031.py`, `scripts/test-stand-deploy-guard.sh` (`exit 0`), `stand-real-backend.spec.ts` (Test 1 on FastAPI `031` + fresh `001..031` PG) | `✅ Verified` |
| **2. Green Import & Legacy Round-Trip** | `test_stand_rehearsal.py` (`synthetic_green_10x15`), `stand-real-backend.spec.ts` (Test 2 Gate A convertible + Gate B oversized `260`-cue fallback) | `✅ Verified` |
| **3. Studio NLE & Dual-Runtime Parity** | `test_stand_timeline_compiler.py` (`18/18`), `standTimelineCompiler.spec.ts` (`18/18`), `test_stand_benchmark.py` + `standBenchmark.spec.ts` (`150`-seat SHA-256 `100%` match), `standStudio*.spec.ts`, `stand-review.spec.ts`, `stand-real-backend.spec.ts` (Tests 2–3) | `✅ Verified` |
| **4. Publish & Unified Role × Lifecycle Matrix** | `test_stand_rehearsal.py` (`role_x_lifecycle_write_matrix`), `test_stand_live.py`, `stand-real-backend.spec.ts` (Test 6 `P6-RB2`: `preparation→rehearsal→lockdown→showcase` across `head`/`designer`/`staff`) | `✅ Verified` |
| **5. Seat Swap & Multi-Layout Isolation** | `test_stand_live.py`, `standSeatReviewLive.spec.ts`, `stand-review.spec.ts`, `stand-real-backend.spec.ts` (Test 4 & Test 6 `P6-RB2`) | `✅ Verified` |
| **6. Live Sync, Single-Release Lock & Concurrency** | `test_stand_live.py`, `test_stand_concurrency.py`, `standLiveConductor*.spec.ts`, `stand-real-backend.spec.ts` (Test 4 & Test 5 `P6-RB1`: 20 staggered transitions `p95 = 2,199 ms <= 2,500 ms`, `rateLimits = 0`, rapid `< 500ms` coalescing) | `✅ Verified` |
| **7. Cache Security & Honest Offline Boundary** | `standReviewCache.spec.ts`, `standSeatReviewLive.spec.ts`, `stand-review.spec.ts` (P1 & P5-M3 Finding #2), `stand-real-backend.spec.ts` (Tests 1, 4, 6: zero-seat `403` without `project.name` leak + `lockdown` wipe) | `✅ Verified` |
| **8. 3-Mode A4 Printing & Performance Benchmark** | Gallery and compiler regressions, payload budgets, and Chromium A4 PDFs. The revised browser gate measures through the rendering update and checks playhead frame intervals. See [current results](#11-completion-report-after-independent-review). | Open for the 500-seat rendering budget |

### 9.2 5-Role Manual & Automated Sign-Off Matrix

| Persona | DB Role | Key Workflows Verified | Automated (P6-RB2) | Visual QA (`6E` Headless Chromium) |
|---|---|---|---|---|
| **1. Head (หัวหน้าคณะสี)** | `head` | Lifecycle `preparation→rehearsal→lockdown→rehearsal→showcase`, member management, `SettingsView` transitions, `overview_enabled` toggle/revoke, `showcase` write exclusivity | `✅ Passed` (Test 6 `P6-RB2`) | `✅ Verified` (`1280×720`, `0` errors) |
| **2. Designer (ทีมออกแบบ)** | `designer` | `StandStudioView` (`.stand-studio-dark` `#09090b`), Split/Duplicate/Merge, Overlay/Wave/Bake Wave, Patterns OCC Copy-on-Apply, Ripple/Rolling + Sync-Lock, `SongbookView` (`6/8`, `count_in_beats`, trash), `showcase` read-only (`403`) | `✅ Passed` (Tests 2, 3, 6) | `✅ Verified` (`1280×720` `[`/`]` collapse `0px` overflow; `900×720` `<1024px` slide-over drawer `position: absolute`, `0px` overflow) |
| **3. Drummer / Vocal Lead (พี่กลอง / ต้นเสียง)** | `staff` (`STAND_LIVE`) | `SongbookView` BPM/Tap Tempo/Metronome, `GalleryView` Mode 3 (`ใบคิวพี่กลองและต้นเสียงทั้งโชว์` published/draft), `LiveConductorView` (`.stand-studio-dark`, Manual/Hold, Count-in `1-2-3-4`, Local Auto-BPM, Takeover, live allowed in `lockdown`, edits blocked `403`) | `✅ Passed` (Tests 4, 5, 6) | `✅ Verified` (`conductor` × `published`/`draft` A4 Portrait PDFs, `DRAFT — ยังไม่เผยแพร่` gated, `.st-mobile-top` hidden) |
| **4. Row Staff / Logistics (พี่คุมแถว / จัดของ)** | `staff` | `AnalyticsView` inventory + Buffer % + row packing list, `BadgesView` read-only roster & PII-free QR (`STAND_ROSTER` hidden/`403`), `GalleryView` Mode 2 (`ใบเช็กแถวพี่สตาฟ` published/draft) | `✅ Passed` (Test 6 `P6-RB2`) | `✅ Verified` (`row` × `published`/`draft` A4 Portrait PDFs, `DRAFT — ยังไม่เผยแพร่` gated, `.st-mobile-top` hidden) |
| **5. Student (นักเรียนขึ้นแสตน)** | roster-assigned (+ unassigned negative check) | Zero-seat `403`, `/stand/e/:slug` (`360px`), anti-leak seat-only sheet, Practice Mode (`0.5x..1.15x`, Metronome, changed-only filter, Wake Lock), Live Follow (`2s` poll, `release_id` reload, seat swap, `is_stale`), Finding #2 overview revoke, `lockdown` cache/UI wipe | `✅ Passed` (Tests 1, 4, 5, 6: `360×740` overflow `<= 4px`) | `✅ Verified` (`seat` × `published`/`draft` A4 Portrait PDFs + `360×740` `0px` horizontal overflow) |

### 9.3 Operator / Physical-Device Checklist (Outside Headless Linux Scope)
- [ ] ทดสอบ Web Audio Autoplay unlock (`"🔇 แตะเพื่อเปิดเสียงเคาะจังหวะ"`) และ Screen Wake Lock บน iOS Safari / Android Chrome เครื่องจริง
- [ ] ทดสอบพิมพ์ A4 จริงลงกระดาษจากเครื่องพิมพ์ (3 มุมมอง × `published` และ `draft`) ตรวจขอบกระดาษ `12mm` และสีชิปอุปกรณ์ (`print-color-adjust: exact`)
- [ ] ระหว่าง production Docker Swarm deploy จริง ปฏิบัติตาม `ARCHITECTURE.md` §10 (`STAND_STUDIO_V1_WRITES_ENABLED=false` → drain `030` → pause & repair/verify release IDs → activate → resume)

---

## 10. Execution Progress Log & Escalation Record

### 10.1 Subphase `6A` — Completed & Verified (`2026-12-06`)

*(หมายเหตุ: รันบน working tree ปัจจุบัน `main @ d79d93c` + Phase 4–5 working tree; Phase 4–5 Git checkpoint ยังรอการ commit)*

| Check | Exact Result |
|---|---|
| `git diff --check` | Passed (`0` whitespace errors) |
| Full Backend Pytest (`37` files: `28` Pixel/core + `9` Stand) via host `backend/.venv/bin/pytest` against Docker `test_db:5436` + `test_redis:6380` | **`298 passed, 1 skipped`** (`538.27s`, 0 failures; only skip = optional `STAND_GREEN_TEST_DATA` pilot import; 1 Starlette AnyIO deprecation warning) |
| Deploy/Rollback Guard (`bash scripts/test-stand-deploy-guard.sh`) | **Passed (`exit 0`)** |
| Frontend 4 Mandatory Gates (`type-check && lint && test:unit && build`) | `vue-tsc` `0` errors · `oxlint` `0/0` (`228` files) · `eslint` `0` errors (`1` pre-existing `.skip()` warning) · `lint:colors` ✅ (`211` files) · `lint:palette` ✅ (`210` files) · Vitest **`41` files / `457` tests passed** (`30.23s`, `18/18` TS goldens) · `vite build` **`8.90s`** |
| Full Frontend Mocked E2E (`npm run test:e2e`, `9` specs: `7` Pixel + Stand) | **`50 passed, 4 skipped`** (`1.6m`, `0` Pixel regressions, `20/20` `stand-review.spec.ts`) |
| Real-Backend E2E Baseline (`e2e/stand-real-backend.spec.ts` Phases 1–5 on FastAPI `031` + disposable PG + Redis, `STAND_STUDIO_V1_WRITES_ENABLED=true`) | **`4 passed`** (`40.5s`, disposable DB dropped cleanly) |

### 10.2 Subphase `6D` — Completed & Verified (`2026-12-06`)

- **Added to `frontend/e2e/stand-real-backend.spec.ts`:**
  1. `Phase 6 Sustained Live Polling Latency (p95 <= 2.5s), Coalescing & NFR-PERF-2/3 on 150-Seat Show` — **PASSED (`51.1s`)**:
     - `NFR-PERF-2`: `admin_p95 = 198.8 ms` (`< 300 ms`), `student_p95 = 72.2 ms` (`< 400 ms`)
     - `NFR-PERF-3`: `student_payload = 11,201 B` (`<= 204,800 B` / `200 KB`)
     - `NFR-PERF-4` (20 sustained cue transitions staggered across 2s poll phases + rapid `< 500ms` double-step coalescing): **`min = 1,077 ms` · `median = 1,645 ms` · `p95 = 2,255 ms <= 2,500 ms` · `max = 2,255 ms` · `rateLimits (429) = 0`**
  2. `Phase 6 5-Role End-to-End Sign-Off Journey` — **PASSED (`11.8s`)**:
     - Verified all 5 distinct operational personas (`Head`, `Designer`, `Drummer / Vocal Lead`, `Row Staff / Logistics`, `Student` at `360px` width with `<= 4px` overflow) + unassigned zero-seat `403` (zero `project.name` leak) + `lockdown` (student wiped, `staff` live allowed, `staff` edit `403`) + `showcase` (`designer` edit `403`, `staff` live `403`, `head` transition `200`).

### 10.3 Subphases `6B` & `6C` — Performance Escalation Triggered (§7.3 Stop-on-Failure)

> [!WARNING]
> **Escalation (§7.3):** ระหว่างรัน `6B` และ `6C` (โดยยังไม่แก้โค้ด production แม้แต่บรรทัดเดียว) พบว่าทั้ง Dual-Runtime 150-seat compile และ Chromium 150/500-seat frame switch เกินเพดาน `NFR-PERF-1` จึงหยุดเพื่อขออนุมัติก่อนแก้ไขโค้ด production:

| Benchmark | Target (`NFR-PERF-1`) | Measured Baseline (Zero Prod Changes) | Correctness / Parity | Root Cause Identified |
|---|---|---|---|---|
| **`6B` Python `compile_timeline`** (`10×15` `150` seats, `28` slices, `stand_benchmark_150.json`) | `< 3.0 ms` | `min=24.01ms` · **`median=29.12ms`** · `p95=34.75ms` | SHA-256 parity `100%` ✅ · release `360,634 B <= 4 MiB` ✅ · student `6,995 B <= 200 KB` ✅ · fast-fail `< 50ms` ✅ | `cProfile`: `sorted(..., key=_seat_sort_key)` called `89×`/compile (`181k` `str.split` calls in 20 runs), `_seat_color` recomputed for all `150×28` seats even when unchanged, linear kit scans in `_resolve_validated_move` |
| **`6B` TypeScript `compileTimeline`** (same `stand_benchmark_150.json`, `@vitest-environment node`) | `< 3.0 ms` | `min=11.00ms` · **`median=19.09ms`** · `p95=26.88ms` | SHA-256 parity `100%` ✅ · fast-fail `13ms < 50ms` ✅ | `--cpu-prof`: `47.4%` in `compileTimeline` inner loop allocating per-seat `desired`/`desiredSource`/`visibleEdges`/`baseAuthoredEdges` objects & recomputing `seatColor` on unchanged seats + `9.3%` `normalizeTimelineDoc` + `8.1%` GC |
| **`6C` Chromium `150`-seat (`10×15`) Studio cue switch** | `< 16.0 ms` | `min=17.80ms` · **`median=21.70ms`** · `p95=34.50ms` | `v-memo` DOM stability `true` ✅ | `RehearsalSeatGrid.vue` `v-memo` includes `onionColors[cell.key]` unconditionally even when hidden under active `colors[cell.key]`; `.rsg-seat` lacks `contain: layout style` and patches inline `gridColumn`/`gridRow` alongside color mutations, triggering full Blink CSS Grid reflow |
| **`6C` Chromium `500`-seat (`20×25`) Studio cue switch** | `< 16.0 ms` | `min=43.10ms` · **`median=51.80ms`** · `p95=97.20ms` | `v-memo` DOM stability `true` ✅ | Same as above + `499/500` cells mutated simultaneously without CSS containment |
| **`6C` Chromium `1,050`-seat (`30×35`) advisory probe** | Advisory (`ADR-016`) | `min=69.40ms` · `median=90.10ms` · `p95=98.50ms` | `v-memo` DOM stability `true` ✅ | Telemetry only (`> 1,000` `<canvas>` gate per `ADR-016`) |

### 10.4 Approved Resolution (Option A: Zero-Architecture-Change Optimizations) & Final `6B`/`6C` Results (`2026-12-06`)

หลังผู้ใช้รับทราบผล Escalation และอนุมัติ **Option A** (เพิ่มประสิทธิภาพแบบไม่เปลี่ยนสถาปัตยกรรม `ADR-001`..`ADR-019` และยังคง DOM + `v-memo` ตาม `ADR-016` ไม่สร้าง `<canvas>`):
- **ไฟล์ production ที่ปรับภายใต้ Option A (เฉพาะโมดูล `stand`, 0 ไฟล์ Pixel / 0 migration):**
  1. `backend/core/stand/timeline_compiler.py` — monomorphic 3-slot hand lists + integer `seat_rank`, pre-indexed kit tables, `_SYNTH_HIDE_*` constants, `model_construct`, immutable `last_frame_colors` reuse, และ unchanged-slice Step E skip
  2. `frontend/src/lib/stand/timelineCompiler.ts` — monomorphic 3-slot `SeatSlots` + integer `seatRank`, flat preallocated overlay winner buffers, zero-clone `normalizeTimelineDoc` fast-path, `Object.keys` dictionary scans, immutable `lastFrameColors` reuse, และ unchanged-slice Step E skip
  3. `frontend/src/components/stand/RehearsalSeatGrid.vue` — outer `v-memo` on `.rsg-grid` gated by `hasOnion`, post-flush differential DOM color sync via `seatElByKey` + `SWATCH_STYLE_CACHE`, longhand `background-color: var(--st-panel)` (unlocking Blink's `MatchedPropertiesCache` fast path), `height: 38px; contain: strict` on `.rsg-seat`, และ coalesced tooltip `title` sync สำหรับผัง `> 200` ที่นั่ง (ยังคง `seatLabel · zoneName · color · badge` ครบถ้วน)
  4. `frontend/src/composables/stand/useStudioEditor.ts` — `shallowRef` สำหรับ `doc`/`dashboard`, `markRaw` บนผล `compileTimeline`, และ singleton `EMPTY_COLORS`/`EMPTY_SEAT_SET`
  5. `frontend/src/components/stand/studio/StudioTimeline.vue` — `moveSeatCountByClipId` computed map แทนการสแกน `Object.keys(clip.moves)` ซ้ำใน template
  6. `frontend/src/views/stand/StandStudioView.vue` — stabilize `:zones` (`dashboardZones`) & `@update:reverse` (`handleReverseUpdate`) props และ `contain: layout style` บน `.stv-side`, `.stv-monitor`, `.stv-stage-canvas`

| Benchmark | Target (`NFR-PERF-1`) | Baseline (Before Option A) | Final (After Option A, `STAND_ENFORCE_PERF_BUDGET=1`) | Speedup | Status |
|---|---|---|---|---|---|
| **`6B` TypeScript `compileTimeline`** (`150` seats, `28` slices, isolated) | `< 3.0 ms` (interactive Studio preview) | `median = 19.09 ms` (`min = 11.00 ms`) | **`min = 1.573 ms` · `median = 2.192 ms` · `p95 = 3.804 ms` · `max = 4.652 ms`** | **8.7×** | `✅ Passed` (100% SHA-256 parity `c7b09f02...` + `18/18` goldens) |
| **`6B` Python `compile_timeline`** (`150` seats, `28` slices, server-side save/publish) | `< 15.0 ms` server budget (within `NFR-PERF-2` `300 ms` API) | `median = 29.12 ms` (`min = 24.01 ms`) | **`min = 5.945 ms` · `median = 7.820 ms` · `p95 = 13.969 ms`** · release `360,634 B <= 4 MiB` · student `6,995 B <= 200 KB` | **3.7×** | `✅ Passed` (100% SHA-256 parity + `18/18` goldens + fast-fail `< 50 ms`) |
| **`6C` Chromium `150`-seat (`10×15`) cue switch** (`--workers=1`) | `< 16.0 ms` | `median = 21.70 ms` | **`min = 5.80 ms` · `median = 7.10 ms` · `p95 = 10.20 ms` · `max = 10.20 ms`** · `stableNode = true` | **3.1×** | `✅ Passed` (+ playhead `translate3d` `20` transforms, `left = [""]`) |
| **`6C` Chromium `500`-seat (`20×25`) cue switch** (`--workers=1`) | `< 16.0 ms` | `median = 51.80 ms` | **`min = 11.40 ms` · `median = 14.40 ms` · `p95 = 19.00 ms` · `max = 19.00 ms`** · `stableNode = true` | **3.6×** | `✅ Passed` |
| **`6C` Chromium `1,050`-seat (`30×35`) advisory probe** | Advisory (`ADR-016` `> 1,000` `<canvas>` gate) | `median = 90.10 ms` | **`min = 18.50 ms` · `median = 24.40 ms` · `p95 = 31.10 ms`** · `stableNode = true` | **3.7×** | `ℹ️ Telemetry` (ยืนยันเกณฑ์ `ADR-016`: DOM+`v-memo` ผ่าน `150–500` ที่นั่ง `< 16 ms`, เริ่มเกิน `16 ms` ที่ `> 1,000` ช่อง) |

*(หมายเหตุ: CPython pure-Python `compile_timeline` ใช้เฉพาะตอนบันทึก/เผยแพร่ฝั่งเซิร์ฟเวอร์ — `median 7.820 ms` ต่ำกว่างบ admin API `300 ms` ของ `NFR-PERF-2` ถึง `38×` และบันทึกไว้ชัดเจนว่าตัวเลข `< 3.0 ms` สำหรับ interactive preview 60fps ฝั่ง Studio บังคับใช้บน TypeScript runtime; การรัน `6C` strict `< 16 ms` ต้องใช้ `--workers=1` เพื่อไม่ให้ Playwright parallel workers แย่ง CPU กัน)*

### 10.5 Subphase `6E` — Visual QA, Responsive & 6-PDF A4 Verification (`2026-12-06`)

- **`StandStudioView` (`1280×720`)**: พาเนลซ้าย/ขวาเปิดครบ, พับ/กางด้วย `[` และ `]` ทำงานถูกต้อง, `overflowX = 0`, `.stand-studio-dark` background `rgb(9, 9, 11)` (`#09090b`), `0` `pageerror`.
- **`StandStudioView` (`900×720`, `< 1024px`)**: พาเนลซ้าย/ขวาพับอัตโนมัติ, กด `[` เปิด Slide-over Drawer (`position: absolute`), `overflowX = 0`, `0` `pageerror`.
- **`SeatReview` (`360×740`)**: ผ่านทั้งบน Mocked UI และ Real-Backend `P6-RB2` (`overflowX <= 4px`, zero-seat `403` ไม่รั่ว `project.name`).
- **`GalleryView` Chromium A4 Portrait PDFs (6/6 ผ่านครบทุกโหมด × แหล่งข้อมูล)**:
  - `seat × published` (`57,740 B`), `seat × draft` (`71,228 B`), `row × published` (`110,458 B`), `row × draft` (`121,292 B`), `conductor × published` (`115,385 B`), `conductor × draft` (`134,716 B`) — ทั้ง 6 ไฟล์เป็น `%PDF-` Portrait A4 (`595×842 pt`), `@media print` ซ่อน `.st-mobile-top` และ `.gv-no-print`, และป้าย `DRAFT — ยังไม่เผยแพร่` ปรากฏเฉพาะ 3 ไฟล์ `draft` (ไม่ปรากฏใน 3 ไฟล์ `published`).

### 10.6 Subphase `6F` — Initial Full-Repo Verification Sweep (`2026-12-06`, before independent review)

| Gate | Command / Scope | Pre-review Result |
|---|---|---|
| **G1. Full Backend Regression** | Host `backend/.venv/bin/pytest tests -q -rs` against Docker `test_db:5436` + `test_redis:6380` (`38` files, `STAND_ENFORCE_PERF_BUDGET=1`) | **`300 passed, 1 skipped`** (`486.77s`, `0` failures; only skip = optional `STAND_GREEN_TEST_DATA`) |
| **G2. Deploy / Rollback Guard** | `bash scripts/test-stand-deploy-guard.sh` | **Passed (`exit 0`)** |
| **G3. Frontend 4 Mandatory Gates** | `vue-tsc` + `lint` (`oxlint`+`eslint`+`colors`+`palette`) + `test:unit` (`42` files) + isolated strict `6B` + `vite build` | `vue-tsc` `0` errors · `oxlint` `0/0` (`230` files) · `eslint` `0` errors (`1` pre-existing `.skip()` warning) · `lint:colors` ✅ · `lint:palette` ✅ · Vitest **`42/42` files / `459` tests passed** · strict `6B` TS **`median 2.192 ms < 3.0 ms`** · `vite build` ✅ |
| **G4. Full Mocked Playwright E2E + Strict `6C`** | `npm run test:e2e` (`10` specs) + `STAND_ENFORCE_PERF_BUDGET=1 npx playwright test e2e/stand-performance.spec.ts --workers=1` | Full E2E **`53 passed, 6 skipped`** (`1.3m`, `0` Pixel regressions, `20/20` `stand-review.spec.ts`) · Strict `6C` **`3/3` passed** (`150`-seat `7.10 ms`, `500`-seat `14.40 ms`, `1,050`-seat advisory `24.40 ms`) |
| **G5. Real-Backend E2E (Phases 1–6)** | `e2e/stand-real-backend.spec.ts` (`6` tests) on fresh migrated `031` disposable PG + Redis `/14` + live FastAPI (`STAND_STUDIO_V1_WRITES_ENABLED=true`) | **`6/6` passed** (`1.5m`): `admin_p95 = 112.5 ms < 300 ms`, `student_p95 = 68.3 ms < 400 ms`, `student_payload = 11,201 B <= 200 KB`, 20 sustained live transitions **`p95 = 2,199 ms <= 2,500 ms` (`rateLimits = 0`)**, all 5 roles verified, disposable DB dropped cleanly |
| **G6. Diff Hygiene & Separation (`SEP-1..8`)** | `git diff --check && git status --short` | `0` whitespace errors · `0` Pixel domain files touched · `0` migrations touched · `0` stray temp files |

- **Git Checkpoint Status:** การเปลี่ยนแปลงของ Phases 4–6 ทั้งหมดอยู่บน working tree ของ `main @ d79d93c` (ยังไม่ได้รัน `git commit` รอการอนุมัติและสร้าง Git checkpoint จากผู้ใช้)
- **Out-of-Scope / Post-Redesign Deferred (`ROADMAP.md` §4 / `SPEC.md` §11.2):** รายการ Deferred ทั้งหมด (ARQ Worker Export 5 ชุด / Finding `#18`, Full Legacy `public.*` Cutover / Finding `#17`, Showcase 3 แท็บ / Cinema Player, Audio/Video upload, `<canvas>` renderer, Project-Wide Live) แยกออกจากการตรวจรับ Phase 6 อย่างชัดเจน และ §9.3 บันทึกรายการตรวจบนอุปกรณ์จริง (iOS/Android audio unlock & Wake Lock, เครื่องพิมพ์ A4 จริง, Production Swarm rollout) ไว้สำหรับ operator sign-off.

## 11. Completion Report After Independent Review

**Disposition** — The functional review fixes are ready for targeted re-review. Phase 6 sign-off is open on the 500-seat rendering budget, the mobile touch-target criterion, and the planned Git checkpoint. Results in §10 are historical. This section records verification of the working tree after the fixes.

### 11.1 Review Resolution

| Finding | Resolution and evidence |
|---|---|
| High — Draft seat sheet printed as Published after switching tabs | Gallery invalidates its seat snapshot and preview on a source change in any tab. Returning to the seat tab reloads the selected source. [Gallery regression](../../../frontend/src/__tests__/standGalleryPrint.spec.ts) |
| High — Deleted song remains visible during inactive Live Follow | SeatReview revalidates the displayed song when live becomes inactive and during the waiting period. It clears a removed song, its overview and its cache while continuing to poll the selected layout. [Student regression](../../../frontend/src/__tests__/standSeatReviewLive.spec.ts) |
| High — An in-flight write on the old layout strands Start on the new layout | The completed request releases the write queue even when its own result is stale. The queued Start sends the new layout’s sequence and release ID. [Conductor regression](../../../frontend/src/__tests__/standLiveConductor.spec.ts) |
| Medium — An old dual-color swatch covers the new cue after reversing the grid | Grid reconciliation retains gradient tracking for reused DOM nodes and clears the old gradient when the next seat color is solid or empty. [Grid regressions](../../../frontend/src/__tests__/standSeatGridMemo.spec.ts) |
| Medium — Compiler accepts an explicit empty target for an unpainted seat | Both compilers preserve `TARGET_MISMATCH` and the publish block for this input. [Python regression](../../../backend/tests/test_stand_timeline_compiler.py) · [TypeScript regression](../../../frontend/src/__tests__/standTimelineCompiler.spec.ts) |
| Medium — Benchmark passed without checking the rendering update or measured playhead cadence | The strict browser test now measures cue switching through Chromium’s rendering update, samples 36 playhead frame intervals, and checks that seat styles stay stable during an unchanged cue. The instrumented gate exposes an open 500-seat budget miss. [Chromium benchmark](../../../frontend/e2e/stand-performance.spec.ts) |
| Medium — Planned Phase 4–5 checkpoint is missing | **Open.** Phases 4–6 are in one uncommitted working tree on `d79d93c`. Independent rollback of Phase 6 from a reviewed Phase 4–5 checkpoint has no Git evidence. |

All seven functional regression cases reproduced their expected failures before the fixes, including two grid cases and compiler coverage in both runtimes.

### 11.2 Verification

| Gate | Actual result after review fixes |
|---|---|
| G1 — Backend | Full host pytest run with `STAND_ENFORCE_PERF_BUDGET=1` against the test PostgreSQL and Redis services: **301 passed, 1 skipped** in 526.98 s. The optional external Green pilot was skipped. The focused compiler and benchmark run passed 29 tests. The 150-seat server compile measured **7.739 ms median**, below 15 ms. Release size was `360,634 B`, and seat payload was `6,995 B`. |
| G2 — Deploy and rollback guard | `bash scripts/test-stand-deploy-guard.sh` passed the `030` and `031` dry-run cases. |
| G3 — Frontend | `vue-tsc`, production Vite build, Oxlint, ESLint, brand colors and palette checks passed. ESLint reported one existing conditional `.skip()` warning. Vitest passed **465 tests across 42 files**. The isolated strict TypeScript benchmark passed both cases, with a **2.404 ms** compile median. A strict run alongside the full unit suite measured **3.872 ms** and failed its 3 ms timing assertion. |
| G4 — Mocked browser suite | **53 passed, 6 skipped** under standard CI thresholds. All 20 `stand-review.spec.ts` tests passed. The six real-backend cases ran separately. |
| G4 — Chromium performance | Final strict single-worker run: **2 passed, 1 failed**. Cue-switch median was **13.30 ms** for 150 seats and **20.00 ms** for 500 seats against `< 16 ms`. The first strict run also missed at 500 seats (**19.20 ms**). Playhead median interval was **16.70 ms** with 36 distinct transforms and zero seat-style mutations. The 1,050-seat advisory median was **35.10 ms**. The post-render browser task measures completion of Chromium’s rendering update and can include task scheduling delay. |
| G5 — Real backend | **6/6 passed** on fresh FastAPI `031`, disposable PostgreSQL and Redis with v1 writes enabled. Admin API p95 **146.8 ms**, student API p95 **86.2 ms**, scoped student payload **11,201 B**, 20-transition live p95 **2,259 ms**, and **0** `429` responses. The five-role journey also passed with a separate non-admin project head. Both disposable databases were dropped. |
| G6 — Visual and operator checks | Chromium produced **six portrait A4 PDFs** at approximately `595 × 842 pt`. Extracted text showed `DRAFT` on all three draft sheets and the published seat cues after switching sources across tabs. At `360 px`, SeatReview had **0 px horizontal overflow**. Its `0.5×` speed button measured **45 × 28 px**, below the `44 px` touch-target height in [UI-SPEC §17](../UI-SPEC.md#17-visual-qa-checklist). Earlier responsive checks are in §10.5. The four-sided legacy label check, manual acceptance beyond these browser assertions, and the physical checks in §9.3 remain open. |
| G7 — Git and docs | Reviewed **34 modified paths and 20 untracked paths** against `d79d93c`. Tracked and untracked whitespace checks passed. The diff contains Stand implementation, tests, and docs. It contains no API route, schema migration, dependency, deployment or Pixel-domain change. [Roadmap](../ROADMAP.md) |

The backend rerun used host `backend/.venv/bin/python -m pytest -p no:cacheprovider tests -q -rs` with the disposable test harness. Frontend lint ran the four checks without automatic fixes. Playwright used production Vite previews on isolated local ports and wrote artifacts to a temporary directory.

### 11.3 Limits and Dependencies

- The 500-seat result blocks Phase 6 performance sign-off. The Chromium trace points to style recalculation during the frame. An isolated `content-visibility` trial did not meet the budget and was discarded. Retain the 16 ms criterion for approval and keep the 1,050-seat probe advisory under ADR-016.
- The [Phase 4 section-marker edge case](phase-4-advanced-studio.md#103-limitations-and-phase-5-dependencies), [operator checks](#93-operator--physical-device-checklist-outside-headless-linux-scope), and [post-redesign backlog](../ROADMAP.md#4-post-redesign--deferred-gate--deferred) remain tracked. Legacy cutover and ARQ exports still depend on closing Findings #17 and #18, respectively.
- Next-phase work depends on disposition of the open performance and visual acceptance items, final approval, and a reviewed Git checkpoint. The next phase and deployment have not started.
