"""Collect/help intake flags on runs and the help_cases (issues) table."""
VERSION = "044_field_help_cases"
DESCRIPTION = "Add collect/help_enabled flags to field_runs and persist help cases"


async def upgrade(conn) -> None:
    await conn.execute("""
        ALTER TABLE field_runs
            ADD COLUMN IF NOT EXISTS collect BOOLEAN NOT NULL DEFAULT true,
            ADD COLUMN IF NOT EXISTS help_enabled BOOLEAN NOT NULL DEFAULT false;

        CREATE TABLE IF NOT EXISTS help_cases (
            case_id UUID PRIMARY KEY,
            event_id INT NOT NULL REFERENCES events(id) ON DELETE CASCADE,
            run_id UUID,
            owner_id INT REFERENCES users(id) ON DELETE SET NULL,
            recorded_by INT NOT NULL REFERENCES users(id),
            assignment_id UUID,
            seat_stand_id INT,
            seat_row INT CHECK (seat_row >= 0),
            seat_col INT CHECK (seat_col >= 0),
            seat_snapshot JSONB CHECK (jsonb_typeof(seat_snapshot) = 'object'),
            opened_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            live_dispatch UUID,
            viewed_stunt INT,
            category TEXT NOT NULL CHECK (category IN (
                'lost','torn','no_page','mismatch','other','no_access'
            )),
            status TEXT NOT NULL DEFAULT 'waiting'
                CHECK (status IN ('waiting','claimed','resolved','cancelled')),
            assignee_id INT REFERENCES users(id) ON DELETE SET NULL,
            revision BIGINT NOT NULL DEFAULT 0 CHECK (revision >= 0),
            ended_at TIMESTAMPTZ,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            deleted_at TIMESTAMPTZ,
            CONSTRAINT help_case_assignee_check CHECK (
                (status = 'claimed' AND assignee_id IS NOT NULL)
                OR (status = 'waiting' AND assignee_id IS NULL)
                OR (status IN ('resolved','cancelled'))
            ),
            CONSTRAINT fk_help_case_run FOREIGN KEY (event_id, run_id)
                REFERENCES field_runs(event_id, run_id)
        );
        CREATE INDEX IF NOT EXISTS idx_help_cases_event_status
            ON help_cases(event_id, status, opened_at, case_id);
        CREATE INDEX IF NOT EXISTS idx_help_cases_owner
            ON help_cases(event_id, owner_id);
        CREATE INDEX IF NOT EXISTS idx_help_cases_assignee
            ON help_cases(event_id, assignee_id, status)
            WHERE ended_at IS NULL AND deleted_at IS NULL;
        -- One open case per (owner, category); a resolved/ended case frees the slot.
        CREATE UNIQUE INDEX IF NOT EXISTS uq_help_cases_active_owner_category
            ON help_cases(event_id, owner_id, category)
            WHERE ended_at IS NULL AND deleted_at IS NULL AND owner_id IS NOT NULL;
    """)
