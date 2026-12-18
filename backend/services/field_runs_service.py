"""Server-owned pilot control. Only the release writer can attest a release, never the client."""
import hashlib
import json
from uuid import UUID, uuid4

import asyncpg

from core.exceptions import ConflictError, ForbiddenError, NotFoundError
from core.logger import AuditLogger
from core.rbac import require_event_permission, require_field_grant
from services import dispatch_queue, field_assignments_service, release_service


def _hash(payload: dict) -> str:
    canonical = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _jsonable(state: dict) -> dict:
    """Stringify UUID values so the state dict is JSON-serializable for field_requests."""
    out = dict(state)
    for key in ("run_id", "release_id"):
        if out.get(key) is not None:
            out[key] = str(out[key])
    return out


class FieldRunConflict(ConflictError):
    def __init__(self, current: dict):
        super().__init__("สถานะรอบสนามหรือฉบับเปลี่ยนไป กรุณาตรวจใหม่")
        self.current = current


async def lock_content(conn: asyncpg.Connection, event_id: int, *, legacy_only: bool = False) -> None:
    """Lock before reading inputs or changing a file. DB triggers also cover older writers."""
    state = await conn.fetchval(
        "SELECT field_state FROM events WHERE id=$1 AND deleted_at IS NULL FOR UPDATE", event_id,
    )
    if state is None:
        raise NotFoundError("ไม่พบ event")
    if state != "legacy" and (legacy_only or state != "closed"):
        raise ConflictError("งานนี้ยังไม่อนุญาตให้แก้ไข กรุณาตรวจรอบสนามอีกครั้ง")


def effective_field_state(*, field_state, field_revision, field_release_id,
                          field_queue_revision, published_version, run) -> str:
    """Fail closed when events and the open field_runs row disagree."""
    if field_state not in ("legacy", "unknown", "open", "closed"):
        return "unknown"
    if (run is not None) != (field_state == "open") or (
        run is not None and (
            run["revision"] != field_revision
            or run["release_id"] != field_release_id
            or run["queue_revision"] != field_queue_revision
            or run["published_version"] != published_version
        )
    ):
        return "unknown"
    return field_state


async def _current(conn, actor_id: int, event_id: int, *, write: bool) -> dict:
    await require_event_permission(conn, actor_id, event_id, "CONTROL_LIVE")
    lock = "FOR UPDATE" if write else "FOR SHARE"
    event = await conn.fetchrow(f"""
        SELECT id AS event_id, field_state AS state, field_revision AS revision,
               field_release_id AS release_id, field_queue_revision AS queue_revision, published_version
        FROM events WHERE id=$1 AND deleted_at IS NULL AND project_mode='card_stunt' {lock}
    """, event_id)
    if not event:
        raise NotFoundError("ไม่พบงาน")
    await require_field_grant(conn, actor_id, event_id, "conductor", lock=True)
    run = await conn.fetchrow("""
        SELECT run_id, conductor_id, revision, release_id, queue_revision, published_version,
               collect, help_enabled
        FROM field_runs WHERE event_id=$1 AND ended_at IS NULL AND deleted_at IS NULL
    """, event_id)
    state = dict(event)
    state["state"] = effective_field_state(
        field_state=state["state"],
        field_revision=state["revision"],
        field_release_id=state["release_id"],
        field_queue_revision=state["queue_revision"],
        published_version=state["published_version"],
        run=run,
    )
    state["run_id"] = run["run_id"] if run else None
    state["conductor_id"] = run["conductor_id"] if run else None
    state["collect"] = bool(run["collect"]) if run else False
    state["help_enabled"] = bool(run["help_enabled"]) if run else False
    return state


async def get_status(pool: asyncpg.Pool, actor_id: int, event_id: int) -> dict:
    """Read-only guard status for editors/operators. Never writes or locks."""
    async with pool.acquire() as conn, conn.transaction(isolation="repeatable_read", readonly=True):
        await require_event_permission(conn, actor_id, event_id, "VIEW_EVENTS")
        event = await conn.fetchrow("""
            SELECT id, field_state, field_revision, field_release_id,
                   field_queue_revision, published_version
            FROM events WHERE id=$1 AND deleted_at IS NULL AND project_mode='card_stunt'
        """, event_id)
        if event is None:
            raise NotFoundError("ไม่พบ event")
        run = await conn.fetchrow("""
            SELECT revision, release_id, queue_revision, published_version
            FROM field_runs WHERE event_id=$1 AND ended_at IS NULL AND deleted_at IS NULL
        """, event_id)
    state = effective_field_state(
        field_state=event["field_state"],
        field_revision=event["field_revision"],
        field_release_id=event["field_release_id"],
        field_queue_revision=event["field_queue_revision"],
        published_version=event["published_version"],
        run=run,
    )
    return {
        "event_id": event["id"],
        "field_state": state,
        "field_revision": event["field_revision"],
        "field_release_id": str(event["field_release_id"]) if event["field_release_id"] else None,
        "field_queue_revision": event["field_queue_revision"],
        "published_version": event["published_version"],
        "content_editable": state in ("legacy", "closed"),
    }


