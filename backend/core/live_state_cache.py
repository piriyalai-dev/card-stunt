"""
🧠 Authoritative live-state cache (ต่อ event, ต่อ replica)

ทำไมต้องมี:
- SSE ทุก session ต้องได้ snapshot/probe/sync ที่มี `live_seq` ล่าสุด
- ถ้าอ่าน PostgreSQL ต่อ session (297 คน) จะเกิด query ซ้ำมหาศาล
- Redis pub/sub อย่างเดียวพอสำหรับ push แต่ถ้า message หาย ต้องมี authoritative refresh

กลไก:
- `update()` ถูกเรียกจาก `LiveHub._fanout` ทุกครั้งที่ได้ payload (Redis หรือ in-memory)
- `get()` คืน cache ถ้าอายุ ≤ max_age; ไม่งั้น query DB 1 ครั้งต่อ event ต่อ replica
  ด้วย single-flight lock (ทั้ง 297 session ที่มาพร้อมกันไม่ยิง DB พร้อมกัน)
- DB ล่ม → คืน cache ล่าสุดถ้ามี (ไม่ทำให้ stream ตาย)
"""
from __future__ import annotations

import asyncio
import logging
import time

logger = logging.getLogger("LIVE_STATE_CACHE")


class LiveStateCache:
    def __init__(self) -> None:
        self._states: dict[int, tuple[float, dict]] = {}
        self._locks: dict[int, asyncio.Lock] = {}

    def update(self, event_id: int, state: dict) -> None:
        # Rolling deploy: payload จาก replica เก่าไม่มี live_seq → ไม่ใช้เป็น authoritative
        # cache (ให้ get() อ่าน DB ซึ่ง trigger bump seq ให้แล้ว) — กัน cache ผสม seq เก่า
        # กับ content ใหม่ที่ทำให้ snapshot/sync ไม่สอดคล้องกัน
        if "live_seq" not in state:
            return
        event_id = int(event_id)
        cached = self.peek(event_id)
        if cached and state["live_seq"] < cached["live_seq"]:
            return
        self._states[event_id] = (time.monotonic(), dict(state))

    def peek(self, event_id: int) -> dict | None:
        entry = self._states.get(int(event_id))
        return entry[1] if entry else None

    def age_ms(self, event_id: int) -> int | None:
        """อายุของ cache (ms) — readiness ใช้แสดง data_age_ms (ไม่ใช้ตัดสิน 304)."""
        entry = self._states.get(int(event_id))
        if entry is None:
            return None
        return max(0, int((time.monotonic() - entry[0]) * 1000))

    async def get(self, pool, event_id: int, *, max_age: float = 30.0) -> dict:
        """คืน viewer live state — cache ถ้าสดพอ ไม่งั้น query DB (single-flight)."""
        event_id = int(event_id)
        cached = self._states.get(event_id)
        now = time.monotonic()
        if cached and now - cached[0] <= max_age:
            return cached[1]

        lock = self._locks.get(event_id)
        if lock is None:
            lock = asyncio.Lock()
            self._locks[event_id] = lock

        async with lock:
            cached = self._states.get(event_id)
            now = time.monotonic()
            if cached and now - cached[0] <= max_age:
                return cached[1]
            try:
                # import แบบ lazy — live_service import hub ซึ่ง import cache นี้
                from services import live_service

                state = await live_service.get_live_state_viewer(pool, event_id)
                self.update(event_id, state)
                return self.peek(event_id) or state
            except Exception:
                if cached:
                    logger.warning(
                        "live state refresh ล้มเหลว — ใช้ cache ล่าสุด (event=%s)", event_id,
                        exc_info=True,
                    )
                    return cached[1]
                raise

    def invalidate(self, event_id: int) -> None:
        """ล้าง cache หลัง mutation ที่ commit แล้ว (เช่น publish) — ให้ snapshot ถัดไปอ่าน DB."""
        self._states.pop(int(event_id), None)

    def reset(self) -> None:
        """ใช้ใน test fixture — ล้าง state/lock ที่อาจผูก event loop เก่า."""
        self._states.clear()
        self._locks.clear()


live_state_cache = LiveStateCache()
