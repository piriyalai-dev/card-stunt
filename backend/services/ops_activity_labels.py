"""คำแปลภาษาไทยของ route และ audit action สำหรับ live activity log (Pixel Stand)"""
import re
from typing import Any

from core.activity import sanitize_activity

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

ROUTES: dict[str, str] = {
    "DELETE /api/v1/events/{event_id}": "ลบงาน #{event_id}",
    "DELETE /api/v1/events/{event_id}/attendance/rounds/{round_id}": "ลบรอบสถิติการเปิดเว็บ #{round_id} ของงาน #{event_id}",
    "DELETE /api/v1/events/{event_id}/checkin/rounds/{round_id}": "ลบรอบเช็กชื่อ #{round_id} ของงาน #{event_id}",
    "DELETE /api/v1/events/{event_id}/checkin/rounds/{round_id}/scopes": "ลบขอบเขตสิทธิ์ของรอบเช็กชื่อ #{round_id}",
    "DELETE /api/v1/events/{event_id}/field/grants/{grant_id}": "ยกเลิกสิทธิ์งานสนาม #{grant_id} ของงาน #{event_id}",
    "DELETE /api/v1/events/{event_id}/positions/{position_id}/members/{pirivoice_user_id}": "นำผู้ใช้ {pirivoice_user_id} ออกจากตำแหน่ง #{position_id} ในงาน #{event_id}",
    "DELETE /api/v1/events/{event_id}/queue/{stunt_id}": "นำรายการ #{stunt_id} ออกจากคิวสดของงาน #{event_id}",
    "DELETE /api/v1/events/{event_id}/stands/{stand_id}/seats/{row_index}/{col_index}": "ลบที่นั่งแถว {row_index} คอลัมน์ {col_index} ของสแตน #{stand_id}",
    "DELETE /api/v1/palettes/{palette_id}": "ลบชุดสี #{palette_id}",
    "DELETE /api/v1/palettes/{palette_id}/colors/{color_id}": "ลบสี #{color_id} จากชุดสี #{palette_id}",
    "DELETE /api/v1/positions/{position_id}": "ลบตำแหน่ง #{position_id}",
    "DELETE /api/v1/rosters/{roster_id}": "ลบรายชื่อ #{roster_id}",
    "DELETE /api/v1/shirt-size-sets/{set_id}": "ลบชุดไซซ์เสื้อ #{set_id}",
    "DELETE /api/v1/shirt-sizes/{size_id}": "ลบไซซ์เสื้อ #{size_id}",
    "DELETE /api/v1/stand/actions/{action_id}": "ลบแอ็กชันเวที #{action_id}",
    "DELETE /api/v1/stand/layouts/{layout_id}": "ลบเลย์เอาต์เวที #{layout_id}",
    "DELETE /api/v1/stand/layouts/{layout}/assignment": "ยกเลิกการผูกเลย์เอาต์ {layout} กับงาน",
    "DELETE /api/v1/stand/layouts/{layout}/songs/{song:int}": "ลบเพลง {song} จากเลย์เอาต์ {layout}",
    "DELETE /api/v1/stand/projects/{project_id}": "ลบโปรเจกต์เวที #{project_id}",
    "DELETE /api/v1/stand/projects/{project_id}/members/{target_user_id}": "นำผู้ใช้ {target_user_id} ออกจากโปรเจกต์ #{project_id}",
    "DELETE /api/v1/stand/props/{prop_id}": "ลบพร็อพ #{prop_id}",
    "DELETE /api/v1/stand/zones/{zone_id}": "ลบโซน #{zone_id}",
    "DELETE /api/v1/stunts/{stunt_id}": "ลบภาพแปรอักษร #{stunt_id}",
    "DELETE /api/v1/users/{user_id}": "ลบผู้ใช้ #{user_id}",
    "GET /api/v1/audit-logs": "ดูประวัติการใช้งาน",
    "GET /api/v1/audit-logs/options": "ดูตัวเลือกตัวกรองประวัติการใช้งาน",
    "GET /api/v1/auth/me": "ตรวจสอบเซสชัน",
    "GET /api/v1/events": "ดูรายการงาน",
    "GET /api/v1/events/{event_id}": "เปิดดูรายละเอียดงาน #{event_id}",
    "GET /api/v1/events/{event_id}/attendance/rounds": "ดูรายการรอบสถิติการเปิดเว็บของงาน #{event_id}",
    "GET /api/v1/events/{event_id}/attendance/rounds/{round_id}": "ดูรอบสถิติการเปิดเว็บ #{round_id} ของงาน #{event_id}",
    "GET /api/v1/events/{event_id}/attendance/rounds/{round_id}/export": "ดาวน์โหลดสถิติการเปิดเว็บรอบ #{round_id}",
    "GET /api/v1/events/{event_id}/attendance/rounds/{round_id}/members/{roster_id}/network": "ดูข้อมูลเครือข่ายสมาชิกรายชื่อ #{roster_id} ในรอบ #{round_id}",
    "GET /api/v1/events/{event_id}/checkin/rounds": "ดูรายการรอบเช็กชื่อของงาน #{event_id}",
    "GET /api/v1/events/{event_id}/checkin/rounds/{round_id}": "ดูรายละเอียดรอบเช็กชื่อ #{round_id}",
    "GET /api/v1/events/{event_id}/checkin/rounds/{round_id}/scopes": "ดูขอบเขตสิทธิ์รอบเช็กชื่อ #{round_id}",
    "GET /api/v1/events/{event_id}/checkin/rounds/{round_id}/summary": "ดูสรุปรอบเช็กชื่อ #{round_id}",
    "GET /api/v1/events/{event_id}/exports": "ดูรายการไฟล์ส่งออกของงาน #{event_id}",
    "GET /api/v1/events/{event_id}/field/grants": "ดูรายการสิทธิ์งานสนามของงาน #{event_id}",
    "GET /api/v1/events/{event_id}/field/issues": "ดูเรื่องที่แจ้งจากสนามของงาน #{event_id}",
    "GET /api/v1/events/{event_id}/field/map": "ดูแผนผังงานสนามของงาน #{event_id}",
    "GET /api/v1/events/{event_id}/field/members": "ดูรายชื่อสมาชิกงานสนามของงาน #{event_id}",
    "GET /api/v1/events/{event_id}/field/runs/current": "ดูสถานะรอบงานสนามปัจจุบันของงาน #{event_id}",
    "GET /api/v1/events/{event_id}/field/snapshot": "ดูภาพรวมงานสนามของงาน #{event_id}",
    "GET /api/v1/events/{event_id}/field/status": "ตรวจสถานะงานสนามของงาน #{event_id}",
    "GET /api/v1/events/{event_id}/field/stream": "เชื่อมต่อสตรีมงานสนามของงาน #{event_id}",
    "GET /api/v1/events/{event_id}/live": "ดูสถานะคิวสดของงาน #{event_id}",
    "GET /api/v1/events/{event_id}/palettes": "ดูชุดสีของงาน #{event_id}",
    "GET /api/v1/events/{event_id}/positions": "ดูรายการตำแหน่งของงาน #{event_id}",
    "GET /api/v1/events/{event_id}/positions/state": "ดูสถานะตำแหน่งของงาน #{event_id}",
    "GET /api/v1/events/{event_id}/positions/{position_id}/members": "ดูรายชื่อสมาชิกตำแหน่ง #{position_id}",
    "GET /api/v1/events/{event_id}/publish-review": "ดูตัวอย่างก่อนเผยแพร่งาน #{event_id}",
    "GET /api/v1/events/{event_id}/queue": "ดูรายการคิวสดของงาน #{event_id}",
    "GET /api/v1/events/{event_id}/queue/effective": "ดูคิวสดที่มีผลของงาน #{event_id}",
    "GET /api/v1/events/{event_id}/readiness": "ดูความพร้อมของงาน #{event_id}",
    "GET /api/v1/events/{event_id}/rosters": "ดูรายชื่อและที่นั่งของงาน #{event_id}",
    "GET /api/v1/events/{event_id}/shirt-sizes": "ดูไซซ์เสื้อของงาน #{event_id}",
    "GET /api/v1/events/{event_id}/shirt-sizes/summary": "ดูสรุปไซซ์เสื้อของงาน #{event_id}",
    "GET /api/v1/events/{event_id}/stands": "ดูรายการสแตนของงาน #{event_id}",
    "GET /api/v1/events/{event_id}/stands/{stand_id}/cols-summary": "ดูสรุปคอลัมน์ของสแตน #{stand_id}",
    "GET /api/v1/events/{event_id}/stands/{stand_id}/cols/{col_index}": "ดูคอลัมน์ {col_index} ของสแตน #{stand_id}",
    "GET /api/v1/events/{event_id}/stands/{stand_id}/rows-summary": "ดูสรุปแถวของสแตน #{stand_id}",
    "GET /api/v1/events/{event_id}/stands/{stand_id}/rows/{row_index}": "ดูแถว {row_index} ของสแตน #{stand_id}",
    "GET /api/v1/events/{event_id}/stands/{stand_id}/seats/{row_index}/{col_index}/viewer": "ดูข้อมูลผู้ชมที่นั่งแถว {row_index} คอลัมน์ {col_index} ของสแตน #{stand_id}",
    "GET /api/v1/events/{event_id}/stunts": "ดูรายการภาพแปรอักษรของงาน #{event_id}",
    "GET /api/v1/exports/{job_id}": "ตรวจสถานะไฟล์ส่งออก #{job_id}",
    "GET /api/v1/exports/{job_id}/download": "ดาวน์โหลดไฟล์ส่งออก #{job_id}",
    "GET /api/v1/exports/{job_id}/file/{version}": "ดาวน์โหลดไฟล์ส่งออก #{job_id} เวอร์ชัน {version}",
    "GET /api/v1/internal/ops/logs": "ดึงข้อมูล log ให้ PIRIvoice",
    "GET /api/v1/internal/ops/logs/activity": "ดึงข้อมูลกิจกรรมให้ PIRIvoice",
    "GET /api/v1/media/{path:path}": "เปิดดูไฟล์สื่อ",
    "GET /api/v1/ops/activity/history": "ดูประวัติกิจกรรม",
    "GET /api/v1/palettes/{palette_id}": "เปิดดูชุดสี #{palette_id}",
    "GET /api/v1/pirivoice-users/grade": "ดึงรายชื่อนักเรียนตามระดับชั้น",
    "GET /api/v1/pirivoice-users/levels": "ดึงรายการระดับชั้น",
    "GET /api/v1/pirivoice-users/search": "ค้นหาผู้ใช้ PIRIvoice",
    "GET /api/v1/positions": "ดูรายการตำแหน่ง",
    "GET /api/v1/rosters/{roster_id}": "เปิดดูรายชื่อ #{roster_id}",
    "GET /api/v1/shirt-size-sets": "ดูรายการชุดไซซ์เสื้อ",
    "GET /api/v1/stand/layouts/{layout_id}": "เปิดดูเลย์เอาต์เวที #{layout_id}",
    "GET /api/v1/stand/layouts/{layout_id}/zones": "ดูโซนของเลย์เอาต์เวที #{layout_id}",
    "GET /api/v1/stand/layouts/{layout}/live": "ดูสถานะสดของเลย์เอาต์เวที {layout}",
    "GET /api/v1/stand/layouts/{layout}/patterns": "ดูแพตเทิร์นของเลย์เอาต์เวที {layout}",
    "GET /api/v1/stand/layouts/{layout}/rehearsal": "ดูการซ้อมของเลย์เอาต์เวที {layout}",
    "GET /api/v1/stand/layouts/{layout}/row-sheet": "ดูใบจัดแถวของเลย์เอาต์เวที {layout}",
    "GET /api/v1/stand/layouts/{layout}/songs/trash": "ดูเพลงที่ถูกลบของเลย์เอาต์เวที {layout}",
    "GET /api/v1/stand/layouts/{layout}/songs/{song:int}": "เปิดดูเพลง {song} ของเลย์เอาต์เวที {layout}",
    "GET /api/v1/stand/layouts/{layout}/songs/{song:int}/release": "ดูสถานะเผยแพร่เพลง {song} ของเลย์เอาต์เวที {layout}",
    "GET /api/v1/stand/layouts/{layout}/songs/{song:int}/seat-preview": "ดูตัวอย่างที่นั่งของเพลง {song} ในเลย์เอาต์เวที {layout}",
    "GET /api/v1/stand/layouts/{layout}/swap-history": "ดูประวัติสลับที่นั่งของเลย์เอาต์เวที {layout}",
    "GET /api/v1/stand/projects": "ดูรายการโปรเจกต์เวที",
    "GET /api/v1/stand/projects/{project_id}": "เปิดดูโปรเจกต์เวที #{project_id}",
    "GET /api/v1/stand/projects/{project_id}/actions": "ดูรายการแอ็กชันของโปรเจกต์เวที #{project_id}",
    "GET /api/v1/stand/projects/{project_id}/layouts": "ดูเลย์เอาต์ของโปรเจกต์เวที #{project_id}",
    "GET /api/v1/stand/projects/{project_id}/members": "ดูสมาชิกโปรเจกต์เวที #{project_id}",
    "GET /api/v1/stand/projects/{project_id}/props": "ดูพร็อพของโปรเจกต์เวที #{project_id}",
    "GET /api/v1/stand/review/{slug}": "ดูหน้า review เวที {slug}",
    "GET /api/v1/stand/review/{slug}/live": "ดูสถานะสดหน้า review เวที {slug}",
    "GET /api/v1/stand/review/{slug}/{song:int}": "ดูเพลง {song} ในหน้า review เวที {slug}",
    "GET /api/v1/stands/{stand_id}": "เปิดดูสแตน #{stand_id}",
    "GET /api/v1/stunts/{stunt_id}": "เปิดดูภาพแปรอักษร #{stunt_id}",
    "GET /api/v1/stunts/{stunt_id}/grid": "ดูตารางภาพแปรอักษร #{stunt_id}",
    "GET /api/v1/stunts/{stunt_id}/media-urls": "ดูลิงก์ไฟล์ภาพแปรอักษร #{stunt_id}",
    "GET /api/v1/stunts/{stunt_id}/preview": "ดูตัวอย่างภาพแปรอักษร #{stunt_id}",
    "GET /api/v1/stunts/{stunt_id}/revisions": "ดูประวัติเวอร์ชันภาพแปรอักษร #{stunt_id}",
    "GET /api/v1/stunts/{stunt_id}/stats": "ดูสถิติภาพแปรอักษร #{stunt_id}",
    "GET /api/v1/users": "ดูรายการผู้ใช้",
    "GET /api/v1/version": "ตรวจเวอร์ชันระบบ",
    "GET /api/v1/viewer/events/{slug}/field/issues": "ดูเรื่องที่แจ้งจากสนามของงาน {slug} (ผู้ชม)",
    "GET /api/v1/viewer/events/{slug}/field/self": "ดูข้อมูลงานสนามของฉันในงาน {slug}",
    "GET /api/v1/viewer/events/{slug}/live": "ดูสถานะสดของงาน {slug} (ผู้ชม)",
    "GET /api/v1/viewer/events/{slug}/my-seat": "ดูที่นั่งของฉันในงาน {slug}",
    "GET /api/v1/viewer/events/{slug}/version": "ตรวจเวอร์ชันงาน {slug}",
    "GET /api/v1/viewer/my-events": "ดูรายการงานของฉัน",
    "PATCH /api/v1/events/{event_id}": "แก้ไขรายละเอียดงาน #{event_id}",
    "PATCH /api/v1/events/{event_id}/field/issues/{case_id}": "อัปเดตเรื่องจากสนาม #{case_id} ในงาน #{event_id}",
    "PATCH /api/v1/events/{event_id}/field/runs/{run_id}": "แก้ไขรอบงานสนาม #{run_id} ของงาน #{event_id}",
    "PATCH /api/v1/events/{event_id}/stands/{stand_id}": "แก้ไขสแตน #{stand_id} ในงาน #{event_id}",
    "PATCH /api/v1/events/{event_id}/stunts/reorder": "จัดลำดับภาพแปรอักษรใหม่ในงาน #{event_id}",
    "PATCH /api/v1/palettes/{palette_id}": "แก้ไขชุดสี #{palette_id}",
    "PATCH /api/v1/palettes/{palette_id}/colors/{color_id}": "แก้ไขสี #{color_id} ในชุดสี #{palette_id}",
    "PATCH /api/v1/positions/{position_id}": "แก้ไขตำแหน่ง #{position_id}",
    "PATCH /api/v1/rosters/{roster_id}": "แก้ไขรายชื่อ #{roster_id}",
    "PATCH /api/v1/shirt-size-sets/{set_id}": "แก้ไขชุดไซซ์เสื้อ #{set_id}",
    "PATCH /api/v1/shirt-sizes/{size_id}": "แก้ไขไซซ์เสื้อ #{size_id}",
    "PATCH /api/v1/stand/actions/{action_id}": "แก้ไขแอ็กชันเวที #{action_id}",
    "PATCH /api/v1/stand/layouts/{layout_id}": "แก้ไขเลย์เอาต์เวที #{layout_id}",
    "PATCH /api/v1/stand/layouts/{layout_id}/blocked-seats": "แก้ไขที่นั่งที่ถูกบล็อกของเลย์เอาต์เวที #{layout_id}",
    "PATCH /api/v1/stand/layouts/{layout}/songs/{song:int}/meta": "แก้ไขข้อมูลเพลง {song} ในเลย์เอาต์เวที {layout}",
    "PATCH /api/v1/stand/projects/{project_id}": "แก้ไขโปรเจกต์เวที #{project_id}",
    "PATCH /api/v1/stand/projects/{project_id}/members/{target_user_id}": "แก้ไขบทบาทสมาชิก {target_user_id} ในโปรเจกต์เวที #{project_id}",
    "PATCH /api/v1/stand/props/{prop_id}": "แก้ไขพร็อพ #{prop_id}",
    "PATCH /api/v1/stand/zones/{zone_id}": "แก้ไขโซน #{zone_id}",
    "PATCH /api/v1/stands/{stand_id}/blocked-seats": "แก้ไขที่นั่งที่ถูกบล็อกของสแตน #{stand_id}",
    "PATCH /api/v1/stands/{stand_id}/zones": "แก้ไขโซนของสแตน #{stand_id}",
    "PATCH /api/v1/stunts/{stunt_id}": "แก้ไขภาพแปรอักษร #{stunt_id}",
    "PATCH /api/v1/users/{user_id}": "แก้ไขข้อมูลผู้ใช้ #{user_id}",
    "PATCH /api/v1/viewer/events/{slug}/field/issues/{case_id}": "อัปเดตเรื่องจากสนาม #{case_id} ของงาน {slug} (ผู้ชม)",
    "POST /api/v1/auth/logout": "ออกจากระบบ",
    "POST /api/v1/auth/refresh": "ต่ออายุเซสชัน",
    "POST /api/v1/auth/sso/exchange": "เข้าสู่ระบบผ่าน SSO",
    "POST /api/v1/auth/test-session": "ทดสอบเซสชันผู้ใช้",
    "POST /api/v1/events": "สร้างงานใหม่",
    "POST /api/v1/events/{event_id}/attendance/rounds": "สร้างรอบสถิติการเปิดเว็บของงาน #{event_id}",
    "POST /api/v1/events/{event_id}/attendance/rounds/{round_id}/stop": "หยุดรอบสถิติการเปิดเว็บ #{round_id}",
    "POST /api/v1/events/{event_id}/badges/pdf": "สร้างไฟล์ PDF ป้ายชื่อของงาน #{event_id}",
    "POST /api/v1/events/{event_id}/checkin/rounds": "สร้างรอบเช็กชื่อของงาน #{event_id}",
    "POST /api/v1/events/{event_id}/checkin/rounds/{round_id}/close": "ปิดรอบเช็กชื่อ #{round_id}",
    "POST /api/v1/events/{event_id}/checkin/rounds/{round_id}/coverages": "มอบหมายผู้ครอบคลุมรอบเช็กชื่อ #{round_id}",
    "POST /api/v1/events/{event_id}/checkin/rounds/{round_id}/coverages/{coverage_id}/transition": "เปลี่ยนสถานะผู้ครอบคลุม #{coverage_id} ในรอบเช็กชื่อ #{round_id}",
    "POST /api/v1/events/{event_id}/checkin/rounds/{round_id}/open": "เปิดรอบเช็กชื่อ #{round_id}",
    "POST /api/v1/events/{event_id}/checkin/rounds/{round_id}/release": "ปล่อยรอบเช็กชื่อ #{round_id}",
    "POST /api/v1/events/{event_id}/checkin/rounds/{round_id}/results/room": "บันทึกผลเช็กชื่อตามห้องในรอบ #{round_id}",
    "POST /api/v1/events/{event_id}/checkin/rounds/{round_id}/results/seat": "บันทึกผลตรวจที่นั่งในรอบ #{round_id}",
    "POST /api/v1/events/{event_id}/checkin/rounds/{round_id}/return-owner": "คืนสิทธิ์เจ้าของรอบเช็กชื่อ #{round_id}",
    "POST /api/v1/events/{event_id}/checkin/rounds/{round_id}/scopes": "เพิ่มขอบเขตสิทธิ์ให้รอบเช็กชื่อ #{round_id}",
    "POST /api/v1/events/{event_id}/checkin/rounds/{round_id}/submissions": "ส่งคำขอเกี่ยวกับยอดเช็กชื่อรอบ #{round_id}",
    "POST /api/v1/events/{event_id}/checkin/rounds/{round_id}/sync-room-roster": "เติมรายชื่อทั้งห้องเข้ารอบเช็กชื่อ #{round_id}",
    "POST /api/v1/events/{event_id}/duplicate": "ทำสำเนางาน #{event_id}",
    "POST /api/v1/events/{event_id}/exports": "ขอสร้างไฟล์ส่งออกของงาน #{event_id}",
    "POST /api/v1/events/{event_id}/field/enroll": "เปิดงานสนามให้สมาชิกเข้าร่วมงาน #{event_id}",
    "POST /api/v1/events/{event_id}/field/grants": "มอบสิทธิ์งานสนามในงาน #{event_id}",
    "POST /api/v1/events/{event_id}/field/issues/proxy": "แจ้งเรื่องจากสนามในนามของงาน #{event_id}",
    "POST /api/v1/events/{event_id}/field/runs": "สร้างรอบงานสนามของงาน #{event_id}",
    "POST /api/v1/events/{event_id}/live/advance": "เลื่อนคิวสดของงาน #{event_id}",
    "POST /api/v1/events/{event_id}/palettes": "สร้างชุดสีใหม่ในงาน #{event_id}",
    "POST /api/v1/events/{event_id}/positions/export": "ส่งออกรายชื่อตำแหน่งของงาน #{event_id}",
    "POST /api/v1/events/{event_id}/positions/export-seat-checklist": "ส่งออกรายการตรวจที่นั่งของงาน #{event_id}",
    "POST /api/v1/events/{event_id}/positions/swap": "สลับตำแหน่งในงาน #{event_id}",
    "POST /api/v1/events/{event_id}/positions/{position_id}/members": "เพิ่มสมาชิกเข้าตำแหน่ง #{position_id} ในงาน #{event_id}",
    "POST /api/v1/events/{event_id}/presence/pulse": "ส่งสัญญาณออนไลน์ของงาน #{event_id}",
    "POST /api/v1/events/{event_id}/publish": "เผยแพร่งาน #{event_id}",
    "POST /api/v1/events/{event_id}/queue/insert": "เพิ่มคิวใหม่ในรายการคิวสดของงาน #{event_id}",
    "POST /api/v1/events/{event_id}/releases": "สร้างรอบเผยแพร่ของงาน #{event_id}",
    "POST /api/v1/events/{event_id}/rosters": "เพิ่มรายชื่อในงาน #{event_id}",
    "POST /api/v1/events/{event_id}/rosters/import": "นำเข้ารายชื่อจากไฟล์ในงาน #{event_id}",
    "POST /api/v1/events/{event_id}/shirt-sizes/export": "ส่งออกข้อมูลไซซ์เสื้อของงาน #{event_id}",
    "POST /api/v1/events/{event_id}/stands": "สร้างสแตนในงาน #{event_id}",
    "POST /api/v1/events/{event_id}/stunts": "สร้างภาพแปรอักษรในงาน #{event_id}",
    "POST /api/v1/events/{event_id}/stunts/copy": "คัดลอกภาพแปรอักษรในงาน #{event_id}",
    "POST /api/v1/exports/{job_id}/download-link": "สร้างลิงก์ดาวน์โหลดไฟล์ส่งออก #{job_id}",
    "POST /api/v1/exports/{job_id}/retry": "ลองสร้างไฟล์ส่งออก #{job_id} ใหม่อีกครั้ง",
    "POST /api/v1/ops/activity/page": "รายงานการเปิดหน้าจอ",
    "POST /api/v1/palettes/{palette_id}/colors": "เพิ่มสีในชุดสี #{palette_id}",
    "POST /api/v1/positions": "สร้างตำแหน่งใหม่",
    "POST /api/v1/shirt-size-sets": "สร้างชุดไซซ์เสื้อใหม่",
    "POST /api/v1/shirt-size-sets/{set_id}/sizes": "เพิ่มไซซ์ในชุดไซซ์เสื้อ #{set_id}",
    "POST /api/v1/stand/layouts/{layout_id}/resize": "ปรับขนาดเลย์เอาต์เวที #{layout_id}",
    "POST /api/v1/stand/layouts/{layout_id}/zones": "เพิ่มโซนในเลย์เอาต์เวที #{layout_id}",
    "POST /api/v1/stand/layouts/{layout}/import-green": "นำเข้าข้อมูลผังสีเขียวของเลย์เอาต์เวที {layout}",
    "POST /api/v1/stand/layouts/{layout}/live/heartbeat": "รายงาน heartbeat ของเลย์เอาต์เวที {layout}",
    "POST /api/v1/stand/layouts/{layout}/roster-import": "นำเข้ารายชื่อเข้ากับเลย์เอาต์เวที {layout}",
    "POST /api/v1/stand/layouts/{layout}/songs/{song:int}/publish": "เผยแพร่เพลง {song} ในเลย์เอาต์เวที {layout}",
    "POST /api/v1/stand/layouts/{layout}/songs/{song:int}/restore": "กู้คืนเพลง {song} ในเลย์เอาต์เวที {layout}",
    "POST /api/v1/stand/layouts/{layout}/swap-seats": "สลับที่นั่งในเลย์เอาต์เวที {layout}",
    "POST /api/v1/stand/projects": "สร้างโปรเจกต์เวทีใหม่",
    "POST /api/v1/stand/projects/{project_id}/actions": "สร้างแอ็กชันในโปรเจกต์เวที #{project_id}",
    "POST /api/v1/stand/projects/{project_id}/layouts": "สร้างเลย์เอาต์ในโปรเจกต์เวที #{project_id}",
    "POST /api/v1/stand/projects/{project_id}/members": "เพิ่มสมาชิกในโปรเจกต์เวที #{project_id}",
    "POST /api/v1/stand/projects/{project_id}/props": "สร้างพร็อพในโปรเจกต์เวที #{project_id}",
    "POST /api/v1/stands/{stand_id}/resize": "ปรับขนาดสแตน #{stand_id}",
    "POST /api/v1/stunts/{stunt_id}/reference-image": "อัปโหลดภาพอ้างอิงของภาพแปรอักษร #{stunt_id}",
    "POST /api/v1/stunts/{stunt_id}/revisions/{revision_id}/restore": "กู้คืนภาพแปรอักษร #{stunt_id} เป็นเวอร์ชัน {revision_id}",
    "POST /api/v1/users/from-pirivoice": "เพิ่มผู้ใช้จาก PIRIvoice",
    "POST /api/v1/viewer/events/{slug}/cue-ack": "ยืนยันสัญญาณคิวของงาน {slug} (ผู้ชม)",
    "POST /api/v1/viewer/events/{slug}/field/issues": "แจ้งเรื่องจากสนามในงาน {slug} (ผู้ชม)",
    "POST /api/v1/viewer/events/{slug}/presence/pong": "ตอบสัญญาณออนไลน์ของงาน {slug} (ผู้ชม)",
    "POST /api/v1/viewer/ops-card-rendered": "รายงานว่าแสดงใบโค้ดแล้ว",
    "PUT /api/v1/events/{event_id}/field/members/{assignment_id}": "อัปเดตสถานะสมาชิกงานสนาม #{assignment_id} ในงาน #{event_id}",
    "PUT /api/v1/events/{event_id}/live/viewer-lock": "ตั้งค่าล็อกผู้ชมคิวสดของงาน #{event_id}",
    "PUT /api/v1/events/{event_id}/queue": "บันทึกรายการคิวสดของงาน #{event_id}",
    "PUT /api/v1/events/{event_id}/shirt-sizes/entry": "บันทึกไซซ์เสื้อของนักเรียนในงาน #{event_id}",
    "PUT /api/v1/events/{event_id}/shirt-sizes/settings": "บันทึกการตั้งค่าไซซ์เสื้อของงาน #{event_id}",
    "PUT /api/v1/events/{event_id}/stands/{stand_id}/seats/{row_index}/{col_index}": "กำหนดที่นั่งแถว {row_index} คอลัมน์ {col_index} ของสแตน #{stand_id}",
    "PUT /api/v1/events/{event_id}/students/{pirivoice_user_id}/positions": "กำหนดตำแหน่งให้ผู้ใช้ {pirivoice_user_id} ในงาน #{event_id}",
    "PUT /api/v1/stand/layouts/{layout}/assignment": "ผูกเลย์เอาต์เวที {layout} กับงาน",
    "PUT /api/v1/stand/layouts/{layout}/equipment": "บันทึกอุปกรณ์ของเลย์เอาต์เวที {layout}",
    "PUT /api/v1/stand/layouts/{layout}/live": "บันทึกสถานะสดของเลย์เอาต์เวที {layout}",
    "PUT /api/v1/stand/layouts/{layout}/patterns": "บันทึกแพตเทิร์นของเลย์เอาต์เวที {layout}",
    "PUT /api/v1/stand/layouts/{layout}/song-order": "จัดลำดับเพลงของเลย์เอาต์เวที {layout}",
    "PUT /api/v1/stand/layouts/{layout}/songs/{song:int}": "บันทึกเพลง {song} ของเลย์เอาต์เวที {layout}",
    "PUT /api/v1/stand/layouts/{layout}/songs/{song:int}/overview": "บันทึกภาพรวมเพลง {song} ของเลย์เอาต์เวที {layout}",
    "PUT /api/v1/stunts/{stunt_id}/grid": "บันทึกตารางภาพแปรอักษร #{stunt_id}",
    "PUT /api/v1/viewer/events/{slug}/field/ready": "ส่งสถานะพร้อมของงานสนาม {slug} (ผู้ชม)",
}

