"""
📱 Student Viewer — ดึงโพยที่นั่งของตัวเอง (login บังคับ · ไม่รับ row/col/student_code จาก client)

แทนที่ `public/claim` (รหัสล็อกอิน) เดิม — ตอนนี้ผูกกับ `users.student_code` (จาก SSO) แทน
⇒ นักเรียนเห็นเฉพาะที่นั่งตัวเองใน event ที่มีชื่ออยู่ใน `seat_rosters` เท่านั้น
"""
import asyncpg

from core.exceptions import ForbiddenError, NotFoundError
from core.grid import StandGeometry, is_blocked
from services import public_service


async def _student_code(conn: asyncpg.Connection, user_id: int) -> str:
    """student_code ที่ normalize แล้วของ user — 403 ถ้าไม่มี (ยังไม่ได้ผูก/import)."""
    row = await conn.fetchrow(
        "SELECT student_code FROM users WHERE id = $1 AND deleted_at IS NULL", int(user_id),
    )
    if not row or not row["student_code"]:
        raise ForbiddenError("NOT_IN_ROSTER")
    return row["student_code"].strip()


async def _event_and_code(conn: asyncpg.Connection, user_id: int, slug: str):
    """(event_row, student_code) — ตรวจว่า event public + user มี student_code."""
    sc = await _student_code(conn, user_id)
    ev = await public_service._get_public_event(conn, slug)
    return ev, sc


async def _assert_in_roster(conn, event_id, student_code) -> None:
    ok = await conn.fetchval(
        "SELECT 1 FROM seat_rosters WHERE event_id = $1 AND student_code = $2 AND deleted_at IS NULL LIMIT 1",
        event_id, student_code,
    )
    if not ok:
        raise ForbiddenError("NOT_IN_ROSTER")


async def my_events(pool: asyncpg.Pool, user_id: int) -> list:
    """event ที่มีชื่อของ user ใน roster (public + published) — ไม่เปิดเผย event อื่น."""
    async with pool.acquire() as conn:
        sc = await _student_code(conn, user_id)
        rows = await conn.fetch(
            """
            SELECT DISTINCT ON (e.id) e.slug, e.name, e.event_date,
                   r.row_label, r.seat_label
            FROM seat_rosters r
            JOIN events e ON e.id = r.event_id
            WHERE r.student_code = $1 AND r.deleted_at IS NULL
              AND e.deleted_at IS NULL AND e.public_access_enabled
              AND e.published_version > 0 AND e.status != 'archived'
            ORDER BY e.id, r.id
            """,
            sc,
        )
    return [
        {
            "slug": r["slug"],
            "name": r["name"],
            "event_date": r["event_date"].isoformat() if r["event_date"] else None,
            "row_label": r["row_label"],
            "seat_label": r["seat_label"],
        }
        for r in rows
    ]


async def my_seat(pool: asyncpg.Pool, user_id: int, slug: str) -> dict:
    """โพยที่นั่งของ user ใน event นี้ — 403 NOT_IN_ROSTER ถ้าไม่มีชื่อ."""
    async with pool.acquire() as conn:
        ev, sc = await _event_and_code(conn, user_id, slug)
        roster = await conn.fetchrow(
            "SELECT stand_id, row_index, col_index, student_code, student_name FROM seat_rosters"
            " WHERE event_id = $1 AND student_code = $2 AND deleted_at IS NULL ORDER BY id LIMIT 1",
            ev["id"], sc,
        )
        if not roster:
            raise ForbiddenError("NOT_IN_ROSTER")
        stand = await conn.fetchrow(
            "SELECT * FROM stands WHERE id = $1 AND event_id = $2 AND deleted_at IS NULL",
            roster["stand_id"], ev["id"],
        )
        if not stand:
            raise NotFoundError("ไม่พบ stand ของที่นั่งนี้")
        g = StandGeometry(rows=stand["rows"], cols=stand["cols"], sub_rows=stand["sub_rows"],
                          sub_cols=stand["sub_cols"], row_direction=stand["row_direction"],
                          col_direction=stand["col_direction"])
        r0, c0 = roster["row_index"], roster["col_index"]
        if is_blocked(r0, c0, public_service._jsonb(stand["blocked_seats"])):
            raise NotFoundError("ที่นั่งนี้เป็นช่องปิด")
        return await public_service._build_seat(conn, ev, stand, g, r0, c0, roster)


async def version(pool: asyncpg.Pool, user_id: int, slug: str) -> dict:
    """published_version ของ event — ตรวจว่าอยู่ใน roster ก่อน (เล็ก < 100 bytes)."""
    async with pool.acquire() as conn:
        ev, sc = await _event_and_code(conn, user_id, slug)
        await _assert_in_roster(conn, ev["id"], sc)
        return {
            "published_version": ev["published_version"],
            "updated_at": ev["updated_at"].isoformat(),
        }


async def event_id_for_member(pool: asyncpg.Pool, user_id: int, slug: str) -> int:
    """event_id ถ้า user อยู่ใน roster ของงาน — ใช้เป็น gate ของ SSE live."""
    async with pool.acquire() as conn:
        ev, sc = await _event_and_code(conn, user_id, slug)
        await _assert_in_roster(conn, ev["id"], sc)
        return ev["id"]
