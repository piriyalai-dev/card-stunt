# ARCHITECTURE — โมดูล `stand` ในระบบเดิม

> ยึด ADR-001: **ระบบเดียว** (app/process/DB/auth/deploy เดียว) แยกแค่ **schema ตาราง**, **โมดูล backend** และ **หน้า UI**
> เอกสารนี้บอกว่าโค้ดใหม่ไปอยู่ไหน ใช้ของเดิมอะไรได้ และเส้นแบ่งที่ต้องบังคับ

---

## 1. ภาพรวม

```
┌────────────────────────── FastAPI app เดิม (backend/main.py) ──────────────────────────┐
│  /api/v1/<Pixel routers>            │  /api/v1/stand  ← stand_router (ใหม่)            │
│  events, stunts, palettes, ...      │  projects/layouts/songs/frames/patterns/...      │
│                                     │  viewer (student, seat-scoped)                   │
│  shared: get_db_pool · get_current_user · AuditLogger · ratelimit · media · Redis      │
└─────────────────────────────────────────────────────────────────────────────────────────┘
                    │
        Postgres เดิม ── public.* (Pixel domain)  |  stand.* (เฉพาะระบบแสตน)
        Redis เดิม   ── pixelstand:*             |  stand:live:{project}:{layout}
        ARQ worker เดิม ── generate_export       |  generate_stand_export (job ใหม่)

┌──────────────────────────── Vue app เดิม (frontend/) ────────────────────────────────┐
│  routes เดิม /admin, /e ...          │  routes ใหม่ /stand/** (StandShell/Fullscreen) │
│  layouts/ธีม light เดิม              │  หน้าใหม่ทั้งหมด + styles/stand.css (light)     │
│  stores/auth (ใช้ร่วม)               │  components/stand/** (ใหม่ ไม่ใช้ของ Pixel)     │
└─────────────────────────────────────────────────────────────────────────────────────┘
```

---

## 2. Directory layout (ไฟล์ใหม่)

### 2.1 Backend

```
backend/
  core/stand/
    __init__.py
    constants.py        # enums/labels ของ stand (single source ฝั่ง code)
    grid.py             # validate grid, canonical hash, resolve pattern/frame grid
    timing.py           # frame_ms/start_ms/total, beats%4 validation
    rbac.py             # require_project_permission + ROLE_PERMS
    slots.py            # (optional) dual-hand mirror helpers
  models/stand/
    __init__.py
    project_schemas.py  layout_schemas.py  catalog_schemas.py
    song_schemas.py     pattern_schemas.py timeline_schemas.py
    roster_schemas.py   live_schemas.py    export_schemas.py
    import_schemas.py   viewer_schemas.py
  routers/stand/
    __init__.py         # stand_router = APIRouter(prefix="/stand") + include subrouters
    projects_router.py  layouts_router.py  zones_router.py
    props_router.py     actions_router.py  songs_router.py
    frames_router.py    patterns_router.py tracks_router.py
    lyrics_router.py    roster_router.py   seats_router.py
    live_router.py      analytics_router.py gallery_router.py
    exports_router.py   imports_router.py  viewer_router.py
  services/stand/
    __init__.py
    projects_service.py layouts_service.py zones_service.py
    props_service.py    actions_service.py songs_service.py
    frames_service.py   patterns_service.py timeline_service.py
    lyrics_service.py   roster_service.py  seats_service.py
    live_service.py     analytics_service.py gallery_service.py
    exports_service.py  imports_service.py viewer_service.py
  migrations/
    023_stand_core.py    # CREATE SCHEMA stand + projects/members/layouts/zones
    024_stand_songs.py   # props/actions/songs/patterns/frames/tracks/clips/lyrics
    025_stand_ops.py     # import_batches/import_rows/export_jobs + indexes
    026_stand_roster.py  # roster_members/swap_batches/seat_assignments/live_state
    # ⚠️ 022 ถูกใช้โดย Pixel (022_remove_houses); ops ต้องมาก่อน roster เพราะ FK
  workers/
    stand_export.py      # job generate_stand_export (ลงทะเบียนใน worker เดิม)
  config/
    stand_roles.json     # permission catalogue ของ stand (ADR-009)
  tests/
    test_stand_projects.py  test_stand_layouts.py  test_stand_catalog.py
    test_stand_songs.py     test_stand_patterns.py test_stand_frames.py
    test_stand_roster.py    test_stand_swaps.py    test_stand_live.py
    test_stand_viewer.py    test_stand_security.py test_stand_import.py
    test_stand_export.py    test_stand_boundary.py
```

**การลงทะเบียน:** `backend/main.py` เพิ่ม `from routers.stand import stand_router` และ
`app.include_router(stand_router, prefix="/api/v1")` — ไม่แตะ router เดิม

### 2.2 Frontend

```
frontend/src/
  router/
    stand.ts            # route tree /stand/** (exported array) — merge ใน router/index.ts
  views/
    AppEntry.vue        # ทางเข้า `/` — จำ choice หรือครั้งแรก → launcher
    launcher/AppLauncher.vue # app picker Pixel/Stand (ใช้ได้ตลอดจากเมนู)
  lib/
    appChoice.ts        # ความจำ Pixel/Stand ต่อผู้ใช้ (localStorage)
  layouts/stand/
    StandShell.vue      # shell ของ 5 แท็บ (sidebar/bottom nav, ธีมขาวเหมือน Pixel)
    StandFullscreen.vue # Studio/Conductor/Cinema เต็มจอ
  views/stand/
    ProjectHome.vue     # รายการงานของฉัน
    StandView.vue       # แท็บ 1: ผัง + โรงหนัง + ฟิล์มเฟรม
    SongbookView.vue    # แท็บ 2: ใบเพลง
    GalleryView.vue     # แท็บ 3: แกลเลอรี + cinema
    AnalyticsView.vue   # แท็บ 4: วิเคราะห์/ของ/สั่งซื้อ
    BadgesView.vue      # แท็บ 5: ป้าย/roster/สลับที่นั่ง
    SettingsView.vue    # ตั้งค่าโปรเจกต์ (layout/zone/prop/action/member/import)
    StudioView.vue      # Stage Studio (fullscreen)
    ConductorView.vue   # โหมดคุมสด (fullscreen)
    CinemaView.vue      # โรงหนัง (fullscreen; ใช้ CinemaPlayer)
    viewer/
      StudentStandView.vue # /stand/e/:slug — 3 แท็บ
      ShowcaseView.vue     # /stand/showcase/:slug
  components/stand/
    StageButton.vue StagePanel.vue StageTabs.vue StageDialog.vue
    SeatGrid.vue SeatCell.vue ZoneOverlay.vue LabelRail.vue
    Filmstrip.vue FilmCard.vue BeatGrid.vue Waveform.vue
    CinemaPlayer.vue SubtitleBar.vue PatternCard.vue PatternPicker.vue
    ActionClipRow.vue ClipEditor.vue PropSwatch.vue BadgePreview.vue
    ColorKey.vue Timecode.vue BpmControl.vue MetronomeControl.vue
  services/stand/
    api.ts              # axios instance แยก (baseURL /api/v1/stand) ใช้ token เดิม
    projects.ts layouts.ts zones.ts props.ts actions.ts
    songs.ts frames.ts patterns.ts timeline.ts lyrics.ts
    roster.ts seats.ts live.ts analytics.ts gallery.ts
    exports.ts imports.ts viewer.ts
  styles/
    stand.css           # design tokens ภายใต้ .stand-root + utilities ของ stand
  public fonts: frontend/public/fonts/stand/{prompt-*.woff2,jetbrains-mono-*.woff2}
```

**การ merge route:** `router/index.ts` เพิ่ม `...standRoutes` ใต้ route เดิม และปรับ guard:
- route `stand-*` ใช้ `requiresAuth: true`
- student ถูกอนุญาตให้เข้า `stand-viewer`/`stand-showcase` (ไม่เด้งไป `/e` ของ Pixel)
- student ที่เปิด `/stand` (workspace) → redirect ไป `/stand/e`

**App launcher:** non-student ที่ยังไม่เคยเลือกฝั่ง → `/launcher` (ครั้งแรกครั้งเดียว)
· เก็บ choice ต่อ user id ใน localStorage (`pixelstand:app-choice:v1:{userId}`)
· `/` → `AppEntry` ตัดสินใจตาม choice · `/admin` ยังหมายถึง Pixel ชัดเจน
· สลับฝั่งได้ตลอดจากเมนูของ `DashboardLayout`, `EventWorkspaceLayout` และ `StandShell`

---

## 3. Runtime & auth

