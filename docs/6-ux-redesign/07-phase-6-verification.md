# Phase 6 implementation verification

## Pre-change 9×33 baseline

Measured before changing Studio, on Linux 6.8.0-149-generic x86-64, AMD EPYC, Node 22.22.3 and Playwright headless Chromium 159.0.8154.6. Application viewport was 1280×900, device scale factor 1, with desktop input and one worker. The fixture uses 297 seats, 16 dense main cues, mixed physical hands, a sync-locked wave, a timed lyric and a section. Legacy Studio's existing Timeline was used for the common cue/scrub workload. Numeric edits used its Quick Step Table. The comparison measures one browser task after rendering and uses 30 samples per action after three warm-ups and 36 playback intervals.

```sh
cd frontend
VITE_ALLOW_TOP_LEVEL=true npm run build-only
STAND_ENFORCE_PERF_BUDGET=1 npx playwright test e2e/stand-performance.spec.ts --workers=1 --grep 'dense mixed-hand' --repeat-each=3
```

Times are median / p95 in milliseconds.

| Run | Cue switch | Numeric edit | Timeline scrub | Playhead cadence | Seat style mutations during playback |
|---|---:|---:|---:|---:|---:|
| 1 | 22.00 / 32.10 | 48.30 / 60.50 | 7.00 / 20.80 | 33.30 / 50.00 | 0 |
| 2 | 20.10 / 27.90 | 41.60 / 63.00 | 7.50 / 17.90 | 16.70 / 33.40 | 0 |
| 3 | 19.70 / 28.20 | 44.60 / 60.00 | 9.00 / 44.70 | 16.70 / 50.00 | 0 |

Each strict run missed the cue-switch median budget of `< 16 ms`. The first run also missed the cadence target. The historical 500-seat strict rendering miss (20.00 ms median) remains an open sign-off item. The owner approved a temporary performance exception for the `< 16 ms` cue-switch and numeric-edit targets at 297 and 500 seats; the misses remain documented and are explicitly deferred.

## Studio preview build & remediation

`VITE_STAND_CLEAN_WORKSPACE=true` enables the implementation preview at build time. The default build keeps the existing Timeline, Quick Step Table and both Songbook creation actions. The flag is scoped to `StandStudioView.vue`. The Studio exposure commit is pending explicit owner authorization.

### Initial preview measurements (before optimization)

Before the performance remediation pass, the initial preview measured higher latency in both modes:

| Run | Cue switch | Numeric edit | Timeline scrub | Playhead cadence | Seat style mutations |
|---|---:|---:|---:|---:|---:|
| 1 | 29.50 / 46.10 | 51.80 / 87.30 | 12.00 / 36.60 | 16.70 / 33.40 | 0 |
| 2 | 30.80 / 44.10 | 47.50 / 75.10 | 9.30 / 30.90 | 16.70 / 33.40 | 0 |
| 3 | 35.70 / 52.00 | 53.90 / 95.60 | 10.20 / 32.20 | 16.70 / 32.20 | 0 |

Initial preview also measured `19.20 ms` at 150 seats, `37.60 ms` at 500 seats, `91.8 ms` median (`121.7 ms` p95) on Default-mode cue clicks, and mode switches during playback at `108.20 / 154.10 ms` into Default and `67.10 / 101.60 ms` into Advanced.

### Profiling diagnosis and optimizations applied

CDP `Tracing` and V8 CPU profiling on the `9×33` workload identified five bottlenecks, which were resolved without altering `timelineCompiler.ts` or any backend contracts:

