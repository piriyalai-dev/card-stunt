"""Assignment generations bound to event, roster row, seat and identity."""
VERSION = "042_field_assignments"
DESCRIPTION = "Persist assignment generations for pilot roster changes"


async def upgrade(conn) -> None:
    await conn.execute("""
        CREATE TABLE IF NOT EXISTS assignments (
            assignment_id UUID PRIMARY KEY,
            event_id INT NOT NULL REFERENCES events(id) ON DELETE CASCADE,
            roster_id INT NOT NULL REFERENCES seat_rosters(id) ON DELETE CASCADE,
            subject_key TEXT NOT NULL CHECK (btrim(subject_key) <> ''),
            stand_id INT NOT NULL,
            row_index INT NOT NULL CHECK (row_index >= 0),
            col_index INT NOT NULL CHECK (col_index >= 0),
            generation INT NOT NULL CHECK (generation > 0),
            valid_from TIMESTAMPTZ NOT NULL DEFAULT now(),
            valid_to TIMESTAMPTZ,
            reason TEXT,
            created_by INT REFERENCES users(id) ON DELETE SET NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            deleted_at TIMESTAMPTZ,
            CONSTRAINT fk_assignment_stand_event FOREIGN KEY (stand_id, event_id)
                REFERENCES stands(id, event_id) ON DELETE CASCADE,
            CONSTRAINT uq_assignment_id_event UNIQUE (assignment_id, event_id),
            CONSTRAINT uq_assignment_roster_generation UNIQUE (event_id, roster_id, generation),
            CONSTRAINT assignment_valid_range CHECK (valid_to IS NULL OR valid_to >= valid_from)
        );
        CREATE UNIQUE INDEX IF NOT EXISTS uq_assignment_active_seat
            ON assignments(event_id, stand_id, row_index, col_index)
            WHERE valid_to IS NULL AND deleted_at IS NULL;
        CREATE UNIQUE INDEX IF NOT EXISTS uq_assignment_active_subject
            ON assignments(event_id, subject_key)
            WHERE valid_to IS NULL AND deleted_at IS NULL;
        CREATE INDEX IF NOT EXISTS idx_assignments_roster_generation
            ON assignments(event_id, roster_id, generation);
        CREATE INDEX IF NOT EXISTS idx_assignments_stand_active
            ON assignments(event_id, stand_id)
            WHERE valid_to IS NULL AND deleted_at IS NULL;
    """)
