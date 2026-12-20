"""Help cases (issues) for pilot field runs: create, claim, transfer, resolve, cancel, note (B3-2)."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from uuid import UUID, uuid4

import asyncpg

from core.config import settings
from core.exceptions import ConflictError, ForbiddenError, NotFoundError, ValidationError
from core.logger import AuditLogger
from core.rbac import (
    authorized_scope_cells, has_field_grant, require_event_permission,
)
from services import field_assignments_service, viewer_service

CATEGORIES = ("lost", "torn", "no_page", "mismatch", "other", "no_access")
STATUSES = ("waiting", "claimed", "resolved", "cancelled")
MAX_NOTE_CHARS = 200
MAX_CREATE_PER_MINUTE = 5


class IssueConflict(ConflictError):
    def __init__(self, current: dict, message: str = "สถานะเรื่องหรือสิทธิ์เปลี่ยนไป กรุณาตรวจใหม่"):
        super().__init__(message)
        self.current = current


def _hash(payload: dict) -> str:
    canonical = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _jsonb(v):
    return json.loads(v) if isinstance(v, str) else (v or [])


async def _open_run(conn, event_id: int, *, lock: bool = False,
                    share: bool = False) -> dict | None:
    clause = " FOR SHARE" if share else (" FOR UPDATE" if lock else "")
    return await conn.fetchrow(f"""
        SELECT run_id, conductor_id, revision, release_id, queue_revision, published_version,
               collect, help_enabled, ended_at
        FROM field_runs WHERE event_id=$1 AND ended_at IS NULL AND deleted_at IS NULL{clause}
    """, event_id)


async def _intake(conn, event_id: int, *, lock: bool = False,
                  share: bool = False) -> dict:
    """Return the open run when help intake is allowed, else raise IssueConflict."""
    run = await _open_run(conn, event_id, lock=lock, share=share)
    if run is None:
        raise IssueConflict({"state": "no_run"}, "ยังไม่มีรอบสนามที่เปิดอยู่")
    if not settings.FIELD_HELP_MASTER_ENABLED:
        raise IssueConflict({"state": "help_disabled"}, "ยังไม่เปิดระบบขอความช่วยเหลือ")
    if not bool(run["help_enabled"]):
        raise IssueConflict({"state": "help_disabled"}, "รอบนี้ยังไม่เปิดรับเรื่องช่วยเหลือ")
    return run


def _seat_snapshot(roster) -> dict:
    return {
        "stand_id": int(roster["stand_id"]),
        "row": int(roster["row_index"]),
        "col": int(roster["col_index"]),
        "student_name": roster.get("student_name"),
        "student_code": roster.get("student_code"),
    }


def _payload(row, actor_id: int) -> dict:
    return {
        "case": str(row["case_id"]),
        "status": row["status"],
        "revision": int(row["revision"]),
        "mine": (row["owner_id"] == actor_id) or (row["assignee_id"] == actor_id),
        "owner": row["owner_id"],
        "assignee": row["assignee_id"],
        "category": row["category"],
        "opened_at": row["opened_at"].isoformat() if row["opened_at"] else None,
        "as_of": _now_iso(),
    }


async def _case_row(conn, event_id: int, case_id: UUID, *, lock: bool = False) -> dict:
    clause = " FOR UPDATE" if lock else ""
    row = await conn.fetchrow(f"""
        SELECT case_id, event_id, run_id, owner_id, recorded_by, assignment_id,
               seat_stand_id, seat_row, seat_col, seat_snapshot, opened_at,
               live_dispatch, viewed_stunt, category, status, assignee_id, revision, ended_at
        FROM help_cases
        WHERE event_id=$1 AND case_id=$2 AND deleted_at IS NULL{clause}
    """, event_id, case_id)
    if row is None:
        raise NotFoundError("ไม่พบเรื่องนี้")
    return row


async def _write_change(conn, event_id: int, case_id: UUID, revision: int, action: str,
                        actor_id: int, *, reason: str | None, visibility: str,
                        subject_key: str | None, run_id, payload: dict,
                        entity: str = "help_case") -> None:
    await conn.execute("""
        INSERT INTO field_changes (
            event_id, entity, entity_id, revision, action, actor_id, reason, visibility,
            subject_key, run_id, dispatch_id, payload
        ) VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12::jsonb)
    """, event_id, entity, str(case_id), revision, action, actor_id, reason, visibility,
        subject_key, run_id, payload.get("dispatch"), json.dumps(payload, ensure_ascii=False))


async def _publish(event_id: int, *, case_id=None, revision: int | None = None,
                   subject_key: str | None = None) -> None:
    from core import field_stream
    await field_stream.publish_dirty(event_id)
    if case_id is not None and revision is not None:
        await field_stream.publish_issue_changed(event_id, str(case_id), revision)
    if case_id is not None and revision is not None and subject_key is not None:
        await field_stream.publish_issue_own(event_id, subject_key, str(case_id), revision)


async def _require_help_manage(conn, actor_id: int, event_id: int, *,
                               seat: tuple | None = None, lock: bool = False) -> bool:
    """True when the actor holds event-wide help.manage. False when zone-scoped (seat required)."""
    if await has_field_grant(conn, actor_id, event_id, "help.manage", seat=seat, lock=lock):
        return True
    event_wide, cells = await authorized_scope_cells(conn, actor_id, event_id, "help.manage")
    if event_wide:
        return True
    if not cells:
        raise ForbiddenError("ไม่มีสิทธิ์จัดการเรื่องสนามสำหรับงานหรือตำแหน่งนี้")
    return False


async def _can_manage(conn, actor_id: int, event_id: int, case, *, lock: bool = False) -> bool:
    """Actor has help.manage covering the case's seat (or any zone for anonymous cases)."""
    if case["seat_stand_id"] is None:
        if await has_field_grant(conn, actor_id, event_id, "help.manage", lock=lock):
            return True
        _, cells = await authorized_scope_cells(conn, actor_id, event_id, "help.manage")
        return bool(cells)
    return await has_field_grant(
        conn, actor_id, event_id, "help.manage",
        seat=(case["seat_stand_id"], case["seat_row"], case["seat_col"]), lock=lock,
    )


