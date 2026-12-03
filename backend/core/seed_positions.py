"""System positions seed — 'ขึ้นนั่ง' (derive จากที่นั่ง) + 'สำรอง' (ตำแหน่งพิเศษ)

idempotent: เรียกจาก migration 027 · init_db (หลัง run_migrations) ·
และ tests/conftest.py::clean_database (หลัง TRUNCATE — กันเทสต์ order-dependent)
"""
import asyncpg

# (name, system_key, sort_order)
SYSTEM_POSITIONS = (
    ("ขึ้นนั่ง", "seated", 0),
    ("สำรอง", "reserve", 1),
)


async def ensure_system_positions(conn: asyncpg.Connection) -> None:
    """ปลูกตำแหน่งระบบที่ยังไม่มี (ไม่ทับของเดิม)"""
    for name, system_key, sort_order in SYSTEM_POSITIONS:
        await conn.execute(
            """
            INSERT INTO positions (name, system_key, sort_order)
            SELECT $1, $2, $3
            WHERE NOT EXISTS (
                SELECT 1 FROM positions
                WHERE system_key = $2 AND deleted_at IS NULL
            )
            """,
            name, system_key, sort_order,
        )