AUDIT_ACTIONS: dict[str, str] = {
    "CREATE_EVENT": "สร้างงาน {target}",
    "UPDATE_EVENT": "แก้ไขงาน {target}",
    "DELETE_EVENT": "ลบงาน {target}",
    "DUPLICATE_EVENT": "ทำสำเนางาน {target}",
    "PUBLISH_EVENT": "เผยแพร่งาน {target}",
    "PUBLISH_RELEASE": "เผยแพร่รอบของงาน {target}",
    "CREATE_STUNT": "สร้างภาพแปรอักษร {target}",
    "UPDATE_STUNT": "แก้ไขภาพแปรอักษร {target}",
    "DELETE_STUNT": "ลบภาพแปรอักษร {target}",
    "COPY_STUNT": "คัดลอกภาพแปรอักษร {target}",
    "UPDATE_GRID": "บันทึกตารางภาพแปรอักษร {target}",
    "RESTORE_REVISION": "กู้คืนเวอร์ชันภาพแปรอักษร {target}",
    "UPLOAD_REFERENCE": "อัปโหลดภาพอ้างอิง {target}",
    "REORDER_STUNTS": "จัดลำดับภาพแปรอักษรในงาน {target}",
    "CREATE_STAND": "สร้างสแตน {target}",
    "UPDATE_STAND": "แก้ไขสแตน {target}",
    "RESIZE_STAND": "ปรับขนาดสแตน {target}",
    "CREATE_ROSTER": "เพิ่มรายชื่อ {target}",
    "UPDATE_ROSTER": "แก้ไขรายชื่อ {target}",
    "DELETE_ROSTER": "ลบรายชื่อ {target}",
    "IMPORT_ROSTER": "นำเข้ารายชื่อ {target}",
    "ASSIGN_SEAT": "จัดที่นั่ง {target}",
    "MOVE_SEAT": "ย้ายที่นั่ง {target}",
    "UNASSIGN_SEAT": "ยกเลิกที่นั่ง {target}",
    "SWAP_SEAT": "สลับที่นั่ง {target}",
    "SWAP_RESERVE_SEATED": "จัดตัวสำรองเข้าที่ {target}",
    "SET_BLOCKED": "ตั้งที่นั่งที่ถูกบล็อก {target}",
    "SET_ZONES": "บันทึกโซนของสแตน {target}",
    "CREATE_PALETTE": "สร้างชุดสี {target}",
    "UPDATE_PALETTE": "แก้ไขชุดสี {target}",
    "DELETE_PALETTE": "ลบชุดสี {target}",
    "ADD_COLOR": "เพิ่มสี {target}",
    "UPDATE_COLOR": "แก้ไขสี {target}",
    "DELETE_COLOR": "ลบสี {target}",
    "CREATE_POSITION": "สร้างตำแหน่ง {target}",
    "UPDATE_POSITION": "แก้ไขตำแหน่ง {target}",
    "DELETE_POSITION": "ลบตำแหน่ง {target}",
    "ADD_POSITION_MEMBER": "เพิ่มสมาชิกเข้าตำแหน่ง {target}",
    "REMOVE_POSITION_MEMBER": "นำสมาชิกออกจากตำแหน่ง {target}",
    "SET_STUDENT_POSITIONS": "กำหนดตำแหน่งนักเรียน {target}",
    "CREATE_SHIRT_SIZE_SET": "สร้างชุดไซซ์เสื้อ {target}",
    "UPDATE_SHIRT_SIZE_SET": "แก้ไขชุดไซซ์เสื้อ {target}",
    "DELETE_SHIRT_SIZE_SET": "ลบชุดไซซ์เสื้อ {target}",
    "CREATE_SHIRT_SIZE": "เพิ่มไซซ์เสื้อ {target}",
    "UPDATE_SHIRT_SIZE": "แก้ไขไซซ์เสื้อ {target}",
    "DELETE_SHIRT_SIZE": "ลบไซซ์เสื้อ {target}",
    "SET_STUDENT_SHIRT_SIZE": "บันทึกไซซ์เสื้อนักเรียน {target}",
    "CLEAR_STUDENT_SHIRT_SIZE": "ล้างไซซ์เสื้อนักเรียน {target}",
    "SET_EVENT_SHIRT_SIZE_SET": "ตั้งชุดไซซ์เสื้อของงาน {target}",
    "EXPORT_SHIRT_SIZES": "ส่งออกข้อมูลไซซ์เสื้อ {target}",
    "EXPORT_POSITIONS": "ส่งออกรายชื่อตำแหน่ง {target}",
    "EXPORT_SEAT_CHECKLIST": "ส่งออกรายการตรวจที่นั่ง {target}",
    "EXPORT_BADGES": "สร้างไฟล์ PDF ป้ายชื่อ {target}",
    "CREATE_EXPORT": "ขอสร้างไฟล์ส่งออก {target}",
    "DOWNLOAD_EXPORT": "ดาวน์โหลดไฟล์ส่งออก {target}",
    "RETRY_EXPORT": "ลองสร้างไฟล์ส่งออก {target} ใหม่",
    "EXPORT_DONE": "สร้างไฟล์ส่งออก {target} สำเร็จ",
    "EXPORT_FAILED": "สร้างไฟล์ส่งออก {target} ไม่สำเร็จ",
    "CREATE_STAND_LAYOUT": "สร้างเลย์เอาต์เวที {target}",
    "STAND_CREATE_LAYOUT": "สร้างเลย์เอาต์เวที {target}",
    "STAND_UPDATE_LAYOUT": "แก้ไขเลย์เอาต์เวที {target}",
    "STAND_DELETE_LAYOUT": "ลบเลย์เอาต์เวที {target}",
    "STAND_RESIZE_LAYOUT": "ปรับขนาดเลย์เอาต์เวที {target}",
    "STAND_SET_BLOCKED_SEATS": "แก้ไขที่นั่งที่ถูกบล็อก {target}",
    "STAND_CREATE_ZONE": "เพิ่มโซน {target}",
    "STAND_UPDATE_ZONE": "แก้ไขโซน {target}",
    "STAND_DELETE_ZONE": "ลบโซน {target}",
    "STAND_CREATE_PROJECT": "สร้างโปรเจกต์เวที {target}",
    "STAND_UPDATE_PROJECT": "แก้ไขโปรเจกต์เวที {target}",
    "STAND_DELETE_PROJECT": "ลบโปรเจกต์เวที {target}",
    "STAND_ADD_MEMBER": "เพิ่มสมาชิกโปรเจกต์เวที {target}",
    "STAND_UPDATE_MEMBER": "แก้ไขสมาชิกโปรเจกต์เวที {target}",
    "STAND_REMOVE_MEMBER": "นำสมาชิกออกจากโปรเจกต์เวที {target}",
    "STAND_CREATE_ACTION": "สร้างแอ็กชันเวที {target}",
    "STAND_UPDATE_ACTION": "แก้ไขแอ็กชันเวที {target}",
    "STAND_DELETE_ACTION": "ลบแอ็กชันเวที {target}",
    "STAND_CREATE_PROP": "สร้างพร็อพ {target}",
    "STAND_UPDATE_PROP": "แก้ไขพร็อพ {target}",
    "STAND_DELETE_PROP": "ลบพร็อพ {target}",
    "ENROLL_FIELD_EVENT": "เปิดงานสนาม {target}",
    "ADVANCE_FIELD": "เลื่อนสถานะงานสนาม {target}",
    "CONFIGURE_FIELD_RUN": "ตั้งค่ารอบงานสนาม {target}",
    "START_ATTENDANCE_ROUND": "เริ่มรอบสถิติการเปิดเว็บ {target}",
    "STOP_ATTENDANCE_ROUND": "หยุดรอบสถิติการเปิดเว็บ {target}",
    "DELETE_ATTENDANCE_ROUND": "ลบรอบสถิติการเปิดเว็บ {target}",
    "GRANT_FIELD_SCOPE": "มอบสิทธิ์งานสนาม {scope}",
    "REVOKE_FIELD_SCOPE": "ยกเลิกสิทธิ์งานสนาม #{target}",
    "CREATE_HELP_CASE": "แจ้งเรื่องช่วยเหลือจากสนาม {target}",
    "SET_READY_SELF": "บันทึกสถานะพร้อมของตัวเอง {target}",
    "RECONCILE_ASSIGNMENTS": "ตรวจสอบและปรับรายการมอบหมายงาน {target}",
    "ADVANCE_LIVE": "เลื่อนคิวสด {target}",
    "INSERT_QUEUE": "เพิ่มคิว {target}",
    "REMOVE_QUEUE": "นำคิว {target} ออกจากรายการ",
    "SET_QUEUE": "บันทึกรายการคิวสด {target}",
    "SET_LIVE_VIEWER_LOCK": "ตั้งค่าล็อกผู้ชมคิวสด {target}",
    "CREATE_USER": "เพิ่มผู้ใช้ {target}",
    "UPDATE_USER": "แก้ไขข้อมูลผู้ใช้ {target}",
    "DELETE_USER": "ลบผู้ใช้ {target}",
    "PROVISION_USER": "สร้างผู้ใช้จาก PIRIvoice {target}",
    "START_FIELD_RUN": "เริ่มรอบงานสนาม {target}",
    "END_FIELD_RUN": "จบรอบงานสนาม {target}",
    "start": "เริ่มงาน {target}",
    "end": "จบงาน {target}",
}