async def _resolve_proxy_target(conn, event_id: int, *, assignment_id: UUID | None,
                                seat: tuple | None) -> tuple[int | None, dict | None]:
    """Resolve a proxy target to (owner_user_id, roster). owner None = anonymous proxy."""
    roster = None
    if assignment_id is not None:
        roster = await conn.fetchrow("""
            SELECT r.id, r.stand_id, r.row_index, r.col_index, r.pirivoice_user_id,
                   r.student_code, r.student_name
            FROM assignments a
            JOIN seat_rosters r ON r.id = a.roster_id AND r.event_id = a.event_id
            WHERE a.event_id=$1 AND a.assignment_id=$2 AND a.valid_to IS NULL AND a.deleted_at IS NULL
        """, event_id, assignment_id)
    elif seat is not None:
        roster = await conn.fetchrow("""
            SELECT id, stand_id, row_index, col_index, pirivoice_user_id, student_code, student_name
            FROM seat_rosters
            WHERE event_id=$1 AND stand_id=$2 AND row_index=$3 AND col_index=$4 AND deleted_at IS NULL
        """, event_id, seat[0], seat[1], seat[2])
    else:
        raise ValidationError("ระบุเป้าหมายเรื่อง (assignment_id หรือ seat)")
    if roster is None:
        raise NotFoundError("ไม่พบที่นั่งเป้าหมายในงานนี้")
    owner = None
    if roster["pirivoice_user_id"] is not None:
        owner = await conn.fetchval(
            "SELECT id FROM users WHERE pirivoice_user_id=$1 AND deleted_at IS NULL",
            roster["pirivoice_user_id"],
        )
    return owner, roster


async def _insert_case(conn, *, event_id: int, run_id: UUID, owner_id: int | None,
                       recorded_by: int, roster: dict | None, subject_key: str | None,
                       assignment_id: UUID | None, live_dispatch: UUID | None,
                       viewed_stunt: int | None, category: str) -> dict:
    case_id = uuid4()
    seat_stand = seat_row = seat_col = None
    seat_snapshot = None
    if roster is not None:
        seat_stand = int(roster["stand_id"])
        seat_row = int(roster["row_index"])
        seat_col = int(roster["col_index"])
        seat_snapshot = json.dumps(_seat_snapshot(roster), ensure_ascii=False)
    return await conn.fetchrow("""
        INSERT INTO help_cases (
            case_id, event_id, run_id, owner_id, recorded_by, assignment_id,
            seat_stand_id, seat_row, seat_col, seat_snapshot, live_dispatch, viewed_stunt,
            category, status, revision
        ) VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10::jsonb,$11,$12,$13,'waiting',1)
        RETURNING case_id, event_id, run_id, owner_id, recorded_by, assignment_id,
                  seat_stand_id, seat_row, seat_col, seat_snapshot, opened_at,
                  live_dispatch, viewed_stunt, category, status, assignee_id, revision, ended_at
    """, case_id, event_id, run_id, owner_id, recorded_by, assignment_id,
        seat_stand, seat_row, seat_col, seat_snapshot, live_dispatch, viewed_stunt, category)


