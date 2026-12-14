"""Presence store + protocol (Batch 1, flags off by default).

Unit-level tests use the in-memory store (conftest sets ENV=test).
API-level tests exercise SSE hello/probe, pong, and cue-ack with flags enabled.
"""
import asyncio
import json

import asyncpg
from httpx import ASGITransport, AsyncClient
import pytest

from core import presence
from core.config import settings
from core.live_state_cache import live_state_cache
from main import app
from tests.test_live import _publish


class _SseStream:
    """ASGI harness ที่จำลอง server จริง: request ครั้งเดียว แล้วรอ disconnect.

    ⚠️ `_Sse` เดิมใน test_live คืน `http.request` ซ้ำ ๆ — ใช้กับ BaseHTTPMiddleware
    ที่มีหลาย frame แล้วเจอ "Unexpected message received" จึงใช้ queue นี้แทน
    """

    def __init__(self, path: str, auth: str | None = None):
        headers = [(b"host", b"test")]
        if auth:
            headers.append((b"authorization", f"Bearer {auth}".encode()))
        self.scope = {
            "type": "http", "asgi": {"version": "3.0", "spec_version": "2.3"},
            "http_version": "1.1", "method": "GET", "scheme": "http",
            "path": path, "raw_path": path.encode(), "query_string": b"",
            "root_path": "", "headers": headers,
            "client": ("test", 50000), "server": ("test", 80),
        }
        self.messages = asyncio.Queue()
        self._receive_q: asyncio.Queue = asyncio.Queue()
        self._sent_request = False

    async def receive(self):
        if not self._sent_request:
            self._sent_request = True
            return {"type": "http.request", "body": b"", "more_body": False}
        return await self._receive_q.get()

    async def send(self, msg):
        await self.messages.put(msg)

    def disconnect(self):
        self._receive_q.put_nowait({"type": "http.disconnect"})


def _enable(monkeypatch, **kwargs):
    values = {
        "PRESENCE_ENABLED": True,
        "LIVE_SYNC_ENABLED": True,
        "LIVE_ACK_ENABLED": True,
        "PRESENCE_PING_SECONDS": 0.2,
        "PRESENCE_SYNC_SECONDS": 0.3,
        "STREAM_HEARTBEAT_SECONDS": 0.3,
    }
    values.update(kwargs)
    for key, value in values.items():
        monkeypatch.setattr(settings, key, value)


def _session(now=1_000_000, **overrides):
    rec = {
        "sid": "s1", "event_id": 1, "identity": "pv:1", "closed": 0,
        "last_verified_ms": now - 1000, "visibility": "visible",
        "srtt": 100, "jitter": 10.0, "probes_sent": 5, "timeouts": 0,
    }
    rec.update(overrides)
    return rec


# ── unit: identity / classification / primary ─────────────────────

def test_identity_key_priority():
    assert presence.identity_key(123, "10001") == "pv:123"
    assert presence.identity_key(None, "10001") == "sc:10001"
    assert presence.identity_key(None, None) is None


def test_classification_precedence():
    now = 1_000_000
    # never connected, nothing at all
    assert presence.classify_identity({}, [], now)["state"] == "unknown"
    # HTTP only (never verified) — ห้ามเขียว
    http = presence.classify_identity({"last_http_ms": now - 1000}, [], now)
    assert (http["state"], http["reason"]) == ("degraded", "http_only")
    # open session but no verified pong yet
    unverified = presence.classify_identity({}, [_session(now, last_verified_ms=0)], now)
    assert (unverified["state"], unverified["reason"]) == ("degraded", "unverified")
    # healthy (2 good samples)
    healthy = presence.classify_identity(
        {"ever_connected": 1, "good_streak": 2, "bad_streak": 0},
        [_session(now)], now,
    )
    assert healthy["state"] == "healthy"
    # Phase 5: offline ผูกกับ interval (20 วิ) → max(55, 3×20+8) = 68 วิ
    assert healthy["next_state_at_ms"] == now - 1000 + presence.thresholds_for(
        settings.PRESENCE_PING_SECONDS, "normal",
    )["offline_after_ms"]
    # hidden → yellow even if network metrics are fine
    hidden = presence.classify_identity(
        {"ever_connected": 1, "good_streak": 2, "bad_streak": 0},
        [_session(now, visibility="hidden")], now,
    )
    assert (hidden["state"], hidden["reason"]) == ("degraded", "hidden")
    # stale beyond offline → red; previously connected must not become unknown
    stale = presence.classify_identity(
        {"ever_connected": 1, "good_streak": 2},
        [_session(now - 70_000, last_verified_ms=now - 70_000)], now,
    )
    assert stale["state"] == "unreachable"
    # even if the session was GC'd, identity history keeps it red (not unknown)
    gc = presence.classify_identity(
        {"ever_connected": 1, "last_verified_ms": now - 60_000}, [], now,
    )
    assert gc["state"] == "unreachable"


