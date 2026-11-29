"""
007 — SSO + RBAC แบบ per-event + ปิดตาย access_code (Anti-Dump)

- users: +pirivoice_user_id (unique) +student_code +classroom +auth_provider ·
  password_hash ยอม NULL (บัญชี SSO ไม่มี password) · role จำกัด 4 ค่า
  · DB-enforce ว่าบัญชี SSO (pirivoice) ไม่มีทาง login ผ่าน password ได้
- event_members: ผูก designer/staff กับ event (สิทธิ์ per-event ไม่ global)
- seat_rosters: ลบ access_code (ตายทั้งระบบ) + normalize student_code

⚠️ เขียน idempotent (ADD/DROP COLUMN IF EXISTS + DO $$ guard constraint) เพราะ
   init_db สร้าง schema ฐานแล้วรัน migration ทั้งหมด ทั้ง fresh DB และ DB เดิม
"""
VERSION = "007_sso_rbac_antidump"
DESCRIPTION = "SSO identity columns + event_members + drop access_code"


async def upgrade(conn) -> None:
    # ── 1. users: identity columns ──
    await conn.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS pirivoice_user_id INT")
    await conn.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS student_code VARCHAR(32)")
    await conn.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS classroom TEXT")
    await conn.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_users_pirivoice_user_id"
        " ON users(pirivoice_user_id) WHERE pirivoice_user_id IS NOT NULL"
    )
    await conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_users_student_code ON users(student_code)"
    )

    # role จำกัด 4 ค่า + default 'student' (เดิม default 'staff' ไม่มี CHECK)
    await conn.execute("""
        DO $$
        BEGIN
          IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'chk_users_role') THEN
            ALTER TABLE users ADD CONSTRAINT chk_users_role
              CHECK (role IN ('admin','designer','staff','student'));
          END IF;
        END $$;
    """)
    await conn.execute("ALTER TABLE users ALTER COLUMN role SET DEFAULT 'student'")

    # auth_provider + password_hash เป็น legacy — บน schema ใหม่ init_db ตัดไปแล้ว (ดู 008)
    #  ⇒ guard ด้วยการมีอยู่ของคอลัมน์ password_hash (รันเฉพาะ DB เดิมที่ยังมี password)
    await conn.execute("""
        DO $$
        BEGIN
          IF EXISTS (SELECT 1 FROM information_schema.columns
                     WHERE table_name = 'users' AND column_name = 'password_hash') THEN
            ALTER TABLE users ADD COLUMN IF NOT EXISTS auth_provider TEXT NOT NULL DEFAULT 'local';
            ALTER TABLE users ALTER COLUMN password_hash DROP NOT NULL;
            IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'chk_users_auth_provider') THEN
              ALTER TABLE users ADD CONSTRAINT chk_users_auth_provider
                CHECK (auth_provider IN ('local','pirivoice'));
            END IF;
            IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'chk_users_password_auth') THEN
              ALTER TABLE users ADD CONSTRAINT chk_users_password_auth CHECK (
                (auth_provider = 'local' AND password_hash IS NOT NULL) OR
                (auth_provider = 'pirivoice' AND password_hash IS NULL)
              );
            END IF;
          END IF;
        END $$;
    """)

    # ── 2. event_members (สิทธิ์ designer/staff แบบ per-event) ──
    await conn.execute("""
        CREATE TABLE IF NOT EXISTS event_members (
            event_id INT NOT NULL REFERENCES events(id) ON DELETE CASCADE,
            user_id INT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            role TEXT NOT NULL CHECK (role IN ('designer','staff')),
            assigned_by INT REFERENCES users(id) ON DELETE SET NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (event_id, user_id)
        )
    """)
    await conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_event_members_user ON event_members(user_id)"
    )

    # ── 3. seat_rosters: drop access_code + normalize student_code ──
    await conn.execute("DROP INDEX IF EXISTS uq_rosters_access_active")
    await conn.execute("ALTER TABLE seat_rosters DROP COLUMN IF EXISTS access_code")
    await conn.execute(
        "UPDATE seat_rosters SET student_code = TRIM(student_code) WHERE student_code IS NOT NULL"
    )
    # Excel float → integer: "47075.0" → "47075" (รหัสจริงเป็นเลขล้วน ไม่มีจุดทศนิยม)
    await conn.execute(
        "UPDATE seat_rosters SET student_code = rtrim(rtrim(student_code, '0'), '.')"
        " WHERE student_code ~ '^[0-9]+\\.[0]+$'"
    )
