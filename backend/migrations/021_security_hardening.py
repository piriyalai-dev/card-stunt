"""
021 — security hardening (watermark + kill switch + access window + showcase)

- `watermark_enabled` — ลายน้ำรหัส/ชื่อ/เวลาบนหน้าจอผู้ชม + ไฟล์ export (default เปิด)
- `viewer_locked` — kill switch: ล็อกการเข้าดูทันทีแม้ยังอยู่ในช่วงเวลา
- `viewer_access_start` / `viewer_access_end` — หน้าต่างเวลาที่ผู้ชมเข้าได้
- `showcase_enabled` — เปิดแกลเลอรี/แอนิเมชันรวมหลังจบงาน (ไม่ผูกกับหน้าต่างเวลา)
"""
VERSION = "021_security_hardening"
DESCRIPTION = "watermark + kill switch + viewer access window + showcase"


async def upgrade(conn) -> None:
    await conn.execute(
        "ALTER TABLE events ADD COLUMN IF NOT EXISTS watermark_enabled BOOLEAN NOT NULL DEFAULT TRUE"
    )
    await conn.execute(
        "ALTER TABLE events ADD COLUMN IF NOT EXISTS viewer_locked BOOLEAN NOT NULL DEFAULT FALSE"
    )
    await conn.execute(
        "ALTER TABLE events ADD COLUMN IF NOT EXISTS viewer_access_start TIMESTAMPTZ"
    )
    await conn.execute(
        "ALTER TABLE events ADD COLUMN IF NOT EXISTS viewer_access_end TIMESTAMPTZ"
    )
    await conn.execute(
        "ALTER TABLE events ADD COLUMN IF NOT EXISTS showcase_enabled BOOLEAN NOT NULL DEFAULT FALSE"
    )
