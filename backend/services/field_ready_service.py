"""Ready, paper records, exceptions and D/R/U summaries for pilot field runs (B2-4)."""
from __future__ import annotations

import base64
import hashlib
import json
from datetime import datetime, timezone
from uuid import UUID

import asyncpg

from core.config import settings
from core.exceptions import ConflictError, ForbiddenError, NotFoundError, ValidationError
from core.field_stream import own_changed_payload
from core.logger import AuditLogger
from core.rbac import (
    authorized_scope_cells, has_field_grant, require_event_permission, require_field_grant,
)
from services import field_assignments_service, field_issues_service, viewer_service
from services.checkin import access as checkin_access

MAX_NOTE_CHARS = 200


class ReadyConflict(ConflictError):
    def __init__(self, current: dict, message: str = "สถานะรายการหรือสิทธิ์เปลี่ยนไป กรุณาตรวจใหม่"):
        super().__init__(message)
        self.current = current


def _jsonb(v):
    return json.loads(v) if isinstance(v, str) else (v or [])


def _hash(payload: dict) -> str:
    canonical = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


async def _open_run_and_dispatch(conn, event_id: int, *, lock: bool = False,
                                 share: bool = False):
    if share:
        # Hot read/confirm path: one round-trip for the open run + current
        # dispatch with shared locks (advance/close still take FOR UPDATE).
        row = await conn.fetchrow("""
            SELECT r.run_id, r.conductor_id, r.revision, r.release_id,
                   r.queue_revision, r.published_version, r.collect,
                   r.help_enabled, r.ended_at,
                   d.dispatch_id, d.run_id AS d_run_id, d.ordinal, d.stunt_id,
                   d.release_id AS d_release_id, d.queue_rev, d.seq_at_send,
                   d.run_revision, r.revision AS run_lifecycle_revision
            FROM field_runs r
            LEFT JOIN LATERAL (
                SELECT d.dispatch_id, d.run_id, d.ordinal, d.stunt_id,
                       d.release_id, d.queue_rev, d.seq_at_send, d.run_revision
                FROM dispatches d
                WHERE d.event_id = r.event_id AND d.run_id = r.run_id
                  AND d.closed_at IS NULL AND d.deleted_at IS NULL
                FOR SHARE
            ) d ON true
            WHERE r.event_id=$1 AND r.ended_at IS NULL AND r.deleted_at IS NULL
            FOR SHARE OF r
        """, event_id)
        if row is None:
            return None, None
        run = {
            "run_id": row["run_id"], "conductor_id": row["conductor_id"],
            "revision": row["revision"], "release_id": row["release_id"],
            "queue_revision": row["queue_revision"],
            "published_version": row["published_version"],
            "collect": row["collect"], "help_enabled": row["help_enabled"],
            "ended_at": row["ended_at"],
        }
        dispatch = None if row["dispatch_id"] is None else {
            "dispatch_id": row["dispatch_id"], "run_id": row["d_run_id"],
            "ordinal": row["ordinal"], "stunt_id": row["stunt_id"],
            "release_id": row["d_release_id"], "queue_rev": row["queue_rev"],
            "seq_at_send": row["seq_at_send"], "run_revision": row["run_revision"],
            "run_lifecycle_revision": row["run_lifecycle_revision"],
        }
        return run, dispatch
    clause = " FOR UPDATE" if lock else ""
    run = await conn.fetchrow(f"""
        SELECT run_id, conductor_id, revision, release_id, queue_revision, published_version,
               collect, help_enabled, ended_at
        FROM field_runs WHERE event_id=$1 AND ended_at IS NULL AND deleted_at IS NULL{clause}
    """, event_id)
    if run is None:
        return None, None
    dispatch = await field_assignments_service.active_dispatch(
        conn, event_id, lock=lock, share=False,
    )
    return run, dispatch


def _effective(ev, run) -> str:
    from services.field_runs_service import effective_field_state
    return effective_field_state(
        field_state=ev["field_state"],
        field_revision=int(ev["field_revision"]),
        field_release_id=ev["field_release_id"],
        field_queue_revision=int(ev["field_queue_revision"]),
        published_version=int(ev["published_version"]),
        run=run,
    )


async def _member_row(conn, dispatch_id, subject_key: str | None, roster_id: int | None,
                      assignment_id=None, *, lock: bool = False):
    clause = " FOR UPDATE OF dm" if lock else ""
    conditions = ["dm.dispatch_id = $1", "dm.ended_at IS NULL", "dm.deleted_at IS NULL"]
    params = [dispatch_id]
    if assignment_id is not None:
        params.append(assignment_id)
        conditions.append(f"dm.assignment_id = ${len(params)}")
    if subject_key is not None:
        params.append(subject_key)
        conditions.append(f"dm.subject_key = ${len(params)}")
    if roster_id is not None:
        params.append(roster_id)
        conditions.append(f"a.roster_id = ${len(params)}")
    return await conn.fetchrow(f"""
        SELECT dm.event_id, dm.dispatch_id, dm.assignment_id, dm.subject_key,
               dm.seat_stand_id, dm.seat_row, dm.seat_col, dm.seat_snapshot,
               dm.required, dm.channel, dm.exception_reason, dm.ready, dm.ready_source,
               dm.ready_by, dm.ready_at, dm.revision, dm.ended_at
        FROM dispatch_members dm
        JOIN assignments a ON a.assignment_id = dm.assignment_id
            AND a.event_id = dm.event_id AND a.valid_to IS NULL AND a.deleted_at IS NULL
        WHERE {' AND '.join(conditions)}{clause}
    """, *params)


_UNSET = object()