async def get_state(pool: asyncpg.Pool, actor_id: int, event_id: int) -> dict:
    async with pool.acquire() as conn, conn.transaction():
        return await _current(conn, actor_id, event_id, write=False)


async def transition(
    pool: asyncpg.Pool, actor_id: int, event_id: int, *, request_id: UUID,
    expected_revision: int, release_id: UUID | None, queue_revision: int,
    run_id: UUID | None = None,
    collect: bool = True, help_enabled: bool = False,
) -> dict:
    """Start or end only. No dispatch, viewer writes or attendance side effects."""
    async with pool.acquire() as conn, conn.transaction():
        state = await _current(conn, actor_id, event_id, write=True)
        ending = run_id is not None
        if ending and state["conductor_id"] not in (None, actor_id):
            raise ForbiddenError("ผู้คุมรอบนี้เท่านั้นที่จบรอบได้")
        if not ending and release_id is not None and state["release_id"] not in (None, release_id):
            raise FieldRunConflict(state)
        # Events published before guarded release have no manifest yet: create it at run start.
        if not ending and state["release_id"] is None and release_id is None:
            if not state["published_version"]:
                raise FieldRunConflict(state)
            if not await dispatch_queue.has_complete_effective_queue(conn, event_id):
                raise FieldRunConflict(state)
            release_id = await release_service.ensure_release_manifest(conn, event_id, actor_id)
            state = await _current(conn, actor_id, event_id, write=True)
        elif not ending and release_id is None:
            release_id = state["release_id"]
        if state["release_id"] != release_id or state["queue_revision"] != queue_revision:
            raise FieldRunConflict(state)
        prior = await conn.fetchrow("""
            SELECT run_id, conductor_id, start_request_id, end_request_id, revision
            FROM field_runs WHERE event_id=$1 AND deleted_at IS NULL AND (start_request_id=$2 OR end_request_id=$2)
        """, event_id, request_id)
        if prior:
            same_action = (
                prior["end_request_id"] == request_id and prior["run_id"] == run_id and state["state"] == "closed"
                if ending else
                prior["start_request_id"] == request_id and prior["run_id"] == state["run_id"] and state["state"] == "open"
            )
            if (same_action and prior["conductor_id"] == actor_id
                    and expected_revision + 1 == state["revision"] == prior["revision"]):
                return state
            raise FieldRunConflict(state)
        if state["revision"] != expected_revision or not state["published_version"]:
            raise FieldRunConflict(state)
        revision = expected_revision + 1
        if ending:
            if state["state"] != "open" or state["run_id"] != run_id:
                raise FieldRunConflict(state)
            # Close the live dispatch pointer; member rows stay active inside the
            # closed dispatch so historical totals remain readable.
            await conn.execute("""
                UPDATE dispatches SET closed_at=now(), updated_at=now()
                WHERE event_id=$1 AND run_id=$2 AND closed_at IS NULL AND deleted_at IS NULL
            """, event_id, run_id)
            await conn.execute("""
                UPDATE field_runs SET ended_at=now(), updated_at=now(), end_request_id=$3, revision=$4
                WHERE event_id=$1 AND run_id=$2 AND ended_at IS NULL AND deleted_at IS NULL
            """, event_id, run_id, request_id, revision)
        else:
            if state["state"] not in ("closed", "legacy"):
                raise FieldRunConflict(state)
            if not await dispatch_queue.has_complete_effective_queue(conn, event_id):
                raise FieldRunConflict(state)
            if not await release_service.matches_release(conn, event_id, release_id, state["published_version"]):
                raise FieldRunConflict(state)
            # Validate the seated layout and materialize assignment generations
            # inside the same event lock before a run can open.
            await field_assignments_service.reconcile_assignments(
                conn, event_id, actor_id, reason="run_start",
            )
            run_id = uuid4()
            await conn.execute("""
                INSERT INTO field_runs (run_id, event_id, conductor_id, release_id, published_version,
                                        queue_revision, revision, collect, help_enabled, start_request_id)
                VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10)
            """, run_id, event_id, actor_id, release_id, state["published_version"],
                queue_revision, revision, collect, help_enabled, request_id)
        await conn.execute(
            "UPDATE events SET field_state=$2, field_revision=$3 WHERE id=$1",
            event_id, "closed" if ending else "open", revision,
        )
        await AuditLogger("field_runs").log(
            conn, "END_FIELD_RUN" if ending else "START_FIELD_RUN", str(actor_id), "web",
            user_id=actor_id, entity_type="field_run", entity_id=str(run_id),
            new_values={"event_id": event_id, "revision": revision, "request_id": str(request_id),
                        "release_id": str(release_id), "queue_revision": queue_revision},
        )
        result = await _current(conn, actor_id, event_id, write=True)
    # Notify viewers/staff after commit (best effort, never fails the lifecycle call).
    try:
        from core import field_stream
        from core.live_stream import hub
        from services import live_service
        live_state = await live_service.get_live_state(pool, event_id)
        await hub.publish(event_id, live_service._viewer_payload(live_state))
        await field_stream.publish_dirty(event_id)
    except Exception:  # noqa: BLE001
        pass
    return result


