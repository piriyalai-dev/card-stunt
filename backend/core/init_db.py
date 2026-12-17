import asyncio
import logging
import os
import sys

import asyncpg

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.config import settings

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")
logger = logging.getLogger("API_INIT_DB")


async def init_db(pool: asyncpg.Pool):
    """สร้างตารางหลักทั้งหมด + รัน migrations — เรียกจาก main.py (startup) และ run_setup (CLI).

    ลำดับ DDL เรียงตาม FK: users → events → stands → palettes → palette_colors
    → stunts → stunt_revisions → seat_rosters → export_jobs → audit_logs → live_queue

    ⚠️ source of truth = ไฟล์นี้ · behavior/trigger อยู่ที่ migration เท่านั้น (กฎ backend.md)
    """
    async with pool.acquire() as conn:
        async with conn.transaction():
            # 🔒 advisory lock ตัวเดียวกับ migration runner — กัน replica หลายตัว CREATE TABLE พร้อมกัน
            # ตอนบูตครั้งแรกของ schema ใหม่ (backend replicas=2)
            await conn.execute(
                "SELECT pg_advisory_xact_lock(hashtext('pixelstand_schema_migrations'))"
            )
            # ── 1. users ────────────────────────────────────────────
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS users (
                    id SERIAL PRIMARY KEY,
                    username VARCHAR(100) UNIQUE NOT NULL,
                    display_name TEXT,
                    role TEXT NOT NULL DEFAULT 'student' CHECK (role IN ('admin','designer','staff','student')),
                    must_change_password BOOLEAN NOT NULL DEFAULT FALSE,
                    token_version INT NOT NULL DEFAULT 0,
                    pirivoice_user_id INT UNIQUE NOT NULL,
                    student_code VARCHAR(32),
                    classroom TEXT,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    deleted_at TIMESTAMPTZ
                );
            """)

            # ── 2. events ───────────────────────────────────────────
            #   version = bump ทุก mutation ของ subtree (ขับ cache/ETag)
            #   live_stunt_id ตั้งใจ **ไม่มี FK** (circular กับ stunts) — service validate
            #   palette_a_id/b_id ประกาศเป็น INT เปล่า (ไม่ inline FK) — เพราะ events ถูกสร้าง
            #   ก่อน palettes; FK ตัวจริงเติมที่ migration 006 แบบ guarded
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS events (
                    id SERIAL PRIMARY KEY,
                    slug TEXT NOT NULL CHECK (slug ~ '^[a-z0-9][a-z0-9-]{0,79}$'),
                    name TEXT NOT NULL,
                    description TEXT,
                    event_date DATE,
                    status TEXT NOT NULL DEFAULT 'draft' CHECK (status IN ('draft','active','archived')),
                    project_mode TEXT NOT NULL DEFAULT 'card_stunt' CHECK (project_mode IN ('card_stunt','cheering_stand')),
                    version INT NOT NULL DEFAULT 1,
                    published_version INT NOT NULL DEFAULT 0,
                    published_at TIMESTAMPTZ,
                    public_access_enabled BOOLEAN NOT NULL DEFAULT FALSE,
                    watermark_enabled BOOLEAN NOT NULL DEFAULT TRUE,
                    viewer_locked BOOLEAN NOT NULL DEFAULT FALSE,
                    viewer_access_start TIMESTAMPTZ,
                    viewer_access_end TIMESTAMPTZ,
                    showcase_enabled BOOLEAN NOT NULL DEFAULT FALSE,
                    palette_a_id INT,
                    palette_b_id INT,
                    live_stunt_id INT,
                    live_is_active BOOLEAN NOT NULL DEFAULT FALSE,
                    live_viewer_locked BOOLEAN NOT NULL DEFAULT FALSE,
                    live_seq BIGINT NOT NULL DEFAULT 0,
                    field_state TEXT NOT NULL DEFAULT 'legacy' CHECK (field_state IN ('legacy','unknown','closed','open')),
                    field_revision BIGINT NOT NULL DEFAULT 0 CHECK (field_revision >= 0),
                    field_release_id UUID,
                    field_queue_revision BIGINT NOT NULL DEFAULT 0 CHECK (field_queue_revision >= 0),
                    live_updated_at TIMESTAMPTZ,
                    live_updated_by INT REFERENCES users(id) ON DELETE SET NULL,
                    created_by INT REFERENCES users(id) ON DELETE SET NULL,
                    updated_by INT REFERENCES users(id) ON DELETE SET NULL,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    deleted_at TIMESTAMPTZ
                );
            """)

            await conn.execute("""
                CREATE TABLE IF NOT EXISTS field_grants (
                    id BIGSERIAL PRIMARY KEY,
                    event_id INT NOT NULL REFERENCES events(id),
                    user_id INT NOT NULL REFERENCES users(id),
                    scope TEXT NOT NULL CHECK (scope = 'conductor'),
                    expires_at TIMESTAMPTZ,
                    revoked_at TIMESTAMPTZ,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
                    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
                    deleted_at TIMESTAMPTZ
                );
                CREATE UNIQUE INDEX IF NOT EXISTS uq_field_grant_active
                    ON field_grants(event_id,user_id,scope) WHERE revoked_at IS NULL AND deleted_at IS NULL;

                CREATE TABLE IF NOT EXISTS field_runs (
                    run_id UUID PRIMARY KEY,
                    event_id INT NOT NULL REFERENCES events(id),
                    conductor_id INT NOT NULL REFERENCES users(id),
                    release_id UUID NOT NULL,
                    published_version INT NOT NULL CHECK (published_version > 0),
                    queue_revision BIGINT NOT NULL CHECK (queue_revision >= 0),
                    revision BIGINT NOT NULL CHECK (revision > 0),
                    start_request_id UUID NOT NULL,
                    end_request_id UUID,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
                    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
                    ended_at TIMESTAMPTZ,
                    deleted_at TIMESTAMPTZ,
                    UNIQUE(event_id,run_id),
                    UNIQUE(event_id,start_request_id),
                    UNIQUE(event_id,end_request_id),
                    CHECK ((ended_at IS NULL) = (end_request_id IS NULL))
                );
                CREATE UNIQUE INDEX IF NOT EXISTS uq_field_run_open ON field_runs(event_id)
                    WHERE ended_at IS NULL AND deleted_at IS NULL;

                CREATE TABLE IF NOT EXISTS release_manifests (
                    release_id UUID PRIMARY KEY,
                    event_id INT NOT NULL REFERENCES events(id),
                    published_version INT NOT NULL CHECK (published_version > 0),
                    content_hash TEXT NOT NULL CHECK (content_hash ~ '^[0-9a-f]{64}$'),
                    items JSONB NOT NULL CHECK (jsonb_typeof(items) = 'array'),
                    queue JSONB NOT NULL DEFAULT '[]'::jsonb CHECK (jsonb_typeof(queue) = 'array'),
                    settings JSONB NOT NULL DEFAULT '{}'::jsonb CHECK (jsonb_typeof(settings) = 'object'),
                    stand_geometry_hash TEXT NOT NULL CHECK (stand_geometry_hash ~ '^[0-9a-f]{64}$'),
                    palette_hash TEXT NOT NULL CHECK (palette_hash ~ '^[0-9a-f]{64}$'),
                    request_id UUID,
                    review_revision TEXT,
                    created_by INT REFERENCES users(id) ON DELETE SET NULL,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
                    UNIQUE (event_id, release_id)
                );
                CREATE INDEX IF NOT EXISTS idx_release_manifests_event_latest
                    ON release_manifests(event_id, published_version DESC, created_at DESC);
                CREATE UNIQUE INDEX IF NOT EXISTS uq_release_manifest_request
                    ON release_manifests(event_id, request_id) WHERE request_id IS NOT NULL;
            """)

            # ── 3. stands ───────────────────────────────────────────
            #   UNIQUE(id, event_id) เป็น target ของ composite FK จาก stunts/rosters
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS stands (
                    id SERIAL PRIMARY KEY,
                    event_id INT NOT NULL REFERENCES events(id) ON DELETE CASCADE,
                    name TEXT NOT NULL,
                    rows INT NOT NULL CHECK (rows > 0),
                    cols INT NOT NULL CHECK (cols > 0),
                    sub_rows INT NOT NULL DEFAULT 5 CHECK (sub_rows BETWEEN 1 AND 16),
                    sub_cols INT NOT NULL DEFAULT 5 CHECK (sub_cols BETWEEN 1 AND 16),
                    seat_aspect_ratio DOUBLE PRECISION NOT NULL DEFAULT 1.0 CHECK (seat_aspect_ratio BETWEEN 0.4 AND 2.5),
                    row_direction TEXT NOT NULL DEFAULT 'bottom_to_top' CHECK (row_direction IN ('bottom_to_top','top_to_bottom')),
                    col_direction TEXT NOT NULL DEFAULT 'left_to_right' CHECK (col_direction IN ('left_to_right','right_to_left')),
                    row_label_style TEXT NOT NULL DEFAULT 'alpha' CHECK (row_label_style IN ('numeric','alpha')),
                    col_label_style TEXT NOT NULL DEFAULT 'numeric' CHECK (col_label_style IN ('numeric','alpha')),
                    row_label_prefix TEXT NOT NULL DEFAULT '',
                    col_label_prefix TEXT NOT NULL DEFAULT '',
                    blocked_seats JSONB NOT NULL DEFAULT '[]',
                    zones JSONB NOT NULL DEFAULT '[]',
                    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    deleted_at TIMESTAMPTZ,
                    CONSTRAINT uq_stands_id_event UNIQUE (id, event_id)
                );
            """)

            # ── 4. palettes ─────────────────────────────────────────
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS palettes (
                    id SERIAL PRIMARY KEY,
                    event_id INT REFERENCES events(id) ON DELETE CASCADE,
                    name TEXT NOT NULL,
                    description TEXT,
                    is_default BOOLEAN NOT NULL DEFAULT FALSE,
                    created_by INT REFERENCES users(id) ON DELETE SET NULL,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    deleted_at TIMESTAMPTZ
                );
            """)

            # ── 5. palette_colors ───────────────────────────────────
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS palette_colors (
                    id SERIAL PRIMARY KEY,
                    palette_id INT NOT NULL REFERENCES palettes(id) ON DELETE CASCADE,
                    code TEXT NOT NULL,
                    name_th TEXT NOT NULL,
                    hex TEXT NOT NULL CHECK (hex ~ '^#[0-9A-Fa-f]{6}$'),
                    text_color TEXT NOT NULL DEFAULT '#FFFFFF' CHECK (text_color ~ '^#[0-9A-Fa-f]{6}$'),
                    order_index INT NOT NULL DEFAULT 0,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    deleted_at TIMESTAMPTZ
                );
            """)

            # ── 6. stunts (1 ภาพ = 1 ฉาก + side A/B) ──
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS stunts (
                    id SERIAL PRIMARY KEY,
                    event_id INT NOT NULL,
                    stand_id INT NOT NULL,
                    side TEXT NOT NULL DEFAULT 'A' CHECK (side IN ('A','B')),
                    code TEXT NOT NULL,
                    title TEXT NOT NULL,
                    owner_name TEXT,
                    section TEXT,
                    notes TEXT,
                    order_index INT NOT NULL DEFAULT 0,
                    status TEXT NOT NULL DEFAULT 'draft' CHECK (status IN ('draft','ready','published')),
                    is_main BOOLEAN NOT NULL DEFAULT FALSE,
                    grid_width INT NOT NULL,
                    grid_height INT NOT NULL,
                    grid_data JSONB,
                    reference_image_path TEXT,
                    reference_transform JSONB,
                    thumbnail_path TEXT,
                    created_by INT REFERENCES users(id) ON DELETE SET NULL,
                    updated_by INT REFERENCES users(id) ON DELETE SET NULL,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    deleted_at TIMESTAMPTZ,
                    CONSTRAINT fk_stunts_stand_event FOREIGN KEY (stand_id, event_id)
                        REFERENCES stands(id, event_id) ON DELETE CASCADE
                );
            """)

            # ── 7. stunt_revisions ──────────────────────────────────
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS stunt_revisions (
                    id BIGSERIAL PRIMARY KEY,
                    stunt_id INT NOT NULL REFERENCES stunts(id) ON DELETE CASCADE,
                    revision_no INT NOT NULL CHECK (revision_no > 0),
                    grid_width INT NOT NULL,
                    grid_height INT NOT NULL,
                    grid_data JSONB,
                    note TEXT,
                    created_by INT REFERENCES users(id) ON DELETE SET NULL,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
            """)

            # ── 8. seat_rosters ─────────────────────────────────────
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS seat_rosters (
                    id SERIAL PRIMARY KEY,
                    event_id INT NOT NULL,
                    stand_id INT NOT NULL,
                    row_index INT NOT NULL CHECK (row_index >= 0),
                    col_index INT NOT NULL CHECK (col_index >= 0),
                    row_label TEXT,
                    seat_label TEXT,
                    student_code TEXT,
                    student_name TEXT NOT NULL,
                    pirivoice_user_id INT,
                    classroom TEXT,
                    note TEXT,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    deleted_at TIMESTAMPTZ,
                    CONSTRAINT fk_rosters_stand_event FOREIGN KEY (stand_id, event_id)
                        REFERENCES stands(id, event_id) ON DELETE CASCADE
                );
            """)

            # ── 9. export_jobs (ARQ/file generation = Phase 5) ─────
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS export_jobs (
                    id SERIAL PRIMARY KEY,
                    event_id INT NOT NULL REFERENCES events(id) ON DELETE CASCADE,
                    stand_id INT REFERENCES stands(id) ON DELETE SET NULL,
                    format TEXT NOT NULL CHECK (format IN ('pdf','csv','zip','sheet')),
                    scope TEXT NOT NULL DEFAULT 'event',
                    pdf_color_mode TEXT NOT NULL DEFAULT 'color'
                        CHECK (pdf_color_mode = 'color' OR (format = 'pdf' AND pdf_color_mode = 'monochrome')),
                    status TEXT NOT NULL DEFAULT 'queued' CHECK (status IN ('queued','running','done','failed')),
                    file_path TEXT,
                    error TEXT,
                    requested_by INT REFERENCES users(id) ON DELETE SET NULL,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    completed_at TIMESTAMPTZ,
                    deleted_at TIMESTAMPTZ
                );
            """)

            # ── 10. audit_logs (ทุกคอลัมน์ NOT NULL, no FK) ─────────
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS audit_logs (
                    id BIGSERIAL PRIMARY KEY,
                    trace_id VARCHAR(64) NOT NULL DEFAULT '-',
                    user_id INT NOT NULL DEFAULT -1,
                    actor_identifier VARCHAR(100) NOT NULL DEFAULT '-',
                    client_source VARCHAR(20) NOT NULL DEFAULT '-',
                    service_name VARCHAR(50) NOT NULL DEFAULT '-',
                    action VARCHAR(50) NOT NULL DEFAULT '-',
                    entity_type VARCHAR(50) NOT NULL DEFAULT '-',
                    entity_id VARCHAR(50) NOT NULL DEFAULT '-',
                    status VARCHAR(20) NOT NULL DEFAULT 'success' CHECK (status IN ('success','error','partial')),
                    error_detail TEXT NOT NULL DEFAULT '-',
                    old_values JSONB NOT NULL DEFAULT '{}',
                    new_values JSONB NOT NULL DEFAULT '{}',
                    endpoint_or_command TEXT NOT NULL DEFAULT '-',
                    ip_address VARCHAR(45) NOT NULL DEFAULT '-',
                    user_agent TEXT NOT NULL DEFAULT '-',
                    execution_time_ms INT NOT NULL DEFAULT 0,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
            """)

            # ── 11. live_queue (คิวแสดง — แยกจาก order_index ของคลังฉาก) ──
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS live_queue (
                    id BIGSERIAL PRIMARY KEY,
                    event_id INT NOT NULL REFERENCES events(id) ON DELETE CASCADE,
                    position INT NOT NULL,
                    stunt_id INT NOT NULL REFERENCES stunts(id) ON DELETE CASCADE,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    CONSTRAINT uq_live_queue_event_position UNIQUE (event_id, position),
                    CONSTRAINT uq_live_queue_event_stunt UNIQUE (event_id, stunt_id)
                );
            """)

            # ── 12. sections (ใบเพลง — เฉพาะโหมด cheering_stand) ──
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS sections (
                    id SERIAL PRIMARY KEY,
                    event_id INT NOT NULL,
                    stand_id INT NOT NULL,
                    order_index INT NOT NULL DEFAULT 0,
                    kind TEXT NOT NULL DEFAULT 'grid_timeline'
                        CHECK (kind IN ('grid_timeline','choreography','transition')),
                    code TEXT NOT NULL,
                    title TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'draft'
                        CHECK (status IN ('draft','staff','published')),
                    bpm INT NOT NULL DEFAULT 180 CHECK (bpm BETWEEN 40 AND 240),
                    default_beats INT NOT NULL DEFAULT 16 CHECK (default_beats BETWEEN 1 AND 128),
                    time_signature TEXT NOT NULL DEFAULT '4/4',
                    slot_mode TEXT NOT NULL DEFAULT 'single' CHECK (slot_mode IN ('single','dual')),
                    audio_path TEXT,
                    notes TEXT,
                    created_by INT REFERENCES users(id) ON DELETE SET NULL,
                    updated_by INT REFERENCES users(id) ON DELETE SET NULL,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    deleted_at TIMESTAMPTZ,
                    CONSTRAINT fk_sections_stand_event FOREIGN KEY (stand_id, event_id)
                        REFERENCES stands(id, event_id) ON DELETE CASCADE
                );
            """)

            # ── 13. props (คลังอุปกรณ์ — เฉพาะโหมด cheering ใช้งานจริง) ──
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS props (
                    id SERIAL PRIMARY KEY,
                    event_id INT NOT NULL REFERENCES events(id) ON DELETE CASCADE,
                    name TEXT NOT NULL,
                    short TEXT,
                    color_hex TEXT CHECK (color_hex IS NULL OR color_hex ~ '^#[0-9A-Fa-f]{6}$'),
                    icon TEXT,
                    kind TEXT NOT NULL DEFAULT 'other'
                        CHECK (kind IN ('glove','pompom','placard','flag','hand','other')),
                    is_default BOOLEAN NOT NULL DEFAULT FALSE,
                    order_index INT NOT NULL DEFAULT 0,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    deleted_at TIMESTAMPTZ
                );
            """)

            # ── 14. actions (คลังท่าทาง — cheering) ──
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS actions (
                    id SERIAL PRIMARY KEY,
                    event_id INT NOT NULL REFERENCES events(id) ON DELETE CASCADE,
                    name TEXT NOT NULL,
                    icon TEXT,
                    description TEXT,
                    order_index INT NOT NULL DEFAULT 0,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    deleted_at TIMESTAMPTZ
                );
            """)

            # ── 15. frames + action_tracks/action_clips + lyric_clips (cheering timeline) ──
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
                );
            """)
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS action_tracks (
                    id SERIAL PRIMARY KEY,
                    section_id INT NOT NULL REFERENCES sections(id) ON DELETE CASCADE,
                    name TEXT NOT NULL,
                    order_index INT NOT NULL DEFAULT 0,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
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
                );
            """)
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
                );
            """)

            # ── 16. cheering_live (สถานะคุมซ้อม cheering) ──
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS cheering_live (
                    event_id INT PRIMARY KEY REFERENCES events(id) ON DELETE CASCADE,
                    section_id INT REFERENCES sections(id) ON DELETE SET NULL,
                    frame_index INT NOT NULL DEFAULT 0,
                    is_active BOOLEAN NOT NULL DEFAULT FALSE,
                    updated_by INT REFERENCES users(id) ON DELETE SET NULL,
                    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
            """)

            # ── 17. positions (ตำแหน่ง/ฝ่าย — global ใช้ร่วมทุก event) ──
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS positions (
                    id SERIAL PRIMARY KEY,
                    name TEXT NOT NULL,
                    system_key TEXT,
                    color TEXT,
                    sort_order INT NOT NULL DEFAULT 0,
                    note TEXT,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    deleted_at TIMESTAMPTZ
                );
            """)
            await conn.execute("""
                CREATE UNIQUE INDEX IF NOT EXISTS uq_positions_system_key
                    ON positions (system_key)
                    WHERE system_key IS NOT NULL AND deleted_at IS NULL;
            """)
            await conn.execute("""
                CREATE UNIQUE INDEX IF NOT EXISTS uq_positions_name_active
                    ON positions (lower(name))
                    WHERE deleted_at IS NULL;
            """)

            # ── 18. position_assignments (รายงาน — 1 คนมีได้หลายตำแหน่ง) ──
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS position_assignments (
                    id SERIAL PRIMARY KEY,
                    event_id INT NOT NULL REFERENCES events(id) ON DELETE CASCADE,
                    position_id INT NOT NULL REFERENCES positions(id) ON DELETE CASCADE,
                    pirivoice_user_id INT NOT NULL,
                    student_code TEXT,
                    student_name TEXT NOT NULL,
                    nickname TEXT,
                    classroom TEXT,
                    note TEXT,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    deleted_at TIMESTAMPTZ
                );
            """)
            await conn.execute("""
                CREATE UNIQUE INDEX IF NOT EXISTS uq_position_assign_active
                    ON position_assignments (event_id, position_id, pirivoice_user_id)
                    WHERE deleted_at IS NULL;
            """)
            await conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_position_assign_event
                    ON position_assignments (event_id) WHERE deleted_at IS NULL;
            """)
            await conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_position_assign_position
                    ON position_assignments (position_id) WHERE deleted_at IS NULL;
            """)
            await conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_position_assign_classroom
                    ON position_assignments (event_id, classroom) WHERE deleted_at IS NULL;
            """)

            # ── 19. shirt_size_sets (ชุดไซส์เสื้อ — global หลายชุดตามร้าน) ──
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS shirt_size_sets (
                    id SERIAL PRIMARY KEY,
                    name TEXT NOT NULL,
                    note TEXT,
                    sort_order INT NOT NULL DEFAULT 0,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    deleted_at TIMESTAMPTZ
                );
            """)
            await conn.execute("""
                CREATE UNIQUE INDEX IF NOT EXISTS uq_shirt_size_sets_name_active
                    ON shirt_size_sets (lower(name))
                    WHERE deleted_at IS NULL;
            """)

            # ── 20. shirt_sizes (ไซส์ในแต่ละชุด: label + เบอร์) ─────
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS shirt_sizes (
                    id SERIAL PRIMARY KEY,
                    set_id INT NOT NULL REFERENCES shirt_size_sets(id),
                    label TEXT NOT NULL,
                    size_value TEXT,
                    sort_order INT NOT NULL DEFAULT 0,
                    note TEXT,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    deleted_at TIMESTAMPTZ
                );
            """)
            await conn.execute("""
                CREATE UNIQUE INDEX IF NOT EXISTS uq_shirt_sizes_label_active
                    ON shirt_sizes (set_id, lower(label))
                    WHERE deleted_at IS NULL;
            """)
            await conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_shirt_sizes_set
                    ON shirt_sizes (set_id) WHERE deleted_at IS NULL;
            """)

            # ── 21. event_shirt_settings (ชุดไซส์ที่ event เลือกใช้) ──
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS event_shirt_settings (
                    event_id INT PRIMARY KEY REFERENCES events(id) ON DELETE CASCADE,
                    set_id INT NOT NULL REFERENCES shirt_size_sets(id),
                    updated_by INT REFERENCES users(id) ON DELETE SET NULL,
                    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
            """)

            # ── 22. student_shirt_sizes (ไซส์รายคนราย event) ────────
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS student_shirt_sizes (
                    id SERIAL PRIMARY KEY,
                    event_id INT NOT NULL REFERENCES events(id) ON DELETE CASCADE,
                    pirivoice_user_id INT,
                    student_code TEXT,
                    student_name TEXT NOT NULL,
                    classroom TEXT,
                    size_id INT NOT NULL REFERENCES shirt_sizes(id),
                    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    deleted_at TIMESTAMPTZ,
                    CHECK (
                        pirivoice_user_id IS NOT NULL
                        OR (student_code IS NOT NULL AND student_code <> '')
                    )
                );
            """)
            await conn.execute("""
                CREATE UNIQUE INDEX IF NOT EXISTS uq_student_shirt_size_user
                    ON student_shirt_sizes (event_id, pirivoice_user_id)
                    WHERE deleted_at IS NULL AND pirivoice_user_id IS NOT NULL;
            """)
            await conn.execute("""
                CREATE UNIQUE INDEX IF NOT EXISTS uq_student_shirt_size_code
                    ON student_shirt_sizes (event_id, student_code)
                    WHERE deleted_at IS NULL AND student_code IS NOT NULL;
            """)
            await conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_student_shirt_size_event
                    ON student_shirt_sizes (event_id) WHERE deleted_at IS NULL;
            """)

            # ── 23. เช็กชื่อกิจกรรมแปรอักษร ──────────────────────────
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS attendance_rounds (
                    id SERIAL PRIMARY KEY,
                    event_id INT NOT NULL REFERENCES events(id) ON DELETE CASCADE,
                    started_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
                    ended_at TIMESTAMPTZ,
                    stands JSONB NOT NULL,
                    deleted_at TIMESTAMPTZ,
                    CHECK (ended_at IS NULL OR ended_at >= started_at)
                );
                CREATE UNIQUE INDEX IF NOT EXISTS uq_attendance_round_active
                    ON attendance_rounds(event_id)
                    WHERE ended_at IS NULL AND deleted_at IS NULL;
                CREATE INDEX IF NOT EXISTS ix_attendance_round_history
                    ON attendance_rounds(event_id, id DESC) WHERE deleted_at IS NULL;

                CREATE TABLE IF NOT EXISTS attendance_members (
                    round_id INT NOT NULL REFERENCES attendance_rounds(id) ON DELETE CASCADE,
                    roster_id INT NOT NULL,
                    identity TEXT,
                    stand_id INT NOT NULL,
                    row_index INT NOT NULL,
                    col_index INT NOT NULL,
                    row_label TEXT,
                    seat_label TEXT,
                    student_name TEXT NOT NULL,
                    student_code TEXT,
                    first_seen_at TIMESTAMPTZ,
                    last_seen_at TIMESTAMPTZ,
                    deleted_at TIMESTAMPTZ,
                    PRIMARY KEY (round_id, roster_id)
                );
                CREATE INDEX IF NOT EXISTS ix_attendance_member_identity
                    ON attendance_members(round_id, identity) WHERE deleted_at IS NULL AND identity IS NOT NULL;

                CREATE TABLE IF NOT EXISTS attendance_network_samples (
                    id BIGSERIAL PRIMARY KEY,
                    round_id INT NOT NULL,
                    roster_id INT NOT NULL,
                    observed_at TIMESTAMPTZ NOT NULL,
                    rtt_ms INT NOT NULL,
                    srtt_ms INT NOT NULL,
                    jitter_ms DOUBLE PRECISION NOT NULL,
                    late BOOLEAN NOT NULL,
                    visibility TEXT NOT NULL,
                    cache_ok BOOLEAN NOT NULL,
                    deleted_at TIMESTAMPTZ,
                    FOREIGN KEY (round_id, roster_id)
                        REFERENCES attendance_members(round_id, roster_id) ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS ix_attendance_network_history
                    ON attendance_network_samples(round_id, roster_id, id DESC)
                    WHERE deleted_at IS NULL;
            """)

    # รัน migration (สร้าง schema_migrations + ใช้ NNN_*.py)
    from core.migrations import run_migrations
    await run_migrations(pool)

    # ปลูกตำแหน่งระบบ (ขึ้นนั่ง/สำรอง) — idempotent · กันกรณี migration ถูกข้าม
    from core.seed_positions import ensure_system_positions
    async with pool.acquire() as conn:
        await ensure_system_positions(conn)

    logger.info("✅ Pixel Stand Database Initialized Successfully!")


async def run_setup():
    pool = await asyncpg.create_pool(settings.DATABASE_URL, min_size=1, max_size=5)
    try:
        await init_db(pool)
        logger.info("✨ Database Setup Process Finished!")
    finally:
        await pool.close()


if __name__ == "__main__":
    if not settings.DATABASE_URL:
        logger.error("❌ DATABASE_URL not found in .env file!")
        sys.exit(1)
    asyncio.run(run_setup())
