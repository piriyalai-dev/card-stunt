"""
📡 Live Sync hub — Redis Pub/Sub (multiplexed) → SSE

Multi-Replica Load Balancing:
- **1 PSUBSCRIBE connection ต่อ replica** (`pixelstand:live:*`) — ไม่ใช่ 1 connection ต่อนักเรียน
  (300 คนจะทำให้ Redis connection เต็ม) — รับ message จากทุก event แล้ว fan-out ไปยัง
  `asyncio.Queue` ของ SSE clients ที่เกาะอยู่บน replica นั้น (1 queue ต่อ client)
- Staff กดเปลี่ยนฉาก (`live_service.advance`) → `PUBLISH pixelstand:live:{event_id} <json>`
  payload มีเฉพาะ `{current_stunt_id, current_index, total, published_version, is_active}`
  (ห้ามส่ง stunt_ids/event_id)
- queue เป็น "ข้อมูลจริง" ไม่ใช่แค่ signal (`maxsize=1` + ทิ้งเมื่อเต็ม)
- `_supervise()` ต่อใหม่พร้อม backoff 1→30 วิ — กันความล้มเหลวแบบเงียบ
- in-memory fallback เฉพาะเมื่อ `ENV == "test"` และ `REDIS_URL == ""`
"""
from __future__ import annotations

import asyncio
import json
import logging

import redis.asyncio as aioredis

from core.config import settings
from core.live_state_cache import live_state_cache

logger = logging.getLogger("LIVE_STREAM")

_QUEUE_MAXSIZE = 1
_RECONNECT_MIN = 1.0
_RECONNECT_MAX = 30.0


class StreamAtCapacity(RuntimeError):
    """เปิด stream เกินเพดานของโปรเซสนี้ — router แปลงเป็น 503"""


