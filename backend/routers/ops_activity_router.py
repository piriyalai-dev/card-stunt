"""Pixel activity through the local audit permission or authenticated delegation."""

import asyncio

import asyncpg
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, Security
from fastapi.security import HTTPAuthorizationCredentials

from core.config import settings
from core.dependencies import bearer_auth, get_current_user
from core.exceptions import ForbiddenError
from core.rbac import require_permission
from models.ops_activity_schemas import ActivityPage, PageVisit
from routers.ops_logs_router import delegated_principal, delegation
from services import ops_activity
from services.ops_log_service import require_delegated_viewer

router = APIRouter(tags=["Ops Activity"])


@router.post("/ops/activity/page", status_code=204, response_class=Response)
async def page_visit(
    request: Request, body: PageVisit, auth: HTTPAuthorizationCredentials | None = Security(bearer_auth),
):
    if not settings.OPS_ACTIVITY_CAPTURE_ENABLED:
        raise HTTPException(404, "Activity capture disabled")
    actor_id = None
    if auth is not None:
        user = await get_current_user(request, auth=auth)
        actor_id = user["user_id"]
    ops_activity.capture_page(request, actor_id, body.route)
    return Response(status_code=204, headers={"Cache-Control": "no-store"})


async def read_page(request, response, days, cursor, authorize):
    response.headers["Cache-Control"] = "private, no-store"
    if not settings.OPS_ACTIVITY_CAPTURE_ENABLED:
        raise HTTPException(404, "Activity history disabled")
    writer = request.app.state.ops_activity
    try:
        ops_activity.parse_cursor(cursor)
        async with asyncio.timeout(3), writer.pool.acquire() as conn:
            await authorize(conn)
            page = await ops_activity.history(conn, days, cursor)
        page["dropped"] = writer.dropped
        return page
    except ForbiddenError as exc:
        raise HTTPException(403, "Ops Logs denied") from exc
    except (ValueError, OverflowError) as exc:
        raise HTTPException(400, "Invalid activity cursor") from exc
    except (TimeoutError, OSError, asyncpg.PostgresError, asyncpg.InterfaceError) as exc:
        raise HTTPException(503, "Activity history unavailable") from exc


@router.get("/ops/activity/history", response_model=ActivityPage)
async def local_history(
    request: Request, response: Response, user: dict = Depends(get_current_user),
    days: int = Query(1, ge=1, le=30), cursor: str | None = Query(None, max_length=100),
):
    async def authorize(conn):
        await require_permission(conn, user["user_id"], "VIEW_AUDIT_LOG")

    return await read_page(request, response, days, cursor, authorize)


@router.get("/internal/ops/logs/activity", response_model=ActivityPage)
async def delegated_history(
    request: Request, response: Response, auth: HTTPAuthorizationCredentials | None = Security(delegation),
    days: int = Query(1, ge=1, le=30), cursor: str | None = Query(None, max_length=100),
):
    principal = delegated_principal(auth)

    async def authorize(conn):
        await require_delegated_viewer(conn, principal)

    return await read_page(request, response, days, cursor, authorize)
