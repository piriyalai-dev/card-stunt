from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field


PdfColorMode = Literal["color", "monochrome"]


class ExportCreate(BaseModel):
    format: str = Field(..., pattern="^(pdf|csv|zip|sheet)$")
    scope: Literal["event", "stand"] = "event"
    pdf_color_mode: PdfColorMode = "color"
    stand_id: Optional[int] = None
    viewer_origin: Optional[str] = Field(None, max_length=300)
    # format="sheet" หรือ "pdf": stunt id ตามลำดับที่จะพิมพ์
    # (None = ใช้ is_main เดิม)
    stunt_ids: Optional[list[int]] = Field(None, max_length=500)


class ExportOut(BaseModel):
    id: int
    event_id: int
    stand_id: Optional[int] = None
    format: str
    scope: str
    status: str
    pdf_color_mode: PdfColorMode = "color"
    file_path: Optional[str] = None
    error: Optional[str] = None
    requested_by: Optional[int] = None
    sheet_stunt_ids: Optional[list[int]] = None
    created_at: datetime
    completed_at: Optional[datetime] = None


class ExportDownloadLink(BaseModel):
    path: str
