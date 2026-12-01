from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class HouseCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    slug: Optional[str] = Field(None, pattern=r"^[a-z0-9][a-z0-9-]{0,79}$")
    color_hex: Optional[str] = Field(None, pattern=r"^#[0-9A-Fa-f]{6}$")


class HouseUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=200)
    slug: Optional[str] = Field(None, pattern=r"^[a-z0-9][a-z0-9-]{0,79}$")
    color_hex: Optional[str] = Field(None, pattern=r"^#[0-9A-Fa-f]{6}$")


class HouseOut(BaseModel):
    id: int
    slug: str
    name: str
    color_hex: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class HouseMemberCreate(BaseModel):
    user_id: int
    role: str = Field("student", pattern="^(head|designer|staff|student)$")


class HouseMemberUpdate(BaseModel):
    role: str = Field(..., pattern="^(head|designer|staff|student)$")


class HouseMemberOut(BaseModel):
    house_id: int
    user_id: int
    role: str
    username: Optional[str] = None
    display_name: Optional[str] = None
    student_code: Optional[str] = None
