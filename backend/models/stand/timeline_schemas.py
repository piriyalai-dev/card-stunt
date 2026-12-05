"""Canonical Pydantic schemas สำหรับ TimelineSourceDoc v1 และ CompiledTimeline (TIMELINE-SPEC §3, §5.7)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, model_validator

from models.stand.rehearsal_schemas import Move, SignalKind

WaveDirection = Literal[
    "left_to_right",
    "right_to_left",
    "bottom_to_top",
    "top_to_bottom",
    "center_out",
    "edges_in",
]
WaveHoldMode = Literal["until_clip_end", "fixed_beats"]
SectionColorKey = Literal["red", "amber", "blue", "purple", "slate"]
IssueSeverity = Literal["error", "warning"]


class TargetSelector(BaseModel):
    """Mutually exclusive selector (TIMELINE-SPEC §3)."""

    type: Literal["global", "zone", "seats"]
    zone_id: int | None = None
    seats: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _validate_exclusive(self) -> "TargetSelector":
        if self.type == "global":
            if self.zone_id is not None or self.seats:
                raise ValueError("TargetSelector type='global' ต้องไม่มี zone_id หรือ seats")
        elif self.type == "zone":
            if self.zone_id is None or self.seats:
                raise ValueError("TargetSelector type='zone' ต้องระบุ zone_id และ seats ว่าง")
        elif self.type == "seats":
            if self.zone_id is not None or not self.seats:
                raise ValueError("TargetSelector type='seats' ต้องระบุ seats อย่างน้อย 1 ที่นั่งและไม่มี zone_id")
            if len(set(self.seats)) != len(self.seats):
                raise ValueError("TargetSelector type='seats' ห้ามมีพิกัดซ้ำ")
        return self


class BaseStateClip(BaseModel):
    """Primitive 1: Persistent State บนแทร็กโค้ดภาพหลัก."""

    id: str = Field(min_length=1, max_length=128)
    duration_beats: int = Field(ge=1, le=512)
    signal: str = Field(min_length=1, max_length=500)
    kind: SignalKind = "นับ"
    line: int | None = Field(default=None, ge=1)
    highlight: str = ""
    movement_confirmed: bool = True
    moves: dict[str, list[Move]] = Field(default_factory=dict)
    targets: dict[str, str] = Field(default_factory=dict)


class WaveSpec(BaseModel):
    direction: WaveDirection
    step_beats: int = Field(default=1, ge=1, le=16)
    hold_mode: WaveHoldMode = "until_clip_end"
    hold_beats: int | None = Field(default=None, ge=1, le=64)

    @model_validator(mode="after")
    def _validate_hold(self) -> "WaveSpec":
        if self.hold_mode == "fixed_beats" and self.hold_beats is None:
            raise ValueError("WaveSpec hold_mode='fixed_beats' ต้องระบุ hold_beats")
        if self.hold_mode == "until_clip_end" and self.hold_beats is not None:
            raise ValueError("WaveSpec hold_mode='until_clip_end' ต้องไม่ระบุ hold_beats")
        return self


class OverlayClip(BaseModel):
    """Primitive 2: Temporary Overlay บนแทร็กท่าเสริม."""

    id: str = Field(min_length=1, max_length=128)
    start_beat: int = Field(ge=0)
    duration_beats: int = Field(ge=1, le=512)
    label: str = ""
    target: TargetSelector
    move: Move
    wave: WaveSpec | None = None
    is_continuation: bool = False


class OverlayTrack(BaseModel):
    id: str = Field(min_length=1, max_length=128)
    name: str = Field(min_length=1, max_length=120)
    order_index: int = 0
    default_target: TargetSelector = Field(
        default_factory=lambda: TargetSelector(type="global")
    )
    muted: bool = False
    sync_locked: bool = True
    clips: list[OverlayClip] = Field(default_factory=list)


class LyricTimelineBlock(BaseModel):
    """Primitive 3: Discrete Signal / Lyric Event."""

    id: str = Field(min_length=1, max_length=128)
    start_beat: int = Field(ge=0)
    duration_beats: int = Field(ge=1, le=512)
    kind: SignalKind = "คำร้อง"
    line_no: int | None = Field(default=None, ge=1)
    text: str = ""
    highlight: str = ""


class SongSectionMarker(BaseModel):
    """Visual/structural label บนไทม์ไลน์ (ไม่สร้างจุดตัดเฟรม)."""

    id: str = Field(min_length=1, max_length=128)
    label: str = Field(min_length=1, max_length=80)
    start_beat: int = Field(ge=0)
    duration_beats: int = Field(ge=1, le=1024)
    color_key: SectionColorKey = "slate"


class TimelineSourceDoc(BaseModel):
    schema_version: Literal[1] = 1
    ticks_per_beat: Literal[1] = 1
    main_clips: list[BaseStateClip] = Field(default_factory=list)
    lyric_blocks: list[LyricTimelineBlock] = Field(default_factory=list)
    lyric_sync_locked: bool = True
    overlay_tracks: list[OverlayTrack] = Field(default_factory=list)
    sections: list[SongSectionMarker] = Field(default_factory=list)


class SavedPattern(BaseModel):
    """คลังแพทเทิร์นของผังใน stand.layouts.saved_patterns (Copy-on-Apply Snapshot)."""

    id: str = Field(min_length=1, max_length=128)
    name: str = Field(min_length=1, max_length=120)
    category: str = ""
    moves: dict[str, list[Move]] = Field(default_factory=dict)
    targets: dict[str, str] = Field(default_factory=dict)
    created_at: str = ""


class CompiledIssue(BaseModel):
    severity: IssueSeverity
    code: str
    slice_index: int | None = None
    beat: int | None = None
    seat: str | None = None
    track_ids: list[str] = Field(default_factory=list)
    message: str


class CompiledCue(BaseModel):
    start_beat: int
    duration_beats: int = Field(ge=1, le=128)
    start_ms: int
    duration_ms: int
    signal: str
    kind: SignalKind
    line: int | None = None
    highlight: str = ""
    movement_confirmed: bool = True
    moves: dict[str, list[Move]] = Field(default_factory=dict)
    targets: dict[str, str] = Field(default_factory=dict)


class CompiledTimeline(BaseModel):
    total_beats: int
    total_ms: int
    pre_roll_ms: int
    cues: list[CompiledCue] = Field(default_factory=list)
    frames: list[dict[str, str]] = Field(default_factory=list)
    issues: list[CompiledIssue] = Field(default_factory=list)
    truncated_issues_count: int = 0
    has_errors: bool = False


class TimelineUpgradeBlocker(BaseModel):
    code: str
    message: str
