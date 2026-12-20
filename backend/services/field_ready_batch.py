"""Micro-batched write path for `PUT /viewer/events/{slug}/field/ready`.

A 297-seat wave arrives as ~297 HTTP requests. Committing one transaction per
request serializes on commit/WAL/round-trips; instead each process gathers
concurrent ready writes for a tiny window and applies them in one set-based
transaction (still commit-before-response, same CAS/idempotency/audit rows).

Semantics mirror `field_ready_service.put_self`:
- shared lock on the event/run/dispatch rows is taken once per batch (not once
  per request), so advance/close/configure still serialize against the batch
- per-actor advisory locks are taken (sorted) for idempotency
- each item gets its own result/ReadyConflict/ForbiddenError/NotFoundError
"""
from __future__ import annotations

import asyncio
import json
import time
import uuid
import weakref
from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

import asyncpg

from core.config import settings
from core.exceptions import ConflictError, ForbiddenError, NotFoundError
from core.field_stream import own_changed_payload
from core.logger import AuditLogger, UNKNOWN, _clean_ip, _text
from core.request_context import get_audit_context
from services import field_assignments_service, viewer_service

_ORIGINAL_AUDIT_LOG = AuditLogger.log


@dataclass
class _Pending:
    pool: asyncpg.Pool
    user_id: int
    slug: str
    dispatch_id: UUID
    assignment_id: UUID
    release_id: UUID
    ready: bool
    expected_revision: int
    request_id: UUID
    audit_ctx: dict
    future: asyncio.Future = field(repr=False)
    idx: int = 0


class _Batcher:
    def __init__(self, loop: asyncio.AbstractEventLoop) -> None:
        self.loop = loop
        self.queue: asyncio.Queue[_Pending] = asyncio.Queue()
        self._inflight: set[asyncio.Task] = set()
        self._sem = asyncio.Semaphore(2)
        self.task = loop.create_task(self._run(), name="field-ready-batcher")

    async def submit(self, pending: _Pending) -> Any:
        pending.future = self.loop.create_future()
        self.queue.put_nowait(pending)
        return await pending.future

    async def _run(self) -> None:
        window = max(0.0, settings.FIELD_WRITE_BATCH_WINDOW_MS / 1000.0)
        max_batch = max(1, int(settings.FIELD_WRITE_BATCH_MAX))
        while True:
            first = await self.queue.get()
            batch = [first]
            if not first.future.done():
                await asyncio.sleep(0)
                deadline = self.loop.time() + window
                while len(batch) < max_batch:
                    if not self.queue.empty():
                        item = self.queue.get_nowait()
                        if not item.future.done():
                            batch.append(item)
                        continue
                    remaining = deadline - self.loop.time()
                    if remaining <= 0:
                        break
                    try:
                        item = await asyncio.wait_for(self.queue.get(), timeout=remaining)
                    except asyncio.TimeoutError:
                        break
                    if not item.future.done():
                        batch.append(item)
            batch = [it for it in batch if not it.future.done()]
            if not batch:
                continue
            task = self.loop.create_task(self._dispatch_limited(batch))
            self._inflight.add(task)
            task.add_done_callback(self._inflight.discard)

    async def _dispatch_limited(self, batch: list[_Pending]) -> None:
        async with self._sem:
            await self._dispatch(batch)

    async def _dispatch(self, batch: list[_Pending]) -> None:
        try:
            results = await _process_batch(batch)
        except BaseException as e:  # noqa: BLE001 — surface to every waiter
            results = [e] * len(batch)
        for item, result in zip(batch, results):
            if item.future.done():
                continue
            if isinstance(result, BaseException):
                item.future.set_exception(result)
            else:
                item.future.set_result(result)


_batchers: "weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, _Batcher]" = (
    weakref.WeakKeyDictionary()
)


def _batcher() -> _Batcher:
    loop = asyncio.get_running_loop()
    b = _batchers.get(loop)
    if b is None or b.task.done():
        b = _Batcher(loop)
        _batchers[loop] = b
    return b


