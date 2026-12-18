"""Event grants and zone grants bound to an exact stand layout."""
VERSION = "041_field_grant_scopes"
DESCRIPTION = "Scope field grants to events and versioned stand zones"


async def upgrade(conn) -> None:
    await conn.execute("""
        ALTER TABLE stands ADD COLUMN IF NOT EXISTS field_zone_revision BIGINT NOT NULL DEFAULT 0;
        ALTER TABLE field_grants
            ADD COLUMN IF NOT EXISTS stand_id INT,
            ADD COLUMN IF NOT EXISTS zone_name TEXT,
            ADD COLUMN IF NOT EXISTS zone_revision BIGINT,
            DROP CONSTRAINT IF EXISTS field_grants_scope_check;
        ALTER TABLE field_grants
            ADD CONSTRAINT field_grants_scope_check CHECK (scope IN (
                'conductor','field.read','help.manage','ready.manage','seat.read',
                'draft.read','publish','roster.read','roster.manage','attendance.read'
            )),
            ADD CONSTRAINT field_grants_stand_fk FOREIGN KEY (stand_id,event_id)
                REFERENCES stands(id,event_id),
            ADD CONSTRAINT field_grants_zone_check CHECK (
                (stand_id IS NULL AND zone_name IS NULL AND zone_revision IS NULL
                    AND scope NOT IN ('help.manage','ready.manage'))
                OR (stand_id IS NOT NULL AND zone_name IS NOT NULL AND btrim(zone_name) <> ''
                    AND zone_revision IS NOT NULL AND zone_revision >= 0
                    AND scope IN ('field.read','help.manage','ready.manage','seat.read','draft.read','roster.read'))
            );
        CREATE UNIQUE INDEX uq_active_field_scope ON field_grants
            (event_id,user_id,scope,stand_id,zone_name,zone_revision) NULLS NOT DISTINCT
            WHERE revoked_at IS NULL AND deleted_at IS NULL;
        DROP INDEX IF EXISTS uq_field_grant_active;

        -- A renamed or restored zone must never silently re-activate an old grant.
        CREATE FUNCTION pixel_zone_revision() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            NEW.field_zone_revision := OLD.field_zone_revision;
            IF (OLD.zones,OLD.blocked_seats,OLD.rows,OLD.cols,OLD.deleted_at)
                IS DISTINCT FROM (NEW.zones,NEW.blocked_seats,NEW.rows,NEW.cols,NEW.deleted_at) THEN
                NEW.field_zone_revision := OLD.field_zone_revision + 1;
            END IF;
            RETURN NEW;
        END $$;
        CREATE TRIGGER pixel_zone_revision BEFORE UPDATE ON stands
            FOR EACH ROW EXECUTE FUNCTION pixel_zone_revision();

        CREATE FUNCTION pixel_check_field_grant() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF TG_OP = 'UPDATE' THEN
                IF (OLD.revoked_at IS NOT NULL AND NEW.revoked_at IS NULL)
                    OR (OLD.deleted_at IS NOT NULL AND NEW.deleted_at IS NULL) THEN
                    RAISE EXCEPTION 'Cannot reactivate field grant' USING ERRCODE='23514';
                END IF;
                IF NEW.revoked_at IS NOT NULL OR NEW.deleted_at IS NOT NULL THEN
                    RETURN NEW;
                END IF;
                IF (NEW.event_id, NEW.user_id, NEW.scope, NEW.stand_id, NEW.zone_name, NEW.zone_revision)
                    IS NOT DISTINCT FROM
                   (OLD.event_id, OLD.user_id, OLD.scope, OLD.stand_id, OLD.zone_name, OLD.zone_revision)
                   AND NEW.expires_at IS NOT NULL
                   AND (OLD.expires_at IS NULL OR NEW.expires_at <= OLD.expires_at) THEN
                    RETURN NEW;
                END IF;
            ELSIF NEW.revoked_at IS NOT NULL OR NEW.deleted_at IS NOT NULL THEN
                RETURN NEW;
            END IF;
            -- Serialize competing assignments even if no grant exists yet.
            PERFORM id FROM events WHERE id=NEW.event_id AND project_mode='card_stunt'
                AND deleted_at IS NULL FOR UPDATE;
            IF NOT FOUND THEN
                RAISE EXCEPTION 'Invalid field event' USING ERRCODE='23514';
            END IF;
            IF NOT EXISTS (
                SELECT FROM users u WHERE u.id=NEW.user_id AND u.deleted_at IS NULL AND u.role<>'student'
            ) THEN
                RAISE EXCEPTION 'Invalid field user' USING ERRCODE='23514';
            END IF;
            IF NEW.stand_id IS NOT NULL AND NOT EXISTS (
                SELECT FROM stands s WHERE s.id=NEW.stand_id AND s.event_id=NEW.event_id
                    AND s.deleted_at IS NULL AND s.field_zone_revision=NEW.zone_revision
                    AND s.zones @> jsonb_build_array(jsonb_build_object('name',NEW.zone_name))
            ) THEN
                RAISE EXCEPTION 'Invalid field zone' USING ERRCODE='23514';
            END IF;
            IF NEW.scope IN ('conductor','help.manage') AND EXISTS (
                SELECT FROM field_grants g
                WHERE g.event_id=NEW.event_id AND g.user_id=NEW.user_id AND g.id<>NEW.id
                    AND g.scope IN ('conductor','help.manage') AND g.scope<>NEW.scope
                    AND g.revoked_at IS NULL AND g.deleted_at IS NULL
                    AND (g.expires_at IS NULL OR g.expires_at>clock_timestamp())
            ) THEN
                RAISE EXCEPTION 'Conflicting field duties' USING ERRCODE='23514';
            END IF;
            RETURN NEW;
        END $$;
        CREATE TRIGGER pixel_check_field_grant BEFORE INSERT OR UPDATE ON field_grants
            FOR EACH ROW EXECUTE FUNCTION pixel_check_field_grant();
    """)
