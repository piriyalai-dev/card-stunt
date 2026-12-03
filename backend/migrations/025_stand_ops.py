"""
025 — stand ops (import batches/rows + export jobs)

⚠️ ต้องมาก่อน 026_stand_roster เพราะ `roster_members.import_batch_id` อ้างตารางนี้
"""

VERSION = "025_stand_ops"
DESCRIPTION = "stand import/export bookkeeping tables"


async def upgrade(conn) -> None:
    await conn.execute("""
        CREATE TABLE IF NOT EXISTS stand.import_batches (
            id BIGSERIAL PRIMARY KEY,
            project_id BIGINT NOT NULL REFERENCES stand.projects(id) ON DELETE CASCADE,
            source_type TEXT NOT NULL
                CHECK (source_type IN ('file_upload','published_sheet')),
            source_ref TEXT,
            status TEXT NOT NULL DEFAULT 'dry_run'
                CHECK (status IN ('dry_run','validated','committing','done','failed')),
            stats JSONB NOT NULL DEFAULT '{}'::jsonb,
            created_by INT REFERENCES public.users(id) ON DELETE SET NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            completed_at TIMESTAMPTZ
        )
    """)

    await conn.execute("""
        CREATE INDEX IF NOT EXISTS idx_import_batches_project
            ON stand.import_batches (project_id, created_at DESC)
    """)

    await conn.execute("""
        CREATE TABLE IF NOT EXISTS stand.import_rows (
            id BIGSERIAL PRIMARY KEY,
            batch_id BIGINT NOT NULL REFERENCES stand.import_batches(id) ON DELETE CASCADE,
            sheet TEXT NOT NULL
                CHECK (sheet IN ('songs','frames','grids','lyrics','students','extras')),
            row_no INT NOT NULL,
            raw JSONB NOT NULL DEFAULT '{}'::jsonb,
            error_code TEXT,
            error_message TEXT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
    """)

    await conn.execute("""
        CREATE INDEX IF NOT EXISTS idx_import_rows_batch
            ON stand.import_rows (batch_id, sheet, row_no)
    """)

    await conn.execute("""
        CREATE TABLE IF NOT EXISTS stand.export_jobs (
            id BIGSERIAL PRIMARY KEY,
            project_id BIGINT NOT NULL REFERENCES stand.projects(id) ON DELETE CASCADE,
            layout_id BIGINT REFERENCES stand.layouts(id) ON DELETE SET NULL,
            kind TEXT NOT NULL
                CHECK (kind IN ('storyboard','inventory','packing','badge','songsheet')),
            format TEXT NOT NULL CHECK (format IN ('pdf','csv','zip','png')),
            scope JSONB NOT NULL DEFAULT '{}'::jsonb,
            status TEXT NOT NULL DEFAULT 'queued'
                CHECK (status IN ('queued','running','done','failed')),
            file_path TEXT,
            error TEXT,
            requested_by INT REFERENCES public.users(id) ON DELETE SET NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            completed_at TIMESTAMPTZ
        )
    """)

    await conn.execute("""
        CREATE INDEX IF NOT EXISTS idx_export_jobs_project
            ON stand.export_jobs (project_id, created_at DESC)
    """)
