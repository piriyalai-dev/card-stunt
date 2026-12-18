import asyncpg
from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile, HTTPException
from fastapi.encoders import jsonable_encoder
from pydantic import BaseModel, Field, model_validator

from core.dependencies import get_current_user, get_db_pool
from core.exceptions import SeatConflictError, SeatStateConflictError
from models.event_schemas import (
    EventCreate, EventUpdate, EventOut, DuplicateRequest, PublishReview,
    PublishReleaseRequest, PublishReleaseResult,
)
from models.stand_schemas import StandCreate, StandUpdate, StandOut
from models.palette_schemas import PaletteCreate, PaletteOut
from models.public_schemas import AdminSeatViewOut
from models.stunt_schemas import StuntCopyRequest, StuntCreate, StuntOut, ReorderRequest
from models.roster_schemas import RosterCreate, RosterOut
from models.export_schemas import ExportCreate, ExportOut
from services import events_service, stands_service, palettes_service, stunts_service, rosters_service, exports_service, viewer_service
from routers._common import map_err, ensure_user, require_event_view

router = APIRouter(prefix="/events", tags=["Events"])


class SeatAssignRequest(BaseModel):
    pirivoice_user_id: int = Field(..., description="pirivoice_user_id ของนักเรียน")
    conflict_mode: str = Field("reject", pattern="^(reject|move|swap)$")
    note: str | None = None
    expected_occupant_roster_id: int | None = Field(
        None, ge=1, description="id ของ roster ที่คาดว่าจะอยู่ที่นั่งเป้าหมาย (null = คาดว่าว่าง)"
    )
    expected_version: int | None = Field(
        None, ge=0, description="events.version ที่ผู้ใช้เห็นก่อนยืนยัน"
    )

    @model_validator(mode="after")
    def _require_expected_state_for_conflicts(self):
        if self.conflict_mode in ("move", "swap"):
            if self.expected_version is None:
                raise ValueError("ต้องระบุ expected_version สำหรับ conflict_mode นี้")
            if "expected_occupant_roster_id" not in self.model_fields_set:
                raise ValueError("ต้องระบุ expected_occupant_roster_id (null หากที่นั่งว่าง)")
        return self


