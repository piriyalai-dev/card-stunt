from datetime import date, datetime
from typing import Literal, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class EventCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    slug: Optional[str] = Field(None, pattern=r"^[a-z0-9][a-z0-9-]{0,79}$")
    description: Optional[str] = None
    event_date: Optional[date] = None


class EventUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=200)
    slug: Optional[str] = Field(None, pattern=r"^[a-z0-9][a-z0-9-]{0,79}$")
    description: Optional[str] = None
    event_date: Optional[date] = None
    status: Optional[str] = Field(None, pattern="^(draft|active|archived)$")
    public_access_enabled: Optional[bool] = None
    watermark_enabled: Optional[bool] = None
    viewer_locked: Optional[bool] = None
    viewer_access_start: Optional[datetime] = None
    viewer_access_end: Optional[datetime] = None
    # sentinel: True = ล้างหน้าต่างเวลาทั้งสองฝั่งกลับเป็น NULL (เพราะ None ถูกข้าม)
    clear_access_window: Optional[bool] = None
    palette_a_id: Optional[int] = None
    palette_b_id: Optional[int] = None


class EventOut(BaseModel):
    id: int
    slug: str
    name: str
    description: Optional[str] = None
    event_date: Optional[date] = None
    status: str
    version: int
    published_version: int
    public_access_enabled: bool
    watermark_enabled: bool = True
    viewer_locked: bool = False
    viewer_access_start: Optional[datetime] = None
    viewer_access_end: Optional[datetime] = None
    palette_a_id: Optional[int] = None
    palette_b_id: Optional[int] = None
    live_stunt_id: Optional[int] = None
    live_is_active: bool = False
    created_at: datetime
    updated_at: datetime


class FieldGuardStatus(BaseModel):
    event_id: int
    field_state: Literal["legacy", "unknown", "open", "closed"]
    field_revision: int
    field_release_id: Optional[UUID] = None
    field_queue_revision: int
    published_version: int
    content_editable: bool


class PublishReviewScene(BaseModel):
    id: int
    code: str
    title: str
    side: Literal["A", "B"]
    status: Literal["draft", "ready", "published"]
    stand_id: int
    stand_name: str | None
    preview_url: str | None
    queue_number: int | None


class PublishReviewPalette(BaseModel):
    side: Literal["A", "B"]
    name: str | None
    color_count: int


class PublishReviewDifference(BaseModel):
    kind: Literal[
        "scene_added", "scene_removed", "scene_changed", "scene_reordered",
        "queue_changed", "stands_changed", "palettes_changed", "settings_changed",
    ]
    stunt_id: int | None
    code: str | None
    title: str | None


class PublishReview(BaseModel):
    field_state: Literal["legacy", "unknown", "open", "closed"]
    event_id: int
    name: str
    as_of: datetime
    published_version: int
    projected_version: int | None
    public_access_enabled: bool
    viewer_locked: bool
    live_viewer_locked: bool
    viewer_access_start: datetime | None
    viewer_access_end: datetime | None
    queue_source: Literal["library", "existing"]
    queue_count: int
    invalid_queue_count: int
    palettes: list[PublishReviewPalette]
    scenes: list[PublishReviewScene]
    snapshot_digest: str
    review_revision: str
    baseline_release_id: str | None
    comparison_available: bool
    differences: list[PublishReviewDifference]


class PublishReleaseRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    request_id: UUID
    expected_review_revision: str = Field(..., pattern=r"^[0-9a-f]{64}$")


class PublishReleaseResult(BaseModel):
    release_id: UUID
    event_id: int
    published_version: int
    content_hash: str
    published_at: datetime


class DuplicateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    slug: Optional[str] = Field(None, pattern=r"^[a-z0-9][a-z0-9-]{0,79}$")