def test_primary_session_prefers_visible_within_grace():
    now = 1_000_000
    visible = _session(now, sid="v", last_verified_ms=now - 3000)
    hidden = _session(now, sid="h", visibility="hidden", last_verified_ms=now - 1000)
    assert presence.select_primary_session([visible, hidden], now)["sid"] == "v"
    # hidden far fresher than visible (เกิน grace) → hidden becomes primary
    hidden2 = _session(now, sid="h2", visibility="hidden", last_verified_ms=now)
    visible_old = _session(now, sid="v2", last_verified_ms=now - 10_000)
    assert presence.select_primary_session([visible_old, hidden2], now)["sid"] == "h2"


@pytest.mark.asyncio
async def test_probe_nonce_and_pong_lifecycle():
    presence.reset()
    sess = await presence.open_session(
        event_id=1, slug="sport69", user_id=10, identity="pv:10",
    )
    sid, token = sess["sid"], sess["ptoken"]

    probe = await presence.issue_probe(sid, 20000, force=True)
    assert probe and probe["n"]
    # Server-issued timestamp — client ไม่มีทางปลอมได้
    result = await presence.record_pong(
        sid, probe["n"], visibility="visible", mode="focus", cache_ok=True, now=probe["issued_ms"] + 50,
    )
    assert result["ok"] and result["rtt_ms"] == 50
    rec = await presence.get_session(sid)
    assert rec["last_verified_ms"] == probe["issued_ms"] + 50
    assert rec["srtt"] == 50

    # replay = invalid nonce
    replay = await presence.record_pong(
        sid, probe["n"], visibility="visible", mode="focus", cache_ok=True, now=probe["issued_ms"] + 60,
    )
    assert (replay["ok"], replay["reason"]) == (False, "invalid_nonce")

    # evidence สด → issue_probe ข้าม (ไม่ยิงซ้ำ)
    assert await presence.issue_probe(sid, 20000) is None

    # expired nonce → timeouts++
    expired = await presence.issue_probe(sid, 20000, force=True)
    late = await presence.record_pong(
        sid, expired["n"], visibility="visible", mode="focus", cache_ok=True,
        now=expired["expires_ms"] + 1,
    )
    assert (late["ok"], late["reason"]) == (False, "expired")
    rec = await presence.get_session(sid)
    assert rec["timeouts"] >= 1

    # token ต้องตรง session; แก้ 1 ตัวอักษร = ไม่ผ่าน
    assert presence.verify_session_token(token, rec)
    assert not presence.verify_session_token(token[:-1] + ("a" if token[-1] != "a" else "b"), rec)


