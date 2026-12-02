from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field

COLOR_PATTERN = r"^#[0-9A-Fa-f]{6}$"
PROP_KIND_PATTERN = r"^(glove|pompom|placard|flag|hand|other)$"
HOLD_TYPE_PATTERN = r"^(single|pair)$"


class PropCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    short: Optional[str] = Field(None, max_length=20)
    color_hex: Optional[str] = Field(None, pattern=COLOR_PATTERN)
    icon: Optional[str] = Field(None, max_length=64)
    kind: str = Field("other", pattern=PROP_KIND_PATTERN)
    hold_type: str = Field("single", pattern=HOLD_TYPE_PATTERN)
    is_default: bool = False
    order_index: int = Field(0, ge=0)


class PropUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    short: Optional[str] = Field(None, max_length=20)
    color_hex: Optional[str] = Field(None, pattern=COLOR_PATTERN)
    icon: Optional[str] = Field(None, max_length=64)
    kind: Optional[str] = Field(None, pattern=PROP_KIND_PATTERN)
    hold_type: Optional[str] = Field(None, pattern=HOLD_TYPE_PATTERN)
    is_default: Optional[bool] = None
    order_index: Optional[int] = Field(None, ge=0)


class PropOut(BaseModel):
    id: int
    project_id: int
    name: str
    short: Optional[str] = None
    color_hex: Optional[str] = None
    icon: Optional[str] = None
    kind: str
    hold_type: str
    is_default: bool
    order_index: int
    created_at: datetime
    updated_at: datetime


class PropDelete(BaseModel):
    replacement_prop_id: Optional[int] = None


class ActionCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    icon: Optional[str] = Field(None, max_length=64)
    description: Optional[str] = None
    order_index: int = Field(0, ge=0)


class ActionUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    icon: Optional[str] = Field(None, max_length=64)
    description: Optional[str] = None
    order_index: Optional[int] = Field(None, ge=0)


class ActionOut(BaseModel):
    id: int
    project_id: int
    name: str
    icon: Optional[str] = None
    description: Optional[str] = None
    order_index: int
    created_at: datetime
    updated_at: datetime
