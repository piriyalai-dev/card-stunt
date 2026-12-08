# Phase 6+ UX/UI Redesign Completion & Staging Acceptance Tracker

**Branch:** `feat/pirivoice-clean-workspace`  
**Authorization:** Owner approved execution of Batches 1–5 + staging-only deploy (`https://pixel-test.pirivoice.com/`) with Project #1 (`แสตน 69`) strictly read-only.

## Batch Progress

- [ ] **Batch 1** — Stand tokens, Project cards, Primary buttons, Actionable dashboard (`ภาพรวมงาน`), and Rehearsal separation (`ตรวจสอบและซ้อม`)
- [ ] **Batch 2** — Unified song creation (`+ เพิ่มเพลง`), Equipment Hub 3-tab layout (`จัดการอุปกรณ์`), CSV dry-run preview & plain-Thai terminology cleanup
- [ ] **Batch 3** — Complete Default & Advanced Stand Studio (`StandStudioView`, `StudioDefaultCues`, `StudioInspector`, `StudioAssetBin`, `StudioWaveModal`)
- [ ] **Batch 4** — Pixel Stand design consistency (`EventWorkspaceLayout` grouped nav, `EventSettingsView`, `EventOverview` modal, `StandConfigurator` heading, `AppCard`)
- [ ] **Batch 5** — Safe `VITE_STAND_CLEAN_WORKSPACE` staging wiring, staging isolation check, isolated `"QA UX Redesign Preview"` 9×33 project, staging deploy, 3-viewport (`1280×900`, `1280×760`, `1366×650`) visual acceptance, and updated `07-phase-6-verification.md`

## Target Files & Notes

- **Batch 1**: `frontend/src/components/stand/LayoutBar.vue`, `frontend/src/views/stand/SettingsView.vue`, `frontend/src/components/stand/StandProjectCard.vue`, `frontend/src/views/stand/ProjectHome.vue`, `frontend/src/views/stand/StandView.vue`, `frontend/src/layouts/stand/StandShell.vue`, `frontend/src/__tests__/standViewModes.spec.ts`
- **Batch 2**: `frontend/src/views/stand/SongbookView.vue`, `frontend/src/views/stand/AnalyticsView.vue`, `frontend/src/views/stand/BadgesView.vue`, `frontend/src/views/stand/LiveConductorView.vue`, `frontend/src/__tests__/songbookMeta.spec.ts`, `frontend/src/__tests__/standManagementViews.spec.ts`
- **Batch 3**: `frontend/src/views/stand/StandStudioView.vue`, `frontend/src/components/stand/studio/StudioDefaultCues.vue`, `frontend/src/components/stand/studio/StudioInspector.vue`, `frontend/src/components/stand/studio/StudioAssetBin.vue`, `frontend/src/components/stand/studio/StudioWaveModal.vue`, `frontend/src/__tests__/standStudioView.spec.ts`, `frontend/src/__tests__/standStudioPanels.spec.ts`
- **Batch 4**: `frontend/src/layouts/EventWorkspaceLayout.vue`, `frontend/src/views/admin/EventSettingsView.vue`, `frontend/src/views/admin/EventOverview.vue`, `frontend/src/views/admin/StandConfigurator.vue`, `frontend/src/components/ui/AppCard.vue`
- **Batch 5**: `frontend/Dockerfile`, `pull_all.sh`, `.env.example`, `/home/prscportal/pixel/test/.env` (staging only), `docs/6-ux-redesign/07-phase-6-verification.md`

## Rules Reminder
- Performance: Preserve existing benchmark measurements & strict failures honestly in `07-phase-6-verification.md` (temporary exception at 297 & 500 seats). Keep DOM `RehearsalSeatGrid.vue`.
- Staging Isolation: Create `"QA UX Redesign Preview"` (9×33 = 297 seats) for staging verification; keep Project #1 (`แสตน 69`) strictly read-only.
- Production (`https://pixel.pirivoice.com/`) must NOT be touched (`VITE_STAND_CLEAN_WORKSPACE=false`, `STAND_STUDIO_V1_WRITES_ENABLED=false`).
