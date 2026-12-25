"""Persisted check-in observations and temporary coverage commands.

Every command takes the authenticated actor id and checks the round snapshot
and scope in the same transaction. Route handlers must pass the session user,
never a user id from the request body.

Website-usage statistics (attendance_*) are never read here. Presence, ACK,
SSE and queue state are likewise absent from every calculation below.
"""
from __future__ import annotations

import json
from uuid import UUID, uuid4

import asyncpg

from core.activity import note_activity
from core.exceptions import ConflictError, ForbiddenError, NotFoundError, ValidationError
from core.grid import StandGeometry, seat_labels
from core.rbac import get_role_info
from services.checkin import room_roster, snapshot
from services.checkin.rules import (
    CoverageState,
    Reserve,
    RoomPerson,
    RoomStatus,
    Seat,
    SeatResult,
    summarize,
)


# ── scope helpers ────────────────────────────────────────────────────

async def _role_allows_checkin(conn, actor_id: int) -> bool:
    """Owner decision 2026-12-20: the staff role itself grants check-in access.

    Any active user whose role carries CONTROL_LIVE (staff/designer/admin) is
    treated as holding event-wide scope with release, so no per-person
    checkin_scopes row is required. Student and unknown users get nothing.
    """
    role = await conn.fetchval(
        "SELECT role FROM users WHERE id=$1 AND deleted_at IS NULL", actor_id
    )
    if not role or role == "student":
        return False
    info = get_role_info(role)
    return bool(info["is_admin"]) or "CONTROL_LIVE" in info["permissions"]


async def _scopes(conn, round_id: int, actor_id: int) -> list:
    rows = list(await conn.fetch(
        "SELECT kind, scope_key, can_release FROM checkin_scopes "
        "WHERE round_id=$1 AND user_id=$2",
        round_id,
        actor_id,
    ))
    if await _role_allows_checkin(conn, actor_id):
        # Role access is event-wide; replace any stored event scope to avoid
        # duplicate entries while keeping narrower stored rows for display.
        rows = [r for r in rows if r["kind"] != "event"]
        rows.append({"kind": "event", "scope_key": "", "can_release": True})
    return rows


def _allows(scopes, *, room: str | None = None, row: tuple[int, int] | None = None,
            release: bool = False) -> bool:
    for scope in scopes:
        if release and not scope["can_release"]:
            continue
        if scope["kind"] == "event":
            return True
        if room is not None and scope["kind"] == "room" and scope["scope_key"] == room:
            return True
        if row is not None and scope["kind"] == "row" and scope["scope_key"] == f"{row[0]}:{row[1]}":
            return True
    return False


def _has_event_scope(scopes, *, release: bool = False) -> bool:
    return any(
        s["kind"] == "event" and (not release or s["can_release"]) for s in scopes
    )


def _row_key(stand_id: int, col_index: int) -> str:
    # UI "หลัก" is the numeric column axis; scope kind keeps its historical name.
    return f"{stand_id}:{col_index}"


def _parse_row_key(key: str) -> tuple[int, int]:
    try:
        stand, row = key.split(":", 1)
        return int(stand), int(row)
    except (ValueError, AttributeError) as exc:
        raise ValidationError("ขอบเขตหลักไม่ถูกต้อง") from exc


async def _open_round(conn, round_id: int, event_id: int) -> asyncpg.Record:
    round_row = await conn.fetchrow(
        "SELECT * FROM checkin_rounds WHERE id=$1 AND event_id=$2 FOR UPDATE",
        round_id,
        event_id,
    )
    if round_row is None:
        raise NotFoundError("ไม่พบรอบเช็กชื่อ")
    if round_row["state"] != "open":
        raise ConflictError("รอบเช็กชื่อไม่ได้เปิดอยู่")
    return round_row


async def _round_exists(conn, round_id: int, event_id: int) -> asyncpg.Record:
    round_row = await conn.fetchrow(
        "SELECT * FROM checkin_rounds WHERE id=$1 AND event_id=$2", round_id, event_id
    )
    if round_row is None:
        raise NotFoundError("ไม่พบรอบเช็กชื่อ")
    return round_row


async def _bump_round(conn, round_id: int) -> None:
    await conn.execute(
        "UPDATE checkin_rounds SET version=version+1 WHERE id=$1", round_id
    )


async def _log_event(
    conn, round_id: int, type_: str, *, seat_id=None, person_key=None,
    coverage_id=None, old=None, new=None, reason=None, actor_id=None, request_id=None,
) -> None:
    await conn.execute(
        "INSERT INTO checkin_events(round_id,type,seat_id,person_key,coverage_id,old_value,"
        "new_value,reason,actor_id,request_id) VALUES($1,$2,$3,$4,$5,$6,$7,$8,$9,$10)",
        round_id, type_, seat_id, person_key, coverage_id,
        json.dumps(old) if old is not None else None,
        json.dumps(new) if new is not None else None,
        reason, actor_id, request_id,
    )


async def _is_submitted(conn, round_id: int, kind: str, scope_key: str) -> bool:
    return bool(await conn.fetchval(
        "SELECT submitted_at IS NOT NULL FROM checkin_submissions "
        "WHERE round_id=$1 AND kind=$2 AND scope_key=$3",
        round_id, kind, scope_key,
    ))


# ── round setup ─────────────────────────────────────────────────────

async def create_round(
    conn,
    actor_id: int,
    event_id: int,
    name: str,
    period_key: str,
    seats: list[dict],
    people: list[dict],
    *,
    meta: dict | None = None,
    field_run_id: UUID | None = None,
    mode: str = "standard",
) -> int:
    """Persist an immutable snapshot produced by the server-side builder.

    This is not a request payload contract. The builder reads roster, seating
    and reserve roles from persisted event data and passes the result here.
    """
    if not name.strip() or not period_key.strip():
        raise ValidationError("ต้องระบุชื่อรอบและรอบปฏิบัติงาน")
    if mode not in ("standard", "reserve_only"):
        raise ValidationError("โหมดรอบเช็กชื่อไม่ถูกต้อง")
    if not seats:
        raise ValidationError("รอบเช็กชื่อต้องมีที่นั่ง")
    keys = [seat["seat_key"] for seat in seats]
    if len(keys) != len(set(keys)):
        raise ValidationError("seat_key ซ้ำใน snapshot")
    person_keys = [person["person_key"] for person in people]
    if len(person_keys) != len(set(person_keys)):
        raise ValidationError("person_key ซ้ำใน snapshot")

    round_id = await conn.fetchval(
        "INSERT INTO checkin_rounds(event_id,name,period_key,created_by,field_run_id,"
        "snapshot_meta,mode) VALUES($1,$2,$3,$4,$5,$6::jsonb,$7) RETURNING id",
        event_id, name.strip(), period_key, actor_id, field_run_id,
        json.dumps(meta or {}, ensure_ascii=False), mode,
    )
    seat_ids: dict[str, int] = {}
    for seat in seats:
        seat_id = await conn.fetchval(
            "INSERT INTO checkin_seats(round_id,seat_key,stand_id,row_index,col_index,label,zone,"
            "owner_key,required) VALUES($1,$2,$3,$4,$5,$6,$7,$8,$9) RETURNING id",
            round_id, seat["seat_key"], seat["stand_id"], seat["row_index"],
            seat["col_index"], seat["label"], seat.get("zone") or "default",
            seat.get("owner_key"), bool(seat.get("required", True)),
        )
        seat_ids[seat["seat_key"]] = seat_id
    for person in people:
        seat_key = person.get("seat_key")
        await conn.execute(
            "INSERT INTO checkin_people(round_id,person_key,user_id,display_name,room,seat_id,"
            "is_reserve,reserve_zone,student_no) VALUES($1,$2,$3,$4,$5,$6,$7,$8,$9)",
            round_id, person["person_key"], person.get("user_id"),
            person["display_name"], person.get("room"),
            seat_ids.get(seat_key) if seat_key else None,
            bool(person.get("is_reserve", False)), person.get("reserve_zone"), person.get("student_no"),
        )
    await conn.execute(
        "INSERT INTO checkin_scopes(round_id,user_id,kind,scope_key,can_release,granted_by) "
        "VALUES($1,$2,'event','',TRUE,$2)",
        round_id, actor_id,
    )
    return round_id


