"""ตัวช่วยของ stand routers — error mapping เป็น `ERR-STAND-*` (API-SPEC §1)."""

import logging

import asyncpg
from fastapi import HTTPException, Request

from core.config import settings
from core.exceptions import PayloadTooLargeError, RateLimitError, ServiceUnavailableError
from core.ratelimit import check_rate_limit
from core.stand.errors import StandError

logger = logging.getLogger("API_STAND")


async def check_stand_rate_limit(
    scope: str,
    actor_id: int,
    resource_id: int | str | None,
    max_count: int,
    window_seconds: int = 60,
) -> None:
    """Rate limit แยก namespace `stand:ratelimit:*` (API-SPEC §6)."""
    suffix = f":r{resource_id}" if resource_id is not None else ""
    key = f"stand:ratelimit:{scope}:u{actor_id}{suffix}"
    await check_rate_limit([key], max_count, window_seconds)


async def enforce_shared_song_nle_body_limit(request: Request, has_timeline: bool) -> None:
    """สำหรับ shared PUT .../songs/{song}: บังคับเพดาน 2 MiB เฉพาะเมื่อส่ง timeline != null."""
    if not has_timeline:
        return
    body = await request.body()
    if len(body) > settings.STAND_NLE_MAX_BODY_BYTES:
        raise PayloadTooLargeError(
            f"ขนาดข้อมูลไทม์ไลน์เกินเพดาน {settings.STAND_NLE_MAX_BODY_BYTES // (1024 * 1024)} MiB"
        )


def ensure_user(user_ctx: dict) -> int:
    user_id = (user_ctx or {}).get("user_id")
    if not user_id:
        raise HTTPException(
            401,
            detail={"code": "ERR-STAND-UNAUTHORIZED", "message": "ต้องเข้าสู่ระบบก่อน"},
        )
    return int(user_id)


def stand_map_err(error: Exception) -> HTTPException:
    if isinstance(error, HTTPException):
        return error
    if isinstance(error, StandError):
        return HTTPException(
            status_code=error.status_code,
            detail={"code": error.code, "message": error.message},
        )
    if isinstance(error, RateLimitError):
        return HTTPException(
            429,
            detail={"code": "ERR-STAND-RATE-LIMITED", "message": str(error) or "ทำรายการถี่เกินไป"},
        )
    if isinstance(error, PayloadTooLargeError):
        return HTTPException(
            413,
            detail={"code": "ERR-STAND-PAYLOAD-TOO-LARGE", "message": str(error) or "ขนาดข้อมูลเกินกำหนด"},
        )
    if isinstance(error, ServiceUnavailableError):
        return HTTPException(
            503,
            detail={"code": "ERR-STAND-WRITES-PAUSED", "message": str(error) or "ระบบพักการแก้ไขชั่วคราว"},
        )
    if isinstance(error, asyncpg.UniqueViolationError):
        return HTTPException(
            409, detail={"code": "ERR-STAND-CONFLICT", "message": "ข้อมูลซ้ำ"}
        )
    if isinstance(error, asyncpg.ForeignKeyViolationError):
        return HTTPException(
            422,
            detail={
                "code": "ERR-STAND-INVALID",
                "message": "อ้างอิงข้อมูลที่ไม่ถูกต้อง",
            },
        )

    logger.exception("stand: unhandled error")
    return HTTPException(
        500,
        detail={"code": "ERR-STAND-INTERNAL", "message": "เกิดข้อผิดพลาดภายใน"},
    )