async def put_self_batched(
    pool: asyncpg.Pool, user_id: int, slug: str, *,
    dispatch_id: UUID, assignment_id: UUID, release_id: UUID, ready: bool,
    expected_revision: int, request_id: UUID,
) -> dict:
    pending = _Pending(
        pool=pool, user_id=int(user_id), slug=slug,
        dispatch_id=dispatch_id, assignment_id=assignment_id, release_id=release_id,
        ready=bool(ready), expected_revision=int(expected_revision),
        request_id=request_id, audit_ctx=dict(get_audit_context()),
        future=None,  # type: ignore[arg-type]
    )
    return await _batcher().submit(pending)


def _hash(payload: dict) -> str:
    from services.field_ready_service import _hash as ready_hash
    return ready_hash(payload)


def _audit_fields(ctx: dict) -> tuple[str, str, str, str, int]:
    current_ip = _clean_ip(ctx.get("ip_address")) or UNKNOWN
    current_ua = _text(ctx.get("user_agent"))
    trace_id = _text(ctx.get("trace_id")) or str(uuid.uuid4())
    endpoint = (
        _text(ctx.get("endpoint")) if ctx.get("endpoint") else "web:SET_READY_SELF"
    )
    started = ctx.get("started_at")
    exec_ms = max(0, int((time.monotonic() - started) * 1000)) if started else 0
    return trace_id, current_ip, current_ua, endpoint, exec_ms


def _parse_json(v):
    return json.loads(v) if isinstance(v, str) else v


def _member_from_batch_row(row) -> dict:
    return {
        "dispatch_id": row["m_dispatch_id"],
        "assignment_id": row["m_assignment_id"],
        "subject_key": row["m_subject_key"],
        "seat_stand_id": row["m_seat_stand_id"],
        "seat_row": row["m_seat_row"],
        "seat_col": row["m_seat_col"],
        "seat_snapshot": row["m_seat_snapshot"],
        "required": row["m_required"],
        "channel": row["m_channel"],
        "exception_reason": row["m_exception_reason"],
        "ready": row["m_ready"],
        "ready_source": row["m_ready_source"],
        "ready_by": row["m_ready_by"],
        "ready_at": row["m_ready_at"],
        "revision": row["m_revision"],
        "ended_at": row["m_ended_at"],
    }


async def _process_batch(batch: list[_Pending]) -> list[Any]:
    for i, item in enumerate(batch):
        item.idx = i
    # Items sharing the same member or (actor, request_id) must observe each
    # other's commit (expected-revision race / idempotent replay). Keep one per
    # key in the set-based batch and process the rest sequentially afterward.
    primary: list[_Pending] = []
    deferred: list[_Pending] = []
    seen_members: set[tuple] = set()
    seen_requests: set[tuple] = set()
    for item in batch:
        mk = (item.dispatch_id, item.assignment_id)
        rk = (item.user_id, item.slug, item.request_id)
        if mk in seen_members or rk in seen_requests:
            deferred.append(item)
            continue
        seen_members.add(mk)
        seen_requests.add(rk)
        primary.append(item)
    by_idx: dict[int, Any] = {}
    if primary:
        res_primary = await _run_primary(primary)
        for item, res in zip(primary, res_primary):
            by_idx[item.idx] = res
    for item in deferred:
        res = await _run_primary([item])
        by_idx[item.idx] = res[0]
    return [by_idx[item.idx] for item in batch]


