from datetime import date, datetime
from typing import Optional

from pydantic import BaseModel, Field


class EventCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    slug: Optional[str] = Field(None, pattern=r"^[a-z0-9][a-z0-9-]{0,79}$")
    description: Optional[str] = None
    event_date: Optional[date] = None
    project_mode: str = Field("card_stunt", pattern="^(card_stunt|cheering_stand)$")
    house_id: Optional[int] = None


class EventUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=200)
    slug: Optional[str] = Field(None, pattern=r"^[a-z0-9][a-z0-9-]{0,79}$")
    description: Optional[str] = None
    event_date: Optional[date] = None
    status: Optional[str] = Field(None, pattern="^(draft|active|archived)$")
    public_access_enabled: Optional[bool] = None
    watermark_enabled: Optional[bool] = None
    viewer_locked: Optional[bool] = None
    viewer_access_start: Optional[datetime] = None
    viewer_access_end: Optional[datetime] = None
    showcase_enabled: Optional[bool] = None
    # sentinel: True = ล้างหน้าต่างเวลาทั้งสองฝั่งกลับเป็น NULL (เพราะ None ถูกข้าม)
    clear_access_window: Optional[bool] = None
    palette_a_id: Optional[int] = None
    palette_b_id: Optional[int] = None
    project_mode: Optional[str] = Field(None, pattern="^(card_stunt|cheering_stand)$")
    house_id: Optional[int] = None


class EventOut(BaseModel):
    id: int
    slug: str
    name: str
    description: Optional[str] = None
    event_date: Optional[date] = None
    status: str
    project_mode: str = "card_stunt"
    house_id: Optional[int] = None
    version: int
    published_version: int
    public_access_enabled: bool
    watermark_enabled: bool = True
    viewer_locked: bool = False
    viewer_access_start: Optional[datetime] = None
    viewer_access_end: Optional[datetime] = None
    showcase_enabled: bool = False
    palette_a_id: Optional[int] = None
    palette_b_id: Optional[int] = None
    live_stunt_id: Optional[int] = None
    live_is_active: bool = False
    created_at: datetime
    updated_at: datetime


class DuplicateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    slug: Optional[str] = Field(None, pattern=r"^[a-z0-9][a-z0-9-]{0,79}$")
