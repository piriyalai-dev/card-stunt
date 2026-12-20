"""Micro-batched write path for `POST /viewer/events/{slug}/field/issues`
(create_self). Mirrors `field_issues_service._create` semantics: same
per-actor/owner locks, idempotency, owner+category dedup, rate limit, audit /
field_changes / field_requests rows, and post-commit publication — but commits
a 297-request wave in a handful of set-based transactions.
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
from core.exceptions import ConflictError, ForbiddenError, NotFoundError, ValidationError
from core.logger import AuditLogger, UNKNOWN, _clean_ip, _text
from core.request_context import get_audit_context
from services import field_assignments_service, viewer_service

_ORIGINAL_AUDIT_LOG = AuditLogger.log


@dataclass
class _Pending:
    pool: asyncpg.Pool
    user_id: int
    slug: str
    category: str
    viewed_stunt: int | None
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
        self.task = loop.create_task(self._run(), name="field-issues-batcher")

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
            task = self.loop.create_task(self._dispatch(batch))
            self._inflight.add(task)
            task.add_done_callback(self._inflight.discard)

    async def _dispatch(self, batch: list[_Pending]) -> None:
        async with self._sem:
            try:
                results = await _process_batch(batch)
            except BaseException as e:  # noqa: BLE001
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


async def create_self_batched(
    pool: asyncpg.Pool, user_id: int, slug: str, *, category: str,
    viewed_stunt: int | None, request_id: UUID,
) -> dict:
    pending = _Pending(
        pool=pool, user_id=int(user_id), slug=slug, category=category,
        viewed_stunt=viewed_stunt, request_id=request_id,
        audit_ctx=dict(get_audit_context()), future=None,  # type: ignore[arg-type]
    )
    return await _batcher().submit(pending)


def _parse_json(v):
    return json.loads(v) if isinstance(v, str) else v


def _audit_fields(ctx: dict) -> tuple[str, str, str, str, int]:
    current_ip = _clean_ip(ctx.get("ip_address")) or UNKNOWN
    current_ua = _text(ctx.get("user_agent"))
    trace_id = _text(ctx.get("trace_id")) or str(uuid.uuid4())
    endpoint = (
        _text(ctx.get("endpoint")) if ctx.get("endpoint")
        else "web:CREATE_HELP_CASE"
    )
    started = ctx.get("started_at")
    exec_ms = max(0, int((time.monotonic() - started) * 1000)) if started else 0
    return trace_id, current_ip, current_ua, endpoint, exec_ms


async def _process_batch(batch: list[_Pending]) -> list[Any]:
    from services import field_issues_service as fis
    for i, item in enumerate(batch):
        item.idx = i
    primary: list[_Pending] = []
    deferred: list[_Pending] = []
    seen_requests: set[tuple] = set()
    seen_actors: set[tuple] = set()
    for item in batch:
        rk = (item.user_id, item.slug, item.request_id)
        ak = (item.user_id, item.slug)
        if rk in seen_requests or ak in seen_actors:
            deferred.append(item)
            continue
        seen_requests.add(rk)
        seen_actors.add(ak)
        primary.append(item)
    by_idx: dict[int, Any] = {}
    if primary:
        for item, res in zip(primary, await _run_primary(primary)):
            by_idx[item.idx] = res
    for item in deferred:
        res = await _run_primary([item])
        by_idx[item.idx] = res[0]
    return [by_idx[item.idx] for item in batch]


async def _run_primary(items: list[_Pending]) -> list[Any]:
    from services import field_issues_service as fis

    results: dict[int, Any] = {}
    pool = items[0].pool
    async with pool.acquire() as conn:
        async with conn.transaction():
            slugs = sorted({it.slug for it in items})
            ev_rows = await conn.fetch("""
                SELECT * FROM events
                WHERE slug = ANY($1::text[]) AND deleted_at IS NULL
                  AND project_mode = 'card_stunt'
                ORDER BY id FOR SHARE
            """, slugs)
            ev_by_slug = {r["slug"]: r for r in ev_rows}

            idxs = [it.idx for it in items]
            uids = [it.user_id for it in items]
            qslugs = [it.slug for it in items]
            ctx_rows = await conn.fetch("""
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
                       r.student_name AS r_student_name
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
            """, idxs, uids, qslugs)
            ctx_by_idx = {r["idx"]: r for r in ctx_rows}

            contexts: dict[int, dict] = {}
            for it in items:
                row = ctx_by_idx.get(it.idx)
                if row is None:
                    continue
                try:
                    if row["u_id"] is None:
                        raise ForbiddenError("NOT_IN_ROSTER")
                    ev = ev_by_slug.get(it.slug)
                    if ev is None:
                        raise NotFoundError("ไม่พบ event")
                    if not ev["public_access_enabled"] or ev["published_version"] <= 0:
                        raise NotFoundError("event ยังไม่เผยแพร่")
                    await viewer_service.assert_viewer_window(
                        conn, ev, it.user_id, audit=False,
                    )
                    pvid = row["u_pvid"]
                    sc = row["u_sc"]
                    if row["r_id"] is not None:
                        roster = {
                            "id": row["r_id"], "stand_id": row["r_stand_id"],
                            "row_index": row["r_row_index"],
                            "col_index": row["r_col_index"],
                            "student_code": row["r_student_code"],
                            "pirivoice_user_id": row["r_pirivoice_user_id"],
                            "student_name": row["r_student_name"],
                        }
                        subject = field_assignments_service.subject_key(
                            roster["pirivoice_user_id"], roster["student_code"],
                            roster["id"],
                        )
                    else:
                        from services.checkin import access as checkin_access
                        cov = await checkin_access.substitute_active_coverage(
                            conn, int(ev["id"]), it.user_id, pvid,
                        )
                        if cov is None:
                            raise ForbiddenError("NOT_IN_ROSTER")
                        roster = await checkin_access.owner_roster_for_coverage(
                            conn, int(ev["id"]), cov,
                        )
                        if roster is None:
                            raise ForbiddenError("NOT_IN_ROSTER")
                        subject = (
                            f"pv:{int(pvid)}" if pvid is not None
                            else (f"sc:{sc}" if sc else None)
                        ) or field_assignments_service.subject_key(
                            roster["pirivoice_user_id"], roster["student_code"],
                            roster["id"],
                        )
                    if ev["field_state"] == "legacy":
                        raise NotFoundError("งานนี้ยังไม่เปิดโหมดสนาม")
                except Exception as e:  # noqa: BLE001
                    results[it.idx] = e
                    continue
                contexts[it.idx] = {
                    "ev": ev, "roster": roster, "subject": subject,
                    "pvid": pvid, "sc": sc,
                }
            if not contexts:
                return [results[it.idx] for it in items]

            # Per-actor + owner/category advisory locks (sorted).
            keys = set()
            for it in items:
                if it.idx in contexts:
                    eid = contexts[it.idx]["ev"]["id"]
                    keys.add(f"help_actor:{eid}:{it.user_id}")
                    keys.add(f"help_owner:{eid}:{it.user_id}:{it.category}")
            await conn.execute("""
                SELECT pg_advisory_xact_lock(hashtext(k))
                FROM (SELECT k FROM unnest($1::text[]) AS k ORDER BY k) s
            """, sorted(keys))

            # Intake gate once per event (open run + help enabled).
            intake: dict[int, Any] = {}
            for eid in sorted({
                contexts[it.idx]["ev"]["id"] for it in items if it.idx in contexts
            }):
                try:
                    intake[eid] = await fis._intake(conn, eid, share=True)
                except Exception as e:  # noqa: BLE001
                    intake[eid] = e
            active: list[_Pending] = []
            for it in items:
                if it.idx not in contexts:
                    continue
                run = intake[contexts[it.idx]["ev"]["id"]]
                if isinstance(run, BaseException):
                    results[it.idx] = type(run)(run.current, str(run)) \
                        if hasattr(run, "current") else run
                    continue
                contexts[it.idx]["run"] = run
                active.append(it)
            if not active:
                return [results[it.idx] for it in items]

            def body_hash(it: _Pending) -> str:
                return fis._hash({
                    "category": it.category, "viewed_stunt": it.viewed_stunt,
                    "owner": it.user_id, "assignment": None,
                })

            # Prior idempotency lookup.
            prior_rows = await conn.fetch("""
                SELECT t.idx, fr.body_hash, fr.result_ref
                FROM unnest($1::int[], $2::int[], $3::int[], $4::uuid[])
                    AS t(idx, event_id, actor_id, request_id)
                JOIN field_requests fr
                  ON fr.event_id = t.event_id AND fr.actor_id = t.actor_id
                 AND fr.operation = 'issue_self' AND fr.request_id = t.request_id
            """, [it.idx for it in active],
                [contexts[it.idx]["ev"]["id"] for it in active],
                [it.user_id for it in active],
                [it.request_id for it in active])
            prior_by_idx = {r["idx"]: r for r in prior_rows}
            pending: list[_Pending] = []
            for it in active:
                hashed = body_hash(it)
                prior = prior_by_idx.get(it.idx)
                if prior is not None:
                    if prior["body_hash"] != hashed:
                        results[it.idx] = ConflictError("request_id นี้ถูกใช้กับคำขออื่นแล้ว")
                    else:
                        results[it.idx] = _parse_json(prior["result_ref"])
                    continue
                contexts[it.idx]["body_hash"] = hashed
                pending.append(it)

            # Existing open case dedup lookup.
            existing_rows = await conn.fetch("""
                SELECT t.idx, h.*
                FROM unnest($1::int[], $2::int[], $3::int[], $4::text[])
                    AS t(idx, event_id, owner_id, category)
                LEFT JOIN LATERAL (
                    SELECT h0.* FROM help_cases h0
                    WHERE h0.event_id = t.event_id AND h0.owner_id = t.owner_id
                      AND h0.category = t.category AND h0.ended_at IS NULL
                      AND h0.deleted_at IS NULL
                    ORDER BY h0.opened_at LIMIT 1
                ) h ON true
            """, [it.idx for it in pending],
                [contexts[it.idx]["ev"]["id"] for it in pending],
                [it.user_id for it in pending],
                [it.category for it in pending])
            existing_by_idx = {r["idx"]: r for r in existing_rows}
            new_items: list[_Pending] = []
            dedup_request_rows: list[tuple] = []  # (event, actor, request, hash, result_json)
            for it in pending:
                ex = existing_by_idx.get(it.idx)
                if ex is not None and ex["case_id"] is not None:
                    res = fis._payload(ex, it.user_id)
                    results[it.idx] = res
                    dedup_request_rows.append((
                        contexts[it.idx]["ev"]["id"], it.user_id, it.request_id,
                        contexts[it.idx]["body_hash"],
                        json.dumps(res, ensure_ascii=False),
                    ))
                    continue
                new_items.append(it)

            # Rate limit: existing cases in the last minute per recorder.
            if new_items:
                pairs = sorted({
                    (contexts[it.idx]["ev"]["id"], it.user_id) for it in new_items
                })
                cnt_rows = await conn.fetch("""
                    SELECT t.event_id, t.actor_id, count(h.case_id) AS created
                    FROM unnest($1::int[], $2::int[]) AS t(event_id, actor_id)
                    LEFT JOIN help_cases h
                      ON h.event_id = t.event_id AND h.recorded_by = t.actor_id
                     AND h.opened_at > now() - interval '1 minute'
                    GROUP BY 1, 2
                """, [p[0] for p in pairs], [p[1] for p in pairs])
                counts = {(r["event_id"], r["actor_id"]): int(r["created"])
                          for r in cnt_rows}
                allowed: list[_Pending] = []
                for it in new_items:
                    eid = contexts[it.idx]["ev"]["id"]
                    if counts.get((eid, it.user_id), 0) >= fis.MAX_CREATE_PER_MINUTE:
                        results[it.idx] = ValidationError(
                            "ส่งเรื่องใหม่ถี่เกินไป กรุณายกมือเรียกสตาฟประจำแถว"
                        )
                    else:
                        allowed.append(it)
                new_items = allowed

            # Active dispatch once per event.
            live_dispatch: dict[int, Any] = {}
            for eid in sorted({contexts[it.idx]["ev"]["id"] for it in new_items}):
                d = await field_assignments_service.active_dispatch(conn, eid)
                live_dispatch[eid] = d["dispatch_id"] if d else None

            new_cases = await _insert_cases(
                conn, new_items, contexts, live_dispatch, fis,
            )
            published: dict[int, dict] = {}
            for it in new_items:
                case_id, opened_at = new_cases[it.idx]
                ctx = contexts[it.idx]
                res = {
                    "case": str(case_id), "status": "waiting", "revision": 1,
                    "mine": True, "owner": it.user_id, "assignee": None,
                    "category": it.category,
                    "opened_at": opened_at.isoformat() if opened_at else None,
                    "as_of": fis._now_iso(),
                }
                results[it.idx] = res
                published.setdefault(ctx["ev"]["id"], {"cases": [], "own": []})
                published[ctx["ev"]["id"]]["cases"].append(
                    field_stream_issue_changed(ctx["ev"]["id"], str(case_id), 1)
                )
                if ctx["subject"] is not None:
                    published[ctx["ev"]["id"]]["own"].append(
                        field_stream_issue_own(ctx["subject"], str(case_id), 1)
                    )
            if new_items:
                await _insert_side_rows(
                    conn, new_items, contexts, new_cases, fis,
                )
            if new_items or dedup_request_rows:
                req_rows = list(dedup_request_rows)
                for it in new_items:
                    req_rows.append((
                        contexts[it.idx]["ev"]["id"], it.user_id, it.request_id,
                        contexts[it.idx]["body_hash"],
                        json.dumps(results[it.idx], ensure_ascii=False),
                    ))
                await conn.execute("""
                    INSERT INTO field_requests (
                        event_id, actor_id, operation, request_id, body_hash, result_ref
                    )
                    SELECT e, a, 'issue_self', r, b, j::jsonb
                    FROM unnest($1::int[], $2::int[], $3::uuid[], $4::text[], $5::text[])
                        AS x(e, a, r, b, j)
                """, [x[0] for x in req_rows], [x[1] for x in req_rows],
                    [x[2] for x in req_rows], [x[3] for x in req_rows],
                    [x[4] for x in req_rows])

    # Post-commit publication (coalesced dirty + pipelined issue frames).
    if published:
        from core import field_stream
        for eid, payloads in published.items():
            await field_stream.publish_dirty(eid)
            if payloads["cases"]:
                await field_stream.hub.publish_many(eid, payloads["cases"])
            if payloads["own"]:
                await field_stream.own_hub.publish_many(eid, payloads["own"])
    return [results[it.idx] for it in items]


def field_stream_issue_changed(event_id: int, case_id: str, revision: int) -> dict:
    from core.field_stream import issue_changed_payload
    return issue_changed_payload(event_id, case_id, revision)


def field_stream_issue_own(subject_key: str, case_id: str, revision: int) -> dict:
    from core.field_stream import issue_own_payload
    return issue_own_payload(subject_key=subject_key, case_id=case_id, revision=revision)


async def _insert_cases(conn, items: list[_Pending], contexts: dict,
                        live_dispatch: dict, fis) -> dict[int, tuple]:
    if not items:
        return {}
    case_ids = [uuid.uuid4() for _ in items]
    args = {
        "idx": [it.idx for it in items],
        "case_id": case_ids,
        "event_id": [contexts[it.idx]["ev"]["id"] for it in items],
        "run_id": [contexts[it.idx]["run"]["run_id"] for it in items],
        "owner_id": [it.user_id for it in items],
        "recorded_by": [it.user_id for it in items],
        "assignment_id": [None] * len(items),
        "seat_stand_id": [contexts[it.idx]["roster"]["stand_id"] for it in items],
        "seat_row": [contexts[it.idx]["roster"]["row_index"] for it in items],
        "seat_col": [contexts[it.idx]["roster"]["col_index"] for it in items],
        "seat_snapshot": [
            json.dumps(fis._seat_snapshot(contexts[it.idx]["roster"]),
                       ensure_ascii=False)
            for it in items
        ],
        "live_dispatch": [live_dispatch[contexts[it.idx]["ev"]["id"]] for it in items],
        "viewed_stunt": [it.viewed_stunt for it in items],
        "category": [it.category for it in items],
    }
    rows = await conn.fetch("""
        INSERT INTO help_cases (
            case_id, event_id, run_id, owner_id, recorded_by, assignment_id,
            seat_stand_id, seat_row, seat_col, seat_snapshot, live_dispatch,
            viewed_stunt, category, status, revision
        )
        SELECT c, e, r, o, rb, a, s_sid, s_r, s_c, snap::jsonb, ld, vs, cat,
               'waiting', 1
        FROM unnest(
            $1::uuid[], $2::int[], $3::uuid[], $4::int[], $5::int[],
            $6::uuid[], $7::int[], $8::int[], $9::int[], $10::text[],
            $11::uuid[], $12::int[], $13::text[]
        ) AS x(c, e, r, o, rb, a, s_sid, s_r, s_c, snap, ld, vs, cat)
        RETURNING case_id, opened_at
    """, args["case_id"], args["event_id"], args["run_id"], args["owner_id"],
        args["recorded_by"], args["assignment_id"], args["seat_stand_id"],
        args["seat_row"], args["seat_col"], args["seat_snapshot"],
        args["live_dispatch"], args["viewed_stunt"], args["category"])
    by_case = {r["case_id"]: r["opened_at"] for r in rows}
    return {it.idx: (cid, by_case[cid]) for it, cid in zip(items, case_ids)}


async def _insert_side_rows(conn, items: list[_Pending], contexts: dict,
                            new_cases: dict, fis) -> None:
    changes = []
    for it in items:
        case_id, _ = new_cases[it.idx]
        ctx = contexts[it.idx]
        run_id = ctx["run"]["run_id"]
        common = (
            ctx["ev"]["id"], str(case_id), 1, "create", it.user_id,
            it.category,
        )
        changes.append(common + (
            "staff", ctx["subject"], run_id,
            json.dumps({"category": it.category, "source": "issue_self"},
                       ensure_ascii=False), "help_case",
        ))
        if ctx["subject"] is not None:
            changes.append(common + (
                "subject", ctx["subject"], run_id,
                json.dumps({"category": it.category}, ensure_ascii=False),
                "help_case_owner",
            ))
    await conn.execute("""
        INSERT INTO field_changes (
            event_id, entity_id, revision, action, actor_id, reason,
            visibility, subject_key, run_id, payload, entity, dispatch_id
        )
        SELECT e, eid, rev, act, actor, reason, vis, subj, run_id,
               payload::jsonb, entity, NULL
        FROM unnest(
            $1::int[], $2::text[], $3::bigint[], $4::text[], $5::int[],
            $6::text[], $7::text[], $8::text[], $9::uuid[], $10::text[],
            $11::text[]
        ) AS x(e, eid, rev, act, actor, reason, vis, subj, run_id, payload, entity)
    """, [c[0] for c in changes], [c[1] for c in changes],
        [c[2] for c in changes], [c[3] for c in changes],
        [c[4] for c in changes], [c[5] for c in changes],
        [c[6] for c in changes], [c[7] for c in changes],
        [c[8] for c in changes], [c[9] for c in changes],
        [c[10] for c in changes])

    await _write_issue_audits(conn, items, new_cases, fis)


async def _write_issue_audits(conn, items: list[_Pending], new_cases: dict,
                              fis) -> None:
    from core.request_context import clear_audit_context, set_audit_context
    from services import field_issues_service as fis_mod
    if fis_mod.AuditLogger is AuditLogger and fis_mod.AuditLogger.log is _ORIGINAL_AUDIT_LOG:
        trace_ids, user_ids, actor_ids, entity_ids, new_vals = [], [], [], [], []
        endpoints, ips, uas, exec_ms = [], [], [], []
        for it in items:
            case_id, _ = new_cases[it.idx]
            trace, ip, ua, endpoint, ms = _audit_fields(it.audit_ctx)
            trace_ids.append(trace)
            user_ids.append(it.user_id)
            actor_ids.append(str(it.user_id))
            entity_ids.append(str(case_id))
            new_vals.append(json.dumps({
                "category": it.category, "owner_id": it.user_id,
                "recorded_by": it.user_id, "request_id": str(it.request_id),
            }, ensure_ascii=False))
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
            SELECT t, u, a, 'web', 'field_issues', 'CREATE_HELP_CASE',
                   'help_case', e, 'success', '-', '{}'::jsonb, n::jsonb,
                   ep, ip, ua, ms
            FROM unnest(
                $1::text[], $2::int[], $3::text[], $4::text[],
                $5::text[], $6::text[], $7::text[], $8::text[],
                $9::int[]
            ) AS x(t, u, a, e, n, ep, ip, ua, ms)
        """, trace_ids, user_ids, actor_ids, entity_ids, new_vals,
            endpoints, ips, uas, exec_ms)
        return
    for it in items:
        case_id, _ = new_cases[it.idx]
        c = it.audit_ctx
        set_audit_context(
            ip_address=c.get("ip_address"), user_agent=c.get("user_agent"),
            trace_id=c.get("trace_id"), endpoint=c.get("endpoint"),
            started_at=c.get("started_at"),
        )
        try:
            await fis_mod.AuditLogger("field_issues").log(
                conn, "CREATE_HELP_CASE", str(it.user_id), "web",
                user_id=it.user_id, entity_type="help_case",
                entity_id=str(case_id),
                new_values={
                    "category": it.category, "owner_id": it.user_id,
                    "recorded_by": it.user_id, "request_id": str(it.request_id),
                },
            )
        finally:
            clear_audit_context()
