import asyncpg
from fastapi import APIRouter, Depends

from core.dependencies import get_current_user, get_db_pool
from models.stand.project_schemas import (
    MemberCreate,
    MemberOut,
    MemberUpdate,
    ProjectCreate,
    ProjectOut,
    ProjectUpdate,
)
from routers.stand._common import ensure_user, stand_map_err
from services.stand import projects_service

router = APIRouter(tags=["Stand Projects"])


@router.get("/projects", response_model=list[ProjectOut])
async def list_projects(
    user_ctx: dict = Depends(get_current_user),
    pool: asyncpg.Pool = Depends(get_db_pool),
):
    uid = ensure_user(user_ctx)
    try:
        return await projects_service.list_projects(pool, uid)
    except Exception as error:
        raise stand_map_err(error)


@router.post("/projects", response_model=ProjectOut, status_code=201)
async def create_project(
    req: ProjectCreate,
    user_ctx: dict = Depends(get_current_user),
    pool: asyncpg.Pool = Depends(get_db_pool),
):
    uid = ensure_user(user_ctx)
    try:
        return await projects_service.create_project(pool, uid, req.model_dump())
    except Exception as error:
        raise stand_map_err(error)


@router.get("/projects/{project_id}", response_model=ProjectOut)
async def get_project(
    project_id: int,
    user_ctx: dict = Depends(get_current_user),
    pool: asyncpg.Pool = Depends(get_db_pool),
):
    uid = ensure_user(user_ctx)
    try:
        return await projects_service.get_project(pool, uid, project_id)
    except Exception as error:
        raise stand_map_err(error)


@router.patch("/projects/{project_id}", response_model=ProjectOut)
async def update_project(
    project_id: int,
    req: ProjectUpdate,
    user_ctx: dict = Depends(get_current_user),
    pool: asyncpg.Pool = Depends(get_db_pool),
):
    uid = ensure_user(user_ctx)
    try:
        return await projects_service.update_project(
            pool, uid, project_id, req.model_dump(exclude_unset=True)
        )
    except Exception as error:
        raise stand_map_err(error)


@router.delete("/projects/{project_id}", response_model=dict)
async def delete_project(
    project_id: int,
    user_ctx: dict = Depends(get_current_user),
    pool: asyncpg.Pool = Depends(get_db_pool),
):
    uid = ensure_user(user_ctx)
    try:
        await projects_service.delete_project(pool, uid, project_id)
        return {"status": "ok"}
    except Exception as error:
        raise stand_map_err(error)


@router.get("/projects/{project_id}/members", response_model=list[MemberOut])
async def list_members(
    project_id: int,
    user_ctx: dict = Depends(get_current_user),
    pool: asyncpg.Pool = Depends(get_db_pool),
):
    uid = ensure_user(user_ctx)
    try:
        return await projects_service.list_members(pool, uid, project_id)
    except Exception as error:
        raise stand_map_err(error)


@router.post(
    "/projects/{project_id}/members", response_model=MemberOut, status_code=201
)
async def add_member(
    project_id: int,
    req: MemberCreate,
    user_ctx: dict = Depends(get_current_user),
    pool: asyncpg.Pool = Depends(get_db_pool),
):
    uid = ensure_user(user_ctx)
    try:
        return await projects_service.add_member(
            pool, uid, project_id, req.model_dump()
        )
    except Exception as error:
        raise stand_map_err(error)


@router.patch(
    "/projects/{project_id}/members/{target_user_id}", response_model=MemberOut
)
async def update_member(
    project_id: int,
    target_user_id: int,
    req: MemberUpdate,
    user_ctx: dict = Depends(get_current_user),
    pool: asyncpg.Pool = Depends(get_db_pool),
):
    uid = ensure_user(user_ctx)
    try:
        return await projects_service.update_member(
            pool, uid, project_id, target_user_id, req.model_dump()
        )
    except Exception as error:
        raise stand_map_err(error)


@router.delete(
    "/projects/{project_id}/members/{target_user_id}", response_model=dict
)
async def remove_member(
    project_id: int,
    target_user_id: int,
    user_ctx: dict = Depends(get_current_user),
    pool: asyncpg.Pool = Depends(get_db_pool),
):
    uid = ensure_user(user_ctx)
    try:
        await projects_service.remove_member(
            pool, uid, project_id, target_user_id
        )
        return {"status": "ok"}
    except Exception as error:
        raise stand_map_err(error)