async def _create(pool, *, event_id: int, actor_id: int, owner_id: int | None,
                  roster: dict | None, subject_key: str | None, category: str,
                  viewed_stunt: int | None, request_id: UUID, operation: str,
                  assignment_id: UUID | None = None) -> dict:
    if category not in CATEGORIES:
        raise ValidationError("category ไม่ถูกต้อง")
    async with pool.acquire() as conn:
        async with conn.transaction():
            # NB: callers (create_self / create_proxy) already enforce their own auth
            # (viewer window, or help.manage); this path only pins the event + intake gate.
            # Shared event/run locks let concurrent intakes proceed; only the same
            # actor (retry/rate-limit) and the same owner+category (dedup) serialize.
            state_row = await conn.fetchrow("""
                SELECT field_state FROM events
                WHERE id=$1 AND deleted_at IS NULL AND project_mode='card_stunt' FOR SHARE
            """, event_id)
            if state_row is None:
                raise NotFoundError("ไม่พบ event")
            if state_row["field_state"] == "legacy":
                raise NotFoundError("งานนี้ยังไม่เปิดโหมดสนาม")
            lock_keys = [f"help_actor:{event_id}:{actor_id}"]
            if owner_id is not None:
                lock_keys.append(f"help_owner:{event_id}:{owner_id}:{category}")
            await conn.execute(
                "SELECT " + ", ".join(
                    f"pg_advisory_xact_lock(hashtext(${i + 1}))"
                    for i in range(len(lock_keys))
                ),
                *lock_keys,
            )
            run = await _intake(conn, event_id, share=True)
            body_hash = _hash({
                "category": category, "viewed_stunt": viewed_stunt,
                "owner": owner_id, "assignment": None if assignment_id is None else str(assignment_id),
            })
            prior = await conn.fetchrow("""
                SELECT body_hash, result_ref FROM field_requests
                WHERE event_id=$1 AND actor_id=$2 AND operation=$3 AND request_id=$4
            """, event_id, actor_id, operation, request_id)
            if prior is not None:
                if prior["body_hash"] != body_hash:
                    raise ConflictError("request_id นี้ถูกใช้กับคำขออื่นแล้ว")
                stored = prior["result_ref"]
                return json.loads(stored) if isinstance(stored, str) else stored
            # Dedup an already-open case of the same owner + category (return it, don't duplicate).
            if owner_id is not None:
                existing = await conn.fetchrow("""
                    SELECT * FROM help_cases
                    WHERE event_id=$1 AND owner_id=$2 AND category=$3
                      AND ended_at IS NULL AND deleted_at IS NULL
                    ORDER BY opened_at LIMIT 1
                """, event_id, owner_id, category)
                if existing is not None:
                    result = _payload(existing, actor_id)
                    await conn.execute("""
                        INSERT INTO field_requests (event_id, actor_id, operation, request_id, body_hash, result_ref)
                        VALUES ($1,$2,$3,$4,$5,$6::jsonb)
                    """, event_id, actor_id, operation, request_id, body_hash,
                        json.dumps(result, ensure_ascii=False))
                    return result
            # Rate limit new creations per recorder.
            created = await conn.fetchval("""
                SELECT count(*) FROM help_cases
                WHERE event_id=$1 AND recorded_by=$2 AND opened_at > now() - interval '1 minute'
            """, event_id, actor_id)
            if int(created) >= MAX_CREATE_PER_MINUTE:
                raise ValidationError("ส่งเรื่องใหม่ถี่เกินไป กรุณายกมือเรียกสตาฟประจำแถว")
            live_dispatch = await field_assignments_service.active_dispatch(conn, event_id)
            case = await _insert_case(
                conn, event_id=event_id, run_id=run["run_id"], owner_id=owner_id,
                recorded_by=actor_id, roster=roster, subject_key=subject_key,
                assignment_id=assignment_id, live_dispatch=live_dispatch["dispatch_id"]
                    if live_dispatch else None,
                viewed_stunt=viewed_stunt, category=category,
            )
            result = _payload(case, actor_id)
            await _write_change(
                conn, event_id, case["case_id"], 1, "create", actor_id,
                reason=category, visibility="staff", subject_key=subject_key,
                run_id=run["run_id"], payload={"category": category, "source": operation},
            )
            if subject_key is not None:
                await _write_change(
                    conn, event_id, case["case_id"], 1, "create", actor_id,
                    reason=category, visibility="subject", subject_key=subject_key,
                    run_id=run["run_id"], payload={"category": category}, entity="help_case_owner",
                )
            await AuditLogger("field_issues").log(
                conn, "CREATE_HELP_CASE", str(actor_id), "web",
                user_id=actor_id, entity_type="help_case", entity_id=str(case["case_id"]),
                new_values={"category": category, "owner_id": owner_id,
                            "recorded_by": actor_id, "request_id": str(request_id)},
            )
            await conn.execute("""
                INSERT INTO field_requests (event_id, actor_id, operation, request_id, body_hash, result_ref)
                VALUES ($1,$2,$3,$4,$5,$6::jsonb)
            """, event_id, actor_id, operation, request_id, body_hash,
                json.dumps(result, ensure_ascii=False))
    await _publish(event_id, case_id=case["case_id"], revision=1, subject_key=subject_key)
    return result


