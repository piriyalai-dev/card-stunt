# Handoff Guide — PIRIvoice Stand & Pixel Stand UX/UI Redesign

**Last Updated:** 2026-12-07  
**Current Gate:** **Stopped at Approval Gate A** (awaiting product-owner UX/UI sign-off)  
**Baseline Git State:** Branch `main` at commit `a361c9f` — **zero production files modified** (`git diff` is empty; only untracked files under `docs/6-ux-redesign/` and `design/pirivoice-clean-workspace/` were added).

---

## 1. Current Phase & Program Status

| Phase | Scope | Status |
|---|---|---|
| **Phase 1** | Discovery & current system audit (`PIRIvoice Stand` + `Pixel Stand`) | **Completed** (`docs/6-ux-redesign/01-discovery-and-audit.md`) |
| **Phase 2** | Design system, page/studio exploration & interactive prototypes | **Completed** (`docs/6-ux-redesign/02..04` + `design/pirivoice-clean-workspace/`) |
| **Approval Gate A** | Product-owner evaluation of designs, prototypes & open decisions | **CURRENT STOP — Do NOT start Phase 3 until owner approves Gate A** |
| **Phase 3** | Repository-specific technical implementation plan | Not started (blocked on Gate A) |
| **Phase 4** | Independent technical review & plan remediation | Not started |
| **Approval Gate B** | Product-owner approval of reviewed implementation plan | Not started — **no production code edits before Gate B** |
| **Phase 5** | Shared design tokens & management page implementation | Not started |
| **Phase 6** | Stand Studio (`Default` + `Advanced`) & Pixel Stand implementation | Not started |
| **Phase 7** | Regression testing, usability testing & final sign-off | Not started |

---

## 2. Completed Deliverables & File Paths

### Documentation (`docs/6-ux-redesign/`)
- `docs/6-ux-redesign/00-handoff.md` — This master handoff index for the next agent.
- `docs/6-ux-redesign/01-discovery-and-audit.md` — Source-backed audit of all Stand & Pixel Stand routes, verification of UX spec assumptions, root causes of the `#f87171` pink dot (`BUG-ST-01`) and 17-column Studio clipping (`BUG-ST-02`), and 16 code-verified production bugs (`BUG-ST-01..11`, `BUG-PX-01..05`, recorded without patching).
- `docs/6-ux-redesign/02-design-system-and-ia.md` — **PIRIvoice Clean Workspace** tokens (`#A92132` brand, `#2563EB` selection, Light + Charcoal themes), orthogonal seat/plate visual grammar, task-grouped Stand & Pixel Stand IA, and standardized Thai terminology.
- `docs/6-ux-redesign/03-interaction-and-mode-contract.md` — Lossless `Default ↔ Advanced` contract mapped onto canonical `TimelineSourceDoc v1`, plain-Thai complex-timing prompt, teacher workflows, 7 justified refinements over the HTML reference, and Pixel Stand workflow refinements.
- `docs/6-ux-redesign/04-feature-retention-and-decisions.md` — Complete zero-loss feature retention matrix (Stand + Pixel Stand) and the 6 unresolved Gate A product decisions.

### Interactive Prototypes (`design/pirivoice-clean-workspace/`)
- `design/pirivoice-clean-workspace/README.md` — Launch instructions, navigation map, scenario presets, and prototype limitations.
- `design/pirivoice-clean-workspace/index.html` — Zero-build browser entry point (`file://` and HTTP compatible).
- `design/pirivoice-clean-workspace/tokens-and-ui.css` — PIRIvoice Clean Workspace CSS tokens, responsive shells, fit-to-view 9×33 grid, multitrack timeline, and 5×5 plate components.
- `design/pirivoice-clean-workspace/engine.js` — Shared in-memory choreography (`TimelineSourceDoc v1` + `Two-Register` simulation) and Pixel Stand `5×5` plate store + 6 scenario presets + 50-step Undo/Redo.
- `design/pirivoice-clean-workspace/stand-studio.js` — Interactive **Default Studio (`โหมดทั่วไป`)** (Layout A & Layout B) and **Advanced Studio (`โหมดไทม์ไลน์`)** operating losslessly on the same document.
- `design/pirivoice-clean-workspace/stand-management.js` — Interactive `AppLauncher`, all 9 Stand management/print/rehearsal pages, `LiveConductorView` (with `lockdown` warning), and `SeatReview` mobile preview.
- `design/pirivoice-clean-workspace/pixel-stand.js` — Interactive Pixel Stand Admin, Event Workspace, direct Side A/B palette view, in-shell Image Converter, fullscreen `Pixel Studio` (`5×5` sub-cell painting), `3D Stadium`, `LiveControl`, `ExportCenter`, and `StudentViewer`.
- `design/pirivoice-clean-workspace/app.js` — Isolated top `PROTOTYPE HARNESS` bar (collapsible; separated from production UI).
- `design/pirivoice-clean-workspace/verify-prototype.mjs` — Automated headless Playwright verification script.

