from datetime import datetime
from typing import Literal

from pydantic import BaseModel

from models.presence_schemas import ReadinessBlockedSeat


class AttendanceRound(BaseModel):
    id: int
    started_at: datetime
    ended_at: datetime | None


class AttendanceMember(BaseModel):
    roster_id: int
    stand_id: int
    row_index: int
    col_index: int
    row_label: str | None
    seat_label: str | None
    student_name: str
    student_code: str | None
    first_seen_at: datetime | None
    last_seen_at: datetime | None
    round_network: Literal["healthy", "degraded"] | None = None


class AttendanceStand(BaseModel):
    id: int
    name: str
    rows: int
    cols: int
    row_direction: str
    col_direction: str
    row_label_style: str
    col_label_style: str
    row_label_prefix: str
    col_label_prefix: str
    blocked_seats: list[ReadinessBlockedSeat]


class AttendanceDetail(AttendanceRound):
    presence_enabled: bool
    stands: list[AttendanceStand]
    members: list[AttendanceMember]


class AttendanceRounds(BaseModel):
    active_round_id: int | None
    items: list[AttendanceRound]
    next_before: int | None
    presence_enabled: bool


class AttendanceSample(BaseModel):
    id: int
    observed_at: datetime
    rtt_ms: int
    srtt_ms: int
    jitter_ms: float
    late: bool
    visibility: Literal["visible", "hidden"]
    cache_ok: bool


class AttendanceNetworkHistory(BaseModel):
    items: list[AttendanceSample]
    next_before: int | None
    sample_count: int
    late_count: int
    avg_rtt_ms: float | None
    max_rtt_ms: int | None
