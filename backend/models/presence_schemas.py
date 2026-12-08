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
