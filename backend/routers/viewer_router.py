import asyncio
import json
import logging
import random
from datetime import datetime, timezone
from typing import Literal, Optional

import asyncpg
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.encoders import jsonable_encoder
from starlette.background import BackgroundTask
from fastapi.responses import StreamingResponse, Response, JSONResponse
from pydantic import BaseModel, ConfigDict, Field, StrictBool
from uuid import UUID

from core import presence
from core.config import settings
from core.dependencies import get_db_pool, get_current_user
from core.exceptions import ServiceUnavailableError
from core.live_state_cache import live_state_cache
from core.live_stream import hub
from core.field_stream import own_hub as field_own_hub
from models.presence_schemas import CueAckRequest, PresencePongRequest
from routers._common import map_err
from services import ops_log_service, attendance_service, field_issues_service, field_ready_service, viewer_service

router = APIRouter(prefix="/viewer", tags=["Viewer"])
logger = logging.getLogger("VIEWER_PRESENCE")


@router.get("/my-events")
async def my_events(user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    try:
        return await viewer_service.my_events(pool, user_ctx["user_id"])
    except Exception as e:
        raise map_err(e)


@router.get("/events/{slug}/my-seat")
async def my_seat(slug: str, request: Request, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    try:
        seat, published_version = await viewer_service.my_seat(pool, user_ctx["user_id"], slug)
    except Exception as e:
        raise map_err(e)
    etag = (
        f'W/"{slug}-v{published_version}-u{user_ctx["user_id"]}'
        f'-s{seat["stand_id"]}-{seat["row_index"]}-{seat["col_index"]}"'
    )
    headers = {"ETag": etag, "Cache-Control": "private, no-cache"}
    sampling = ops_log_service.viewer_sampling_enabled()
    if sampling:
        headers["X-Pixel-Ops-Render"] = "1"
    if request.headers.get("if-none-match") == etag:
        return Response(status_code=304, headers=headers)
    task = BackgroundTask(ops_log_service.record_viewer_sample, pool, "pixel.card.served",
                          ops_log_service.current_trace()) if sampling else None
    return JSONResponse(content=seat, headers=headers, background=task)


@router.post("/ops-card-rendered", status_code=204, response_class=Response)
async def card_rendered(request: Request, user_ctx: dict = Depends(get_current_user),
                        pool: asyncpg.Pool = Depends(get_db_pool)):
    # A viewer session supplies an observation with no body; no attendance state is touched.
    if user_ctx.get("user_id") is None:
        raise HTTPException(status_code=403, detail="Viewer session required")
    if not ops_log_service.viewer_sampling_enabled():
        raise HTTPException(status_code=404, detail="Viewer observation disabled")
    if request.headers.get("content-length", "0") == "0" and "transfer-encoding" not in request.headers:
        await ops_log_service.record_viewer_sample(pool, "pixel.card.rendered", ops_log_service.current_trace())
    return Response(status_code=204, headers={"Cache-Control": "no-store"})


@router.get("/events/{slug}/version")
async def version(slug: str, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    try:
        return await viewer_service.version(pool, user_ctx["user_id"], slug)
    except Exception as e:
        raise map_err(e)


def _sse(event: str | None, data: str) -> str:
    prefix = f"event: {event}\n" if event else ""
    return f"{prefix}data: {data}\n\n"


def _comment(name: str, payload: dict) -> str:
    """SSE comment frame — client เก่าข้ามบรรทัด ':' ได้; รูปแบบไม่ชนกับ event: live."""
    data = json.dumps(payload, ensure_ascii=False, default=str, separators=(",", ":"))
    return f": {name} {data}\n\n"


def _probe_payload(
    sid: str, session_ctx: dict, probe: dict, live: dict, interval_ms: int,
    threshold_mode: str = "normal",
) -> dict:
    ptoken = probe.get("ptoken")
    if not ptoken:
        exp = presence.now_ms() + settings.PRESENCE_TOKEN_TTL_SECONDS * 1000
        ptoken = presence.sign_token(
            sid, session_ctx["event_id"], session_ctx["user_id"], session_ctx["identity"], exp,
        )
        probe["ptoken_exp_ms"] = exp
    thresholds = presence.thresholds_for(interval_ms / 1000.0, threshold_mode)
    return {
        "sid": sid,
        "n": probe["n"],
        "issued_ms": probe["issued_ms"],
        "expires_ms": probe["expires_ms"],
        "ptoken": ptoken,
        "ptoken_exp_ms": probe.get("ptoken_exp_ms"),
        "interval_ms": interval_ms,
        "probe_interval_ms": thresholds["probe_interval_ms"],
        "warn_after_ms": thresholds["warn_after_ms"],
        "offline_after_ms": thresholds["offline_after_ms"],
        "live": live,
    }


def _effective_interval(interval: float, event_mode: str) -> float:
    if event_mode == "congested":
        return max(interval, settings.PRESENCE_CONGESTED_PING_SECONDS)
    return interval


async def _presence_session(sid: str, slug: str, ptoken: str | None) -> dict:
    """โหลด session + ตรวจ scoped token; raise HTTPException ที่เหมาะกับ endpoint."""
    try:
        sess = await presence.get_session(sid)
    except ServiceUnavailableError as e:
        raise HTTPException(status_code=503, detail=str(e)) from e
    if not sess or sess.get("slug") != slug:
        raise HTTPException(status_code=401, detail="invalid presence session")
    if not presence.verify_session_token(ptoken, sess):
        raise HTTPException(status_code=401, detail="invalid or expired presence token")
    return sess


# Streaming SSE response has no response model.
@router.get("/events/{slug}/live")
async def live(
    slug: str,
    request: Request,
    user_ctx: dict = Depends(get_current_user),
    pool: asyncpg.Pool = Depends(get_db_pool),
    watch_only: bool = False,
):
    """SSE live (auth'd) — snapshot/sync/probe + poke เมื่อ state เปลี่ยน.

    - snapshot/live คงสัญญาเดิม (เพิ่ม live_seq)
    - `: hello`, `: probe`, `: sync` เป็น comment frames → client เก่าข้ามได้
    - ฟีเจอร์ presence ถูกเปิดด้วย settings.PRESENCE_ENABLED (default False)
    """
    # Background subscriptions listen for lock changes without reporting readiness.
    presence_on = settings.PRESENCE_ENABLED and not watch_only
    session_ctx = None
    subject_key = None
    try:
        ctx = await viewer_service.live_presence_context(pool, user_ctx["user_id"], slug)
        event_id = int(ctx["event_id"])
        subject_key = ctx.get("subject_key")
        if presence_on:
            session_ctx = ctx
    except Exception as e:
        raise map_err(e)

    if hub.at_capacity(event_id):
        raise HTTPException(status_code=503, detail="เซิร์ฟเวอร์มีผู้รับสตรีมเต็มแล้ว")

    async def event_gen():
        queue = hub.subscribe(event_id)
        field_queue = None
        if subject_key is not None:
            try:
                # Subject-filtered at the hub so one ready/issue invalidation
                # wakes only this connection instead of all viewers on the event.
                field_queue = field_own_hub.subscribe(event_id, subject_key=subject_key)
            except Exception:  # noqa: BLE001 — field stream เต็มไม่ควรทำให้ live SSE หลักพัง
                field_queue = None
        sid: str | None = None
        session = None
        try:
            if presence_on and session_ctx is not None:
                try:
                    session = await presence.open_session(
                        event_id=event_id, slug=slug,
                        user_id=session_ctx["user_id"], identity=session_ctx["identity"],
                    )
                    sid = session["sid"]
                except ServiceUnavailableError:
                    logger.warning("presence เปิด session ไม่ได้ — stream ยังทำงาน", exc_info=True)
                    session = None

            state = await live_state_cache.get(
                pool, event_id, max_age=settings.LIVE_STATE_CACHE_TTL_SECONDS,
            )
            yield _sse("snapshot", json.dumps(state, ensure_ascii=False, default=str))

            if session is not None:
                interval_ms = max(1000, int(settings.PRESENCE_PING_SECONDS * 1000))
                thresholds = presence.thresholds_for(interval_ms / 1000.0, "normal")
                yield _comment("hello", {
                    "sid": sid,
                    "ptoken": session["ptoken"],
                    "ptoken_exp_ms": session["ptoken_exp_ms"],
                    "interval_ms": interval_ms,
                    "probe_interval_ms": thresholds["probe_interval_ms"],
                    "warn_after_ms": thresholds["warn_after_ms"],
                    "offline_after_ms": thresholds["offline_after_ms"],
                    "ack_enabled": bool(settings.LIVE_ACK_ENABLED),
                    "ack_min_interval_ms": settings.PRESENCE_ACK_MIN_INTERVAL_MS,
                    "sync_seconds": settings.PRESENCE_SYNC_SECONDS if settings.LIVE_SYNC_ENABLED else 0,
                })

            loop = asyncio.get_running_loop()
            interval = max(1.0, settings.PRESENCE_PING_SECONDS)
            max_defer = max(1.0, settings.PRESENCE_MAX_PROBE_DEFER_SECONDS)
            next_probe = loop.time() if session is not None else float("inf")
            probe_defer_until = next_probe + max_defer
            next_sync = (
                loop.time() + max(1.0, settings.PRESENCE_SYNC_SECONDS)
                if settings.LIVE_SYNC_ENABLED else float("inf")
            )
            next_keepalive = loop.time() + max(1.0, settings.STREAM_HEARTBEAT_SECONDS)
            # Re-check viewer/substitute access while the stream is open so a
            # revoked seat (owner paused, substitution cancelled, round closed)
            # cannot keep receiving live cues on an already-open connection.
            next_access_check = loop.time() + 10.0
            first_probe = True
            interval_ms = max(1000, int(interval * 1000))

            while True:
                now = loop.time()
                if now >= next_access_check:
                    next_access_check = now + 10.0
                    try:
                        await viewer_service.live_presence_context(
                            pool, user_ctx["user_id"], slug,
                        )
                    except Exception:  # noqa: BLE001 — access/DB failure closes the stream
                        break
                deadline = min(next_probe, next_sync, next_keepalive)
                timeout = max(0.1, deadline - now)
                payload = None
                field_payload = None
                tasks = [asyncio.ensure_future(queue.get())]
                if field_queue is not None:
                    tasks.append(asyncio.ensure_future(field_queue.get()))
                try:
                    done, pending = await asyncio.wait(
                        tasks, timeout=timeout, return_when=asyncio.FIRST_COMPLETED,
                    )
                except asyncio.CancelledError:
                    for t in tasks:
                        t.cancel()
                    raise
                for t in done:
                    if t is tasks[0]:
                        payload = t.result()
                    else:
                        field_payload = t.result()
                for t in pending:
                    t.cancel()
                for t in pending:
                    try:
                        await t
                    except BaseException:  # noqa: BLE001
                        pass

                if field_payload is not None and subject_key is not None \
                        and field_payload.get("kind") == "own.changed" \
                        and field_payload.get("subject_key") == subject_key:
                    own = {k: v for k, v in field_payload.items() if k not in ("kind", "subject_key")}
                    yield _sse("own.changed", json.dumps(own, ensure_ascii=False, default=str))

                if payload is not None:
                    live_state_cache.update(event_id, payload)
                    yield _sse("live", json.dumps(payload, ensure_ascii=False, default=str))
                    # live priority: เลื่อน probe ได้ แต่ห้ามเกิน defer_until (กัน starvation)
                    now = loop.time()
                    wanted = now + max(1.0, settings.PRESENCE_LIVE_PRIORITY_SECONDS)
                    if next_probe < wanted:
                        next_probe = min(wanted, probe_defer_until)

                now = loop.time()

                if session is not None and now >= next_probe:
                    event_mode = "normal"
                    if settings.PRESENCE_EVENT_CONGESTION:
                        try:
                            event_mode = await presence.event_state(event_id)
                        except ServiceUnavailableError:
                            logger.warning("event_state ล้มเหลว — ใช้ normal", exc_info=True)
                    effective = _effective_interval(interval, event_mode)
                    try:
                        # ใช้ max_age สั้นเท่า sync — probe ปกติพา authoritative state ที่กู้
                        # missed pub/sub ได้ภายในรอบเดียว
                        live = await live_state_cache.get(
                            pool, event_id, max_age=settings.LIVE_STATE_SYNC_TTL_SECONDS,
                        )
                    except Exception:  # noqa: BLE001 — DB ล่มยังส่ง probe ด้วย cache ล่าสุด
                        live = live_state_cache.peek(event_id)
                        logger.debug("probe live refresh ล้มเหลว — ใช้ cache", exc_info=True)
                    probe = None
                    if live is not None:
                        try:
                            # Redis restart recovery: สร้าง session เดิม (sid เดิม) กลับมาถ้าถูก evict
                            if session_ctx is not None:
                                await presence.ensure_session(session_ctx, sid)
                            probe = await presence.issue_probe(
                                sid or "", int(effective * 1000),
                                force=first_probe, event_id=event_id,
                            )
                        except ServiceUnavailableError:
                            logger.warning("presence probe ล้มเหลว — ข้ามรอบนี้", exc_info=True)
                        first_probe = False
                        if isinstance(probe, dict) and probe.get("ok") is False:
                            # token bucket หมด — ส่ง sync/keepalive แทน (ไม่เร่งโหลดทั้งงาน)
                            pulse_pending = bool(probe.get("pulse"))
                            if settings.LIVE_SYNC_ENABLED:
                                yield _comment("sync", {"live": live})
                            else:
                                yield ": keepalive\n\n"
                            wait = 1.0 if pulse_pending else effective
                            next_probe = now + wait * random.uniform(0.8, 1.2)
                        elif probe is not None and session_ctx is not None:
                            threshold_mode = (
                                "hidden" if probe.get("hidden")
                                else "congested" if event_mode == "congested"
                                else "degraded" if probe.get("degraded")
                                else "normal"
                            )
                            probe_interval = _effective_interval(
                                float(probe.get("interval_ms") or effective * 1000) / 1000.0,
                                event_mode,
                            )
                            yield _comment("probe", _probe_payload(
                                sid or "", session_ctx, probe, live,
                                int(probe_interval * 1000),
                                threshold_mode,
                            ))
                            interval = max(1.0, float(probe.get("interval_ms") or effective * 1000) / 1000.0)
                            next_probe = now + _effective_interval(
                                interval, event_mode,
                            ) * random.uniform(0.8, 1.2)
                        else:
                            next_probe = now + effective * random.uniform(0.8, 1.2)
                    else:
                        next_probe = now + effective * random.uniform(0.8, 1.2)
                    probe_defer_until = next_probe + max_defer

                if settings.LIVE_SYNC_ENABLED and now >= next_sync:
                    sync_live = live_state_cache.peek(event_id)
                    try:
                        sync_live = await live_state_cache.get(
                            pool, event_id, max_age=settings.LIVE_STATE_SYNC_TTL_SECONDS,
                        )
                    except Exception:  # noqa: BLE001 — ใช้ cache ล่าสุดถ้า DB ล่ม
                        logger.debug("sync refresh ล้มเหลว — ใช้ cache", exc_info=True)
                    if sync_live:
                        yield _comment("sync", {"live": sync_live})
                    next_sync = now + max(1.0, settings.PRESENCE_SYNC_SECONDS)

                if now >= next_keepalive:
                    yield ": keepalive\n\n"
                    next_keepalive = now + max(1.0, settings.STREAM_HEARTBEAT_SECONDS)
        finally:
            hub.unsubscribe(event_id, queue)
            if field_queue is not None:
                field_own_hub.unsubscribe(event_id, field_queue)
            if sid:
                try:
                    await presence.close_session(sid)
                except Exception:  # noqa: BLE001
                    logger.debug("presence ปิด session ไม่สำเร็จ", exc_info=True)

    return StreamingResponse(
        event_gen(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )


@router.post("/events/{slug}/presence/pong", status_code=204)
async def presence_pong(
    slug: str, req: PresencePongRequest, pool: asyncpg.Pool = Depends(get_db_pool),
):
    """ACK ของ server-issued probe (HTTP) — วัด RTT ด้วย server issued time เท่านั้น."""
    if not settings.PRESENCE_ENABLED:
        raise HTTPException(status_code=404, detail="presence disabled")
    sess = await _presence_session(req.sid, slug, req.ptoken)
    observed_at = datetime.now(timezone.utc)
    try:
        result = await presence.record_pong(
            req.sid, req.n, visibility=req.visibility, mode=req.mode, cache_ok=req.cache_ok,
            now=int(observed_at.timestamp() * 1000),
            event_id=int(sess["event_id"]), identity=sess["identity"],
        )
    except ServiceUnavailableError as e:
        raise HTTPException(status_code=503, detail=str(e)) from e
    if not result.get("ok"):
        raise HTTPException(status_code=409, detail=result.get("reason") or "probe not valid")
    try:
        async with pool.acquire(timeout=1.0) as conn:
            await attendance_service.record_viewer_activity(
                conn, int(sess["event_id"]), sess["identity"], int(sess["user_id"]),
                observed_at, probe=result, visibility=req.visibility, cache_ok=req.cache_ok,
            )
    except (asyncpg.PostgresError, TimeoutError):
        logger.exception("Attendance connection unavailable for event %s", sess["event_id"])
    return Response(status_code=204)


@router.post("/events/{slug}/cue-ack", status_code=204)
async def cue_ack(
    slug: str,
    req: CueAckRequest,
    pool: asyncpg.Pool = Depends(get_db_pool),
):
    """นักเรียนยืนยันว่าแสดงฉาก seq ไหน — แยก historical (applied_seq) จาก currently displayed."""
    if not settings.LIVE_ACK_ENABLED:
        raise HTTPException(status_code=404, detail="ack disabled")
    sess = await _presence_session(req.sid, slug, req.ptoken)
    if settings.PRESENCE_EVENT_CONGESTION:
        try:
            allowed = await presence.consume_ack_budget(int(sess["event_id"]))
        except ServiceUnavailableError as e:
            raise HTTPException(status_code=503, detail=str(e)) from e
        if not allowed:
            # ไม่บันทึก = ไม่ตอบ 204; client เก็บ pending ACK ไว้ retry
            raise HTTPException(
                status_code=429, detail="ACK budget exhausted",
                headers={"Retry-After": "1"},
            )

    async def _live_state(max_age: float) -> dict:
        try:
            return await live_state_cache.get(
                pool, int(sess["event_id"]), max_age=max_age,
            )
        except Exception as e:  # noqa: BLE001
            raise HTTPException(status_code=503, detail="live state unavailable") from e

    live = await _live_state(settings.LIVE_STATE_SYNC_TTL_SECONDS)
    live_seq = int(live.get("live_seq", 0))
    current_stunt = live.get("current_stunt_id")

    # cue ใหม่อาจยังไม่ทัน cache (pub/sub latency) — refresh 1 ครั้งก่อนตัดสิน
    if req.received_seq > live_seq:
        live = await _live_state(0)
        live_seq = int(live.get("live_seq", 0))
        current_stunt = live.get("current_stunt_id")

    if req.received_seq > live_seq:
        raise HTTPException(status_code=409, detail="received_seq ahead of authoritative live state")
    if req.applied_seq > req.received_seq:
        raise HTTPException(status_code=422, detail="applied_seq must be <= received_seq")
    if req.received_seq == live_seq and current_stunt is not None:
        if req.stunt_id is None or int(req.stunt_id) != int(current_stunt):
            raise HTTPException(status_code=409, detail="stunt_id does not match current live cue")
    if req.applied and req.applied_seq == live_seq and current_stunt is not None:
        if req.stunt_id is None or int(req.stunt_id) != int(current_stunt):
            raise HTTPException(status_code=409, detail="applied stunt does not match current live cue")

    try:
        result = await presence.record_cue_ack(
            req.sid, received_seq=req.received_seq, applied_seq=req.applied_seq,
            stunt_id=req.stunt_id, applied=req.applied, mode=req.mode, cache_ok=req.cache_ok,
            event_id=int(sess["event_id"]), identity=sess["identity"],
        )
    except ServiceUnavailableError as e:
        raise HTTPException(status_code=503, detail=str(e)) from e
    if not result.get("ok"):
        raise HTTPException(status_code=409, detail=result.get("reason") or "ack not recorded")
    return Response(status_code=204)


class FieldReadyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dispatch: UUID
    assignment: UUID
    release: UUID
    ready: StrictBool
    expected_revision: int = Field(ge=0, strict=True)
    request_id: UUID


@router.get("/events/{slug}/field/self")
async def field_self(slug: str, response: Response, user_ctx: dict = Depends(get_current_user),
                     pool: asyncpg.Pool = Depends(get_db_pool)):
    response.headers["Cache-Control"] = "private, no-store"
    try:
        return await field_ready_service.get_self(pool, user_ctx["user_id"], slug)
    except Exception as e:
        raise map_err(e)


@router.put("/events/{slug}/field/ready")
async def field_ready(slug: str, req: FieldReadyRequest, response: Response,
                      user_ctx: dict = Depends(get_current_user),
                      pool: asyncpg.Pool = Depends(get_db_pool)):
    response.headers["Cache-Control"] = "private, no-store"
    try:
        return await field_ready_service.put_self(
            pool, user_ctx["user_id"], slug,
            dispatch_id=req.dispatch, assignment_id=req.assignment,
            release_id=req.release, ready=req.ready,
            expected_revision=req.expected_revision, request_id=req.request_id,
        )
    except field_ready_service.ReadyConflict as e:
        raise HTTPException(status_code=409, detail={
            "code": "FIELD_READY_CONFLICT", "message": str(e),
            "current": jsonable_encoder(e.current),
        }) from e
    except Exception as e:
        raise map_err(e)


class IssueCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    category: Literal["lost", "torn", "no_page", "mismatch", "other", "no_access"]
    viewed_stunt: Optional[int] = None
    request_id: UUID


class IssueTransitionOwner(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: Literal["cancel", "note"]
    expected_revision: int = Field(ge=0, strict=True)
    request_id: UUID
    reason: Optional[str] = None
    note: Optional[str] = None


@router.post("/events/{slug}/field/issues")
async def viewer_issue_create(slug: str, req: IssueCreate, response: Response,
                              user_ctx: dict = Depends(get_current_user),
                              pool: asyncpg.Pool = Depends(get_db_pool)):
    response.headers["Cache-Control"] = "private, no-store"
    try:
        return await field_issues_service.create_self(
            pool, user_ctx["user_id"], slug, category=req.category,
            viewed_stunt=req.viewed_stunt, request_id=req.request_id,
        )
    except field_issues_service.IssueConflict as e:
        raise HTTPException(status_code=409, detail={
            "code": "ISSUE_CONFLICT", "message": str(e), "current": jsonable_encoder(e.current),
        }) from e
    except Exception as e:
        raise map_err(e)


@router.patch("/events/{slug}/field/issues/{case_id}")
async def viewer_issue_transition(slug: str, case_id: UUID, req: IssueTransitionOwner,
                                  response: Response, user_ctx: dict = Depends(get_current_user),
                                  pool: asyncpg.Pool = Depends(get_db_pool)):
    response.headers["Cache-Control"] = "private, no-store"
    try:
        return await field_issues_service.transition_owner(
            pool, user_ctx["user_id"], slug, case_id, action=req.action,
            expected_revision=req.expected_revision, request_id=req.request_id,
            reason=req.reason, note=req.note,
        )
    except field_issues_service.IssueConflict as e:
        raise HTTPException(status_code=409, detail={
            "code": "ISSUE_CONFLICT", "message": str(e), "current": jsonable_encoder(e.current),
        }) from e
    except Exception as e:
        raise map_err(e)


@router.get("/events/{slug}/field/issues")
async def viewer_issue_list(slug: str, response: Response,
                            user_ctx: dict = Depends(get_current_user),
                            pool: asyncpg.Pool = Depends(get_db_pool)):
    response.headers["Cache-Control"] = "private, no-store"
    try:
        return await field_issues_service.list_own_issues(pool, user_ctx["user_id"], slug)
    except Exception as e:
        raise map_err(e)