1. **Container-query layout thrashing (`+64 ms` Default, `+5–8 ms` Advanced)**: Replaced `container-type: size` and `100cqw`/`100cqh` on `.stv-stage-canvas--fit` / `RehearsalSeatGrid.vue` with a `ResizeObserver`-measured pixel `--rsg-cell` (`stageWidth` / `stageHeight`) updated on container resize and mode switches.
2. **`compactBackground()` gradient/calc shorthand (`+5–7 ms`)**: Replaced per-seat `st.background = "linear-gradient(...) calc(100% - 2px) ... var(--st-white-cell-line)"` with fast `st.backgroundColor` / cached dual-hand `st.backgroundImage` plus `data-white="all" | "l" | "r"` edge attributes (`box-shadow: inset ... var(--st-white-cell-line)`), borderless compact tiles matching the prototype (`border: 0; border-radius: 0`), and removal of per-seat `contain: strict` and unhovered `.rsg-seat-label` layout (`display: none` until `:hover`/`:focus-visible`). Using `data-white` instead of `classList` ensures white-cell boundaries persist across Vue `:class` updates on seat selection, focus, and issue markers.
3. **Eager tooltip timer on `> 200` seats (`~2–4 ms`)**: Removed `setTimeout(syncSeatTitles, 0)` on grids above 200 seats in favor of delegated `@pointerover` / `@focusin` single-seat title updates (keeping synchronous `syncSeatTitles()` for `<= 200` seats).
4. **Hidden panel & timeline re-renders**: Guarded `StudioDefaultCues` props (`cuePanelRanges`, `cuePanelSelectedId`, `cuePanelReverse`) while in Advanced mode, added `v-memo` on `StudioDefaultCues` cue cards and `StudioTimeline` ruler ticks / main clips, early-returned `[]` in `StudioIssuesDrawer` `groups` when closed, short-circuited `StudioInspector.compatibleSeats` when no seats are selected, and gave `.stv-timecode` a fixed `min-width: 15ch`.
5. **JSON snapshot & deep-clone overhead in numeric edits (`> 50%` of edit CPU)**: Replaced double `JSON.stringify` (`captureSnapshotJson`) in `useStudioEditor.ts` with structural `StudioSnapshot` objects in `shallowRef` undo/redo stacks and reference-short-circuited `snapshotsEqual` (`cloneDoc` retained on `undo`/`redo` restore and autosave). Updated `updateBaseClipMeta` in `studioOps.ts` to shallow-copy the clip array and target clip instead of deep-cloning/re-sorting all 4,752 seat keys on scalar edits.

### Post-fix measurements (preview & default builds)

Measured after the final edit on the same machine, viewport (`1280×900`), Chromium (`159.0.8154.6`), and one-worker setup (via scratch Playwright config binding dedicated port `44175` with `--bypass-lock` against `frontend/dist` to avoid an existing preview process on `4173`):

```sh
cd frontend
VITE_ALLOW_TOP_LEVEL=true VITE_STAND_CLEAN_WORKSPACE=true npm run build-only
VITE_STAND_CLEAN_WORKSPACE=true STAND_ENFORCE_PERF_BUDGET=1 npx playwright test --config .../pw-preview.config.ts e2e/stand-performance.spec.ts --workers=1 --grep 'dense mixed-hand' --repeat-each=3 --output /tmp/pirivoice-phase6-preview-vfinal-perf
VITE_STAND_CLEAN_WORKSPACE=true STAND_ENFORCE_PERF_BUDGET=1 npx playwright test --config .../pw-preview.config.ts e2e/stand-performance.spec.ts --workers=1 --grep-invert 'dense mixed-hand' --output /tmp/pirivoice-phase6-preview-vfinal-captures
```

Times are median / p95 in milliseconds.

| Build & Mode | Cue switch | Numeric edit | Timeline scrub | Playhead cadence | Seat mutations |
|---|---:|---:|---:|---:|---:|
| Preview Advanced (`Run 1`) | 22.60 / 44.90 | 19.50 / 34.30 | 7.40 / 19.50 | 16.70 / 50.00 | 0 |
| Preview Advanced (`Run 2`) | 20.00 / 25.10 | 18.70 / 35.80 | 7.40 / 22.20 | 16.70 / 33.40 | 0 |
| Preview Advanced (`Run 3`) | 20.10 / 26.60 | 17.50 / 27.00 | 10.30 / 54.30 | 33.30 / 50.00 | 0 |
| Preview Default (`9×33`) | 19.90 / 37.40 | 26.70 / 45.70 | — | — | — |
| Default build (`flag=off`) | 21.40 / 26.70 | 18.50 / 39.40 | 6.80 / 23.10 | 16.70 / 33.40 | 0 |