async def create_self(pool, user_id: int, slug: str, *, category: str,
                      viewed_stunt: int | None, request_id: UUID) -> dict:
    if category not in CATEGORIES:
        raise ValidationError("category ไม่ถูกต้อง")
    if category == "no_access":
        # เข้าเว็บไม่ได้ = ผู้แจ้งเข้าหน้าไม่ได้ ⇒ ต้องให้ทีมสนาม proxy เท่านั้น
        raise ValidationError("กรุณาแจ้งสตาฟประจำแถวให้ช่วยบันทึกเรื่องนี้")
    async with pool.acquire() as conn, conn.transaction(isolation="repeatable_read", readonly=True):
        pvid, sc = await viewer_service._user_identity(conn, user_id)
        ev = await viewer_service._get_public_event(conn, slug)
        await viewer_service.assert_viewer_window(conn, ev, user_id, audit=False)
        roster = await conn.fetchrow(
            f"SELECT r.id, r.stand_id, r.row_index, r.col_index, r.student_code,"
            f" r.pirivoice_user_id, r.student_name FROM seat_rosters r"
            f" WHERE r.event_id = $3 AND r.deleted_at IS NULL AND {viewer_service._match_condition()}"
            f" ORDER BY r.id LIMIT 1",
            pvid, sc, ev["id"],
        )
        if roster:
            subject = field_assignments_service.subject_key(
                roster["pirivoice_user_id"], roster["student_code"], roster["id"],
            )
        else:
            # An assigned substitute may open their own help case for the seat
            # they currently cover. The case belongs to the substitute (not the
            # permanent owner) and never copies the owner's existing cases.
            from services.checkin import access as checkin_access
            cov = await checkin_access.substitute_active_coverage(
                conn, int(ev["id"]), int(user_id), pvid,
            )
            if cov is None:
                raise ForbiddenError("NOT_IN_ROSTER")
            roster = await checkin_access.owner_roster_for_coverage(conn, int(ev["id"]), cov)
            if roster is None:
                raise ForbiddenError("NOT_IN_ROSTER")
            subject = (
                f"pv:{int(pvid)}" if pvid is not None
                else (f"sc:{sc}" if sc else None)
            ) or field_assignments_service.subject_key(
                roster["pirivoice_user_id"], roster["student_code"], roster["id"],
            )
        event_id = ev["id"]
    return await _create(
        pool, event_id=event_id, actor_id=user_id, owner_id=user_id,
        roster=roster, subject_key=subject, category=category,
        viewed_stunt=viewed_stunt, request_id=request_id, operation="issue_self",
    )


async def create_proxy(pool, actor_id: int, event_id: int, *, category: str,
                       assignment_id: UUID | None, seat: tuple | None,
                       viewed_stunt: int | None, request_id: UUID) -> dict:
    async with pool.acquire() as conn, conn.transaction(isolation="repeatable_read", readonly=True):
        await require_event_permission(conn, actor_id, event_id, "VIEW_EVENTS")
        await _require_help_manage(conn, actor_id, event_id)
        owner, roster = await _resolve_proxy_target(
            conn, event_id, assignment_id=assignment_id, seat=seat,
        )
        subject = None
        if owner is not None:
            subject = field_assignments_service.subject_key(
                roster["pirivoice_user_id"], roster["student_code"], roster["id"],
            )
    return await _create(
        pool, event_id=event_id, actor_id=actor_id, owner_id=owner,
        roster=roster, subject_key=subject, category=category,
        viewed_stunt=viewed_stunt, request_id=request_id, operation="issue_proxy",
        assignment_id=assignment_id,
    )


