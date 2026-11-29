from typing import List, Optional

from pydantic import BaseModel, Field


class UserCreate(BaseModel):
    """สร้าง user ผ่าน PIRIvoice (pre-provision) — ไม่มี username/password อีกต่อไป."""
    pirivoice_user_id: int = Field(..., description="pirivoice_user_id ของผู้ใช้ใน PIRIvoice")
    role: str = Field("staff", pattern="^(admin|designer|staff)$")


class UserUpdate(BaseModel):
    display_name: Optional[str] = None
    role: Optional[str] = Field(None, pattern="^(admin|designer|staff)$")


class UserOut(BaseModel):
    id: int
    username: str
    display_name: Optional[str] = None
    role: str
    is_admin: bool = False
    permissions: List[str] = []
    must_change_password: bool = False
    pirivoice_user_id: Optional[int] = None
