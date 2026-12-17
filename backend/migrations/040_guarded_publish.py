"""Allow a reviewed publish under the closed field lock, keyed by request id."""

VERSION = "040_guarded_publish"
DESCRIPTION = "Guarded publish transaction and request-scoped release manifests"


async def upgrade(conn) -> None:
    await conn.execute("""
        ALTER TABLE release_manifests
            ADD COLUMN IF NOT EXISTS request_id UUID,
            ADD COLUMN IF NOT EXISTS review_revision TEXT;
        CREATE UNIQUE INDEX IF NOT EXISTS uq_release_manifest_request
            ON release_manifests(event_id, request_id) WHERE request_id IS NOT NULL;

        -- Only the guarded publish transaction sets pixel.guarded_publish for the
        -- duration of its transaction. Older writers never set it and stay blocked.
        CREATE OR REPLACE FUNCTION pixel_guard_content() RETURNS trigger LANGUAGE plpgsql AS $$
        DECLARE
            target INT;
            palette INT;
            ev RECORD;
            publishing BOOLEAN := false;
            guarded BOOLEAN;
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
                guarded := COALESCE(current_setting('pixel.guarded_publish', true), '') = ev.id::text;
                IF ev.field_state = 'legacy' THEN CONTINUE; END IF;
                IF ev.field_state <> 'closed' OR (publishing AND NOT guarded) THEN
                    RAISE EXCEPTION 'PIXEL_FIELD_LOCKED';
                END IF;
                IF guarded THEN CONTINUE; END IF;
                IF TG_TABLE_NAME = 'live_queue' THEN
                    UPDATE events SET field_queue_revision = field_queue_revision + 1 WHERE id = ev.id;
                ELSIF ev.field_release_id IS NOT NULL THEN
                    UPDATE events SET field_release_id = NULL WHERE id = ev.id;
                END IF;
            END LOOP;
            IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
            RETURN NEW;
        END $$;

        CREATE OR REPLACE FUNCTION pixel_guard_event() RETURNS trigger LANGUAGE plpgsql AS $$
        DECLARE
            guarded BOOLEAN;
        BEGIN
            IF OLD.field_state = 'legacy' THEN RETURN NEW; END IF;
            guarded := COALESCE(current_setting('pixel.guarded_publish', true), '') = OLD.id::text;
            IF TG_ARGV[0] = 'live' THEN
                IF OLD.field_state <> 'closed' OR NOT guarded THEN
                    RAISE EXCEPTION 'PIXEL_FIELD_LOCKED';
                END IF;
                RETURN NEW;
            END IF;
            IF OLD.field_state <> 'closed' THEN
                RAISE EXCEPTION 'PIXEL_FIELD_LOCKED';
            END IF;
            NEW.field_release_id := NULL;
            RETURN NEW;
        END $$;
    """)
