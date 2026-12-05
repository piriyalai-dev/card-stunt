"""
031 — Stand Studio Timeline, Saved Patterns, Zones Version & Live Conductor metadata.

Additive-only migration (ADR-016, ADR-017, ADR-018, ADR-019):
- ห้ามใช้ CREATE INDEX CONCURRENTLY (core/migrations.py รันใน transaction เดียว)
- ห้าม backfill stand.songs.release.release_id ในไฟล์นี้ (ใช้ post-drain repair ใน scripts/stand_rollout_031.py)
"""

VERSION = "031_stand_studio_timeline"
DESCRIPTION = "Add Stand Studio timeline_meta, count_in_beats, saved_patterns, zones_version, and live_state sync columns"


async def upgrade(conn) -> None:
    await conn.execute("""
        ALTER TABLE stand.songs
            ADD COLUMN IF NOT EXISTS count_in_beats INT NOT NULL DEFAULT 0,
            ADD COLUMN IF NOT EXISTS timeline_meta JSONB NOT NULL DEFAULT '{}'::jsonb;

        ALTER TABLE stand.layouts
            ADD COLUMN IF NOT EXISTS saved_patterns JSONB NOT NULL DEFAULT '[]'::jsonb,
            ADD COLUMN IF NOT EXISTS patterns_version INT NOT NULL DEFAULT 1,
            ADD COLUMN IF NOT EXISTS zones_version INT NOT NULL DEFAULT 1;

        ALTER TABLE stand.live_state
            ADD COLUMN IF NOT EXISTS release_id TEXT,
            ADD COLUMN IF NOT EXISTS mode TEXT NOT NULL DEFAULT 'manual',
            ADD COLUMN IF NOT EXISTS seq BIGINT NOT NULL DEFAULT 0,
            ADD COLUMN IF NOT EXISTS heartbeat_at TIMESTAMPTZ;

        DO $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1
                FROM pg_constraint
                WHERE conname = 'stand_songs_count_in_beats_check'
                  AND conrelid = 'stand.songs'::regclass
            ) THEN
                ALTER TABLE stand.songs
                    ADD CONSTRAINT stand_songs_count_in_beats_check
                    CHECK (count_in_beats BETWEEN 0 AND 64);
            END IF;

            IF NOT EXISTS (
                SELECT 1
                FROM pg_constraint
                WHERE conname = 'stand_live_state_mode_check'
                  AND conrelid = 'stand.live_state'::regclass
            ) THEN
                ALTER TABLE stand.live_state
                    ADD CONSTRAINT stand_live_state_mode_check
                    CHECK (mode IN ('manual', 'hold', 'auto'));
            END IF;
        END $$;
    """)