async def _own_state(conn, ev, roster, identity_subject: str, owner_id: int, *,
                     as_substitute: bool = False, run=_UNSET, dispatch=_UNSET,
                     member=_UNSET) -> dict:
    event_id = ev["id"]
    state = {
        "enabled": True,
        "field_state": ev["field_state"],
        "closed": True,
        "run": None,
        "dispatch": None,
        "ordinal": None,
        "run_revision": None,
        "release": None,
        "assignment": None,
        "seat": None,
        "ready": False,
        "revision": 0,
        "collect": False,
        "help_enabled": False,
        "cases": [],
        "as_of": _now_iso(),
    }
    if ev["field_state"] == "legacy":
        state["enabled"] = False
        return state
    state["cases"] = await field_issues_service.own_cases(conn, event_id, owner_id)
    if run is _UNSET or dispatch is _UNSET:
        run, dispatch = await _open_run_and_dispatch(conn, event_id)
    effective = _effective(ev, run)
    state["field_state"] = effective
    if effective != "open":
        state["closed"] = True
        return state
    state["closed"] = False
    state["collect"] = bool(run["collect"])
    state["help_enabled"] = bool(run["help_enabled"]) and bool(settings.FIELD_HELP_MASTER_ENABLED)
    state["run"] = str(run["run_id"])
    state["release"] = str(run["release_id"])
    if dispatch is not None and run is not None:
        state["dispatch"] = str(dispatch["dispatch_id"])
        state["ordinal"] = int(dispatch["ordinal"])
        state["run_revision"] = int(dispatch["run_revision"])
        state["release"] = str(dispatch["release_id"])
        if member is _UNSET:
            member = await _member_row(
                conn, dispatch["dispatch_id"], identity_subject, int(roster["id"]),
            )
        if member is not None:
            state["assignment"] = str(member["assignment_id"])
            state["seat"] = {
                "stand_id": member["seat_stand_id"], "row": member["seat_row"],
                "col": member["seat_col"],
            }
            # A substitute never inherits the permanent owner's readiness:
            # only readiness confirmed by the substitute themselves counts.
            effective_ready = bool(member["ready"]) and (
                not as_substitute or member["ready_by"] == owner_id
            )
            state["ready"] = effective_ready
            state["revision"] = int(member["revision"])
    return state


async def _public_subject(conn, roster) -> str:
    return field_assignments_service.subject_key(
        roster["pirivoice_user_id"], roster["student_code"], roster["id"],
    )


async def _viewer_member_context(conn, user_id: int, slug: str, *, share_event: bool = False):
    # One round-trip for user identity + public event (+ optional shared row
    # lock) + matched roster + active substitution check. Fallback queries for
    # the substitute path run only when no permanent roster row matches.
    lock = " FOR SHARE OF e" if share_event else ""
    row = await conn.fetchrow(f"""
        WITH u AS (
            SELECT id, pirivoice_user_id,
                   NULLIF(btrim(student_code), '') AS student_code
            FROM users WHERE id = $2 AND deleted_at IS NULL
        )
        SELECT e.*,
               u.id AS _u_id,
               u.pirivoice_user_id AS _u_pvid,
               u.student_code AS _u_sc,
               r.id AS _roster_id,
               r.stand_id AS _r_stand_id,
               r.row_index AS _r_row_index,
               r.col_index AS _r_col_index,
               r.student_code AS _r_student_code,
               r.pirivoice_user_id AS _r_pirivoice_user_id,
               r.student_name AS _r_student_name,
               CASE WHEN r.id IS NOT NULL THEN (
                   SELECT c.id
                   FROM seat_coverages c
                   JOIN checkin_rounds cr ON cr.id = c.round_id AND cr.state = 'open'
                   JOIN checkin_seats s ON s.id = c.seat_id AND s.round_id = c.round_id
                   WHERE cr.event_id = e.id
                     AND c.status IN ('waiting', 'confirmed')
                     AND s.stand_id = r.stand_id
                     AND s.row_index = r.row_index
                     AND s.col_index = r.col_index
                     AND s.owner_key = CASE WHEN r.pirivoice_user_id IS NOT NULL
                         THEN 'person:' || r.pirivoice_user_id
                         ELSE 'roster:' || r.id END
                   ORDER BY c.assigned_at DESC, c.id
                   LIMIT 1
               ) END AS _owner_coverage
        FROM events e
        LEFT JOIN u ON true
        LEFT JOIN seat_rosters r
            ON r.event_id = e.id AND r.deleted_at IS NULL
           AND ((u.pirivoice_user_id IS NOT NULL AND r.pirivoice_user_id = u.pirivoice_user_id)
             OR (u.student_code IS NOT NULL AND r.student_code = u.student_code))
        WHERE e.slug = $1 AND e.deleted_at IS NULL AND e.project_mode = 'card_stunt'
        ORDER BY r.id NULLS LAST
        LIMIT 1{lock}
    """, slug, int(user_id))
    if row is None:
        raise NotFoundError("ไม่พบ event")
    if row["_u_id"] is None:
        raise ForbiddenError("NOT_IN_ROSTER")
    if not row["public_access_enabled"] or row["published_version"] <= 0:
        raise NotFoundError("event ยังไม่เผยแพร่")
    # Never write audit rows inside read-only or rollback-bound transactions here.
    await viewer_service.assert_viewer_window(conn, row, user_id, audit=False)
    if row["_roster_id"] is not None:
        # While a temporary substitute covers this seat, the permanent owner's
        # position controls (ready/withdraw) are paused, just like the seat viewer.
        if row["_owner_coverage"] is not None:
            raise ForbiddenError("SEAT_SUBSTITUTED")
        roster = {
            "id": row["_roster_id"],
            "stand_id": row["_r_stand_id"],
            "row_index": row["_r_row_index"],
            "col_index": row["_r_col_index"],
            "student_code": row["_r_student_code"],
            "pirivoice_user_id": row["_r_pirivoice_user_id"],
            "student_name": row["_r_student_name"],
        }
        subject = field_assignments_service.subject_key(
            roster["pirivoice_user_id"], roster["student_code"], roster["id"],
        )
        return row, roster, subject, False
    # A substitute with an active coverage operates the covered position's
    # dispatch member under their own user id (ready_by = substitute), without
    # inheriting the owner's readiness or help cases.
    cov = await checkin_access.substitute_active_coverage(
        conn, int(row["id"]), int(user_id), row["_u_pvid"],
    )
    if cov is None:
        raise ForbiddenError("NOT_IN_ROSTER")
    owner_roster = await checkin_access.owner_roster_for_coverage(conn, int(row["id"]), cov)
    if owner_roster is None:
        raise ForbiddenError("NOT_IN_ROSTER")
    subject = await _public_subject(conn, owner_roster)
    return row, owner_roster, subject, True


