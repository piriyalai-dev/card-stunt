"""Attendance rounds, frozen seating rosters, and server-verified network samples."""

VERSION = "035_attendance_rounds"
DESCRIPTION = "Pixel attendance rounds and connection history"


async def upgrade(conn) -> None:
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
