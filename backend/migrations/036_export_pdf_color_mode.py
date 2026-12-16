"""Persist the print color mode so a retried job keeps its original format."""

import asyncpg

VERSION = "036_export_pdf_color_mode"
DESCRIPTION = "export_jobs.pdf_color_mode — สีหรือขาวดำสำหรับโพยรายคน"


async def upgrade(conn: asyncpg.Connection) -> None:
    await conn.execute("""
        ALTER TABLE export_jobs
        ADD COLUMN IF NOT EXISTS pdf_color_mode TEXT NOT NULL DEFAULT 'color'
            CHECK (pdf_color_mode = 'color' OR (format = 'pdf' AND pdf_color_mode = 'monochrome'))
    """)
