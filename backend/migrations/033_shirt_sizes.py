"""033 — Shirt sizes (ชุดไซส์เสื้อหลายชุดตามร้าน + ไซส์รายคนราย event)

- shirt_size_sets / shirt_sizes = catalog กลาง (หลายชุดตามร้าน)
- event_shirt_settings = ชุดไซส์ที่แต่ละ event เลือกใช้ (หนึ่งชุดต่อ event)
- student_shirt_sizes = ไซส์ของนักเรียน 1 คนใน 1 event
  · key ด้วย pirivoice_user_id ก่อน fallback student_code (รองรับคนไม่มีบัญชี)
- soft delete ทุกตาราง · seed ชุด 'มาตรฐาน' ครั้งเดียว
"""

VERSION = "033_shirt_sizes"
DESCRIPTION = "ชุดไซส์เสื้อ (หลายชุด) + ไซส์รายคนราย event"


async def upgrade(conn) -> None:
    await conn.execute("""
        CREATE TABLE IF NOT EXISTS shirt_size_sets (
            id SERIAL PRIMARY KEY,
            name TEXT NOT NULL,
            note TEXT,
            sort_order INT NOT NULL DEFAULT 0,
            created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
            deleted_at TIMESTAMPTZ
        )
    """)
    await conn.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS uq_shirt_size_sets_name_active
            ON shirt_size_sets (lower(name))
            WHERE deleted_at IS NULL
    """)

    await conn.execute("""
        CREATE TABLE IF NOT EXISTS shirt_sizes (
            id SERIAL PRIMARY KEY,
            set_id INT NOT NULL REFERENCES shirt_size_sets(id),
            label TEXT NOT NULL,
            size_value TEXT,
            sort_order INT NOT NULL DEFAULT 0,
            note TEXT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
            deleted_at TIMESTAMPTZ
        )
    """)
    await conn.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS uq_shirt_sizes_label_active
            ON shirt_sizes (set_id, lower(label))
            WHERE deleted_at IS NULL
    """)
    await conn.execute("""
        CREATE INDEX IF NOT EXISTS idx_shirt_sizes_set
            ON shirt_sizes (set_id) WHERE deleted_at IS NULL
    """)

    await conn.execute("""
        CREATE TABLE IF NOT EXISTS event_shirt_settings (
            event_id INT PRIMARY KEY REFERENCES events(id) ON DELETE CASCADE,
            set_id INT NOT NULL REFERENCES shirt_size_sets(id),
            updated_by INT REFERENCES users(id) ON DELETE SET NULL,
            updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
    """)

    await conn.execute("""
        CREATE TABLE IF NOT EXISTS student_shirt_sizes (
            id SERIAL PRIMARY KEY,
            event_id INT NOT NULL REFERENCES events(id) ON DELETE CASCADE,
            pirivoice_user_id INT,
            student_code TEXT,
            student_name TEXT NOT NULL,
            classroom TEXT,
            size_id INT NOT NULL REFERENCES shirt_sizes(id),
            created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
            deleted_at TIMESTAMPTZ,
            CHECK (
                pirivoice_user_id IS NOT NULL
                OR (student_code IS NOT NULL AND student_code <> '')
            )
        )
    """)
    await conn.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS uq_student_shirt_size_user
            ON student_shirt_sizes (event_id, pirivoice_user_id)
            WHERE deleted_at IS NULL AND pirivoice_user_id IS NOT NULL
    """)
    await conn.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS uq_student_shirt_size_code
            ON student_shirt_sizes (event_id, student_code)
            WHERE deleted_at IS NULL AND student_code IS NOT NULL
    """)
    await conn.execute("""
        CREATE INDEX IF NOT EXISTS idx_student_shirt_size_event
            ON student_shirt_sizes (event_id) WHERE deleted_at IS NULL
    """)

    # ── seed ชุดเริ่มต้น (ครั้งเดียว) ───────────────────────────────
    from core.seed_shirt_sizes import ensure_default_shirt_size_set
    await ensure_default_shirt_size_set(conn)
