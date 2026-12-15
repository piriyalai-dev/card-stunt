"""Schemas สำหรับ presence probe/pong และ cue ACK (viewer)."""
from typing import Literal, Optional

from pydantic import BaseModel, Field


class PresencePongRequest(BaseModel):
    sid: str = Field(min_length=8, max_length=128)
    ptoken: str = Field(min_length=8, max_length=256)
    n: str = Field(min_length=4, max_length=128)
    visibility: Literal["visible", "hidden"] = "visible"
    mode: Literal["focus", "list"] = "list"
    cache_ok: bool = False


class CueAckRequest(BaseModel):
    sid: str = Field(min_length=8, max_length=128)
    ptoken: str = Field(min_length=8, max_length=256)
    received_seq: int = Field(ge=0)
    applied_seq: int = Field(ge=0)
    stunt_id: Optional[int] = None
    applied: bool = False
    mode: Literal["focus", "list"] = "list"
    cache_ok: bool = False


# ── Readiness (admin) ──────────────────────────────────────────────

SeatState = Literal["healthy", "degraded", "unreachable", "unknown"]
CueDeliveryState = Literal["synced", "received_not_applied", "stale", "none"]


class ReadinessCue(BaseModel):
    state: CueDeliveryState
    received_seq: int = 0
    applied_seq: int = 0
    live_displayed: bool = False
    ack_stunt_id: Optional[int] = None
    ack_age_ms: Optional[int] = None


class ReadinessNetwork(BaseModel):
    visibility: Optional[Literal["visible", "hidden"]] = None
    mode: Optional[Literal["focus", "list"]] = None
    cache_ok: Optional[bool] = None
    srtt_ms: Optional[int] = None
    jitter_ms: Optional[float] = None


class ReadinessSession(BaseModel):
    sid_short: str
    primary: bool
    visibility: Optional[Literal["visible", "hidden"]] = None
    mode: Optional[Literal["focus", "list"]] = None
    cue_state: CueDeliveryState = "none"
    last_verified_ms: Optional[int] = None


class ReadinessSeat(BaseModel):
    roster_id: int
    row_index: int
    col_index: int
    row_label: str
    seat_label: str
    student_name: str
    student_code: Optional[str] = None
    state: SeatState
    reason: Optional[str] = None
    ever_connected: bool
    last_verified_ms: Optional[int] = None
    last_http_ms: Optional[int] = None
    next_state_at_ms: Optional[int] = None
    probe_interval_ms: Optional[int] = None
    warn_after_ms: Optional[int] = None
    offline_after_ms: Optional[int] = None
    cue: ReadinessCue
    network: ReadinessNetwork
    sessions: list[ReadinessSession]


class ReadinessBlockedSeat(BaseModel):
    row: int
    col: int


class ReadinessStand(BaseModel):
    id: int
    name: str
    rows: int
    cols: int
    sub_rows: int
    sub_cols: int
    row_direction: str
    col_direction: str
    row_label_style: str
    col_label_style: str
    row_label_prefix: str
    col_label_prefix: str
    blocked_seats: list[ReadinessBlockedSeat]
    seats: list[ReadinessSeat]


class ReadinessCueSummary(BaseModel):
    synced: int = 0
    received_not_applied: int = 0
    stale: int = 0
    none: int = 0


class ReadinessSummary(BaseModel):
    seats_total: int
    blocked: int
    assigned: int
    empty: int
    unmapped: int
    healthy: int
    degraded: int
    unreachable: int
    unknown: int
    unassigned_identities: int
    cue: ReadinessCueSummary


class ReadinessLive(BaseModel):
    live_seq: int = 0
    current_stunt_id: Optional[int] = None
    current_index: Optional[int] = None
    total: Optional[int] = None
    is_active: bool = False
    published_version: int = 0


class EventReadinessOut(BaseModel):
    event_id: int
    slug: str
    generated_ms: int
    data_age_ms: int
    presence_enabled: bool
    presence_available: bool
    presence_mode: Literal["normal", "congested"] = "normal"
    cue_ack_enabled: bool
    live: ReadinessLive
    summary: ReadinessSummary
    stands: list[ReadinessStand]