FAMILIES = {
    "auth": "บัญชีและเซสชัน", "events": "งานแปรอักษร", "viewer": "โพยของผู้ชม",
    "checkin": "เช็กชื่อ", "stand": "แสตนเชียร์", "stands": "ผังแสตน",
    "exports": "ส่งออกไฟล์", "positions": "ตำแหน่ง", "attendance": "สถิติการเปิดเว็บ",
    "live": "คิวสด", "palettes": "ชุดสี", "stunts": "ภาพแปรอักษร", "rosters": "รายชื่อและที่นั่ง",
    "field": "งานสนาม", "users": "ผู้ใช้", "media": "ไฟล์แนบ", "internal": "งานเชื่อมระบบ",
}

_PLACEHOLDER = re.compile(r"\{(\w+)(?::[^}]+)?\}")
STATUS_LABELS = {
    "present": "มา", "absent": "ขาด", "leave": "ลา", "activity": "ติดกิจกรรม",
    "unchecked": "ยังไม่ตรวจ", "ready": "พร้อม", "pending": "รอดำเนินการ",
    "active": "ใช้งาน", "draft": "ฉบับร่าง", "published": "เผยแพร่แล้ว",
    "closed": "ปิดแล้ว", "open": "เปิดอยู่", "end": "จบแล้ว",
}


