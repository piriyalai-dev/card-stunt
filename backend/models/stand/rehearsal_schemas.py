"""Pydantic schemas สำหรับระบบซ้อมแสตนเชียร์, Studio v1, Live Sync และ Student Review."""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

Hand = Literal["ซ้าย", "ขวา", "สองมือ"]
ItemKind = Literal["หน้าเดียว", "สองหน้า", "เปิดปิด"]
SignalKind = Literal["คำร้อง", "นับ", "กลอง", "กลองเปลี่ยนเพลง"]
LiveMode = Literal["manual", "hold", "auto"]
SongKind = Literal["grid_timeline", "choreography", "transition"]
TimingMode = Literal["integer_beat_v1", "legacy"]


class Item(BaseModel):
    kind: ItemKind
    states: dict[str, str]


class Holding(BaseModel):
    item: str
    hand: Hand


class Equipment(BaseModel):
    items: dict[str, Item] = Field(default_factory=dict)
    seats: dict[str, list[Holding]] = Field(default_factory=dict)


class Move(BaseModel):
    action: str = Field(min_length=1, max_length=240)
    hand: Hand
    item: str = ""
    state: str = ""
    appearance: str = ""
    visible: bool = True
    retrigger: bool = False


class Cue(BaseModel):
    signal: str = Field(min_length=1, max_length=500)
    kind: SignalKind = "นับ"
    beats: int = Field(ge=1, le=128)
    line: int | None = Field(default=None, ge=1)
    highlight: str = ""
    movement_confirmed: bool = True
    moves: dict[str, list[Move]] = Field(default_factory=dict)
    targets: dict[str, str] = Field(default_factory=dict)


class Sheet(BaseModel):
    title: str = Field(min_length=1, max_length=240)
    bpm: int = Field(default=120, ge=40, le=240)
    meter: str = Field(default="4/4", pattern=r"^[1-9][0-9]?/(2|4|8|16)$")
    lyrics: list[str] = Field(default_factory=list)
    cues: list[Cue] = Field(default_factory=list)


# Import timeline schemas AFTER Move/SignalKind are defined (avoids circular import)
from models.stand.timeline_schemas import (  # noqa: E402
    CompiledIssue,
    CompiledTimeline,
    SavedPattern,
    TimelineSourceDoc,
    TimelineUpgradeBlocker,
)


class KitEdit(BaseModel):
    version: int
    equipment: Equipment


class SongEdit(BaseModel):
    version: int = 0
    creation_key: UUID | None = None
    sheet: Sheet
    timeline: TimelineSourceDoc | None = None
    count_in_beats: int | None = Field(default=None, ge=0, le=64)


class SongMetaPatch(BaseModel):
    version: int
    title: str | None = Field(default=None, min_length=1, max_length=240)
    show_code: str | None = Field(default=None, max_length=64)
    kind: SongKind | None = None
    subtitle: str | None = Field(default=None, max_length=240)
    notes: str | None = None
    bpm: int | None = Field(default=None, ge=40, le=240)
    meter: str | None = Field(default=None, pattern=r"^[1-9][0-9]?/(2|4|8|16)$")
    default_beats: int | None = Field(default=None, ge=1, le=128)
    count_in_beats: int | None = Field(default=None, ge=0, le=64)
    lyrics: list[str] | None = None
    lyric_line_map: dict[int, int | None] | None = None
    clear_orphan_line_refs: bool = False


class RestoreSongRequest(BaseModel):
    version: int


class PatternsEdit(BaseModel):
    version: int
    patterns: list[SavedPattern] = Field(default_factory=list)


class Assignment(BaseModel):
    code: str
    name: str
    seat: str


class SwapSeatsRequest(BaseModel):
    seat_a: str
    seat_b: str
    reason: str = ""


class SongOrder(BaseModel):
    ids: list[int]
    previous: list[int]


class GreenFiles(BaseModel):
    songs: str
    frames: str
    lyrics: str
    grids: str
    students: str = "[]"


class RosterCsvRow(BaseModel):
    code: str
    name: str
    nickname: str = ""
    seat: str