@pytest.mark.asyncio
async def test_ack_same_seq_upgrade_and_historical_state():
    presence.reset()
    sess = await presence.open_session(
        event_id=1, slug="sport69", user_id=10, identity="pv:10",
    )
    sid = sess["sid"]

    # ได้รับ seq 5 แต่ยังไม่แสดง
    await presence.record_cue_ack(
        sid, received_seq=5, applied_seq=0, stunt_id=None, applied=False,
        mode="list", cache_ok=True, now=1_000_000,
    )
    rec = await presence.get_session(sid)
    assert rec["received_seq"] == 5 and rec["applied_seq"] == 0 and rec["live_displayed"] == 0

    # แสดง seq 5 → applied=true (same-seq upgrade)
    await presence.record_cue_ack(
        sid, received_seq=5, applied_seq=5, stunt_id=123, applied=True,
        mode="focus", cache_ok=True, now=1_000_001,
    )
    rec = await presence.get_session(sid)
    assert rec["applied_seq"] == 5 and rec["live_displayed"] == 1

    # ผู้ใช้เลื่อนไปดูฉากอื่น (manual) → historical ยังอยู่ แต่ live_displayed=0
    await presence.record_cue_ack(
        sid, received_seq=5, applied_seq=5, stunt_id=123, applied=False,
        mode="focus", cache_ok=True, now=1_000_002,
    )
    rec = await presence.get_session(sid)
    assert rec["applied_seq"] == 5 and rec["live_displayed"] == 0

    # กลับมาแสดงฉากสด seq เดิม → same-seq reapply
    await presence.record_cue_ack(
        sid, received_seq=5, applied_seq=5, stunt_id=123, applied=True,
        mode="focus", cache_ok=True, now=1_000_003,
    )
    rec = await presence.get_session(sid)
    assert rec["live_displayed"] == 1 and rec["applied_seq"] == 5

    # received_seq เก่ากว่า ห้ามทับ
    await presence.record_cue_ack(
        sid, received_seq=3, applied_seq=3, stunt_id=100, applied=True,
        mode="focus", cache_ok=True, now=1_000_004,
    )
    rec = await presence.get_session(sid)
    assert rec["received_seq"] == 5 and rec["applied_seq"] == 5


@pytest.mark.asyncio
async def test_snapshot_keeps_ever_connected_after_gc():
    presence.reset()
    sess = await presence.open_session(
        event_id=1, slug="sport69", user_id=10, identity="pv:10",
    )
    sid = sess["sid"]
    probe = await presence.issue_probe(sid, 20000, force=True)
    await presence.record_pong(
        sid, probe["n"], visibility="visible", mode="focus", cache_ok=True,
        now=probe["issued_ms"] + 10,
    )
    # จำลอง session GC: ลบ session ออก แต่ identity record อยู่
    presence.store._sessions.pop(sid, None)
    snap = await presence.snapshot(1, now=presence.now_ms() + 120_000)
    item = next(i for i in snap["identities"] if i["identity"] == "pv:10")
    assert item["ever_connected"] is True
    assert item["state"] == "unreachable"  # ไม่ใช่ unknown


@pytest.mark.asyncio
async def test_clean_disconnect_is_unreachable_immediately():
    presence.reset()
    sess = await presence.open_session(
        event_id=1, slug="sport69", user_id=10, identity="pv:10",
    )
    sid = sess["sid"]
    probe = await presence.issue_probe(sid, 20000, force=True)
    await presence.record_pong(
        sid, probe["n"], visibility="visible", mode="focus", cache_ok=True,
        now=probe["issued_ms"] + 10,
    )
    await presence.close_session(sid)
    snap = await presence.snapshot(1, now=presence.now_ms())
    item = next(i for i in snap["identities"] if i["identity"] == "pv:10")
    assert (item["state"], item["reason"]) == ("unreachable", "disconnected")


# ── API: flags / SSE / pong / ack ─────────────────────────────────

def _roster(client, admin, event_row, stand_row, student):
    r = client.post(
        f"/api/v1/events/{event_row['id']}/rosters",
        json={
            "stand_id": stand_row["id"], "row_index": 0, "col_index": 0,
            "student_name": "Student", "student_code": student["student_code"],
        },
        headers={"Authorization": f"Bearer {admin['token']}"},
    )
    assert r.status_code == 200, r.text