async def sync_round_room_roster(pool: asyncpg.Pool, actor_id: int, event_id: int,
                                 round_id: int) -> dict:
    """Append new classmates only. Existing results, seats and reserves are retained."""
    async with pool.acquire() as conn:
        round_row = await _round_exists(conn, round_id, event_id)
        if not _has_event_scope(await _scopes(conn, round_id, actor_id), release=True):
            raise ForbiddenError("ไม่มีสิทธิ์เติมรายชื่อทั้งห้อง")
        if round_row["state"] == "closed":
            raise ConflictError("รอบเช็กชื่อปิดแล้ว")
        rooms = await conn.fetch("SELECT DISTINCT room FROM checkin_people WHERE round_id=$1", round_id)
    students = await room_roster.load_room_students(row["room"] for row in rooms if row["room"])

    async with pool.acquire() as conn, conn.transaction():
        state = await conn.fetchval(
            "SELECT state FROM checkin_rounds WHERE id=$1 AND event_id=$2 FOR UPDATE", round_id, event_id)
        if state is None:
            raise NotFoundError("ไม่พบรอบเช็กชื่อ")
        if state == "closed":
            raise ConflictError("รอบเช็กชื่อปิดแล้ว")
        if not _has_event_scope(await _scopes(conn, round_id, actor_id), release=True):
            raise ForbiddenError("ไม่มีสิทธิ์เติมรายชื่อทั้งห้อง")
        existing = await conn.fetch("""
            SELECT p.person_key, p.user_id, p.room, p.student_no, COALESCE(u.student_code, r.student_code) AS student_code
            FROM checkin_people p
            LEFT JOIN users u ON u.id=p.user_id
            LEFT JOIN seat_rosters r ON r.event_id=$2 AND p.person_key='roster:' || r.id
            WHERE p.round_id=$1
        """, round_id, event_id)
        by_pv, by_code = await snapshot.user_map(conn)
        people = [dict(row) for row in existing]
        previous = {person["person_key"]: person["student_no"] for person in people}
        room_roster.apply_student_numbers(people, students, by_pv, by_code)
        numbered = [(round_id, person["person_key"], person["student_no"]) for person in people
                    if previous[person["person_key"]] != person["student_no"]]
        if numbered:
            await conn.executemany(
                "UPDATE checkin_people SET student_no=$3 WHERE round_id=$1 AND person_key=$2", numbered
            )
        additions = room_roster.additional_people(people, students, by_pv, by_code)
        if not additions:
            if numbered:
                await _bump_round(conn, round_id)
            return {"added": 0, "reopened_rooms": 0}
        await conn.executemany("""
            INSERT INTO checkin_people(round_id,person_key,user_id,display_name,room,student_no)
            VALUES($1,$2,$3,$4,$5,$6)
        """, [(round_id, p["person_key"], p["user_id"], p["display_name"], p["room"], p["student_no"])
              for p in additions])
        affected = sorted({person["room"] for person in additions})
        reopened = await conn.fetch("""
            UPDATE checkin_submissions SET submitted_at=NULL, updated_at=now()
            WHERE round_id=$1 AND kind='room' AND scope_key=ANY($2::text[]) AND submitted_at IS NOT NULL
            RETURNING scope_key
        """, round_id, affected)
        await _bump_round(conn, round_id)
        result = {"added": len(additions), "reopened_rooms": len(reopened)}
        await _log_event(conn, round_id, "room_roster_synced", actor_id=actor_id, new=result)
        return result


async def grant_scope(
    conn, actor_id: int, event_id: int, round_id: int, user_id: int,
    kind: str, scope_key: str, can_release: bool = False,
) -> None:
    if kind not in ("event", "row", "room"):
        raise ValidationError("ชนิดขอบเขตไม่ถูกต้อง")
    await _round_exists(conn, round_id, event_id)
    if not _has_event_scope(await _scopes(conn, round_id, actor_id), release=True):
        raise ForbiddenError("ไม่มีสิทธิ์ให้ขอบเขตในรอบนี้")
    exists = await conn.fetchval("SELECT 1 FROM users WHERE id=$1 AND deleted_at IS NULL", user_id)
    if not exists:
        raise NotFoundError("ไม่พบผู้ใช้")
    if kind == "room":
        ok = await conn.fetchval(
            "SELECT 1 FROM checkin_people WHERE round_id=$1 AND room=$2 LIMIT 1",
            round_id, scope_key,
        )
        if not ok:
            raise ValidationError("ไม่พบห้องนี้ในรอบเช็กชื่อ")
    if kind == "row":
        stand_id, row_index = _parse_row_key(scope_key)
        ok = await conn.fetchval(
            "SELECT 1 FROM checkin_seats WHERE round_id=$1 AND stand_id=$2 AND col_index=$3 LIMIT 1",
            round_id, stand_id, row_index,
        )
        if not ok:
            raise ValidationError("ไม่พบหลักนี้ในรอบเช็กชื่อ")
    await conn.execute(
        "INSERT INTO checkin_scopes(round_id,user_id,kind,scope_key,can_release,granted_by) "
        "VALUES($1,$2,$3,$4,$5,$6) ON CONFLICT (round_id,user_id,kind,scope_key) "
        "DO UPDATE SET can_release=EXCLUDED.can_release",
        round_id, user_id, kind, scope_key, can_release, actor_id,
    )


async def list_scopes(conn, actor_id: int, event_id: int, round_id: int) -> dict:
    await _round_exists(conn, round_id, event_id)
    if not _has_event_scope(await _scopes(conn, round_id, actor_id), release=True):
        raise ForbiddenError("ไม่มีสิทธิ์ดูขอบเขตในรอบนี้")
    rows = await conn.fetch(
        """
        SELECT s.user_id, s.kind, s.scope_key, s.can_release, s.granted_by,
               u.username, u.display_name
        FROM checkin_scopes s
        JOIN users u ON u.id = s.user_id AND u.deleted_at IS NULL
        WHERE s.round_id = $1
        ORDER BY CASE s.kind WHEN 'event' THEN 0 WHEN 'room' THEN 1 ELSE 2 END,
                 s.scope_key, u.display_name
        """,
        round_id,
    )
    staff = await conn.fetch(
        """
        SELECT id, username, display_name, role FROM users
        WHERE deleted_at IS NULL AND role IN ('admin','staff','designer')
        ORDER BY display_name, id
        """
    )
    return {
        "scopes": [
            {
                "user_id": int(r["user_id"]), "kind": r["kind"], "scope_key": r["scope_key"],
                "can_release": bool(r["can_release"]), "granted_by": int(r["granted_by"]),
                "username": r["username"], "display_name": r["display_name"],
            }
            for r in rows
        ],
        "staff": [
            {"id": int(r["id"]), "username": r["username"],
             "display_name": r["display_name"], "role": r["role"]}
            for r in staff
        ],
    }


async def revoke_scope(
    conn, actor_id: int, event_id: int, round_id: int,
    user_id: int, kind: str, scope_key: str,
) -> None:
    if kind not in ("event", "row", "room"):
        raise ValidationError("ชนิดขอบเขตไม่ถูกต้อง")
    await _round_exists(conn, round_id, event_id)
    if not _has_event_scope(await _scopes(conn, round_id, actor_id), release=True):
        raise ForbiddenError("ไม่มีสิทธิ์ถอดขอบเขตในรอบนี้")
    if int(user_id) == int(actor_id) and kind == "event":
        raise ValidationError("ถอดสิทธิ์ผู้ดูแลงานของตัวเองไม่ได้")
    row = await conn.fetchrow(
        "DELETE FROM checkin_scopes WHERE round_id=$1 AND user_id=$2 AND kind=$3 "
        "AND scope_key=$4 RETURNING user_id",
        round_id, user_id, kind, scope_key,
    )
    if row is None:
        raise NotFoundError("ไม่พบสิทธิ์นี้")


async def _apply_all_present(
    conn, round_id: int, actor_id: int, request_id: UUID | None = None,
) -> None:
    """Reserve-only starting state: everyone present, owned seats found and submitted.

    Materializing the same tables the standard flow writes keeps summary,
    reserve availability and release rules unchanged.
    """
    people = await conn.fetch(
        "SELECT person_key FROM checkin_people WHERE round_id=$1", round_id
    )
    if people:
        await conn.executemany(
            "INSERT INTO checkin_room_results(round_id,person_key,revision,status,activity,"
            "reason,actor_id,request_id) VALUES($1,$2,1,'present',NULL,NULL,$3,$4) "
            "ON CONFLICT (round_id,person_key,revision) DO NOTHING",
            [(round_id, p["person_key"], actor_id, uuid4()) for p in people],
        )
    seats = await conn.fetch(
        "SELECT id FROM checkin_seats WHERE round_id=$1 AND required AND owner_key IS NOT NULL",
        round_id,
    )
    if seats:
        await conn.executemany(
            "INSERT INTO checkin_seat_results(round_id,seat_id,revision,result,reason,"
            "actor_id,request_id) VALUES($1,$2,1,'found',NULL,$3,$4) "
            "ON CONFLICT (round_id,seat_id,revision) DO NOTHING",
            [(round_id, s["id"], actor_id, uuid4()) for s in seats],
        )
    rooms = await conn.fetch(
        "SELECT DISTINCT room FROM checkin_people WHERE round_id=$1 AND room IS NOT NULL",
        round_id,
    )
    rows = await conn.fetch(
        "SELECT DISTINCT stand_id, col_index FROM checkin_seats WHERE round_id=$1 AND required",
        round_id,
    )
    submissions = [("room", r["room"]) for r in rooms] + [
        ("row", _row_key(r["stand_id"], r["col_index"])) for r in rows
    ]
    if submissions:
        await conn.executemany(
            "INSERT INTO checkin_submissions(round_id,kind,scope_key,submitted_by,"
            "submitted_at,updated_at) VALUES($1,$2,$3,$4,now(),now()) "
            "ON CONFLICT (round_id,kind,scope_key) DO UPDATE SET "
            "submitted_by=EXCLUDED.submitted_by, submitted_at=now(), updated_at=now()",
            [(round_id, kind, key, actor_id) for kind, key in submissions],
        )
    await _log_event(
        conn, round_id, "checkin_skipped", actor_id=actor_id, request_id=request_id,
        new={"mode": "reserve_only"},
    )