class RosterBulkImport(BaseModel):
    rows: list[RosterCsvRow] = Field(default_factory=list)


class LiveUpdateRequest(BaseModel):
    song_id: int | None = None
    expected_release_id: str | None = None
    frame_index: int = Field(default=0, ge=0)
    is_active: bool
    mode: LiveMode = "manual"
    expected_seq: int = Field(ge=0)
    takeover: bool = False


class LiveHeartbeatRequest(BaseModel):
    expected_seq: int = Field(ge=0)
    expected_release_id: str = Field(min_length=1)


# ── Explicit 030-compatible Response Models (API-SPEC §1, §4.9, §4.14, §5) ──


class DashboardSongOut(BaseModel):
    id: int
    title: str
    version: int
    overview_enabled: bool
    published: bool
    has_unpublished_changes: bool
    show_code: str | None = None
    bpm: int
    meter: str
    count_in_beats: int = 0
    kind: str = "grid_timeline"
    order_index: int = 0
    release_id: str | None = None
    is_timeline_persisted: bool = False
    updated_at: datetime | None = None


class DashboardRosterOut(BaseModel):
    id: int
    fullname: str
    nickname: str | None = None
    student_code: str | None = None
    row_index: int
    col_index: int


class DashboardZoneOut(BaseModel):
    id: int
    name: str
    cells: list[dict] = Field(default_factory=list)
    color_hex: str | None = None


class DashboardOut(BaseModel):
    equipment: Equipment
    version: int
    equipment_version: int
    zones_version: int
    patterns_version: int
    songs: list[DashboardSongOut] = Field(default_factory=list)
    roster: list[DashboardRosterOut] = Field(default_factory=list)
    zones: list[DashboardZoneOut] = Field(default_factory=list)


class SongReadOut(BaseModel):
    sheet: Sheet
    version: int
    issues: list[str] = Field(default_factory=list)
    frames: list[dict[str, str]] = Field(default_factory=list)
    suggestions: list[dict[str, list[dict]]] = Field(default_factory=list)
    equipment_version: int
    zones_version: int
    layout_updated_at: str
    show_code: str | None = None
    kind: str = "grid_timeline"
    subtitle: str | None = None
    notes: str | None = None
    default_beats: int = 16
    count_in_beats: int = 0
    is_timeline_persisted: bool = False
    timeline: TimelineSourceDoc | None = None
    compiled: CompiledTimeline | None = None
    timeline_upgrade_blocker: TimelineUpgradeBlocker | None = None


class SongSaveOut(BaseModel):
    id: int
    version: int
    issues: list[str] = Field(default_factory=list)
    frames: list[dict[str, str]] = Field(default_factory=list)
    suggestions: list[dict[str, list[dict]]] = Field(default_factory=list)
    is_timeline_persisted: bool = False
    compiled: CompiledTimeline | None = None


class SongMetaOut(BaseModel):
    id: int
    version: int
    title: str
    show_code: str | None = None
    kind: str
    subtitle: str | None = None
    notes: str | None = None
    bpm: int
    meter: str
    default_beats: int
    count_in_beats: int
    lyrics: list[str] = Field(default_factory=list)
    is_timeline_persisted: bool = False
    updated_at: datetime | None = None


class SongTrashItemOut(BaseModel):
    id: int
    show_code: str | None = None
    title: str
    version: int
    deleted_at: datetime
    deleted_by: int | None = None


class SongDeleteOut(BaseModel):
    deleted: bool
    id: int
    version: int


class SongRestoreOut(BaseModel):
    restored: bool
    id: int
    version: int
    status: str


class PublishOut(BaseModel):
    published: bool
    release_id: str | None = None
    warnings: list[CompiledIssue] = Field(default_factory=list)


class OverviewToggleOut(BaseModel):
    enabled: bool


class PatternsOut(BaseModel):
    patterns: list[SavedPattern] = Field(default_factory=list)
    patterns_version: int


class SwapHistoryItemOut(BaseModel):
    batch_id: int
    reason: str | None = None
    actor_user_id: int | None = None
    actor_name: str | None = None
    created_at: datetime
    moves: list[dict] = Field(default_factory=list)


