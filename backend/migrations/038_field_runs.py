"""Expand only. Existing events stay on legacy control until explicitly enrolled."""
VERSION = "038_field_runs"
DESCRIPTION = "Persist event-scoped field runs and guard legacy writers"


async def upgrade(conn) -> None:
    await conn.execute("""
        ALTER TABLE events
            ADD COLUMN IF NOT EXISTS field_state TEXT NOT NULL DEFAULT 'legacy' CHECK (field_state IN ('legacy','unknown','closed','open')),
            ADD COLUMN IF NOT EXISTS field_revision BIGINT NOT NULL DEFAULT 0 CHECK (field_revision >= 0),
            ADD COLUMN IF NOT EXISTS field_release_id UUID,
            ADD COLUMN IF NOT EXISTS field_queue_revision BIGINT NOT NULL DEFAULT 0 CHECK (field_queue_revision >= 0);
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

        -- Backstop old routes/replicas. Take the same event row lock as start/end.
        CREATE OR REPLACE FUNCTION pixel_guard_content() RETURNS trigger LANGUAGE plpgsql AS $$
        DECLARE
            target INT;
            palette INT;
            ev RECORD;
            publishing BOOLEAN := false;
        BEGIN
            IF TG_TABLE_NAME = 'palette_colors' THEN
                palette := CASE WHEN TG_OP = 'DELETE' THEN OLD.palette_id ELSE NEW.palette_id END;
                SELECT event_id INTO target FROM palettes WHERE id = palette AND deleted_at IS NULL;
            ELSE
                target := CASE WHEN TG_OP = 'DELETE' THEN OLD.event_id ELSE NEW.event_id END;
                IF TG_TABLE_NAME = 'palettes' THEN
                    palette := CASE WHEN TG_OP = 'DELETE' THEN OLD.id ELSE NEW.id END;
                ELSIF TG_TABLE_NAME = 'stunts' AND TG_OP <> 'DELETE' THEN
                    publishing := NEW.status = 'published' AND
                        (TG_OP = 'INSERT' OR OLD.status IS DISTINCT FROM NEW.status);
                END IF;
            END IF;
            FOR ev IN
                SELECT id, field_state, field_release_id FROM events
                WHERE (id = target OR palette IN (palette_a_id, palette_b_id))
                  AND project_mode = 'card_stunt' AND deleted_at IS NULL
                ORDER BY id FOR UPDATE
            LOOP
                IF ev.field_state = 'legacy' THEN CONTINUE; END IF;
                IF ev.field_state <> 'closed' OR publishing THEN
                    RAISE EXCEPTION 'PIXEL_FIELD_LOCKED';
                END IF;
                IF TG_TABLE_NAME = 'live_queue' THEN
                    UPDATE events SET field_queue_revision = field_queue_revision + 1 WHERE id = ev.id;
                ELSIF ev.field_release_id IS NOT NULL THEN
                    UPDATE events SET field_release_id = NULL WHERE id = ev.id;
                END IF;
            END LOOP;
            IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
            RETURN NEW;
        END $$;

        -- A partial rollout must never unfreeze an event with an unfinished run.
        CREATE OR REPLACE FUNCTION pixel_guard_run_transition() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF (NEW.field_state = 'open') IS DISTINCT FROM EXISTS (
                SELECT 1 FROM field_runs WHERE event_id = NEW.id AND ended_at IS NULL AND deleted_at IS NULL
            ) THEN
                RAISE EXCEPTION 'PIXEL_FIELD_LOCKED';
            END IF;
            RETURN NEW;
        END $$;
        DROP TRIGGER IF EXISTS pixel_guard_run_state ON events;
        CREATE TRIGGER pixel_guard_run_state BEFORE UPDATE OF field_state ON events
            FOR EACH ROW EXECUTE FUNCTION pixel_guard_run_transition();

        -- Legacy publish/advance cannot bypass the pilot even while it is closed.
        CREATE OR REPLACE FUNCTION pixel_guard_event() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF OLD.field_state = 'legacy' THEN RETURN NEW; END IF;
            IF TG_ARGV[0] = 'live' OR OLD.field_state <> 'closed' THEN
                RAISE EXCEPTION 'PIXEL_FIELD_LOCKED';
            END IF;
            NEW.field_release_id := NULL;
            RETURN NEW;
        END $$;
        DROP TRIGGER IF EXISTS pixel_guard_live ON events;
        CREATE TRIGGER pixel_guard_live BEFORE UPDATE OF published_version, published_at,
            live_stunt_id, live_is_active, live_viewer_locked ON events
            FOR EACH ROW EXECUTE FUNCTION pixel_guard_event('live');
        DROP TRIGGER IF EXISTS pixel_guard_binding ON events;
        CREATE TRIGGER pixel_guard_binding BEFORE UPDATE OF palette_a_id, palette_b_id, deleted_at, project_mode
            ON events FOR EACH ROW EXECUTE FUNCTION pixel_guard_event('binding');
    """)
    for table in ("stunts", "stands", "live_queue", "palettes", "palette_colors"):
        await conn.execute(f"""
            DROP TRIGGER IF EXISTS pixel_guard_content_write ON {table};
            CREATE TRIGGER pixel_guard_content_write BEFORE INSERT OR UPDATE OR DELETE ON {table}
                FOR EACH ROW EXECUTE FUNCTION pixel_guard_content();
        """)
