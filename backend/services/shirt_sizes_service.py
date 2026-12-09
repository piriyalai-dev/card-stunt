"""👕 ไซส์เสื้อ — catalog หลายชุดตามร้าน + ไซส์รายคนราย event

- shirt_size_sets / shirt_sizes = ข้อมูลกลาง (global)
- event_shirt_settings = ชุดที่ event เลือกใช้ (หนึ่งชุดต่อ event)
- student_shirt_sizes = ไซส์ของนักเรียน 1 คนใน 1 event
  · key ด้วย pirivoice_user_id ก่อน fallback student_code (รองรับคนไม่มีบัญชี)
- 'ไม่ระบุ' = ไม่มี entry หรือ entry อ้างไซส์ของชุดอื่น (นับเป็น unspecified)
"""
from typing import Optional

import asyncpg

from core.exceptions import ConflictError, NotFoundError, ValidationError
from core.logger import AuditLogger
from core.rbac import require_event_permission, require_permission
from services import pirivoice_client, sso_service

SET_COLS = "id, name, note, sort_order, created_at, updated_at"
SIZE_COLS = "id, set_id, label, size_value, sort_order, note, created_at, updated_at"


# ── helpers ─────────────────────────────────────────────────────────

def _size_out(row) -> dict:
    return {
        "id": row["id"],
        "set_id": row["set_id"],
        "label": row["label"],
        "size_value": row["size_value"],
        "sort_order": row["sort_order"],
        "note": row["note"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def _set_out(row, sizes: list[dict], event_count: int = 0) -> dict:
    return {
        "id": row["id"],
        "name": row["name"],
        "note": row["note"],
        "sort_order": row["sort_order"],
        "sizes": sizes,
        "event_count": event_count,
        "size_count": len(sizes),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


async def _ensure_event(conn, event_id: int) -> None:
    ok = await conn.fetchval(
        "SELECT 1 FROM events WHERE id = $1 AND deleted_at IS NULL", event_id,
    )
    if not ok:
        raise NotFoundError("ไม่พบ event")


async def _get_set(conn, set_id: int):
    row = await conn.fetchrow(
        f"SELECT {SET_COLS} FROM shirt_size_sets"
        " WHERE id = $1 AND deleted_at IS NULL",
        set_id,
    )
    if not row:
        raise NotFoundError("ไม่พบชุดไซส์")
    return row


async def _get_size(conn, size_id: int):
    row = await conn.fetchrow(
        f"SELECT {SIZE_COLS} FROM shirt_sizes"
        " WHERE id = $1 AND deleted_at IS NULL",
        size_id,
    )
    if not row:
        raise NotFoundError("ไม่พบไซส์")
    return row


async def _sizes_for_set(conn, set_id: int) -> list:
    return await conn.fetch(
        f"SELECT {SIZE_COLS} FROM shirt_sizes"
        " WHERE set_id = $1 AND deleted_at IS NULL"
        " ORDER BY sort_order, id",
        set_id,
    )


async def _resolve_active_set(conn, event_id: int):
    """ชุดที่ event เลือกไว้ — ถ้ายังไม่เคยเลือก ใช้ชุดแรกตาม sort_order."""
    row = await conn.fetchrow(
        f"""
        SELECT s.{SET_COLS.replace(', ', ', s.')}
        FROM event_shirt_settings es
        JOIN shirt_size_sets s ON s.id = es.set_id AND s.deleted_at IS NULL
        WHERE es.event_id = $1
        """,
        event_id,
    )
    if row:
        return row
    return await conn.fetchrow(
        f"SELECT {SET_COLS} FROM shirt_size_sets"
        " WHERE deleted_at IS NULL ORDER BY sort_order, id LIMIT 1"
    )


async def load_event_shirt_data(conn, event_id: int) -> tuple[dict | None, list, list]:
    """(set_row, sizes, entries) ของชุดที่ event ใช้งาน — ใช้ร่วมกับ Excel export."""
    set_row = await _resolve_active_set(conn, event_id)
    if not set_row:
        return None, [], []

    sizes = await _sizes_for_set(conn, set_row["id"])
    entries = await conn.fetch(
        """
        SELECT ss.pirivoice_user_id, ss.student_code, ss.student_name,
               ss.classroom, ss.size_id
        FROM student_shirt_sizes ss
        JOIN shirt_sizes z ON z.id = ss.size_id
        WHERE ss.event_id = $1 AND ss.deleted_at IS NULL
          AND z.deleted_at IS NULL AND z.set_id = $2
        ORDER BY ss.id
        """,
        event_id, set_row["id"],
    )
    return set_row, sizes, entries


async def _state_in_conn(conn, event_id: int) -> dict:
    set_row, sizes, entries = await load_event_shirt_data(conn, event_id)
    return {
        "set": _set_out(set_row, [_size_out(r) for r in sizes]) if set_row else None,
        "entries": [dict(r) for r in entries],
    }


# ── catalog: size sets ─────────────────────────────────────────────

async def list_sets(pool: asyncpg.Pool, actor_id: int) -> list:
    async with pool.acquire() as conn:
        await require_permission(conn, actor_id, "VIEW_ROSTERS")
        rows = await conn.fetch(
            """
            SELECT s.id, s.name, s.note, s.sort_order,
                   s.created_at, s.updated_at,
                   COUNT(DISTINCT es.event_id)::int AS event_count
            FROM shirt_size_sets s
            LEFT JOIN event_shirt_settings es ON es.set_id = s.id
            WHERE s.deleted_at IS NULL
            GROUP BY s.id
            ORDER BY s.sort_order, s.id
            """
        )
        size_rows = await conn.fetch(
            f"SELECT {SIZE_COLS} FROM shirt_sizes"
            " WHERE deleted_at IS NULL ORDER BY set_id, sort_order, id"
        )

    by_set: dict[int, list[dict]] = {}
    for row in size_rows:
        by_set.setdefault(int(row["set_id"]), []).append(_size_out(row))

    return [
        _set_out(row, by_set.get(int(row["id"]), []), row["event_count"])
        for row in rows
    ]


async def create_set(pool: asyncpg.Pool, actor_id: int, data: dict) -> dict:
    name = data["name"].strip()
    if not name:
        raise ValidationError("ชื่อชุดไซส์ห้ามว่าง")

    async with pool.acquire() as conn:
        async with conn.transaction():
            await require_permission(conn, actor_id, "MANAGE_ROSTERS")
            try:
                set_id = await conn.fetchval(
                    "INSERT INTO shirt_size_sets (name, note, sort_order)"
                    " VALUES ($1, $2, $3) RETURNING id",
                    name, data.get("note"), data.get("sort_order", 0),
                )
            except asyncpg.UniqueViolationError:
                raise ConflictError("มีชุดไซส์ชื่อนี้อยู่แล้ว")

            await AuditLogger("shirt_sizes").log(
                conn, "CREATE_SHIRT_SIZE_SET", str(actor_id), "web",
                user_id=actor_id, entity_type="shirt_size_set", entity_id=str(set_id),
                new_values={"name": name},
            )
            row = await conn.fetchrow(
                f"SELECT {SET_COLS} FROM shirt_size_sets WHERE id = $1", set_id,
            )
    return _set_out(row, [])


async def update_set(pool: asyncpg.Pool, actor_id: int, set_id: int, data: dict) -> dict:
    async with pool.acquire() as conn:
        async with conn.transaction():
            await require_permission(conn, actor_id, "MANAGE_ROSTERS")
            row = await _get_set(conn, set_id)

            sets, params = [], []
            for col in ("name", "note", "sort_order"):
                if col not in data:
                    continue
                value = data[col]
                if col == "name":
                    value = (value or "").strip()
                    if not value:
                        raise ValidationError("ชื่อชุดไซส์ห้ามว่าง")
                if col == "sort_order" and value is None:
                    raise ValidationError("ลำดับห้ามว่าง")
                params.append(value)
                sets.append(f"{col} = ${len(params)}")
            if sets:
                sets.append("updated_at = NOW()")
                params.append(set_id)
                try:
                    await conn.execute(
                        f"UPDATE shirt_size_sets SET {', '.join(sets)}"
                        f" WHERE id = ${len(params)}",
                        *params,
                    )
                except asyncpg.UniqueViolationError:
                    raise ConflictError("มีชุดไซส์ชื่อนี้อยู่แล้ว")

            await AuditLogger("shirt_sizes").log(
                conn, "UPDATE_SHIRT_SIZE_SET", str(actor_id), "web",
                user_id=actor_id, entity_type="shirt_size_set", entity_id=str(set_id),
                old_values={"name": row["name"]}, new_values=data,
            )
            out = await _get_set(conn, set_id)
            sizes = await _sizes_for_set(conn, set_id)
    return _set_out(out, [_size_out(r) for r in sizes])


async def delete_set(pool: asyncpg.Pool, actor_id: int, set_id: int) -> None:
    async with pool.acquire() as conn:
        async with conn.transaction():
            await require_permission(conn, actor_id, "MANAGE_ROSTERS")
            row = await _get_set(conn, set_id)

            event_count = await conn.fetchval(
                "SELECT COUNT(*)::int FROM event_shirt_settings WHERE set_id = $1",
                set_id,
            )
            if event_count:
                raise ConflictError(
                    f"ชุดไซส์นี้ถูกใช้งานใน {event_count} งาน — เปลี่ยนชุดของงานก่อน"
                )
            used = await conn.fetchval(
                "SELECT COUNT(*)::int FROM student_shirt_sizes ss"
                " JOIN shirt_sizes z ON z.id = ss.size_id"
                " WHERE z.set_id = $1 AND ss.deleted_at IS NULL",
                set_id,
            )
            if used:
                raise ConflictError("ชุดไซส์นี้มีนักเรียนกรอกไซส์อยู่ — ย้าย/ล้างข้อมูลก่อน")

            await conn.execute(
                "UPDATE shirt_sizes SET deleted_at = NOW(), updated_at = NOW()"
                " WHERE set_id = $1 AND deleted_at IS NULL",
                set_id,
            )
            await conn.execute(
                "UPDATE shirt_size_sets SET deleted_at = NOW(), updated_at = NOW()"
                " WHERE id = $1",
                set_id,
            )
            await AuditLogger("shirt_sizes").log(
                conn, "DELETE_SHIRT_SIZE_SET", str(actor_id), "web",
                user_id=actor_id, entity_type="shirt_size_set", entity_id=str(set_id),
                old_values={"name": row["name"]},
            )


# ── catalog: sizes ─────────────────────────────────────────────────

async def create_size(
    pool: asyncpg.Pool, actor_id: int, set_id: int, data: dict,
) -> dict:
    label = data["label"].strip()
    if not label:
        raise ValidationError("ชื่อไซส์ห้ามว่าง")
    size_value = (data.get("size_value") or "").strip() or None

    async with pool.acquire() as conn:
        async with conn.transaction():
            await require_permission(conn, actor_id, "MANAGE_ROSTERS")
            await _get_set(conn, set_id)
            try:
                size_id = await conn.fetchval(
                    "INSERT INTO shirt_sizes (set_id, label, size_value, sort_order, note)"
                    " VALUES ($1, $2, $3, $4, $5) RETURNING id",
                    set_id, label, size_value, data.get("sort_order", 0), data.get("note"),
                )
            except asyncpg.UniqueViolationError:
                raise ConflictError("มีไซส์ชื่อนี้ในชุดอยู่แล้ว")

            await AuditLogger("shirt_sizes").log(
                conn, "CREATE_SHIRT_SIZE", str(actor_id), "web",
                user_id=actor_id, entity_type="shirt_size", entity_id=str(size_id),
                new_values={"set_id": set_id, "label": label, "size_value": size_value},
            )
            row = await _get_size(conn, size_id)
    return _size_out(row)


async def update_size(
    pool: asyncpg.Pool, actor_id: int, size_id: int, data: dict,
) -> dict:
    async with pool.acquire() as conn:
        async with conn.transaction():
            await require_permission(conn, actor_id, "MANAGE_ROSTERS")
            row = await _get_size(conn, size_id)

            sets, params = [], []
            for col in ("label", "size_value", "sort_order", "note"):
                if col not in data:
                    continue
                value = data[col]
                if col == "label":
                    value = (value or "").strip()
                    if not value:
                        raise ValidationError("ชื่อไซส์ห้ามว่าง")
                if col == "size_value":
                    value = (value or "").strip() or None
                if col == "sort_order" and value is None:
                    raise ValidationError("ลำดับห้ามว่าง")
                params.append(value)
                sets.append(f"{col} = ${len(params)}")
            if sets:
                sets.append("updated_at = NOW()")
                params.append(size_id)
                try:
                    await conn.execute(
                        f"UPDATE shirt_sizes SET {', '.join(sets)}"
                        f" WHERE id = ${len(params)}",
                        *params,
                    )
                except asyncpg.UniqueViolationError:
                    raise ConflictError("มีไซส์ชื่อนี้ในชุดอยู่แล้ว")

            await AuditLogger("shirt_sizes").log(
                conn, "UPDATE_SHIRT_SIZE", str(actor_id), "web",
                user_id=actor_id, entity_type="shirt_size", entity_id=str(size_id),
                old_values={"label": row["label"], "size_value": row["size_value"]},
                new_values=data,
            )
            out = await _get_size(conn, size_id)
    return _size_out(out)


async def delete_size(pool: asyncpg.Pool, actor_id: int, size_id: int) -> None:
    async with pool.acquire() as conn:
        async with conn.transaction():
            await require_permission(conn, actor_id, "MANAGE_ROSTERS")
            row = await _get_size(conn, size_id)

            used = await conn.fetchval(
                "SELECT 1 FROM student_shirt_sizes"
                " WHERE size_id = $1 AND deleted_at IS NULL LIMIT 1",
                size_id,
            )
            if used:
                raise ConflictError("ไซส์นี้ถูกใช้งานอยู่ — ย้ายนักเรียนไปไซส์อื่นก่อน")

            await conn.execute(
                "UPDATE shirt_sizes SET deleted_at = NOW(), updated_at = NOW()"
                " WHERE id = $1",
                size_id,
            )
            await AuditLogger("shirt_sizes").log(
                conn, "DELETE_SHIRT_SIZE", str(actor_id), "web",
                user_id=actor_id, entity_type="shirt_size", entity_id=str(size_id),
                old_values={"label": row["label"]},
            )


# ── event state / settings ─────────────────────────────────────────

async def get_event_state(pool: asyncpg.Pool, actor_id: int, event_id: int) -> dict:
    async with pool.acquire() as conn:
        await require_event_permission(conn, actor_id, event_id, "VIEW_ROSTERS")
        await _ensure_event(conn, event_id)
        async with conn.transaction(isolation="repeatable_read", readonly=True):
            return await _state_in_conn(conn, event_id)


async def update_event_settings(
    pool: asyncpg.Pool, actor_id: int, event_id: int,
    set_id: int, clear_existing: bool = False,
) -> dict:
    async with pool.acquire() as conn:
        async with conn.transaction():
            await require_event_permission(conn, actor_id, event_id, "MANAGE_ROSTERS")
            await _ensure_event(conn, event_id)
            target = await conn.fetchrow(
                "SELECT id, name FROM shirt_size_sets"
                " WHERE id = $1 AND deleted_at IS NULL",
                set_id,
            )
            if not target:
                raise NotFoundError("ไม่พบชุดไซส์")

            current = await _resolve_active_set(conn, event_id)
            current_id = int(current["id"]) if current else None

            if current_id != set_id and current_id is not None:
                used = await conn.fetchval(
                    "SELECT COUNT(*)::int FROM student_shirt_sizes ss"
                    " JOIN shirt_sizes z ON z.id = ss.size_id"
                    " WHERE ss.event_id = $1 AND ss.deleted_at IS NULL"
                    "   AND z.set_id = $2",
                    event_id, current_id,
                )
                if used and not clear_existing:
                    raise ConflictError(
                        f"มีนักเรียนกรอกไซส์ในชุดเดิมแล้ว {used} คน"
                        " — ยืนยันล้างเพื่อเปลี่ยนชุด"
                    )
                if used:
                    await conn.execute(
                        "UPDATE student_shirt_sizes"
                        " SET deleted_at = NOW(), updated_at = NOW()"
                        " WHERE event_id = $1 AND deleted_at IS NULL",
                        event_id,
                    )

            await conn.execute(
                """
                INSERT INTO event_shirt_settings (event_id, set_id, updated_by)
                VALUES ($1, $2, $3)
                ON CONFLICT (event_id) DO UPDATE SET
                    set_id = EXCLUDED.set_id,
                    updated_by = EXCLUDED.updated_by,
                    updated_at = NOW()
                """,
                event_id, set_id, actor_id,
            )
            await AuditLogger("shirt_sizes").log(
                conn, "SET_EVENT_SHIRT_SIZE_SET", str(actor_id), "web",
                user_id=actor_id, entity_type="event", entity_id=str(event_id),
                old_values={"set_id": current_id},
                new_values={"set_id": set_id, "cleared": bool(clear_existing)},
            )
            return await _state_in_conn(conn, event_id)


# ── per-student size ───────────────────────────────────────────────

async def set_student_size(
    pool: asyncpg.Pool, actor_id: int, event_id: int, data: dict,
) -> dict:
    uid: Optional[int] = data.get("pirivoice_user_id")
    code = sso_service.normalize_student_code(data.get("student_code"))
    size_id: Optional[int] = data.get("size_id")
    student_name = data["student_name"]
    classroom = data.get("classroom")

    async with pool.acquire() as conn:
        async with conn.transaction():
            await require_event_permission(conn, actor_id, event_id, "MANAGE_ROSTERS")
            await _ensure_event(conn, event_id)

            set_row = await _resolve_active_set(conn, event_id)
            if not set_row:
                raise ValidationError("ยังไม่ได้ตั้งค่าชุดไซส์เสื้อ")

            if size_id is not None:
                size_row = await conn.fetchrow(
                    "SELECT id, set_id FROM shirt_sizes"
                    " WHERE id = $1 AND deleted_at IS NULL",
                    size_id,
                )
                if not size_row or int(size_row["set_id"]) != int(set_row["id"]):
                    raise ValidationError(
                        "ไซส์ที่เลือกไม่อยู่ในชุดไซส์ที่งานนี้ใช้งาน"
                    )

            existing = await conn.fetchrow(
                """
                SELECT id FROM student_shirt_sizes
                WHERE event_id = $1 AND deleted_at IS NULL
                  AND (
                    ($2::int IS NOT NULL AND pirivoice_user_id = $2)
                    OR ($3::text IS NOT NULL AND student_code = $3)
                  )
                ORDER BY id
                LIMIT 1
                """,
                event_id, uid, code,
            )

            if size_id is None:
                if existing:
                    await conn.execute(
                        "UPDATE student_shirt_sizes"
                        " SET deleted_at = NOW(), updated_at = NOW()"
                        " WHERE id = $1",
                        existing["id"],
                    )
                await AuditLogger("shirt_sizes").log(
                    conn, "CLEAR_STUDENT_SHIRT_SIZE", str(actor_id), "web",
                    user_id=actor_id, entity_type="student_shirt_size",
                    entity_id=str(uid or code),
                    old_values={"event_id": event_id},
                )
                return {
                    "pirivoice_user_id": uid,
                    "student_code": code,
                    "student_name": student_name,
                    "classroom": classroom,
                    "size_id": None,
                }

            if existing:
                try:
                    await conn.execute(
                        """
                        UPDATE student_shirt_sizes SET
                            size_id = $1,
                            pirivoice_user_id = COALESCE($2, pirivoice_user_id),
                            student_code = COALESCE($3, student_code),
                            student_name = $4,
                            classroom = COALESCE($5, classroom),
                            updated_at = NOW()
                        WHERE id = $6
                        """,
                        size_id, uid, code, student_name, classroom, existing["id"],
                    )
                except asyncpg.UniqueViolationError:
                    raise ConflictError("มีข้อมูลไซส์ของนักเรียนคนนี้อยู่แล้ว")
            else:
                try:
                    await conn.execute(
                        """
                        INSERT INTO student_shirt_sizes
                            (event_id, pirivoice_user_id, student_code,
                             student_name, classroom, size_id)
                        VALUES ($1, $2, $3, $4, $5, $6)
                        """,
                        event_id, uid, code, student_name, classroom, size_id,
                    )
                except asyncpg.UniqueViolationError:
                    raise ConflictError("มีข้อมูลไซส์ของนักเรียนคนนี้อยู่แล้ว")

            await AuditLogger("shirt_sizes").log(
                conn, "SET_STUDENT_SHIRT_SIZE", str(actor_id), "web",
                user_id=actor_id, entity_type="student_shirt_size",
                entity_id=str(uid or code),
                new_values={
                    "event_id": event_id,
                    "size_id": size_id,
                    "student_code": code,
                },
            )
            return {
                "pirivoice_user_id": uid,
                "student_code": code,
                "student_name": student_name,
                "classroom": classroom,
                "size_id": size_id,
            }


# ── summary (ทั้งระดับชั้น) ────────────────────────────────────────

async def get_summary(
    pool: asyncpg.Pool, actor_id: int, event_id: int, level: str,
) -> dict:
    level = (level or "").strip()
    if not level:
        raise ValidationError("กรุณาระบุระดับชั้น")

    async with pool.acquire() as conn:
        await require_event_permission(conn, actor_id, event_id, "VIEW_ROSTERS")
        await _ensure_event(conn, event_id)
        async with conn.transaction(isolation="repeatable_read", readonly=True):
            set_row, sizes, entries = await load_event_shirt_data(conn, event_id)

    sizes_out = [_size_out(r) for r in sizes]
    size_ids = [int(r["id"]) for r in sizes]
    by_user: dict[int, int] = {}
    by_code: dict[str, int] = {}
    for row in entries:
        sid = int(row["size_id"])
        if row["pirivoice_user_id"] is not None:
            by_user[int(row["pirivoice_user_id"])] = sid
        if row["student_code"]:
            by_code[str(row["student_code"])] = sid

    grade = await pirivoice_client.client.get_grade(level)

    total_counts = {sid: 0 for sid in size_ids}
    total_unspecified = 0
    total_students = 0
    rooms_out: list[dict] = []

    for room in grade.get("rooms", []):
        counts = {sid: 0 for sid in size_ids}
        unspecified = 0
        room_total = 0
        for student in room.get("students", []):
            room_total += 1
            total_students += 1

            sid: Optional[int] = None
            uid = student.get("pirivoice_user_id")
            if uid is not None:
                sid = by_user.get(int(uid))
            if sid is None:
                code = sso_service.normalize_student_code(student.get("student_id"))
                if code:
                    sid = by_code.get(code)

            if sid is not None and sid in counts:
                counts[sid] += 1
                total_counts[sid] += 1
            else:
                unspecified += 1
                total_unspecified += 1

        rooms_out.append({
            "room_code": room.get("room_code") or "ห้อง",
            "counts": [
                {"size_id": sid, "count": counts[sid]} for sid in size_ids
            ],
            "unspecified": unspecified,
            "total": room_total,
        })

    return {
        "level": level,
        "set": _set_out(set_row, sizes_out) if set_row else None,
        "sizes": sizes_out,
        "totals": {
            "counts": [
                {"size_id": sid, "count": total_counts[sid]} for sid in size_ids
            ],
            "unspecified": total_unspecified,
            "total": total_students,
        },
        "rooms": rooms_out,
    }
