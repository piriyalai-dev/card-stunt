"""ตัวช่วยของ stand routers — error mapping เป็น `ERR-STAND-*` (API-SPEC §1)."""

import logging

import asyncpg
from fastapi import HTTPException

from core.stand.errors import StandError

logger = logging.getLogger("API_STAND")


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
