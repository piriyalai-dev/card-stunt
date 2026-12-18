"""Guarded dispatch creation for pilot field runs (B2-3).

`advance_in_tx` must be called inside the caller's transaction while the event
row lock is held.  It writes the current pointer, closes the previous dispatch,
inserts the full member snapshot, the idempotency result and the audit entry in
that same transaction.  Publishing happens only after commit.
"""
from __future__ import annotations

import hashlib
import json
from uuid import UUID, uuid4

import asyncpg

from core.exceptions import ConflictError, NotFoundError, ValidationError
from core.grid import is_blocked
from core.logger import AuditLogger
from core.rbac import require_live_control
from services import dispatch_queue, field_assignments_service


class FieldAdvanceConflict(ConflictError):
    def __init__(self, current: dict, message: str = "สถานะคิวหรือรอบสนามเปลี่ยนไป กรุณาตรวจใหม่"):
        super().__init__(message)
        self.current = current


def _jsonb(v):
    return json.loads(v) if isinstance(v, str) else (v or [])


def _context(event, run, state: str, dispatch) -> dict:
    return {
        "state": state,
        "event_id": event["id"],
        "run_id": str(run["run_id"]) if run else None,
        "field_revision": int(event["field_revision"]),
        "published_version": int(event["published_version"]),
        "field_release_id": str(event["field_release_id"]) if event["field_release_id"] else None,
        "field_queue_revision": int(event["field_queue_revision"]),
        "live_seq": int(event["live_seq"]),
        "dispatch": str(dispatch["dispatch_id"]) if dispatch else None,
        "ordinal": int(dispatch["ordinal"]) if dispatch else None,
        "run_revision": (int(run["revision"]) + int(dispatch["ordinal"])) if (run and dispatch) else (
            int(run["revision"]) if run else None
        ),
        "live_stunt_id": event["live_stunt_id"],
    }


def _body_hash(payload: dict) -> str:
    canonical = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


async def _event_row(conn, event_id: int, *, lock: bool = False):
    clause = " FOR UPDATE" if lock else ""
    return await conn.fetchrow(f"""
        SELECT id, slug, live_stunt_id, live_is_active, live_viewer_locked,
               published_version, live_seq, field_state, field_revision,
               field_release_id, field_queue_revision
        FROM events WHERE id=$1 AND deleted_at IS NULL AND project_mode='card_stunt'{clause}
    """, event_id)


async def _build_response(conn, event_row, dispatch, run, *, replayed: bool) -> dict:
    from services import live_service

    state = await live_service._state(conn, event_row)
    if dispatch is not None and run is not None:
        state["dispatch"] = str(dispatch["dispatch_id"])
        state["ordinal"] = int(dispatch["ordinal"])
        state["run_revision"] = int(run["revision"]) + int(dispatch["ordinal"])
    else:
        state["dispatch"] = None
        state["ordinal"] = None
        state["run_revision"] = int(run["revision"]) if run else None
    state["replayed"] = replayed
    return state


