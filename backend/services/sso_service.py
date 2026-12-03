"""
🔗 SSO — Pixel (RP) รับ identity จาก PIRIvoice (IdP)

เส้นทาง Zero-Click:
  client ไป PIRIvoice /app/sso/pixel → ได้ `ticket` (single-use) → redirect มาที่นี่
  POST /api/v1/auth/sso/exchange {ticket}
    → ฝั่งนี้ POST ไป {PIRIVOICE}/api/internal/sso/exchange + X-Internal-Service-Key
    → PIRIvoice อ่าน ticket ด้วย GETDEL (ใช้ได้ครั้งเดียว) → คืน identity
    → ฝั่งนี้ upsert user (ผูกด้วย pirivoice_user_id) → ออก access+refresh

⚠️ Least Privilege Role Mapping (ไม่แจกสิทธิ์โดยอัตโนมัติ):
  - is_super_admin / class_role == 'admin' → ยกระดับเป็น 'admin' ได้
  - เข้าใหม่ครั้งแรก → 'student' เสมอ
  - ห้าม downgrade designer/staff เดิมกลับเป็น 'student' (sync ข้อมูลอื่นอย่างเดียว)
"""
import asyncpg

from core.config import settings
from services import pirivoice_client


async def exchange_identity(ticket: str) -> dict | None:
    """POST ไป PIRIvoice แลก ticket เป็น identity — None ถ้า ticket ใช้ไปแล้ว/หมดอายุ/ปิด SSO."""
    if not settings.SSO_INTERNAL_SECRET:
        return None
    return await pirivoice_client.client.exchange_ticket(ticket)


def _is_admin(identity: dict) -> bool:
    return bool(identity.get("is_super_admin") or identity.get("class_role") == "admin")


def _map_role(identity: dict) -> str:
    """role สำหรับผู้ใช้ใหม่ — admin เฉพาะ super admin / role 'admin' ของ PIRIvoice · ที่เหลือ student."""
    return "admin" if _is_admin(identity) else "student"


def normalize_student_code(value) -> str | None:
    """student_code = student_id ถ้ามี ไม่งั้น username · normalized: strip + ตัด '.0' ท้าย (Excel float)."""
    if not value:
        return None
    s = str(value).strip()
    if s.endswith(".0"):
        s = s[:-2]
    return s or None


async def upsert_user(
    pool: asyncpg.Pool, identity: dict, forced_role: str | None = None,
) -> asyncpg.Record:
    """Upsert user ด้วย pirivoice_user_id · sync username/student_code/classroom/display_name.

    - `forced_role` (admin|designer|staff) → ใช้สำหรับ pre-provision (จาก admin ตั้งใจตั้ง)
    - ไม่มี `forced_role` → least-privilege: ยกระดับเป็น admin ได้, ห้าม downgrade designer/staff
    - row ที่ถูก soft-delete → **revive** (ไม่ INSERT ซ้ำ ซึ่งจะชน unique username/pirivoice_user_id)
      และให้ role ตามสิทธิ์ใหม่ (admin/student) ไม่คืน staff/designer เดิม
    """
    pirivoice_user_id = int(identity["pirivoice_user_id"])
    username = identity.get("username") or f"pv_{pirivoice_user_id}"
    student_code = normalize_student_code(identity.get("student_id") or identity.get("username"))
    display_name = identity.get("full_name")
    classroom = identity.get("classroom")

    async with pool.acquire() as conn:
        async with conn.transaction():
            row = await conn.fetchrow(
                "SELECT id, role, deleted_at FROM users WHERE pirivoice_user_id = $1",
                pirivoice_user_id,
            )
            if row is not None and row["deleted_at"] is None:
                if forced_role:
                    new_role = forced_role
                elif _is_admin(identity):
                    new_role = "admin"  # ยกระดับได้อย่างเดียว
                else:
                    new_role = row["role"]  # ห้าม downgrade designer/staff
                await conn.execute(
                    "UPDATE users SET username = $2, student_code = $3, classroom = $4,"
                    " display_name = $5, role = $6, updated_at = NOW() WHERE id = $1",
                    row["id"], username, student_code, classroom, display_name, new_role,
                )
            elif row is not None:
                # 🔁 soft-deleted เดิม — revive row เดิม (unique username/pirivoice_user_id ยังถูกจอง)
                # role = สิทธิ์ใหม่ตาม identity (student เว้นแต่ admin/forced) · bump token_version
                role = forced_role or _map_role(identity)
                await conn.execute(
                    "UPDATE users SET username = $2, student_code = $3, classroom = $4,"
                    " display_name = $5, role = $6, must_change_password = FALSE,"
                    " deleted_at = NULL, token_version = token_version + 1, updated_at = NOW()"
                    " WHERE id = $1",
                    row["id"], username, student_code, classroom, display_name, role,
                )
            else:
                role = forced_role or _map_role(identity)
                row = await conn.fetchrow(
                    "INSERT INTO users (username, display_name, role, pirivoice_user_id,"
                    " student_code, classroom, must_change_password)"
                    " VALUES ($1, $2, $3, $4, $5, $6, FALSE) RETURNING id",
                    username, display_name, role, pirivoice_user_id, student_code, classroom,
                )

            return await conn.fetchrow(
                "SELECT id, username, display_name, role, must_change_password, token_version,"
                " pirivoice_user_id FROM users WHERE id = $1",
                row["id"],
            )
