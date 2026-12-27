"""Add stunt_real_photos table for storing lists of actual post-event card-stunt photos."""

VERSION = "054_stunt_real_photos"
DESCRIPTION = "stunt_real_photos table for post-event real photo lists"


async def upgrade(conn) -> None:
    await conn.execute("""
        CREATE TABLE IF NOT EXISTS stunt_real_photos (
            id SERIAL PRIMARY KEY,
            event_id INT NOT NULL REFERENCES events(id) ON DELETE CASCADE,
            stunt_id INT NOT NULL REFERENCES stunts(id) ON DELETE CASCADE,
            image_path TEXT NOT NULL,
            thumbnail_path TEXT,
            caption TEXT,
            uploaded_by INT REFERENCES users(id) ON DELETE SET NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
            deleted_at TIMESTAMPTZ
        );
        CREATE INDEX IF NOT EXISTS idx_stunt_real_photos_stunt
            ON stunt_real_photos(stunt_id, created_at, id)
            WHERE deleted_at IS NULL;
    """)