async def get_self(pool: asyncpg.Pool, user_id: int, slug: str) -> dict:
    async with pool.acquire() as conn, conn.transaction(isolation="repeatable_read", readonly=True):
        ev, roster, subject, as_substitute = await _viewer_member_context(conn, user_id, slug)
        if ev["field_state"] == "legacy":
            raise NotFoundError("งานนี้ยังไม่เปิดโหมดสนาม")
        return await _own_state(
            conn, ev, roster, subject, user_id, as_substitute=as_substitute,
        )


async def put_self(
    pool: asyncpg.Pool, user_id: int, slug: str, *,
    dispatch_id: UUID, assignment_id: UUID, release_id: UUID, ready: bool,
    expected_revision: int, request_id: UUID,
) -> dict:
    dirty = False
    own = None
    event_id = None
    async with pool.acquire() as conn:
        async with conn.transaction():
            # Shared lock on the event row inside _viewer_member_context: 297
            # ready writes can commit in parallel; advance / close / configure /
            # roster mutations still take FOR UPDATE on the same event/run/
            # dispatch rows and serialize against them.
            ev, roster, subject, as_substitute = await _viewer_member_context(
                conn, user_id, slug, share_event=True,
            )
            event_id = ev["id"]
            if ev["field_state"] == "legacy":
                raise NotFoundError("งานนี้ยังไม่เปิดโหมดสนาม")
            # Serialize only this actor's requests (idempotent replay of the same
            # request_id) instead of the whole event.
            await conn.execute(
                "SELECT pg_advisory_xact_lock(hashtext($1))",
                f"field_ready:{event_id}:{user_id}",
            )
            run, dispatch = await _open_run_and_dispatch(conn, event_id, share=True)
            effective = _effective(ev, run)
            body_hash = _hash({
                "dispatch": str(dispatch_id), "assignment": str(assignment_id),
                "release": str(release_id), "ready": bool(ready),
                "expected_revision": int(expected_revision),
            })
            prior = await conn.fetchrow("""
                SELECT body_hash, result_ref FROM field_requests
                WHERE event_id=$1 AND actor_id=$2 AND operation='ready_self' AND request_id=$3
            """, event_id, user_id, request_id)
            if prior is not None:
                if prior["body_hash"] != body_hash:
                    raise ConflictError("request_id นี้ถูกใช้กับคำขออื่นแล้ว")
                stored = prior["result_ref"]
                return json.loads(stored) if isinstance(stored, str) else stored
            member = _UNSET

            async def conflict(message: str | None = None, **overrides) -> None:
                state = await _own_state(
                    conn, ev, roster, subject, user_id, as_substitute=as_substitute,
                    run=run, dispatch=dispatch, member=member,
                )
                state.update(overrides)
                if message:
                    raise ReadyConflict(state, message)
                raise ReadyConflict(state)

            if effective != "open" or run is None or dispatch is None:
                await conflict("ยังไม่เปิดรับยืนยันสำหรับคิวนี้")
            if not bool(run["collect"]):
                await conflict("ปิดรับการยืนยันสำหรับรอบนี้แล้ว")
            if dispatch_id != dispatch["dispatch_id"] or release_id != run["release_id"] \
                    or release_id != ev["field_release_id"]:
                await conflict()

            # Single round-trip: lock this member row, CAS-update when needed,
            # and record field_changes + idempotency result only on a real
            # transition. Validation failures return the current row so the
            # caller can raise the exact 409 payload.
            row = await conn.fetchrow("""
                WITH old AS (
                    SELECT dm.event_id, dm.dispatch_id, dm.assignment_id, dm.subject_key,
                           dm.seat_stand_id, dm.seat_row, dm.seat_col, dm.seat_snapshot,
                           dm.required, dm.channel, dm.exception_reason, dm.ready,
                           dm.ready_source, dm.ready_by, dm.ready_at, dm.revision,
                           dm.ended_at
                    FROM dispatch_members dm
                    JOIN assignments a ON a.assignment_id = dm.assignment_id
                        AND a.event_id = dm.event_id
                        AND a.valid_to IS NULL AND a.deleted_at IS NULL
                    WHERE dm.dispatch_id = $1 AND dm.assignment_id = $2
                      AND dm.ended_at IS NULL AND dm.deleted_at IS NULL
                      AND dm.subject_key = $3 AND a.roster_id = $4
                    FOR UPDATE OF dm
                ),
                eff AS (
                    SELECT old.*,
                           (old.ready AND (NOT $5::bool OR old.ready_by = $6)) AS effective_ready
                    FROM old
                ),
                upd AS (
                    UPDATE dispatch_members dm
                    SET ready = $7, ready_source = 'self', ready_by = $6,
                        ready_at = now(), channel = 'self',
                        revision = dm.revision + 1, updated_at = now()
                    FROM eff
                    WHERE dm.dispatch_id = eff.dispatch_id
                      AND dm.assignment_id = eff.assignment_id
                      AND eff.required AND eff.revision = $8
                      AND eff.effective_ready <> $7
                    RETURNING dm.revision AS new_revision
                ),
                ch AS (
                    INSERT INTO field_changes (
                        event_id, entity, entity_id, revision, action, actor_id,
                        visibility, subject_key, run_id, dispatch_id, payload
                    )
                    SELECT $9, 'dispatch_member',
                           $1::text || ':' || eff.assignment_id::text,
                           upd.new_revision,
                           CASE WHEN $7 THEN 'ready' ELSE 'unready' END,
                           $6, 'staff', $3, $10, $1,
                           jsonb_build_object('ready', $7::bool, 'source', 'self')
                    FROM eff, upd
                ),
                req AS (
                    INSERT INTO field_requests (
                        event_id, actor_id, operation, request_id, body_hash, result_ref
                    )
                    SELECT $9, $6, 'ready_self', $11, $12,
                           jsonb_build_object(
                               'ready', $7::bool, 'revision', upd.new_revision,
                               'dispatch', $1::text
                           )
                    FROM upd
                )
                SELECT eff.dispatch_id, eff.assignment_id, eff.subject_key,
                       eff.seat_stand_id, eff.seat_row, eff.seat_col, eff.seat_snapshot,
                       eff.required, eff.channel, eff.exception_reason, eff.ready,
                       eff.ready_source, eff.ready_by, eff.ready_at, eff.revision,
                       eff.ended_at, eff.effective_ready, upd.new_revision
                FROM eff LEFT JOIN upd ON true
            """, dispatch["dispatch_id"], assignment_id, subject, int(roster["id"]),
                bool(as_substitute), user_id, bool(ready), int(expected_revision),
                event_id, run["run_id"], request_id, body_hash)
            if row is not None:
                member = {
                    "dispatch_id": row["dispatch_id"],
                    "assignment_id": row["assignment_id"],
                    "subject_key": row["subject_key"],
                    "seat_stand_id": row["seat_stand_id"],
                    "seat_row": row["seat_row"],
                    "seat_col": row["seat_col"],
                    "seat_snapshot": row["seat_snapshot"],
                    "required": row["required"],
                    "channel": row["channel"],
                    "exception_reason": row["exception_reason"],
                    "ready": row["ready"],
                    "ready_source": row["ready_source"],
                    "ready_by": row["ready_by"],
                    "ready_at": row["ready_at"],
                    "revision": row["revision"],
                    "ended_at": row["ended_at"],
                }
            if row is None:
                member = None
                await conflict("ตำแหน่งนี้ไม่ได้อยู่ในคิวที่กำลังส่ง")
            if not row["required"]:
                await conflict("ตำแหน่งนี้ได้รับการยกเว้นแล้ว")
            if int(expected_revision) != int(row["revision"]):
                await conflict(
                    "มีคำตอบใหม่กว่าที่ส่งมา กรุณาตรวจสถานะล่าสุด",
                    ready=bool(row["ready"]), revision=int(row["revision"]),
                )
            current_ready = bool(row["effective_ready"])
            if current_ready == bool(ready):
                result = {
                    "ready": current_ready,
                    "revision": int(row["revision"]),
                    "dispatch": str(dispatch["dispatch_id"]),
                }
                await conn.execute("""
                    INSERT INTO field_requests (event_id, actor_id, operation, request_id, body_hash, result_ref)
                    VALUES ($1,$2,'ready_self',$3,$4,$5::jsonb)
                """, event_id, user_id, request_id, body_hash,
                    json.dumps(result, ensure_ascii=False))
                return result
            new_rev = int(row["new_revision"])
            await AuditLogger("field_ready").log(
                conn, "SET_READY_SELF", str(user_id), "web",
                user_id=user_id, entity_type="dispatch_member",
                entity_id=str(assignment_id),
                old_values={"ready": bool(row["ready"]), "revision": int(row["revision"]),
                            "dispatch": str(dispatch["dispatch_id"])},
                new_values={"ready": bool(ready), "revision": new_rev, "source": "self",
                            "request_id": str(request_id)},
            )
            result = {"ready": bool(ready), "revision": new_rev,
                      "dispatch": str(dispatch["dispatch_id"])}
            dirty = True
            own = own_changed_payload(
                subject_key=subject, dispatch_id=str(dispatch["dispatch_id"]),
                assignment_id=str(assignment_id), ready=bool(ready), revision=new_rev,
                release_id=str(dispatch["release_id"]), dispatch_ordinal=int(dispatch["ordinal"]),
            )
    if dirty:
        from core import field_stream
        await field_stream.publish_field_state(event_id, own=[own] if own else None)
    return result


