"""Dispatches, member snapshots, idempotency requests and change outbox."""
VERSION = "043_field_dispatch"
DESCRIPTION = "Persist dispatches, dispatch members, field requests and changes"


async def upgrade(conn) -> None:
    await conn.execute("""
        DO $$ BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'uq_stunts_id_event') THEN
                ALTER TABLE stunts ADD CONSTRAINT uq_stunts_id_event UNIQUE (id, event_id);
            END IF;
        END $$;
        CREATE TABLE IF NOT EXISTS dispatches (
            dispatch_id UUID PRIMARY KEY,
            event_id INT NOT NULL REFERENCES events(id) ON DELETE CASCADE,
            run_id UUID NOT NULL,
            ordinal INT NOT NULL CHECK (ordinal > 0),
            stunt_id INT NOT NULL,
            CONSTRAINT fk_dispatch_stunt FOREIGN KEY (stunt_id, event_id)
                REFERENCES stunts(id, event_id) ON DELETE CASCADE,
            release_id UUID NOT NULL,
            queue_rev BIGINT NOT NULL CHECK (queue_rev >= 0),
            seq_at_send BIGINT NOT NULL CHECK (seq_at_send >= 0),
            run_revision BIGINT NOT NULL CHECK (run_revision > 0),
            closed_at TIMESTAMPTZ,
            created_by INT REFERENCES users(id) ON DELETE SET NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            deleted_at TIMESTAMPTZ,
            CONSTRAINT uq_dispatch_id_event UNIQUE (dispatch_id, event_id),
            CONSTRAINT fk_dispatch_run FOREIGN KEY (event_id, run_id)
                REFERENCES field_runs(event_id, run_id) ON DELETE CASCADE,
            CONSTRAINT uq_dispatch_run_ordinal UNIQUE (run_id, ordinal)
        );
        CREATE UNIQUE INDEX IF NOT EXISTS uq_dispatch_current
            ON dispatches(run_id)
            WHERE closed_at IS NULL AND deleted_at IS NULL;
        CREATE INDEX IF NOT EXISTS idx_dispatch_event_run_created
            ON dispatches(event_id, run_id, created_at);

        CREATE TABLE IF NOT EXISTS dispatch_members (
            event_id INT NOT NULL REFERENCES events(id) ON DELETE CASCADE,
            dispatch_id UUID NOT NULL,
            assignment_id UUID NOT NULL,
            subject_key TEXT NOT NULL CHECK (btrim(subject_key) <> ''),
            seat_stand_id INT NOT NULL,
            seat_row INT NOT NULL CHECK (seat_row >= 0),
            seat_col INT NOT NULL CHECK (seat_col >= 0),
            seat_snapshot JSONB NOT NULL CHECK (jsonb_typeof(seat_snapshot) = 'object'),
            required BOOLEAN NOT NULL DEFAULT true,
            channel TEXT NOT NULL DEFAULT 'self' CHECK (channel IN ('self','paper')),
            exception_reason TEXT,
            exception_by INT REFERENCES users(id) ON DELETE SET NULL,
            exception_at TIMESTAMPTZ,
            ready BOOLEAN NOT NULL DEFAULT false,
            ready_source TEXT CHECK (ready_source IN ('self','paper')),
            ready_by INT REFERENCES users(id) ON DELETE SET NULL,
            ready_at TIMESTAMPTZ,
            revision BIGINT NOT NULL DEFAULT 0 CHECK (revision >= 0),
            ended_at TIMESTAMPTZ,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            deleted_at TIMESTAMPTZ,
            PRIMARY KEY (dispatch_id, assignment_id),
            CONSTRAINT fk_member_dispatch FOREIGN KEY (dispatch_id, event_id)
                REFERENCES dispatches(dispatch_id, event_id) ON DELETE CASCADE,
            CONSTRAINT fk_member_assignment FOREIGN KEY (assignment_id, event_id)
                REFERENCES assignments(assignment_id, event_id) ON DELETE CASCADE,
            CONSTRAINT member_ready_source_check CHECK (NOT ready OR ready_source IS NOT NULL),
            CONSTRAINT member_exception_check CHECK (
                exception_reason IS NULL OR btrim(exception_reason) <> ''
            )
        );
        CREATE UNIQUE INDEX IF NOT EXISTS uq_member_active_seat
            ON dispatch_members(dispatch_id, seat_stand_id, seat_row, seat_col)
            WHERE ended_at IS NULL AND deleted_at IS NULL;
        CREATE UNIQUE INDEX IF NOT EXISTS uq_member_active_subject
            ON dispatch_members(dispatch_id, subject_key)
            WHERE ended_at IS NULL AND deleted_at IS NULL;
        CREATE INDEX IF NOT EXISTS idx_member_dispatch_state
            ON dispatch_members(dispatch_id, required, ready)
            WHERE ended_at IS NULL AND deleted_at IS NULL;
        CREATE INDEX IF NOT EXISTS idx_member_assignment
            ON dispatch_members(event_id, assignment_id) WHERE ended_at IS NULL AND deleted_at IS NULL;

        CREATE TABLE IF NOT EXISTS field_requests (
            event_id INT NOT NULL REFERENCES events(id) ON DELETE CASCADE,
            actor_id INT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            operation TEXT NOT NULL CHECK (btrim(operation) <> ''),
            request_id UUID NOT NULL,
            body_hash TEXT NOT NULL CHECK (body_hash ~ '^[0-9a-f]{64}$'),
            result_ref JSONB NOT NULL DEFAULT '{}'::jsonb,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            PRIMARY KEY (event_id, actor_id, operation, request_id)
        );
        CREATE INDEX IF NOT EXISTS idx_field_requests_created ON field_requests(created_at);

        CREATE TABLE IF NOT EXISTS field_changes (
            change_id BIGSERIAL PRIMARY KEY,
            event_id INT NOT NULL REFERENCES events(id) ON DELETE CASCADE,
            entity TEXT NOT NULL CHECK (btrim(entity) <> ''),
            entity_id TEXT NOT NULL CHECK (btrim(entity_id) <> ''),
            revision BIGINT NOT NULL CHECK (revision >= 0),
            action TEXT NOT NULL,
            actor_id INT REFERENCES users(id) ON DELETE SET NULL,
            reason TEXT,
            visibility TEXT NOT NULL DEFAULT 'staff'
                CHECK (visibility IN ('staff','conductor','subject')),
            subject_key TEXT,
            run_id UUID,
            dispatch_id UUID,
            payload JSONB NOT NULL DEFAULT '{}'::jsonb,
            at TIMESTAMPTZ NOT NULL DEFAULT now(),
            delivered_at TIMESTAMPTZ,
            CONSTRAINT uq_field_change_revision UNIQUE (event_id, entity, entity_id, revision)
        );
        CREATE INDEX IF NOT EXISTS idx_field_changes_event_at ON field_changes(event_id, at);
        CREATE INDEX IF NOT EXISTS idx_field_changes_pending
            ON field_changes(delivered_at) WHERE delivered_at IS NULL;

        -- Pilot open runs use the guarded advance transaction to move live state.
        CREATE OR REPLACE FUNCTION pixel_guard_event() RETURNS trigger LANGUAGE plpgsql AS $$
        DECLARE
            guarded BOOLEAN;
            advancing BOOLEAN;
        BEGIN
            IF OLD.field_state = 'legacy' THEN RETURN NEW; END IF;
            guarded := COALESCE(current_setting('pixel.guarded_publish', true), '') = OLD.id::text;
            advancing := COALESCE(current_setting('pixel.field_advance', true), '') = OLD.id::text;
            IF TG_ARGV[0] = 'live' THEN
                IF OLD.field_state = 'closed' AND guarded THEN RETURN NEW; END IF;
                IF OLD.field_state = 'open' AND advancing THEN RETURN NEW; END IF;
                RAISE EXCEPTION 'PIXEL_FIELD_LOCKED';
            END IF;
            IF OLD.field_state <> 'closed' THEN
                RAISE EXCEPTION 'PIXEL_FIELD_LOCKED';
            END IF;
            NEW.field_release_id := NULL;
            RETURN NEW;
        END $$;
    """)
