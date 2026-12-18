from typing import Annotated, Literal, Optional, Union
from uuid import UUID

import asyncpg
from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.encoders import jsonable_encoder
from pydantic import BaseModel, ConfigDict, Field, StrictBool

from core.dependencies import get_current_user, get_db_pool
from models.event_schemas import FieldGuardStatus
from services import field_dispatch_service, field_runs_service, live_service
from routers._common import map_err, ensure_user

router = APIRouter(prefix="/events", tags=["Live"])


class AdvanceRequest(BaseModel):
    action: str = Field(..., pattern="^(next|prev|goto)$")
    stunt_id: Optional[int] = None
    # Pilot guarded dispatch contract — legacy clients omit these and are rejected on pilot events.
    request_id: Optional[UUID] = None
    expected_dispatch: Optional[UUID] = None
    expected_seq: Optional[int] = None
    queue_rev: Optional[int] = None
    release: Optional[UUID] = None
    release_id: Optional[UUID] = None
    target: Optional[int] = None
    restart: StrictBool = False


class ViewerLockRequest(BaseModel):
    locked: StrictBool


class LiveControlResponse(BaseModel):
    event_id: int
    slug: str
    current_stunt_id: int | None
    current_index: int | None
    total: int
    published_version: int
    is_active: bool
    viewer_locked: bool
    live_seq: int
    stunt_ids: list[int]
    field_state: str = "legacy"
    run: str | None = None
    dispatch: str | None = None
    run_revision: int | None = None
    release: str | None = None
    ordinal: int | None = None
    next: int | None = None
    replayed: bool = False


@router.get("/{event_id}/live", response_model=LiveControlResponse)
async def get_live(event_id: int, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    try:
        return await live_service.get_live_state_for_control(pool, uid, event_id)
    except Exception as e:
        raise map_err(e)


@router.post("/{event_id}/live/advance", response_model=LiveControlResponse)
async def advance(event_id: int, req: AdvanceRequest, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    try:
        return await live_service.advance(
            pool, uid, event_id, req.action, req.stunt_id,
            request_id=req.request_id,
            expected_dispatch=req.expected_dispatch,
            expected_dispatch_provided="expected_dispatch" in req.model_fields_set,
            expected_seq=req.expected_seq,
            queue_rev=req.queue_rev,
            release_id=req.release or req.release_id,
            target=req.target,
            restart=req.restart,
        )
    except field_dispatch_service.FieldAdvanceConflict as e:
        raise HTTPException(status_code=409, detail={
            "code": "FIELD_ADVANCE_CONFLICT", "message": str(e), "current": jsonable_encoder(e.current),
        }) from e
    except Exception as e:
        raise map_err(e)


@router.put("/{event_id}/live/viewer-lock", response_model=LiveControlResponse)
async def set_viewer_lock(
    event_id: int, req: ViewerLockRequest,
    user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool),
):
    uid = ensure_user(user_ctx)
    try:
        return await live_service.set_viewer_lock(pool, uid, event_id, req.locked)
    except Exception as e:
        raise map_err(e)


class FieldRunCommand(BaseModel):
    model_config = ConfigDict(extra="forbid")

    request_id: UUID
    expected_revision: int = Field(ge=0, strict=True)
    # Optional on start: legacy events auto-create the release manifest.
    release_id: Optional[UUID] = None
    queue_revision: int = Field(ge=0, strict=True)
    # Intake flags set at run start (help defaults off = ปิดโดยปริยาย).
    collect: StrictBool = True
    help: StrictBool = False


class EndFieldRun(FieldRunCommand):
    action: Literal["end"]


class ConfigureFieldRun(FieldRunCommand):
    action: Literal["configure"]
    collect: StrictBool
    help: StrictBool


RunPatch = Annotated[Union[EndFieldRun, ConfigureFieldRun], Field(discriminator="action")]


class FieldRunState(BaseModel):
    event_id: int
    state: Literal["legacy", "unknown", "open", "closed"]
    revision: int
    run_id: UUID | None
    conductor_id: int | None
    release_id: UUID | None
    queue_revision: int
    published_version: int
    collect: bool = False
    help_enabled: bool = False


@router.get("/{event_id}/field/runs/current", response_model=FieldRunState)
async def current_field_run(event_id: int, response: Response, user_ctx: dict = Depends(get_current_user),
                            pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    response.headers["Cache-Control"] = "private, no-store"
    try:
        return await field_runs_service.get_state(pool, uid, event_id)
    except Exception as e:
        raise map_err(e)


@router.get("/{event_id}/field/status", response_model=FieldGuardStatus)
async def field_status(event_id: int, response: Response, user_ctx: dict = Depends(get_current_user),
                       pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    response.headers["Cache-Control"] = "private, no-store"
    try:
        return await field_runs_service.get_status(pool, uid, event_id)
    except Exception as e:
        raise map_err(e)


async def _transition(pool, uid, event_id, req, run_id=None):
    kwargs = req.model_dump(exclude={"action"})
    help_enabled = kwargs.pop("help", False)
    if getattr(req, "action", None) == "configure":
        kwargs["help_enabled"] = help_enabled
        fn = field_runs_service.configure
    else:
        kwargs["help_enabled"] = help_enabled
        fn = field_runs_service.transition
    try:
        return await fn(pool, uid, event_id, run_id=run_id, **kwargs)
    except field_runs_service.FieldRunConflict as e:
        raise HTTPException(status_code=409, detail={
            "code": "FIELD_RUN_CHANGED", "message": str(e), "current": jsonable_encoder(e.current),
        }) from e
    except Exception as e:
        raise map_err(e)


@router.post("/{event_id}/field/runs", response_model=FieldRunState)
async def start_field_run(event_id: int, req: FieldRunCommand, user_ctx: dict = Depends(get_current_user),
                          pool: asyncpg.Pool = Depends(get_db_pool)):
    return await _transition(pool, ensure_user(user_ctx), event_id, req)


@router.patch("/{event_id}/field/runs/{run_id}", response_model=FieldRunState)
async def patch_field_run(event_id: int, run_id: UUID, req: RunPatch,
                          user_ctx: dict = Depends(get_current_user),
                          pool: asyncpg.Pool = Depends(get_db_pool)):
    return await _transition(pool, ensure_user(user_ctx), event_id, req, run_id)