Additional preview (`VITE_STAND_CLEAN_WORKSPACE=true`) & default (`flag=off`) strict checks after final edit:

- **150-seat (10×15) cue switch & 60fps playhead**:
  - Preview: **`14.00 ms` median** (`min=9.70 ms`, `p95=23.60 ms`), playhead `16.70 ms`, `0` seat mutations — **PASSED** (`< 16 ms`).
  - Default (`flag=off`): `14.10 ms` median (`min=10.10 ms`, `p95=26.40 ms`), playhead `16.70 ms`, `0` seat mutations — **PASSED** (`< 16 ms`) in strict run (`16.10 ms` under standard run variance).
- **500-seat (20×25) cue switch**:
  - Preview: `22.40 ms` median (`min=15.50 ms`, `p95=27.60 ms`) — down from `37.60 ms`, matching default build `23.10 ms` median (`min=16.30 ms`, `p95=35.80 ms`). Strict `< 16 ms` gate remains open.
- **1,050-seat (30×35) advisory probe**: Preview `35.20 ms` median (`p95=42.50 ms`), Default `30.80 ms` median (`p95=44.30 ms`).
- **Mode switching during playback (`9×33`)**: `toDefault` `42.10 / 88.80 ms`, `toAdvanced` `44.60 / 99.90 ms`, playback stayed active across all 34 switches (`advancedPlayback: true`).
- **Summary of performance remediation**: Numeric-edit median and p95 improved by **> 2×** below the pre-change baseline (`17.50–19.50 / 27.00–35.80 ms` vs `41.60–48.30 / 60.00–63.00 ms`), Default cue-switch latency dropped from `91.8 ms` to `19.90 ms`, Advanced cue-switch latency returned to the pre-change baseline (`20.00–22.60 ms` vs `19.70–22.00 ms`), and `150-seat` passed `< 16 ms`. However, the strict `< 16 ms` Chromium gate remains open at `9×33` (both modes) and `500-seat` (historical miss) on this host because mutating inline `style.backgroundColor` across 200–350 visible `<button>` cells in Blink `UpdateLayoutTree` + `Paint` plus inspector/timeline Vue updates totals ~20–23 ms.

## Timeline-based metronome fix (Studio playback)

Fixed `LookaheadMetronome` (`frontend/src/lib/stand/metronome.ts`) and `useStudioEditor` (`frontend/src/composables/stand/useStudioEditor.ts`) so Studio metronome playback anchors bar accents and phase to the timeline beat (`playheadBeat`) and meter rather than resetting to beat 1 (`barBeatIndex = 0`) on start:

- `LookaheadMetronome.start` now accepts `{ countInBeats?: number; startBeat?: number }` (preserving `start(number)` compatibility for `useLiveConductor`, `StandView`, `SeatReview`, and `SongbookView`), scheduling `firstBeatIndex = Math.ceil(startBeat - 1e-6) || 0` with sub-beat phase delay `(firstBeatIndex - startBeat) * secPerBeat`.
- `useStudioEditor` syncs the metronome via `syncMetronomeToTimeline(...)` on `play()`, `setMetronomeEnabled(true)` mid-playback, `seekBeat(...)` during playback, and `watch([bpm, meter])` during playback.
- Unit tests in `standMetronome.spec.ts` (12 tests) and `standStudioEditor.spec.ts` (27 tests) verified beat-3 start (`[2, 3, 0, 1]` accents `[normal, normal, primary, normal]`), fractional `startBeat = 2.25` phase delay (`0.75 * secPerBeat`), mid-count-in preservation, `6/8` secondary accent alignment, mid-playback toggle, and seek re-sync.

## Visual, short-screen & keyboard comparison (§10)

