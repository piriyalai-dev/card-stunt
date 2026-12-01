from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field


# ── frames ─────────────────────────────────────────────────────────
class FrameCreate(BaseModel):
    code: Optional[str] = Field(None, max_length=40)
    name: Optional[str] = Field(None, max_length=200)
    cue: Optional[str] = Field(None, max_length=200)
    insight: Optional[str] = None
    beats: Optional[int] = Field(None, ge=1, le=128)
    lyric_line: Optional[int] = None
    lyric_highlight: Optional[str] = None
    order_index: int = 0
    grid_data: Optional[List[Optional[int]]] = None
    grid_l: Optional[List[Optional[int]]] = None
    grid_r: Optional[List[Optional[int]]] = None
    notes: Optional[str] = None


class FrameUpdate(BaseModel):
    code: Optional[str] = Field(None, max_length=40)
    name: Optional[str] = Field(None, max_length=200)
    cue: Optional[str] = Field(None, max_length=200)
    insight: Optional[str] = None
    beats: Optional[int] = Field(None, ge=1, le=128)
    lyric_line: Optional[int] = None
    lyric_highlight: Optional[str] = None
    order_index: Optional[int] = None
    grid_data: Optional[List[Optional[int]]] = None
    grid_l: Optional[List[Optional[int]]] = None
    grid_r: Optional[List[Optional[int]]] = None
    notes: Optional[str] = None


class FrameOut(BaseModel):
    id: int
    section_id: int
    order_index: int
    code: Optional[str] = None
    name: Optional[str] = None
    cue: Optional[str] = None
    insight: Optional[str] = None
    beats: Optional[int] = None
    lyric_line: Optional[int] = None
    lyric_highlight: Optional[str] = None
    grid_data: Optional[list] = None
    grid_l: Optional[list] = None
    grid_r: Optional[list] = None
    notes: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class FrameReorderRequest(BaseModel):
    order: List[int]


# ── action tracks / clips ──────────────────────────────────────────
class TrackCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    order_index: int = 0


class TrackUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=120)
    order_index: Optional[int] = None


class TrackOut(BaseModel):
    id: int
    section_id: int
    name: str
    order_index: int


class ClipCreate(BaseModel):
    action_id: int
    target_type: str = Field("global", pattern="^(global|zone|individual)$")
    target: dict = {}
    start_ms: int = Field(0, ge=0)
    duration_ms: int = Field(1000, gt=0)


class ClipUpdate(BaseModel):
    action_id: Optional[int] = None
    target_type: Optional[str] = Field(None, pattern="^(global|zone|individual)$")
    target: Optional[dict] = None
    start_ms: Optional[int] = Field(None, ge=0)
    duration_ms: Optional[int] = Field(None, gt=0)


class ClipOut(BaseModel):
    id: int
    track_id: int
    action_id: int
    target_type: str
    target: dict = {}
    start_ms: int
    duration_ms: int


# ── lyric clips ────────────────────────────────────────────────────
class LyricCreate(BaseModel):
    text: str = Field("", max_length=500)
    kind: str = Field("lyric", pattern="^(lyric|count|drum_cue)$")
    start_ms: int = Field(0, ge=0)
    duration_ms: int = Field(0, ge=0)
    order_index: int = 0


class LyricUpdate(BaseModel):
    text: Optional[str] = Field(None, max_length=500)
    kind: Optional[str] = Field(None, pattern="^(lyric|count|drum_cue)$")
    start_ms: Optional[int] = Field(None, ge=0)
    duration_ms: Optional[int] = Field(None, ge=0)
    order_index: Optional[int] = None


class LyricOut(BaseModel):
    id: int
    section_id: int
    text: str
    kind: str
    start_ms: int
    duration_ms: int
    order_index: int
