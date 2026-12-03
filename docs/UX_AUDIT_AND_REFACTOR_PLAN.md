# UX/UI Audit & Refactoring Plan — Pixel Stand (card-stunt)

> **Status:** Approved Plan (Phased Execution Reference)  
> **Scope:** `frontend/src/**` (Navigation, Layouts, Admin/Staff Views, Studio/Converter, Viewer PWA, UI Primitives, and E2E tests). **Backend API contracts remain untouched.**

---

## 1. Goal Description

Refactor Pixel Stand's frontend UX/UI to eliminate **feature-creep duplication**, fix **Global vs. Event Information Architecture (IA)** boundaries, harden **live-day safety** (preventing accidental scene jumps), and enforce **Mobile-First responsiveness (375px–430px)** and **Design System consistency** (`canvas`/`surface`/`line`/`ink-*`/`brand` tokens from `tailwind.config.js`).

---

## 2. Deep Codebase Audit Findings

### 2.1 Information Architecture: Current vs. Proposed Sitemap

```mermaid
flowchart LR
  subgraph Current["Current IA (Duplicated & Mixed Scopes)"]
    C_Home["AdminHome<br/>+ Shortcut Banner + 3 KPI Cards"]
    C_StaffSeats["/admin/staff-seats<br/>(Select Event + Import + Export PDF/CSV)"]
    C_Students["/admin/students<br/>(Select Event + Positions + Export Btn)"]
    C_Pos["/admin/positions<br/>(Global CRUD + Select Event Members)"]
    C_PosExp["/admin/positions/export<br/>(Select Event + Excel Export)"]
    C_EvExp["/admin/events/:id/exports<br/>(Import + Delete-Only Table + 4 Exports)"]
    C_Home --> C_StaffSeats
    C_Students --> C_PosExp
  end

  subgraph Proposed["Proposed IA (Strict Global vs. Event Scope)"]
    P_Home["/admin/home<br/>Clean Event List + Search + Create"]
    P_GlobalPos["/admin/positions<br/>ตำแหน่ง & ทะเบียนนักเรียน (Global Master + Read-Only Rooms)"]
    P_Sys["/admin/users & /admin/audit<br/>System Admin"]
    subgraph Ev["/admin/events/:eventId (Event Workspace)"]
      P_Ov["ภาพรวม (Overview + QR PNG)"]
      P_St["ตั้งค่าแสตน (Stand Config)"]
      P_Pal["ชุดสี (Palettes + Modal/Drawer)"]
      P_Sc["ฉาก (Scenes → Studio / Convert)"]
      P_Roster["ที่นั่ง & รายชื่อ (Modular 3-Tab Hub)<br/>1. StandSeatTab (ผังหลัก / ตารางรายชื่อ)<br/>2. RoomPositionTab (ตำแหน่ง/ฝ่ายรายห้อง)<br/>3. RosterImportTab (นำเข้าไฟล์)"]
      P_Live["คิวสดวันแข่ง (Live Deck vs Queue Edit)"]
      P_View["ดูโพยรายที่นั่ง (Search + Top Focus CTA)"]
      P_Exp["ส่งออกไฟล์ (Export Hub)<br/>PDF / A4 Sheet / CSV / ZIP / Excel ตำแหน่ง"]
      P_Set["ตั้งค่างาน (Event Settings)"]
    end
  end
```

### 2.2 RBAC & Permission Alignment (`backend/config/roles.json`)

- `admin`: `is_admin: true` (all permissions)
- `designer`: `VIEW_EVENTS`, `VIEW_STUNTS`, `VIEW_ROSTERS`, `MANAGE_STANDS`, `MANAGE_PALETTES`, `MANAGE_STUNTS`, `MANAGE_REVISIONS`, `PUBLISH_STUNTS`, `MANAGE_ROSTERS`, `CONTROL_LIVE`, `EXPORT`
- `staff`: `VIEW_EVENTS`, `VIEW_STUNTS`, `VIEW_ROSTERS`, `MANAGE_ROSTERS`, `CONTROL_LIVE`, `EXPORT`
- `student`: `[]` (redirected to `/e` Viewer)

**Guard Guarantee:** When `staff` (or any restricted roster-only role) clicks an event from `AdminHome.vue`:
- Entering `/admin/events/:eventId` requires only authentication (`VIEW_EVENTS` on API).
- `event-roster` uses `requiresPermission: 'VIEW_ROSTERS'`.
- Both `EventWorkspaceLayout.vue` Sidebar and `EventBottomNav.vue` strictly filter items by `authStore.hasPermission(item.permission)`, hiding tabs the user cannot access with zero 403 errors or dead links.

