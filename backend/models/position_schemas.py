"""Pydantic schemas — ตำแหน่ง/ฝ่าย (positions) และการกำหนดคน (position_assignments)"""
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field

_COLOR_PATTERN = r"^#[0-9A-Fa-f]{6}$"


class PositionCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    color: Optional[str] = Field(None, pattern=_COLOR_PATTERN)
    sort_order: int = Field(0, ge=-9999, le=9999)
    note: Optional[str] = Field(None, max_length=500)


class PositionUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    color: Optional[str] = Field(None, pattern=_COLOR_PATTERN)
    sort_order: Optional[int] = Field(None, ge=-9999, le=9999)
    note: Optional[str] = Field(None, max_length=500)


class PositionOut(BaseModel):
    id: int
    name: str
    system_key: Optional[str] = None
    is_system: bool
    color: Optional[str] = None
    sort_order: int
    note: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class EventPositionOut(PositionOut):
    member_count: int = 0


class PositionStateAssignment(BaseModel):
    pirivoice_user_id: int
    position_id: int


class PositionStateSeated(BaseModel):
    pirivoice_user_id: Optional[int] = None
    student_code: Optional[str] = None
    seat_label: Optional[str] = None
    classroom: Optional[str] = None


class PositionStateOut(BaseModel):
    assignments: list[PositionStateAssignment]
    seated: list[PositionStateSeated]


class PositionMemberAdd(BaseModel):
    pirivoice_user_id: int = Field(..., gt=0)


class PositionMemberOut(BaseModel):
    pirivoice_user_id: Optional[int] = None
    student_code: Optional[str] = None
    student_name: str
    nickname: Optional[str] = None
    classroom: Optional[str] = None
    note: Optional[str] = None
    seat_label: Optional[str] = None


class StudentPositionsUpdate(BaseModel):
    position_ids: list[int] = Field(default_factory=list, max_length=50)


class PositionSwapRequest(BaseModel):
    seated_user_id: int = Field(..., gt=0)
    reserve_user_id: int = Field(..., gt=0)


class PositionExportRequest(BaseModel):
    level: str = Field(..., min_length=1, max_length=50)
    fields: list[str] = Field(..., min_length=1, max_length=60)
