"""📍 Positions (ตำแหน่ง/ฝ่าย) — global list + ผูกคนราย event

- positions = global (ใช้ร่วมทุก event) · 'ขึ้นนั่ง'(seated) derive จาก seat_rosters
- 'สำรอง'(reserve) เป็นตำแหน่งพิเศษ seed ไว้ + มี assignment จริง + สลับกับคนขึ้นนั่งได้
- position_assignments = ราย event · 1 คนมีได้หลายตำแหน่ง
"""
import asyncio
from datetime import datetime
from zoneinfo import ZoneInfo

import asyncpg
from openpyxl.utils import get_column_letter

from core.exceptions import ConflictError, NotFoundError, ValidationError
from core.logger import AuditLogger
from core.rbac import is_pilot_event, require_event_permission, require_field_grant, require_permission, require_pilot_grant
from core.seed_positions import ensure_system_positions
from services import (
    field_assignments_service, pirivoice_client, position_export, seat_checklist_export,
    shirt_sizes_service, sso_service, student_directory,
)

POSITION_COLS = "id, name, system_key, color, sort_order, note, created_at, updated_at"
SEATED_KEY = "seated"
RESERVE_KEY = "reserve"


# ── helpers ─────────────────────────────────────────────────────────

def _out(row) -> dict:
    return {
        "id": row["id"],
        "name": row["name"],
        "system_key": row["system_key"],
        "is_system": row["system_key"] is not None,
        "color": row["color"],
        "sort_order": row["sort_order"],
        "note": row["note"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


async def _get_position(conn, position_id: int):
    row = await conn.fetchrow(
        f"SELECT {POSITION_COLS} FROM positions WHERE id = $1 AND deleted_at IS NULL",
        position_id,
    )
    if not row:
        raise NotFoundError("ไม่พบตำแหน่ง")
    return row


async def _get_system_position(conn, system_key: str):
    row = await conn.fetchrow(
        f"SELECT {POSITION_COLS} FROM positions"
        " WHERE system_key = $1 AND deleted_at IS NULL",
        system_key,
    )
    if not row:
        await ensure_system_positions(conn)
        row = await conn.fetchrow(
            f"SELECT {POSITION_COLS} FROM positions"
            " WHERE system_key = $1 AND deleted_at IS NULL",
            system_key,
        )
    if not row:
        raise NotFoundError("ไม่พบตำแหน่งระบบ")
    return row


async def _ensure_event(conn, event_id: int) -> None:
    """event ต้องมีจริงและไม่ถูกลบ — กัน FK violation กลายเป็น 500"""
    ok = await conn.fetchval(
        "SELECT 1 FROM events WHERE id = $1 AND deleted_at IS NULL", event_id,
    )
    if not ok:
        raise NotFoundError("ไม่พบ event")


def _snapshot(identity: dict, user_id: int) -> dict:
    student_code = sso_service.normalize_student_code(
        identity.get("student_id") or identity.get("username")
    )
    return {
        "pirivoice_user_id": user_id,
        "student_code": student_code,
        "student_name": identity.get("full_name") or identity.get("username") or f"pv_{user_id}",
        "nickname": identity.get("nickname"),
        "classroom": identity.get("classroom"),
    }


async def _identity_or_404(user_id: int) -> dict:
    identity = await pirivoice_client.client.get_user_strict(user_id)
    if identity is None:
        raise NotFoundError("ไม่พบผู้ใช้ใน PIRIvoice")
    return _snapshot(identity, user_id)


def _member_from_row(row) -> dict:
    return {
        "pirivoice_user_id": row["pirivoice_user_id"],
        "student_code": row["student_code"],
        "student_name": row["student_name"],
        "nickname": row["nickname"],
        "classroom": row["classroom"],
        "note": row["note"],
        "seat_label": row["seat_label"],
    }


# ── positions (global) ──────────────────────────────────────────────

async def list_positions(pool: asyncpg.Pool, actor_id: int, event_id: int | None = None) -> list:
    """รายการตำแหน่งทั้งหมด · ถ้าระบุ event → มี member_count ของงานนั้น"""
    async with pool.acquire() as conn:
        if event_id is None:
            await require_permission(conn, actor_id, "VIEW_ROSTERS")
        else:
            await require_event_permission(conn, actor_id, event_id, "VIEW_ROSTERS")
        await ensure_system_positions(conn)

        if event_id is None:
            rows = await conn.fetch(
                f"SELECT {POSITION_COLS}, 0::int AS member_count FROM positions"
                " WHERE deleted_at IS NULL ORDER BY sort_order, id"
            )
            return [{**_out(r), "member_count": 0} for r in rows]

        await _ensure_event(conn, event_id)
        # repeatable read — counts/ที่นั่งต้องเห็น snapshot เดียวกัน (กัน swap commit คั่นกลาง)
        async with conn.transaction(isolation="repeatable_read", readonly=True):
            await require_pilot_grant(conn, actor_id, event_id, "roster.read")
            rows = await conn.fetch(
                f"""
                SELECT p.id, p.name, p.system_key, p.color, p.sort_order, p.note,
                       p.created_at, p.updated_at,
                       COALESCE(a.cnt, 0)::int AS member_count
                FROM positions p
                LEFT JOIN (
                    SELECT position_id, COUNT(*)::int AS cnt
                    FROM position_assignments
                    WHERE event_id = $1 AND deleted_at IS NULL
                    GROUP BY position_id
                ) a ON a.position_id = p.id
                WHERE p.deleted_at IS NULL
                ORDER BY p.sort_order, p.id
                """,
                event_id,
            )
            seated_count = await conn.fetchval(
                "SELECT COUNT(*)::int FROM seat_rosters"
                " WHERE event_id = $1 AND deleted_at IS NULL",
                event_id,
            )
        out = []
        for r in rows:
            item = {**_out(r), "member_count": r["member_count"]}
            if r["system_key"] == SEATED_KEY:
                item["member_count"] = seated_count or 0
            out.append(item)
        return out


async def create_position(pool: asyncpg.Pool, actor_id: int, data: dict) -> dict:
    async with pool.acquire() as conn:
        async with conn.transaction():
            await require_permission(conn, actor_id, "MANAGE_ROSTERS")
            name = data["name"].strip()
            if not name:
                raise ValidationError("ชื่อตำแหน่งห้ามว่าง")
            try:
                pid = await conn.fetchval(
                    "INSERT INTO positions (name, color, sort_order, note)"
                    " VALUES ($1,$2,$3,$4) RETURNING id",
                    name, data.get("color"),
                    data.get("sort_order", 0), data.get("note"),
                )
            except asyncpg.UniqueViolationError:
                raise ConflictError("มีตำแหน่งชื่อนี้อยู่แล้ว")
            await AuditLogger("positions").log(
                conn, "CREATE_POSITION", str(actor_id), "web",
                user_id=actor_id, entity_type="position", entity_id=str(pid),
                new_values={"name": data["name"]},
            )
            row = await conn.fetchrow(
                f"SELECT {POSITION_COLS} FROM positions WHERE id = $1", pid,
            )
    return _out(row)


async def update_position(pool: asyncpg.Pool, actor_id: int, position_id: int, data: dict) -> dict:
    async with pool.acquire() as conn:
        async with conn.transaction():
            await require_permission(conn, actor_id, "MANAGE_ROSTERS")
            row = await _get_position(conn, position_id)
            if row["system_key"] is not None:
                raise ValidationError("ตำแหน่งระบบแก้ไขไม่ได้")

            sets, params = [], []
            for col in ("name", "color", "sort_order", "note"):
                if col in data:
                    value = data[col]
                    if col in ("name", "sort_order") and value is None:
                        raise ValidationError(f"{col} ห้ามว่าง")
                    if col == "name":
                        value = value.strip()
                        if not value:
                            raise ValidationError("ชื่อตำแหน่งห้ามว่าง")
                    params.append(value)
                    sets.append(f"{col} = ${len(params)}")
            if sets:
                sets.append("updated_at = NOW()")
                params.append(position_id)
                try:
                    await conn.execute(
                        f"UPDATE positions SET {', '.join(sets)} WHERE id = ${len(params)}",
                        *params,
                    )
                except asyncpg.UniqueViolationError:
                    raise ConflictError("มีตำแหน่งชื่อนี้อยู่แล้ว")
            await AuditLogger("positions").log(
                conn, "UPDATE_POSITION", str(actor_id), "web",
                user_id=actor_id, entity_type="position", entity_id=str(position_id),
                old_values={"name": row["name"]}, new_values=data,
            )
            out = await conn.fetchrow(
                f"SELECT {POSITION_COLS} FROM positions WHERE id = $1", position_id,
            )
    return _out(out)


async def delete_position(pool: asyncpg.Pool, actor_id: int, position_id: int) -> None:
    async with pool.acquire() as conn:
        async with conn.transaction():
            await require_permission(conn, actor_id, "MANAGE_ROSTERS")
            row = await _get_position(conn, position_id)
            if row["system_key"] is not None:
                raise ValidationError("ตำแหน่งระบบลบไม่ได้")
            # soft delete เฉพาะ position — assignments เก็บไว้ (join positions.deleted_at IS NULL)
            await conn.execute(
                "UPDATE positions SET deleted_at = NOW(), updated_at = NOW() WHERE id = $1",
                position_id,
            )
            await AuditLogger("positions").log(
                conn, "DELETE_POSITION", str(actor_id), "web",
                user_id=actor_id, entity_type="position", entity_id=str(position_id),
                old_values={"name": row["name"]},
            )


# ── state / members ─────────────────────────────────────────────────

async def get_state(pool: asyncpg.Pool, actor_id: int, event_id: int) -> dict:
    async with pool.acquire() as conn, conn.transaction(isolation="repeatable_read", readonly=True):
        await require_event_permission(conn, actor_id, event_id, "VIEW_ROSTERS")
        await _ensure_event(conn, event_id)
        await require_pilot_grant(conn, actor_id, event_id, "roster.read")
        assignments = await conn.fetch(
            "SELECT pa.pirivoice_user_id, pa.position_id"
            " FROM position_assignments pa"
            " JOIN positions p ON p.id = pa.position_id AND p.deleted_at IS NULL"
            " WHERE pa.event_id = $1 AND pa.deleted_at IS NULL",
            event_id,
        )
        seated = await conn.fetch(
            "SELECT pirivoice_user_id, student_code, seat_label, classroom"
            " FROM seat_rosters WHERE event_id = $1 AND deleted_at IS NULL",
            event_id,
        )
    return {
        "assignments": [dict(r) for r in assignments],
        "seated": [dict(r) for r in seated],
    }


async def list_members(
    pool: asyncpg.Pool, actor_id: int, event_id: int, position_id: int, q: str | None = None,
) -> list:
    async with pool.acquire() as conn, conn.transaction(isolation="repeatable_read", readonly=True):
        await require_event_permission(conn, actor_id, event_id, "VIEW_ROSTERS")
        await _ensure_event(conn, event_id)
        await require_pilot_grant(conn, actor_id, event_id, "roster.read")
        position = await _get_position(conn, position_id)

        params: list = [event_id]
        where = ["event_id = $1", "deleted_at IS NULL"]
        if position["system_key"] == SEATED_KEY:
            if q and q.strip():
                params.append(f"%{q.strip()}%")
                n = len(params)
                where.append(
                    f"(student_name ILIKE ${n} OR COALESCE(student_code,'') ILIKE ${n}"
                    f" OR COALESCE(classroom,'') ILIKE ${n})"
                )
            rows = await conn.fetch(
                "SELECT pirivoice_user_id, student_code, student_name,"
                " NULL::text AS nickname, classroom, note, seat_label"
                f" FROM seat_rosters WHERE {' AND '.join(where)}"
                " ORDER BY row_index, col_index",
                *params,
            )
        else:
            params.append(position_id)
            where.append(f"position_id = ${len(params)}")
            if q and q.strip():
                params.append(f"%{q.strip()}%")
                n = len(params)
                where.append(
                    f"(student_name ILIKE ${n} OR COALESCE(student_code,'') ILIKE ${n}"
                    f" OR COALESCE(classroom,'') ILIKE ${n})"
                )
            rows = await conn.fetch(
                "SELECT pirivoice_user_id, student_code, student_name, nickname,"
                " classroom, note, NULL::text AS seat_label"
                f" FROM position_assignments WHERE {' AND '.join(where)}"
                " ORDER BY classroom NULLS LAST, student_name",
                *params,
            )
    return [_member_from_row(r) for r in rows]


async def add_member(
    pool: asyncpg.Pool, actor_id: int, event_id: int, position_id: int, user_id: int,
) -> dict:
    # 🔒 เช็คสิทธิ์ก่อนยิง PIRIvoice — กัน user-existence oracle / external IO จากคนไม่มีสิทธิ์
    async with pool.acquire() as conn:
        await require_event_permission(conn, actor_id, event_id, "MANAGE_ROSTERS")
        await require_pilot_grant(conn, actor_id, event_id, "roster.manage")

    snapped = await _identity_or_404(user_id)
    async with pool.acquire() as conn:
        async with conn.transaction():
            await require_event_permission(conn, actor_id, event_id, "MANAGE_ROSTERS")
            await _ensure_event(conn, event_id)
            await require_pilot_grant(conn, actor_id, event_id, "roster.manage", lock=True)
            position = await _get_position(conn, position_id)
            if position["system_key"] == SEATED_KEY:
                raise ValidationError("ตำแหน่งขึ้นนั่งแก้ไขจากระบบที่นั่งเท่านั้น")
            if position["system_key"] == RESERVE_KEY:
                seated = await conn.fetchval(
                    "SELECT 1 FROM seat_rosters WHERE event_id = $1 AND deleted_at IS NULL"
                    " AND (pirivoice_user_id = $2"
                    "      OR (student_code IS NOT NULL AND student_code = $3))",
                    event_id, user_id, snapped["student_code"],
                )
                if seated:
                    raise ValidationError("คนนี้ขึ้นนั่งอยู่ — ใช้ปุ่มสลับกับคนขึ้นนั่ง")

            await conn.execute(
                """
                INSERT INTO position_assignments
                    (event_id, position_id, pirivoice_user_id, student_code,
                     student_name, nickname, classroom)
                VALUES ($1,$2,$3,$4,$5,$6,$7)
                ON CONFLICT (event_id, position_id, pirivoice_user_id)
                    WHERE deleted_at IS NULL
                DO UPDATE SET student_code = EXCLUDED.student_code,
                              student_name = EXCLUDED.student_name,
                              nickname = EXCLUDED.nickname,
                              classroom = EXCLUDED.classroom,
                              updated_at = NOW()
                """,
                event_id, position_id, user_id, snapped["student_code"],
                snapped["student_name"], snapped["nickname"], snapped["classroom"],
            )
            await AuditLogger("positions").log(
                conn, "ADD_POSITION_MEMBER", str(actor_id), "web",
                user_id=actor_id, entity_type="position", entity_id=str(position_id),
                new_values={"pirivoice_user_id": user_id, "event_id": event_id},
            )
    return {**snapped, "note": None, "seat_label": None}


async def remove_member(
    pool: asyncpg.Pool, actor_id: int, event_id: int, position_id: int, user_id: int,
) -> None:
    async with pool.acquire() as conn:
        async with conn.transaction():
            await require_event_permission(conn, actor_id, event_id, "MANAGE_ROSTERS")
            await require_pilot_grant(conn, actor_id, event_id, "roster.manage", lock=True)
            position = await _get_position(conn, position_id)
            if position["system_key"] == SEATED_KEY:
                raise ValidationError("ตำแหน่งขึ้นนั่งแก้ไขจากระบบที่นั่งเท่านั้น")
            status = await conn.execute(
                "UPDATE position_assignments SET deleted_at = NOW(), updated_at = NOW()"
                " WHERE event_id = $1 AND position_id = $2 AND pirivoice_user_id = $3"
                " AND deleted_at IS NULL",
                event_id, position_id, user_id,
            )
            if status == "UPDATE 0":
                raise NotFoundError("ไม่พบสมาชิกในตำแหน่งนี้")
            await AuditLogger("positions").log(
                conn, "REMOVE_POSITION_MEMBER", str(actor_id), "web",
                user_id=actor_id, entity_type="position", entity_id=str(position_id),
                old_values={"pirivoice_user_id": user_id, "event_id": event_id},
            )


async def set_student_positions(
    pool: asyncpg.Pool, actor_id: int, event_id: int, user_id: int, position_ids: list[int],
) -> dict:
    """replace ตำแหน่งที่ไม่ใช่ seated ทั้งชุด (1 คนมีหลายตำแหน่งได้)"""
    desired = sorted(set(int(pid) for pid in position_ids))
    # 🔒 เช็คสิทธิ์ก่อนยิง PIRIvoice — กัน user-existence oracle / external IO จากคนไม่มีสิทธิ์
    async with pool.acquire() as conn:
        await require_event_permission(conn, actor_id, event_id, "MANAGE_ROSTERS")
        await require_pilot_grant(conn, actor_id, event_id, "roster.manage")

    snapped = await _identity_or_404(user_id)

    async with pool.acquire() as conn:
        async with conn.transaction():
            await require_event_permission(conn, actor_id, event_id, "MANAGE_ROSTERS")
            await _ensure_event(conn, event_id)
            await require_pilot_grant(conn, actor_id, event_id, "roster.manage", lock=True)

            if desired:
                rows = await conn.fetch(
                    "SELECT id, system_key FROM positions"
                    " WHERE id = ANY($1::int[]) AND deleted_at IS NULL",
                    desired,
                )
                found = {r["id"]: r["system_key"] for r in rows}
                missing = [pid for pid in desired if pid not in found]
                if missing:
                    raise ValidationError(f"ไม่พบตำแหน่ง: {missing}")
                if any(key == SEATED_KEY for key in found.values()):
                    raise ValidationError("ตำแหน่งขึ้นนั่งแก้ไขจากระบบที่นั่งเท่านั้น")
                if any(key == RESERVE_KEY for key in found.values()):
                    seated = await conn.fetchval(
                        "SELECT 1 FROM seat_rosters WHERE event_id = $1 AND deleted_at IS NULL"
                        " AND (pirivoice_user_id = $2"
                        "      OR (student_code IS NOT NULL AND student_code = $3))",
                        event_id, user_id, snapped["student_code"],
                    )
                    if seated:
                        raise ValidationError("คนนี้ขึ้นนั่งอยู่ — ใช้ปุ่มสลับกับคนขึ้นนั่ง")

            existing_rows = await conn.fetch(
                "SELECT position_id FROM position_assignments"
                " WHERE event_id = $1 AND pirivoice_user_id = $2 AND deleted_at IS NULL",
                event_id, user_id,
            )
            existing = {r["position_id"] for r in existing_rows}
            to_add = [pid for pid in desired if pid not in existing]
            to_remove = [pid for pid in existing if pid not in set(desired)]

            for pid in to_add:
                await conn.execute(
                    """
                    INSERT INTO position_assignments
                        (event_id, position_id, pirivoice_user_id, student_code,
                         student_name, nickname, classroom)
                    VALUES ($1,$2,$3,$4,$5,$6,$7)
                    ON CONFLICT (event_id, position_id, pirivoice_user_id)
                        WHERE deleted_at IS NULL
                    DO UPDATE SET student_code = EXCLUDED.student_code,
                                  student_name = EXCLUDED.student_name,
                                  nickname = EXCLUDED.nickname,
                                  classroom = EXCLUDED.classroom,
                                  deleted_at = NULL, updated_at = NOW()
                    """,
                    event_id, pid, user_id, snapped["student_code"],
                    snapped["student_name"], snapped["nickname"], snapped["classroom"],
                )
            if to_remove:
                await conn.execute(
                    "UPDATE position_assignments SET deleted_at = NOW(), updated_at = NOW()"
                    " WHERE event_id = $1 AND pirivoice_user_id = $2"
                    " AND position_id = ANY($3::int[]) AND deleted_at IS NULL",
                    event_id, user_id, to_remove,
                )

            await AuditLogger("positions").log(
                conn, "SET_STUDENT_POSITIONS", str(actor_id), "web",
                user_id=actor_id, entity_type="position_assignment", entity_id=str(user_id),
                new_values={"event_id": event_id, "position_ids": desired},
            )
    return {"pirivoice_user_id": user_id, "position_ids": desired}


# ── swap reserve ↔ seated ──────────────────────────────────────────

async def swap_reserve_seated(
    pool: asyncpg.Pool, actor_id: int, event_id: int,
    seated_user_id: int, reserve_user_id: int,
) -> dict:
    """สลับคนสำรองขึ้นนั่งแทนคนที่ขึ้นนั่งอยู่ · คนเดิมย้ายไปสำรอง

    - เปลี่ยนเฉพาะแถว seat_rosters + assignment 'reserve'
    - ตำแหน่งฝ่ายอื่นของแต่ละคนคงเดิม
    """
    if seated_user_id == reserve_user_id:
        raise ValidationError("ไม่สามารถสลับคนเดียวกันได้")

    from services.events_service import _bump_version

    effects = None
    async with pool.acquire() as conn:
        async with conn.transaction():
            await require_event_permission(conn, actor_id, event_id, "MANAGE_ROSTERS")
            await _ensure_event(conn, event_id)
            await conn.execute("SELECT pg_advisory_xact_lock(73002, $1)", event_id)
            await require_pilot_grant(
                conn, actor_id, event_id, "roster.manage", lock=True, event_lock="FOR UPDATE",
            )
            reserve_position = await _get_system_position(conn, RESERVE_KEY)

            seat = await conn.fetchrow(
                "SELECT id, pirivoice_user_id, student_code, student_name, classroom,"
                " seat_label, note FROM seat_rosters"
                " WHERE event_id = $1 AND pirivoice_user_id = $2 AND deleted_at IS NULL"
                " FOR UPDATE",
                event_id, seated_user_id,
            )
            if not seat:
                raise NotFoundError("คนที่เลือกยังไม่ได้ขึ้นนั่ง")

            reserve_assign = await conn.fetchrow(
                "SELECT id, pirivoice_user_id, student_code, student_name, nickname,"
                " classroom, note FROM position_assignments"
                " WHERE event_id = $1 AND position_id = $2 AND pirivoice_user_id = $3"
                " AND deleted_at IS NULL FOR UPDATE",
                event_id, reserve_position["id"], reserve_user_id,
            )
            if not reserve_assign:
                raise ValidationError("คนที่เลือกไม่ได้อยู่ตำแหน่งสำรอง")

            # ตรวจทั้ง user id และ student_code — seat_rosters จาก import มี pirivoice_user_id = NULL
            already_seated = await conn.fetchval(
                "SELECT 1 FROM seat_rosters"
                " WHERE event_id = $1 AND deleted_at IS NULL"
                " AND (pirivoice_user_id = $2"
                "      OR (student_code IS NOT NULL AND student_code = $3))",
                event_id, reserve_user_id, reserve_assign["student_code"],
            )
            if already_seated:
                raise ValidationError("คนสำรองคนนี้ขึ้นนั่งอยู่แล้ว")

            # 1) คนสำรองได้ที่นั่งเดิม (note ของคนสำรองติดไปกับที่นั่ง)
            try:
                await conn.execute(
                    "UPDATE seat_rosters SET pirivoice_user_id = $1, student_code = $2,"
                    " student_name = $3, classroom = $4, note = $5, updated_at = NOW()"
                    " WHERE id = $6",
                    reserve_user_id, reserve_assign["student_code"],
                    reserve_assign["student_name"], reserve_assign["classroom"],
                    reserve_assign["note"], seat["id"],
                )
            except asyncpg.UniqueViolationError:
                raise ConflictError(
                    "รหัสนักเรียนซ้ำกับที่นั่งอื่น — ตรวจสอบรายชื่อที่ import"
                )
            # 2) คนเดิมย้ายไปสำรอง (snapshot จากแถวที่นั่งเดิม)
            await conn.execute(
                "UPDATE position_assignments SET deleted_at = NOW(), updated_at = NOW()"
                " WHERE id = $1",
                reserve_assign["id"],
            )
            await conn.execute(
                """
                INSERT INTO position_assignments
                    (event_id, position_id, pirivoice_user_id, student_code,
                     student_name, nickname, classroom, note)
                VALUES ($1,$2,$3,$4,$5,$6,$7,$8)
                ON CONFLICT (event_id, position_id, pirivoice_user_id)
                    WHERE deleted_at IS NULL
                DO UPDATE SET student_code = EXCLUDED.student_code,
                              student_name = EXCLUDED.student_name,
                              nickname = EXCLUDED.nickname,
                              classroom = EXCLUDED.classroom,
                              note = EXCLUDED.note,
                              deleted_at = NULL, updated_at = NOW()
                """,
                event_id, reserve_position["id"], seated_user_id,
                seat["student_code"], seat["student_name"], None,
                seat["classroom"], seat["note"],
            )
            await _bump_version(conn, event_id)
            await AuditLogger("positions").log(
                conn, "SWAP_RESERVE_SEATED", str(actor_id), "web",
                user_id=actor_id, entity_type="seat_roster", entity_id=str(seat["id"]),
                old_values={
                    "seated_user_id": seated_user_id,
                    "reserve_user_id": reserve_user_id,
                    "seat_label": seat["seat_label"],
                },
                new_values={
                    "seated_user_id": reserve_user_id,
                    "reserve_user_id": seated_user_id,
                },
            )
            effects = await field_assignments_service.reconcile_assignments(
                conn, event_id, actor_id, reason="reserve_swap",
            )
    await field_assignments_service.publish_effects(event_id, effects)
    return {
        "event_id": event_id,
        "seat_label": seat["seat_label"],
        "seated_user_id": reserve_user_id,
        "reserve_user_id": seated_user_id,
    }


# ── Excel export ────────────────────────────────────────────────────

async def export_positions(
    pool: asyncpg.Pool, actor_id: int, event_id: int, level: str, fields: list[str],
) -> tuple[bytes, str, str]:
    """สร้าง Excel (สรุป + ชีตต่อห้อง) · คืน (content, filename ไทย, ascii filename)

    ⚠️ ไม่ผ่าน ARQ/export_jobs — worker อยู่บน network `internal` อย่างเดียว เข้าไม่ถึง PIRIvoice
    """
    level = level.strip()
    async with pool.acquire() as conn:
        await require_event_permission(conn, actor_id, event_id, "EXPORT")
        await ensure_system_positions(conn)

        async with conn.transaction(isolation="repeatable_read", readonly=True):
            if await is_pilot_event(conn, event_id):
                await require_event_permission(conn, actor_id, event_id, "VIEW_ROSTERS")
                await require_field_grant(conn, actor_id, event_id, "roster.read")
            event = await conn.fetchrow(
                "SELECT id, slug, name FROM events WHERE id = $1 AND deleted_at IS NULL",
                event_id,
            )
            if not event:
                raise NotFoundError("ไม่พบ event")

            positions = [
                dict(r) for r in await conn.fetch(
                    "SELECT id, name, system_key FROM positions"
                    " WHERE deleted_at IS NULL ORDER BY sort_order, id"
                )
            ]
            assignment_rows = await conn.fetch(
                "SELECT pa.pirivoice_user_id, pa.position_id"
                " FROM position_assignments pa"
                " JOIN positions p ON p.id = pa.position_id AND p.deleted_at IS NULL"
                " WHERE pa.event_id = $1 AND pa.deleted_at IS NULL",
                event_id,
            )
            seated_rows = await conn.fetch(
                "SELECT pirivoice_user_id, student_code, row_index, col_index"
                " FROM seat_rosters WHERE event_id = $1 AND deleted_at IS NULL",
                event_id,
            )
            _shirt_set, shirt_sizes, shirt_entries = (
                await shirt_sizes_service.load_event_shirt_data(conn, event_id)
            )

    # validate คอลัมน์ก่อนยิง PIRIvoice (fail-fast 400)
    resolved_fields = position_export.resolve_fields(fields)

    grade = await pirivoice_client.client.get_grade(level)
    assignments_by_user: dict[int, set[int]] = {}
    for r in assignment_rows:
        assignments_by_user.setdefault(int(r["pirivoice_user_id"]), set()).add(int(r["position_id"]))
    seated_by_user: dict[int, str] = {}
    seated_by_code: dict[str, str] = {}
    for r in seated_rows:
        # รูปแบบ %c%d คงที่ (A1, A2, B1, B13) — คำนวณจาก row/col ไม่ใช้ seat_label เดิม
        # ที่อาจค้างจาก import/การเปลี่ยนแกนป้ายในอดีต
        label = f"{get_column_letter(int(r['row_index']) + 1)}{int(r['col_index']) + 1}"
        if r["pirivoice_user_id"] is not None:
            seated_by_user[int(r["pirivoice_user_id"])] = label
        if r["student_code"]:
            seated_by_code[str(r["student_code"])] = label

    known_size_ids = {int(r["id"]) for r in shirt_sizes}
    sizes_by_user: dict[int, int] = {}
    sizes_by_code: dict[str, int] = {}
    for r in shirt_entries:
        sid = int(r["size_id"])
        if sid not in known_size_ids:
            continue
        if r["pirivoice_user_id"] is not None:
            sizes_by_user[int(r["pirivoice_user_id"])] = sid
        if r["student_code"]:
            sizes_by_code[str(r["student_code"])] = sid

    content = position_export.build_positions_xlsx(
        event=dict(event),
        level=level,
        grade=grade,
        positions=positions,
        assignments_by_user=assignments_by_user,
        seated_by_user=seated_by_user,
        seated_by_code=seated_by_code,
        fields=resolved_fields,
        shirt_sizes=[dict(r) for r in shirt_sizes],
        sizes_by_user=sizes_by_user,
        sizes_by_code=sizes_by_code,
    )

    now = datetime.now(ZoneInfo("Asia/Bangkok"))
    date_str = now.strftime("%Y%m%d")
    slug = (event["slug"] or f"event{event_id}").strip() or f"event{event_id}"
    filename = f"positions-{slug}-{level}-{date_str}.xlsx"
    ascii_name = f"positions-{slug}-{date_str}.xlsx"

    async with pool.acquire() as conn:
        await AuditLogger("positions").log(
            conn, "EXPORT_POSITIONS", str(actor_id), "web",
            user_id=actor_id, entity_type="event", entity_id=str(event_id),
            new_values={"level": level, "fields": len(resolved_fields)},
        )
    return content, filename, ascii_name


async def export_seat_checklist(
    pool: asyncpg.Pool, actor_id: int, event_id: int, stand_id: int,
) -> bytes:
    """สร้างใบเช็กชื่อตามหลักจากผู้ที่อยู่ในผังที่นั่งของแสตนที่เลือก"""
    async with pool.acquire() as conn:
        await require_event_permission(conn, actor_id, event_id, "EXPORT")
        async with conn.transaction(isolation="repeatable_read", readonly=True):
            if await is_pilot_event(conn, event_id):
                await require_event_permission(conn, actor_id, event_id, "VIEW_ROSTERS")
                await require_field_grant(conn, actor_id, event_id, "roster.read")
            stand = await conn.fetchrow(
                """
                SELECT s.name, s.rows, s.cols, s.row_label_style, s.col_label_style,
                       s.row_label_prefix, s.col_label_prefix, e.name AS event_name
                FROM stands s
                JOIN events e ON e.id = s.event_id AND e.deleted_at IS NULL
                WHERE s.id = $1 AND s.event_id = $2 AND s.deleted_at IS NULL
                """,
                stand_id, event_id,
            )
            if stand is None:
                raise NotFoundError("ไม่พบแสตนในงานนี้")

            seat_rows = await conn.fetch(
                """
                SELECT row_index, col_index, pirivoice_user_id,
                       student_code, student_name, classroom
                FROM seat_rosters
                WHERE stand_id = $1 AND event_id = $2 AND deleted_at IS NULL
                  AND row_index >= 0 AND row_index < $3
                  AND col_index >= 0 AND col_index < $4
                ORDER BY col_index, row_index, id
                """,
                stand_id, event_id, stand["rows"], stand["cols"],
            )

    if seat_rows:
        _, by_user, by_code = await student_directory.load_student_grade_maps()
    else:
        by_user, by_code = {}, {}
    content = await asyncio.to_thread(
        seat_checklist_export.build_seat_checklist_xlsx,
        dict(stand), [dict(row) for row in seat_rows], by_user, by_code,
    )

    async with pool.acquire() as conn:
        await AuditLogger("positions").log(
            conn, "EXPORT_SEAT_CHECKLIST", str(actor_id), "web",
            user_id=actor_id, entity_type="stand", entity_id=str(stand_id),
            new_values={"event_id": event_id, "columns": stand["cols"]},
        )
    return content