async def open_round(conn, actor_id: int, event_id: int, round_id: int) -> None:
    round_row = await _round_exists(conn, round_id, event_id)
    if round_row["state"] == "open":
        return
    if round_row["state"] == "closed":
        raise ConflictError("รอบเช็กชื่อปิดแล้ว")
    if not _has_event_scope(await _scopes(conn, round_id, actor_id), release=True):
        raise ForbiddenError("ไม่มีสิทธิ์เปิดรอบ")
    updated = await conn.fetchval(
        "UPDATE checkin_rounds SET state='open', opened_at=now(), version=version+1 "
        "WHERE id=$1 AND state='draft' RETURNING id",
        round_id,
    )
    if updated is None:
        return
    if round_row["mode"] == "reserve_only":
        await _apply_all_present(conn, round_id, actor_id)


async def skip_checkin(
    conn, actor_id: int, event_id: int, round_id: int, request_id: UUID | None = None,
) -> None:
    """Switch an open standard round with no observations to reserve-only mode."""
    round_row = await _open_round(conn, round_id, event_id)
    scopes = await _scopes(conn, round_id, actor_id)
    if not _has_event_scope(scopes, release=True):
        raise ForbiddenError("ไม่มีสิทธิ์ข้ามการเช็กชื่อของรอบนี้")
    if round_row["mode"] == "reserve_only":
        return
    has_results = await conn.fetchval(
        "SELECT EXISTS(SELECT 1 FROM checkin_room_results WHERE round_id=$1)"
        " OR EXISTS(SELECT 1 FROM checkin_seat_results WHERE round_id=$1)",
        round_id,
    )
    if has_results:
        raise ConflictError("รอบนี้มีผลเช็กชื่อแล้ว ข้ามการเช็กชื่อไม่ได้")
    await conn.execute(
        "UPDATE checkin_rounds SET mode='reserve_only' WHERE id=$1", round_id
    )
    await _apply_all_present(conn, round_id, actor_id, request_id)
    await _bump_round(conn, round_id)


# ── submissions and release ─────────────────────────────────────────

async def submit_scope(
    conn, actor_id: int, event_id: int, round_id: int, kind: str, scope_key: str,
    action: str, request_id: UUID | None = None,
) -> dict:
    if kind not in ("room", "row"):
        raise ValidationError("ชนิดขอบเขตส่งยอดไม่ถูกต้อง")
    if action not in ("submit", "unlock"):
        raise ValidationError("คำสั่งส่งยอดไม่ถูกต้อง")
    round_row = await _open_round(conn, round_id, event_id)
    scopes = await _scopes(conn, round_id, actor_id)
    if kind == "room":
        exists = await conn.fetchval(
            "SELECT 1 FROM checkin_people WHERE round_id=$1 AND room=$2 LIMIT 1",
            round_id, scope_key,
        )
        if not exists:
            raise NotFoundError("ไม่พบห้องในรอบเช็กชื่อ")
        if not _allows(scopes, room=scope_key):
            raise ForbiddenError("ไม่มีสิทธิ์ส่งยอดห้องนี้")
    else:
        stand_id, row_index = _parse_row_key(scope_key)
        exists = await conn.fetchval(
            "SELECT 1 FROM checkin_seats WHERE round_id=$1 AND stand_id=$2 AND col_index=$3 LIMIT 1",
            round_id, stand_id, row_index,
        )
        if not exists:
            raise NotFoundError("ไม่พบหลักในรอบเช็กชื่อ")
        if not _allows(scopes, row=(stand_id, row_index)):
            raise ForbiddenError("ไม่มีสิทธิ์ส่งยอดหลักนี้")

    if action == "submit":
        if kind == "room":
            missing = await conn.fetchval(
                "SELECT COUNT(*) FROM checkin_people p WHERE p.round_id=$1 AND p.room=$2"
                " AND NOT EXISTS (SELECT 1 FROM checkin_room_results r"
                "   WHERE r.round_id=p.round_id AND r.person_key=p.person_key)",
                round_id, scope_key,
            )
            if missing:
                raise ConflictError(f"ยังเช็กไม่ครบทุกคนในห้อง (เหลือ {missing} คน)")
        else:
            stand_id, row_index = _parse_row_key(scope_key)
            missing = await conn.fetchval(
                "SELECT COUNT(*) FROM checkin_seats s WHERE s.round_id=$1 AND s.stand_id=$2"
                " AND s.col_index=$3 AND s.required AND NOT EXISTS ("
                "   SELECT 1 FROM checkin_seat_results r WHERE r.round_id=s.round_id AND r.seat_id=s.id)",
                round_id, stand_id, row_index,
            )
            if missing:
                raise ConflictError(f"ยังตรวจไม่ครบทุกที่นั่งในหลัก (เหลือ {missing} ที่)")
        await conn.execute(
            "INSERT INTO checkin_submissions(round_id,kind,scope_key,submitted_by,submitted_at,updated_at) "
            "VALUES($1,$2,$3,$4,now(),now()) ON CONFLICT (round_id,kind,scope_key) DO UPDATE "
            "SET submitted_by=EXCLUDED.submitted_by, submitted_at=now(), updated_at=now()",
            round_id, kind, scope_key, actor_id,
        )
        await _log_event(
            conn, round_id, f"{kind}_submitted", actor_id=actor_id, request_id=request_id,
            new={"kind": kind, "scope_key": scope_key},
        )
    else:
        await conn.execute(
            "INSERT INTO checkin_submissions(round_id,kind,scope_key,submitted_by,submitted_at,updated_at) "
            "VALUES($1,$2,$3,$4,NULL,now()) ON CONFLICT (round_id,kind,scope_key) DO UPDATE "
            "SET submitted_at=NULL, updated_at=now()",
            round_id, kind, scope_key, actor_id,
        )
        await _log_event(
            conn, round_id, f"{kind}_unlocked", actor_id=actor_id, request_id=request_id,
            new={"kind": kind, "scope_key": scope_key},
        )
    await _bump_round(conn, round_id)
    row = await conn.fetchrow(
        "SELECT submitted_at, submitted_by FROM checkin_submissions "
        "WHERE round_id=$1 AND kind=$2 AND scope_key=$3",
        round_id, kind, scope_key,
    )
    return {
        "kind": kind, "scope_key": scope_key,
        "submitted": row["submitted_at"] is not None,
        "submitted_at": row["submitted_at"], "submitted_by": row["submitted_by"],
    }


async def release_round(conn, actor_id: int, event_id: int, round_id: int) -> None:
    round_row = await _open_round(conn, round_id, event_id)
    scopes = await _scopes(conn, round_id, actor_id)
    if not _has_event_scope(scopes, release=True):
        raise ForbiddenError("ไม่มีสิทธิ์ปล่อยขึ้นแสตน")
    if round_row["released_at"] is not None:
        return
    rooms = await conn.fetch(
        "SELECT DISTINCT room FROM checkin_people WHERE round_id=$1 AND room IS NOT NULL ORDER BY room",
        round_id,
    )
    pending = []
    for r in rooms:
        if not await _is_submitted(conn, round_id, "room", r["room"]):
            pending.append(r["room"])
    if pending:
        raise ConflictError(f"ยังมีห้องที่ไม่ได้ส่งยอด {len(pending)} ห้อง")
    await conn.execute(
        "UPDATE checkin_rounds SET released_at=now(), released_by=$2, version=version+1 WHERE id=$1",
        round_id, actor_id,
    )
    await _log_event(conn, round_id, "round_released", actor_id=actor_id, new={"released": True})


