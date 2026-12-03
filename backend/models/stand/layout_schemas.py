from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field

COLOR_PATTERN = r"^#[0-9A-Fa-f]{6}$"
ROW_DIRECTION_PATTERN = r"^(bottom_to_top|top_to_bottom)$"
COL_DIRECTION_PATTERN = r"^(left_to_right|right_to_left)$"
LABEL_STYLE_PATTERN = r"^(numeric|alpha)$"


class SeatCoord(BaseModel):
    """พิกัด 0-based (row 0 = แถวล่างสุด, col 0 = ซ้ายสุด)."""

    row: int = Field(..., ge=0)
    col: int = Field(..., ge=0)


class LayoutCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    rows: int = Field(..., ge=1, le=100)
    cols: int = Field(..., ge=1, le=100)
    row_direction: Optional[str] = Field(None, pattern=ROW_DIRECTION_PATTERN)
    col_direction: Optional[str] = Field(None, pattern=COL_DIRECTION_PATTERN)
    row_label_style: Optional[str] = Field(None, pattern=LABEL_STYLE_PATTERN)
    col_label_style: Optional[str] = Field(None, pattern=LABEL_STYLE_PATTERN)
    row_label_prefix: Optional[str] = Field(None, max_length=20)
    col_label_prefix: Optional[str] = Field(None, max_length=20)
    seat_aspect_ratio: Optional[float] = Field(None, ge=0.4, le=2.5)
    order_index: int = Field(0, ge=0)


class LayoutUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    row_direction: Optional[str] = Field(None, pattern=ROW_DIRECTION_PATTERN)
    col_direction: Optional[str] = Field(None, pattern=COL_DIRECTION_PATTERN)
    row_label_style: Optional[str] = Field(None, pattern=LABEL_STYLE_PATTERN)
    col_label_style: Optional[str] = Field(None, pattern=LABEL_STYLE_PATTERN)
    row_label_prefix: Optional[str] = Field(None, max_length=20)
    col_label_prefix: Optional[str] = Field(None, max_length=20)
    seat_aspect_ratio: Optional[float] = Field(None, ge=0.4, le=2.5)
    order_index: Optional[int] = Field(None, ge=0)


class LayoutResize(BaseModel):
    rows: int = Field(..., ge=1, le=100)
    cols: int = Field(..., ge=1, le=100)


class BlockedSeatsUpdate(BaseModel):
    seats: list[SeatCoord] = Field(default_factory=list)


class LayoutOut(BaseModel):
    id: int
    project_id: int
    name: str
    rows: int
    cols: int
    row_direction: str
    col_direction: str
    row_label_style: str
    col_label_style: str
    row_label_prefix: str
    col_label_prefix: str
    seat_aspect_ratio: float
    blocked_seats: list[dict] = Field(default_factory=list)
    order_index: int
    created_at: datetime
    updated_at: datetime


class ZoneCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    cells: list[SeatCoord] = Field(default_factory=list)
    color_hex: Optional[str] = Field(None, pattern=COLOR_PATTERN)
    order_index: int = Field(0, ge=0)


class ZoneUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    cells: Optional[list[SeatCoord]] = None
    color_hex: Optional[str] = Field(None, pattern=COLOR_PATTERN)
    order_index: Optional[int] = Field(None, ge=0)


class ZoneOut(BaseModel):
    id: int
    layout_id: int
    name: str
    cells: list[dict] = Field(default_factory=list)
    color_hex: Optional[str] = None
    order_index: int
    created_at: datetime
    updated_at: datetime