async def _run_primary(items: list[_Pending]) -> list[Any]:
    from services import field_ready_service as frs

    results: dict[int, Any] = {}
    pool = items[0].pool
    async with pool.acquire() as conn:
        async with conn.transaction():
            # 1) Resolve + share-lock each event row once per batch.
            slugs = sorted({it.slug for it in items})
            ev_rows = await conn.fetch("""
                SELECT * FROM events
                WHERE slug = ANY($1::text[]) AND deleted_at IS NULL
                  AND project_mode = 'card_stunt'
                ORDER BY id FOR SHARE
            """, slugs)
            ev_by_slug = {r["slug"]: r for r in ev_rows}
            active: list[_Pending] = []
            for it in items:
                if it.slug not in ev_by_slug:
                    results[it.idx] = NotFoundError("ไม่พบ event")
                else:
                    active.append(it)
            if not active:
                return [results[it.idx] for it in items]

            # 2) Batch context: user identity + matched roster + active coverage.
            # Coverage lookup only when the event has an open check-in round.
            open_round_events = [
                r["event_id"] for r in await conn.fetch(
                    "SELECT DISTINCT event_id FROM checkin_rounds"
                    " WHERE event_id = ANY($1::int[]) AND state = 'open'",
                    [int(ev_by_slug[it.slug]["id"]) for it in active],
                )
            ]
            idxs = [it.idx for it in active]
            uids = [it.user_id for it in active]
            qslugs = [it.slug for it in active]
            coverage_join = ""
            coverage_col = "NULL::uuid AS owner_coverage"
            if open_round_events:
                coverage_col = "cov.id AS owner_coverage"
                coverage_join = """
                LEFT JOIN LATERAL (
                    SELECT c.id FROM seat_coverages c
                    JOIN checkin_rounds cr ON cr.id = c.round_id AND cr.state = 'open'
                    JOIN checkin_seats s ON s.id = c.seat_id AND s.round_id = c.round_id
                    WHERE r.id IS NOT NULL AND cr.event_id = e.id
                      AND e.id = ANY($4::int[])
                      AND c.status IN ('waiting', 'confirmed')
                      AND s.stand_id = r.stand_id AND s.row_index = r.row_index
                      AND s.col_index = r.col_index
                      AND s.owner_key = CASE WHEN r.pirivoice_user_id IS NOT NULL
                          THEN 'person:' || r.pirivoice_user_id
                          ELSE 'roster:' || r.id END
                    ORDER BY c.assigned_at DESC, c.id LIMIT 1
                ) cov ON true
                """
            ctx_rows = await conn.fetch(f"""
                WITH req AS (
                    SELECT * FROM unnest($1::int[], $2::int[], $3::text[])
                        AS t(idx, user_id, slug)
                )
                SELECT t.idx,
                       u.id AS u_id, u.pirivoice_user_id AS u_pvid,
                       NULLIF(btrim(u.student_code), '') AS u_sc,
                       r.id AS r_id, r.stand_id AS r_stand_id,
                       r.row_index AS r_row_index, r.col_index AS r_col_index,
                       r.student_code AS r_student_code,
                       r.pirivoice_user_id AS r_pirivoice_user_id,
                       r.student_name AS r_student_name,
                       {coverage_col}
                FROM req t
                LEFT JOIN users u ON u.id = t.user_id AND u.deleted_at IS NULL
                LEFT JOIN events e ON e.slug = t.slug AND e.deleted_at IS NULL
                    AND e.project_mode = 'card_stunt'
                LEFT JOIN LATERAL (
                    SELECT r0.* FROM seat_rosters r0
                    WHERE r0.event_id = e.id AND r0.deleted_at IS NULL
                      AND u.pirivoice_user_id IS NOT NULL
                      AND r0.pirivoice_user_id = u.pirivoice_user_id
                    ORDER BY r0.id LIMIT 1
                ) rp ON true
                LEFT JOIN LATERAL (
                    SELECT r1.* FROM seat_rosters r1
                    WHERE rp.id IS NULL AND r1.event_id = e.id
                      AND r1.deleted_at IS NULL
                      AND u.student_code IS NOT NULL
                      AND r1.student_code = u.student_code
                    ORDER BY r1.id LIMIT 1
                ) rs ON true
                LEFT JOIN LATERAL (
                    SELECT r0.* FROM seat_rosters r0
                    WHERE r0.id = COALESCE(rp.id, rs.id)
                ) r ON true
                {coverage_join}
            """, idxs, uids, qslugs, *([open_round_events] if open_round_events else []))
            ctx_by_idx = {r["idx"]: r for r in ctx_rows}

            contexts: dict[int, dict] = {}
            for it in active:
                row = ctx_by_idx.get(it.idx)
                if row is None or row["r_id"] is None:
                    # No permanent roster row: reuse the exact single-item path
                    # (substitute coverage or NOT_IN_ROSTER errors).
                    try:
                        ev_fb, roster_fb, subject_fb, as_sub_fb = (
                            await frs._viewer_member_context(conn, it.user_id, it.slug)
                        )
                    except Exception as e:  # noqa: BLE001
                        results[it.idx] = e
                        continue
                    contexts[it.idx] = {
                        "ev": ev_fb, "roster": roster_fb, "subject": subject_fb,
                        "as_substitute": as_sub_fb,
                    }
                    continue
                ev = ev_by_slug[it.slug]
                try:
                    if row["u_id"] is None:
                        raise ForbiddenError("NOT_IN_ROSTER")
                    if not ev["public_access_enabled"] or ev["published_version"] <= 0:
                        raise NotFoundError("event ยังไม่เผยแพร่")
                    await viewer_service.assert_viewer_window(
                        conn, ev, it.user_id, audit=False,
                    )
                    if row["owner_coverage"] is not None:
                        raise ForbiddenError("SEAT_SUBSTITUTED")
                except Exception as e:  # noqa: BLE001
                    results[it.idx] = e
                    continue
                roster = {
                    "id": row["r_id"], "stand_id": row["r_stand_id"],
                    "row_index": row["r_row_index"], "col_index": row["r_col_index"],
                    "student_code": row["r_student_code"],
                    "pirivoice_user_id": row["r_pirivoice_user_id"],
                    "student_name": row["r_student_name"],
                }
                subject = field_assignments_service.subject_key(
                    roster["pirivoice_user_id"], roster["student_code"], roster["id"],
                )
                contexts[it.idx] = {
                    "ev": ev, "roster": roster, "subject": subject,
                    "as_substitute": False,
                }

            for it in active:
                if it.idx in contexts and contexts[it.idx]["ev"]["field_state"] == "legacy":
                    results[it.idx] = NotFoundError("งานนี้ยังไม่เปิดโหมดสนาม")
                    contexts.pop(it.idx)

            if not contexts:
                return [results[it.idx] for it in items]

            # 3) Per-actor advisory locks (sorted so concurrent batches cannot
            # deadlock when their actor sets overlap).
            keys = sorted({
                f"field_ready:{contexts[it.idx]['ev']['id']}:{it.user_id}"
                for it in active if it.idx in contexts
            })
            await conn.execute("""
                SELECT pg_advisory_xact_lock(hashtext(k))
                FROM (SELECT k FROM unnest($1::text[]) AS k ORDER BY k) s
            """, keys)

            # 4) Shared lock on open run + current dispatch once per event.
            run_dispatch: dict[int, tuple] = {}
            event_ids = sorted({
                contexts[it.idx]["ev"]["id"] for it in active if it.idx in contexts
            })
            for eid in event_ids:
                run_dispatch[eid] = await frs._open_run_and_dispatch(
                    conn, eid, share=True,
                )

            # 5) Prior idempotency lookup for all context-valid items.
            prior_items = [it for it in active if it.idx in contexts]
            prior_rows = await conn.fetch("""
                SELECT t.idx, fr.body_hash, fr.result_ref
                FROM unnest($1::int[], $2::int[], $3::int[], $4::uuid[])
                    AS t(idx, event_id, actor_id, request_id)
                JOIN field_requests fr
                  ON fr.event_id = t.event_id AND fr.actor_id = t.actor_id
                 AND fr.operation = 'ready_self' AND fr.request_id = t.request_id
            """, [it.idx for it in prior_items],
                [contexts[it.idx]["ev"]["id"] for it in prior_items],
                [it.user_id for it in prior_items],
                [it.request_id for it in prior_items])
            prior_by_idx = {r["idx"]: r for r in prior_rows}

            def body_hash(it: _Pending) -> str:
                return _hash({
                    "dispatch": str(it.dispatch_id),
                    "assignment": str(it.assignment_id),
                    "release": str(it.release_id),
                    "ready": bool(it.ready),
                    "expected_revision": int(it.expected_revision),
                })

            work: list[dict] = []
            pending_conflicts: list[tuple] = []
            for it in prior_items:
                ctx = contexts[it.idx]
                ev = ctx["ev"]
                hashed = body_hash(it)
                prior = prior_by_idx.get(it.idx)
                if prior is not None:
                    if prior["body_hash"] != hashed:
                        results[it.idx] = ConflictError("request_id นี้ถูกใช้กับคำขออื่นแล้ว")
                    else:
                        results[it.idx] = _parse_json(prior["result_ref"])
                    continue
                run, dispatch = run_dispatch[ev["id"]]
                effective = frs._effective(ev, run)
                reason = None
                if effective != "open" or run is None or dispatch is None:
                    reason = "ยังไม่เปิดรับยืนยันสำหรับคิวนี้"
                elif not bool(run["collect"]):
                    reason = "ปิดรับการยืนยันสำหรับรอบนี้แล้ว"
                elif (
                    it.dispatch_id != dispatch["dispatch_id"]
                    or it.release_id != run["release_id"]
                    or it.release_id != ev["field_release_id"]
                ):
                    reason = ""
                if reason is not None:
                    pending_conflicts.append((it, ctx, run, dispatch, "_UNSET", reason, None))
                    continue
                work.append({
                    "item": it, "ctx": ctx, "run": run, "dispatch": dispatch,
                    "hash": hashed,
                })

            # 6) Set-based member lock + CAS/update + changes + audit + request.
            if work:
                await _apply_work(conn, work)
                await _write_audits(conn, work)

            # 7) Build conflict payloads (current state) inside the same tx.
            for it, ctx, run, dispatch, member_arg, reason, overrides in pending_conflicts:
                member = frs._UNSET if member_arg == "_UNSET" else member_arg
                state = await frs._own_state(
                    conn, ctx["ev"], ctx["roster"], ctx["subject"], it.user_id,
                    as_substitute=ctx["as_substitute"], run=run, dispatch=dispatch,
                    member=member,
                )
                if overrides:
                    state.update(overrides)
                results[it.idx] = (
                    frs.ReadyConflict(state, reason) if reason else frs.ReadyConflict(state)
                )

            for work_item in work:
                if work_item["item"].idx in results:
                    continue
                res = work_item.get("result")
                if isinstance(res, BaseException):
                    ctx = work_item["ctx"]
                    it = work_item["item"]
                    state = await frs._own_state(
                        conn, ctx["ev"], ctx["roster"], ctx["subject"], it.user_id,
                        as_substitute=ctx["as_substitute"], run=work_item["run"],
                        dispatch=work_item["dispatch"], member=res.member,
                    )
                    if res.overrides:
                        state.update(res.overrides)
                    results[it.idx] = (
                        frs.ReadyConflict(state, res.message) if res.message
                        else frs.ReadyConflict(state)
                    )
                else:
                    results[work_item["item"].idx] = res

    # Publish after commit, once per event (coalesced dirty signal).
    by_event: dict[int, list[dict]] = {}
    for work_item in work:
        own = work_item.get("own")
        if own:
            by_event.setdefault(work_item["ctx"]["ev"]["id"], []).append(own)
    if by_event:
        from core import field_stream
        for eid, own_list in by_event.items():
            await field_stream.publish_field_state(eid, own=own_list)
    return [results[it.idx] for it in items]


