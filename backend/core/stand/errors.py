"""Domain errors ของ stand — ทุกตัวมี code `ERR-STAND-*` ตาม API-SPEC §3."""


class StandError(Exception):
    """ข้อผิดพลาดระดับโดเมนของ stand พร้อมรหัสที่ API ส่งกลับ."""

    def __init__(self, code: str, message: str, status_code: int = 400):
        self.code = code
        self.message = message
        self.status_code = status_code
        super().__init__(message)


def not_found(resource: str) -> StandError:
    """404 — resource: PROJECT/LAYOUT/ZONE/MEMBER/PROP/ACTION/SONG/FRAME/PATTERN."""
    return StandError(f"ERR-STAND-{resource}-NOT-FOUND", "ไม่พบข้อมูลที่ขอ", 404)


def forbidden(message: str = "คุณไม่มีสิทธิ์ในโปรเจกต์นี้") -> StandError:
    return StandError("ERR-STAND-FORBIDDEN", message, 403)


def conflict(code: str, message: str) -> StandError:
    return StandError(code, message, 409)


def invalid(code: str, message: str) -> StandError:
    return StandError(code, message, 422)