@router.get("", response_model=list[EventOut])
async def list_events(user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    try:
        return await events_service.list_events(pool, uid)
    except Exception as e:
        raise map_err(e)


@router.get("/{event_id}", response_model=EventOut)
async def get_event(event_id: int, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    await require_event_view(pool, uid, event_id, "VIEW_EVENTS")
    try:
        return await events_service.get_event(pool, event_id)
    except Exception as e:
        raise map_err(e)


@router.post("", response_model=EventOut)
async def create_event(req: EventCreate, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    try:
        return await events_service.create_event(pool, uid, req.model_dump())
    except Exception as e:
        raise map_err(e)


@router.patch("/{event_id}", response_model=EventOut)
async def update_event(event_id: int, req: EventUpdate, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    try:
        return await events_service.update_event(pool, uid, event_id, req.model_dump(exclude_unset=True))
    except Exception as e:
        raise map_err(e)


@router.delete("/{event_id}", response_model=dict)
async def delete_event(event_id: int, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    try:
        await events_service.delete_event(pool, uid, event_id)
        return {"status": "ok"}
    except Exception as e:
        raise map_err(e)


@router.post("/{event_id}/duplicate", response_model=EventOut)
async def duplicate_event(event_id: int, req: DuplicateRequest, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    try:
        return await events_service.duplicate_event(pool, uid, event_id, req.model_dump())
    except Exception as e:
        raise map_err(e)


@router.get("/{event_id}/publish-review", response_model=PublishReview)
async def review_publish(
    event_id: int, response: Response, user_ctx: dict = Depends(get_current_user),
    pool: asyncpg.Pool = Depends(get_db_pool),
) -> dict:
    uid = ensure_user(user_ctx)
    response.headers["Cache-Control"] = "private, no-store"
    try:
        return await events_service.review_publish(pool, uid, event_id)
    except Exception as e:
        raise map_err(e)


@router.post("/{event_id}/publish", response_model=EventOut)
async def publish_event(event_id: int, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    try:
        return await events_service.publish_event(pool, uid, event_id)
    except Exception as e:
        raise map_err(e)


@router.post("/{event_id}/releases", response_model=PublishReleaseResult)
async def publish_release(
    event_id: int, req: PublishReleaseRequest, user_ctx: dict = Depends(get_current_user),
    pool: asyncpg.Pool = Depends(get_db_pool),
):
    uid = ensure_user(user_ctx)
    try:
        return await events_service.publish_release(
            pool, uid, event_id,
            request_id=req.request_id,
            expected_review_revision=req.expected_review_revision,
        )
    except events_service.ReleaseConflict as e:
        raise HTTPException(status_code=409, detail={
            "code": "RELEASE_CHANGED", "message": str(e),
            "current": jsonable_encoder(e.current),
        }) from e
    except Exception as e:
        raise map_err(e)


# ── stands (nested ใต้ event) ──────────────────────────────────────

@router.get("/{event_id}/stands", response_model=list[StandOut])
async def list_stands(event_id: int, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    await require_event_view(pool, uid, event_id, "VIEW_EVENTS")
    return await stands_service.list_stands(pool, event_id)


@router.post("/{event_id}/stands", response_model=StandOut)
async def create_stand(event_id: int, req: StandCreate, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    try:
        return await stands_service.create_stand(pool, uid, event_id, req.model_dump())
    except Exception as e:
        raise map_err(e)


@router.patch("/{event_id}/stands/{stand_id}", response_model=StandOut)
async def update_stand(event_id: int, stand_id: int, req: StandUpdate, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    try:
        return await stands_service.update_stand(pool, uid, stand_id, req.model_dump(exclude_unset=True))
    except Exception as e:
        raise map_err(e)


# ── palettes (nested ใต้ event) ────────────────────────────────────

@router.get("/{event_id}/palettes", response_model=list[PaletteOut])
async def list_palettes(event_id: int, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    await require_event_view(pool, uid, event_id, "VIEW_STUNTS")
    return await palettes_service.list_palettes(pool, event_id)


@router.post("/{event_id}/palettes", response_model=PaletteOut)
async def create_palette(event_id: int, req: PaletteCreate, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    try:
        return await palettes_service.create_palette(pool, uid, event_id, req.model_dump())
    except Exception as e:
        raise map_err(e)


# ── stunts (nested ใต้ event) ──────────────────────────────────────

@router.get("/{event_id}/stunts", response_model=list[StuntOut])
async def list_stunts(event_id: int, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    try:
        return await stunts_service.list_stunts(pool, event_id, actor_id=uid)
    except Exception as e:
        raise map_err(e)


@router.post("/{event_id}/stunts", response_model=StuntOut)
async def create_stunt(event_id: int, req: StuntCreate, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    try:
        return await stunts_service.create_stunt(pool, uid, event_id, req.model_dump())
    except Exception as e:
        raise map_err(e)


@router.post("/{event_id}/stunts/copy", response_model=StuntOut, status_code=201)
async def copy_stunt(
    event_id: int, req: StuntCopyRequest,
    user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool),
):
    uid = ensure_user(user_ctx)
    try:
        return await stunts_service.copy_stunt(pool, uid, event_id, **req.model_dump())
    except Exception as e:
        raise map_err(e)


@router.patch("/{event_id}/stunts/reorder", response_model=dict)
async def reorder_stunts(event_id: int, req: ReorderRequest, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    try:
        await stunts_service.reorder_stunts(pool, uid, event_id, req.order)
        return {"status": "ok"}
    except Exception as e:
        raise map_err(e)


# ── rosters (nested ใต้ event) ─────────────────────────────────────

@router.get("/{event_id}/rosters", response_model=list[RosterOut])
async def list_rosters(event_id: int, stand_id: int | None = None, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    try:
        return await rosters_service.list_rosters(pool, event_id, stand_id, actor_id=uid)
    except Exception as e:
        raise map_err(e)


@router.post("/{event_id}/rosters", response_model=RosterOut)
async def create_roster(event_id: int, req: RosterCreate, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    try:
        return await rosters_service.create_roster(pool, uid, event_id, req.model_dump())
    except Exception as e:
        raise map_err(e)


@router.post("/{event_id}/rosters/import", response_model=dict)
async def import_roster(event_id: int, stand_id: int = Form(...), file: UploadFile = File(...),
                        user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    content = await file.read()
    try:
        return await rosters_service.import_roster(pool, uid, event_id, stand_id, content, file.filename or "roster.csv")
    except Exception as e:
        raise map_err(e)


# ── Staff Row Seat Manager (จัดที่นั่งรายแถว) ───────────────────────

@router.get("/{event_id}/stands/{stand_id}/rows-summary")
async def rows_summary(event_id: int, stand_id: int, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    try:
        return await rosters_service.rows_summary(pool, uid, event_id, stand_id)
    except Exception as e:
        raise map_err(e)


@router.get("/{event_id}/stands/{stand_id}/rows/{row_index}")
async def row_seats(event_id: int, stand_id: int, row_index: int, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    try:
        return await rosters_service.row_seats(pool, uid, event_id, stand_id, row_index)
    except Exception as e:
        raise map_err(e)


# ── Staff Column Seat Manager (จัดที่นั่งรายหลัก) ─────────────────────

@router.get("/{event_id}/stands/{stand_id}/cols-summary")
async def cols_summary(event_id: int, stand_id: int, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    try:
        return await rosters_service.cols_summary(pool, uid, event_id, stand_id)
    except Exception as e:
        raise map_err(e)


@router.get("/{event_id}/stands/{stand_id}/cols/{col_index}")
async def col_seats(event_id: int, stand_id: int, col_index: int, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    try:
        return await rosters_service.col_seats(pool, uid, event_id, stand_id, col_index)
    except Exception as e:
        raise map_err(e)


@router.put("/{event_id}/stands/{stand_id}/seats/{row_index}/{col_index}")
async def assign_seat(event_id: int, stand_id: int, row_index: int, col_index: int, req: SeatAssignRequest,
                      user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    try:
        return await rosters_service.assign_seat(
            pool, uid, event_id, stand_id, row_index, col_index,
            req.pirivoice_user_id, req.conflict_mode, req.note,
            expected_occupant_roster_id=req.expected_occupant_roster_id,
            expected_version=req.expected_version,
            expected_occupant_provided="expected_occupant_roster_id" in req.model_fields_set,
        )
    except SeatConflictError as e:
        raise HTTPException(status_code=409, detail={"code": "STUDENT_ALREADY_ASSIGNED", "conflict_seat": e.conflict_seat})
    except SeatStateConflictError as e:
        raise HTTPException(status_code=409, detail={"code": "SEAT_STATE_CHANGED", "message": e.message, "current": e.current})
    except Exception as e:
        raise map_err(e)


@router.delete("/{event_id}/stands/{stand_id}/seats/{row_index}/{col_index}", response_model=dict)
async def unassign_seat(event_id: int, stand_id: int, row_index: int, col_index: int,
                        expected_occupant_roster_id: int = Query(..., ge=1),
                        expected_version: int = Query(..., ge=0),
                        user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    try:
        await rosters_service.unassign_seat(
            pool, uid, event_id, stand_id, row_index, col_index,
            expected_occupant_roster_id=expected_occupant_roster_id,
            expected_version=expected_version,
        )
        return {"status": "ok"}
    except SeatStateConflictError as e:
        raise HTTPException(status_code=409, detail={"code": "SEAT_STATE_CHANGED", "message": e.message, "current": e.current})
    except Exception as e:
        raise map_err(e)


@router.get("/{event_id}/stands/{stand_id}/seats/{row_index}/{col_index}/viewer", response_model=AdminSeatViewOut)
async def admin_seat_viewer(
    event_id: int,
    stand_id: int,
    row_index: int,
    col_index: int,
    include_unpublished: bool = False,
    user_ctx: dict = Depends(get_current_user),
    pool: asyncpg.Pool = Depends(get_db_pool),
):
    uid = ensure_user(user_ctx)
    try:
        return await viewer_service.admin_seat_view(
            pool, uid, event_id, stand_id, row_index, col_index,
            include_unpublished=include_unpublished,
        )
    except Exception as e:
        raise map_err(e)


# ── exports (nested ใต้ event) ─────────────────────────────────────

@router.get("/{event_id}/exports", response_model=list[ExportOut])
async def list_exports(event_id: int, limit: int = 100,
                       user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    try:
        return await exports_service.list_exports(pool, uid, event_id, limit)
    except Exception as e:
        raise map_err(e)


@router.post("/{event_id}/exports", response_model=ExportOut)
async def create_export(event_id: int, req: ExportCreate, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    try:
        return await exports_service.create_export(pool, uid, event_id, req.model_dump())
    except Exception as e:
        raise map_err(e)
