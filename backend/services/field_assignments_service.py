"""Assignment generations for pilot field control.

Every roster change on a pilot event closes the previous assignment and opens a
new generation (new `assignment_id`, generation+1) inside the caller's
transaction.  Pending dispatches keep their own member snapshots; the current
dispatch gets the new member (ready=false) and ends the old one so a swap never
inherits readiness, counts or history.
"""
from __future__ import annotations

import json
from uuid import UUID, uuid4

import asyncpg

from core.exceptions import ValidationError
from core.field_stream import own_changed_payload
from core.grid import StandGeometry, is_blocked, seat_labels
from core.logger import AuditLogger


def subject_key(pirivoice_user_id, student_code, roster_id: int | None = None) -> str:
    if pirivoice_user_id is not None:
        return f"pv:{int(pirivoice_user_id)}"
    code = (student_code or "").strip()
    if code:
        return f"sc:{code}"
    if roster_id is not None:
        return f"roster:{int(roster_id)}"
    raise ValidationError("ไม่สามารถระบุตัวตนของที่นั่งได้")


def _jsonb(v):
    return json.loads(v) if isinstance(v, str) else (v or [])


def _stand_geometry(stand) -> StandGeometry:
    return StandGeometry(
        rows=stand["rows"], cols=stand["cols"],
        sub_rows=stand["sub_rows"], sub_cols=stand["sub_cols"],
        row_direction=stand["row_direction"], col_direction=stand["col_direction"],
    )


def _seat_snapshot(stand, row: int, col: int) -> dict:
    g = _stand_geometry(stand)
    rl, sl = seat_labels(
        row, col, g, stand["row_label_style"], stand["col_label_style"],
        stand["row_label_prefix"], stand["col_label_prefix"],
    )
    return {"stand_id": stand["id"], "row": row, "col": col,
            "row_label": rl, "seat_label": sl}


async def active_dispatch(conn: asyncpg.Connection, event_id: int, *, lock: bool = False,
                          share: bool = False):
    """Current open dispatch of the single open run, or None.

    ``share=True`` takes a shared row lock so many member writes (ready/paper)
    can run in parallel while advance/close (which update the dispatch row)
    still serializes against them. Exclusive ``lock=True`` stays for writers
    that mutate the dispatch itself.
    """
    clause = " FOR SHARE OF d" if share else (" FOR UPDATE OF d" if lock else "")
    return await conn.fetchrow(f"""
        SELECT d.dispatch_id, d.run_id, d.ordinal, d.stunt_id, d.release_id,
               d.queue_rev, d.seq_at_send, d.run_revision, r.revision AS run_lifecycle_revision
        FROM dispatches d
        JOIN field_runs r ON r.event_id = d.event_id AND r.run_id = d.run_id
            AND r.ended_at IS NULL AND r.deleted_at IS NULL
        WHERE d.event_id = $1 AND d.closed_at IS NULL AND d.deleted_at IS NULL{clause}
    """, event_id)


async def _stand_of_stunt(conn, event_id: int, stunt_id: int):
    return await conn.fetchrow("""
        SELECT t.id, t.stand_id FROM stunts t
        WHERE t.id = $1 AND t.event_id = $2 AND t.deleted_at IS NULL
    """, stunt_id, event_id)


async def _add_change(conn, event_id: int, *, entity: str, entity_id: str, revision: int,
                      action: str, actor_id: int | None, reason: str | None,
                      visibility: str = "staff", subject_key_value: str | None = None,
                      run_id=None, dispatch_id=None, payload: dict | None = None) -> None:
    await conn.execute("""
        INSERT INTO field_changes (event_id, entity, entity_id, revision, action, actor_id,
                                   reason, visibility, subject_key, run_id, dispatch_id, payload)
        VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12::jsonb)
        ON CONFLICT (event_id, entity, entity_id, revision) DO NOTHING
    """, event_id, entity, entity_id, revision, action, actor_id, reason, visibility,
        subject_key_value, run_id, dispatch_id, json.dumps(payload or {}, ensure_ascii=False))


