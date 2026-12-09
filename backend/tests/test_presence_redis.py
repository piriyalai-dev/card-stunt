"""Phase 6 — Redis integration parity for presence (guarded, DB 15 only).

รันเฉพาะเมื่อ REDIS_URL ชี้ test Redis (docker-compose.test.yml → test_redis:6379/15)
และไม่แตะ DB production/staging (index 1)
"""
import uuid

import pytest
import pytest_asyncio

from core import presence
from core.cache import _redis
from core.config import settings


def _is_test_redis() -> bool:
    url = (settings.REDIS_URL or "").lower()
    return any(marker in url for marker in ("test_redis", "127.0.0.1:6380", "localhost:6380"))


@pytest_asyncio.fixture
async def redis_prefix(monkeypatch):
    if not _is_test_redis():
        pytest.skip("REDIS_URL ไม่ใช่ test Redis (ต้องใช้ test_redis DB 15)")
    client = _redis()
    if client is None:
        pytest.skip("ไม่มี Redis client")
    try:
        await client.ping()
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"test Redis ไม่พร้อม: {exc}")

    prefix = f"pixelstand:test:{uuid.uuid4().hex}:presence"
    monkeypatch.setattr(presence, "PREFIX", prefix)
    monkeypatch.setattr(
        presence.PresenceStore, "memory_mode", property(lambda self: False),
    )
    presence.reset()
    yield client, prefix
    # cleanup เฉพาะ namespace ของเทสต์นี้ — ห้าม FLUSHALL
    keys = [key async for key in client.scan_iter(match=f"{prefix}:*")]
    if keys:
        await client.delete(*keys)


@pytest.mark.asyncio
async def test_redis_probe_pong_stats_congestion_and_budget(monkeypatch, redis_prefix):
    _, _ = redis_prefix
    monkeypatch.setattr(settings, "PRESENCE_EVENT_CONGESTION", True)
    monkeypatch.setattr(settings, "PRESENCE_NONCE_TTL_SECONDS", 1)
    monkeypatch.setattr(settings, "PRESENCE_PROBE_BUDGET_PER_SECOND", 0.0)
    monkeypatch.setattr(settings, "PRESENCE_PROBE_BUDGET_BURST", 1.0)

    sess = await presence.open_session(
        event_id=901, slug="sport69", user_id=31, identity="pv:31",
    )
    sid = sess["sid"]
    t = presence.now_ms()
    first = await presence.store.issue_probe(
        sid, 20_000, force=True, event_id=901, now=t,
    )
    assert first and first["n"]
    pong = await presence.record_pong(
        sid, first["n"], visibility="visible", mode="focus", cache_ok=True, now=t + 10,
    )
    assert pong["ok"] and pong["rtt_ms"] == 10
    rec = await presence.get_session(sid)
    assert rec["last_verified_ms"] == t + 10

    # budget หมด (burst 1 ถูกใช้ไปแล้ว, rate 0)
    denied = await presence.store.issue_probe(
        sid, 20_000, force=True, event_id=901, now=t + 20,
    )
    assert (denied["ok"], denied["reason"]) == (False, "budget")

    # เปิด budget ใหม่ แล้วสร้าง timeout: p2 ออก probe, p3 เจอ pending หมดอายุ
    monkeypatch.setattr(settings, "PRESENCE_PROBE_BUDGET_PER_SECOND", 10.0)
    monkeypatch.setattr(settings, "PRESENCE_PROBE_BUDGET_BURST", 10.0)
    assert await presence.store.issue_probe(
        sid, 20_000, force=True, event_id=901, now=t + 1_001,
    )
    expired = await presence.store.issue_probe(
        sid, 20_000, force=True, event_id=901, now=t + 2_002,
    )
    assert expired and expired["degraded"] is True
    # timeouts=1 / probes=3 → >25% → congested
    assert await presence.event_state(901, now=t + 2_003) == "congested"


@pytest.mark.asyncio
async def test_redis_pulse_forces_probe_and_is_consumed(monkeypatch, redis_prefix):
    _, _ = redis_prefix
    monkeypatch.setattr(settings, "PRESENCE_EVENT_CONGESTION", True)
    monkeypatch.setattr(settings, "PRESENCE_PROBE_BUDGET_PER_SECOND", 20.0)
    monkeypatch.setattr(settings, "PRESENCE_PROBE_BUDGET_BURST", 40.0)
    sess = await presence.open_session(
        event_id=902, slug="sport69", user_id=32, identity="pv:32",
    )
    sid = sess["sid"]
    t = presence.now_ms()
    first = await presence.store.issue_probe(
        sid, 20_000, force=True, event_id=902, now=t,
    )
    await presence.record_pong(
        sid, first["n"], visibility="visible", mode="focus", cache_ok=True, now=t + 10,
    )
    # fresh อยู่ — probe ปกติจะถูกข้าม
    assert await presence.store.issue_probe(
        sid, 20_000, event_id=902, now=t + 20,
    ) is None

    await presence.request_pulse(902)
    forced = await presence.store.issue_probe(
        sid, 20_000, event_id=902, now=t + 30,
    )
    assert forced and forced["pulse"] is True
    assert await presence.store.issue_probe(
        sid, 20_000, event_id=902, now=t + 31,
    ) is None  # pending ใหม่


@pytest.mark.asyncio
async def test_redis_ack_budget_lua(monkeypatch, redis_prefix):
    _, _ = redis_prefix
    monkeypatch.setattr(settings, "PRESENCE_EVENT_CONGESTION", True)
    monkeypatch.setattr(settings, "PRESENCE_ACK_BUDGET_PER_SECOND", 0.0)
    monkeypatch.setattr(settings, "PRESENCE_ACK_BUDGET_BURST", 1.0)
    assert await presence.consume_ack_budget(903) is True
    assert await presence.consume_ack_budget(903) is False
