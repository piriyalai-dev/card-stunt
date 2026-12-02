from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field

KIND_PATTERN = "^(glove|pompom|placard|flag|hand|other)$"


class PropCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    short: Optional[str] = Field(None, max_length=40)
    color_hex: Optional[str] = Field(None, pattern=r"^#[0-9A-Fa-f]{6}$")
    icon: Optional[str] = Field(None, max_length=60)
    kind: str = Field("other", pattern=KIND_PATTERN)
    is_default: bool = False
    order_index: int = 0


class PropUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=120)
    short: Optional[str] = Field(None, max_length=40)
    color_hex: Optional[str] = Field(None, pattern=r"^#[0-9A-Fa-f]{6}$")
    icon: Optional[str] = Field(None, max_length=60)
    kind: Optional[str] = Field(None, pattern=KIND_PATTERN)
    is_default: Optional[bool] = None
    order_index: Optional[int] = None


class PropOut(BaseModel):
    id: int
    event_id: int
    name: str
    short: Optional[str] = None
    color_hex: Optional[str] = None
    icon: Optional[str] = None
    kind: str
    is_default: bool
    order_index: int
    created_at: datetime
    updated_at: datetime


class PropReorderRequest(BaseModel):
    order: list[int]
