from typing import List, Literal, Optional

from pydantic import BaseModel


class QueueItemOut(BaseModel):
    stunt_id: int
    position: int
    code: str
    title: str
    side: str
    status: str


class EffectiveQueueItemOut(BaseModel):
    position: int
    queue_number: Optional[int] = None
    stunt_id: int
    code: Optional[str] = None
    title: Optional[str] = None
    side: Optional[str] = None
    status: Optional[str] = None
    dispatchable: bool
    skip_reason: Optional[
        Literal["draft", "unpublished", "deleted", "stand_missing", "unavailable"]
    ] = None


class EffectiveQueueOut(BaseModel):
    event_id: int
    current_stunt_id: Optional[int] = None
    current_queue_number: Optional[int] = None
    total: int
    published_version: int
    live_is_active: bool
    live_seq: int
    items: list[EffectiveQueueItemOut]


class QueueReorderRequest(BaseModel):
    order: List[int]  # รายการ stunt id เรียงตามลำดับใหม่ (แทนทั้งคิว)


class QueueInsertRequest(BaseModel):
    stunt_id: int
    position: int
