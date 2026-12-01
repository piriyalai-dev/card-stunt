"""
019 — cheering timeline data model: frames + action_tracks + action_clips + lyric_clips

- frames: เฟรมสี/อุปกรณ์ต่อ section (grid_data single / grid_l+grid_r dual) + beats/lyric
- action_tracks → action_clips (ท่าทาง + target global/zone/individual + เวลา ms)
- lyric_clips: ซับ/จังหวะนับ/คิวกลอง ต่อ section

⚠️ idempotent
"""
VERSION = "019_cheering_timeline"
DESCRIPTION = "frames + action_tracks + action_clips + lyric_clips (cheering timeline)"


async def upgrade(conn) -> None:
    await conn.execute("""
        CREATE TABLE IF NOT EXISTS frames (
            id SERIAL PRIMARY KEY,
            section_id INT NOT NULL REFERENCES sections(id) ON DELETE CASCADE,
            order_index INT NOT NULL DEFAULT 0,
            code TEXT,
            name TEXT,
            cue TEXT,
            insight TEXT,
            beats INT CHECK (beats IS NULL OR (beats BETWEEN 1 AND 128)),
            lyric_line INT,
            lyric_highlight TEXT,
            grid_data JSONB,
            grid_l JSONB,
            grid_r JSONB,
            notes TEXT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
            deleted_at TIMESTAMPTZ
        )
    """)
    await conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_frames_section ON frames(section_id) WHERE deleted_at IS NULL"
    )

    await conn.execute("""
        CREATE TABLE IF NOT EXISTS action_tracks (
            id SERIAL PRIMARY KEY,
            section_id INT NOT NULL REFERENCES sections(id) ON DELETE CASCADE,
            name TEXT NOT NULL,
            order_index INT NOT NULL DEFAULT 0,
            created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
    """)

    await conn.execute("""
        CREATE TABLE IF NOT EXISTS action_clips (
            id SERIAL PRIMARY KEY,
            track_id INT NOT NULL REFERENCES action_tracks(id) ON DELETE CASCADE,
            action_id INT NOT NULL REFERENCES actions(id) ON DELETE CASCADE,
            target_type TEXT NOT NULL DEFAULT 'global'
                CHECK (target_type IN ('global','zone','individual')),
            target JSONB NOT NULL DEFAULT '{}',
            start_ms INT NOT NULL DEFAULT 0 CHECK (start_ms >= 0),
            duration_ms INT NOT NULL DEFAULT 1000 CHECK (duration_ms > 0),
            created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
    """)
    await conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_action_clips_track ON action_clips(track_id)"
    )

    await conn.execute("""
        CREATE TABLE IF NOT EXISTS lyric_clips (
            id SERIAL PRIMARY KEY,
            section_id INT NOT NULL REFERENCES sections(id) ON DELETE CASCADE,
            start_ms INT NOT NULL DEFAULT 0 CHECK (start_ms >= 0),
            duration_ms INT NOT NULL DEFAULT 0 CHECK (duration_ms >= 0),
            text TEXT NOT NULL DEFAULT '',
            kind TEXT NOT NULL DEFAULT 'lyric'
                CHECK (kind IN ('lyric','count','drum_cue')),
            order_index INT NOT NULL DEFAULT 0,
            created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
    """)
    await conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_lyric_clips_section ON lyric_clips(section_id)"
    )
