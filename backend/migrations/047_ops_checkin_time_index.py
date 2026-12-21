"""Index for short, bounded windows of committed check-in events."""

VERSION = "047_ops_checkin_time_index"
DESCRIPTION = "Index check-in observations for the ops projection by time"


async def upgrade(conn):
    await conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_checkin_events_created "
        "ON checkin_events(created_at DESC, id DESC)"
    )
