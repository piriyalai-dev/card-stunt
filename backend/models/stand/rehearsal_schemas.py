"""Pydantic schemas สำหรับระบบซ้อมแสตนเชียร์ (rehearsal workspace & student review)."""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

Hand = Literal["ซ้าย", "ขวา", "สองมือ"]
ItemKind = Literal["หน้าเดียว", "สองหน้า", "เปิดปิด"]
SignalKind = Literal["คำร้อง", "นับ", "กลอง", "กลองเปลี่ยนเพลง"]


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


class KitEdit(BaseModel):
    version: int
    equipment: Equipment


class SongEdit(BaseModel):
    version: int = 0
    creation_key: UUID | None = None
    sheet: Sheet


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
