"""
020 — cheering live state (คุมซ้อมเรียลไทม์)

- `cheering_live` — สถานะปัจจุบันที่สตาฟเลือก (section + frame) ต่อ event
- 1 แถวต่อ event · broadcast ผ่าน Redis Pub/Sub (LiveHub) ไป SSE viewer
"""
VERSION = "020_cheering_live"
DESCRIPTION = "cheering_live (section/frame live state)"


async def upgrade(conn) -> None:
    await conn.execute("""
        CREATE TABLE IF NOT EXISTS cheering_live (
            event_id INT PRIMARY KEY REFERENCES events(id) ON DELETE CASCADE,
            section_id INT REFERENCES sections(id) ON DELETE SET NULL,
            frame_index INT NOT NULL DEFAULT 0,
            is_active BOOLEAN NOT NULL DEFAULT FALSE,
            updated_by INT REFERENCES users(id) ON DELETE SET NULL,
            updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
    """)
