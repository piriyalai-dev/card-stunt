"""Pilot field control projection: snapshot, members, paper records and staff SSE."""
import asyncio
import json
import time
from datetime import datetime
from typing import Literal, Optional
from uuid import UUID

import asyncpg
from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.encoders import jsonable_encoder
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field, StrictBool

from core.config import settings
from core.dependencies import get_current_user, get_db_pool
from core.exceptions import ForbiddenError, NotFoundError
from core.field_stream import hub as field_hub
from routers._common import ensure_user, map_err
from services import field_grants_service, field_issues_service, field_ready_service

router = APIRouter(prefix="/events", tags=["Field"])


class FieldMemberUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dispatch: UUID
    source: Literal["paper"]
    ready: Optional[StrictBool] = None
    exception_reason: Optional[str] = None
    expected_revision: int = Field(ge=0, strict=True)
    request_id: UUID


def _summary_payload(snap: dict) -> dict:
    return {
        "event_id": snap["event_id"],
        "state": snap["state"],
        "run": snap["run"],
        "dispatch": snap["dispatch"],
        "ordinal": snap["ordinal"],
        "run_revision": snap["run_revision"],
        "release": snap["release"],
        "collect": snap.get("collect"),
        "required": snap["required"],
        "ready": snap["ready"],
        "unready": snap["unready"],
        "cases": snap.get("cases"),
        "rev": snap["revision"],
        "as_of": snap["as_of"],
    }


@router.get("/{event_id}/field/snapshot")
async def field_snapshot(
    event_id: int, response: Response, run: Optional[UUID] = None,
    user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool),
):
    response.headers["Cache-Control"] = "private, no-store"
    uid = ensure_user(user_ctx)
    try:
        snap = await field_ready_service.get_snapshot(pool, uid, event_id, run_id=run)
        return _summary_payload(snap)
    except Exception as e:
        raise map_err(e)


@router.get("/{event_id}/field/map")
async def field_seat_map(
    event_id: int, response: Response,
    user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool),
):
    """Per-seat projection สำหรับผัง 3 ชั้น — ไม่มีชื่อ/รหัส (ใช้กับผู้คุม/ทีมเดิน)."""
    response.headers["Cache-Control"] = "private, no-store"
    uid = ensure_user(user_ctx)
    try:
        return await field_ready_service.get_seat_map(pool, uid, event_id)
    except Exception as e:
        raise map_err(e)


@router.get("/{event_id}/field/members")
async def field_members(
    event_id: int, response: Response, dispatch: Optional[UUID] = None,
    state: Optional[str] = None, cursor: Optional[str] = None, limit: int = 50,
    user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool),
):
    response.headers["Cache-Control"] = "private, no-store"
    uid = ensure_user(user_ctx)
    try:
        return await field_ready_service.get_members(
            pool, uid, event_id, dispatch_id=dispatch, state=state, cursor=cursor, limit=limit,
        )
    except Exception as e:
        raise map_err(e)


@router.put("/{event_id}/field/members/{assignment_id}")
async def field_member_update(
    event_id: int, assignment_id: UUID, req: FieldMemberUpdate, response: Response,
    user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool),
):
    response.headers["Cache-Control"] = "private, no-store"
    uid = ensure_user(user_ctx)
    try:
        return await field_ready_service.put_member(
            pool, uid, event_id, assignment_id,
            dispatch_id=req.dispatch, source=req.source, ready=req.ready,
            exception_reason=req.exception_reason,
            expected_revision=req.expected_revision, request_id=req.request_id,
        )
    except field_ready_service.ReadyConflict as e:
        raise HTTPException(status_code=409, detail={
            "code": "FIELD_READY_CONFLICT", "message": str(e),
            "current": jsonable_encoder(e.current),
        }) from e
    except Exception as e:
        raise map_err(e)


