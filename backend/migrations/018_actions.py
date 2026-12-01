"""
018 — actions (คลังท่าทาง) สำหรับโหมดแสตนเชียร์

action = คำสั่งท่าทางที่ใช้ซ้ำได้ (ปกติ/ก้ม/ยกสูง/สะบัด/...)
- action_clips จะอ้าง action_id + target (global/zone/individual) ใน Phase ถัดไป (timeline)
- name ไม่ซ้ำใน event · icon = bootstrap-icons · description = คำอธิบายสั้น

⚠️ idempotent
"""
VERSION = "018_actions"
DESCRIPTION = "actions (คลังท่าทาง) สำหรับ cheering"


async def upgrade(conn) -> None:
    await conn.execute("""
        CREATE TABLE IF NOT EXISTS actions (
            id SERIAL PRIMARY KEY,
            event_id INT NOT NULL REFERENCES events(id) ON DELETE CASCADE,
            name TEXT NOT NULL,
            icon TEXT,
            description TEXT,
            order_index INT NOT NULL DEFAULT 0,
            created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
            deleted_at TIMESTAMPTZ
        )
    """)
    await conn.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_actions_event_name"
        " ON actions(event_id, name) WHERE deleted_at IS NULL"
    )
