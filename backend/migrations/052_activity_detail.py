"""Store rendered human-readable action summary for activity events."""
VERSION = "052_activity_detail"
DESCRIPTION = "Add human-readable summary to activity history"


async def upgrade(conn):
    await conn.execute(
        "ALTER TABLE ops_activity_events ADD COLUMN IF NOT EXISTS summary VARCHAR(400)"
    )
