"""Phase 5 — congestion, token budget, pulse, threshold alignment (in-memory store).

Tests ใช้ `ENV=test` (conftest) ⇒ presence เป็น memory ทั้งหมด; real-Redis parity
เป็นงาน Phase 6 ตามแผน
"""
import asyncio

import asyncpg
import pytest

from core import presence
from core.config import settings
from main import app
from tests.test_live import _publish
from tests.test_presence import (
    _SseStream, _enable, _extract, _read_frames, _roster, _session,
)


# ── pure helpers ───────────────────────────────────────────────────

def test_threshold_alignment():
    assert presence.thresholds_for(20, "normal") == {
        "probe_interval_ms": 20_000,
        "warn_after_ms": 30_000,
        "offline_after_ms": 68_000,   # max(55, 3×20+8)
        "threshold_mode": "normal",
    }
    assert presence.thresholds_for(12, "degraded")["offline_after_ms"] == 45_000
    assert presence.thresholds_for(40, "hidden")["offline_after_ms"] == 128_000
    assert presence.thresholds_for(30, "congested")["offline_after_ms"] == 98_000


def test_session_interval_never_speeds_up_when_congested():
    assert presence.session_probe_interval(None, "normal") == (20.0, "normal")
    # hidden 40 วิ ช้ากว่า congested 30 → คง hidden (ห้ามเร่ง)
    assert presence.session_probe_interval({"visibility": "hidden"}, "congested") == (
        40.0, "hidden",
    )
    # degraded 12 วิ + congested → ถอยเป็น 30
    assert presence.session_probe_interval({"probe_mode": "degraded"}, "congested") == (
        30.0, "congested",
    )


def test_classify_uses_aligned_thresholds():
    now = 1_000_000
    healthy = presence.classify_identity(
        {"ever_connected": 1, "good_streak": 2},
        [_session(now, visibility="hidden")], now,
    )
    assert healthy["next_state_at_ms"] == now - 1000 + 128_000
    assert healthy["probe_interval_ms"] == 40_000
    assert healthy["offline_after_ms"] == 128_000


# ── event stats / congestion ───────────────────────────────────────

@pytest.mark.asyncio
async def test_event_mode_congested_by_timeout_rate_and_cached(monkeypatch):
    presence.reset()
    monkeypatch.setattr(settings, "PRESENCE_EVENT_CONGESTION", True)
    now = 1_000_000
    presence.store._bump_stats(3, now, probes=10, pongs=10, timeouts=3, degraded=1)
    assert await presence.event_state(3, now=now + 1) == "congested"
    # cache congested 20 วิ แม้ stats หาย
    presence.store._event_stats.clear()
    assert await presence.event_state(3, now=now + 2) == "congested"
    # หมด TTL + ไม่มี stats = normal
    assert await presence.event_state(3, now=now + 21_000) == "normal"


@pytest.mark.asyncio
async def test_event_mode_congested_by_degraded_fraction(monkeypatch):
    presence.reset()
    monkeypatch.setattr(settings, "PRESENCE_EVENT_CONGESTION", True)
    now = 2_000_000
    presence.store._bump_stats(4, now, probes=10, pongs=10, timeouts=0, degraded=4)
    assert await presence.event_state(4, now=now + 1) == "congested"


@pytest.mark.asyncio
async def test_event_congestion_flag_off_is_always_normal(monkeypatch):
    presence.reset()
    monkeypatch.setattr(settings, "PRESENCE_EVENT_CONGESTION", False)
    now = 3_000_000
    presence.store._bump_stats(5, now, probes=10, timeouts=9, degraded=9)
    assert await presence.event_state(5, now=now + 1) == "normal"


# ── probe budget / pulse ───────────────────────────────────────────

