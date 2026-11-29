"""
008 — Pure PIRIvoice Module (ถอดรหัสผ่าน + ผูก seat_rosters กับ pirivoice_user_id)

- users: ลบ password_hash + auth_provider (single-provider) · ลบ seed/local เดิมที่ไม่มี
  pirivoice_user_id แล้วบังคับ pirivoice_user_id NOT NULL (ทุก user มาจาก PIRIvoice)
- seat_rosters: +pirivoice_user_id (nullable — import Excel ล่วงหน้า) + partial unique index

⚠️ เขียน idempotent (DROP COLUMN IF EXISTS + DO $$ guard) เหมือน 007 เพราะ init_db
   สร้าง schema ฐานแล้วรัน migration ทั้งหมด ทั้ง fresh DB และ DB เดิม
"""
VERSION = "008_pure_pirivoice"
DESCRIPTION = "drop password/auth_provider, pirivoice_user_id NOT NULL, roster pirivoice_user_id"


async def upgrade(conn) -> None:
    # ── 1. users: ถอดรหัสผ่าน + single-provider ──
    #    ลบ CHECK ที่ผูกกับ password_hash/auth_provider ก่อน (DROP COLUMN จะ drop ให้เอง แต่ explicit ปลอดภัยกว่า)
    await conn.execute("ALTER TABLE users DROP CONSTRAINT IF EXISTS chk_users_password_auth")
    await conn.execute("ALTER TABLE users DROP CONSTRAINT IF EXISTS chk_users_auth_provider")
    await conn.execute("ALTER TABLE users DROP COLUMN IF EXISTS password_hash")
    await conn.execute("ALTER TABLE users DROP COLUMN IF EXISTS auth_provider")

    # เก็บกวาด seed/local เดิมที่ไม่มี pirivoice_user_id (FK เป็น SET NULL / CASCADE ปลอดภัย)
    await conn.execute("DELETE FROM users WHERE pirivoice_user_id IS NULL")
    await conn.execute("ALTER TABLE users ALTER COLUMN pirivoice_user_id SET NOT NULL")

    # ── 2. seat_rosters: ผูกกับ pirivoice_user_id (partial unique — import Excel ล่วงหน้า = NULL) ──
    await conn.execute("ALTER TABLE seat_rosters ADD COLUMN IF NOT EXISTS pirivoice_user_id INT")
    await conn.execute("ALTER TABLE seat_rosters ADD COLUMN IF NOT EXISTS classroom TEXT")
    await conn.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_rosters_event_pirivoice_active"
        " ON seat_rosters(event_id, pirivoice_user_id)"
        " WHERE deleted_at IS NULL AND pirivoice_user_id IS NOT NULL"
    )
