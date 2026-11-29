"""
009 — เพิ่ม flag "โค้ดหลัก" บนฉาก + ขยาย format ของ export เป็น 'sheet'

- `stunts.is_main BOOLEAN DEFAULT FALSE` — ฉากหลัก (ปริ้นท์ลงแผ่น) vs ฉากด่วน (ดูผ่านสแกน)
  default FALSE = ฉากด่วน (ต้องติ๊กเองถึงจะถูกปริ้นท์)
- `export_jobs.format` เพิ่มค่า 'sheet' (แผ่นโค้ด A4 4×4 + QR) — CHECK เดิม enum แค่ pdf|csv|zip

⚠️ เขียน idempotent (ADD COLUMN IF EXISTS + DROP/ADD CONSTRAINT) เพราะ init_db
   สร้าง schema ฐานแล้วรัน migration ทั้งหมด ทั้ง fresh DB และ DB เดิม
⚠️ ชื่อ CHECK ที่ Postgres auto-generate คือ `<table>_<column>_check` = export_jobs_format_check
"""
VERSION = "009_stunt_main_flag"
DESCRIPTION = "stunts.is_main + export_jobs.format เพิ่ม 'sheet'"


async def upgrade(conn) -> None:
    # ── 1. stunts.is_main (โค้ดหลัก) ──
    await conn.execute(
        "ALTER TABLE stunts ADD COLUMN IF NOT EXISTS is_main BOOLEAN NOT NULL DEFAULT FALSE"
    )

    # ── 2. export_jobs.format: ขยาย CHECK ให้รวม 'sheet' ──
    await conn.execute("ALTER TABLE export_jobs DROP CONSTRAINT IF EXISTS export_jobs_format_check")
    await conn.execute(
        "ALTER TABLE export_jobs ADD CONSTRAINT export_jobs_format_check"
        " CHECK (format IN ('pdf','csv','zip','sheet'))"
    )
