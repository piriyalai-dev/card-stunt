"""
016 — sections ("ใบเพลง") สำหรับโหมดแสตนเชียร์

โครงสร้าง: event → sections (เรียงลำดับ) → frames (เฟรมสี/อุปกรณ์) + action/lyric tracks
- kind: grid_timeline (มีผัง+ไทม์ไลน์) · choreography (สคริปต์ท่า ไม่มีกริด) · transition (พัก/เปลี่ยนอุปกรณ์)
- status: draft (เฉพาะผู้ออกแบบ) · staff (สตาฟเห็น) · published (นักเรียนเห็น) — progressive unlock
- bpm/default_beats = แกนเวลาบีต (frame_ms = beats × 60000 / bpm) · time_signature เช่น '4/4'
- slot_mode: single (1 ตำแหน่ง) · dual (มือซ้าย/ขวา)

⚠️ idempotent · composite FK (stand_id, event_id) → stands(id, event_id) ตาม pattern stunts
"""
VERSION = "016_sections"
DESCRIPTION = "sections (song sheet) สำหรับ cheering — kinds/time/slot_mode/visibility"


async def upgrade(conn) -> None:
    await conn.execute("""
        CREATE TABLE IF NOT EXISTS sections (
            id SERIAL PRIMARY KEY,
            event_id INT NOT NULL,
            stand_id INT NOT NULL,
            order_index INT NOT NULL DEFAULT 0,
            kind TEXT NOT NULL DEFAULT 'grid_timeline'
                CHECK (kind IN ('grid_timeline','choreography','transition')),
            code TEXT NOT NULL,
            title TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'draft'
                CHECK (status IN ('draft','staff','published')),
            bpm INT NOT NULL DEFAULT 180 CHECK (bpm BETWEEN 40 AND 240),
            default_beats INT NOT NULL DEFAULT 16 CHECK (default_beats BETWEEN 1 AND 128),
            time_signature TEXT NOT NULL DEFAULT '4/4',
            slot_mode TEXT NOT NULL DEFAULT 'single' CHECK (slot_mode IN ('single','dual')),
            audio_path TEXT,
            notes TEXT,
            created_by INT REFERENCES users(id) ON DELETE SET NULL,
            updated_by INT REFERENCES users(id) ON DELETE SET NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
            deleted_at TIMESTAMPTZ,
            CONSTRAINT fk_sections_stand_event FOREIGN KEY (stand_id, event_id)
                REFERENCES stands(id, event_id) ON DELETE CASCADE
        )
    """)
    await conn.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_sections_event_code"
        " ON sections(event_id, code) WHERE deleted_at IS NULL"
    )
