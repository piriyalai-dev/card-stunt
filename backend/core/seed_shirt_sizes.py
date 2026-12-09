"""Seed ชุดไซส์เสื้อเริ่มต้น (idempotent)

เรียกจาก migration 033 เท่านั้น — **ไม่เรียกทุก startup** เพราะชุดไซส์เป็นข้อมูลที่
ผู้ใช้แก้ไข/ลบได้ ถ้า seed ทุกครั้งที่ไม่มีชุด ระบบจะสร้างชุดที่ถูกลบกลับมาใหม่.
"""
import asyncpg

DEFAULT_SET_NAME = "มาตรฐาน"
DEFAULT_SET_NOTE = "ชุดไซส์เริ่มต้น — แก้ไข/เพิ่มชุดใหม่ได้"
DEFAULT_SIZES = (
    ("S", "36", 0),
    ("M", "38", 1),
    ("L", "40", 2),
    ("XL", "42", 3),
    ("2XL", "44", 4),
    ("3XL", "46", 5),
)


async def ensure_default_shirt_size_set(conn: asyncpg.Connection) -> None:
    """สร้างชุด 'มาตรฐาน' พร้อมไซส์ S–3XL เฉพาะเมื่อยังไม่มีชุดที่ใช้งานอยู่."""
    existing = await conn.fetchval(
        "SELECT 1 FROM shirt_size_sets WHERE deleted_at IS NULL LIMIT 1"
    )
    if existing:
        return

    set_id = await conn.fetchval(
        "INSERT INTO shirt_size_sets (name, note, sort_order)"
        " VALUES ($1, $2, 0) RETURNING id",
        DEFAULT_SET_NAME,
        DEFAULT_SET_NOTE,
    )
    for label, size_value, sort_order in DEFAULT_SIZES:
        await conn.execute(
            "INSERT INTO shirt_sizes (set_id, label, size_value, sort_order)"
            " VALUES ($1, $2, $3, $4)",
            set_id,
            label,
            size_value,
            sort_order,
        )
