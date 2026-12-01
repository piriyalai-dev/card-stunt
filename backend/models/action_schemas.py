from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class ActionCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    icon: Optional[str] = Field(None, max_length=60)
    description: Optional[str] = Field(None, max_length=500)
    order_index: int = 0


class ActionUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=120)
    icon: Optional[str] = Field(None, max_length=60)
    description: Optional[str] = Field(None, max_length=500)
    order_index: Optional[int] = None


class ActionOut(BaseModel):
    id: int
    event_id: int
    name: str
    icon: Optional[str] = None
    description: Optional[str] = None
    order_index: int
    created_at: datetime
    updated_at: datetime


class ActionReorderRequest(BaseModel):
    order: list[int]