@pytest.mark.asyncio
async def test_probe_budget_denies_then_refills_and_pulse_does_not_bypass(monkeypatch):
    presence.reset()
    monkeypatch.setattr(settings, "PRESENCE_EVENT_CONGESTION", True)
    monkeypatch.setattr(settings, "PRESENCE_PROBE_BUDGET_PER_SECOND", 1.0)
    monkeypatch.setattr(settings, "PRESENCE_PROBE_BUDGET_BURST", 1.0)
    sess = await presence.open_session(
        event_id=7, slug="sport69", user_id=10, identity="pv:10",
    )
    sid = sess["sid"]
    t = presence.now_ms()

    first = await presence.store.issue_probe(
        sid, 20_000, force=True, event_id=7, now=t,
    )
    assert first and first["n"]
    assert await presence.record_pong(
        sid, first["n"], visibility="visible", mode="focus", cache_ok=True, now=t + 10,
    )

    denied = await presence.store.issue_probe(
        sid, 20_000, force=True, event_id=7, now=t + 20,
    )
    assert (denied["ok"], denied["reason"]) == (False, "budget")

    await presence.request_pulse(7, now=t + 30)
    denied_pulse = await presence.store.issue_probe(
        sid, 20_000, force=True, event_id=7, now=t + 40,
    )
    assert denied_pulse["reason"] == "budget" and denied_pulse["pulse"] is True
    assert presence.store._pulse_active(7, t + 41)  # budget ไม่กิน pulse

    # rate 1/s → หลัง 1 วิมี token คืน
    allowed = await presence.store.issue_probe(
        sid, 20_000, force=True, event_id=7, now=t + 1_040,
    )
    assert allowed and allowed["pulse"] is True
    assert not presence.store._pulse_active(7, t + 1_041)


@pytest.mark.asyncio
async def test_timeout_is_counted_once_and_enters_degraded(monkeypatch):
    presence.reset()
    monkeypatch.setattr(settings, "PRESENCE_NONCE_TTL_SECONDS", 1)
    sess = await presence.open_session(
        event_id=8, slug="sport69", user_id=11, identity="pv:11",
    )
    sid = sess["sid"]
    t = presence.now_ms()
    assert await presence.store.issue_probe(sid, 20_000, force=True, event_id=8, now=t)

    # pending หมดอายุ → นับ timeout 1 ครั้ง แล้วออก probe ใหม่ที่ interval degraded
    expired = await presence.store.issue_probe(
        sid, 20_000, force=True, event_id=8, now=t + 1_001,
    )
    assert expired and expired["degraded"] is True
    rec = await presence.get_session(sid)
    assert rec["timeouts"] == 1 and rec["probe_mode"] == "degraded"

    # ออก probe ซ้ำทันที (pending ยังสด) → ไม่นับ timeout เพิ่ม
    assert await presence.store.issue_probe(
        sid, 20_000, force=True, event_id=8, now=t + 1_002,
    ) is None
    rec = await presence.get_session(sid)
    assert rec["timeouts"] == 1


@pytest.mark.asyncio
async def test_probe_interval_hints_normal_degraded_hidden(monkeypatch):
    presence.reset()
    monkeypatch.setattr(settings, "PRESENCE_NONCE_TTL_SECONDS", 1)
    sess = await presence.open_session(
        event_id=9, slug="sport69", user_id=12, identity="pv:12",
    )
    sid = sess["sid"]
    t = presence.now_ms()
    normal = await presence.store.issue_probe(
        sid, 20_000, force=True, event_id=9, now=t,
    )
    assert normal["interval_ms"] == 20_000 and normal["hidden"] is False

    # hidden มาจาก pong ล่าสุด
    assert await presence.record_pong(
        sid, normal["n"], visibility="hidden", mode="focus", cache_ok=True,
        now=t + 10,
    )
    hidden = await presence.store.issue_probe(
        sid, 20_000, force=True, event_id=9, now=t + 20,
    )
    assert hidden["interval_ms"] == 40_000 and hidden["hidden"] is True

    # session ใหม่ (visible) — timeout 3 รอบ → degraded 12 วิ 2 รอบ แล้วกลับ 20 วิ
    sess2 = await presence.open_session(
        event_id=10, slug="sport69", user_id=13, identity="pv:13",
    )
    sid2 = sess2["sid"]
    await presence.store.issue_probe(sid2, 20_000, force=True, event_id=10, now=t)
    p2 = await presence.store.issue_probe(
        sid2, 20_000, force=True, event_id=10, now=t + 1_021,
    )
    assert p2["interval_ms"] == 12_000 and p2["degraded"] is True
    p3 = await presence.store.issue_probe(
        sid2, 20_000, force=True, event_id=10, now=t + 2_022,
    )
    assert p3["interval_ms"] == 12_000
    p4 = await presence.store.issue_probe(
        sid2, 20_000, force=True, event_id=10, now=t + 3_023,
    )
    assert p4["interval_ms"] == 12_000   # ครบ 3 ครั้งที่ 12 วิ
    p5 = await presence.store.issue_probe(
        sid2, 20_000, force=True, event_id=10, now=t + 4_024,
    )
    assert p5["interval_ms"] == 20_000


