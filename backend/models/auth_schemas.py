from pydantic import BaseModel, Field, field_validator

from models.password import validate_password_strength
from models.user_schemas import UserOut


class LoginRequest(BaseModel):
    username: str = Field(..., description="username")
    password: str = Field(..., min_length=1, description="รหัสผ่าน")


class ChangePasswordRequest(BaseModel):
    old_password: str = Field(..., description="รหัสผ่านเดิม")
    new_password: str = Field(..., description="รหัสผ่านใหม่")

    _validate_new_password = field_validator("new_password")(validate_password_strength)


class SsoExchangeRequest(BaseModel):
    """Body ของ POST /auth/sso/exchange — แลก ticket (จาก PIRIvoice) เป็น session"""
    ticket: str = Field(..., min_length=1, description="SSO ticket แบบใช้ครั้งเดียว")


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut
