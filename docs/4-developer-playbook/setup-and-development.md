# คู่มือติดตั้ง พัฒนา และทดสอบ — Pixel Stand (`piripixel`)

เอกสารนี้รวบรวมขั้นตอนการตั้งค่า environment, การรันพัฒนาบนเครื่อง, การรันชุดทดสอบ และการนำระบบขึ้น Docker Swarm สำหรับนักพัฒนาและผู้ดูแลระบบ

> ดูภาพรวมสถาปัตยกรรมและรายละเอียดโมดูลเพิ่มเติมใน [Developer Playbook](README.md) · แผนงานความปลอดภัย production ใน [Production Hardening](production-hardening.md) · ขั้นตอนตัดรุ่นใน [Versioning and Releases](versioning-and-releases.md)

---

## 1. โครงสร้าง Stack & Naming

ระบบใช้ single environment บน Docker Swarm (`ENV_NAME=pixelstand` หรือตาม `.env` ที่กำหนด):

| รายการ | ค่าเริ่มต้น |
|---|---|
| Stacks | `pixelstand_infra` / `pixelstand_app` |
| Images | `pixelstand-backend` / `pixelstand-frontend` |
| Internal network | `pixelstand-internal` |
| Proxy network | `traefik-public` (แชร์ `global_proxy`) |
| DB / User / Redis DB | `pixelstand_db` / `pixelstand` / `1` |
| ARQ queue / PG NOTIFY | `pixelstand:queue:export` / `pixelstand_live` |
| Test Postgres port | `5436` |

---

## 2. การติดตั้งและ Deploy (Docker Swarm)

```bash
cp .env.example .env          # ตั้งค่า POSTGRES_PASSWORD / API_KEY / SECRET_KEY / JWT_SECRET / SSO
./setup.sh                    # เปิด Swarm + สร้าง network + deploy infra (DB/Redis/Gotenberg) + build + deploy app
./pull_all.sh                 # อัปเดตโค้ดล่าสุด (reset + build + zero-downtime deploy)
./rollback.sh <tag>           # ถอย image โดยไม่แตะ git
```

- Traefik (`global_proxy`) ที่แชร์บนเครื่อง route ทราฟฟิกเข้า `pixelstand_app` ตาม labels ใน `docker-compose.app.yml`
- `pixelstand_app` ประกอบด้วย 3 services: `backend`, `worker` (ARQ export), `frontend`
- Volumes ที่ต้องคงอยู่และสำรองข้อมูล (`ops/backup/`): `pixelstand_media_data`, `pixelstand_export_data`

---

## 3. การรันเพื่อพัฒนา (Local Dev)

```bash
# Backend (:8000)
cd backend
pip install -r requirements.txt
uvicorn main:app --reload

# Frontend (:5173)
cd frontend
npm install
npm run dev
```

---

## 4. การรันชุดทดสอบ (Testing)

### Backend (`pytest` + Postgres/Redis จริง)

```bash
docker compose -f docker-compose.test.yml up -d test_db test_redis
docker compose -f docker-compose.test.yml run --rm test_runner
```

### Frontend (Type-check, Lint, Unit Tests, Build)

```bash
cd frontend
npm install
npm run type-check && npm run lint && npm run test:unit && npm run build
```

### Frontend E2E (Playwright — mock API ไม่ต้องมี backend)

```bash
cd frontend
npx playwright install chromium
npm run test:e2e
```

---

## 5. แผนที่ Routes & API หลัก

### Frontend Routes

| Route | หน้าจอ |
|---|---|
| `/admin/home` | แดชบอร์ด — สร้าง/เลือกงาน และสลับโหมด Pixel / Cheer Stand |
| `/admin/events/:id` | ภาพรวมงาน + แท็บแสตน / ชุดสี / ฉาก / เช็กชื่อ / คิวสด / ส่งออกไฟล์ |
| `/admin/stunts/:id/convert` | Image-to-Pixel (ครอป · ปรับภาพ · quantize CIELAB · dither) |
| `/admin/stunts/:id/studio` | Pixel Studio (แคนวาสหลายเลเยอร์, tools, undo/redo, draft, revisions, A/B) |
| `/e/:slug` | Student Viewer PWA — เลือกที่นั่ง · โพยทุกฉาก · โฟกัสกลางแสตน (รองรับออฟไลน์) |

### Backend API Endpoints (prefix `/api/v1`)

- **Auth & Users:** `/auth/*`, `/users`
- **Events / Stands / Palettes / Stunts:** `/events` (+ nested `/stands`, `/palettes`, `/stunts`, `/rosters`, `/exports`), `/stands/{id}/resize|blocked-seats`, `/stunts/{id}/grid|revisions|reference-image|media-urls|stats`, `/palettes/{id}/colors`
- **Live & Field Control / Check-in:** `/events/{id}/live|live/advance`, `/events/{id}/field-*`, `/events/{id}/checkin-*`
- **Exports & Media:** `GET|POST /events/{id}/exports`, `GET /exports/{id}`, `GET /exports/{id}/download`, `POST /exports/{id}/retry`, `GET /media/<path>?exp=&sig=`
- **Public (No Auth):** `/public/events/{slug}/{meta|seat|version|live}`
- **System / Ops:** `/audit-logs`, `/ops/*`, `/version`
