"""Create the 30-day activity history."""
from core.ops_activity_schema import OPS_ACTIVITY_DDL

VERSION = "051_activity_history"
DESCRIPTION = "Metadata-only activity history"


async def upgrade(conn):
    await conn.execute(OPS_ACTIVITY_DDL)
