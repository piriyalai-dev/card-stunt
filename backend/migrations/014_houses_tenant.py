"""
014 — multi-tenant foundation: houses + house_members + events.project_mode/house_id

- `houses` — คณะสี (tenant) ของโหมดแสตนเชียร์ · 1 instance รองรับหลายคณะแยกเด็ดขาด
- `house_members` — user ↔ house + บทบาทภายใน house (head/designer/staff/student)
- `events.project_mode` — 'card_stunt' (ของเดิม, global) | 'cheering_stand' (house-scoped)
- `events.house_id` — nullable FK → houses (NULL สำหรับโหมด card_stunt)

⚠️ เขียน idempotent (CREATE TABLE IF NOT EXISTS + ADD COLUMN IF NOT EXISTS) เพราะ
   init_db สร้าง schema ฐานแล้วรัน migration ทั้งหมด ทั้ง fresh DB และ DB เดิม
"""
VERSION = "014_houses_tenant"
DESCRIPTION = "houses + house_members + events.project_mode/house_id (multi-tenant cheering)"


async def upgrade(conn) -> None:
    # ── 1. houses ──
    await conn.execute("""
        CREATE TABLE IF NOT EXISTS houses (
            id SERIAL PRIMARY KEY,
            slug TEXT NOT NULL UNIQUE CHECK (slug ~ '^[a-z0-9][a-z0-9-]{0,79}$'),
            name TEXT NOT NULL,
            color_hex TEXT CHECK (color_hex IS NULL OR color_hex ~ '^#[0-9A-Fa-f]{6}$'),
            created_by INT REFERENCES users(id) ON DELETE SET NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
            deleted_at TIMESTAMPTZ
        )
    """)

    # ── 2. house_members ──
    await conn.execute("""
        CREATE TABLE IF NOT EXISTS house_members (
            house_id INT NOT NULL REFERENCES houses(id) ON DELETE CASCADE,
            user_id INT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            role TEXT NOT NULL DEFAULT 'student' CHECK (role IN ('head','designer','staff','student')),
            assigned_by INT REFERENCES users(id) ON DELETE SET NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (house_id, user_id)
        )
    """)
    await conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_house_members_user ON house_members(user_id)"
    )

    # ── 3. events.project_mode + house_id ──
    await conn.execute(
        "ALTER TABLE events ADD COLUMN IF NOT EXISTS"
        " project_mode TEXT NOT NULL DEFAULT 'card_stunt'"
        " CHECK (project_mode IN ('card_stunt','cheering_stand'))"
    )
    await conn.execute(
        "ALTER TABLE events ADD COLUMN IF NOT EXISTS"
        " house_id INT REFERENCES houses(id) ON DELETE SET NULL"
    )