async def _scope_authorization(conn, actor_id: int, event_id: int, scope: str):
    """Return (event_wide, cells_json_or_None). Raises Forbidden when no scope."""
    if await has_field_grant(conn, actor_id, event_id, scope):
        return True, None
    event_wide, cells = await authorized_scope_cells(conn, actor_id, event_id, scope)
    if event_wide:
        return True, None
    if not cells:
        raise ForbiddenError("ไม่มีสิทธิ์สนามสำหรับงานหรือตำแหน่งนี้")
    return False, json.dumps([[s, r, c] for (s, r, c) in sorted(cells)])


async def authorize_read(conn, actor_id: int, event_id: int) -> dict:
    """Conductor grant or field.read (event or zone). Returns scope filter info."""
    await require_event_permission(conn, actor_id, event_id, "VIEW_EVENTS")
    if await has_field_grant(conn, actor_id, event_id, "conductor"):
        return {"event_wide": True, "cells": None, "can_reason": True}
    if await has_field_grant(conn, actor_id, event_id, "field.read"):
        can_reason = True
        return {"event_wide": True, "cells": None, "can_reason": can_reason}
    event_wide, cells = await authorized_scope_cells(conn, actor_id, event_id, "field.read")
    if event_wide:
        return {"event_wide": True, "cells": None, "can_reason": True}
    if not cells:
        raise ForbiddenError("ไม่มีสิทธิ์สนามสำหรับงานหรือตำแหน่งนี้")
    return {
        "event_wide": False,
        "cells": json.dumps([[s, r, c] for (s, r, c) in sorted(cells)]),
        "can_reason": True,
    }