async def delete_round(conn, actor_id: int, event_id: int, round_id: int) -> None:
    """Delete a round and its snapshot history (event release scope only)."""
    await _round_exists(conn, round_id, event_id)
    scopes = await _scopes(conn, round_id, actor_id)
    if not _has_event_scope(scopes, release=True):
        raise ForbiddenError("ไม่มีสิทธิ์ลบรอบเช็กชื่อ")
    await conn.execute("DELETE FROM checkin_rounds WHERE id=$1 AND event_id=$2", round_id, event_id)


async def close_round(conn, actor_id: int, event_id: int, round_id: int) -> None:
    await _open_round(conn, round_id, event_id)
    scopes = await _scopes(conn, round_id, actor_id)
    if not _has_event_scope(scopes, release=True):
        raise ForbiddenError("ไม่มีสิทธิ์ปิดรอบ")
    await conn.execute(
        "UPDATE checkin_rounds SET state='closed', closed_at=now(), closed_by=$2, version=version+1 "
        "WHERE id=$1",
        round_id, actor_id,
    )
    await _log_event(conn, round_id, "round_closed", actor_id=actor_id, new={"state": "closed"})


# ── observations ────────────────────────────────────────────────────

async def record_room_result(
    conn, actor_id: int, event_id: int, round_id: int, person_key: str,
    status: str, activity: str | None, expected_revision: int, request_id: UUID,
    reason: str | None = None, *, offline_replay: bool = False,
) -> int:
    await _open_round(conn, round_id, event_id)
    person = await conn.fetchrow(
        "SELECT room FROM checkin_people WHERE round_id=$1 AND person_key=$2",
        round_id, person_key,
    )
    if person is None:
        raise NotFoundError("ไม่พบนักเรียนใน snapshot ของรอบ")
    if not _allows(await _scopes(conn, round_id, actor_id), room=person["room"]):
        raise ForbiddenError("ไม่มีสิทธิ์เช็กชื่อห้องนี้")
    if status not in ("present", "absent", "leave", "activity", "unchecked"):
        raise ValidationError("สถานะห้องไม่ถูกต้อง")
    if status == "unchecked":
        activity = None
    if status == "activity" and not (activity and activity.strip()):
        raise ValidationError("กิจกรรมต้องระบุปลายทาง")
    prior_request = await conn.fetchval(
        "SELECT revision FROM checkin_room_results WHERE round_id=$1 AND request_id=$2",
        round_id, request_id,
    )
    if prior_request is not None:
        return prior_request
    prior = await conn.fetchrow(
        "SELECT revision, status, activity FROM checkin_room_results "
        "WHERE round_id=$1 AND person_key=$2 ORDER BY revision DESC LIMIT 1",
        round_id, person_key,
    )
    current = prior["revision"] if prior else 0
    # The round row lock serializes writes. Only an offline draft must match its original revision.
    if offline_replay and current != expected_revision:
        raise ConflictError("มีผลเช็กชื่อใหม่กว่าแล้ว ระบบจึงข้ามรายการออฟไลน์นี้")
    submitted = await _is_submitted(conn, round_id, "room", person["room"])
    if submitted and not (reason and reason.strip()):
        raise ValidationError("การแก้ผลหลังส่งยอดต้องระบุเหตุผล")
    await conn.execute(
        "INSERT INTO checkin_room_results(round_id,person_key,revision,status,activity,reason,"
        "actor_id,request_id) VALUES($1,$2,$3,$4,$5,$6,$7,$8)",
        round_id, person_key, current + 1, status,
        activity.strip() if status == "activity" else None,
        (reason or "").strip() or None, actor_id, request_id,
    )
    await _bump_round(conn, round_id)
    await _log_event(
        conn, round_id, "room_result", person_key=person_key, actor_id=actor_id,
        request_id=request_id, reason=(reason or "").strip() or None,
        old={"status": prior["status"], "activity": prior["activity"]} if prior else None,
        new={"status": status, "activity": activity if status == "activity" else None},
    )
    status_th = {
        "present": "มา", "absent": "ขาด", "leave": "ลา",
        "activity": "ติดกิจกรรม", "unchecked": "ยังไม่ตรวจ",
    }.get(status, status)
    note_activity(f'บันทึกผลเช็กชื่อห้อง {person["room"]} ในรอบ #{round_id}: {status_th}')
    return current + 1


async def record_seat_result(
    conn, actor_id: int, event_id: int, round_id: int, seat_key: str,
    result: str, expected_revision: int, request_id: UUID, reason: str | None = None,
    *, offline_replay: bool = False,
) -> int:
    await _open_round(conn, round_id, event_id)
    seat = await conn.fetchrow(
        "SELECT id, stand_id, col_index FROM checkin_seats WHERE round_id=$1 AND seat_key=$2",
        round_id, seat_key,
    )
    if seat is None:
        raise NotFoundError("ไม่พบที่นั่งใน snapshot ของรอบ")
    if not _allows(
        await _scopes(conn, round_id, actor_id), row=(seat["stand_id"], seat["col_index"])
    ):
        raise ForbiddenError("ไม่มีสิทธิ์เช็กหลักนี้")
    if result not in ("found", "recheck", "missing", "unchecked"):
        raise ValidationError("ผลหลักไม่ถูกต้อง")
    prior_request = await conn.fetchval(
        "SELECT revision FROM checkin_seat_results WHERE round_id=$1 AND request_id=$2",
        round_id, request_id,
    )
    if prior_request is not None:
        return prior_request
    active_coverage = await conn.fetchval(
        "SELECT 1 FROM seat_coverages WHERE round_id=$1 AND seat_id=$2 "
        "AND status IN ('waiting','confirmed')",
        round_id, seat["id"],
    )
    if active_coverage:
        raise ConflictError("ที่นั่งนี้มีผู้แทนอยู่ ต้องใช้ขั้นตอนคืนที่ให้ตัวจริง")
    prior = await conn.fetchrow(
        "SELECT revision, result FROM checkin_seat_results "
        "WHERE round_id=$1 AND seat_id=$2 ORDER BY revision DESC LIMIT 1",
        round_id, seat["id"],
    )
    current = prior["revision"] if prior else 0
    if offline_replay and current != expected_revision:
        raise ConflictError("มีผลเช็กชื่อใหม่กว่าแล้ว ระบบจึงข้ามรายการออฟไลน์นี้")
    submitted = await _is_submitted(
        conn, round_id, "row", _row_key(seat["stand_id"], seat["col_index"])
    )
    if submitted and not (reason and reason.strip()):
        raise ValidationError("การแก้ผลหลังส่งยอดต้องระบุเหตุผล")
    await conn.execute(
        "INSERT INTO checkin_seat_results(round_id,seat_id,revision,result,reason,actor_id,"
        "request_id) VALUES($1,$2,$3,$4,$5,$6,$7)",
        round_id, seat["id"], current + 1, result,
        (reason or "").strip() or None, actor_id, request_id,
    )
    await _bump_round(conn, round_id)
    await _log_event(
        conn, round_id, "seat_result", seat_id=seat["id"], actor_id=actor_id,
        request_id=request_id, reason=(reason or "").strip() or None,
        old={"result": prior["result"]} if prior else None,
        new={"result": result},
    )
    result_th = {"found": "พบตัวจริง", "recheck": "ต้องตรวจซ้ำ", "missing": "ไม่พบ", "unchecked": "ยังไม่ตรวจ"}.get(result, result)
    note_activity(f'บันทึกผลตรวจที่นั่งสแตน {seat["stand_id"]} คอลัมน์ {seat["col_index"]} ในรอบ #{round_id}: {result_th}')
    return current + 1


# ── temporary coverage ──────────────────────────────────────────────

async def _require_rows_submitted(conn, round_id: int) -> None:
    pending = await conn.fetchval(
        "SELECT COUNT(*) FROM (SELECT DISTINCT stand_id, col_index FROM checkin_seats"
        " WHERE round_id=$1 AND required) r WHERE NOT EXISTS ("
        " SELECT 1 FROM checkin_submissions s WHERE s.round_id=$1 AND s.kind='row'"
        " AND s.scope_key=(r.stand_id::text || ':' || r.col_index::text)"
        " AND s.submitted_at IS NOT NULL)",
        round_id,
    )
    if pending:
        raise ConflictError(f"ยังส่งยอดหลักไม่ครบ (เหลือ {pending} หลัก)")