@router.get("/{event_id}/field/stream")
async def field_stream(
    event_id: int,
    user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool),
):
    """Staff SSE: initial snapshot + coalesced ready.summary (250 ms) after field dirty events."""
    uid = ensure_user(user_ctx)
    if field_hub.at_capacity(event_id):
        raise HTTPException(status_code=503, detail="เซิร์ฟเวอร์มีผู้รับสตรีมเต็มแล้ว")
    # Subscribe before reading the snapshot so dirty notifications cannot fall in the gap.
    try:
        queue = field_hub.subscribe(event_id)
    except Exception as e:
        raise HTTPException(status_code=503, detail="เซิร์ฟเวอร์มีผู้รับสตรีมเต็มแล้ว") from e
    try:
        initial = await field_ready_service.get_snapshot(pool, uid, event_id)
    except Exception as e:
        field_hub.unsubscribe(event_id, queue)
        raise map_err(e)

    async def event_gen():
        try:
            yield (
                "event: snapshot\ndata: "
                + json.dumps(_summary_payload(initial), ensure_ascii=False, default=str)
                + "\n\n"
            )
            dirty = False
            flush_at = 0.0
            next_keepalive = time.monotonic() + settings.STREAM_HEARTBEAT_SECONDS
            while True:
                now = time.monotonic()
                if dirty:
                    timeout = max(0.05, flush_at - now)
                else:
                    timeout = max(0.1, next_keepalive - now)
                try:
                    payload = await asyncio.wait_for(queue.get(), timeout=timeout)
                except asyncio.TimeoutError:
                    payload = None
                if payload is not None and payload.get("kind") == "field.dirty":
                    if not dirty:
                        dirty = True
                        flush_at = time.monotonic() + settings.FIELD_SUMMARY_FLUSH_SECONDS
                if payload is not None and payload.get("kind") == "issue.changed":
                    yield (
                        "event: issue.changed\ndata: "
                        + json.dumps({
                            "event_id": event_id,
                            "case": payload.get("case"),
                            "revision": payload.get("revision"),
                        }, ensure_ascii=False, default=str)
                        + "\n\n"
                    )
                now = time.monotonic()
                if dirty and now >= flush_at:
                    try:
                        snap = await field_ready_service.get_snapshot(pool, uid, event_id)
                    except ForbiddenError:
                        yield 'event: denied\ndata: {"reason":"forbidden"}\n\n'
                        return
                    except NotFoundError:
                        yield 'event: denied\ndata: {"reason":"not_found"}\n\n'
                        return
                    except Exception:  # noqa: BLE001 — keep stream alive; next dirty retries
                        yield ": flush-error\n\n"
                    else:
                        yield (
                            "event: ready.summary\ndata: "
                            + json.dumps(_summary_payload(snap), ensure_ascii=False, default=str)
                            + "\n\n"
                        )
                    dirty = False
                now = time.monotonic()
                if now >= next_keepalive:
                    yield ": keepalive\n\n"
                    next_keepalive = now + settings.STREAM_HEARTBEAT_SECONDS
        finally:
            field_hub.unsubscribe(event_id, queue)

    return StreamingResponse(
        event_gen(), media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )


class IssueProxyCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    category: Literal["lost", "torn", "no_page", "mismatch", "other", "no_access"]
    assignment_id: Optional[UUID] = None
    stand_id: Optional[int] = None
    row: Optional[int] = None
    col: Optional[int] = None
    viewed_stunt: Optional[int] = None
    request_id: UUID


class IssueTransitionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: Literal["claim", "transfer", "resolve", "cancel", "note"]
    expected_revision: int = Field(ge=0, strict=True)
    request_id: UUID
    assignee_id: Optional[int] = None
    reason: Optional[str] = None
    note: Optional[str] = None


def _issue_conflict(e: field_issues_service.IssueConflict) -> HTTPException:
    return HTTPException(status_code=409, detail={
        "code": "ISSUE_CONFLICT", "message": str(e), "current": jsonable_encoder(e.current),
    })


@router.post("/{event_id}/field/issues/proxy")
async def field_issue_proxy(event_id: int, req: IssueProxyCreate, response: Response,
                            user_ctx: dict = Depends(get_current_user),
                            pool: asyncpg.Pool = Depends(get_db_pool)):
    response.headers["Cache-Control"] = "private, no-store"
    uid = ensure_user(user_ctx)
    seat = None
    if req.stand_id is not None or req.row is not None or req.col is not None:
        if req.stand_id is None or req.row is None or req.col is None:
            raise HTTPException(status_code=422, detail="seat ต้องระบุ stand_id/row/col ครบทั้งสาม")
        seat = (req.stand_id, req.row, req.col)
    try:
        return await field_issues_service.create_proxy(
            pool, uid, event_id, category=req.category, assignment_id=req.assignment_id,
            seat=seat, viewed_stunt=req.viewed_stunt, request_id=req.request_id,
        )
    except field_issues_service.IssueConflict as e:
        raise _issue_conflict(e) from e
    except Exception as e:
        raise map_err(e)


