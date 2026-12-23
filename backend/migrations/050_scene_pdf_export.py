"""Enable per-scene code sheets in export jobs."""

VERSION = "050_scene_pdf_export"
DESCRIPTION = "add scene_pdf to export job formats"


async def upgrade(conn) -> None:
    await conn.execute("""
        ALTER TABLE export_jobs DROP CONSTRAINT IF EXISTS export_jobs_format_check;
        ALTER TABLE export_jobs ADD CONSTRAINT export_jobs_format_check
            CHECK (format IN ('pdf','csv','zip','sheet','scene_pdf'));
    """)
