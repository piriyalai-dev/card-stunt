from fastapi import APIRouter, Response

from core.config import settings
from models.version_schemas import VersionOut

router = APIRouter(tags=["Version"])


@router.get("/version")
async def get_version(response: Response):
    response.headers["Cache-Control"] = "no-store"
    # ⛔ Anti-Dump: ใน production ไม่เปิดเผย GIT_SHA (ลดข้อมูลภายในที่เอาไป fingerprint ได้)
    if settings.is_prod:
        return {"version": settings.PROJECT_VERSION}
    return VersionOut(version=settings.PROJECT_VERSION, commit=settings.GIT_SHA)
