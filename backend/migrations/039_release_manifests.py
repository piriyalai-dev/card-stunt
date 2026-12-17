"""Persist immutable release manifests for guarded event publishing."""

VERSION = "039_release_manifests"
DESCRIPTION = "Add append-only release manifests for publish review and diff"


async def upgrade(conn) -> None:
    await conn.execute("""
        CREATE TABLE IF NOT EXISTS release_manifests (
            release_id UUID PRIMARY KEY,
            event_id INT NOT NULL REFERENCES events(id),
            published_version INT NOT NULL CHECK (published_version > 0),
            content_hash TEXT NOT NULL CHECK (content_hash ~ '^[0-9a-f]{64}$'),
            items JSONB NOT NULL CHECK (jsonb_typeof(items) = 'array'),
            queue JSONB NOT NULL DEFAULT '[]'::jsonb CHECK (jsonb_typeof(queue) = 'array'),
            settings JSONB NOT NULL DEFAULT '{}'::jsonb CHECK (jsonb_typeof(settings) = 'object'),
            stand_geometry_hash TEXT NOT NULL CHECK (stand_geometry_hash ~ '^[0-9a-f]{64}$'),
            palette_hash TEXT NOT NULL CHECK (palette_hash ~ '^[0-9a-f]{64}$'),
            created_by INT REFERENCES users(id) ON DELETE SET NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            UNIQUE (event_id, release_id)
        );
        CREATE INDEX IF NOT EXISTS idx_release_manifests_event_latest
            ON release_manifests(event_id, published_version DESC, created_at DESC);

        CREATE OR REPLACE FUNCTION pixel_release_manifest_immutable() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'PIXEL_RELEASE_MANIFEST_IMMUTABLE';
        END $$;

        DROP TRIGGER IF EXISTS pixel_guard_release_manifest ON release_manifests;
        CREATE TRIGGER pixel_guard_release_manifest
            BEFORE UPDATE OR DELETE ON release_manifests
            FOR EACH ROW EXECUTE FUNCTION pixel_release_manifest_immutable();
    """)
