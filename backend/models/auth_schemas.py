from pydantic import BaseModel, Field

from models.user_schemas import UserOut


class SsoExchangeRequest(BaseModel):
    """Body ของ POST /auth/sso/exchange — แลก ticket (จาก PIRIvoice) เป็น session"""
    ticket: str = Field(..., min_length=1, description="SSO ticket แบบใช้ครั้งเดียว")


class TestSessionRequest(BaseModel):
    """Body ของ POST /auth/test-session — mint token ให้ user (เฉพาะ ENV=test เท่านั้น)"""
    user_id: int = Field(..., description="id ของ user ในตาราง users")


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut
