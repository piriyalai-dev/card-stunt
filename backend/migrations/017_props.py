"""
017 — props (คลังอุปกรณ์) สำหรับโหมดแสตนเชียร์

props แทน "ชุดสี" ในโหมด cheering — frames อ้าง prop ด้วย id (ไม่ใช่ hex/index)
- kind: glove|pompom|placard|flag|hand|other (ปลายเปิด — UI ใช้จัดกลุ่ม/ไอคอน)
- is_default: อุปกรณ์ตั้งต้น เช่น "มือเปล่า" (บังคับมีตัวเดียวต่อ event)
- color_hex แสดงบนผัง · icon = ชื่อ bootstrap-icons

⚠️ idempotent
"""
VERSION = "017_props"
DESCRIPTION = "props (อุปกรณ์) สำหรับ cheering frames"


async def upgrade(conn) -> None:
    await conn.execute("""
        CREATE TABLE IF NOT EXISTS props (
            id SERIAL PRIMARY KEY,
            event_id INT NOT NULL REFERENCES events(id) ON DELETE CASCADE,
            name TEXT NOT NULL,
            short TEXT,
            color_hex TEXT CHECK (color_hex IS NULL OR color_hex ~ '^#[0-9A-Fa-f]{6}$'),
            icon TEXT,
            kind TEXT NOT NULL DEFAULT 'other'
                CHECK (kind IN ('glove','pompom','placard','flag','hand','other')),
            is_default BOOLEAN NOT NULL DEFAULT FALSE,
            order_index INT NOT NULL DEFAULT 0,
            created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
            deleted_at TIMESTAMPTZ
        )
    """)
    await conn.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_props_event_name"
        " ON props(event_id, name) WHERE deleted_at IS NULL"
    )