| เรื่อง | กติกา |
|---|---|
| Process | process เดียว, lifespan เดียว; stand router ใช้ `get_db_pool` เดิม |
| Pool/queries | raw asyncpg; service signature `(pool, ...)`; `async with pool.acquire()` + `conn.transaction()` |
| Auth | `get_current_user` เดิม (JWT/refresh cookie เดิม) — ห้ามมี login/session ใหม่ |
| RBAC | `core/stand/rbac.py`; membership จาก `stand.members`; system admin bypass |
| Redis | prefix `stand:live:{project_id}:{layout_id}`; ไม่ใช้ channel ของ Pixel |
| Worker | ARQ worker เดิม โหลด `workers/stand_export.py` (job `generate_stand_export`) |
| Media | audio/export ใช้ signed URL ของ `core/media.py`; โฟลเดอร์ `stand/` ใต้ media/export dir เดิม |
| OpenAPI | dev เท่านั้น; prod ปิดตามเดิม |

---

## 4. Database & migrations

- `023_stand_core.py` ขึ้นต้นด้วย `CREATE SCHEMA IF NOT EXISTS stand;`
- ตารางทั้งหมด qualified `stand.*` (ดู `DATA-MODEL.md`)
- `init_db.py` เพิ่มรายชื่อตาราง stand ใน `_TABLES` ของ test harness (หรือมี helper `list_stand_tables()`)
- FK ภายใน `stand`; `public.users` เฉพาะ identity
- Backfill/seed ทำผ่าน import endpoint ไม่ใช่ migration (ยกเว้น `config/stand_roles.json`)

**ห้าม:** แก้ migration 014–021 หรือตาราง cheering เดิมในรอบสร้างโมดูลใหม่ (เว้นแต่มี ADR แยก)

---

## 5. Live / SSE

```
Conductor (PUT /stand/projects/{id}/layouts/{layout}/live)
   → stand.live_state (upsert)
   → stand.live_service.publish(project, layout, payload)
   → Redis publish  stand:live:{project}:{layout}
   → SSE endpoint (staff/viewer) subscribe → ส่ง event `live`
```

- snapshot แรกส่งทันทีตอน connect; heartbeat 20s; client reconnect แบบ exponential (1s→10s) + jitter
- SSE endpoint ตรวจสิทธิ์ทุกครั้งที่ connect; ถ้า lifecycle ปิดนักเรียน → 403 ตอน connect
- fallback: ถ้า SSE หลุดเกิน 30s viewer polling `GET .../live` ทุก 5s

---

## 6. Frontend integration

- **ธีม**: `.stand-root` ห่อทุกหน้า stand; CSS variables ใน `styles/stand.css`
  ใช้ **ค่า token ชุดเดียวกับ Pixel** (canvas/surface/line/ink-*/brand) ตาม ADR-013
  · ยังห้ามตั้ง global `body` แต่ใช้สี/ฟอนต์ระบบเดียวกับ Pixel ได้
- **ฟอนต์**: self-host Prompt/JetBrains Mono (ADR-012); `@font-face` ใต้ stand.css
- **UI primitives**: สร้างใหม่ใน `components/stand/**` — ห้าม import `components/ui/**`, `layouts/DashboardLayout.vue`, `EventWorkspaceLayout.vue`, `views/admin/**`
- **State**: ใช้ `stores/auth` เดิม; state อื่นของ stand อยู่ใน component/composable ของ stand (ไม่ต้องเพิ่ม Pinia store ใน v1)
- **Cache viewer**: `localStorage` key `stand:cache:v1:{slug}` + `stand:last-slug`; SW เดิมห้าม cache `/api/v1/stand`
- **PWA**: ใช้ manifest เดิมได้; `start_url` ของ stand viewer = `/stand/e`

---

## 7. Boundary rules (บังคับ)

### 7.1 Backend
- ห้าม `from services.<pixel>`, `from routers.<pixel>`, `from core.grid` (Pixel 5×5) ในโมดูล stand
- ใช้ได้: `core.dependencies`, `core.logger`, `core.media`, `core.ratelimit`, `core.exceptions`, `core.config`, `core.db`/pool
- ห้าม SQL อ้างตาราง Pixel โดเมน; อนุญาตเฉพาะ `public.users` (identity)
- test `test_stand_boundary.py`: grep imports + query strings; ยืนยัน `stand` router ไม่ประกาศ path ของ Pixel

### 7.2 Frontend
- ห้าม import `@/views/admin/**`, `@/components/ui/**`, `@/layouts/DashboardLayout.vue`, `@/layouts/EventWorkspaceLayout.vue`
- ห้ามใช้ Tailwind token ของ Pixel (`bg-brand`, `text-ink-*`, `bg-canvas`, ...) ในหน้า stand
- ทุก style ของ stand อยู่ใต้ `.stand-root`
- ESLint `no-restricted-imports` เพิ่ม pattern ข้างต้น (ไฟล์ `.eslintrc`/config ของ repo)

