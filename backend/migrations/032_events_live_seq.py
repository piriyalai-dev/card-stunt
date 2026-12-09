"""032 — live_seq foundation for viewer sync / cue ACK.

เพิ่ม `events.live_seq` เป็น revision ของ authoritative live state และสร้าง trigger
ให้ทุก mutation ที่เปลี่ยน live state bump ค่า — รวมถึง replica เก่าที่ไม่รู้จักคอลัมน์นี้
(rolling deployment) และการเปลี่ยนคิว `live_queue`.

Trigger เป็นแหล่งเดียว: โค้ด service ไม่ต้อง increment เอง (กัน double bump)
"""

VERSION = "032_events_live_seq"
DESCRIPTION = "events.live_seq + triggers (events live fields, live_queue mutations)"


async def upgrade(conn) -> None:
    await conn.execute(
        "ALTER TABLE events ADD COLUMN IF NOT EXISTS live_seq BIGINT NOT NULL DEFAULT 0"
    )

    # 1) live_stunt_id / live_is_active เปลี่ยน → bump
    await conn.execute(
        """
        CREATE OR REPLACE FUNCTION pixelstand_events_live_seq_bump()
        RETURNS trigger AS $$
        BEGIN
            IF OLD.live_stunt_id IS DISTINCT FROM NEW.live_stunt_id
               OR OLD.live_is_active IS DISTINCT FROM NEW.live_is_active THEN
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
        BEFORE UPDATE OF live_stunt_id, live_is_active ON events
        FOR EACH ROW EXECUTE FUNCTION pixelstand_events_live_seq_bump()
        """
    )

    # 2) คิวเปลี่ยน (insert/update/delete) → bump event ที่เกี่ยวข้อง
    #    ใช้ trigger เพื่อให้ replica เก่าที่ไม่รู้จัก live_seq ก็ยัง bump ถูกต้อง
    await conn.execute(
        """
        CREATE OR REPLACE FUNCTION pixelstand_live_queue_seq_bump()
        RETURNS trigger AS $$
        DECLARE
            eid INT;
        BEGIN
            IF TG_OP = 'DELETE' THEN
                eid := OLD.event_id;
            ELSE
                eid := NEW.event_id;
            END IF;
            UPDATE events SET live_seq = live_seq + 1 WHERE id = eid;
            RETURN NULL;
        END;
        $$ LANGUAGE plpgsql
        """
    )
    await conn.execute("DROP TRIGGER IF EXISTS trg_live_queue_seq_bump ON live_queue")
    await conn.execute(
        """
        CREATE TRIGGER trg_live_queue_seq_bump
        AFTER INSERT OR UPDATE OR DELETE ON live_queue
        FOR EACH ROW EXECUTE FUNCTION pixelstand_live_queue_seq_bump()
        """
    )