@router.patch("/{event_id}/field/issues/{case_id}")
async def field_issue_transition(event_id: int, case_id: UUID, req: IssueTransitionRequest,
                                 response: Response, user_ctx: dict = Depends(get_current_user),
                                 pool: asyncpg.Pool = Depends(get_db_pool)):
    response.headers["Cache-Control"] = "private, no-store"
    uid = ensure_user(user_ctx)
    try:
        return await field_issues_service.transition(
            pool, uid, event_id, case_id, action=req.action,
            expected_revision=req.expected_revision, request_id=req.request_id,
            assignee_id=req.assignee_id, reason=req.reason, note=req.note,
        )
    except field_issues_service.IssueConflict as e:
        raise _issue_conflict(e) from e
    except Exception as e:
        raise map_err(e)


@router.get("/{event_id}/field/issues")
async def field_issues(event_id: int, response: Response, mine: bool = False,
                       cursor: Optional[str] = None, limit: int = 50,
                       user_ctx: dict = Depends(get_current_user),
                       pool: asyncpg.Pool = Depends(get_db_pool)):
    response.headers["Cache-Control"] = "private, no-store"
    uid = ensure_user(user_ctx)
    try:
        return await field_issues_service.list_issues(
            pool, uid, event_id, mine=mine, cursor=cursor, limit=limit,
        )
    except Exception as e:
        raise map_err(e)


# ── Pilot setup: enroll event + grant management (admin, B4) ─────────────

class FieldGrantCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_id: int = Field(gt=0)
    scope: str
    stand_id: Optional[int] = None
    zone_name: Optional[str] = None
    expires_at: Optional[datetime] = None


@router.post("/{event_id}/field/enroll")
async def field_enroll(event_id: int, response: Response,
                       user_ctx: dict = Depends(get_current_user),
                       pool: asyncpg.Pool = Depends(get_db_pool)):
    """เปิดใช้งานโหมดสนามนำร่องให้งาน (legacy → closed) — ต้องมี MANAGE_EVENTS."""
    response.headers["Cache-Control"] = "private, no-store"
    uid = ensure_user(user_ctx)
    try:
        return await field_grants_service.enroll_event(pool, uid, event_id)
    except Exception as e:
        raise map_err(e)


@router.get("/{event_id}/field/grants")
async def field_grants_list(event_id: int, response: Response,
                            user_ctx: dict = Depends(get_current_user),
                            pool: asyncpg.Pool = Depends(get_db_pool)):
    response.headers["Cache-Control"] = "private, no-store"
    uid = ensure_user(user_ctx)
    try:
        return {"items": await field_grants_service.list_grants(pool, uid, event_id)}
    except Exception as e:
        raise map_err(e)


@router.post("/{event_id}/field/grants")
async def field_grant_create(event_id: int, req: FieldGrantCreate, response: Response,
                             user_ctx: dict = Depends(get_current_user),
                             pool: asyncpg.Pool = Depends(get_db_pool)):
    response.headers["Cache-Control"] = "private, no-store"
    uid = ensure_user(user_ctx)
    try:
        return await field_grants_service.create_grant(
            pool, uid, event_id, user_id=req.user_id, scope=req.scope,
            stand_id=req.stand_id, zone_name=req.zone_name, expires_at=req.expires_at,
        )
    except Exception as e:
        raise map_err(e)


@router.delete("/{event_id}/field/grants/{grant_id}")
async def field_grant_revoke(event_id: int, grant_id: int, response: Response,
                             user_ctx: dict = Depends(get_current_user),
                             pool: asyncpg.Pool = Depends(get_db_pool)):
    response.headers["Cache-Control"] = "private, no-store"
    uid = ensure_user(user_ctx)
    try:
        return await field_grants_service.revoke_grant(pool, uid, event_id, grant_id)
    except Exception as e:
        raise map_err(e)