async def _summary(conn, event_id: int, run, dispatch, scope: dict, state: str) -> dict:
    if state not in ("open", "closed"):
        dispatch = None
    collecting = state == "open" and run is not None and bool(run["collect"])
    base = {
        "event_id": event_id,
        "state": state,
        "run": str(run["run_id"]) if run else None,
        "dispatch": str(dispatch["dispatch_id"]) if dispatch else None,
        "ordinal": int(dispatch["ordinal"]) if dispatch else None,
        "run_revision": int(dispatch["run_revision"]) if dispatch else (
            int(run["revision"]) if run else None
        ),
        "release": str(dispatch["release_id"]) if dispatch else (
            str(run["release_id"]) if run else None
        ),
        "collect": collecting,
        "required": None,
        "ready": None,
        "unready": None,
        "cases": None,
        "as_of": _now_iso(),
    }
    if dispatch is None or (state == "open" and not collecting):
        rev = await conn.fetchval(
            "SELECT COALESCE(MAX(change_id),0) FROM field_changes WHERE event_id=$1", event_id,
        )
        base["revision"] = int(rev)
        return base
    row = await conn.fetchrow("""
        SELECT COUNT(*) FILTER (WHERE required) AS required,
               COUNT(*) FILTER (WHERE required AND ready) AS ready
        FROM dispatch_members
        WHERE event_id=$1 AND dispatch_id=$2 AND ended_at IS NULL AND deleted_at IS NULL
          AND ($3::jsonb IS NULL OR (seat_stand_id, seat_row, seat_col) IN (
              SELECT (x->>0)::int, (x->>1)::int, (x->>2)::int
              FROM jsonb_array_elements($3::jsonb) x
          ))
    """, event_id, dispatch["dispatch_id"], scope["cells"])
    required = int(row["required"] or 0)
    ready = int(row["ready"] or 0)
    base["required"] = required
    base["ready"] = ready
    base["unready"] = required - ready
    rev = await conn.fetchval(
        "SELECT COALESCE(MAX(change_id),0) FROM field_changes WHERE event_id=$1", event_id,
    )
    base["revision"] = int(rev)
    return base


async def get_snapshot(pool: asyncpg.Pool, actor_id: int, event_id: int,
                       run_id: UUID | None = None) -> dict:
    async with pool.acquire() as conn, conn.transaction(isolation="repeatable_read", readonly=True):
        await require_event_permission(conn, actor_id, event_id, "VIEW_EVENTS")
        ev = await conn.fetchrow("""
            SELECT field_state, field_revision, field_release_id, field_queue_revision,
                   published_version
            FROM events WHERE id=$1 AND deleted_at IS NULL AND project_mode='card_stunt'
        """, event_id)
        if ev is None:
            raise NotFoundError("ไม่พบ event")
        if ev["field_state"] == "legacy":
            raise NotFoundError("งานนี้ยังไม่เปิดโหมดสนาม")
        scope = await authorize_read(conn, actor_id, event_id)
        if run_id is not None:
            run = await conn.fetchrow("""
                SELECT run_id, conductor_id, revision, release_id, queue_revision,
                       published_version, collect, help_enabled, ended_at
                FROM field_runs WHERE event_id=$1 AND run_id=$2 AND deleted_at IS NULL
            """, event_id, run_id)
            if run is None:
                raise NotFoundError("ไม่พบรอบสนามนี้")
            dispatch = await conn.fetchrow("""
                SELECT dispatch_id, ordinal, run_revision, release_id FROM dispatches
                WHERE event_id=$1 AND run_id=$2 AND closed_at IS NULL AND deleted_at IS NULL
            """, event_id, run_id)
            if dispatch is None:
                dispatch = await conn.fetchrow("""
                    SELECT dispatch_id, ordinal, run_revision, release_id FROM dispatches
                    WHERE event_id=$1 AND run_id=$2 AND deleted_at IS NULL
                    ORDER BY ordinal DESC LIMIT 1
                """, event_id, run_id)
        else:
            run, dispatch = await _open_run_and_dispatch(conn, event_id)
        current_run, _ = await _open_run_and_dispatch(conn, event_id)
        effective = _effective(ev, current_run)
        if run_id is not None and run["ended_at"] is not None:
            # Historical run snapshots stay readable as closed unless the event is drifted.
            effective = "closed" if effective in ("open", "closed") else "unknown"
        return await _summary(conn, event_id, run, dispatch, scope, effective)