async def assign_coverage(
    conn, actor_id: int, event_id: int, round_id: int, seat_key: str,
    substitute_key: str, expected_version: int, request_id: UUID,
) -> UUID:
    round_row = await _open_round(conn, round_id, event_id)
    seat = await conn.fetchrow(
        "SELECT * FROM checkin_seats WHERE round_id=$1 AND seat_key=$2",
        round_id, seat_key,
    )
    if seat is None or not seat["required"] or seat["owner_key"] is None:
        raise ValidationError("ที่นั่งนี้จัดคนแทนไม่ได้")
    if not _allows(
        await _scopes(conn, round_id, actor_id), row=(seat["stand_id"], seat["col_index"]),
        release=True,
    ):
        raise ForbiddenError("ไม่มีสิทธิ์จัดคนแทนในหลักนี้")

    prior = await conn.fetchrow(
        "SELECT id FROM seat_coverages WHERE request_id=$1", request_id
    )
    if prior is not None:
        return prior["id"]

    # Serialize commands affecting the same seat. The partial unique indexes are
    # the final backstop for different seats/persons racing concurrently.
    await conn.execute("SELECT pg_advisory_xact_lock(hashtext($1))", f"checkin-seat:{seat['id']}")
    await conn.execute(
        "SELECT pg_advisory_xact_lock(hashtext($1))",
        f"checkin-period:{round_row['period_key']}:{substitute_key}",
    )

    # A substitute may replace any checked seat, including one whose owner was
    # found: the owner may be present but unable to continue on the stand.
    active = await conn.fetchval(
        "SELECT 1 FROM seat_coverages WHERE round_id=$1 AND seat_id=$2 "
        "AND status IN ('waiting','confirmed')",
        round_id, seat["id"],
    )
    if active:
        raise ConflictError("ที่นั่งนี้มีผู้แทนอยู่แล้ว")
    if seat["owner_key"] == substitute_key:
        raise ValidationError("เจ้าของที่นั่งไม่สามารถแทนตัวเองได้")

    reserve = await conn.fetchrow(
        "SELECT * FROM checkin_people WHERE round_id=$1 AND person_key=$2",
        round_id, substitute_key,
    )
    if reserve is None or not reserve["is_reserve"]:
        raise ValidationError("ผู้รับงานต้องมีบทบาทสำรองในงานนี้")
    door = await conn.fetchval(
        "SELECT status FROM checkin_room_results WHERE round_id=$1 AND person_key=$2 "
        "ORDER BY revision DESC LIMIT 1",
        round_id, substitute_key,
    )
    if door != "present":
        raise ConflictError("สำรองยังไม่ได้รับการยืนยันว่ามาที่ห้อง")
    if reserve["seat_id"] is not None:
        raise ConflictError("สำรองมีที่นั่งประจำอยู่แล้ว")
    occupied = await conn.fetchval(
        "SELECT 1 FROM seat_coverages WHERE period_key=$1 AND substitute_key=$2 "
        "AND status IN ('waiting','confirmed')",
        round_row["period_key"], substitute_key,
    )
    if occupied:
        raise ConflictError("สำรองได้รับงานในช่วงปฏิบัติงานนี้แล้ว")
    if expected_version != round_row["version"]:
        raise ConflictError("ข้อมูลรอบเปลี่ยนแล้ว กรุณาโหลดใหม่")

    coverage_id = uuid4()
    auto_confirm = round_row["mode"] == "reserve_only"
    try:
        if auto_confirm:
            await conn.execute(
                "INSERT INTO seat_coverages(id,round_id,period_key,seat_id,owner_key,"
                "substitute_key,status,assigned_by,confirmed_by,confirmed_at,request_id) "
                "VALUES($1,$2,$3,$4,$5,$6,'confirmed',$7,$7,now(),$8)",
                coverage_id, round_id, round_row["period_key"], seat["id"],
                seat["owner_key"], substitute_key, actor_id, request_id,
            )
        else:
            await conn.execute(
                "INSERT INTO seat_coverages(id,round_id,period_key,seat_id,owner_key,"
                "substitute_key,status,assigned_by,request_id) "
                "VALUES($1,$2,$3,$4,$5,$6,'waiting',$7,$8)",
                coverage_id, round_id, round_row["period_key"], seat["id"],
                seat["owner_key"], substitute_key, actor_id, request_id,
            )
    except asyncpg.UniqueViolationError as exc:
        raise ConflictError("สำรองหรือที่นั่งถูกใช้งานแล้ว กรุณาโหลดใหม่") from exc
    await _bump_round(conn, round_id)
    await _log_event(
        conn, round_id, "coverage_assigned", seat_id=seat["id"], person_key=reserve["person_key"],
        coverage_id=coverage_id, actor_id=actor_id, request_id=request_id,
        new={
            "owner": seat["owner_key"], "substitute": substitute_key,
            "status": "confirmed" if auto_confirm else "waiting",
        },
    )
    return coverage_id


async def transition_coverage(
    conn, actor_id: int, event_id: int, round_id: int, coverage_id: UUID,
    action: str, expected_version: int, request_id: UUID, reason: str | None = None,
) -> None:
    await _open_round(conn, round_id, event_id)
    cov = await conn.fetchrow(
        "SELECT c.*, s.stand_id, s.col_index FROM seat_coverages c "
        "JOIN checkin_seats s ON s.id=c.seat_id AND s.round_id=c.round_id "
        "WHERE c.id=$1 AND c.round_id=$2 FOR UPDATE OF c",
        coverage_id, round_id,
    )
    if cov is None:
        raise NotFoundError("ไม่พบรายการมอบหมาย")
    if not _allows(
        await _scopes(conn, round_id, actor_id),
        row=(cov["stand_id"], cov["col_index"]), release=True,
    ):
        raise ForbiddenError("ไม่มีสิทธิ์เปลี่ยนผู้แทนในหลักนี้")
    prior_event = await conn.fetchval(
        "SELECT 1 FROM checkin_events WHERE round_id=$1 AND coverage_id=$2 "
        "AND type=$3 AND request_id=$4",
        round_id, coverage_id, f"coverage_{action}", request_id,
    )
    if prior_event:
        return
    if cov["version"] != expected_version:
        raise ConflictError("รายการมอบหมายเปลี่ยนจากอีกเครื่อง กรุณาโหลดใหม่")

    if action == "confirm":
        if cov["status"] != "waiting":
            raise ConflictError("ยืนยันได้เฉพาะรายการที่รอเข้าที่")
        new_status = "confirmed"
        await conn.execute(
            "UPDATE seat_coverages SET status='confirmed', confirmed_by=$2, confirmed_at=now(), "
            "version=version+1 WHERE id=$1",
            coverage_id, actor_id,
        )
    elif action in ("cancel", "release"):
        if cov["status"] not in ("waiting", "confirmed"):
            raise ConflictError("รายการนี้จบแล้ว")
        new_status = "released" if action == "release" else "cancelled"
        await conn.execute(
            "UPDATE seat_coverages SET status=$2, ended_by=$3, ended_at=now(), end_reason=$4, "
            "version=version+1 WHERE id=$1",
            coverage_id, new_status, actor_id, reason,
        )
    else:
        raise ValidationError("คำสั่งไม่ถูกต้อง")

    await _bump_round(conn, round_id)
    await _log_event(
        conn, round_id, f"coverage_{action}", seat_id=cov["seat_id"], coverage_id=coverage_id,
        actor_id=actor_id, request_id=request_id, reason=reason,
        old={"status": cov["status"]}, new={"status": new_status},
    )