---

## 3. Locked Product & Architectural Decisions

1. **Visual Baseline (`Owner-Approved`):** Use `~/reports/pirivoice-stand-visual-direction.html` and Spec §11.5 (`PIRIvoice Clean Workspace`) — refinement, not reinvention.
2. **Primary Brand Color (`Owner Decision #1 — Locked`):** Use `#A92132` (`--brand`) in production UI. (`#B91C1C` comparison exists strictly inside the prototype harness bar; do **not** add brand-color customization to production UI.)
3. **No Cheer Stand Image Importer (`Owner Decision #2 — Locked`):** Do **not** add an image-to-target-color importer to Cheer Stand. Keep Cheer Stand's `targets` painting, `จับคู่สีกับอุปกรณ์`, and `saved_patterns`; keep image importing, CIELAB/dither quantization, and `5×5` plate conversion exclusively inside **Pixel Stand**.
4. **Strict Module Separation (`SEP-1..8`, `ADR-008`, `stand/no-pixel-imports`):** Cheer Stand (`stand.*` DB schema, `/stand/**` routes, `styles/stand.css`) and Pixel Stand (`public.*` DB schema, `/admin/**` & `/e/:slug` routes, `components/ui/`) share visual language and infrastructure only — never cross-import domain code, schemas, or `SeatMapEditor.vue` (`eslint.config.ts:102-178`).
5. **Canonical Choreography Engine Alignment (`TimelineSourceDoc v1`):**
   - `Default` and `Advanced` Studio are two views over the same `TimelineSourceDoc v1` (`useStudioEditor.ts` + `timelineCompiler.ts` / `timeline_compiler.py`).
   - `main_clips` (`BaseStateClip`) is **gapless** from `beat = 0`: `Normal` shifts later `main_clips` while keeping `lyric_blocks`/`overlay_tracks` fixed; `Ripple` also shifts/stretches synced `lyric_blocks`/`overlay_tracks`/`sections`; `Rolling` adjusts adjacent `main_clips[i]`/`[i+1]` without changing `total_beats`.
   - When a Default Mode duration/delete/reorder edit affects `lyric_blocks` or `overlay_tracks`, ask the user in plain Thai whether to shift synced tracks along (`Ripple`), move only main cues (`Normal`), or open `โหมดไทม์ไลน์`.

---

## 4. Prototype Launch & Verification Instructions

- **Direct browser open (no server required):** Open `design/pirivoice-clean-workspace/index.html` (`file:///home/singto1597/program_projects/card-stunt/design/pirivoice-clean-workspace/index.html`).
- **Optional static server:** `cd design/pirivoice-clean-workspace && python3 -m http.server 8765` → `http://localhost:8765`.
- **Re-run automated Playwright verification:**
  ```bash
  node design/pirivoice-clean-workspace/verify-prototype.mjs
  ```

### Verified Results & Known Prototype Limitations
- **Verified (`verify-prototype.mjs` exit 0):** `297` seats visible with `0` horizontal/vertical overflow across `1280×900` (`720/720px`), `1280×760` Layout B (`942/942px`, `229/229px`), and `1366×650` (`1028/1028px`); lossless `Default → Advanced → Default` round-trip (`5` main clips, `2` overlay wave clips, `3+` shared Undo steps); `0` false error markers on valid pink + dual-hand scenario; 1-click resolution of 73-seat mismatch; interactive `5×5` plate painting in Pixel Studio; `0` console/page errors; `git diff` empty.
- **Prototype limitations:** In-memory state only (resets on reload); JS simulation of `Two-Register` compilation rather than calling FastAPI; A4 print views render HTML preview tables rather than invoking the ARQ PDF worker; marquee rectangle drag-selection is represented via click, row/column headers, zone selectors, and brush painting.

---

## 5. Unresolved Product-Owner Decisions (Required at Approval Gate A)

