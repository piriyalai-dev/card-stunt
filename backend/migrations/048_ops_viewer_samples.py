"""Optional sampled observations of served and browser-rendered code cards."""

from core.ops_log_schema import OPS_VIEWER_SAMPLE_DDL

VERSION = "048_ops_viewer_samples"
DESCRIPTION = "Add bounded viewer card observations"


async def upgrade(conn):
    await conn.execute(OPS_VIEWER_SAMPLE_DDL)
