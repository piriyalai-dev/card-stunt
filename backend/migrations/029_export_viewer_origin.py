VERSION = "029_export_viewer_origin"
DESCRIPTION = "export_jobs.viewer_origin สำหรับลิงก์ QR ของโพยรายที่นั่ง"


async def upgrade(conn) -> None:
    await conn.execute("ALTER TABLE export_jobs ADD COLUMN IF NOT EXISTS viewer_origin TEXT")
