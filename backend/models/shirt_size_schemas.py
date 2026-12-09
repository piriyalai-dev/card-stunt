"""Pydantic schemas — ชุดไซส์เสื้อ (catalog หลายชุด) + ไซส์รายคนราย event"""
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field, model_validator


# ── catalog: size sets ─────────────────────────────────────────────

class ShirtSizeSetCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    note: Optional[str] = Field(None, max_length=500)
    sort_order: int = Field(0, ge=-9999, le=9999)


class ShirtSizeSetUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    note: Optional[str] = Field(None, max_length=500)
    sort_order: Optional[int] = Field(None, ge=-9999, le=9999)


class ShirtSizeCreate(BaseModel):
    label: str = Field(..., min_length=1, max_length=50)
    size_value: Optional[str] = Field(None, max_length=50)
    sort_order: int = Field(0, ge=-9999, le=9999)
    note: Optional[str] = Field(None, max_length=500)


class ShirtSizeUpdate(BaseModel):
    label: Optional[str] = Field(None, min_length=1, max_length=50)
    size_value: Optional[str] = Field(None, max_length=50)
    sort_order: Optional[int] = Field(None, ge=-9999, le=9999)
    note: Optional[str] = Field(None, max_length=500)


class ShirtSizeOut(BaseModel):
    id: int
    set_id: int
    label: str
    size_value: Optional[str] = None
    sort_order: int
    note: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class ShirtSizeSetOut(BaseModel):
    id: int
    name: str
    note: Optional[str] = None
    sort_order: int
    sizes: list[ShirtSizeOut] = Field(default_factory=list)
    event_count: int = 0
    size_count: int = 0
    created_at: datetime
    updated_at: datetime


# ── event-scoped ───────────────────────────────────────────────────

class EventShirtSizeSettingsUpdate(BaseModel):
    set_id: int = Field(..., gt=0)
    clear_existing: bool = False


class StudentShirtSizeUpdate(BaseModel):
    pirivoice_user_id: Optional[int] = Field(None, gt=0)
    student_code: Optional[str] = Field(None, max_length=64)
    student_name: str = Field(..., min_length=1, max_length=255)
    classroom: Optional[str] = Field(None, max_length=100)
    size_id: Optional[int] = Field(None, gt=0)

    @model_validator(mode="after")
    def _require_identity(self):
        if self.pirivoice_user_id is None and not (self.student_code or "").strip():
            raise ValueError("ต้องระบุ pirivoice_user_id หรือ student_code อย่างน้อยหนึ่งอย่าง")
        return self


class ShirtSizeEntryOut(BaseModel):
    pirivoice_user_id: Optional[int] = None
    student_code: Optional[str] = None
    student_name: str
    classroom: Optional[str] = None
    size_id: int


class EventShirtSizeStateOut(BaseModel):
    set: Optional[ShirtSizeSetOut] = None
    entries: list[ShirtSizeEntryOut] = Field(default_factory=list)


class ShirtSizeCount(BaseModel):
    size_id: int
    count: int


class ShirtSizeRoomSummary(BaseModel):
    room_code: str
    counts: list[ShirtSizeCount] = Field(default_factory=list)
    unspecified: int = 0
    total: int = 0


class ShirtSizeTotals(BaseModel):
    counts: list[ShirtSizeCount] = Field(default_factory=list)
    unspecified: int = 0
    total: int = 0


class ShirtSizeSummaryOut(BaseModel):
    level: str
    set: Optional[ShirtSizeSetOut] = None
    sizes: list[ShirtSizeOut] = Field(default_factory=list)
    totals: ShirtSizeTotals
    rooms: list[ShirtSizeRoomSummary] = Field(default_factory=list)