async def _validate_and_plan(conn, event_id: int) -> tuple[list[dict], dict]:
    """Validate active rosters against stand geometry and identity uniqueness."""
    rows = await conn.fetch("""
        SELECT r.id, r.stand_id, r.row_index, r.col_index, r.pirivoice_user_id,
               r.student_code, r.student_name,
               s.id AS stand_row_id, s.name AS stand_name, s.rows, s.cols,
               s.sub_rows, s.sub_cols, s.row_direction, s.col_direction,
               s.row_label_style, s.col_label_style, s.row_label_prefix,
               s.col_label_prefix, s.blocked_seats, s.deleted_at AS stand_deleted_at
        FROM seat_rosters r
        LEFT JOIN stands s ON s.id = r.stand_id AND s.event_id = r.event_id
        WHERE r.event_id = $1 AND r.deleted_at IS NULL
        ORDER BY r.id
    """, event_id)
    stands: dict[int, asyncpg.Record] = {}
    if rows:
        for stand in await conn.fetch(
            "SELECT * FROM stands WHERE event_id = $1 AND deleted_at IS NULL", event_id,
        ):
            stands[stand["id"]] = stand
    desired: list[dict] = []
    seats: set[tuple[int, int, int]] = set()
    subjects: set[str] = set()
    pvids: set[int] = set()
    codes: set[str] = set()
    for r in rows:
        label = f"roster {r['id']}"
        stand = stands.get(r["stand_id"])
        if stand is None:
            raise ValidationError(f"ผังรายชื่อไม่ผ่านการตรวจ: {label} อ้างแสตนที่ไม่มีอยู่")
        if r["row_index"] < 0 or r["col_index"] < 0 or r["row_index"] >= stand["rows"] \
                or r["col_index"] >= stand["cols"]:
            raise ValidationError(f"ผังรายชื่อไม่ผ่านการตรวจ: {label} อยู่นอกแสตน")
        if is_blocked(r["row_index"], r["col_index"], _jsonb(stand["blocked_seats"])):
            raise ValidationError(f"ผังรายชื่อไม่ผ่านการตรวจ: {label} อยู่ช่องปิด")
        seat = (r["stand_id"], r["row_index"], r["col_index"])
        if seat in seats:
            raise ValidationError(f"ผังรายชื่อไม่ผ่านการตรวจ: ที่นั่งซ้ำ {label}")
        seats.add(seat)
        key = subject_key(r["pirivoice_user_id"], r["student_code"], r["id"])
        if key in subjects:
            raise ValidationError(f"ผังรายชื่อไม่ผ่านการตรวจ: ตัวตนซ้ำ {label}")
        subjects.add(key)
        pv = r["pirivoice_user_id"]
        if pv is not None:
            if pv in pvids:
                raise ValidationError(f"ผังรายชื่อไม่ผ่านการตรวจ: pirivoice_user_id ซ้ำ {label}")
            pvids.add(pv)
        code = (r["student_code"] or "").strip()
        if code:
            if code.lower() in codes:
                raise ValidationError(f"ผังรายชื่อไม่ผ่านการตรวจ: student_code ซ้ำ {label}")
            codes.add(code.lower())
        stands[r["stand_id"]] = stand
        desired.append({
            "roster_id": r["id"], "stand_id": r["stand_id"],
            "row_index": r["row_index"], "col_index": r["col_index"],
            "subject_key": key, "student_code": r["student_code"],
        })
    return desired, stands