### 2.3 Additional Issues Found Across the Codebase

1. **`AppButton.vue`, `IconButton.vue`, `AppChip.vue`:** `disabled:opacity-50` turns `bg-brand` red buttons into washed-out pink/red. Must use neutral tokens (`disabled:bg-canvas disabled:text-ink-3 disabled:border-line`).
2. **Missing Shared `AppModal.vue`:** `StaffSeatManager.vue`, `StudentRoomManager.vue`, `PositionManager.vue`, and `UserManagement.vue` hand-roll fixed overlays without `<Teleport to="body">`, focus trap, or `Escape` support.
3. **`PixelStudio.vue` (1,672 lines):** Duplicate coordinates (HUD + right card), duplicate draw/pan controls, 7 stacked right-sidebar cards pushing `ภาพอ้างอิง` off-screen, faint `#FFFFFF` swatch borders, and nested `AppCard`s inside mobile `AppSheet`.
4. **`ImageConverter.vue` & `StuntUploadWizard.vue`:** Nested bordered cards inside `AppCard`, `border-dashed` placeholders, and `uppercase` on Thai labels (`ด้าน A`/`ด้าน B` — forbidden by `docs/rules/frontend.md`).
5. **`AuditLogView.vue`:** 5 filter controls wrap awkwardly on 375px; JSON diff lines lack `break-all`.
6. **`UserCreateView.vue`:** `isExisting(u)` uses `opacity-60` instead of neutral muted styling.
7. **`CueList.vue` (Shared with `StudentViewer.vue`!):** `เปิดโหมดโฟกัส` sits at the very bottom; line 91 uses `uppercase` on Thai text; line 131 uses `disabled:opacity-50`. **Any modification to `CueList.vue` must be verified on both `AdminSeatViewer.vue` and `StudentViewer.vue` + `FocusMode.vue` at 375px!**
8. **Static URL in PIRIvoice Iframe:** Pixel runs embedded in PIRIvoice `/app/sso/pixel`; `hostBridge.ts` does not emit route changes, and F5 resets to entry route.

---

## 3. Approved Decisions & Mandatory Refinements

1. **Decision 1 — Iframe URL Sync & Refresh Recovery (Option A + Safety Guards):**
   - Emit `{ type: 'PIXEL_ROUTE', path: to.fullPath }` via `hostBridge.ts`.
   - Store last valid `/admin/*` or `/stand/*` route in `sessionStorage` and restore on initial iframe boot when entering `/` or `/admin/home` without an explicit deep link.
   - **Mandatory Guards:** Clear saved route on `authStore.logout()` (`PIXEL_LOGOUT`) and 401 session expiry; if restored route hits 403/404, clear saved route and fall back safely to `/admin/home`.
2. **Decision 2 — Legacy Routes (Option A):**
   - Keep `/admin/staff-seats`, `/admin/students`, `/admin/positions/export` as safe smart redirects and update E2E tests to target the consolidated routes.
3. **Decision 3 — Global Master Data:**
   - PIRIvoice student APIs (`pirivoiceUsers.ts`) are read-only; Global Sidebar offers `ตำแหน่ง & ทะเบียนนักเรียน` (`/admin/positions`) for global position CRUD + read-only PIRIvoice classroom directory with Natural Sort.
4. **Refinement — Modular `EventRosterHub` (No Tab-Inside-Tab):**
   - Split into dedicated sub-components under `frontend/src/components/roster/`:
     - `StandSeatTab.vue` (Tab 1 `จัดที่นั่งแสตน`): includes a compact `[ผังหลัก | ตารางรายชื่อในแสตน]` view toggle for the same seated-roster dataset.
     - `RoomPositionTab.vue` (Tab 2 `ตำแหน่ง/ฝ่ายรายห้อง`): Level -> Room (Natural Sort) -> Position checkboxes & Reserve swap.
     - `RosterImportTab.vue` (Tab 3 `นำเข้าไฟล์`): CSV/XLSX upload & row error summary.
5. **Refinement — Wrapping Grid for 33-Column Mini-Map:**
   - Render the column overview as a responsive **Wrapping Grid** (`grid-cols-4 sm:grid-cols-8 lg:grid-cols-11 gap-1.5`) showing `หลัก N` + `assigned/available` (`0/9`) + status color (full/partial/empty) so all 33 columns are easily tappable on 375px mobile without horizontal scrolling.

---

## 4. Design Tokens & Component Rules

All styling strictly uses tokens from `frontend/tailwind.config.js` (`brand`, `canvas`, `surface`, `line`, `ink-1`, `ink-2`, `ink-3`, `ok-*`, `warn`, `danger`) — **zero hardcoded hex** and **zero `uppercase` on Thai text**:

