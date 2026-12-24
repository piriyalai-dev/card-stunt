"""Trusted Thai labels for browser routes and completed API requests."""

LOGIN = "POST /api/v1/auth/sso/exchange"
PAGES = {
    "app-entry": "หน้าแรก", "launcher": "หน้าเลือกเครื่องมือ", "admin-home": "แดชบอร์ด",
    "admin-audit": "ประวัติการใช้งาน", "admin-users": "ผู้ใช้", "admin-students": "นักเรียน",
    "admin-positions": "ตำแหน่ง", "admin-positions-export": "ส่งออกรายชื่อตำแหน่ง",
    "admin-shirt-sizes": "ไซซ์เสื้อ", "viewer": "โพยของฉัน", "event-overview": "ภาพรวมงาน",
    "event-roster": "รายชื่อและที่นั่ง", "event-roster-assign": "จัดที่นั่ง",
    "event-checkin": "รายการรอบเช็กชื่อ", "event-checkin-round": "เช็กชื่อตามห้องและหลัก",
    "event-stands": "ผังแสตน", "event-palettes": "ชุดสี", "event-stunts": "ภาพแปรอักษร",
    "event-field": "ควบคุมสนาม", "event-readiness": "ความพร้อม", "event-live": "ควบคุมคิวสด",
    "event-exports": "ดาวน์โหลดและส่งออก", "event-settings": "ตั้งค่างาน",
    "event-attendance": "สถิติการเปิดเว็บ", "event-attendance-round": "สถิติรอบเปิดเว็บ",
    "event-seat-viewer": "ตรวจโพยที่นั่ง", "event-stadium": "ภาพรวมสนาม",
    "stunt-studio": "สตูดิโอแปรอักษร", "event-stunt-upload": "อัปโหลดภาพแปรอักษร",
    "sso-callback": "เชื่อมบัญชี PIRIvoice", "stunt-upload": "อัปโหลดภาพแปรอักษร",
    "staff-seats": "รายชื่อที่นั่ง", "staff-seat-assign": "จัดที่นั่ง", "admin-users-new": "เพิ่มผู้ใช้",
    "event-stunt-convert": "แปลงภาพแปรอักษร", "event-more": "เมนูเพิ่มเติมของงาน",
    "event-roster-legacy": "รายชื่อและที่นั่ง", "event-field-issues": "เรื่องที่แจ้งจากสนาม",
    "stunt-convert": "แปลงภาพแปรอักษร", "not-found": "หน้าที่ระบบหาไม่พบ",
}
ROUTES = {
    "POST /api/v1/auth/refresh": "ต่ออายุเซสชัน",
    "POST /api/v1/auth/logout": "ออกจากระบบ",
    "GET /api/v1/auth/me": "ตรวจสอบเซสชัน",
    "GET /api/v1/events": "ขอรายการงาน",
    "GET /api/v1/viewer/my-events": "ขอรายการงานของฉัน",
    "GET /api/v1/viewer/events/{slug}/my-seat": "ขอข้อมูลโพยที่นั่ง",
    "POST /api/v1/events/{event_id}/checkin/rounds": "สร้างรอบเช็กชื่อ",
    "POST /api/v1/events/{event_id}/checkin/rounds/{round_id}/results/room": "บันทึกผลเช็กชื่อตามห้อง",
    "POST /api/v1/events/{event_id}/checkin/rounds/{round_id}/results/seat": "บันทึกผลตรวจที่นั่ง",
    "POST /api/v1/events/{event_id}/checkin/rounds/{round_id}/submissions": "ส่งคำขอเกี่ยวกับยอดเช็กชื่อ",
    "POST /api/v1/events/{event_id}/checkin/rounds/{round_id}/sync-room-roster": "เติมรายชื่อทั้งห้อง",
    "POST /api/v1/events/{event_id}/exports": "ขอสร้างไฟล์ส่งออก",
}
FAMILIES = {
    "auth": "บัญชีและเซสชัน", "events": "งานแปรอักษร", "viewer": "โพยของผู้ชม",
    "checkin": "เช็กชื่อ", "stand": "แสตนเชียร์", "stands": "ผังแสตน",
    "exports": "ส่งออกไฟล์", "positions": "ตำแหน่ง", "attendance": "สถิติการเปิดเว็บ",
    "live": "คิวสด", "palettes": "ชุดสี", "stunts": "ภาพแปรอักษร", "rosters": "รายชื่อและที่นั่ง",
    "field": "งานสนาม", "users": "ผู้ใช้", "media": "ไฟล์แนบ", "internal": "งานเชื่อมระบบ",
}
