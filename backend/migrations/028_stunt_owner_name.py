VERSION = "028_stunt_owner_name"
DESCRIPTION = "stunts.owner_name (เจ้าของภาพ/ผู้ออกแบบ)"


async def upgrade(conn) -> None:
    await conn.execute("ALTER TABLE stunts ADD COLUMN IF NOT EXISTS owner_name TEXT")
