"""Natural (numeric-aware) ordering for room codes / labels.

เรียง "ม.4/2" ก่อน "ม.4/10" แทนการเรียงแบบ string ที่ได้ 1, 10, 11, 2, ...
ใช้ร่วมกันระหว่าง PIRIvoice proxy และ Excel export เพื่อให้ลำดับห้องตรงกันทั้งระบบ
"""
from __future__ import annotations

import re

_TOKEN = re.compile(r"(\d+)")


def natural_key(value: str | None) -> tuple[tuple[int, int, str], ...]:
    """แปลงข้อความเป็น key ที่เทียบตัวเลขตามค่าจริง (2 < 10)"""
    parts: list[tuple[int, int, str]] = []
    for part in _TOKEN.split(value or ""):
        if part.isdigit():
            parts.append((0, int(part), ""))
        else:
            parts.append((1, 0, part))
    return tuple(parts)
