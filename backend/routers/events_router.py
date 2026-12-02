import asyncpg
from fastapi import APIRouter, Depends, File, Form, UploadFile, HTTPException
from pydantic import BaseModel, Field

from core.dependencies import get_current_user, get_db_pool
from core.exceptions import SeatConflictError
from models.event_schemas import EventCreate, EventUpdate, EventOut, DuplicateRequest
from models.stand_schemas import StandCreate, StandUpdate, StandOut
from models.palette_schemas import PaletteCreate, PaletteOut
from models.stunt_schemas import StuntCreate, StuntOut, ReorderRequest
from models.section_schemas import SectionCreate, SectionOut, SectionReorderRequest, CheeringLiveUpdate
from models.prop_schemas import PropCreate, PropOut, PropReorderRequest
from models.action_schemas import ActionCreate, ActionOut, ActionReorderRequest
from models.roster_schemas import RosterCreate, RosterOut
from models.export_schemas import ExportCreate, ExportOut
from services import events_service, stands_service, palettes_service, stunts_service, rosters_service, exports_service, sections_service, props_service, actions_service, analytics_service, cheering_live_service
from routers._common import map_err, ensure_user, require_event_view

router = APIRouter(prefix="/events", tags=["Events"])


class SeatAssignRequest(BaseModel):
    pirivoice_user_id: int = Field(..., description="pirivoice_user_id ของนักเรียน")
    conflict_mode: str = Field("reject", pattern="^(reject|move|swap)$")
    note: str | None = None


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


@router.post("/{event_id}/publish", response_model=EventOut)
async def publish_event(event_id: int, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    try:
        return await events_service.publish_event(pool, uid, event_id)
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
    await require_event_view(pool, uid, event_id, "VIEW_STUNTS")
    return await stunts_service.list_stunts(pool, event_id)


@router.post("/{event_id}/stunts", response_model=StuntOut)
async def create_stunt(event_id: int, req: StuntCreate, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    try:
        return await stunts_service.create_stunt(pool, uid, event_id, req.model_dump())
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


# ── sections (nested ใต้ event — โหมด cheering) ─────────────────────

@router.get("/{event_id}/sections", response_model=list[SectionOut])
async def list_sections(event_id: int, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    await require_event_view(pool, uid, event_id, "VIEW_STUNTS")
    return await sections_service.list_sections(pool, event_id)


@router.post("/{event_id}/sections", response_model=SectionOut)
async def create_section(event_id: int, req: SectionCreate, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    try:
        return await sections_service.create_section(pool, uid, event_id, req.model_dump())
    except Exception as e:
        raise map_err(e)


@router.patch("/{event_id}/sections/reorder", response_model=dict)
async def reorder_sections(event_id: int, req: SectionReorderRequest, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    try:
        await sections_service.reorder_sections(pool, uid, event_id, req.order)
        return {"status": "ok"}
    except Exception as e:
        raise map_err(e)


# ── cheering live (คุมซ้อมเรียลไทม์) ───────────────────────────────

@router.post("/{event_id}/cheering-live")
async def set_cheering_live(event_id: int, req: CheeringLiveUpdate, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    try:
        return await cheering_live_service.set_state(
            pool, uid, event_id, req.section_id, req.frame_index, req.is_active,
        )
    except Exception as e:
        raise map_err(e)


@router.get("/{event_id}/cheering-live")
async def get_cheering_live(event_id: int, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    await require_event_view(pool, uid, event_id, "VIEW_STUNTS")
    try:
        return await cheering_live_service.get_state_for_event(pool, event_id)
    except Exception as e:
        raise map_err(e)


# ── analytics (cheering — inventory / packing / swaps / heatmap / readiness) ──

@router.get("/{event_id}/analytics")
async def analytics(event_id: int, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    try:
        return await analytics_service.analytics_summary(pool, uid, event_id)
    except Exception as e:
        raise map_err(e)


# ── props (nested ใต้ event — โหมด cheering) ────────────────────────

@router.get("/{event_id}/props", response_model=list[PropOut])
async def list_props(event_id: int, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    await require_event_view(pool, uid, event_id, "VIEW_STUNTS")
    return await props_service.list_props(pool, event_id)


@router.post("/{event_id}/props", response_model=PropOut)
async def create_prop(event_id: int, req: PropCreate, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    try:
        return await props_service.create_prop(pool, uid, event_id, req.model_dump())
    except Exception as e:
        raise map_err(e)


@router.patch("/{event_id}/props/reorder", response_model=dict)
async def reorder_props(event_id: int, req: PropReorderRequest, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    try:
        await props_service.reorder_props(pool, uid, event_id, req.order)
        return {"status": "ok"}
    except Exception as e:
        raise map_err(e)


# ── actions (nested ใต้ event — โหมด cheering) ─────────────────────

@router.get("/{event_id}/actions", response_model=list[ActionOut])
async def list_actions(event_id: int, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    await require_event_view(pool, uid, event_id, "VIEW_STUNTS")
    return await actions_service.list_actions(pool, event_id)


@router.post("/{event_id}/actions", response_model=ActionOut)
async def create_action(event_id: int, req: ActionCreate, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    try:
        return await actions_service.create_action(pool, uid, event_id, req.model_dump())
    except Exception as e:
        raise map_err(e)


@router.patch("/{event_id}/actions/reorder", response_model=dict)
async def reorder_actions(event_id: int, req: ActionReorderRequest, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    try:
        await actions_service.reorder_actions(pool, uid, event_id, req.order)
        return {"status": "ok"}
    except Exception as e:
        raise map_err(e)


# ── rosters (nested ใต้ event) ─────────────────────────────────────

@router.get("/{event_id}/rosters", response_model=list[RosterOut])
async def list_rosters(event_id: int, stand_id: int | None = None, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    await require_event_view(pool, uid, event_id, "VIEW_ROSTERS")
    return await rosters_service.list_rosters(pool, event_id, stand_id)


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
        )
    except SeatConflictError as e:
        raise HTTPException(status_code=409, detail={"code": "STUDENT_ALREADY_ASSIGNED", "conflict_seat": e.conflict_seat})
    except Exception as e:
        raise map_err(e)


@router.delete("/{event_id}/stands/{stand_id}/seats/{row_index}/{col_index}", response_model=dict)
async def unassign_seat(event_id: int, stand_id: int, row_index: int, col_index: int,
                        user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    try:
        await rosters_service.unassign_seat(pool, uid, event_id, stand_id, row_index, col_index)
        return {"status": "ok"}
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