async def _read_frames(sse, wanted: tuple[str, ...], timeout=5.0) -> str:
    text = ""
    deadline = asyncio.get_event_loop().time() + timeout
    while asyncio.get_event_loop().time() < deadline:
        remaining = deadline - asyncio.get_event_loop().time()
        msg = await asyncio.wait_for(sse.messages.get(), timeout=remaining)
        if "body" in msg:
            text += msg["body"].decode()
        if all(w in text for w in wanted):
            return text
    raise AssertionError(f"ไม่พบ frame ที่ต้องการ: {wanted}\n{text}")


def _extract(text: str, name: str) -> dict:
    for line in text.splitlines():
        if line.startswith(f": {name} "):
            return json.loads(line[len(f": {name} "):])
    raise AssertionError(f"ไม่พบ {name} frame")


@pytest.mark.asyncio
async def test_sse_hello_probe_pong(
    monkeypatch, client, admin, student, event_row, stand_row, palette_row, db_pool, test_db_url,
):
    _enable(monkeypatch)
    _roster(client, admin, event_row, stand_row, student)
    await _publish(client, admin, event_row, stand_row, palette_row, count=1)
    token = client.post(
        "/api/v1/auth/test-session", json={"user_id": student["id"]},
    ).json()["access_token"]

    opened = client.post(
        f"/api/v1/events/{event_row['id']}/attendance/rounds",
        headers={"Authorization": f"Bearer {admin['token']}"},
    )
    assert opened.status_code == 201, opened.text
    round_id = opened.json()["id"]

    prev = getattr(app.state, "db_pool", None)
    app.state.db_pool = await asyncpg.create_pool(test_db_url)
    sse = _SseStream("/api/v1/viewer/events/sport69/live", auth=token)
    task = asyncio.ensure_future(app(sse.scope, sse.receive, sse.send))
    try:
        text = await _read_frames(sse, ("event: snapshot", ": hello ", ": probe "))
        hello = _extract(text, "hello")
        probe = _extract(text, "probe")
        assert hello["sid"] == probe["sid"]
        assert probe["live"]["live_seq"] >= 1
        assert hello["ack_enabled"] is True

        # Send both requests from the same loop as the SSE stream and its asyncpg pool.
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as local_client:
            r = await local_client.post(
                "/api/v1/viewer/events/sport69/presence/pong",
                json={
                    "sid": probe["sid"], "ptoken": probe["ptoken"], "n": probe["n"],
                    "visibility": "visible", "mode": "focus", "cache_ok": True,
                },
            )
            assert r.status_code == 204, r.text
            rec = await presence.get_session(probe["sid"])
            assert rec["last_verified_ms"] > 0
            assert await db_pool.fetchval(
                "SELECT count(*) FROM attendance_network_samples WHERE round_id = $1", round_id,
            ) == 1

            # invalid token
            bad = await local_client.post(
                "/api/v1/viewer/events/sport69/presence/pong",
                json={
                    "sid": probe["sid"], "ptoken": probe["ptoken"][:-1] + "x", "n": "nope",
                    "visibility": "visible", "mode": "focus", "cache_ok": True,
                },
            )
            assert bad.status_code == 401
    finally:
        sse.disconnect()
        await asyncio.wait_for(task, timeout=5)
        await app.state.db_pool.close()
        app.state.db_pool = prev


