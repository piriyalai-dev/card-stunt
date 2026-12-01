"""
🎬 Cheering grid + timing — 1 ที่นั่ง = 1 คน (ไม่ใช่เพลทหลายพิกเซล)

- frame grid = flat array ขนาด `rows × cols` ของ prop-id (int) หรือ None (ว่าง)
  · slot_mode=single → เก็บใน `grid_data`
  · slot_mode=dual   → แยก `grid_l` (มุมกรรมการซ้ายของที่นั่ง) / `grid_r`
- แกนเวลา = มิลลิวินาทีจากบีต: `frame_ms = beats × 60000 / bpm`
  (beats รายเฟรม ถ้าไม่ระบุ → section.default_beats)

⚠️ ไม่ใช้ core/grid.py (นั่นคือเพลท card-stunt 5×5) — ทั้งสองโหมดแยกกัน
"""
from typing import List, Optional

from core.exceptions import ValidationError


def seat_count(rows: int, cols: int) -> int:
    return rows * cols


def validate_seat_grid(data, expected_len: int, allowed_prop_ids) -> Optional[List]:
    """ตรวจ flat grid ต่อที่นั่งยาวถูก + ค่าอยู่ใน props ของ event หรือ None."""
    if data is None:
        return None
    if not isinstance(data, list):
        raise ValidationError("grid ต้องเป็น array")
    if len(data) != expected_len:
        raise ValidationError(f"grid ยาว {len(data)} แต่ควรเป็น {expected_len} (rows×cols)")
    allowed = set(allowed_prop_ids or [])
    for v in data:
        if v is not None and int(v) not in allowed:
            raise ValidationError(f"grid มี prop {v} ที่ไม่อยู่ในคลังอุปกรณ์ของ event")
    return data


def frame_ms(beats: int, bpm: int) -> int:
    if bpm <= 0:
        raise ValidationError("bpm ต้องมากกว่า 0")
    return round(beats * 60000 / bpm)


def compute_frame_timings(bpm: int, default_beats: int, frames: list) -> list:
    """เพิ่ม start_ms/duration_ms ให้แต่ละเฟรม (beats รายเฟรม ถ้าไม่มีใช้ default)."""
    t = 0
    out = []
    for f in frames:
        beats = f.get("beats") or default_beats
        dur = frame_ms(beats, bpm)
        item = dict(f)
        item["beats"] = beats
        item["start_ms"] = t
        item["duration_ms"] = dur
        out.append(item)
        t += dur
    return out