async def return_owner(
    conn, actor_id: int, event_id: int, round_id: int, seat_key: str,
    expected_revision: int, expected_version: int, request_id: UUID, reason: str | None = None,
) -> int:
    """Owner physically returned: record found and end the active coverage."""
    round_row = await _open_round(conn, round_id, event_id)
    seat = await conn.fetchrow(
        "SELECT id, stand_id, col_index FROM checkin_seats WHERE round_id=$1 AND seat_key=$2",
        round_id, seat_key,
    )
    if seat is None:
        raise NotFoundError("ไม่พบที่นั่งใน snapshot ของรอบ")
    if not _allows(
        await _scopes(conn, round_id, actor_id),
        row=(seat["stand_id"], seat["col_index"]), release=True,
    ):
        raise ForbiddenError("ไม่มีสิทธิ์คืนที่ในหลักนี้")
    prior_event = await conn.fetchval(
        "SELECT 1 FROM checkin_events WHERE round_id=$1 AND seat_id=$2 AND type='owner_returned' "
        "AND request_id=$3",
        round_id, seat["id"], request_id,
    )
    if prior_event:
        return await conn.fetchval(
            "SELECT COALESCE(max(revision),0) FROM checkin_seat_results WHERE round_id=$1 AND seat_id=$2",
            round_id, seat["id"],
        )
    if round_row["version"] != expected_version:
        raise ConflictError("ข้อมูลรอบเปลี่ยนแล้ว กรุณาโหลดใหม่")
    cov = await conn.fetchrow(
        "SELECT * FROM seat_coverages WHERE round_id=$1 AND seat_id=$2 "
        "AND status IN ('waiting','confirmed') FOR UPDATE",
        round_id, seat["id"],
    )
    if cov is None:
        raise ConflictError("ไม่มีผู้แทนที่ต้องคืนที่")
    prior = await conn.fetchrow(
        "SELECT revision, result FROM checkin_seat_results WHERE round_id=$1 AND seat_id=$2 "
        "ORDER BY revision DESC LIMIT 1",
        round_id, seat["id"],
    )
    current = prior["revision"] if prior else 0
    if current != expected_revision:
        raise ConflictError("ผลหลักถูกแก้จากอีกเครื่อง กรุณาโหลดใหม่")
    note = (reason or "").strip() or "ตรวจพบตัวจริงกลับมาที่นั่ง"
    await conn.execute(
        "INSERT INTO checkin_seat_results(round_id,seat_id,revision,result,reason,actor_id,request_id) "
        "VALUES($1,$2,$3,'found',$4,$5,$6)",
        round_id, seat["id"], current + 1, note, actor_id, request_id,
    )
    await conn.execute(
        "UPDATE seat_coverages SET status='released', ended_by=$2, ended_at=now(), end_reason=$3, "
        "version=version+1 WHERE id=$1",
        cov["id"], actor_id, note,
    )
    await _bump_round(conn, round_id)
    await _log_event(
        conn, round_id, "owner_returned", seat_id=seat["id"], coverage_id=cov["id"],
        actor_id=actor_id, request_id=request_id, reason=note,
        old={"status": cov["status"], "result": prior["result"] if prior else None},
        new={"status": "released", "result": "found"},
    )
    return current + 1


# ── summary ─────────────────────────────────────────────────────────

async def _compute_summary(conn, round_row) -> dict:
    round_id = int(round_row["id"])
    people_rows = await conn.fetch(
        "SELECT p.person_key, p.room, p.is_reserve, p.seat_id, p.reserve_zone,"
        "       r.status AS room_status"
        " FROM checkin_people p"
        " LEFT JOIN LATERAL ("
        "   SELECT status FROM checkin_room_results x"
        "   WHERE x.round_id=p.round_id AND x.person_key=p.person_key"
        "   ORDER BY revision DESC LIMIT 1"
        " ) r ON TRUE WHERE p.round_id=$1",
        round_id,
    )
    seat_rows = await conn.fetch(
        "SELECT DISTINCT ON (s.id) s.id, s.required, s.owner_key, s.zone, s.seat_key,"
        "       r.result"
        " FROM checkin_seats s LEFT JOIN checkin_seat_results r"
        " ON r.round_id=s.round_id AND r.seat_id=s.id"
        " WHERE s.round_id=$1 ORDER BY s.id, r.revision DESC",
        round_id,
    )
    coverage_rows = await conn.fetch(
        "SELECT seat_id, substitute_key, status FROM seat_coverages "
        "WHERE round_id=$1 AND status IN ('waiting','confirmed')",
        round_id,
    )
    covered = {row["seat_id"]: row for row in coverage_rows}
    occupied_people = {row["substitute_key"] for row in coverage_rows}

    seats = []
    for row in seat_rows:
        cov = covered.get(row["id"])
        coverage = (
            CoverageState.CONFIRMED if cov and cov["status"] == "confirmed"
            else CoverageState.WAITING if cov else CoverageState.NONE
        )
        seats.append(Seat(
            required=row["required"],
            has_owner=row["owner_key"] is not None,
            zone=row["zone"],
            result=SeatResult(row["result"]) if row["result"] in ("found", "recheck", "missing") else SeatResult.NONE,
            coverage=coverage,
        ))
    reserves = [
        Reserve(
            zone=row["reserve_zone"] or "default",
            room_present=row["room_status"] == "present",
            available=row["seat_id"] is None and row["person_key"] not in occupied_people,
        )
        for row in people_rows if row["is_reserve"]
    ]
    rooms = [
        RoomPerson(RoomStatus(
            row["room_status"] if row["room_status"] in ("present", "absent", "leave", "activity") else "unchecked"
        ))
        for row in people_rows
    ]
    result = summarize(rooms, seats, reserves, cross_zone_allowed=True)

    rooms_total = len({r["room"] for r in people_rows if r["room"]})
    rooms_submitted = await conn.fetchval(
        "SELECT COUNT(*) FROM checkin_submissions WHERE round_id=$1 AND kind='room' "
        "AND submitted_at IS NOT NULL",
        round_id,
    )
    rows_total = await conn.fetchval(
        "SELECT COUNT(*) FROM (SELECT DISTINCT stand_id, col_index FROM checkin_seats"
        " WHERE round_id=$1 AND required) x",
        round_id,
    )
    rows_submitted = await conn.fetchval(
        "SELECT COUNT(*) FROM checkin_submissions WHERE round_id=$1 AND kind='row' "
        "AND submitted_at IS NOT NULL",
        round_id,
    )
    workflow: list[str] = []
    state = round_row["state"]
    if state == "draft":
        workflow.append("round_not_open")
    released = round_row["released_at"] is not None
    if state == "open":
        if rooms_submitted < rooms_total:
            workflow.append("rooms_not_submitted")
        if rows_submitted < rows_total:
            workflow.append("rows_not_submitted")
    blockers = list(result.blockers) + workflow
    return {
        # The summary is always readable once the round leaves draft, even
        # with unchecked seats or an unresolved shortage. Blockers are shown
        # as warnings only.
        "can_summarize": state in ("open", "closed"),
        "complete": result.complete and not workflow and state != "draft",
        "blockers": blockers,
        "result_blockers": list(result.blockers),
        "workflow_blockers": workflow,
        "room_totals": result.room_totals,
        "required_seats": result.required_seats,
        "found_real": result.found_real,
        "missing_real": result.missing_real,
        "on_stand": result.on_stand,
        "must_assign": result.must_assign,
        "waiting_arrival": result.waiting_arrival,
        "already_replaced": result.already_replaced,
        "reserves_free": result.reserves_free,
        "net_shortage": result.net_shortage,
        "released": released,
        "rooms_total": rooms_total,
        "rooms_submitted": rooms_submitted,
        "rows_total": rows_total,
        "rows_submitted": rows_submitted,
        "people_total": len(people_rows),
        "people_checked": sum(
            1 for r in people_rows
            if r["room_status"] in ("present", "absent", "leave", "activity")
        ),
        "reserves_present": sum(
            1 for r in people_rows if r["is_reserve"] and r["room_status"] == "present"
        ),
        "reserves_total": sum(1 for r in people_rows if r["is_reserve"]),
    }


async def get_summary(conn, actor_id: int, event_id: int, round_id: int) -> dict:
    round_row = await conn.fetchrow(
        "SELECT * FROM checkin_rounds WHERE id=$1 AND event_id=$2", round_id, event_id
    )
    if round_row is None:
        raise NotFoundError("ไม่พบรอบเช็กชื่อ")
    if not _has_event_scope(await _scopes(conn, round_id, actor_id), release=True):
        raise ForbiddenError("ไม่มีสิทธิ์ดูยอดรวม")
    data = await _compute_summary(conn, round_row)
    return {
        "round_id": round_id,
        "state": round_row["state"],
        "version": round_row["version"],
        **data,
    }


# ── read models ─────────────────────────────────────────────────────

async def list_rounds(pool: asyncpg.Pool, actor_id: int, event_id: int) -> list[dict]:
    async with pool.acquire() as conn, conn.transaction(readonly=True):
        role_access = await _role_allows_checkin(conn, actor_id)
        if role_access:
            rows = await conn.fetch(
                "SELECT r.*, u.display_name AS created_by_name"
                " FROM checkin_rounds r LEFT JOIN users u ON u.id=r.created_by"
                " WHERE r.event_id=$1 ORDER BY r.created_at DESC, r.id DESC",
                event_id,
            )
        else:
            rows = await conn.fetch(
                "SELECT r.*, u.display_name AS created_by_name"
                " FROM checkin_rounds r LEFT JOIN users u ON u.id=r.created_by"
                " WHERE r.event_id=$1 AND EXISTS ("
                "   SELECT 1 FROM checkin_scopes s WHERE s.round_id=r.id AND s.user_id=$2"
                " ) ORDER BY r.created_at DESC, r.id DESC",
                event_id, actor_id,
            )
        out = []
        for row in rows:
            summary = None
            if role_access or _allows(await _scopes(conn, int(row["id"]), actor_id), release=True):
                summary = await _compute_summary(conn, row)
            out.append({
                "id": row["id"],
                "event_id": row["event_id"],
                "field_run_id": str(row["field_run_id"]) if row["field_run_id"] else None,
                "name": row["name"],
                "state": row["state"],
                "mode": row["mode"],
                "period_key": row["period_key"],
                "version": row["version"],
                "created_by": row["created_by"],
                "created_by_name": row["created_by_name"],
                "created_at": row["created_at"],
                "opened_at": row["opened_at"],
                "released_at": row["released_at"],
                "closed_at": row["closed_at"],
                "summary": summary,
            })
        return out


