from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field

SLUG_PATTERN = r"^[a-z0-9][a-z0-9-]{0,79}$"
COLOR_PATTERN = r"^#[0-9A-Fa-f]{6}$"
LIFECYCLE_PATTERN = r"^(preparation|rehearsal|lockdown|showcase)$"
MEMBER_ROLE_PATTERN = r"^(head|designer|staff|student)$"


class ProjectCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    slug: Optional[str] = Field(None, pattern=SLUG_PATTERN)
    house_name: Optional[str] = Field(None, max_length=120)
    color_hex: Optional[str] = Field(None, pattern=COLOR_PATTERN)
    academic_year: Optional[str] = Field(None, max_length=20)


class ProjectUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=200)
    house_name: Optional[str] = Field(None, max_length=120)
    color_hex: Optional[str] = Field(None, pattern=COLOR_PATTERN)
    academic_year: Optional[str] = Field(None, max_length=20)
    celebration_message: Optional[str] = None
    watermark_enabled: Optional[bool] = None
    viewer_access_start: Optional[datetime] = None
    viewer_access_end: Optional[datetime] = None
    lifecycle: Optional[str] = Field(None, pattern=LIFECYCLE_PATTERN)


class ProjectOut(BaseModel):
    id: int
    slug: str
    name: str
    house_name: Optional[str] = None
    color_hex: Optional[str] = None
    academic_year: Optional[str] = None
    lifecycle: str
    celebration_message: Optional[str] = None
    watermark_enabled: bool
    viewer_access_start: Optional[datetime] = None
    viewer_access_end: Optional[datetime] = None
    version: int
    created_at: datetime
    updated_at: datetime
    song_count: int = 0
    frame_count: int = 0
    my_role: Optional[str] = None


class MemberCreate(BaseModel):
    user_id: int
    role: str = Field("staff", pattern=MEMBER_ROLE_PATTERN)


class MemberUpdate(BaseModel):
    role: str = Field(..., pattern=MEMBER_ROLE_PATTERN)


class MemberOut(BaseModel):
    project_id: int
    user_id: int
    role: str
    username: Optional[str] = None
    display_name: Optional[str] = None
    assigned_by: Optional[int] = None
    created_at: datetime
    updated_at: datetime