async def advance_in_tx(
    conn: asyncpg.Connection, actor_id: int, event_id: int, *,
    action: str, stunt_id: int | None, target: int | None,
    request_id: UUID | None, expected_dispatch, expected_dispatch_provided: bool,
    expected_seq: int | None, queue_rev: int | None, release_id: UUID | None,
    restart: bool = False,
) -> dict:
    from services.field_runs_service import effective_field_state

    await require_live_control(conn, actor_id, event_id, write=True)
    event = await _event_row(conn, event_id, lock=True)
    if event is None:
        raise NotFoundError("ไม่พบ event")

    # Fixed lock order: event -> run -> current dispatch.
    run = await conn.fetchrow("""
        SELECT run_id, conductor_id, revision, release_id, queue_revision, published_version
        FROM field_runs WHERE event_id=$1 AND ended_at IS NULL AND deleted_at IS NULL
    """, event_id)
    if run is not None:
        run = await conn.fetchrow("""
            SELECT run_id, conductor_id, revision, release_id, queue_revision, published_version
            FROM field_runs WHERE run_id=$1 FOR UPDATE
        """, run["run_id"])
    current = await field_assignments_service.active_dispatch(conn, event_id, lock=True)
    state = effective_field_state(
        field_state=event["field_state"],
        field_revision=event["field_revision"],
        field_release_id=event["field_release_id"],
        field_queue_revision=event["field_queue_revision"],
        published_version=event["published_version"],
        run=run,
    )
    ctx = _context(event, run, state, current)

    missing = (
        request_id is None or not expected_dispatch_provided or expected_seq is None
        or queue_rev is None or release_id is None
    )
    if missing:
        raise FieldAdvanceConflict(
            ctx, "งานนำร่องต้องส่ง request_id, expected_dispatch, expected_seq, queue_rev และ release",
        )

    body_hash = _body_hash({
        "action": action, "stunt_id": stunt_id, "target": target,
        "expected_dispatch": str(expected_dispatch) if expected_dispatch else None,
        "expected_seq": int(expected_seq), "queue_rev": int(queue_rev),
        "release": str(release_id), "restart": bool(restart),
    })
    # Dedup runs before CAS so a committed retry still returns its stored result.
    prior = await conn.fetchrow("""
        SELECT body_hash, result_ref FROM field_requests
        WHERE event_id=$1 AND actor_id=$2 AND operation='advance' AND request_id=$3
    """, event_id, actor_id, request_id)
    if prior is not None:
        if prior["body_hash"] != body_hash:
            raise ConflictError("request_id นี้ถูกใช้กับคำขออื่นแล้ว")
        stored = prior["result_ref"]
        if isinstance(stored, str):
            stored = json.loads(stored)
        return {"response": stored, "event": event, "run": run, "dispatch": current,
                "publish": False, "dirty": False}
    if state != "open" or run is None:
        raise FieldAdvanceConflict(ctx)

    # CAS checks against server truth.
    if release_id != run["release_id"] or release_id != event["field_release_id"]:
        raise FieldAdvanceConflict(ctx)
    if int(queue_rev) != int(run["queue_revision"]) or int(queue_rev) != int(event["field_queue_revision"]):
        raise FieldAdvanceConflict(ctx)
    if int(expected_seq) != int(event["live_seq"]):
        raise FieldAdvanceConflict(ctx)
    current_id = str(current["dispatch_id"]) if current else None
    if (str(expected_dispatch) if expected_dispatch else None) != current_id:
        raise FieldAdvanceConflict(ctx)

    ids = await dispatch_queue.dispatchable_ids(conn, event_id)
    if not ids:
        raise ValidationError("ยังไม่มี stunt ที่ published")
    current_stunt = current["stunt_id"] if current else event["live_stunt_id"]
    if action == "next":
        if current_stunt in ids:
            idx = ids.index(current_stunt)
            if idx == len(ids) - 1:
                raise ValidationError("สุดชุดคิวแล้ว")
            desired = ids[idx + 1]
        else:
            desired = ids[0]
    elif action == "prev":
        if current_stunt in ids:
            idx = ids.index(current_stunt)
            if idx == 0:
                raise ValidationError("ต้นชุดคิวแล้ว")
            desired = ids[idx - 1]
        else:
            desired = ids[-1]
    else:
        desired = stunt_id if stunt_id is not None else target
        if desired not in ids:
            raise ValidationError("stunt ไม่ได้อยู่ในคิว published")
    if target is not None and int(target) != int(desired):
        ctx = {**ctx, "computed_target": desired}
        raise FieldAdvanceConflict(ctx, "เป้าหมายที่คำนวณไม่ตรงกับที่ส่งมา")

    if current is not None and int(current["stunt_id"]) == int(desired) and not restart:
        # Re-sending the same cue recovers the existing dispatch without resetting readiness.
        response = await _build_response(conn, event, current, run, replayed=True)
        await conn.execute("""
            INSERT INTO field_requests (event_id, actor_id, operation, request_id, body_hash, result_ref)
            VALUES ($1,$2,'advance',$3,$4,$5::jsonb)
        """, event_id, actor_id, request_id, body_hash,
            json.dumps(response, ensure_ascii=False, default=str))
        return {"response": response, "event": event, "run": run, "dispatch": current,
                "publish": False, "dirty": False}

    ordinal = int(await conn.fetchval(
        "SELECT COALESCE(MAX(ordinal), 0) FROM dispatches WHERE run_id=$1",
        run["run_id"],
    )) + 1
    if current is not None:
        await conn.execute("""
            UPDATE dispatches SET closed_at=now(), updated_at=now()
            WHERE dispatch_id=$1 AND closed_at IS NULL
        """, current["dispatch_id"])
        await conn.execute("""
            UPDATE dispatch_members SET ended_at=now(), updated_at=now()
            WHERE dispatch_id=$1 AND ended_at IS NULL AND deleted_at IS NULL
        """, current["dispatch_id"])

    # Only this guarded transaction may move live pointers during an open pilot run.
    await conn.execute("SELECT set_config('pixel.field_advance', $1, true)", str(event_id))
    await conn.execute("""
        UPDATE events SET live_stunt_id=$2, live_is_active=TRUE, live_updated_at=now(),
               live_updated_by=$3, updated_at=now()
        WHERE id=$1
    """, event_id, desired, actor_id)
    fresh_event = await _event_row(conn, event_id)

    dispatch_id = uuid4()
    run_revision = int(run["revision"]) + ordinal
    await conn.execute("""
        INSERT INTO dispatches (
            dispatch_id, event_id, run_id, ordinal, stunt_id, release_id,
            queue_rev, seq_at_send, run_revision, created_by
        ) VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10)
    """, dispatch_id, event_id, run["run_id"], ordinal, desired, run["release_id"],
        run["queue_revision"], fresh_event["live_seq"], run_revision, actor_id)

    stunt = await conn.fetchrow("""
        SELECT id, stand_id FROM stunts
        WHERE id=$1 AND event_id=$2 AND deleted_at IS NULL
    """, desired, event_id)
    if stunt is None:
        raise ValidationError("ไม่พบฉากหรือแสตนของฉากนี้")
    stand = await conn.fetchrow("""
        SELECT * FROM stands WHERE id=$1 AND event_id=$2 AND deleted_at IS NULL
    """, stunt["stand_id"], event_id)
    if stand is None:
        raise ValidationError("ไม่พบแสตนของฉากนี้")
    blocked = _jsonb(stand["blocked_seats"])
    assignments = await conn.fetch("""
        SELECT assignment_id, subject_key, row_index, col_index
        FROM assignments
        WHERE event_id=$1 AND stand_id=$2 AND valid_to IS NULL AND deleted_at IS NULL
        ORDER BY row_index, col_index, roster_id
    """, event_id, stand["id"])
    rows = []
    for a in assignments:
        if a["row_index"] >= stand["rows"] or a["col_index"] >= stand["cols"]:
            raise ValidationError("assignment อยู่นอกแสตน")
        if is_blocked(a["row_index"], a["col_index"], blocked):
            continue
        snapshot = field_assignments_service._seat_snapshot(
            stand, a["row_index"], a["col_index"],
        )
        rows.append((
            event_id, dispatch_id, a["assignment_id"], a["subject_key"],
            stand["id"], a["row_index"], a["col_index"],
            json.dumps(snapshot, ensure_ascii=False),
        ))
    if rows:
        await conn.executemany("""
            INSERT INTO dispatch_members (
                event_id, dispatch_id, assignment_id, subject_key,
                seat_stand_id, seat_row, seat_col, seat_snapshot,
                required, channel, ready, revision
            ) VALUES ($1,$2,$3,$4,$5,$6,$7,$8::jsonb,true,'self',false,0)
        """, rows)

    await conn.execute("""
        INSERT INTO field_changes (
            event_id, entity, entity_id, revision, action, actor_id, reason, visibility,
            run_id, dispatch_id, payload
        ) VALUES ($1,'dispatch',$2,$3,'dispatch',$4,$5,'staff',$6,$7,$8::jsonb)
        ON CONFLICT (event_id, entity, entity_id, revision) DO NOTHING
    """, event_id, str(dispatch_id), ordinal, actor_id, action, run["run_id"], dispatch_id,
        json.dumps({"stunt_id": desired, "ordinal": ordinal, "members": len(rows)}))

    await AuditLogger("live").log(
        conn, "ADVANCE_FIELD", str(actor_id), "web",
        user_id=actor_id, entity_type="dispatch", entity_id=str(dispatch_id),
        new_values={"action": action, "to_stunt": desired, "ordinal": ordinal,
                    "run_revision": run_revision, "members": len(rows),
                    "request_id": str(request_id)},
    )

    fresh_dispatch = await conn.fetchrow(
        "SELECT dispatch_id, ordinal, stunt_id FROM dispatches WHERE dispatch_id=$1", dispatch_id,
    )
    response = await _build_response(conn, fresh_event, fresh_dispatch, run, replayed=False)
    await conn.execute("""
        INSERT INTO field_requests (event_id, actor_id, operation, request_id, body_hash, result_ref)
        VALUES ($1,$2,'advance',$3,$4,$5::jsonb)
    """, event_id, actor_id, request_id, body_hash,
        json.dumps(response, ensure_ascii=False, default=str))
    return {"response": response, "event": fresh_event, "run": run,
            "dispatch": fresh_dispatch, "publish": True, "dirty": True}