async def get_round_detail(
    pool: asyncpg.Pool, actor_id: int, event_id: int, round_id: int
) -> dict:
    async with pool.acquire() as conn, conn.transaction(readonly=True):
        round_row = await _round_exists(conn, round_id, event_id)
        scopes = await _scopes(conn, round_id, actor_id)
        if not scopes:
            raise ForbiddenError("ไม่มีสิทธิ์ในรอบเช็กชื่อนี้")
        event_scope = _has_event_scope(scopes)
        any_release = _allows(scopes, release=True)
        allowed_rooms = {s["scope_key"] for s in scopes if s["kind"] == "room"}
        allowed_rows = {s["scope_key"] for s in scopes if s["kind"] == "row"}

        stands = await conn.fetch(
            "SELECT id, name, rows, cols, row_label_style, col_label_style, row_label_prefix,"
            "       col_label_prefix FROM stands WHERE event_id=$1 AND deleted_at IS NULL",
            event_id,
        )
        stand_by_id = {int(s["id"]): s for s in stands}

        def row_label(stand_id: int, row_index: int) -> str:
            st = stand_by_id.get(stand_id)
            if st is None:
                return str(row_index + 1)
            try:
                rl, _ = seat_labels(
                    row_index, 0,
                    StandGeometry(rows=int(st["rows"]), cols=max(1, int(st["cols"]))),
                    st["row_label_style"], st["col_label_style"],
                    st["row_label_prefix"] or "", st["col_label_prefix"] or "",
                )
                return rl
            except Exception:
                return str(row_index + 1)

        def col_label(stand_id: int, col_index: int) -> str:
            st = stand_by_id.get(stand_id)
            if st is None:
                return str(col_index + 1)
            try:
                _, cl = seat_labels(
                    0, col_index,
                    StandGeometry(rows=max(1, int(st["rows"])), cols=int(st["cols"])),
                    st["row_label_style"], st["col_label_style"],
                    st["row_label_prefix"] or "", st["col_label_prefix"] or "",
                )
                return cl
            except Exception:
                return str(col_index + 1)

        people_rows = await conn.fetch(
            "SELECT p.*, r.status AS room_status, r.activity AS room_activity,"
            "       r.revision AS room_revision, r.reason AS room_reason,"
            "       r.recorded_at AS room_recorded_at, u.display_name AS room_actor_name"
            " FROM checkin_people p"
            " LEFT JOIN LATERAL ("
            "   SELECT * FROM checkin_room_results x WHERE x.round_id=p.round_id"
            "   AND x.person_key=p.person_key ORDER BY x.revision DESC LIMIT 1"
            " ) r ON TRUE"
            " LEFT JOIN users u ON u.id=r.actor_id"
            " WHERE p.round_id=$1",
            round_id,
        )
        seat_rows = await conn.fetch(
            "SELECT s.*, o.display_name AS owner_name, o.room AS owner_room,"
            "       o.user_id AS owner_user_id,"
            "       r.result AS seat_result, r.revision AS seat_revision, r.reason AS seat_reason,"
            "       r.recorded_at AS seat_recorded_at, ru.display_name AS seat_actor_name,"
            "       c.id AS coverage_id, c.substitute_key, c.status AS coverage_status,"
            "       c.version AS coverage_version, c.assigned_by, c.assigned_at, c.confirmed_by,"
            "       c.confirmed_at,"
            "       cu.display_name AS assigned_by_name, cu2.display_name AS confirmed_by_name,"
            "       sub.display_name AS substitute_name, sub.room AS substitute_room"
            " FROM checkin_seats s"
            " LEFT JOIN checkin_people o ON o.round_id=s.round_id AND o.person_key=s.owner_key"
            " LEFT JOIN LATERAL ("
            "   SELECT * FROM checkin_seat_results x WHERE x.round_id=s.round_id"
            "   AND x.seat_id=s.id ORDER BY x.revision DESC LIMIT 1"
            " ) r ON TRUE"
            " LEFT JOIN users ru ON ru.id=r.actor_id"
            " LEFT JOIN seat_coverages c ON c.round_id=s.round_id AND c.seat_id=s.id"
            "   AND c.status IN ('waiting','confirmed')"
            " LEFT JOIN checkin_people sub ON sub.round_id=s.round_id"
            "   AND sub.person_key=c.substitute_key"
            " LEFT JOIN users cu ON cu.id=c.assigned_by"
            " LEFT JOIN users cu2 ON cu2.id=c.confirmed_by"
            " WHERE s.round_id=$1 ORDER BY s.stand_id, s.row_index, s.col_index, s.id",
            round_id,
        )
        submissions = await conn.fetch(
            "SELECT kind, scope_key, submitted_at, submitted_by FROM checkin_submissions "
            "WHERE round_id=$1 AND submitted_at IS NOT NULL",
            round_id,
        )
        submitted_map = {(s["kind"], s["scope_key"]): s for s in submissions}
        coverage_history = await conn.fetch(
            "SELECT c.*, s.seat_key, s.label, o.display_name AS owner_name,"
            "       sub.display_name AS substitute_name,"
            "       au.display_name AS assigned_by_name, cu.display_name AS confirmed_by_name,"
            "       eu.display_name AS ended_by_name"
            " FROM seat_coverages c JOIN checkin_seats s ON s.id=c.seat_id AND s.round_id=c.round_id"
            " LEFT JOIN checkin_people o ON o.round_id=s.round_id AND o.person_key=s.owner_key"
            " LEFT JOIN checkin_people sub ON sub.round_id=s.round_id"
            "   AND sub.person_key=c.substitute_key"
            " LEFT JOIN users au ON au.id=c.assigned_by"
            " LEFT JOIN users cu ON cu.id=c.confirmed_by"
            " LEFT JOIN users eu ON eu.id=c.ended_by"
            " WHERE c.round_id=$1 ORDER BY c.assigned_at DESC, c.id DESC",
            round_id,
        )
        history = await conn.fetch(
            "SELECT e.*, s.label AS seat_label, s.seat_key AS seat_key,"
            "       u.display_name AS actor_name"
            " FROM checkin_events e"
            " LEFT JOIN checkin_seats s ON s.id=e.seat_id AND s.round_id=e.round_id"
            " LEFT JOIN users u ON u.id=e.actor_id"
            " WHERE e.round_id=$1 ORDER BY e.created_at DESC, e.id DESC LIMIT 300",
            round_id,
        )

        # Which seats and people may this actor see?
        visible_seat_keys: set[str] = set()
        for s in seat_rows:
            rk = _row_key(int(s["stand_id"]), int(s["col_index"]))
            if event_scope or rk in allowed_rows:
                visible_seat_keys.add(s["seat_key"])

        active_by_substitute: dict[str, dict] = {}
        for c in coverage_history:
            if c["status"] in ("waiting", "confirmed"):
                active_by_substitute[c["substitute_key"]] = dict(c)

        visible_people_keys: set[str] = set()
        if event_scope:
            visible_people_keys = {p["person_key"] for p in people_rows}
        else:
            for p in people_rows:
                if p["room"] in allowed_rooms:
                    visible_people_keys.add(p["person_key"])
            for s in seat_rows:
                if s["seat_key"] in visible_seat_keys:
                    if s["owner_key"]:
                        visible_people_keys.add(s["owner_key"])
                    if s["substitute_key"]:
                        visible_people_keys.add(s["substitute_key"])

        # People output
        people_out = []
        for p in people_rows:
            if p["person_key"] not in visible_people_keys:
                continue
            room_status = p["room_status"] if p["room_status"] in ("present", "absent", "leave", "activity") else None
            cov = active_by_substitute.get(p["person_key"])
            people_out.append({
                "key": p["person_key"],
                "name": p["display_name"],
                "room": p["room"] or "ไม่ระบุห้อง",
                "seat_id": p["seat_id"],
                "is_reserve": p["is_reserve"],
                "reserve_zone": p["reserve_zone"],
                "user_id": p["user_id"],
                "student_no": p["student_no"],
                "room_revision": p["room_revision"] or 0,
                "room_result": {
                    "status": room_status,
                    "activity": p["room_activity"],
                    "revision": p["room_revision"] or 0,
                    "reason": p["room_reason"],
                    "recorded_at": p["room_recorded_at"],
                    "actor_name": p["room_actor_name"],
                } if room_status else None,
                "active_seat_key": cov["seat_key"] if cov else None,
                "active_coverage_status": cov["status"] if cov else None,
            })
        all_people_by_key = {p["person_key"]: p for p in people_rows}
        room_status_by_person = {
            p["person_key"]: (p["room_status"] if p["room_status"] in ("present", "absent", "leave", "activity") else None)
            for p in people_rows
        }

        # Seats output
        seats_out = []
        for s in seat_rows:
            if s["seat_key"] not in visible_seat_keys:
                continue
            coverage = None
            if s["coverage_id"]:
                coverage = {
                    "id": str(s["coverage_id"]),
                    "substitute_key": s["substitute_key"],
                    "substitute_name": s["substitute_name"],
                    "substitute_room": s["substitute_room"],
                    "status": s["coverage_status"],
                    "version": s["coverage_version"],
                    "assigned_by": s["assigned_by"],
                    "assigned_by_name": s["assigned_by_name"],
                    "assigned_at": s["assigned_at"],
                    "confirmed_by": s["confirmed_by"],
                    "confirmed_by_name": s["confirmed_by_name"],
                    "confirmed_at": s["confirmed_at"],
                }
            seats_out.append({
                "key": s["seat_key"],
                "label": s["label"],
                "stand_id": s["stand_id"],
                "stand_name": stand_by_id.get(int(s["stand_id"]))["name"]
                if int(s["stand_id"]) in stand_by_id else f"แสตน {s['stand_id']}",
                "row_index": s["row_index"],
                "col_index": s["col_index"],
                "row_label": row_label(int(s["stand_id"]), int(s["row_index"])),
                "col_label": col_label(int(s["stand_id"]), int(s["col_index"])),
                "row_key": _row_key(int(s["stand_id"]), int(s["col_index"])),
                "col_key": _row_key(int(s["stand_id"]), int(s["col_index"])),
                "zone": s["zone"],
                "required": s["required"],
                "owner_key": s["owner_key"],
                "owner_name": s["owner_name"],
                "owner_room": s["owner_room"] or "ไม่ระบุห้อง",
                "owner_room_status": room_status_by_person.get(s["owner_key"]),
                "seat_result": s["seat_result"] if s["seat_result"] in ("found", "recheck", "missing") else None,
                "seat_revision": s["seat_revision"] or 0,
                "seat_reason": s["seat_reason"],
                "seat_recorded_at": s["seat_recorded_at"],
                "seat_actor_name": s["seat_actor_name"],
                "coverage": coverage,
            })

        # Rooms (from people visible to this actor)
        rooms_map: dict[str, dict] = {}
        for p in people_out:
            room = p["room"]
            entry = rooms_map.get(room)
            if entry is None:
                sub = submitted_map.get(("room", room))
                entry = {
                    "key": room, "submitted": sub is not None,
                    "submitted_at": sub["submitted_at"] if sub else None,
                    "counts": {"present": 0, "absent": 0, "leave": 0, "activity": 0, "unchecked": 0},
                    "total": 0,
                }
                rooms_map[room] = entry
            status = p["room_result"]["status"] if p["room_result"] else "unchecked"
            entry["counts"][status] += 1
            entry["total"] += 1
        rooms_out = [rooms_map[k] for k in sorted(rooms_map)]

        # Rows (from visible seats)
        rows_map: dict[str, dict] = {}
        for s in seats_out:
            rk = s["row_key"]
            entry = rows_map.get(rk)
            if entry is None:
                sub = submitted_map.get(("row", rk))
                entry = {
                    "key": rk, "stand_id": s["stand_id"], "stand_name": s["stand_name"],
                    "col_index": s["col_index"], "col_label": s["col_label"],
                    "row_index": s["row_index"], "row_label": s["col_label"],
                    "label": f"{s['stand_name']} · หลัก {s['col_label']}",
                    "total": 0, "required": 0,
                    "counts": {"found": 0, "missing": 0, "recheck": 0, "none": 0},
                    "submitted": sub is not None,
                    "submitted_at": sub["submitted_at"] if sub else None,
                }
                rows_map[rk] = entry
            entry["total"] += 1
            if s["required"]:
                entry["required"] += 1
            entry["counts"][s["seat_result"] or "none"] += 1
        rows_out = sorted(rows_map.values(), key=lambda r: (r["stand_id"], r["col_index"]))

        # Reconciliation between room observations and stand observations.
        conflicts = []
        if event_scope:
            for s in seats_out:
                if not s["owner_key"]:
                    continue
                owner = all_people_by_key.get(s["owner_key"])
                room_status = room_status_by_person.get(s["owner_key"])
                seat_result = s["seat_result"]
                if room_status is None or seat_result is None:
                    continue
                is_conflict = (
                    (room_status == "present" and seat_result == "missing")
                    or (room_status in ("absent", "leave", "activity") and seat_result == "found")
                )
                if is_conflict:
                    conflicts.append({
                        "seat_key": s["key"], "label": s["label"],
                        "stand_id": s["stand_id"], "row_index": s["row_index"],
                        "col_index": s["col_index"],
                        "owner_key": s["owner_key"],
                        "owner_name": owner["display_name"] if owner else s["owner_name"],
                        "room": owner["room"] if owner else s["owner_room"],
                        "room_status": room_status, "seat_result": seat_result,
                        "type": "conflict",
                    })

        # Reserve pool (only meaningful to scopes that can manage coverage)
        reserve_pool = []
        if any_release:
            for p in people_rows:
                if not p["is_reserve"]:
                    continue
                cov = active_by_substitute.get(p["person_key"])
                reserve_pool.append({
                    "key": p["person_key"], "name": p["display_name"],
                    "room": p["room"] or "ไม่ระบุห้อง",
                    "room_status": p["room_status"],
                    "present": p["room_status"] == "present",
                    "seat_id": p["seat_id"],
                    "active_seat_key": cov["seat_key"] if cov else None,
                    "active_seat_label": cov["label"] if cov else None,
                    "active_status": cov["status"] if cov else None,
                    "available": (
                        p["seat_id"] is None and cov is None and p["room_status"] == "present"
                    ),
                })

        summary = await _compute_summary(conn, round_row) if any_release else None
        meta = round_row["snapshot_meta"]
        if isinstance(meta, str):
            try:
                meta = json.loads(meta)
            except ValueError:
                meta = {}

        return {
            "round": {
                "id": round_row["id"], "event_id": round_row["event_id"],
                "field_run_id": str(round_row["field_run_id"]) if round_row["field_run_id"] else None,
                "name": round_row["name"], "state": round_row["state"],
                "mode": round_row["mode"],
                "period_key": round_row["period_key"], "version": round_row["version"],
                "created_by": round_row["created_by"],
                "created_at": round_row["created_at"], "opened_at": round_row["opened_at"],
                "released_at": round_row["released_at"], "closed_at": round_row["closed_at"],
                "released_by": round_row["released_by"], "closed_by": round_row["closed_by"],
                "meta": meta or {},
            },
            "access": {
                "event": event_scope,
                "rooms": sorted(allowed_rooms),
                "rows": sorted(allowed_rows),
                "can_release_round": _has_event_scope(scopes, release=True),
                "can_manage_coverage": _allows(scopes, release=True),
                "scope_keys": [
                    {"kind": s["kind"], "scope_key": s["scope_key"], "can_release": s["can_release"]}
                    for s in scopes
                ],
            },
            "people": people_out,
            "seats": seats_out,
            "rooms": rooms_out,
            "rows": rows_out,
            "reserve_pool": reserve_pool,
            "conflicts": conflicts,
            "coverages": [
                {
                    "id": str(c["id"]), "seat_key": c["seat_key"], "label": c["label"],
                    "owner_name": c["owner_name"], "substitute_key": c["substitute_key"],
                    "substitute_name": c["substitute_name"], "status": c["status"],
                    "version": c["version"], "assigned_by_name": c["assigned_by_name"],
                    "assigned_at": c["assigned_at"], "confirmed_by_name": c["confirmed_by_name"],
                    "confirmed_at": c["confirmed_at"], "ended_by_name": c["ended_by_name"],
                    "ended_at": c["ended_at"], "end_reason": c["end_reason"],
                }
                for c in coverage_history
            ],
            "history": [
                {
                    "id": h["id"], "type": h["type"], "seat_label": h["seat_label"],
                    "person_key": h["person_key"], "seat_key": h["seat_key"],
                    "actor_name": h["actor_name"], "reason": h["reason"],
                    "old_value": h["old_value"], "new_value": h["new_value"],
                    "coverage_id": str(h["coverage_id"]) if h["coverage_id"] else None,
                    "created_at": h["created_at"],
                }
                for h in history
            ],
            "summary": summary,
        }
