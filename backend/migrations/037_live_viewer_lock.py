"""Persist the competition viewer lock and propagate it through live_seq."""

VERSION = "037_live_viewer_lock"
DESCRIPTION = "Add event-level live viewer lock to the sequenced live state"


async def upgrade(conn) -> None:
    await conn.execute(
        "ALTER TABLE events ADD COLUMN IF NOT EXISTS live_viewer_locked BOOLEAN NOT NULL DEFAULT FALSE"
    )

    # การล็อกหน้าคิวเป็นส่วนหนึ่งของ live state ที่มี revision เดียวกัน
    await conn.execute(
        """
        CREATE OR REPLACE FUNCTION pixelstand_events_live_seq_bump()
        RETURNS trigger AS $$
        BEGIN
            IF OLD.live_stunt_id IS DISTINCT FROM NEW.live_stunt_id
               OR OLD.live_is_active IS DISTINCT FROM NEW.live_is_active
               OR OLD.live_viewer_locked IS DISTINCT FROM NEW.live_viewer_locked THEN
                NEW.live_seq := COALESCE(OLD.live_seq, 0) + 1;
            END IF;
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql
        """
    )
    await conn.execute("DROP TRIGGER IF EXISTS trg_events_live_seq_bump ON events")
    await conn.execute(
        """
        CREATE TRIGGER trg_events_live_seq_bump
        BEFORE UPDATE OF live_stunt_id, live_is_active, live_viewer_locked ON events
        FOR EACH ROW EXECUTE FUNCTION pixelstand_events_live_seq_bump()
        """
    )
