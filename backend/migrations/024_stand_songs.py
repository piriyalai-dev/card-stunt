"""
024 — stand songs layer (props/actions/songs/patterns/frames/tracks/clips/lyrics)

ทุกตาราง qualified `stand.*`; FK ภายใน stand เท่านั้น
"""

VERSION = "024_stand_songs"
DESCRIPTION = "stand catalogs + songs/patterns/frames/tracks/lyrics"


async def upgrade(conn) -> None:
    await conn.execute("""
        CREATE TABLE IF NOT EXISTS stand.props (
            id BIGSERIAL PRIMARY KEY,
            project_id BIGINT NOT NULL REFERENCES stand.projects(id) ON DELETE CASCADE,
            name TEXT NOT NULL,
            short TEXT,
            color_hex TEXT CHECK (color_hex IS NULL OR color_hex ~ '^#[0-9A-Fa-f]{6}$'),
            icon TEXT,
            kind TEXT NOT NULL DEFAULT 'other'
                CHECK (kind IN ('glove','pompom','placard','flag','hand','other')),
            hold_type TEXT NOT NULL DEFAULT 'single'
                CHECK (hold_type IN ('single','pair')),
            is_default BOOLEAN NOT NULL DEFAULT FALSE,
            order_index INT NOT NULL DEFAULT 0,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            deleted_at TIMESTAMPTZ
        )
    """)

    await conn.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS uq_props_project_name
            ON stand.props (project_id, name) WHERE deleted_at IS NULL
    """)

    await conn.execute("""
        CREATE TABLE IF NOT EXISTS stand.actions (
            id BIGSERIAL PRIMARY KEY,
            project_id BIGINT NOT NULL REFERENCES stand.projects(id) ON DELETE CASCADE,
            name TEXT NOT NULL,
            icon TEXT,
            description TEXT,
            order_index INT NOT NULL DEFAULT 0,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            deleted_at TIMESTAMPTZ
        )
    """)

    await conn.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS uq_actions_project_name
            ON stand.actions (project_id, name) WHERE deleted_at IS NULL
    """)

    # songs.layout_id เป็น NULL ได้เฉพาะ kind='choreography'
    # composite FK กัน song อ้าง layout ของ project อื่น
    await conn.execute("""
        CREATE TABLE IF NOT EXISTS stand.songs (
            id BIGSERIAL PRIMARY KEY,
            project_id BIGINT NOT NULL REFERENCES stand.projects(id) ON DELETE CASCADE,
            layout_id BIGINT,
            song_group_id UUID,
            order_index INT NOT NULL DEFAULT 0,
            code TEXT NOT NULL,
            show_code TEXT,
            kind TEXT NOT NULL DEFAULT 'grid_timeline'
                CHECK (kind IN ('grid_timeline','choreography','transition')),
            title TEXT NOT NULL,
            subtitle TEXT,
            status TEXT NOT NULL DEFAULT 'draft'
                CHECK (status IN ('draft','staff','published')),
            bpm INT NOT NULL DEFAULT 180 CHECK (bpm BETWEEN 40 AND 240),
            default_beats INT NOT NULL DEFAULT 16 CHECK (default_beats BETWEEN 1 AND 128),
            time_signature TEXT NOT NULL DEFAULT '4/4',
            slot_mode TEXT NOT NULL DEFAULT 'single'
                CHECK (slot_mode IN ('single','dual')),
            audio_path TEXT,
            video_path TEXT,
            theme_a TEXT,
            theme_b TEXT,
            notes TEXT,
            version INT NOT NULL DEFAULT 1,
            created_by INT REFERENCES public.users(id) ON DELETE SET NULL,
            updated_by INT REFERENCES public.users(id) ON DELETE SET NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            deleted_at TIMESTAMPTZ,
            CONSTRAINT songs_layout_required
                CHECK (kind = 'choreography' OR layout_id IS NOT NULL),
            CONSTRAINT songs_layout_project_fk
                FOREIGN KEY (layout_id, project_id)
                REFERENCES stand.layouts(id, project_id) ON DELETE CASCADE
        )
    """)

    await conn.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS uq_songs_project_code
            ON stand.songs (project_id, code)
    """)

    await conn.execute("""
        CREATE INDEX IF NOT EXISTS idx_songs_project_order
            ON stand.songs (project_id, order_index)
    """)

    await conn.execute("""
        CREATE TABLE IF NOT EXISTS stand.patterns (
            id BIGSERIAL PRIMARY KEY,
            project_id BIGINT NOT NULL REFERENCES stand.projects(id) ON DELETE CASCADE,
            code TEXT,
            name TEXT NOT NULL,
            slot_mode TEXT NOT NULL DEFAULT 'single'
                CHECK (slot_mode IN ('single','dual')),
            rows INT NOT NULL,
            cols INT NOT NULL,
            grid_data JSONB,
            grid_l JSONB,
            grid_r JSONB,
            content_hash TEXT NOT NULL,
            notes TEXT,
            created_by INT REFERENCES public.users(id) ON DELETE SET NULL,
            updated_by INT REFERENCES public.users(id) ON DELETE SET NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            deleted_at TIMESTAMPTZ,
            CONSTRAINT patterns_single_grid CHECK (
                slot_mode <> 'single'
                OR (grid_data IS NOT NULL AND jsonb_array_length(grid_data) = rows * cols)
            ),
            CONSTRAINT patterns_dual_grid CHECK (
                slot_mode <> 'dual'
                OR (
                    grid_l IS NOT NULL AND grid_r IS NOT NULL
                    AND jsonb_array_length(grid_l) = rows * cols
                    AND jsonb_array_length(grid_r) = rows * cols
                )
            )
        )
    """)

    await conn.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS uq_patterns_project_code
            ON stand.patterns (project_id, code)
            WHERE code IS NOT NULL AND deleted_at IS NULL
    """)

    await conn.execute("""
        CREATE INDEX IF NOT EXISTS idx_patterns_hash
            ON stand.patterns (project_id, content_hash)
    """)

    # frame ใช้ pattern หรือ grid ของตัวเอง อย่างใดอย่างหนึ่ง
    await conn.execute("""
        CREATE TABLE IF NOT EXISTS stand.frames (
            id BIGSERIAL PRIMARY KEY,
            song_id BIGINT NOT NULL REFERENCES stand.songs(id) ON DELETE CASCADE,
            order_index INT NOT NULL DEFAULT 0,
            code TEXT,
            name TEXT,
            cue TEXT,
            insight TEXT,
            beats INT CHECK (beats BETWEEN 1 AND 128),
            lyric_line INT,
            lyric_highlight TEXT,
            pattern_id BIGINT REFERENCES stand.patterns(id) ON DELETE RESTRICT,
            grid_data JSONB,
            grid_l JSONB,
            grid_r JSONB,
            grid_hash TEXT,
            notes TEXT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            deleted_at TIMESTAMPTZ,
            CONSTRAINT frames_pattern_exclusive CHECK (
                pattern_id IS NULL
                OR (grid_data IS NULL AND grid_l IS NULL AND grid_r IS NULL)
            )
        )
    """)

    await conn.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS uq_frames_song_code
            ON stand.frames (song_id, code)
            WHERE code IS NOT NULL AND deleted_at IS NULL
    """)

    await conn.execute("""
        CREATE INDEX IF NOT EXISTS idx_frames_song_order
            ON stand.frames (song_id, order_index)
    """)

    await conn.execute("""
        CREATE INDEX IF NOT EXISTS idx_frames_pattern
            ON stand.frames (pattern_id) WHERE pattern_id IS NOT NULL
    """)

    await conn.execute("""
        CREATE TABLE IF NOT EXISTS stand.action_tracks (
            id BIGSERIAL PRIMARY KEY,
            song_id BIGINT NOT NULL REFERENCES stand.songs(id) ON DELETE CASCADE,
            name TEXT NOT NULL,
            order_index INT NOT NULL DEFAULT 0,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
    """)

    await conn.execute("""
        CREATE INDEX IF NOT EXISTS idx_tracks_song_order
            ON stand.action_tracks (song_id, order_index)
    """)

    await conn.execute("""
        CREATE TABLE IF NOT EXISTS stand.action_clips (
            id BIGSERIAL PRIMARY KEY,
            track_id BIGINT NOT NULL REFERENCES stand.action_tracks(id) ON DELETE CASCADE,
            action_id BIGINT NOT NULL REFERENCES stand.actions(id) ON DELETE RESTRICT,
            target_type TEXT NOT NULL DEFAULT 'global'
                CHECK (target_type IN ('global','zone','individual')),
            target JSONB NOT NULL DEFAULT '{}'::jsonb,
            start_ms INT NOT NULL CHECK (start_ms >= 0),
            duration_ms INT NOT NULL CHECK (duration_ms > 0),
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
    """)

    await conn.execute("""
        CREATE INDEX IF NOT EXISTS idx_clips_track_start
            ON stand.action_clips (track_id, start_ms)
    """)

    await conn.execute("""
        CREATE TABLE IF NOT EXISTS stand.lyric_lines (
            id BIGSERIAL PRIMARY KEY,
            song_id BIGINT NOT NULL REFERENCES stand.songs(id) ON DELETE CASCADE,
            line_no INT NOT NULL CHECK (line_no >= 1),
            text TEXT NOT NULL DEFAULT '',
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            UNIQUE (song_id, line_no)
        )
    """)

    await conn.execute("""
        CREATE TABLE IF NOT EXISTS stand.lyric_clips (
            id BIGSERIAL PRIMARY KEY,
            song_id BIGINT NOT NULL REFERENCES stand.songs(id) ON DELETE CASCADE,
            start_ms INT NOT NULL CHECK (start_ms >= 0),
            duration_ms INT NOT NULL CHECK (duration_ms >= 0),
            text TEXT NOT NULL DEFAULT '',
            kind TEXT NOT NULL DEFAULT 'lyric'
                CHECK (kind IN ('lyric','count','drum_cue')),
            order_index INT NOT NULL DEFAULT 0,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
    """)

    await conn.execute("""
        CREATE INDEX IF NOT EXISTS idx_lyric_clips_song_start
            ON stand.lyric_clips (song_id, start_ms)
    """)