def render_template(template: str, context: dict[str, Any]) -> str:
    def replace(match: re.Match) -> str:
        value = context.get(match.group(1))
        return sanitize_activity(value, 120) if value not in (None, "") else ""

    text = _PLACEHOLDER.sub(replace, template)
    text = re.sub(r"\s+", " ", text)
    text = re.sub(r"\s*·\s*(?=·|$)", "", text)
    text = re.sub(r"#{1,}\s*$", "", text).strip()
    text = re.sub(r"\s+#(?=\s|$)", "", text).strip()
    return text.strip(" ·,-")[:320]


def route_label(key: str, path_params: dict[str, Any] | None = None) -> str | None:
    template = ROUTES.get(key)
    if template is None:
        return None
    context = {name: (path_params or {}).get(name) for name in _PLACEHOLDER.findall(template)}
    label = render_template(template, context)
    return label or None


def _first(values: dict[str, Any], keys: tuple[str, ...]) -> Any:
    for key in keys:
        value = values.get(key)
        if value not in (None, ""):
            return value
    return None


def audit_context(audit: dict[str, Any]) -> dict[str, Any]:
    values: dict[str, Any] = {}
    values.update(audit.get("old") or {})
    values.update(audit.get("new") or {})
    entity_id = audit.get("entity_id")
    target_raw = _first(values, (
        "title", "name", "label", "full_name", "display_name", "event_name",
        "stand_name", "palette_name", "layout_name", "project_name", "song_name",
        "username", "slug", "step_title", "choice_text", "room_name", "code",
        "seat_key",
    ))
    if target_raw in (None, ""):
        target_raw = entity_id
    target_text = sanitize_activity(target_raw, 80)
    numeric = target_text.isdigit()
    if target_text and not numeric:
        target = f'"{target_text}"'
    elif target_text:
        target = f"#{target_text}"
    else:
        target = ""
    status = STATUS_LABELS.get(str(values.get("status") or ""), str(values.get("status") or ""))
    seat = ""
    if values.get("row_index") is not None and values.get("col_index") is not None:
        seat = sanitize_activity(f"{values['row_index']},{values['col_index']}", 20)
    return {
        "target": target,
        "name": sanitize_activity(_first(values, ("name", "title", "full_name", "display_name")) or "", 80),
        "room": sanitize_activity(values.get("room_name") or values.get("room") or "", 60),
        "scope": sanitize_activity(values.get("scope") or "", 40),
        "status": sanitize_activity(status, 40),
        "role": sanitize_activity(values.get("role") or "", 40),
        "format": sanitize_activity(values.get("format") or "", 20),
        "count": sanitize_activity(_first(values, ("count", "total", "inserted")) or "", 10),
        "seat": seat,
        "id": sanitize_activity(entity_id or "", 40),
    }


def audit_label(audit: dict[str, Any]) -> str | None:
    action = str(audit.get("action") or "")
    template = AUDIT_ACTIONS.get(action)
    if template is None:
        if action.startswith("TRANSITION_"):
            template = "เปลี่ยนสถานะเรื่องช่วยเหลือจากสนาม {target} เป็น {status}"
        elif action.startswith("RECORD_MEMBER_"):
            template = "บันทึกสถานะสมาชิกงานสนาม {target}"
        else:
            return None
    label = render_template(template, audit_context(audit))
    return label or None