### 7.3 API
- path ทั้งหมดอยู่ใต้ `/api/v1/stand`; ไม่เพิ่ม path ของ stand ใน router เดิม
- error code ใช้ `ERR-STAND-*` เท่านั้น (ไม่ใช้ code ของ Pixel)

### 7.4 Data
- query/schema stand ใช้ `stand.` prefix เสมอ
- ห้าม FK/trigger ข้าม schema ไปตารางโดเมน Pixel
- audit ใช้ `AuditLogger` เดิม (system) โดย `entity_type` ขึ้นต้น `stand.`

---

## 8. Local dev & testing

> ⚠️ Docker บนเครื่องนี้ build/run ไม่มี DNS (memory `docker-env-gotcha`) ⇒ verify บน host เป็นหลัก

```bash
# backend
cd backend
python3 -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt
docker compose -f ../docker-compose.test.yml up -d test_db   # ใช้ compose mapping ได้
DATABASE_URL=postgresql://...@127.0.0.1:5436/... pytest tests/test_stand_*.py
pytest tests/test_stand_boundary.py          # boundary
# frontend
cd frontend && npm install
npm run type-check && npm run lint && npm run test:unit
npm run test:e2e          # Playwright mock API (ไม่ต้อง backend)
```

Test harness:
- `conftest.py` สร้าง DB สุ่มต่อ session + รัน migrations (รวม 023–026)
- assert ตาราง stand ครบ (`list_stand_tables()`)
- mint session ผ่าน `POST /auth/test-session` เดิม
- fixture: project/layout 15×10, props, actions, songs, patterns, roster

---

## 9. Observability & audit

- ทุก mutation เขียน audit (`stand.project.create`, `stand.song.update`, `stand.lifecycle.change`, `stand.swap.commit`, `stand.export.create`, `stand.import.commit`)
- viewer: log การเปิด cues/live (สำหรับ readiness + audit ตาม lifecycle) — ไม่เก็บ payload เต็ม
- `GET /health` เดิมใช้ได้; ไม่เพิ่ม health endpoint ใหม่
- error log ใช้ `core/logger.py`; trace_id เดิม

---

## 10. Deploy (ไม่เปลี่ยน stack)

- ไม่เพิ่ม service/compose; ใช้ image backend/frontend/worker เดิม
- migration 023–026 รันตอน backend start (runner เดิม)
- ไฟล์ export/audio อยู่ใต้ volume เดิม (`{ENV_NAME}_export_data`, `{ENV_NAME}_media_data`) ในโฟลเดอร์ย่อย `stand/`
- frontend build เดียว (Vite) — route stand ถูก code-split แบบ lazy
- rollback: image tag เดิม; ถ้า migration ใหม่มีปัญหา → forward-fix (ห้าม rollback schema แบบ manual)

---

## 11. Show-day operations

| สถานการณ์ | การจัดการ |
|---|---|
| โค้ดหลุด/ต้องปิดนักเรียน | เปลี่ยน lifecycle → `lockdown` (ผลทันทีทุก endpoint) |
| คนคุมเปลี่ยนเพลง/เฟรม | Conductor `PUT live` → SSE ทุกเครื่อง |
| เน็ตหลุดที่สนาม | viewer ใช้ cache + แบนเนอร์ stale; SSE fallback polling |
| แก้ฉุกเฉินหน้าแข่ง | head เปิด patch (lifecycle `lockdown` ไม่บล็อก designer) — audit ทุกครั้ง |
| หลังจบงาน | lifecycle → `showcase` (เปิด gallery/cinema/badge) |

---

## 12. Definition of "แยกขาด" ในระบบนี้

| ชั้น | แชร์ | ไม่แชร์ |
|---|---|---|
| Process/deploy | ✅ | — |
| Auth/session | ✅ | — |
| ตารางข้อมูล | เฉพาะ `public.users` (identity) | `stand.*` ทั้งหมด |
| Backend code | core infra เท่านั้น | service/router/model ของ Pixel |
| API | `/api/v1` เดียวกัน | resource namespace `/stand` |
| Frontend build | ✅ | views/layouts/components/theme ของ stand |
| Redis/worker | instance เดียว | channel/job/table ของ stand |
| Audit | ✅ (system) | entity_type `stand.*` |
