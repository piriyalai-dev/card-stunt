"""Persist the current room's student number on the check-in snapshot."""

VERSION = "049_checkin_student_no"
DESCRIPTION = "Store classroom student numbers independently of seat order"


async def upgrade(conn) -> None:
    await conn.execute("ALTER TABLE checkin_people ADD COLUMN IF NOT EXISTS student_no INT")