Full context in `docs/6-ux-redesign/04-feature-retention-and-decisions.md` §3:
1. **Default Studio Layout:** Use **Layout A (Left Cue Rail)** by default and auto-adapt / offer **Layout B (Bottom Filmstrip)** on `<= 800px` short screens, or standardize on one?
2. **Stand Project Navigation:** Adopt the **8-item task-grouped sidebar** (`ภาพรวมงาน`, `ผังแสตน`, `รายชื่อนักเรียน`, `จัดการอุปกรณ์`, `เพลงและท่าเชียร์`, `ตรวจสอบและซ้อม`, `ควบคุมการแสดงสด`, `พิมพ์เอกสาร`, `ตั้งค่างาน`) with URL redirects from existing 5-tab paths?
3. **Studio Theme Policy:** Default `โหมดทั่วไป` to **Light** and `โหมดไทม์ไลน์` to **Charcoal** while keeping a manual `☀ / ☾` header toggle?
4. **Pixel Stand `designer` Side A/B Palette Binding (`BUG-PX-01`):** Allow `MANAGE_PALETTES` to bind `palette_a_id` / `palette_b_id` on events, or keep binding `admin`-only with a clear read-only status?
5. **Cheer Stand `lockdown` Live Conductor Policy (`BUG-ST-07`):** Keep Live Conductor accessible in `lockdown` with the prominent red *"จอมือถือนักเรียนถูกปิดอยู่"* warning + 1-click unlock for `head`, or block Live Conductor during `lockdown`?
6. **School Terminology:** Confirm `ท่าเชียร์` (Default Mode) + `คิว` (Advanced Timeline / Live Deck) and dynamic prop names.

---

## 6. Recommended Next Steps for Phase 3 (After Owner Approves Gate A)

Once the product owner approves Gate A and resolves Decisions #1–#6:
1. **Author the Phase 3 Technical Implementation Plan** (do **not** touch production code yet — Gate B follows Phase 4 review):
   - Map exact file modifications across `frontend/src/styles/stand.css`, `frontend/tailwind.config.js`, `frontend/src/{views,components,composables,router}/stand/**`, and `frontend/src/{views,components,layouts,router}/**` while keeping `stand/no-pixel-imports` green.
   - Plan Default Mode (`โหมดทั่วไป`) + Advanced Mode (`โหมดไทม์ไลน์`) inside `StandStudioView.vue` directly over `useStudioEditor.ts`, `studioOps.ts`, `studioAdvancedOps.ts`, and `timelineCompiler.ts` (zero duplicate compiler; verify all 18 golden fixtures in `stand_timeline_golden.json`).
   - Incorporate fixes for `BUG-ST-01..11` and `BUG-PX-01..05` (only scoping backend changes if explicitly approved for `BUG-PX-01`, `BUG-ST-04`, or `BUG-ST-09`).
   - Define subphases (Phase 5 Design System & Management → Phase 6 Studio & Pixel Stand → Phase 7 Regression & Usability), automated verification commands (`pytest`, `npm run type-check && npm run lint && npm run test:unit && npm run build`, Playwright E2E), and rollback strategy.
2. **Execute Phase 4 Independent Technical Review**, remediate findings, and stop at **Approval Gate B**.

---

## 7. Required Reading List for the Next Agent (In Order)

1. `AGENTS.md` and `CLAUDE.md` — Repo-wide rules, verification gates, and anti-bloat contract.
2. `docs/6-ux-redesign/00-handoff.md` through `docs/6-ux-redesign/04-feature-retention-and-decisions.md` — Complete Phase 1–2 discovery, tokens, mode contract, bug register, and Gate A decisions.
3. `~/reports/pirivoice-stand-ux-ui-redesign-specification.md` (especially §11.5 & §13–17) and `~/reports/pirivoice-stand-visual-direction.html` — Owner's UX brief and visual reference.
4. `design/pirivoice-clean-workspace/README.md` & `index.html` — Approved interactive reference prototypes.
5. `docs/5-cheer-stand/README.md`, `UI-SPEC.md`, `TIMELINE-SPEC.md`, `DECISIONS.md` (`ADR-001..019`) — Authoritative Stand architecture, `TimelineSourceDoc v1` compiler rules, and separation boundaries.
6. `docs/rules/frontend.md`, `docs/rules/backend.md`, `docs/rules/testing.md`, and `docs/4-developer-playbook/README.md` — Production coding, RBAC, asyncpg, and test conventions.
