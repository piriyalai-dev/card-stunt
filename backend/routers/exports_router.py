import asyncpg
from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import FileResponse

from core.config import settings
from core.dependencies import get_current_user, get_db_pool
from models.export_schemas import ExportDownloadLink, ExportOut
from services import exports_service
from routers._common import map_err, ensure_user

router = APIRouter(prefix="/exports", tags=["Exports"])
_DOWNLOAD_COOKIE = "pixel_export_grant"
_PRIVATE_FILE = {"Cache-Control": "private, no-store", "Referrer-Policy": "no-referrer"}


@router.get("/{job_id}", response_model=ExportOut)
async def get_export(job_id: int, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    try:
        return await exports_service.get_export(pool, job_id, actor_id=uid)
    except Exception as e:
        raise map_err(e)


@router.post("/{job_id}/retry", response_model=ExportOut)
async def retry_export(job_id: int, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    try:
        return await exports_service.retry_export(pool, uid, job_id)
    except Exception as e:
        raise map_err(e)


@router.get("/{job_id}/download")
async def download_export(job_id: int, user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool)):
    uid = ensure_user(user_ctx)
    try:
        file = await exports_service.download_export(pool, uid, job_id)
    except Exception as e:
        raise map_err(e)
    return FileResponse(file.path, media_type=file.media_type, filename=file.filename, headers=_PRIVATE_FILE)


@router.post("/{job_id}/download-link", response_model=ExportDownloadLink)
async def create_download_link(
    job_id: int, response: Response,
    user_ctx: dict = Depends(get_current_user), pool: asyncpg.Pool = Depends(get_db_pool),
) -> ExportDownloadLink:
    uid = ensure_user(user_ctx)
    try:
        version, grant = await exports_service.issue_download_grant(
            pool, uid, user_ctx["token_version"], job_id,
        )
    except Exception as e:
        raise map_err(e)
    path = f"/api/v1/exports/{job_id}/file/{version}"
    response.set_cookie(
        _DOWNLOAD_COOKIE, grant, max_age=exports_service.DOWNLOAD_GRANT_SECONDS,
        path=path, httponly=True, samesite="lax", secure=settings.is_prod or settings.REFRESH_COOKIE_SECURE,
    )
    response.headers["Cache-Control"] = "no-store"
    return ExportDownloadLink(path=path)


@router.api_route("/{job_id}/file/{version}", methods=["GET", "HEAD"], response_class=FileResponse)
async def download_native_file(
    job_id: int, version: str, request: Request, pool: asyncpg.Pool = Depends(get_db_pool),
) -> FileResponse:
    """Serve one authorized file revision, including the browser's Range requests."""
    try:
        file = await exports_service.download_with_grant(
            pool, job_id, version, request.cookies.get(_DOWNLOAD_COOKIE, ""),
        )
    except Exception as e:
        raise map_err(e)
    return FileResponse(file.path, media_type=file.media_type, filename=file.filename, headers=_PRIVATE_FILE)