@pytest.mark.asyncio
async def test_cue_ack_api(
    monkeypatch, client, admin, student, event_row, stand_row, palette_row, db_pool,
):
    _enable(monkeypatch)
    _roster(client, admin, event_row, stand_row, student)
    await _publish(client, admin, event_row, stand_row, palette_row, count=1)

    sess = await presence.open_session(
        event_id=event_row["id"], slug="sport69",
        user_id=student["id"], identity=f"sc:{student['student_code']}",
    )
    live = client.get(
        f"/api/v1/events/{event_row['id']}/live",
        headers={"Authorization": f"Bearer {admin['token']}"},
    ).json()
    live_seq = live["live_seq"]
    live_stunt = live["current_stunt_id"]
    assert live_seq >= 1 and live_stunt is not None
    # ใส่ authoritative state ลง cache ตรง ๆ (ไม่ต้องพึ่ง SSE loop)
    live_state_cache.update(event_row["id"], {
        "current_stunt_id": live_stunt, "current_index": live["current_index"],
        "total": live["total"], "published_version": live["published_version"],
        "is_active": live["is_active"], "live_seq": live_seq,
    })

    def ack(**overrides):
        body = {
            "sid": sess["sid"], "ptoken": sess["ptoken"],
            "received_seq": live_seq, "applied_seq": live_seq, "stunt_id": live_stunt,
            "applied": True, "mode": "focus", "cache_ok": True,
        }
        body.update(overrides)
        return client.post("/api/v1/viewer/events/sport69/cue-ack", json=body)

    assert ack().status_code == 204
    rec = await presence.get_session(sess["sid"])
    assert rec["received_seq"] == live_seq
    assert rec["applied_seq"] == live_seq
    assert rec["live_displayed"] == 1

    # same-seq: เลิกแสดง (manual) แล้วกลับมาแสดง → upgrade ได้
    assert ack(applied=False, applied_seq=live_seq).status_code == 204
    rec = await presence.get_session(sess["sid"])
    assert rec["live_displayed"] == 0 and rec["applied_seq"] == live_seq
    assert ack(applied=True, applied_seq=live_seq).status_code == 204
    rec = await presence.get_session(sess["sid"])
    assert rec["live_displayed"] == 1

    # future seq → 409 (refresh จาก DB แล้วก็ยังอนาคต)
    assert ack(received_seq=live_seq + 1, applied_seq=live_seq + 1).status_code == 409
    # applied_seq > received_seq → 422
    assert ack(received_seq=live_seq, applied_seq=live_seq + 1).status_code == 422
    # stunt mismatch ที่ seq ปัจจุบัน → 409
    assert ack(stunt_id=live_stunt + 1).status_code == 409


@pytest.mark.asyncio
async def test_my_seat_with_presence_enabled(
    monkeypatch, client, admin, student, event_row, stand_row, palette_row,
):
    """regression: my-seat ต้องมี pirivoice_user_id ในแถว roster เมื่อเปิด presence.

    เดิม query ของ my_seat ไม่ select คอลัมน์นี้ ⇒ KeyError → 500 ทุกครั้งที่นักเรียนเปิดหน้า
    หลังเปิด PRESENCE_ENABLED=true บน staging (2026-12-09).
    """
    _enable(monkeypatch)
    await _publish(client, admin, event_row, stand_row, palette_row, count=1)
    _roster(client, admin, event_row, stand_row, student)

    res = client.get(
        f"/api/v1/viewer/events/{event_row['slug']}/my-seat",
        headers={"Authorization": f"Bearer {student['token']}"},
    )
    assert res.status_code == 200, res.text
    assert res.json()["row_label"] == "A"
    # HTTP evidence ถูกบันทึก (ไม่ทำให้ request ล้ม)
    assert (event_row["id"], f"sc:{student['student_code']}") in presence.store._act


@pytest.mark.asyncio
async def test_features_disabled_by_default(client, admin, student, event_row):
    """flag off = endpoint 404 และ SSE ไม่มี hello/probe (behavior เดิม)."""
    assert settings.PRESENCE_ENABLED is False
    assert settings.LIVE_ACK_ENABLED is False

    r = client.post(
        "/api/v1/viewer/events/sport69/presence/pong",
        json={
            "sid": "sid-12345678", "ptoken": "12345678.x", "n": "abcd",
            "visibility": "visible", "mode": "list", "cache_ok": False,
        },
    )
    assert r.status_code == 404
    r = client.post(
        "/api/v1/viewer/events/sport69/cue-ack",
        json={
            "sid": "sid-12345678", "ptoken": "12345678.x", "received_seq": 1,
            "applied_seq": 0, "stunt_id": None, "applied": False,
            "mode": "list", "cache_ok": False,
        },
    )
    assert r.status_code == 404