class SwapHistoryPageOut(BaseModel):
    items: list[SwapHistoryItemOut] = Field(default_factory=list)
    next_cursor: int | None = None


class RowSheetOut(BaseModel):
    layout_meta: dict
    source: Literal["published", "draft"]
    generated_at: str
    rows: list[dict] = Field(default_factory=list)
    songs: list[dict] = Field(default_factory=list)


class SeatEquipmentSummaryOut(BaseModel):
    item: str
    hand: str
    kind: str
    states: dict[str, str]


class StudentCueOut(BaseModel):
    signal: str
    kind: str
    beats: int
    line: int | None = None
    highlight: str = ""
    moves: list[dict] = Field(default_factory=list)
    held: list[dict] = Field(default_factory=list)
    until: int | None = None


class SeatPreviewOut(BaseModel):
    title: str
    bpm: int
    meter: str
    lyrics: list[str] = Field(default_factory=list)
    cues: list[StudentCueOut] = Field(default_factory=list)
    equipment: list[SeatEquipmentSummaryOut] | None = None
    release_id: str | None = None
    count_in_beats: int = 0
    timing_mode: TimingMode = "legacy"


class AssignOut(BaseModel):
    assigned: bool


class UnassignOut(BaseModel):
    unassigned: bool


class SwapSeatsOut(BaseModel):
    swapped: bool
    batch_id: int


class RosterImportOut(BaseModel):
    imported: int


class SongOrderOut(BaseModel):
    saved: bool


class GreenImportOut(BaseModel):
    songs: int
    new_songs: int
    cues: int
    seats: int
    deleted_song_exists: list[dict] | None = None


class PublishedReleaseOut(BaseModel):
    layout_id: int
    song_id: int
    release_id: str
    published_version: int
    layout_meta: dict
    count_in_beats: int = 0
    timing_mode: TimingMode = "legacy"
    sheet: dict
    frames: list[dict[str, str]] = Field(default_factory=list)


class LiveStateOut(BaseModel):
    layout_id: int
    is_active: bool
    is_stale: bool
    song_id: int | None = None
    release_id: str | None = None
    frame_index: int = 0
    mode: LiveMode = "manual"
    seq: int = 0
    controller_id: int | None = None
    controller_name: str | None = None
    heartbeat_at: datetime | None = None
    updated_at: datetime | None = None


class LiveHeartbeatOut(BaseModel):
    ok: bool
    seq: int
    heartbeat_at: datetime


class StudentReviewSongOut(BaseModel):
    id: int
    title: str
    layout_id: int
    overview_enabled: bool
    release_id: str | None = None


class StudentReviewHomeOut(BaseModel):
    name: str
    seats: dict[int, str]
    seat_keys: dict[int, str]
    equipment: dict[int, list[SeatEquipmentSummaryOut]]
    songs: list[StudentReviewSongOut] = Field(default_factory=list)


class StudentOverviewOut(BaseModel):
    """Explicit Allowlist เท่านั้น (API-SPEC §5.2): ห้ามคืน sheet/equipment/moves/roster/draft."""

    release_id: str | None = None
    published_version: int | None = None
    rows: int
    cols: int
    row_direction: str
    col_direction: str
    frames: list[dict[str, str]] = Field(default_factory=list)
    my_seat: str


class StudentReviewSheetOut(BaseModel):
    title: str
    bpm: int
    meter: str
    lyrics: list[str] = Field(default_factory=list)
    cues: list[StudentCueOut] = Field(default_factory=list)
    equipment: list[SeatEquipmentSummaryOut] | None = None
    release_id: str | None = None
    layout_id: int | None = None
    my_seat_key: str | None = None
    seat_label: str | None = None
    count_in_beats: int = 0
    timing_mode: TimingMode = "legacy"


class StudentLivePollStateOut(BaseModel):
    layout_id: int
    my_seat_key: str
    is_active: bool
    is_stale: bool
    song_id: int | None = None
    release_id: str | None = None
    frame_index: int = 0
    seq: int = 0


class StudentLivePollMapOut(BaseModel):
    layouts: dict[int, StudentLivePollStateOut] = Field(default_factory=dict)
