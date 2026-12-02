"""
023 — stand core (schema + projects/members/layouts/zones)

⚠️ เลข 022 ถูกใช้โดย Pixel (`022_remove_houses`) แล้ว → stand เริ่มที่ 023
⚠️ ทุกตารางอยู่ใน schema `stand` — แยกขาดจากตาราง Pixel (`public.*`)
   FK ภายใน stand เอง; อ้าง public.users(id) เฉพาะคอลัมน์ identity
"""

VERSION = "023_stand_core"
DESCRIPTION = "stand schema: projects, members, layouts, zones"


async def upgrade(conn) -> None:
    await conn.execute("CREATE SCHEMA IF NOT EXISTS stand")

    await conn.execute("""
        CREATE TABLE IF NOT EXISTS stand.projects (
            id BIGSERIAL PRIMARY KEY,
            slug TEXT NOT NULL UNIQUE CHECK (slug ~ '^[a-z0-9][a-z0-9-]{0,79}$'),
            name TEXT NOT NULL,
            house_name TEXT,
            color_hex TEXT CHECK (color_hex IS NULL OR color_hex ~ '^#[0-9A-Fa-f]{6}$'),
            academic_year TEXT,
            lifecycle TEXT NOT NULL DEFAULT 'preparation'
                CHECK (lifecycle IN ('preparation','rehearsal','lockdown','showcase')),
            celebration_message TEXT,
            watermark_enabled BOOLEAN NOT NULL DEFAULT TRUE,
            viewer_access_start TIMESTAMPTZ,
            viewer_access_end TIMESTAMPTZ,
            version INT NOT NULL DEFAULT 1,
            legacy_extras JSONB NOT NULL DEFAULT '{}'::jsonb,
            created_by INT REFERENCES public.users(id) ON DELETE SET NULL,
            updated_by INT REFERENCES public.users(id) ON DELETE SET NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            deleted_at TIMESTAMPTZ
        )
    """)

    await conn.execute("""
        CREATE INDEX IF NOT EXISTS idx_projects_active
            ON stand.projects (deleted_at) WHERE deleted_at IS NULL
    """)

    await conn.execute("""
        CREATE TABLE IF NOT EXISTS stand.members (
            project_id BIGINT NOT NULL REFERENCES stand.projects(id) ON DELETE CASCADE,
            user_id INT NOT NULL REFERENCES public.users(id) ON DELETE CASCADE,
            role TEXT NOT NULL DEFAULT 'student'
                CHECK (role IN ('head','designer','staff','student')),
            assigned_by INT REFERENCES public.users(id) ON DELETE SET NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            PRIMARY KEY (project_id, user_id)
        )
    """)

    await conn.execute("""
        CREATE INDEX IF NOT EXISTS idx_members_user ON stand.members (user_id)
    """)

    # แกน stand (ตาม stand-green): แถว = numeric (ล่าง→บน), หลัก = alpha (ซ้าย→ขวา)
    # ⚠️ ตรงข้ามกับ Pixel card-stunt (แถว = alpha, หลัก = numeric)
    await conn.execute("""
        CREATE TABLE IF NOT EXISTS stand.layouts (
            id BIGSERIAL PRIMARY KEY,
            project_id BIGINT NOT NULL REFERENCES stand.projects(id) ON DELETE CASCADE,
            name TEXT NOT NULL,
            rows INT NOT NULL CHECK (rows BETWEEN 1 AND 100),
            cols INT NOT NULL CHECK (cols BETWEEN 1 AND 100),
            row_direction TEXT NOT NULL DEFAULT 'bottom_to_top'
                CHECK (row_direction IN ('bottom_to_top','top_to_bottom')),
            col_direction TEXT NOT NULL DEFAULT 'left_to_right'
                CHECK (col_direction IN ('left_to_right','right_to_left')),
            row_label_style TEXT NOT NULL DEFAULT 'numeric'
                CHECK (row_label_style IN ('numeric','alpha')),
            col_label_style TEXT NOT NULL DEFAULT 'alpha'
                CHECK (col_label_style IN ('numeric','alpha')),
            row_label_prefix TEXT NOT NULL DEFAULT '',
            col_label_prefix TEXT NOT NULL DEFAULT '',
            seat_aspect_ratio DOUBLE PRECISION NOT NULL DEFAULT 1.0
                CHECK (seat_aspect_ratio BETWEEN 0.4 AND 2.5),
            blocked_seats JSONB NOT NULL DEFAULT '[]'::jsonb,
            order_index INT NOT NULL DEFAULT 0,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            deleted_at TIMESTAMPTZ,
            CONSTRAINT layouts_cells_cap CHECK (rows * cols <= 10000),
            UNIQUE (id, project_id)
        )
    """)

    await conn.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS uq_layouts_project_name
            ON stand.layouts (project_id, name) WHERE deleted_at IS NULL
    """)

    await conn.execute("""
        CREATE TABLE IF NOT EXISTS stand.zones (
            id BIGSERIAL PRIMARY KEY,
            layout_id BIGINT NOT NULL REFERENCES stand.layouts(id) ON DELETE CASCADE,
            name TEXT NOT NULL,
            cells JSONB NOT NULL DEFAULT '[]'::jsonb,
            color_hex TEXT CHECK (color_hex IS NULL OR color_hex ~ '^#[0-9A-Fa-f]{6}$'),
            order_index INT NOT NULL DEFAULT 0,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
    """)

    await conn.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS uq_zones_layout_name
            ON stand.zones (layout_id, name)
    """)
