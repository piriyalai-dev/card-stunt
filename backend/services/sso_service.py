"""
🔗 SSO — Pixel (RP) รับ identity จาก PIRIvoice (IdP)

เส้นทาง Zero-Click:
  client ไป PIRIvoice /app/sso/pixel → ได้ `ticket` (single-use) → redirect มาที่นี่
  POST /api/v1/auth/sso/exchange {ticket}
    → ฝั่งนี้ POST ไป {PIRIVOICE_SSO_EXCHANGE_URL} + X-Internal-Service-Key
    → PIRIvoice อ่าน ticket ด้วย GETDEL (ใช้ได้ครั้งเดียว) → คืน identity
    → ฝั่งนี้ upsert user (ผูกด้วย pirivoice_user_id) → ออก access+refresh

⚠️ PIRIVOICE_SSO_EXCHANGE_URL / SSO_INTERNAL_SECRET ว่าง = ปิด SSO (endpoint ตอบ 404)
"""
import httpx

import asyncpg

from core.config import settings


async def exchange_identity(ticket: str) -> dict | None:
    """POST ไป PIRIvoice แลก ticket เป็น identity — None ถ้า ticket ใช้ไปแล้ว/หมดอายุ/ปิด SSO."""
    if not settings.PIRIVOICE_SSO_EXCHANGE_URL or not settings.SSO_INTERNAL_SECRET:
        return None

    async with httpx.AsyncClient(timeout=10.0) as client:
        try:
            resp = await client.post(
                settings.PIRIVOICE_SSO_EXCHANGE_URL,
                json={"ticket": ticket},
                headers={"X-Internal-Service-Key": settings.SSO_INTERNAL_SECRET},
            )
        except httpx.HTTPError:
            return None

    if resp.status_code != 200:
        return None
    try:
        return resp.json()
    except ValueError:
        return None


def _map_role(identity: dict) -> str:
    """Least Privilege — เฉพาะ super admin / role 'admin' ของ PIRIvoice → admin · ที่เหลือ student.

    ⚠️ designer/staff **ไม่ถูกแจกอัตโนมัติ** — admin ของ Pixel ต้องเพิ่มเข้า `event_members` เอง
       (กันครู/สภาสีอื่นแอบเปิดดูแบบแปรอักษรของสีอื่น)
    """
    if identity.get("is_super_admin") or identity.get("class_role") == "admin":
        return "admin"
    return "student"


async def upsert_user(pool: asyncpg.Pool, identity: dict) -> asyncpg.Record:
    """Upsert user ด้วย pirivoice_user_id · sync student_code/classroom/display_name/role →
    คืน user record (มี token_version สำหรับ mint token)."""
    pirivoice_user_id = int(identity["pirivoice_user_id"])
    role = _map_role(identity)
    student_code = identity.get("student_id") or identity.get("username")
    display_name = identity.get("full_name")
    classroom = identity.get("classroom")

    async with pool.acquire() as conn:
        async with conn.transaction():
            row = await conn.fetchrow(
                "SELECT id FROM users WHERE pirivoice_user_id = $1 AND deleted_at IS NULL",
                pirivoice_user_id,
            )
            if row:
                await conn.execute(
                    "UPDATE users SET student_code = $2, classroom = $3, display_name = $4,"
                    " role = $5, updated_at = NOW() WHERE id = $1",
                    row["id"], student_code, classroom, display_name, role,
                )
            else:
                username = identity.get("username") or f"pv_{pirivoice_user_id}"
                row = await conn.fetchrow(
                    "INSERT INTO users (username, password_hash, display_name, role,"
                    " pirivoice_user_id, student_code, classroom, auth_provider, must_change_password)"
                    " VALUES ($1, NULL, $2, $3, $4, $5, $6, 'pirivoice', FALSE) RETURNING id",
                    username, display_name, role, pirivoice_user_id, student_code, classroom,
                )

            return await conn.fetchrow(
                "SELECT id, username, display_name, role, must_change_password, token_version"
                " FROM users WHERE id = $1",
                row["id"],
            )