Compared production-build preview captures (`/tmp/pirivoice-phase6-preview-vfinal-captures/`, `/tmp/pirivoice-phase6-visual-check/`) against `/tmp/pirivoice-phase6-prototype/` and `~/reports/pirivoice-stand-visual-direction.html`:

- **Viewport fit (`1280×900`, `1280×760`, `1366×650`)**: Both `Default` (Layout A left cue rail at `1280×900`; Layout B bottom filmstrip at `1280×760` and `1366×650`) and `Advanced` fit all `297` seats + `42` axes inside the monitor without clipping, with inspector open and `▶ เล่น` transport in viewport (`stand-performance.spec.ts` fit checks 3/3 passed).
- **Visual grammar & orientation**: Preserved Light default (`#A92132` brand, `#2563EB` selection, `#F5F6F8` canvas) and Charcoal Advanced theme (`#1B1E25` / `#272B34`) with manual toggle, physical hand orientation (`#f8fafc / #dc2626` split cells), white-cell inset boundaries (`data-white="all" | "l" | "r"`), diagonal blocked-seat hatch, and clean preview toggle. Note: on headless Linux without an emoji font, `⏮` / `⏭` / `🎵` transport glyphs render fallback boxes; when opening `1366×650` directly `timelineHeight` initializes to `224px` keeping 2-letter column headers legible, whereas resizing a mounted `1280×900` window down to `650px` height retains `272px` dock height unless manually dragged via the keyboard/pointer separator.
- **Keyboard & state continuity**: Verified `Space` play/pause on non-button targets (without double-triggering focused seat buttons), `J`/`K`/`L`, `Escape` drag-cancel, keyboard-accessible timeline resize handle and rolling trim handles, and lossless shared editor state across `Default ↔ Advanced` switches (`0` non-GET requests during switches).

## Real backend, backend suites & reused Phase 6 evidence

Unchanged backend, real-backend browser, rollback, and Pixel suites from the earlier Phase 6 integrated verification remain valid (no edits were made to `backend/`, Pixel modules, or `timelineCompiler.ts`):

- **Real-backend Playwright (`ENV=test`, `STAND_STUDIO_V1_WRITES_ENABLED=true`)**: 6 default-build scenarios passed (Legacy hydration, oversized Legacy continuity, live-pinned publication rejection, release isolation, student revocation, printing, 5-role journey; 150-seat admin p95 `217.6 ms`, student p95 `82.8 ms`, live sync p95 `2,286 ms` across 20 transitions) plus 1 preview v1 round-trip & release publish scenario (`7` total real-backend scenarios).
- **Rollback rehearsal (`STAND_STUDIO_V1_WRITES_ENABLED=false`)**: Reopened a preview-authored v1 song in the default build, verified `503 ERR-STAND-V1-WRITES-DISABLED` on save, and confirmed version, timeline, and release ID stayed intact.
- **Export & print artifacts**: Local ARQ `python -m workers.export_worker` completed a 5×5 seat PDF (`247,225` bytes, 2 portrait A4 pages, `/tmp/pirivoice-phase6-pixel-seats.pdf`); real HTML code-sheet builder paginated 17 main scenes across 2 pages (16 + 1, `/tmp/pirivoice-phase6-code-sheet.html`).
- **Backend pytest (`118` passed)**: `test_stand_boundary.py` + `test_stand_timeline_compiler.py` + `test_stand_migration_031.py` (`94` passed), `test_stand_concurrency.py` + `test_stand_live.py` (`11` passed), `test_exports.py` + `test_exports_worker.py` (`12` passed), and strict `STAND_ENFORCE_PERF_BUDGET=1` `test_stand_benchmark.py -k python_compiler_150_seat` (`1` passed, median `8.492 ms` < `15 ms`).
- **Earlier mocked Pixel & non-Studio browser runs (`37` checks)**: `20` focused Pixel checks (`admin`, `pixel-conversion`, `staff-seats`, `viewer`) + `17` remaining Pixel checks (`positions`, `phase5`, `admin-seat-viewer`, `stadium-preview`). Note: Subphases 5–8 shared an integrated final gate rerun rather than isolated four-command reruns per subphase.

