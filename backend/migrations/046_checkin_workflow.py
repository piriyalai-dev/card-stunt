"""Check-in workflow: per-room/per-row submissions and release/close markers.

Additive only. A submission is a reviewer lock over observations, not a
replacement for them: unlocking keeps every recorded revision intact.
"""
VERSION = "046_checkin_workflow"
DESCRIPTION = "check-in room/row submissions and stand release"


async def upgrade(conn) -> None:
    await conn.execute("""
        ALTER TABLE checkin_rounds
            ADD COLUMN IF NOT EXISTS released_at TIMESTAMPTZ,
            ADD COLUMN IF NOT EXISTS released_by INT REFERENCES users(id),
            ADD COLUMN IF NOT EXISTS closed_by INT REFERENCES users(id),
            ADD COLUMN IF NOT EXISTS snapshot_meta JSONB NOT NULL DEFAULT '{}'::jsonb
    """)
    await conn.execute("""
        CREATE TABLE IF NOT EXISTS checkin_submissions (
            round_id BIGINT NOT NULL REFERENCES checkin_rounds(id) ON DELETE CASCADE,
            kind TEXT NOT NULL CHECK (kind IN ('room','row')),
            scope_key TEXT NOT NULL,
            submitted_by INT REFERENCES users(id),
            submitted_at TIMESTAMPTZ,
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            PRIMARY KEY (round_id, kind, scope_key)
        )
    """)
    await conn.execute("""
        CREATE INDEX IF NOT EXISTS idx_checkin_submissions_round
            ON checkin_submissions(round_id, kind)
    """)
    # Clearing an observation appends an "unchecked" revision; history stays intact.
    await conn.execute("""
        ALTER TABLE checkin_room_results DROP CONSTRAINT IF EXISTS checkin_room_results_status_check;
        ALTER TABLE checkin_room_results ADD CONSTRAINT checkin_room_results_status_check
            CHECK (status IN ('present','absent','leave','activity','unchecked'));
        ALTER TABLE checkin_seat_results DROP CONSTRAINT IF EXISTS checkin_seat_results_result_check;
        ALTER TABLE checkin_seat_results ADD CONSTRAINT checkin_seat_results_result_check
            CHECK (result IN ('found','recheck','missing','unchecked'));
    """)
