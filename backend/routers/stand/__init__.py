"""โมดูล stand routers — ลงทะเบียนใต้ `/api/v1/stand` (ADR-009)."""

from fastapi import APIRouter

from routers.stand import (
    actions_router,
    layouts_router,
    projects_router,
    props_router,
    rehearsal_router,
)

stand_router = APIRouter(prefix="/stand", tags=["Stand"])
stand_router.include_router(projects_router.router)
stand_router.include_router(layouts_router.router)
stand_router.include_router(props_router.router)
stand_router.include_router(actions_router.router)
stand_router.include_router(rehearsal_router.router)

__all__ = ["stand_router"]