async def reconcile_assignments(
    conn: asyncpg.Connection, event_id: int, actor_id: int | None, *, reason: str,
) -> dict:
    """Bring assignment generations in line with the active roster.

    Caller must hold the event row lock (FOR UPDATE) inside a transaction.
    Returns post-commit effects; nothing is published here.
    """
    event = await conn.fetchrow(
        "SELECT id, field_state, field_release_id FROM events"
        " WHERE id=$1 AND deleted_at IS NULL AND project_mode='card_stunt'",
        event_id,
    )
    if event is None:
        return {"changed": False, "own": [], "summary_dirty": False}
    if event["field_state"] == "legacy":
        return {"changed": False, "own": [], "summary_dirty": False}

    desired, stands = await _validate_and_plan(conn, event_id)
    active = await conn.fetch("""
        SELECT assignment_id, roster_id, subject_key, stand_id, row_index, col_index, generation
        FROM assignments
        WHERE event_id = $1 AND valid_to IS NULL AND deleted_at IS NULL
        FOR UPDATE
    """, event_id)
    active_by_roster = {a["roster_id"]: a for a in active}
    desired_ids = {d["roster_id"] for d in desired}

    to_close = []
    for a in active:
        d = next((x for x in desired if x["roster_id"] == a["roster_id"]), None)
        if d is None or (a["stand_id"], a["row_index"], a["col_index"]) != (
            d["stand_id"], d["row_index"], d["col_index"]
        ) or a["subject_key"] != d["subject_key"]:
            to_close.append(a)
    to_create = [d for d in desired if d["roster_id"] not in active_by_roster or any(
        c["roster_id"] == d["roster_id"] for c in to_close
    )]

    dispatch = await active_dispatch(conn, event_id, lock=True)
    dispatch_stand_id = None
    if dispatch is not None:
        stunt = await _stand_of_stunt(conn, event_id, dispatch["stunt_id"])
        dispatch_stand_id = stunt["stand_id"] if stunt else None

    generation_by_roster = {}
    if to_create:
        for row in await conn.fetch(
            "SELECT roster_id, MAX(generation) AS max_gen FROM assignments"
            " WHERE event_id=$1 GROUP BY roster_id", event_id,
        ):
            generation_by_roster[row["roster_id"]] = int(row["max_gen"] or 0)

    own: list[dict] = []
    changed = False
    closed_count = 0
    created_count = 0

    for a in to_close:
        await conn.execute("""
            UPDATE assignments SET valid_to = now(), updated_at = now(), reason = $2
            WHERE assignment_id = $1 AND valid_to IS NULL
        """, a["assignment_id"], reason)
        closed_count += 1
        changed = True
        await _add_change(
            conn, event_id, entity="assignment", entity_id=str(a["assignment_id"]),
            revision=int(a["generation"]), action="end", actor_id=actor_id, reason=reason,
            subject_key_value=a["subject_key"],
            run_id=dispatch["run_id"] if dispatch else None,
            dispatch_id=dispatch["dispatch_id"] if dispatch else None,
            payload={"roster_id": a["roster_id"]},
        )
        if dispatch is not None:
            member = await conn.fetchrow("""
                SELECT revision FROM dispatch_members
                WHERE dispatch_id=$1 AND assignment_id=$2 AND ended_at IS NULL AND deleted_at IS NULL
                FOR UPDATE
            """, dispatch["dispatch_id"], a["assignment_id"])
            if member is not None:
                new_rev = int(member["revision"]) + 1
                await conn.execute("""
                    UPDATE dispatch_members
                    SET ended_at = now(), ready = false, revision = $3, updated_at = now()
                    WHERE dispatch_id=$1 AND assignment_id=$2
                """, dispatch["dispatch_id"], a["assignment_id"], new_rev)
                await _add_change(
                    conn, event_id, entity="dispatch_member",
                    entity_id=f"{dispatch['dispatch_id']}:{a['assignment_id']}",
                    revision=new_rev, action="end", actor_id=actor_id, reason=reason,
                    subject_key_value=a["subject_key"], run_id=dispatch["run_id"],
                    dispatch_id=dispatch["dispatch_id"], payload={"roster_id": a["roster_id"]},
                )
                own.append(own_changed_payload(
                    subject_key=a["subject_key"], dispatch_id=str(dispatch["dispatch_id"]),
                    assignment_id=None, ready=None, revision=None,
                    release_id=str(dispatch["release_id"]), dispatch_ordinal=dispatch["ordinal"],
                ))

    for d in to_create:
        generation = generation_by_roster.get(d["roster_id"], 0) + 1
        generation_by_roster[d["roster_id"]] = generation
        assignment_id = uuid4()
        await conn.execute("""
            INSERT INTO assignments (
                assignment_id, event_id, roster_id, subject_key, stand_id,
                row_index, col_index, generation, reason, created_by
            ) VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10)
        """, assignment_id, event_id, d["roster_id"], d["subject_key"], d["stand_id"],
            d["row_index"], d["col_index"], generation, reason, actor_id)
        created_count += 1
        changed = True
        await _add_change(
            conn, event_id, entity="assignment", entity_id=str(assignment_id),
            revision=generation, action="start", actor_id=actor_id, reason=reason,
            subject_key_value=d["subject_key"],
            run_id=dispatch["run_id"] if dispatch else None,
            dispatch_id=dispatch["dispatch_id"] if dispatch else None,
            payload={"roster_id": d["roster_id"], "generation": generation},
        )
        if dispatch is not None and dispatch_stand_id == d["stand_id"]:
            existing_seat = await conn.fetchval("""
                SELECT 1 FROM dispatch_members
                WHERE dispatch_id=$1 AND seat_stand_id=$2 AND seat_row=$3 AND seat_col=$4
                  AND ended_at IS NULL AND deleted_at IS NULL
            """, dispatch["dispatch_id"], d["stand_id"], d["row_index"], d["col_index"])
            existing_subject = await conn.fetchval("""
                SELECT 1 FROM dispatch_members
                WHERE dispatch_id=$1 AND subject_key=$2
                  AND ended_at IS NULL AND deleted_at IS NULL
            """, dispatch["dispatch_id"], d["subject_key"])
            if existing_seat or existing_subject:
                # Same person moved from another seat in this dispatch: close the
                # conflicting old member first (it was closed above only if its
                # assignment changed; cross-roster swaps are handled by the
                # unique indexes before reaching here).
                raise ValidationError("ตำแหน่งหรือตัวตนซ้ำในคิวที่กำลังส่ง กรุณาตรวจผังใหม่")
            seat_snapshot = _seat_snapshot(stands[d["stand_id"]], d["row_index"], d["col_index"])
            await conn.execute("""
                INSERT INTO dispatch_members (
                    event_id, dispatch_id, assignment_id, subject_key,
                    seat_stand_id, seat_row, seat_col, seat_snapshot,
                    required, channel, ready, revision
                ) VALUES ($1,$2,$3,$4,$5,$6,$7,$8::jsonb,true,'self',false,0)
            """, event_id, dispatch["dispatch_id"], assignment_id, d["subject_key"],
                d["stand_id"], d["row_index"], d["col_index"],
                json.dumps(seat_snapshot, ensure_ascii=False))
            await _add_change(
                conn, event_id, entity="dispatch_member",
                entity_id=f"{dispatch['dispatch_id']}:{assignment_id}",
                revision=0, action="start", actor_id=actor_id, reason=reason,
                subject_key_value=d["subject_key"], run_id=dispatch["run_id"],
                dispatch_id=dispatch["dispatch_id"], payload={"roster_id": d["roster_id"]},
            )
            own.append(own_changed_payload(
                subject_key=d["subject_key"], dispatch_id=str(dispatch["dispatch_id"]),
                assignment_id=str(assignment_id), ready=False, revision=0,
                release_id=str(dispatch["release_id"]), dispatch_ordinal=dispatch["ordinal"],
            ))

    # Roster rows removed entirely: also notify subjects that lost their seat.
    for a in to_close:
        if a["roster_id"] not in desired_ids and not any(
            o.get("subject_key") == a["subject_key"] for o in own
        ):
            own.append(own_changed_payload(
                subject_key=a["subject_key"], dispatch_id=None, assignment_id=None,
                ready=None, revision=None, release_id=None,
            ))

    if changed:
        await AuditLogger("field_assignments").log(
            conn, "RECONCILE_ASSIGNMENTS", str(actor_id or 0), "web",
            user_id=actor_id or -1, entity_type="event", entity_id=str(event_id),
            new_values={"reason": reason, "closed": closed_count, "created": created_count,
                        "dispatch_id": str(dispatch["dispatch_id"]) if dispatch else None},
        )
    return {
        "changed": changed,
        "own": own,
        "summary_dirty": bool(dispatch is not None and changed),
        "dispatch_id": str(dispatch["dispatch_id"]) if dispatch else None,
        "run_id": str(dispatch["run_id"]) if dispatch else None,
    }


async def publish_effects(event_id: int, effects: dict | None) -> None:
    """Call only after the transaction has committed."""
    if not effects:
        return
    if effects.get("changed") or effects.get("own"):
        from core import field_stream
        await field_stream.publish_field_state(event_id, own=effects.get("own"))