async def _transition_core(
    conn, actor_id: int, event_id: int, case_id: UUID, *, action: str,
    expected_revision: int, request_id: UUID, assignee_id: int | None,
    reason: str | None, note: str | None,
) -> tuple[dict, bool, str | None]:
    """Dedup + CAS + apply inside an open transaction (caller locks the event)."""
    body_hash = _hash({
        "action": action, "expected_revision": int(expected_revision),
        "assignee": assignee_id, "reason": reason, "note": note,
    })
    prior = await conn.fetchrow("""
        SELECT body_hash, result_ref FROM field_requests
        WHERE event_id=$1 AND actor_id=$2 AND operation='issue_transition' AND request_id=$3
    """, event_id, actor_id, request_id)
    if prior is not None:
        if prior["body_hash"] != body_hash:
            raise ConflictError("request_id นี้ถูกใช้กับคำขออื่นแล้ว")
        stored = prior["result_ref"]
        return json.loads(stored) if isinstance(stored, str) else stored, False, None
    case = await _case_row(conn, event_id, case_id, lock=True)
    if case["ended_at"] is not None:
        raise IssueConflict(_payload(case, actor_id), "เรื่องนี้ปิดไปแล้ว")
    if int(expected_revision) != int(case["revision"]):
        raise IssueConflict(_payload(case, actor_id), "มีข้อมูลใหม่กว่าที่ส่งมา กรุณาตรวจล่าสุด")
    status = case["status"]
    new_rev = int(case["revision"]) + 1
    target_assignee = case["assignee_id"]
    new_status = status

    if action == "claim":
        if status != "waiting":
            raise IssueConflict(_payload(case, actor_id), "เรื่องนี้มีผู้รับไปแล้ว")
        if not await _can_manage(conn, actor_id, event_id, case, lock=True):
            raise ForbiddenError("ไม่มีสิทธิ์จัดการเรื่องในโซนนี้")
        target_assignee = actor_id
        new_status = "claimed"
    elif action == "transfer":
        if status != "claimed":
            raise IssueConflict(_payload(case, actor_id), "เฉพาะเรื่องที่รับแล้วเท่านั้นที่โอนได้")
        if case["assignee_id"] != actor_id and not await _can_manage(
            conn, actor_id, event_id, case, lock=True,
        ):
            raise ForbiddenError("เฉพาะผู้รับหรือผู้มีสิทธิ์จัดการเรื่องเท่านั้นที่โอนได้")
        if assignee_id is None:
            new_status = "waiting"
            target_assignee = None
        else:
            if not await has_field_grant(conn, assignee_id, event_id, "help.manage"):
                event_wide, cells = await authorized_scope_cells(
                    conn, assignee_id, event_id, "help.manage",
                )
                if not event_wide and not cells:
                    raise ValidationError("ผู้รับโอนต้องมีสิทธิ์จัดการเรื่องในงานนี้")
            target_assignee = assignee_id
            new_status = "claimed"
    elif action == "resolve":
        if status != "claimed":
            raise IssueConflict(_payload(case, actor_id), "เฉพาะเรื่องที่รับแล้วเท่านั้นที่ปิดได้")
        if case["assignee_id"] != actor_id and not await _can_manage(
            conn, actor_id, event_id, case, lock=True,
        ):
            raise ForbiddenError("เฉพาะผู้รับหรือผู้มีสิทธิ์จัดการเรื่องเท่านั้นที่ปิดได้")
        if reason is None:
            raise ValidationError("ปิดเรื่องต้องระบุเหตุผล")
        new_status = "resolved"
    elif action == "cancel":
        if status == "waiting":
            if case["owner_id"] != actor_id and not await _can_manage(
                conn, actor_id, event_id, case, lock=True,
            ):
                raise ForbiddenError("เฉพาะเจ้าของเรื่องเท่านั้นที่ยกเลิกได้")
        elif status == "claimed":
            if case["assignee_id"] != actor_id and not await _can_manage(
                conn, actor_id, event_id, case, lock=True,
            ):
                raise ForbiddenError("เฉพาะผู้รับหรือผู้มีสิทธิ์จัดการเรื่องเท่านั้นที่ยกเลิกได้")
        else:
            raise IssueConflict(_payload(case, actor_id), "เรื่องนี้ปิดไปแล้ว")
        new_status = "cancelled"
    elif action == "note":
        if status not in ("waiting", "claimed"):
            raise IssueConflict(_payload(case, actor_id), "เรื่องนี้ปิดไปแล้ว")
        if case["owner_id"] != actor_id and case["assignee_id"] != actor_id and not await _can_manage(
            conn, actor_id, event_id, case, lock=True,
        ):
            raise ForbiddenError("เฉพาะเจ้าของ ผู้รับ หรือผู้มีสิทธิ์จัดการเรื่องเท่านั้นที่เพิ่มข้อมูลได้")
        if note is None:
            raise ValidationError("note ต้องมีข้อความ")
    else:
        raise ValidationError("action ไม่ถูกต้อง")

    await conn.execute("""
        UPDATE help_cases
        SET status=$3, assignee_id=$4, revision=$5, updated_at=now(),
            ended_at = CASE WHEN $3::text IN ('resolved','cancelled') THEN now() ELSE ended_at END
        WHERE event_id=$1 AND case_id=$2
    """, event_id, case_id, new_status, target_assignee, new_rev)
    run = await _open_run(conn, event_id)
    subject_key = None
    if case["owner_id"] is not None:
        subject_key = await conn.fetchval("""
            SELECT CASE WHEN pirivoice_user_id IS NOT NULL THEN 'pv:'||pirivoice_user_id
                        WHEN student_code IS NOT NULL THEN 'sc:'||student_code END
            FROM users WHERE id=$1
        """, case["owner_id"])
    await _write_change(
        conn, event_id, case_id, new_rev, action, actor_id,
        reason=reason if reason is not None else note,
        visibility="staff", subject_key=subject_key,
        run_id=run["run_id"] if run else case["run_id"],
        payload={"status": new_status, "assignee": target_assignee,
                 "note": note, "reason": reason},
    )
    if subject_key is not None:
        await _write_change(
            conn, event_id, case_id, new_rev, action, actor_id,
            reason=reason if reason is not None else note,
            visibility="subject", subject_key=subject_key,
            run_id=run["run_id"] if run else case["run_id"],
            payload={"status": new_status, "assignee": target_assignee}, entity="help_case_owner",
        )
    await AuditLogger("field_issues").log(
        conn, f"TRANSITION_{action.upper()}", str(actor_id), "web",
        user_id=actor_id, entity_type="help_case", entity_id=str(case_id),
        old_values={"status": status, "revision": int(case["revision"]),
                    "assignee": case["assignee_id"]},
        new_values={"status": new_status, "revision": new_rev,
                    "assignee": target_assignee, "request_id": str(request_id)},
    )
    updated = await _case_row(conn, event_id, case_id)
    result = _payload(updated, actor_id)
    await conn.execute("""
        INSERT INTO field_requests (event_id, actor_id, operation, request_id, body_hash, result_ref)
        VALUES ($1,$2,'issue_transition',$3,$4,$5::jsonb)
    """, event_id, actor_id, request_id, body_hash,
        json.dumps(result, ensure_ascii=False))
    return result, True, subject_key



