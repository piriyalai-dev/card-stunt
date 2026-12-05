VERSION = "030_stand_rehearsal"
DESCRIPTION = "Seat equipment, rehearsal cues and independent song releases"


async def upgrade(conn):
    await conn.execute("""
        ALTER TABLE stand.layouts
            ADD COLUMN IF NOT EXISTS equipment JSONB NOT NULL DEFAULT '{"items":{},"seats":{}}',
            ADD COLUMN IF NOT EXISTS equipment_version INT NOT NULL DEFAULT 1;
        ALTER TABLE stand.frames
            ADD COLUMN IF NOT EXISTS instructions JSONB NOT NULL DEFAULT '{}',
            ADD COLUMN IF NOT EXISTS targets JSONB NOT NULL DEFAULT '{}',
            ADD COLUMN IF NOT EXISTS movement_confirmed BOOLEAN NOT NULL DEFAULT TRUE,
            ADD COLUMN IF NOT EXISTS signal_type TEXT NOT NULL DEFAULT 'count';
        ALTER TABLE stand.songs
            ADD COLUMN IF NOT EXISTS release JSONB,
            ADD COLUMN IF NOT EXISTS overview_enabled BOOLEAN NOT NULL DEFAULT FALSE;
    """)
