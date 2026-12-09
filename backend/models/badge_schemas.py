"""Pydantic schemas — export ป้ายชื่อ PDF (A4 แนวนอน)"""
from pydantic import BaseModel, Field


class BadgeExportRequest(BaseModel):
    level: str = Field(..., min_length=1, max_length=50)
    room_codes: list[str] = Field(default_factory=list, max_length=100)
    position_ids: list[int] = Field(default_factory=list, max_length=100)
