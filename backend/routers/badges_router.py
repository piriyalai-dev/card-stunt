"""🏷️ ป้ายชื่อ — export PDF A4 แนวนอน (1 คน/หน้า)"""
from urllib.parse import quote

import asyncpg
from fastapi import APIRouter, Depends, Response

from core.dependencies import get_current_user, get_db_pool
from models.badge_schemas import BadgeExportRequest
from routers._common import ensure_user, map_err
from services import badge_service

router = APIRouter(prefix="/events/{event_id}/badges", tags=["Badges"])

_PDF_MEDIA = "application/pdf"


@router.post("/pdf")
async def export_badges_pdf(
    event_id: int,
    req: BadgeExportRequest,
    user_ctx: dict = Depends(get_current_user),
    pool: asyncpg.Pool = Depends(get_db_pool),
):
    """สร้าง PDF ป้ายชื่อ — ดาวน์โหลดตรง ไม่ผ่าน ARQ (worker เข้าไม่ถึง PIRIvoice)."""
    uid = ensure_user(user_ctx)
    try:
        content, filename, ascii_name = await badge_service.build_badges_pdf(
            pool, uid, event_id, req.level, req.room_codes, req.position_ids,
        )
    except Exception as e:
        raise map_err(e)

    headers = {
        "Content-Disposition": (
            f'attachment; filename="{ascii_name}"; '
            f"filename*=UTF-8''{quote(filename)}"
        ),
    }
    return Response(content=content, media_type=_PDF_MEDIA, headers=headers)