def _sanitize_note(note):
    if note is None:
        return None
    note = note.strip()
    if not note:
        raise ValidationError("note ห้ามว่าง")
    if len(note) > MAX_NOTE_CHARS:
        raise ValidationError(f"note ยาวเกิน {MAX_NOTE_CHARS} ตัวอักษร")
    return note


def _sanitize_reason(reason):
    if reason is None:
        return None
    reason = reason.strip()
    if not reason:
        raise ValidationError("reason ห้ามว่าง")
    if len(reason) > MAX_NOTE_CHARS:
        raise ValidationError(f"reason ยาวเกิน {MAX_NOTE_CHARS} ตัวอักษร")
    return reason


async def _lock_event(conn, actor_id: int, event_id: int, *, require_perm: bool) -> None:
    if require_perm:
        await require_event_permission(conn, actor_id, event_id, "VIEW_EVENTS")
    state_row = await conn.fetchrow("""
        SELECT field_state FROM events
        WHERE id=$1 AND deleted_at IS NULL AND project_mode='card_stunt' FOR UPDATE
    """, event_id)
    if state_row is None:
        raise NotFoundError("ไม่พบ event")
    if state_row["field_state"] == "legacy":
        raise NotFoundError("งานนี้ยังไม่เปิดโหมดสนาม")


async def transition(
    pool, actor_id: int, event_id: int, case_id: UUID, *, action: str,
    expected_revision: int, request_id: UUID, assignee_id: int | None = None,
    reason: str | None = None, note: str | None = None,
) -> dict:
    if action not in ("claim", "transfer", "resolve", "cancel", "note"):
        raise ValidationError("action ไม่ถูกต้อง")
    note = _sanitize_note(note)
    reason = _sanitize_reason(reason)
    dirty = False
    subject_key = None
    async with pool.acquire() as conn:
        async with conn.transaction():
            await _lock_event(conn, actor_id, event_id, require_perm=True)
            result, dirty, subject_key = await _transition_core(
                conn, actor_id, event_id, case_id, action=action,
                expected_revision=expected_revision, request_id=request_id,
                assignee_id=assignee_id, reason=reason, note=note,
            )
    if dirty:
        await _publish(event_id, case_id=case_id, revision=result["revision"],
                       subject_key=subject_key)
    return result


