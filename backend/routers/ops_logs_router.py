from datetime import datetime
from typing import Literal
from uuid import UUID

import asyncpg
from fastapi import APIRouter, Depends, HTTPException, Response, Security
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from pydantic import AwareDatetime, BaseModel, Field

from core.config import settings
from core.dependencies import get_db_pool
from core.exceptions import ForbiddenError
from services.ops_log_service import read_logs

router = APIRouter(prefix="/internal/ops/logs", tags=["Ops Logs"])
delegation = HTTPBearer(auto_error=False)


class OpsEvent(BaseModel):
    event_id: UUID
    code: str
    occurred_at: datetime
    ingested_at: datetime
    environment: Literal["production", "staging", "development"]
    level: Literal["info", "error"]
    outcome: Literal["success", "error", "reported"]
    activity_text: str | None = Field(default=None, max_length=512)
    request_id: UUID | None = None
    job_id: str | None = None


class OpsLogPage(BaseModel):
    items: list[OpsEvent]
    checkpoint: AwareDatetime
    gap: bool


def delegated_principal(auth: HTTPAuthorizationCredentials | None) -> int:
    if not settings.OPS_LOGS_DELEGATION_SECRET or settings.OPS_LOGS_ENVIRONMENT is None:
        raise HTTPException(404, "Ops Logs disabled")
    if auth is None:
        raise HTTPException(403, "Ops Logs denied")
    try:
        claims = jwt.decode(
            auth.credentials, settings.OPS_LOGS_DELEGATION_SECRET, algorithms=["HS256"],
            audience="pixelstand:ops-logs", issuer="pirivoice:ops-logs",
            options={"require_exp": True, "require_sub": True, "require_iss": True, "require_aud": True},
        )
        principal = int(claims["sub"])
        if not 0 < principal < 2**31 or claims.get("environment") != settings.OPS_LOGS_ENVIRONMENT:
            raise ValueError("Invalid delegation scope")
        return principal
    except (JWTError, ValueError) as exc:
        raise HTTPException(403, "Ops Logs denied") from exc


@router.get("", response_model=OpsLogPage, response_model_exclude_unset=True)
async def list_ops_logs(
    after: AwareDatetime, response: Response,
    auth: HTTPAuthorizationCredentials | None = Security(delegation),
    pool: asyncpg.Pool = Depends(get_db_pool),
    activity: bool = False,
    activity_after: AwareDatetime | None = None,
):
    response.headers["Cache-Control"] = "private, no-store"
    principal = delegated_principal(auth)
    try:
        return await read_logs(pool, principal, after, activity, activity_after)
    except (JWTError, ValueError, ForbiddenError) as exc:
        raise HTTPException(403, "Ops Logs denied") from exc
    except (TimeoutError, asyncpg.PostgresError, asyncpg.InterfaceError) as exc:
        raise HTTPException(503, "Ops Logs unavailable") from exc
