"""Request contracts for the real check-in API.

Only commands and identifiers travel from the client. Seat owners, rooms,
reserves, permissions and summary counts are always derived on the server.
"""
from typing import Literal, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class CheckinRoundCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(..., min_length=1, max_length=120)
    period_key: Optional[str] = Field(None, max_length=160)
    mode: Literal["standard", "reserve_only"] = "standard"


class RoomRosterSyncOut(BaseModel):
    added: int
    reopened_rooms: int


class CheckinScopeGrant(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_id: int = Field(..., gt=0)
    kind: Literal["event", "room", "row"]
    scope_key: str = ""
    can_release: bool = False


class RoomResultCommand(BaseModel):
    model_config = ConfigDict(extra="forbid")

    person_key: str = Field(..., min_length=1, max_length=120)
    status: Literal["present", "absent", "leave", "activity", "unchecked"]
    activity: Optional[str] = Field(None, max_length=160)
    expected_revision: int = Field(..., ge=0, strict=True)
    offline_replay: bool = False
    request_id: UUID
    reason: Optional[str] = Field(None, max_length=500)


class SeatResultCommand(BaseModel):
    model_config = ConfigDict(extra="forbid")

    seat_key: str = Field(..., min_length=1, max_length=160)
    result: Literal["found", "recheck", "missing", "unchecked"]
    expected_revision: int = Field(..., ge=0, strict=True)
    offline_replay: bool = False
    request_id: UUID
    reason: Optional[str] = Field(None, max_length=500)


class SkipCheckinCommand(BaseModel):
    model_config = ConfigDict(extra="forbid")

    request_id: UUID


class SubmissionCommand(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Literal["room", "row"]
    scope_key: str = Field(..., min_length=1, max_length=160)
    action: Literal["submit", "unlock"]
    request_id: UUID


class CoverageAssignCommand(BaseModel):
    model_config = ConfigDict(extra="forbid")

    seat_key: str = Field(..., min_length=1, max_length=160)
    substitute_key: str = Field(..., min_length=1, max_length=120)
    expected_version: int = Field(..., gt=0, strict=True)
    request_id: UUID


class CoverageTransitionCommand(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: Literal["confirm", "cancel", "release"]
    expected_version: int = Field(..., gt=0, strict=True)
    request_id: UUID
    reason: Optional[str] = Field(None, max_length=500)


class OwnerReturnCommand(BaseModel):
    model_config = ConfigDict(extra="forbid")

    seat_key: str = Field(..., min_length=1, max_length=160)
    expected_revision: int = Field(..., ge=0, strict=True)
    expected_version: int = Field(..., gt=0, strict=True)
    request_id: UUID
    reason: Optional[str] = Field(None, max_length=500)
