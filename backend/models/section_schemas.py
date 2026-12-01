from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field

KIND_PATTERN = "^(grid_timeline|choreography|transition)$"
STATUS_PATTERN = "^(draft|staff|published)$"
SLOT_PATTERN = "^(single|dual)$"


class SectionCreate(BaseModel):
    code: str = Field(..., min_length=1, max_length=40)
    title: str = Field(..., min_length=1, max_length=200)
    kind: str = Field("grid_timeline", pattern=KIND_PATTERN)
    stand_id: Optional[int] = None
    order_index: int = 0
    bpm: int = Field(180, ge=40, le=240)
    default_beats: int = Field(16, ge=1, le=128)
    time_signature: str = Field("4/4", max_length=10)
    slot_mode: str = Field("single", pattern=SLOT_PATTERN)
    notes: Optional[str] = None


class SectionUpdate(BaseModel):
    code: Optional[str] = Field(None, min_length=1, max_length=40)
    title: Optional[str] = Field(None, min_length=1, max_length=200)
    kind: Optional[str] = Field(None, pattern=KIND_PATTERN)
    order_index: Optional[int] = None
    status: Optional[str] = Field(None, pattern=STATUS_PATTERN)
    bpm: Optional[int] = Field(None, ge=40, le=240)
    default_beats: Optional[int] = Field(None, ge=1, le=128)
    time_signature: Optional[str] = Field(None, max_length=10)
    slot_mode: Optional[str] = Field(None, pattern=SLOT_PATTERN)
    audio_path: Optional[str] = None
    notes: Optional[str] = None


class SectionOut(BaseModel):
    id: int
    event_id: int
    stand_id: int
    order_index: int
    kind: str
    code: str
    title: str
    status: str
    bpm: int
    default_beats: int
    time_signature: str
    slot_mode: str
    audio_path: Optional[str] = None
    notes: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class SectionReorderRequest(BaseModel):
    order: List[int]


class CheeringLiveUpdate(BaseModel):
    section_id: Optional[int] = None
    frame_index: int = 0
    is_active: bool = True
