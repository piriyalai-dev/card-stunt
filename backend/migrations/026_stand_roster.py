"""
026 — stand roster (roster_members/swap_batches/seat_assignments/live_state)

PDPA: roster เก็บเฉพาะ whitelist 9 คีย์ — ห้ามเพิ่มคอลัมน์ติดต่อ/สุขภาพ/ผู้ปกครอง
"""

VERSION = "026_stand_roster"
DESCRIPTION = "stand roster, seat assignments, swaps, live state"


async def upgrade(conn) -> None:
    await conn.execute("""
        CREATE TABLE IF NOT EXISTS stand.roster_members (
            id BIGSERIAL PRIMARY KEY,
            project_id BIGINT NOT NULL REFERENCES stand.projects(id) ON DELETE CASCADE,
            user_id INT REFERENCES public.users(id) ON DELETE SET NULL,
            student_code TEXT,
            nickname TEXT NOT NULL,
            title TEXT,
            first_name TEXT,
            last_name TEXT,
            fullname TEXT NOT NULL,
            classroom_code TEXT,
            grade TEXT,
            student_number TEXT CHECK (
                student_number IS NULL
                OR (student_number ~ '^[0-9]{1,2}$' AND student_number::int BETWEEN 1 AND 99)
            ),
            note TEXT,
            import_batch_id BIGINT REFERENCES stand.import_batches(id) ON DELETE SET NULL,
            external_key TEXT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            deleted_at TIMESTAMPTZ
        )
    """)

    await conn.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS uq_roster_project_student_code
            ON stand.roster_members (project_id, student_code)
            WHERE student_code IS NOT NULL AND deleted_at IS NULL
    """)

    await conn.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS uq_roster_project_external_key
            ON stand.roster_members (project_id, external_key)
            WHERE external_key IS NOT NULL AND deleted_at IS NULL
    """)

    await conn.execute("""
        CREATE INDEX IF NOT EXISTS idx_roster_project
            ON stand.roster_members (project_id) WHERE deleted_at IS NULL
    """)

    await conn.execute("""
        CREATE TABLE IF NOT EXISTS stand.swap_batches (
            id BIGSERIAL PRIMARY KEY,
            project_id BIGINT NOT NULL REFERENCES stand.projects(id) ON DELETE CASCADE,
            layout_id BIGINT NOT NULL REFERENCES stand.layouts(id) ON DELETE CASCADE,
            reason TEXT,
            actor_user_id INT REFERENCES public.users(id) ON DELETE SET NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
    """)

    await conn.execute("""
        CREATE INDEX IF NOT EXISTS idx_swap_batches_layout
            ON stand.swap_batches (layout_id, created_at DESC)
    """)

    # append-only: แถวที่ valid_to IS NULL คือที่นั่งปัจจุบัน
    await conn.execute("""
        CREATE TABLE IF NOT EXISTS stand.seat_assignments (
            id BIGSERIAL PRIMARY KEY,
            layout_id BIGINT NOT NULL REFERENCES stand.layouts(id) ON DELETE CASCADE,
            roster_member_id BIGINT NOT NULL
                REFERENCES stand.roster_members(id) ON DELETE CASCADE,
            row_index INT NOT NULL CHECK (row_index >= 0),
            col_index INT NOT NULL CHECK (col_index >= 0),
            valid_from TIMESTAMPTZ NOT NULL DEFAULT now(),
            valid_to TIMESTAMPTZ,
            swap_batch_id BIGINT REFERENCES stand.swap_batches(id) ON DELETE SET NULL,
            reason TEXT,
            assigned_by INT REFERENCES public.users(id) ON DELETE SET NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT seat_assignments_valid_range
                CHECK (valid_to IS NULL OR valid_to > valid_from)
        )
    """)

    await conn.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS uq_seat_assign_layout_seat_active
            ON stand.seat_assignments (layout_id, row_index, col_index)
            WHERE valid_to IS NULL
    """)

    await conn.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS uq_seat_assign_layout_member_active
            ON stand.seat_assignments (layout_id, roster_member_id)
            WHERE valid_to IS NULL
    """)

    await conn.execute("""
        CREATE INDEX IF NOT EXISTS idx_seat_assign_layout_active
            ON stand.seat_assignments (layout_id) WHERE valid_to IS NULL
    """)

    await conn.execute("""
        CREATE TABLE IF NOT EXISTS stand.live_state (
            project_id BIGINT NOT NULL REFERENCES stand.projects(id) ON DELETE CASCADE,
            layout_id BIGINT NOT NULL REFERENCES stand.layouts(id) ON DELETE CASCADE,
            song_id BIGINT REFERENCES stand.songs(id) ON DELETE SET NULL,
            frame_index INT NOT NULL DEFAULT 0,
            is_active BOOLEAN NOT NULL DEFAULT FALSE,
            updated_by INT REFERENCES public.users(id) ON DELETE SET NULL,
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            PRIMARY KEY (project_id, layout_id)
        )
    """)