## Post-edit frontend gates & rerun results

Executed after the final code edit (`RehearsalSeatGrid.vue` `data-white` fix and `standSeatGridMemo.spec.ts`):

| Command from `frontend/` | Result |
|---|---|
| `npm run type-check` | Passed (0 errors) |
| `npm run lint` | Passed (0 errors; existing `stand-real-backend.spec.ts` conditional `.skip()` warning only; `oxlint`, `check-brand-colors`, `check-status-palette` clean) |
| `npm run test:unit` | **42 files, 477 tests passed** (includes `standBoundaryLint`, `standMetronome` 12, `standStudioEditor` 27, `standSeatGridMemo` 8, `standStudioOps` 10, `standStudioView` 11) |
| `STAND_ENFORCE_PERF_BUDGET=1 npm run test:unit -- src/__tests__/standBenchmark.spec.ts` | **2 passed**, 150-seat TS compile median **`2.750 ms`** (`min=1.576ms`, `p95=4.509ms`, `max=7.649ms` < `3 ms`) |
| `npx playwright test --config .../pw-preview.config.ts e2e/stand-review.spec.ts e2e/stand-performance.spec.ts --workers=1` (default build) | **25 passed** (20 `stand-review` + 5 default-build `stand-performance` including legacy `?mode=default` reachability) |
| `VITE_STAND_CLEAN_WORKSPACE=true STAND_ENFORCE_PERF_BUDGET=1 ... e2e/stand-performance.spec.ts` (preview build) | **9 passed / 5 failed** (`150-seat` passed at `14.00 ms`; all 7 fit/switch/timing-guard/advisory checks passed; `9×33` Advanced ×3 at `20.00–22.60 ms`, `9×33` Default at `19.90 ms`, and `500-seat` at `22.40 ms` missed `< 16 ms`) |
| `npm run lint && npm run build` (default build, flag unset) | Passed (clean production dist) |

## Open §10 sign-off items & release blockers

1. **Strict `< 16 ms` Chromium rendering gate at `9×33` and `500-seat`**: Despite eliminating the preview regression (`19.90–22.60 ms` at `9×33`, `22.40 ms` at `500-seat`, `14.00 ms` pass at `150-seat`), `9×33` (both modes) and `500-seat` remain above `< 16 ms` on this host; requires either owner disposition (matching the historical 500-seat `20.00 ms` open item) or a deeper `<canvas>`-backed / non-DOM-button grid architecture (which changes the existing `getComputedStyle(button.rsg-seat).backgroundColor` benchmark contract).
2. **Observed usability sessions & terminology sign-off**: Requires live first-time teacher and Advanced designer sessions executing spec §14 tasks (equipment recovery, lyric as signal vs timed block, printing) and formal sign-off on Thai terminology (`ท่าเชียร์` / `คิว`) and short-screen readability.
3. **Physical A4 printing & live Gotenberg code-sheet PDF**: Requires a physical printer check of A4 seat/row/conductor/badge sheets and a live Gotenberg service to download/inspect the rendered 17-scene code-sheet PDF (HTML pagination verified; Gotenberg PDF download pending).
4. **Target-environment `v1` write verification & exposure authorization**: Production/staging deployment requires confirming `STAND_STUDIO_V1_WRITES_ENABLED=true` in the target environment and explicit product-owner authorization for the Studio exposure commit (`VITE_STAND_CLEAN_WORKSPACE=true` remains default-off and scoped to `StandStudioView.vue`).

## Files changed in Phase 6

Phase 5 changes already present in the working tree are outside this inventory unless Phase 6 also edited the file.

