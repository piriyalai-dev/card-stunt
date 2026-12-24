"""คำอธิบาย activity แบบละเอียดสำหรับ request ปัจจุบัน (contextvar)

- `note_activity(...)` เรียกจาก service/router ที่รู้ชื่อเป้าหมาย (เช่น ชื่อเรื่อง/ชื่องาน)
- `record_audit_activity(...)` เรียกจาก AuditLogger.log อัตโนมัติเป็น fallback
- `capture_request` (services/ops_activity.py) อ่าน snapshot ไปเก็บกับ event
  โดย explicit note มีความสำคัญสูงกว่า audit hook
"""
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any, Iterator
from unicodedata import category

MAX_SUMMARY_LENGTH = 320

_ACTIVITY: ContextVar[dict[str, Any] | None] = ContextVar("ops_activity_ctx", default=None)


def sanitize_activity(value: Any, limit: int = MAX_SUMMARY_LENGTH) -> str:
    """ทำเป็นข้อความบรรทัดเดียว printable และตัดความยาวไม่ให้เกินสัญญา"""
    if value is None:
        return ""
    text = "".join(
        " " if category(char) in ("Cc", "Cf", "Zl", "Zp") else char
        for char in str(value)
    )
    text = " ".join(text.split())
    return text[:limit].strip()


def begin_activity() -> None:
    _ACTIVITY.set({"explicit": None, "audit": None})


def clear_activity() -> None:
    _ACTIVITY.set(None)


@contextmanager
def activity_scope() -> Iterator[None]:
    """ใช้ใน test หรือ background work ที่อยากทดสอบการเก็บ activity"""
    begin_activity()
    try:
        yield
    finally:
        clear_activity()


def note_activity(summary: Any) -> None:
    state = _ACTIVITY.get()
    if state is None:
        return
    clean = sanitize_activity(summary)
    if clean:
        state["explicit"] = clean


def record_audit_activity(
    service_name: str,
    action: str,
    entity_type: str | None = None,
    entity_id: Any = None,
    old_values: dict | None = None,
    new_values: dict | None = None,
    status: str | None = "success",
) -> None:
    state = _ACTIVITY.get()
    if state is None:
        return
    if service_name == "read" or action.upper().startswith("READ_"):
        return
    if state["audit"] is not None:
        return
    state["audit"] = {
        "service": service_name,
        "action": action,
        "entity_type": entity_type,
        "entity_id": entity_id,
        "old": old_values or {},
        "new": new_values or {},
        "status": status,
    }


def activity_snapshot() -> dict[str, Any] | None:
    state = _ACTIVITY.get()
    if state is None:
        return None
    return {"explicit": state["explicit"], "audit": state["audit"]}