class LiveHub:
    """ทะเบียนผู้รับ SSE (keyed ด้วย event_id) + PSUBSCRIBE 1 connection ต่อ replica."""

    def __init__(
        self, *, channel_prefix: str | None = None, max_subscribers: int | None = None,
        queue_maxsize: int = _QUEUE_MAXSIZE,
    ) -> None:
        self._channel_prefix = channel_prefix or settings.REDIS_LIVE_CHANNEL_PREFIX
        self._max_subscribers = max_subscribers or settings.STREAM_MAX_SUBSCRIBERS
        self._queue_maxsize = max(1, int(queue_maxsize))
        self._subscribers: dict[int, set[asyncio.Queue]] = {}
        self._queue_loops: dict[asyncio.Queue, asyncio.AbstractEventLoop] = {}
        # Optional per-queue subject filter (used by the private field own.changed
        # topic) so a targeted invalidation wakes only the matching viewer, not
        # every SSE connection on the event.
        self._queue_subjects: dict[asyncio.Queue, str] = {}
        self._supervisor: asyncio.Task | None = None
        self._stopping = False
        self._publish_conns: dict[asyncio.AbstractEventLoop, aioredis.Redis] = {}
        self._stale_dropped = 0

    # ── mode ───────────────────────────────────────────────────────
    @property
    def _use_memory(self) -> bool:
        return settings.ENV == "test" and not settings.REDIS_URL

    @property
    def subscriber_count(self) -> int:
        return len(self._subscribers)

    # ── lifecycle ──────────────────────────────────────────────────
    async def start(self) -> None:
        """เริ่ม supervisor — ไม่ raise ถ้าต่อไม่ได้ (live sync เป็นของที่ทำให้เร็วขึ้น)."""
        if self._supervisor is not None:
            return
        self._stopping = False
        if self._use_memory:
            logger.info("📡 live stream: in-memory mode (ENV=test, no REDIS_URL)")
            return
        self._supervisor = asyncio.create_task(self._supervise(), name="live-stream-supervisor")
        self._supervisor.add_done_callback(self._on_supervisor_done)
        logger.info("📡 live stream: supervisor started (prefix=%s)", self._channel_prefix)

    @staticmethod
    def _on_supervisor_done(task) -> None:
        if task.cancelled():
            return
        exc = task.exception()
        if exc is not None:
            logger.error("🚨 live stream: supervisor ตายกลางทาง", exc_info=exc)

    async def stop(self) -> None:
        self._stopping = True
        if self._supervisor is not None:
            self._supervisor.cancel()
            try:
                await self._supervisor
            except asyncio.CancelledError:
                pass
            except Exception:  # noqa: BLE001
                logger.debug("📡 supervisor จบด้วย exception", exc_info=True)
            self._supervisor = None
        await self._close_publish_conn()
        self._subscribers.clear()
        self._queue_loops.clear()
        self._queue_subjects.clear()
        logger.info("📡 live stream: stopped")

    # ── subscribe / unsubscribe ────────────────────────────────────
    def at_capacity(self, event_id: int) -> bool:
        event_id = int(event_id)
        if event_id in self._subscribers:
            return False
        return len(self._subscribers) >= self._max_subscribers

    def subscribe(self, event_id: int, *, subject_key: str | None = None) -> asyncio.Queue:
        event_id = int(event_id)
        queues = self._subscribers.get(event_id)
        if queues is None:
            if len(self._subscribers) >= self._max_subscribers:
                logger.warning("📡 live stream: ถึงเพดานผู้ฟัง (%d)", self._max_subscribers)
                raise StreamAtCapacity(f"เปิด stream พร้อมกันเกินเพดาน ({self._max_subscribers})")
            queues = set()
            self._subscribers[event_id] = queues
        q: asyncio.Queue = asyncio.Queue(maxsize=self._queue_maxsize)
        try:
            self._queue_loops[q] = asyncio.get_running_loop()
        except RuntimeError:
            pass
        if subject_key is not None:
            self._queue_subjects[q] = str(subject_key)
        queues.add(q)
        return q

    def unsubscribe(self, event_id: int, q: asyncio.Queue) -> None:
        self._queue_loops.pop(q, None)
        self._queue_subjects.pop(q, None)
        queues = self._subscribers.get(int(event_id))
        if not queues:
            return
        queues.discard(q)
        if not queues:
            self._subscribers.pop(int(event_id), None)

    # ── fan-out ────────────────────────────────────────────────────
    def _enqueue(self, q: asyncio.Queue, payload: dict) -> None:
        try:
            q.put_nowait(payload)
        except asyncio.QueueFull:
            self._stale_dropped += 1

    def _fanout(self, event_id: int, payload: dict) -> None:
        # อัปเดต authoritative cache ก่อน fan-out — snapshot/probe/sync ทุก session
        # ใน replica นี้จะเห็น state เดียวกันโดยไม่ต้อง query DB ต่อ session
        live_state_cache.update(event_id, payload)
        try:
            running_loop = asyncio.get_running_loop()
        except RuntimeError:
            running_loop = None
        subject = payload.get("subject_key") if isinstance(payload, dict) else None
        for q in tuple(self._subscribers.get(int(event_id), ())):
            if subject is not None:
                wanted = self._queue_subjects.get(q)
                if wanted is not None and wanted != subject:
                    continue
            target_loop = self._queue_loops.get(q)
            if target_loop is not None and target_loop is not running_loop:
                if not target_loop.is_closed():
                    target_loop.call_soon_threadsafe(self._enqueue, q, payload)
                continue
            self._enqueue(q, payload)

    async def publish(self, event_id: int, payload: dict) -> None:
        """PUBLISH payload ไปยังทุก replica (รวมตัวเอง) · in-memory = fan-out ตรง ๆ."""
        await self.publish_many(event_id, [payload])

    async def publish_many(self, event_id: int, payloads: list[dict]) -> None:
        """PUBLISH หลาย payload ใน pipeline เดียว (ลด round-trip ตอน burst)"""
        if not payloads:
            return
        event_id = int(event_id)
        if self._use_memory:
            for payload in payloads:
                self._fanout(event_id, payload)
            return
        if self._supervisor is None:
            return
        try:
            conn = await self._get_publish_conn()
            channel = f"{self._channel_prefix}:{event_id}"
            async with conn.pipeline(transaction=False) as pipe:
                for payload in payloads:
                    pipe.publish(
                        channel,
                        json.dumps(payload, ensure_ascii=False, default=str),
                    )
                await pipe.execute()
        except Exception:  # noqa: BLE001 — live sync ไม่ควรทำให้ advance ล้ม
            logger.exception("📡 publish ไป Redis ไม่สำเร็จ (event_id=%s)", event_id)

    # ── Redis connections ──────────────────────────────────────────
    async def _get_publish_conn(self) -> aioredis.Redis:
        loop = asyncio.get_running_loop()
        for stale in [l for l in self._publish_conns if l.is_closed()]:
            self._publish_conns.pop(stale, None)
        conn = self._publish_conns.get(loop)
        if conn is None:
            conn = aioredis.from_url(settings.REDIS_URL)
            self._publish_conns[loop] = conn
        return conn

    async def _close_publish_conn(self) -> None:
        loop = asyncio.get_running_loop()
        conn = self._publish_conns.pop(loop, None)
        for stale in [l for l in self._publish_conns if l.is_closed()]:
            self._publish_conns.pop(stale, None)
        if conn is None:
            return
        try:
            await conn.aclose()
        except Exception:  # noqa: BLE001
            logger.debug("📡 ปิด publish connection ไม่สำเร็จ", exc_info=True)

    def _on_pmessage(self, message: dict) -> None:
        try:
            channel = message.get("channel")
            data = message.get("data")
            if isinstance(channel, bytes):
                channel = channel.decode()
            if isinstance(data, bytes):
                data = data.decode()
            event_id = int(str(channel).rsplit(":", 1)[-1])
            payload = json.loads(data)
            self._fanout(event_id, payload)
        except Exception:  # noqa: BLE001 — ห้าม raise ใน callback
            logger.exception("📡 ประมวลผล pmessage ไม่สำเร็จ (%r)", message)

    async def _listen_loop(self) -> None:
        r = aioredis.from_url(settings.REDIS_URL)
        pubsub = r.pubsub()
        try:
            await pubsub.psubscribe(f"{self._channel_prefix}:*")
            logger.info("📡 live stream: PSUBSCRIBE %s:* พร้อม", self._channel_prefix)
            async for message in pubsub.listen():
                if self._stopping:
                    break
                if message.get("type") != "pmessage":
                    continue
                self._on_pmessage(message)
        finally:
            try:
                await pubsub.aclose()
            except Exception:  # noqa: BLE001
                pass
            try:
                await r.aclose()
            except Exception:  # noqa: BLE001
                pass

    async def _supervise(self) -> None:
        delay = _RECONNECT_MIN
        while not self._stopping:
            try:
                await self._listen_loop()
            except asyncio.CancelledError:
                raise
            except Exception as e:  # noqa: BLE001
                logger.error("📡 PSUBSCRIBE หลุด (ลองใหม่ %.0f วิ): %s", delay, e)
            if self._stopping:
                return
            await asyncio.sleep(delay)
            delay = min(delay * 2, _RECONNECT_MAX)


# singleton ระดับโมดูล — main.py start/stop (เทสต์สร้าง instance ใหม่เองได้)
hub = LiveHub()