async def transition_owner(
    pool, user_id: int, slug: str, case_id: UUID, *, action: str,
    expected_revision: int, request_id: UUID, reason: str | None = None,
    note: str | None = None,
) -> dict:
    if action not in ("cancel", "note"):
        raise ValidationError("action ไม่ถูกต้องสำหรับเจ้าของเรื่อง")
    note = _sanitize_note(note)
    reason = _sanitize_reason(reason)
    async with pool.acquire() as conn, conn.transaction(isolation="repeatable_read", readonly=True):
        ev = await viewer_service._get_public_event(conn, slug)
        await viewer_service.assert_viewer_window(conn, ev, user_id, audit=False)
        event_id = ev["id"]
    dirty = False
    subject_key = None
    async with pool.acquire() as conn:
        async with conn.transaction():
            await _lock_event(conn, user_id, event_id, require_perm=False)
            result, dirty, subject_key = await _transition_core(
                conn, user_id, event_id, case_id, action=action,
                expected_revision=expected_revision, request_id=request_id,
                assignee_id=None, reason=reason, note=note,
            )
    if dirty:
        await _publish(event_id, case_id=case_id, revision=result["revision"],
                       subject_key=subject_key)
    return result


# ── read path (B3-3) ────────────────────────────────────────────────────────

import base64 as _base64


def _owner_case(row) -> dict:
    return {
        "case": str(row["case_id"]),
        "status": row["status"],
        "revision": int(row["revision"]),
        "category": row["category"],
        "assignee": row["assignee_id"],
        "opened_at": row["opened_at"].isoformat() if row["opened_at"] else None,
        "ended_at": row["ended_at"].isoformat() if row["ended_at"] else None,
    }


def _detail_payload(row, actor_id: int, *, redact: bool = False) -> dict:
    seat = _jsonb(row["seat_snapshot"]) if row["seat_snapshot"] else None
    if redact and seat is not None:
        # Conductor เห็นแค่เลขตำแหน่ง + เวลารอ (ไม่มีชื่อ/รหัส/เหตุผล/บันทึก — 05 §4)
        seat = {k: seat.get(k) for k in ("stand_id", "row", "col")}
    return {
        "case": str(row["case_id"]),
        "status": row["status"],
        "revision": int(row["revision"]),
        "category": None if redact else row["category"],
        "owner": None if redact else row["owner_id"],
        "assignee": None if redact else row["assignee_id"],
        "recorded_by": None if redact else row["recorded_by"],
        "assignee_name": None if redact else row["assignee_name"],
        "seat": seat,
        "opened_at": row["opened_at"].isoformat() if row["opened_at"] else None,
        "ended_at": row["ended_at"].isoformat() if row["ended_at"] else None,
        "viewed_stunt": None if redact else row["viewed_stunt"],
        "mine": (row["assignee_id"] == actor_id),
        "as_of": _now_iso(),
    }


async def own_cases(conn, event_id: int, owner_id: int, *, limit: int = 10) -> list[dict]:
    rows = await conn.fetch("""
        SELECT case_id, category, status, assignee_id, revision, opened_at, ended_at
        FROM help_cases
        WHERE event_id=$1 AND owner_id=$2 AND deleted_at IS NULL
        ORDER BY (ended_at IS NULL) DESC, opened_at DESC, case_id DESC
        LIMIT $3
    """, event_id, owner_id, limit)
    return [_owner_case(r) for r in rows]


async def list_own_issues(pool, user_id: int, slug: str) -> dict:
    async with pool.acquire() as conn, conn.transaction(isolation="repeatable_read", readonly=True):
        ev = await viewer_service._get_public_event(conn, slug)
        await viewer_service.assert_viewer_window(conn, ev, user_id, audit=False)
        cases = await own_cases(conn, ev["id"], user_id)
    return {"cases": cases, "as_of": _now_iso()}