# ── ACK budget ─────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_ack_budget_returns_429_with_retry_after(
    monkeypatch, client, student, event_row,
):
    _enable(monkeypatch)
    monkeypatch.setattr(settings, "PRESENCE_EVENT_CONGESTION", True)
    monkeypatch.setattr(settings, "PRESENCE_ACK_BUDGET_PER_SECOND", 0.0)
    monkeypatch.setattr(settings, "PRESENCE_ACK_BUDGET_BURST", 0.0)
    sess = await presence.open_session(
        event_id=event_row["id"], slug="sport69",
        user_id=student["id"], identity=f"sc:{student['student_code']}",
    )
    res = client.post(
        "/api/v1/viewer/events/sport69/cue-ack",
        json={
            "sid": sess["sid"], "ptoken": sess["ptoken"],
            "received_seq": 0, "applied_seq": 0, "stunt_id": None,
            "applied": False, "mode": "list", "cache_ok": True,
        },
    )
    assert res.status_code == 429, res.text
    assert res.headers.get("retry-after") == "1"


# ── pulse endpoint ─────────────────────────────────────────────────

def test_pulse_endpoint_rbac_and_ttl(monkeypatch, client, admin, student, event_row):
    _enable(monkeypatch)
    url = f"/api/v1/events/{event_row['id']}/presence/pulse"
    assert client.post(
        url, headers={"Authorization": f"Bearer {student['token']}"},
    ).status_code == 403
    res = client.post(url, headers={"Authorization": f"Bearer {admin['token']}"})
    assert res.status_code == 204, res.text
    now = presence.now_ms()
    assert presence.store._pulse_active(event_row["id"], now)
    # unknown event
    assert client.post(
        "/api/v1/events/999999/presence/pulse",
        headers={"Authorization": f"Bearer {admin['token']}"},
    ).status_code == 404


def test_pulse_endpoint_gated_by_presence_flag(monkeypatch, client, admin, event_row):
    monkeypatch.setattr(settings, "PRESENCE_ENABLED", False)
    res = client.post(
        f"/api/v1/events/{event_row['id']}/presence/pulse",
        headers={"Authorization": f"Bearer {admin['token']}"},
    )
    assert res.status_code == 404


# ── SSE: budget exhaustion ส่ง sync แทน probe (ไม่ tight loop) ─────

@pytest.mark.asyncio
async def test_sse_budget_exhaustion_sends_sync_not_probe(
    monkeypatch, client, admin, student, event_row, stand_row, palette_row,
    db_pool, test_db_url,
):
    _enable(monkeypatch)
    monkeypatch.setattr(settings, "PRESENCE_EVENT_CONGESTION", True)
    monkeypatch.setattr(settings, "PRESENCE_PROBE_BUDGET_BURST", 0.0)
    monkeypatch.setattr(settings, "PRESENCE_PROBE_BUDGET_PER_SECOND", 0.0)
    _roster(client, admin, event_row, stand_row, student)
    await _publish(client, admin, event_row, stand_row, palette_row, count=1)
    token = client.post(
        "/api/v1/auth/test-session", json={"user_id": student["id"]},
    ).json()["access_token"]

    prev = getattr(app.state, "db_pool", None)
    app.state.db_pool = await asyncpg.create_pool(test_db_url)
    sse = _SseStream("/api/v1/viewer/events/sport69/live", auth=token)
    task = asyncio.ensure_future(app(sse.scope, sse.receive, sse.send))
    try:
        text = await _read_frames(sse, ("event: snapshot", ": hello ", ": sync "))
        assert ": probe " not in text
        assert _extract(text, "hello")["sid"]
    finally:
        sse.disconnect()
        await asyncio.wait_for(task, timeout=5)
        await app.state.db_pool.close()
        app.state.db_pool = prev