async def get_seat_map(pool: asyncpg.Pool, actor_id: int, event_id: int) -> dict:
    """Per-seat projection สำหรับผัง 3 ชั้น (ความพร้อม / ขอช่วย) — query เดียว ไม่ N+1.

    คืนเฉพาะ member ที่ active ของ dispatch ปัจจุบัน กรองตาม scope ของ actor
    (conductor/field.read ระดับงาน หรือ zone) — ไม่มีชื่อ/รหัส เหมาะกับผังผู้คุม/ทีมเดิน.
    """
    async with pool.acquire() as conn, conn.transaction(isolation="repeatable_read", readonly=True):
        await require_event_permission(conn, actor_id, event_id, "VIEW_EVENTS")
        ev = await conn.fetchrow("""
            SELECT field_state, field_revision, field_release_id, field_queue_revision,
                   published_version
            FROM events WHERE id=$1 AND deleted_at IS NULL AND project_mode='card_stunt'
        """, event_id)
        if ev is None:
            raise NotFoundError("ไม่พบ event")
        if ev["field_state"] == "legacy":
            raise NotFoundError("งานนี้ยังไม่เปิดโหมดสนาม")
        scope = await authorize_read(conn, actor_id, event_id)
        run, dispatch = await _open_run_and_dispatch(conn, event_id)
        effective = _effective(ev, run)
        result = {
            "event_id": event_id,
            "state": effective,
            "dispatch": str(dispatch["dispatch_id"]) if dispatch else None,
            "ordinal": int(dispatch["ordinal"]) if dispatch else None,
            "collect": effective == "open" and run is not None and bool(run["collect"]),
            "seats": [],
            "as_of": _now_iso(),
        }
        if dispatch is None or effective not in ("open", "closed"):
            return result
        cells = scope["cells"]
        members = await conn.fetch("""
            SELECT seat_stand_id, seat_row, seat_col, required, ready, exception_reason
            FROM dispatch_members
            WHERE event_id=$1 AND dispatch_id=$2 AND ended_at IS NULL AND deleted_at IS NULL
              AND ($3::jsonb IS NULL OR (seat_stand_id, seat_row, seat_col) IN (
                  SELECT (x->>0)::int, (x->>1)::int, (x->>2)::int
                  FROM jsonb_array_elements($3::jsonb) x
              ))
            ORDER BY seat_stand_id, seat_row, seat_col
        """, event_id, dispatch["dispatch_id"], cells)
        issue_rows = await conn.fetch("""
            SELECT seat_stand_id, seat_row, seat_col FROM help_cases
            WHERE event_id=$1 AND seat_stand_id IS NOT NULL
              AND ended_at IS NULL AND deleted_at IS NULL
              AND ($2::jsonb IS NULL OR (seat_stand_id, seat_row, seat_col) IN (
                  SELECT (x->>0)::int, (x->>1)::int, (x->>2)::int
                  FROM jsonb_array_elements($2::jsonb) x
              ))
        """, event_id, cells)
        issue_seats = {(r["seat_stand_id"], r["seat_row"], r["seat_col"]) for r in issue_rows}
        for m in members:
            key = (m["seat_stand_id"], m["seat_row"], m["seat_col"])
            result["seats"].append({
                "stand_id": m["seat_stand_id"],
                "row": m["seat_row"],
                "col": m["seat_col"],
                "required": bool(m["required"]),
                "ready": bool(m["ready"]),
                "exception": m["exception_reason"],
                "has_issue": key in issue_seats,
            })
        return result


async def _member_projection(conn, event_id: int, actor_id: int, member, scope: dict) -> dict:
    seat = (member["seat_stand_id"], member["seat_row"], member["seat_col"])
    roster_scope = await has_field_grant(conn, actor_id, event_id, "roster.read")
    if roster_scope or await has_field_grant(conn, actor_id, event_id, "roster.read", seat=seat):
        try:
            await require_event_permission(conn, actor_id, event_id, "VIEW_ROSTERS")
            show_name = True
        except ForbiddenError:
            show_name = False
    else:
        show_name = False
    out = {
        "assignment": str(member["assignment_id"]),
        "seat": _jsonb(member["seat_snapshot"]),
        "required": bool(member["required"]),
        "ready": bool(member["ready"]),
        "revision": int(member["revision"]),
        "channel": member["channel"],
        "ready_source": member["ready_source"],
        "ready_at": member["ready_at"].isoformat() if member["ready_at"] else None,
        "student": None,
    }
    if member["exception_reason"] is not None and await has_field_grant(
        conn, actor_id, event_id, "ready.manage", seat=seat,
    ):
        out["exception_reason"] = member["exception_reason"]
    if show_name:
        roster = await conn.fetchrow("""
            SELECT r.student_name, r.student_code
            FROM assignments a JOIN seat_rosters r
              ON r.id = a.roster_id AND r.event_id = a.event_id
            WHERE a.event_id=$1 AND a.assignment_id=$2
        """, event_id, member["assignment_id"])
        if roster is not None:
            out["student"] = {
                "name": roster["student_name"], "code": roster["student_code"],
            }
    return out


