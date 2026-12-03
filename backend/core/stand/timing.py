"""Timing helpers ของ stand — เขียนใหม่ ไม่ import `core.cheering` (legacy Pixel domain)."""

from typing import Iterable


def frame_ms(beats: int, bpm: int) -> int:
    """ความยาวของ 1 เฟรมเป็น ms (beats * 60,000 / bpm) — ปัดเป็นจำนวนเต็ม."""
    if bpm <= 0:
        raise ValueError("bpm ต้องมากกว่า 0")
    return int(round(beats * 60_000 / bpm))


def compute_frame_timings(
    frames: Iterable[dict],
    bpm: int,
    default_beats: int = 16,
) -> tuple[list[dict], int]:
    """คืน (frames ที่เติม start_ms/duration_ms, ความยาวรวม ms)."""
    cursor = 0
    result: list[dict] = []
    for frame in frames:
        beats = frame.get("beats") or default_beats
        duration = frame_ms(int(beats), bpm)
        result.append({**frame, "start_ms": cursor, "duration_ms": duration})
        cursor += duration
    return result, cursor


def beats_total(frames: Iterable[dict], default_beats: int = 16) -> int:
    return sum(int(f.get("beats") or default_beats) for f in frames)
