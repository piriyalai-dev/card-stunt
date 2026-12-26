# Pixel Stand (`piripixel`) — ระบบแปรอักษรและแสตนเชียร์กีฬาสี

**Pixel Stand** (repository: `piripixel`) คือแพลตฟอร์มออกแบบ ควบคุม และบริหารจัดการการแปรอักษรและแสตนเชียร์กีฬาสีของโรงเรียนพิริยาลัยจังหวัดแพร่ ออกแบบให้ทำงานเชื่อมต่อกับระบบกลาง **PIRIvoice** อย่างเป็นระบบเดียวกันตั้งแต่ขั้นตอนเตรียมงาน ออกแบบภาพ พิมพ์เอกสาร ซ้อมหน้างาน ไปจนถึงการคุมคิวแสดงจริงบนอัฒจันทร์

ดูเวอร์ชันปัจจุบันได้ที่ [`VERSION`](VERSION) และบันทึกการพัฒนาทุกเวอร์ชันใน [`CHANGELOG.md`](CHANGELOG.md)

---

## จุดเด่นและระบบนิเวศ

Pixel Stand ถูกออกแบบมาเพื่อแก้ปัญหาหน้างานจริงของการแปรอักษร 500–1,500 ที่นั่ง โดยเชื่อมข้อมูลนักเรียนและสิทธิ์การใช้งานร่วมกับ **PIRIvoice** (`pirivoice`) แบบ Seamless SSO และ Internal Roster API ทำให้ครู สตาฟ และนักเรียนใช้งานต่อเนื่องได้ทันทีโดยไม่ต้องแยกบัญชี

ระบบแบ่งการทำงานออกเป็น 2 โหมดหลักในแพลตฟอร์มเดียว:

### 1. Pixel Stand (ระบบแปรอักษรพิกเซล)
- **Image-to-Pixel & Pixel Studio:** แปลงภาพถ่ายจริงเป็นกริดสีพิกเซลด้วย CIELAB ΔE2000 พร้อม dither และ despeckle (ประมวลผลผ่าน Web Worker เพื่อความลื่นไหล) จากนั้นวาด ปรับแก้ จัดเลเยอร์ ดูประวัติ revision และจัดการด้าน A/B บนแคนวาสความละเอียดสูง
- **3D Stadium Preview:** แสดงพรีวิวภาพแปรอักษรบนแบบจำลองอัฒจันทร์ 3 มิติ ก่อนนำไปใช้ซ้อมหรือแสดงจริง
- **บริหารที่นั่ง ฝ่าย และขนาดเสื้อ:** จัดที่นั่งรายคนและรายหลัก สลับตัวจริง–ตัวสำรอง กำหนดฝ่าย/ตำแหน่งรายห้อง บันทึกไซส์เสื้อ และส่งออกเอกสารพร้อมพิมพ์ครบชุด (ใบโค้ดรายคน/แผ่นรวมภาพ A4 PDF ผ่าน Gotenberg, ป้ายชื่อ Pixel Crew สีเต็ม, โพยเช็กชื่อรายหลัก และ Excel สรุปไซส์เสื้อ/ตำแหน่ง)
- **เช็กชื่อหน้างาน & Field Control:** รองรับทั้งรอบเช็กชื่อปกติตามห้อง/หลัก และโหมดสำรองล้วน (Reserve-Only Mode) พร้อมระบบส่งตัวสำรองขึ้นนั่งชั่วคราว และรับแจ้งเคสปัญหาหน้างาน
- **Live Queue & Student Viewer:** ควบคุมคิวฉากสดแบบ Guarded Publish ล็อกหน้าจอนักเรียนให้ตรงกับคิวปัจจุบัน ตรวจสถานะการเชื่อมต่อและความพร้อมของแต่ละที่นั่งแบบ real-time และส่งบันทึกกิจกรรมภาษาไทยเข้า Live Logs ของ PIRIvoice

### 2. Cheer Stand & Stand Studio (ระบบแสตนเชียร์)
- จัดการโปรเจกต์แสตนเชียร์ แบ่งโซน เพลง ท่าทาง และอุปกรณ์
- มี **Stand Studio** พร้อมไทม์ไลน์ตามจังหวะ (Metronome) โหมดซ้อมสด และหน้าตรวจทานสำหรับนักเรียน

---

## สถาปัตยกรรมและเทคโนโลยี

| ส่วน | เทคโนโลยีหลัก | บทบาท |
|---|---|---|
| **Frontend** | Vue 3 · TypeScript · Vite · Tailwind CSS | Admin Workspace, Pixel/Stand Studio และ Student Viewer PWA ใน SPA เดียว |
| **Backend** | FastAPI (Python) · raw `asyncpg` | REST API (`/api/v1`), RBAC, Live Hub (SSE) และ SSO integration กับ PIRIvoice |
| **Worker & Render** | ARQ (Redis) · Gotenberg (Chromium) | สร้างไฟล์ส่งออก PDF/CSV/ZIP และเอกสารพิมพ์ความละเอียดสูงแบบ asynchronous |
| **Data & Realtime** | PostgreSQL · Redis · `LISTEN/NOTIFY` | เก็บข้อมูลหลัก, cache, คิวงาน และ broadcast สถานะคิวสด/ความพร้อม |
| **Deployment** | Docker Swarm · Traefik | จัดการ container services (`backend`, `worker`, `frontend`) และสำรองข้อมูลอัตโนมัติ |

---

## โครงสร้างโปรเจกต์

```text
piripixel/
├── backend/       FastAPI + raw asyncpg (routers → services → models) และ ARQ workers
├── frontend/      Vue 3 + TypeScript SPA (admin workspace, studios และ student viewer)
├── ops/           สคริปต์สำรองข้อมูล กู้คืน และเครื่องมือดูแลระบบ
├── docs/          คู่มือการใช้งานแต่ละบทบาทและเอกสารวิศวกรรม
└── scripts/       เครื่องมือตรวจสอบ manifest เวอร์ชันและ deploy guards
```

---

## เอกสารที่เกี่ยวข้อง

- **สำหรับผู้ใช้และสตาฟหน้างาน**
  - [`docs/1-user-guide`](docs/1-user-guide/README.md) — คู่มือฝั่งนักเรียน (เลือกที่นั่ง โฟกัสคิวแสดง และการดูแบบออฟไลน์)
  - [`docs/2-staff-operations`](docs/2-staff-operations/README.md) — คู่มือสตาฟ (จัดการรายชื่อ เช็กชื่อ ส่งออกไฟล์ และคุมคิวสด)
  - [`docs/3-admin-guide`](docs/3-admin-guide/README.md) — คู่มือผู้ดูแลระบบ (ตั้งค่างาน แสตน ชุดสี ฉาก และการเผยแพร่)
- **สำหรับนักพัฒนาและผู้ดูแลระบบ**
  - [`docs/4-developer-playbook/README.md`](docs/4-developer-playbook/README.md) — ภาพรวมสถาปัตยกรรมและโมดูลหลัก
  - [`docs/4-developer-playbook/setup-and-development.md`](docs/4-developer-playbook/setup-and-development.md) — วิธีติดตั้ง รันพัฒนา ทดสอบ และ deploy ลง Docker Swarm
  - [`docs/4-developer-playbook/versioning-and-releases.md`](docs/4-developer-playbook/versioning-and-releases.md) — มาตรฐานเลขเวอร์ชันและการปล่อยรุ่น
  - [`docs/5-cheer-stand/README.md`](docs/5-cheer-stand/README.md) — สเปกและเอกสารระบบแสตนเชียร์ (Cheer Stand & Stand Studio)