async def _write_audits(conn, work: list[dict]) -> None:
    from core.request_context import clear_audit_context, set_audit_context
    from services import field_ready_service as frs
    updates = [w for w in work if w["_row"]["outcome"] == "update"]
    if not updates:
        return
    if frs.AuditLogger is AuditLogger and frs.AuditLogger.log is _ORIGINAL_AUDIT_LOG:
        # Set-based insert in the same transaction (default AuditLogger).
        trace_ids, user_ids, actor_ids, entity_ids = [], [], [], []
        old_vals, new_vals, endpoints, ips, uas, exec_ms = [], [], [], [], [], []
        for w in updates:
            row = w["_row"]
            it: _Pending = w["item"]
            trace, ip, ua, endpoint, ms = _audit_fields(it.audit_ctx)
            trace_ids.append(trace)
            user_ids.append(it.user_id)
            actor_ids.append(str(it.user_id))
            entity_ids.append(str(it.assignment_id))
            old_vals.append(json.dumps({
                "ready": bool(row["m_ready"]),
                "revision": int(row["m_revision"]),
                "dispatch": str(w["dispatch"]["dispatch_id"]),
            }, default=str))
            new_vals.append(json.dumps({
                "ready": bool(it.ready),
                "revision": int(row["new_revision"]),
                "source": "self", "request_id": str(it.request_id),
            }, default=str))
            endpoints.append(endpoint)
            ips.append(ip)
            uas.append(ua)
            exec_ms.append(ms)
        await conn.execute("""
            INSERT INTO audit_logs (
                trace_id, user_id, actor_identifier, client_source,
                service_name, action, entity_type, entity_id, status,
                error_detail, old_values, new_values, endpoint_or_command,
                ip_address, user_agent, execution_time_ms
            )
            SELECT t, u, a, 'web', 'field_ready', 'SET_READY_SELF',
                   'dispatch_member', e, 'success', '-',
                   o::jsonb, n::jsonb, ep, ip, ua, ms
            FROM unnest(
                $1::text[], $2::int[], $3::text[], $4::text[],
                $5::text[], $6::text[], $7::text[], $8::text[],
                $9::text[], $10::int[]
            ) AS x(t, u, a, e, o, n, ep, ip, ua, ms)
        """, trace_ids, user_ids, actor_ids, entity_ids,
            old_vals, new_vals, endpoints, ips, uas, exec_ms)
        return
    # AuditLogger.log was overridden (e.g. tests/subclasses): respect it per item.
    for w in updates:
        row = w["_row"]
        it: _Pending = w["item"]
        c = it.audit_ctx
        set_audit_context(
            ip_address=c.get("ip_address"), user_agent=c.get("user_agent"),
            trace_id=c.get("trace_id"), endpoint=c.get("endpoint"),
            started_at=c.get("started_at"),
        )
        try:
            await frs.AuditLogger("field_ready").log(
                conn, "SET_READY_SELF", str(it.user_id), "web",
                user_id=it.user_id, entity_type="dispatch_member",
                entity_id=str(it.assignment_id),
                old_values={"ready": bool(row["m_ready"]),
                            "revision": int(row["m_revision"]),
                            "dispatch": str(w["dispatch"]["dispatch_id"])},
                new_values={"ready": bool(it.ready),
                            "revision": int(row["new_revision"]),
                            "source": "self", "request_id": str(it.request_id)},
            )
        finally:
            clear_audit_context()