async def get_members(
    pool: asyncpg.Pool, actor_id: int, event_id: int, *,
    dispatch_id: UUID | None = None, state: str | None = None,
    cursor: str | None = None, limit: int = 50,
) -> dict:
    if state is not None and state not in ("all", "ready", "unready", "exception"):
        raise ValidationError("state ต้องเป็น all/ready/unready/exception")
    limit = max(1, min(int(limit), 200))
    async with pool.acquire() as conn, conn.transaction(isolation="repeatable_read", readonly=True):
        await require_event_permission(conn, actor_id, event_id, "VIEW_EVENTS")
        pilot = await conn.fetchval(
            "SELECT field_state FROM events WHERE id=$1 AND deleted_at IS NULL"
            " AND project_mode='card_stunt'", event_id,
        )
        if pilot is None:
            raise NotFoundError("ไม่พบ event")
        if pilot == "legacy":
            raise NotFoundError("งานนี้ยังไม่เปิดโหมดสนาม")
        scope = await authorize_read(conn, actor_id, event_id)
        if dispatch_id is None:
            _, dispatch = await _open_run_and_dispatch(conn, event_id)
            if dispatch is None:
                return {"dispatch": None, "members": [], "next_cursor": None, "as_of": _now_iso()}
            dispatch_id = dispatch["dispatch_id"]
        else:
            dispatch = await conn.fetchrow("""
                SELECT dispatch_id, ordinal, run_revision, release_id FROM dispatches
                WHERE event_id=$1 AND dispatch_id=$2 AND deleted_at IS NULL
            """, event_id, dispatch_id)
            if dispatch is None:
                raise NotFoundError("ไม่พบการส่งนี้")
        clauses = ["event_id=$1", "dispatch_id=$2", "ended_at IS NULL", "deleted_at IS NULL"]
        params: list = [event_id, dispatch_id]
        if state == "ready":
            clauses.append("required AND ready")
        elif state == "unready":
            clauses.append("required AND NOT ready")
        elif state == "exception":
            clauses.append("(NOT required OR exception_reason IS NOT NULL)")
        if not scope["event_wide"]:
            params.append(scope["cells"])
            clauses.append(
                "(seat_stand_id, seat_row, seat_col) IN ("
                f"SELECT (x->>0)::int, (x->>1)::int, (x->>2)::int"
                f" FROM jsonb_array_elements(${len(params)}::jsonb) x)"
            )
        if cursor:
            try:
                c = json.loads(base64.urlsafe_b64decode(cursor.encode()).decode())
                from uuid import UUID as _UUID
                params.extend([int(c["stand"]), int(c["row"]), int(c["col"]),
                               str(_UUID(str(c["assignment"])))])
                n = len(params)
                clauses.append(
                    f"(seat_stand_id, seat_row, seat_col, assignment_id) > "
                    f"(${n-3}::int, ${n-2}::int, ${n-1}::int, ${n}::uuid)"
                )
            except Exception as exc:
                raise ValidationError("cursor ไม่ถูกต้อง") from exc
        params.append(limit + 1)
        rows = await conn.fetch(f"""
            SELECT assignment_id, seat_stand_id, seat_row, seat_col, seat_snapshot,
                   required, channel, exception_reason, ready, ready_source, ready_at, revision
            FROM dispatch_members
            WHERE {' AND '.join(clauses)}
            ORDER BY seat_stand_id, seat_row, seat_col, assignment_id
            LIMIT ${len(params)}
        """, *params)
        has_more = len(rows) > limit
        rows = rows[:limit]
        members = [await _member_projection(conn, event_id, actor_id, r, scope) for r in rows]
        next_cursor = None
        if has_more and rows:
            last = rows[-1]
            raw = json.dumps({
                "stand": last["seat_stand_id"], "row": last["seat_row"],
                "col": last["seat_col"], "assignment": str(last["assignment_id"]),
            }).encode()
            next_cursor = base64.urlsafe_b64encode(raw).decode()
        rev = await conn.fetchval(
            "SELECT COALESCE(MAX(change_id),0) FROM field_changes WHERE event_id=$1", event_id,
        )
        return {
            "dispatch": str(dispatch["dispatch_id"]),
            "ordinal": int(dispatch["ordinal"]),
            "run_revision": int(dispatch["run_revision"]),
            "members": members,
            "next_cursor": next_cursor,
            "revision": int(rev),
            "as_of": _now_iso(),
        }