async def configure(
    pool: asyncpg.Pool, actor_id: int, event_id: int, *, request_id: UUID,
    expected_revision: int, release_id: UUID, queue_revision: int, run_id: UUID,
    collect: bool, help_enabled: bool,
) -> dict:
    """Toggle collect/help intake flags on the open run under the same event lock + revision CAS.

    Bumps both field_runs.revision and events.field_revision together so the
    effective_field_state guard never drifts while the run stays open.
    """
    async with pool.acquire() as conn, conn.transaction():
        state = await _current(conn, actor_id, event_id, write=True)
        if state["conductor_id"] not in (None, actor_id):
            raise ForbiddenError("ผู้คุมรอบนี้เท่านั้นที่ปรับรอบได้")
        if state["release_id"] != release_id or state["queue_revision"] != queue_revision:
            raise FieldRunConflict(state)
        if state["state"] != "open" or state["run_id"] != run_id:
            raise FieldRunConflict(state)
        body_hash = _hash({
            "collect": bool(collect), "help_enabled": bool(help_enabled),
            "expected_revision": int(expected_revision), "run_id": str(run_id),
        })
        prior = await conn.fetchrow("""
            SELECT body_hash, result_ref FROM field_requests
            WHERE event_id=$1 AND actor_id=$2 AND operation='run_configure' AND request_id=$3
        """, event_id, actor_id, request_id)
        if prior is not None:
            if prior["body_hash"] != body_hash:
                raise ConflictError("request_id นี้ถูกใช้กับคำขออื่นแล้ว")
            stored = prior["result_ref"]
            return json.loads(stored) if isinstance(stored, str) else stored
        if state["revision"] != expected_revision:
            raise FieldRunConflict(state)
        revision = expected_revision + 1
        await conn.execute("""
            UPDATE field_runs SET collect=$3, help_enabled=$4, revision=$5, updated_at=now()
            WHERE event_id=$1 AND run_id=$2 AND ended_at IS NULL AND deleted_at IS NULL
        """, event_id, run_id, collect, help_enabled, revision)
        await conn.execute(
            "UPDATE events SET field_revision=$2 WHERE id=$1", event_id, revision,
        )
        await AuditLogger("field_runs").log(
            conn, "CONFIGURE_FIELD_RUN", str(actor_id), "web",
            user_id=actor_id, entity_type="field_run", entity_id=str(run_id),
            old_values={"collect": bool(state["collect"]), "help_enabled": bool(state["help_enabled"]),
                        "revision": int(expected_revision)},
            new_values={"collect": bool(collect), "help_enabled": bool(help_enabled),
                        "revision": revision, "request_id": str(request_id)},
        )
        result = await _current(conn, actor_id, event_id, write=True)
        await conn.execute("""
            INSERT INTO field_requests (event_id, actor_id, operation, request_id, body_hash, result_ref)
            VALUES ($1,$2,'run_configure',$3,$4,$5::jsonb)
        """, event_id, actor_id, request_id, body_hash,
            json.dumps(_jsonable(result), ensure_ascii=False))
    try:
        from core import field_stream
        await field_stream.publish_dirty(event_id)
    except Exception:  # noqa: BLE001
        pass
    return result
