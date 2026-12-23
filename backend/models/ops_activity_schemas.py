"""Public activity response. Raw URL, body, actor ID and credentials stay private."""

from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field


class PageVisit(BaseModel):
    model_config = ConfigDict(extra="forbid")
    route: str = Field(pattern=r"^[a-z0-9-]{1,64}$")


class ActivityItem(BaseModel):
    id: str = Field(max_length=20)
    time: AwareDatetime
    actor: str | None = Field(max_length=180)
    kind: Literal["api", "page"]
    action: str = Field(max_length=180)
    status: int | None = None


class ActivityPage(BaseModel):
    items: list[ActivityItem] = Field(max_length=100)
    next_cursor: str | None = Field(default=None, max_length=100)
    dropped: int = Field(default=0, ge=0)