1. **Disabled State:** `disabled:bg-canvas disabled:text-ink-3 disabled:border-line disabled:cursor-not-allowed disabled:opacity-100` (never `opacity-50` on `bg-brand`).
2. **Card Discipline:** Never nest bordered cards inside `AppCard`. Use `divide-y divide-line`, `bg-canvas` steps, or `border-t border-line` dividers.
3. **Natural Numeric Sorting:** `naturalCompare` / `naturalSortBy` (`Intl.Collator('th', { numeric: true, sensitivity: 'base' })`) for rooms (`ม.1/1`..`ม.1/14`), columns (`1`..`33`), and scenes.
4. **Light Color Swatches:** Always add `border border-ink-3/30` (or `ring-1 ring-inset ring-black/15`) so `#FFFFFF` never blends into white backgrounds.
5. **Mobile Tables & Toolbars (`< 768px`):** Every multi-column `<table>` has a mobile card list; wrapping grids replace long horizontal scroll pills; secondary actions collapse into `AppDropdown`.
6. **Shared `AppModal.vue`:** `<Teleport to="body">`, `z-[60]`, `Escape` close, focus trap, mobile bottom-sheet (`rounded-t-sheet sm:rounded-card`).

---

## 5. Phased Execution Plan

### Phase 1: Design System Foundations, Natural Sort & Route/Bridge Prep
- `[NEW]` `frontend/src/components/ui/AppModal.vue`
- `[MODIFY]` `frontend/src/components/ui/AppButton.vue`, `IconButton.vue`, `AppChip.vue`
- `[MODIFY]` `frontend/src/lib/format.ts` + `[NEW]` `frontend/src/__tests__/format.spec.ts`
- `[NEW]` `frontend/src/lib/routeMemory.ts` + `[NEW]` `frontend/src/__tests__/routeMemory.spec.ts`
- `[MODIFY]` `frontend/src/services/hostBridge.ts`, `frontend/src/stores/auth.ts`, `frontend/src/services/api.ts`, `frontend/src/router/index.ts`, `frontend/src/layouts/EventWorkspaceLayout.vue`
- `[MODIFY]` `frontend/src/views/admin/UserManagement.vue`, `UserCreateView.vue`, `AuditLogView.vue`

### Phase 2: Global & Event Navigation Shell + Dashboard Refactor
- `[MODIFY]` `frontend/src/constants/nav.ts`
- `[MODIFY]` `frontend/src/layouts/DashboardLayout.vue`, `EventWorkspaceLayout.vue`, `frontend/src/components/EventBottomNav.vue`
- `[MODIFY]` `frontend/src/views/admin/AdminHome.vue`

### Phase 3: Modular `EventRosterHub` + Global Master Data + `ExportCenter` Hub
- `[NEW]` `frontend/src/views/admin/EventRosterHub.vue` + `frontend/src/components/roster/{StandSeatTab,RoomPositionTab,RosterImportTab}.vue`
- `[MODIFY]` `frontend/src/views/admin/ExportCenter.vue`
- `[MODIFY]` `frontend/src/views/admin/PositionManager.vue`, `StudentRoomManager.vue`, `frontend/src/router/index.ts`

### Phase 4: Event Workspace Setup Refactors
- `[MODIFY]` `frontend/src/views/admin/EventOverview.vue`
- `[MODIFY]` `frontend/src/views/admin/StandConfigurator.vue`
- `[MODIFY]` `frontend/src/views/admin/PaletteManager.vue`
- `[MODIFY]` `frontend/src/views/admin/EventSettingsView.vue`

### Phase 5: Live-Day Safety & Studio / Converter / Seat Viewer Polish
- `[CRITICAL] [MODIFY]` `frontend/src/views/admin/LiveControl.vue`
- `[MODIFY]` `frontend/src/views/admin/AdminSeatViewer.vue`, `frontend/src/components/viewer/CueList.vue` (plus 375px verification on `StudentViewer.vue` & `FocusMode.vue`)
- `[MODIFY]` `frontend/src/views/admin/PixelStudio.vue`, `ImageConverter.vue`, `StuntUploadWizard.vue`

### Phase 6: Test Updates, Responsive Sweep & Final Verification
- `[MODIFY / NEW]` `frontend/e2e/*.spec.ts` (desktop 1280px & mobile 390×844)

---

## 6. Verification Plan

```bash
cd frontend && npm run type-check && npm run lint && npm run test:unit && npm run build
cd frontend && npm run test:e2e
```