async def put_member(
    pool: asyncpg.Pool, actor_id: int, event_id: int, assignment_id: UUID, *,
    dispatch_id: UUID, source: str, ready: bool | None, exception_reason: str | None,
    expected_revision: int, request_id: UUID,
) -> dict:
    if source != "paper":
        raise ValidationError("การบันทึกแทนนักเรียนต้องใช้ source=paper")
    if ready is None and exception_reason is None:
        raise ValidationError("ต้องส่ง ready หรือ exception_reason")
    if ready is not None and exception_reason is not None:
        raise ValidationError("ส่งได้อย่างเดียว: ready หรือ exception_reason")
    if exception_reason is not None:
        reason = exception_reason.strip()
        if not reason:
            raise ValidationError("exception_reason ห้ามว่าง")
        if len(reason) > MAX_NOTE_CHARS:
            raise ValidationError(f"exception_reason ยาวเกิน {MAX_NOTE_CHARS} ตัวอักษร")
    else:
        reason = None
    dirty = False
    own = None
    async with pool.acquire() as conn:
        async with conn.transaction():
            await require_event_permission(conn, actor_id, event_id, "VIEW_EVENTS")
            state_row = await conn.fetchrow("""
                SELECT field_state FROM events
                WHERE id=$1 AND deleted_at IS NULL AND project_mode='card_stunt' FOR SHARE
            """, event_id)
            if state_row is None:
                raise NotFoundError("ไม่พบ event")
            if state_row["field_state"] == "legacy":
                raise NotFoundError("งานนี้ยังไม่เปิดโหมดสนาม")
            await require_pilot_grant_any(conn, actor_id, event_id, lock=True)
            await conn.execute(
                "SELECT pg_advisory_xact_lock(hashtext($1))",
                f"field_member:{event_id}:{actor_id}",
            )
            body_hash = _hash({
                "assignment": str(assignment_id), "dispatch": str(dispatch_id),
                "source": source, "ready": None if ready is None else bool(ready),
                "exception_reason": reason, "expected_revision": int(expected_revision),
            })
            prior = await conn.fetchrow("""
                SELECT body_hash, result_ref FROM field_requests
                WHERE event_id=$1 AND actor_id=$2 AND operation='member' AND request_id=$3
            """, event_id, actor_id, request_id)
            if prior is not None:
                if prior["body_hash"] != body_hash:
                    raise ConflictError("request_id นี้ถูกใช้กับคำขออื่นแล้ว")
                stored = prior["result_ref"]
                return json.loads(stored) if isinstance(stored, str) else stored
            run, dispatch = await _open_run_and_dispatch(conn, event_id, share=True)
            ev_full = await conn.fetchrow("""
                SELECT field_state, field_revision, field_release_id, field_queue_revision,
                       published_version FROM events WHERE id=$1
            """, event_id)
            effective = _effective(ev_full, run)
            if effective != "open" or run is None or dispatch is None:
                raise ReadyConflict({"state": effective})
            if not bool(run["collect"]):
                raise ReadyConflict({"state": effective, "collect": False})
            if dispatch_id != dispatch["dispatch_id"]:
                raise ReadyConflict({
                    "state": "open", "run": str(run["run_id"]),
                    "dispatch": str(dispatch["dispatch_id"]),
                    "ordinal": int(dispatch["ordinal"]),
                })
            member = await _member_row(
                conn, dispatch["dispatch_id"], None, None,
                assignment_id=assignment_id, lock=True,
            )
            if member is None:
                raise ReadyConflict({
                    "state": "open", "dispatch": str(dispatch["dispatch_id"]),
                    "assignment": str(assignment_id), "message": "assignment ไม่ได้อยู่ในคิวปัจจุบัน",
                })
            seat = (member["seat_stand_id"], member["seat_row"], member["seat_col"])
            await require_field_grant(conn, actor_id, event_id, "ready.manage", seat=seat, lock=True)
            if int(expected_revision) != int(member["revision"]):
                raise ReadyConflict({
                    "dispatch": str(dispatch["dispatch_id"]),
                    "assignment": str(assignment_id),
                    "ready": bool(member["ready"]),
                    "required": bool(member["required"]),
                    "revision": int(member["revision"]),
                })
            if reason is None and not bool(member["required"]):
                raise ReadyConflict({
                    "dispatch": str(dispatch["dispatch_id"]),
                    "assignment": str(assignment_id),
                    "ready": bool(member["ready"]),
                    "required": False,
                    "revision": int(member["revision"]),
                }, "ตำแหน่งนี้ได้รับการยกเว้นแล้ว")
            no_op = (
                (reason is not None and not bool(member["required"])
                 and member["exception_reason"] == reason)
                or (reason is None and bool(member["ready"]) == bool(ready))
            )
            if no_op:
                result = {
                    "dispatch": str(dispatch["dispatch_id"]),
                    "assignment": str(assignment_id),
                    "ready": bool(member["ready"]),
                    "required": bool(member["required"]),
                    "revision": int(member["revision"]),
                }
                await conn.execute("""
                    INSERT INTO field_requests (event_id, actor_id, operation, request_id, body_hash, result_ref)
                    VALUES ($1,$2,'member',$3,$4,$5::jsonb)
                """, event_id, actor_id, request_id, body_hash,
                    json.dumps(result, ensure_ascii=False))
                return result
            new_rev = int(member["revision"]) + 1
            if reason is not None:
                await conn.execute("""
                    UPDATE dispatch_members
                    SET required=false, ready=false, ready_source=NULL, ready_by=NULL, ready_at=NULL,
                        exception_reason=$3, exception_by=$4, exception_at=now(),
                        channel='paper', revision=$5, updated_at=now()
                    WHERE dispatch_id=$1 AND assignment_id=$2
                """, dispatch["dispatch_id"], assignment_id, reason, actor_id, new_rev)
                action = "exception"
            else:
                await conn.execute("""
                    UPDATE dispatch_members
                    SET ready=$3, ready_source='paper', ready_by=$4, ready_at=now(),
                        channel='paper', revision=$5, updated_at=now()
                    WHERE dispatch_id=$1 AND assignment_id=$2
                """, dispatch["dispatch_id"], assignment_id, bool(ready), actor_id, new_rev)
                action = "ready" if ready else "unready"
            await conn.execute("""
                INSERT INTO field_changes (
                    event_id, entity, entity_id, revision, action, actor_id, reason, visibility,
                    subject_key, run_id, dispatch_id, payload
                ) VALUES ($1,'dispatch_member',$2,$3,$4,$5,$6,'staff',$7,$8,$9,$10::jsonb)
            """, event_id, f"{dispatch['dispatch_id']}:{assignment_id}", new_rev, action,
                actor_id, reason if reason is not None else (member["exception_reason"]),
                member["subject_key"], run["run_id"], dispatch["dispatch_id"],
                json.dumps({"ready": False if reason is not None else bool(ready),
                            "source": "paper", "required": reason is None}))
            await AuditLogger("field_ready").log(
                conn, f"RECORD_MEMBER_{action.upper()}", str(actor_id), "web",
                user_id=actor_id, entity_type="dispatch_member",
                entity_id=str(assignment_id),
                old_values={"ready": bool(member["ready"]), "required": bool(member["required"]),
                            "revision": int(member["revision"]),
                            "dispatch": str(dispatch["dispatch_id"])},
                new_values={"ready": False if reason is not None else bool(ready),
                            "required": reason is None, "revision": new_rev,
                            "source": "paper", "request_id": str(request_id)},
            )
            result = {
                "dispatch": str(dispatch["dispatch_id"]),
                "assignment": str(assignment_id),
                "ready": False if reason is not None else bool(ready),
                "required": reason is None,
                "revision": new_rev,
            }
            await conn.execute("""
                INSERT INTO field_requests (event_id, actor_id, operation, request_id, body_hash, result_ref)
                VALUES ($1,$2,'member',$3,$4,$5::jsonb)
            """, event_id, actor_id, request_id, body_hash,
                json.dumps(result, ensure_ascii=False))
            dirty = True
            own = own_changed_payload(
                subject_key=member["subject_key"], dispatch_id=str(dispatch["dispatch_id"]),
                assignment_id=str(assignment_id),
                ready=False if reason is not None else bool(ready), revision=new_rev,
                release_id=str(dispatch["release_id"]), dispatch_ordinal=int(dispatch["ordinal"]),
            )
    if dirty:
        from core import field_stream
        await field_stream.publish_field_state(event_id, own=[own] if own else None)
    return result


async def require_pilot_grant_any(conn, actor_id: int, event_id: int, *, lock: bool = False) -> None:
    """Caller has already ensured the event is pilot; require any ready.manage grant."""
    if await has_field_grant(conn, actor_id, event_id, "ready.manage", lock=lock):
        return
    event_wide, cells = await authorized_scope_cells(conn, actor_id, event_id, "ready.manage")
    if event_wide or cells:
        return
    raise ForbiddenError("ไม่มีสิทธิ์สนามสำหรับงานหรือตำแหน่งนี้")