class _ItemFailure(Exception):
    def __init__(self, *, message: str | None, member, overrides: dict):
        super().__init__(message or "")
        self.message = message
        self.member = member
        self.overrides = overrides


async def _apply_work(conn, work: list[dict]) -> None:
    # Inputs (18 arrays) aligned with work order.
    out_idx: list[int] = []
    out_dispatch: list[UUID] = []
    out_assignment: list[UUID] = []
    out_subject: list[str] = []
    out_roster: list[int] = []
    out_as_sub: list[bool] = []
    out_user: list[int] = []
    out_ready: list[bool] = []
    out_expected: list[int] = []
    out_event: list[int] = []
    out_run: list[UUID] = []
    out_request: list[UUID] = []
    out_hash: list[str] = []
    for w in work:
        it: _Pending = w["item"]
        ctx = w["ctx"]
        out_idx.append(it.idx)
        out_dispatch.append(it.dispatch_id)
        out_assignment.append(it.assignment_id)
        out_subject.append(ctx["subject"])
        out_roster.append(int(ctx["roster"]["id"]))
        out_as_sub.append(bool(ctx["as_substitute"]))
        out_user.append(it.user_id)
        out_ready.append(bool(it.ready))
        out_expected.append(int(it.expected_revision))
        out_event.append(int(ctx["ev"]["id"]))
        out_run.append(w["run"]["run_id"])
        out_request.append(it.request_id)
        out_hash.append(w["hash"])

    rows = await conn.fetch("""
        WITH input AS (
            SELECT * FROM unnest(
                $1::int[], $2::uuid[], $3::uuid[], $4::text[], $5::int[],
                $6::bool[], $7::int[], $8::bool[], $9::int[], $10::int[],
                $11::uuid[], $12::uuid[], $13::text[]
            ) AS t(
                idx, dispatch_id, assignment_id, subject_key, roster_id,
                as_substitute, user_id, desired_ready, expected_revision, event_id,
                run_id, request_id, body_hash
            )
        ),
        old AS (
            SELECT i.*,
                   m.dispatch_id AS m_dispatch_id, m.assignment_id AS m_assignment_id,
                   m.subject_key AS m_subject_key, m.seat_stand_id AS m_seat_stand_id,
                   m.seat_row AS m_seat_row, m.seat_col AS m_seat_col,
                   m.seat_snapshot AS m_seat_snapshot, m.required AS m_required,
                   m.channel AS m_channel, m.exception_reason AS m_exception_reason,
                   m.ready AS m_ready, m.ready_source AS m_ready_source,
                   m.ready_by AS m_ready_by, m.ready_at AS m_ready_at,
                   m.revision AS m_revision, m.ended_at AS m_ended_at
            FROM input i
            LEFT JOIN LATERAL (
                SELECT dm.dispatch_id, dm.assignment_id, dm.subject_key,
                       dm.seat_stand_id, dm.seat_row, dm.seat_col, dm.seat_snapshot,
                       dm.required, dm.channel, dm.exception_reason, dm.ready,
                       dm.ready_source, dm.ready_by, dm.ready_at, dm.revision,
                       dm.ended_at
                FROM dispatch_members dm
                JOIN assignments a ON a.assignment_id = dm.assignment_id
                    AND a.event_id = dm.event_id
                    AND a.valid_to IS NULL AND a.deleted_at IS NULL
                WHERE dm.dispatch_id = i.dispatch_id
                  AND dm.assignment_id = i.assignment_id
                  AND dm.ended_at IS NULL AND dm.deleted_at IS NULL
                  AND dm.subject_key = i.subject_key
                  AND a.roster_id = i.roster_id
                FOR UPDATE OF dm
            ) m ON true
        ),
        eff AS (
            SELECT old.*,
                   (m_ready AND (NOT as_substitute OR m_ready_by = user_id))
                       AS eff_ready
            FROM old
        ),
        classified AS (
            SELECT eff.*,
                   CASE
                       WHEN m_dispatch_id IS NULL THEN 'not_member'
                       WHEN NOT m_required THEN 'exempt'
                       WHEN m_revision <> expected_revision THEN 'stale'
                       WHEN eff_ready = desired_ready THEN 'noop'
                       ELSE 'update'
                   END AS outcome
            FROM eff
        ),
        upd AS (
            UPDATE dispatch_members dm
            SET ready = c.desired_ready, ready_source = 'self',
                ready_by = c.user_id, ready_at = now(), channel = 'self',
                revision = dm.revision + 1, updated_at = now()
            FROM classified c
            WHERE c.outcome = 'update'
              AND dm.dispatch_id = c.dispatch_id
              AND dm.assignment_id = c.assignment_id
              AND c.m_required AND c.m_revision = c.expected_revision
              AND c.eff_ready <> c.desired_ready
            RETURNING dm.dispatch_id, dm.assignment_id,
                      dm.revision AS new_revision
        ),
        ch AS (
            INSERT INTO field_changes (
                event_id, entity, entity_id, revision, action, actor_id,
                visibility, subject_key, run_id, dispatch_id, payload
            )
            SELECT c.event_id, 'dispatch_member',
                   c.dispatch_id::text || ':' || c.assignment_id::text,
                   u.new_revision,
                   CASE WHEN c.desired_ready THEN 'ready' ELSE 'unready' END,
                   c.user_id, 'staff', c.subject_key, c.run_id, c.dispatch_id,
                   jsonb_build_object('ready', c.desired_ready, 'source', 'self')
            FROM classified c JOIN upd u
              ON u.dispatch_id = c.dispatch_id AND u.assignment_id = c.assignment_id
            WHERE c.outcome = 'update'
        ),
        req AS (
            INSERT INTO field_requests (
                event_id, actor_id, operation, request_id, body_hash, result_ref
            )
            SELECT c.event_id, c.user_id, 'ready_self', c.request_id, c.body_hash,
                   CASE WHEN c.outcome = 'update'
                       THEN jsonb_build_object('ready', c.desired_ready,
                                               'revision', u.new_revision,
                                               'dispatch', c.dispatch_id::text)
                       ELSE jsonb_build_object('ready', c.eff_ready,
                                               'revision', c.m_revision,
                                               'dispatch', c.dispatch_id::text)
                   END
            FROM classified c LEFT JOIN upd u
              ON u.dispatch_id = c.dispatch_id AND u.assignment_id = c.assignment_id
            WHERE c.outcome IN ('update', 'noop')
        )
        SELECT c.*, u.new_revision
        FROM classified c LEFT JOIN upd u
          ON u.dispatch_id = c.dispatch_id AND u.assignment_id = c.assignment_id
    """, out_idx, out_dispatch, out_assignment, out_subject, out_roster,
        out_as_sub, out_user, out_ready, out_expected, out_event,
        out_run, out_request, out_hash)
    by_idx = {r["idx"]: r for r in rows}
    for w in work:
        it: _Pending = w["item"]
        row = by_idx[it.idx]
        w["_row"] = row
        outcome = row["outcome"]
        if outcome == "update":
            new_rev = int(row["new_revision"])
            w["result"] = {
                "ready": bool(it.ready), "revision": new_rev,
                "dispatch": str(w["dispatch"]["dispatch_id"]),
            }
            w["own"] = own_changed_payload(
                subject_key=w["ctx"]["subject"],
                dispatch_id=str(w["dispatch"]["dispatch_id"]),
                assignment_id=str(it.assignment_id), ready=bool(it.ready),
                revision=new_rev, release_id=str(w["dispatch"]["release_id"]),
                dispatch_ordinal=int(w["dispatch"]["ordinal"]),
            )
        elif outcome == "noop":
            w["result"] = {
                "ready": bool(row["eff_ready"]),
                "revision": int(row["m_revision"]),
                "dispatch": str(w["dispatch"]["dispatch_id"]),
            }
        elif outcome == "not_member":
            w["result"] = _ItemFailure(
                message="ตำแหน่งนี้ไม่ได้อยู่ในคิวที่กำลังส่ง",
                member=None, overrides={},
            )
        elif outcome == "exempt":
            w["result"] = _ItemFailure(
                message="ตำแหน่งนี้ได้รับการยกเว้นแล้ว",
                member=_member_from_batch_row(row), overrides={},
            )
        else:  # stale
            w["result"] = _ItemFailure(
                message="มีคำตอบใหม่กว่าที่ส่งมา กรุณาตรวจสถานะล่าสุด",
                member=_member_from_batch_row(row),
                overrides={"ready": bool(row["m_ready"]),
                           "revision": int(row["m_revision"])},
            )
        if isinstance(w["result"], _ItemFailure):
            w["own"] = None