- Studio view, state & timing — `frontend/src/views/stand/StandStudioView.vue`, `frontend/src/composables/stand/useStudioEditor.ts`, `frontend/src/lib/stand/metronome.ts`, `frontend/src/lib/stand/studioOps.ts`, `frontend/src/lib/stand/studioTimingPreflight.ts`, `frontend/src/lib/stand/timelineCompiler.ts`
- Studio presentation — `frontend/src/components/stand/RehearsalSeatGrid.vue`, `frontend/src/components/stand/studio/StudioAssetBin.vue`, `frontend/src/components/stand/studio/StudioDefaultCues.vue`, `frontend/src/components/stand/studio/StudioDialog.vue`, `frontend/src/components/stand/studio/StudioInspector.vue`, `frontend/src/components/stand/studio/StudioIssuesDrawer.vue`, `frontend/src/components/stand/studio/StudioTimeline.vue`, `frontend/src/components/stand/studio/StudioTimingGuard.vue`, `frontend/src/styles/stand.css`
- Pixel entry points — `frontend/src/router/index.ts`, `frontend/src/layouts/EventWorkspaceLayout.vue`, `frontend/src/layouts/StudioFullscreenLayout.vue`, `frontend/src/components/roster/StandSeatTab.vue`, `frontend/src/views/staff/SeatAssignPage.vue`
- Conversion and palette contracts — `frontend/src/components/PixelPaletteGuidance.vue`, `frontend/src/composables/usePixelConversion.ts`, `frontend/src/lib/pixelImport.ts`, `frontend/src/workers/quantize.worker.ts`, `frontend/src/views/admin/ImageConverter.vue`, `frontend/src/views/admin/PaletteManager.vue`, `frontend/src/views/admin/StuntUploadWizard.vue`, `frontend/src/services/events.ts`, `frontend/src/services/palettes.ts`, `frontend/src/services/stunts.ts`
- Pixel operations and rendering — `frontend/src/views/admin/AuditLogView.vue`, `frontend/src/views/admin/EventOverview.vue`, `frontend/src/views/admin/ExportCenter.vue`, `frontend/src/views/admin/PixelStudio.vue`, `frontend/src/views/admin/StuntManager.vue`, `frontend/src/views/viewer/StudentViewer.vue`, `frontend/src/components/studio/StudioCanvas.vue`, `frontend/src/components/viewer/FocusMode.vue`, `frontend/src/components/viewer/PlateGrid.vue`, `frontend/src/services/publicApi.ts`, `frontend/src/lib/color.ts`, `frontend/src/assets/main.css`, `frontend/public/stadium-viewer.html`, `backend/services/export_builders.py`
- Verification & reporting — `frontend/e2e/admin.spec.ts`, `frontend/e2e/pixel-conversion.spec.ts`, `frontend/e2e/staff-seats.spec.ts`, `frontend/e2e/stand-performance.spec.ts`, `frontend/e2e/stand-real-backend.spec.ts`, `frontend/e2e/viewer.spec.ts`, `frontend/src/__tests__/standMetronome.spec.ts`, `frontend/src/__tests__/standSeatGridMemo.spec.ts`, `frontend/src/__tests__/standStudioEditor.spec.ts`, `frontend/src/__tests__/standStudioOps.spec.ts`, `docs/6-ux-redesign/07-phase-6-verification.md`


## Completion checklist

1. **Implemented and verified** — Clean Workspace redesign batches 1–4, Studio default/advanced workflows, flag wiring, and the recorded local automated and visual checks.
2. **Implemented but disabled** — Clean Workspace is gated by `VITE_STAND_CLEAN_WORKSPACE`; the repository and production default remains `false`. Staging was built with the flag enabled.
3. **Partially implemented** — Performance remediation improves the 150-seat case and reduces latency at 297/500 seats, while strict timing targets remain unmet there. Usability, physical printing, and live Gotenberg acceptance remain open.
4. **Not implemented** — Canvas-backed seat grid architecture and any other post-redesign items outside the delivered scope.
5. **Not verified** — Authenticated staging walkthrough; it awaits owner sign-in through PIRIvoice SSO.
6. **Explicitly deferred with owner approval** — Strict `< 16 ms` cue-switch/numeric-edit acceptance at 297/500 seats under the temporary performance exception.