async def _conductor_only(conn, actor_id: int, event_id: int) -> bool:
    """Conductor ที่ถือแต่ grant `conductor` (ไม่มี field.read/help.manage/roster.read)
    ดูยอดรวมเท่านั้น → รายละเอียดเรื่องถูก redact (ไม่มีชื่อ/เหตุผล/บันทึก — 05 §4)."""
    if not await has_field_grant(conn, actor_id, event_id, "conductor"):
        return False
    for scope in ("field.read", "help.manage", "roster.read"):
        if await has_field_grant(conn, actor_id, event_id, scope):
            return False
        event_wide, cells = await authorized_scope_cells(conn, actor_id, event_id, scope)
        if event_wide or cells:
            return False
    return True


async def _issues_scope(conn, actor_id: int, event_id: int) -> dict:
    """Read scope for the issue list: conductor, field.read or help.manage (event/zone)."""
    await require_event_permission(conn, actor_id, event_id, "VIEW_EVENTS")
    if await has_field_grant(conn, actor_id, event_id, "conductor"):
        return {"event_wide": True, "cells": None}
    all_cells: set = set()
    for scope in ("field.read", "help.manage"):
        if await has_field_grant(conn, actor_id, event_id, scope):
            return {"event_wide": True, "cells": None}
        event_wide, cells = await authorized_scope_cells(conn, actor_id, event_id, scope)
        if event_wide:
            return {"event_wide": True, "cells": None}
        if cells:
            all_cells.update(cells)
    if not all_cells:
        raise ForbiddenError("ไม่มีสิทธิ์อ่านเรื่องสนามสำหรับงานหรือตำแหน่งนี้")
    return {"event_wide": False, "cells": json.dumps([[s, r, c] for (s, r, c) in sorted(all_cells)])}


def _encode_cursor(opened_at, case_id) -> str:
    raw = f"{opened_at.isoformat()}:{case_id}"
    return _base64.urlsafe_b64encode(raw.encode()).decode()


def _decode_cursor(cursor: str):
    try:
        raw = _base64.urlsafe_b64decode(cursor.encode()).decode()
        iso, cid = raw.rsplit(":", 1)
        return datetime.fromisoformat(iso), UUID(cid)
    except Exception:
        raise ValidationError("cursor ไม่ถูกต้อง")


async def list_issues(pool, actor_id: int, event_id: int, *, mine: bool = False,
                      cursor: str | None = None, limit: int = 50) -> dict:
    limit = max(1, min(100, int(limit)))
    async with pool.acquire() as conn, conn.transaction(isolation="repeatable_read", readonly=True):
        scope = await _issues_scope(conn, actor_id, event_id)
        redact = await _conductor_only(conn, actor_id, event_id)
        can_manage = await has_field_grant(conn, actor_id, event_id, "help.manage")
        if not can_manage:
            event_wide, cells = await authorized_scope_cells(conn, actor_id, event_id, "help.manage")
            can_manage = event_wide or bool(cells)
        conditions = ["c.event_id = $1", "c.deleted_at IS NULL"]
        params: list = [event_id]
        if mine:
            params.append(actor_id)
            conditions.append(f"(c.assignee_id = ${len(params)} OR c.owner_id = ${len(params)})")
        if not scope["event_wide"]:
            params.append(scope["cells"])
            conditions.append(f"""
                (c.seat_stand_id IS NULL OR (c.seat_stand_id, c.seat_row, c.seat_col) IN (
                    SELECT (x->>0)::int, (x->>1)::int, (x->>2)::int
                    FROM jsonb_array_elements(${len(params)}::jsonb) x
                ))
            """)
        if cursor:
            opened, cid = _decode_cursor(cursor)
            params.append(opened)
            params.append(cid)
            conditions.append(f"(c.opened_at, c.case_id) < (${len(params) - 1}, ${len(params)})")
        where = " AND ".join(conditions)
        params.append(limit + 1)
        rows = await conn.fetch(f"""
            SELECT c.case_id, c.category, c.status, c.owner_id, c.assignee_id, c.recorded_by,
                   c.seat_snapshot, c.opened_at, c.ended_at, c.viewed_stunt, c.revision,
                   u.display_name AS assignee_name
            FROM help_cases c
            LEFT JOIN users u ON u.id = c.assignee_id
            WHERE {where}
            ORDER BY c.opened_at DESC, c.case_id DESC
            LIMIT ${len(params)}
        """, *params)
        has_more = len(rows) > limit
        rows = rows[:limit]
        next_cursor = None
        if has_more and rows:
            last = rows[-1]
            next_cursor = _encode_cursor(last["opened_at"], last["case_id"])
        items = [_detail_payload(r, actor_id, redact=redact) for r in rows]
    return {"items": items, "next_cursor": next_cursor, "can_manage": can_manage, "as_of": _now_iso()}
