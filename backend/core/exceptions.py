class NotFoundError(Exception):
    """Raised when a resource is not found."""
    pass

class ForbiddenError(Exception):
    """Raised when a user does not have permission."""
    pass

class ValidationError(Exception):
    """Raised when data validation fails."""
    pass

class ConflictError(Exception):
    """Raised when an operation conflicts with existing data (e.g. duplicate)."""
    pass

class SeatConflictError(ConflictError):
    """นักเรียนมีที่นั่งอยู่แล้วใน event — carry conflict_seat (ใช้ทำ conflict modal ฝั่ง UI)."""
    def __init__(self, conflict_seat: dict):
        self.conflict_seat = conflict_seat
        super().__init__("STUDENT_ALREADY_ASSIGNED")

class SeatStateConflictError(ConflictError):
    """สถานะที่นั่ง/เวอร์ชันงานเปลี่ยนจากที่ผู้ใช้เห็น — carry current state เพื่อให้โหลดใหม่ก่อนยืนยัน."""
    def __init__(self, message: str, current: dict | None = None):
        self.message = message
        self.current = current or {}
        super().__init__(message)

class ServiceUnavailableError(Exception):
    """Raised when a dependency (e.g. Redis queue) is temporarily unavailable."""
    pass

class PayloadTooLargeError(Exception):
    """Raised when an uploaded file exceeds the configured size limit (→ 413)."""
    pass

class RateLimitError(Exception):
    """Raised when a user exceeds an allowed rate (e.g. images per hour) (→ 429)."""
    pass
