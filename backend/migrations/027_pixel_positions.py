"""027 — Pixel positions (ตำแหน่ง/ฝ่าย) + position_assignments

- positions = global (ใช้ร่วมทุก event)
- position_assignments = รายงาน (event) · 1 คนมีได้หลายตำแหน่ง
- 'ขึ้นนั่ง' (system_key='seated') derive จาก seat_rosters — ไม่เก็บ assignment
- 'สำรอง' (system_key='reserve') เป็นตำแหน่งพิเศษที่มี assignment จริง + สลับกับคนขึ้นนั่งได้
"""

VERSION = "027_pixel_positions"
DESCRIPTION = "positions + position_assignments + seed ขึ้นนั่ง/สำรอง"


async def upgrade(conn) -> None:
    await conn.execute("""
        CREATE TABLE IF NOT EXISTS positions (
            id SERIAL PRIMARY KEY,
            name TEXT NOT NULL,
            system_key TEXT,
            color TEXT,
            sort_order INT NOT NULL DEFAULT 0,
            note TEXT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
            deleted_at TIMESTAMPTZ
        )
    """)

    await conn.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS uq_positions_system_key
            ON positions (system_key)
            WHERE system_key IS NOT NULL AND deleted_at IS NULL
    """)

    await conn.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS uq_positions_name_active
            ON positions (lower(name))
            WHERE deleted_at IS NULL
    """)

    await conn.execute("""
        CREATE TABLE IF NOT EXISTS position_assignments (
            id SERIAL PRIMARY KEY,
            event_id INT NOT NULL REFERENCES events(id) ON DELETE CASCADE,
            position_id INT NOT NULL REFERENCES positions(id) ON DELETE CASCADE,
            pirivoice_user_id INT NOT NULL,
            student_code TEXT,
            student_name TEXT NOT NULL,
            nickname TEXT,
            classroom TEXT,
            note TEXT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
            deleted_at TIMESTAMPTZ
        )
    """)

    await conn.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS uq_position_assign_active
            ON position_assignments (event_id, position_id, pirivoice_user_id)
            WHERE deleted_at IS NULL
    """)

    await conn.execute("""
        CREATE INDEX IF NOT EXISTS idx_position_assign_event
            ON position_assignments (event_id) WHERE deleted_at IS NULL
    """)

    await conn.execute("""
        CREATE INDEX IF NOT EXISTS idx_position_assign_position
            ON position_assignments (position_id) WHERE deleted_at IS NULL
    """)

    await conn.execute("""
        CREATE INDEX IF NOT EXISTS idx_position_assign_classroom
            ON position_assignments (event_id, classroom) WHERE deleted_at IS NULL
    """)

    # ปลูกตำแหน่งระบบ (idempotent) — ใช้ seeder ตัวเดียวกันกับ init_db/conftest
    from core.seed_positions import ensure_system_positions
    await ensure_system_positions(conn)
