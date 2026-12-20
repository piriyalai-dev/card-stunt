"""Live sync: advance RBAC + Redis Pub/Sub hub (multiplexed) + viewer SSE."""
import asyncio
import json

import asyncpg
import pytest

from core.live_stream import LiveHub, StreamAtCapacity
from main import app


async def _publish(client, admin, event_row, stand_row, palette_row, count=3):
    """สร้าง + publish event พร้อม stunts จำนวน count."""
    for i in range(count):
        assert client.post(f"/api/v1/events/{event_row['id']}/stunts",
                           json={"code": f"S{i}", "title": f"ฉาก {i}"},
                           headers={"Authorization": f"Bearer {admin['token']}"}).status_code == 200
    assert client.post(f"/api/v1/events/{event_row['id']}/publish",
                       headers={"Authorization": f"Bearer {admin['token']}"}).status_code == 200


async def _add_member(pool, event_id, user_id, role):
    async with pool.acquire() as conn:
        await conn.execute(
            "INSERT INTO event_members (event_id, user_id, role) VALUES ($1,$2,$3)"
            " ON CONFLICT (event_id, user_id) DO NOTHING",
            event_id, user_id, role,
        )


@pytest.mark.asyncio
async def test_advance_next_prev(client, admin, event_row, stand_row, palette_row):
    await _publish(client, admin, event_row, stand_row, palette_row)
    r = client.post(f"/api/v1/events/{event_row['id']}/live/advance", json={"action": "next"},
                    headers={"Authorization": f"Bearer {admin['token']}"})
    assert r.status_code == 200, r.text
    assert r.json()["current_index"] == 1
    r = client.post(f"/api/v1/events/{event_row['id']}/live/advance", json={"action": "prev"},
                    headers={"Authorization": f"Bearer {admin['token']}"})
    assert r.json()["current_index"] == 0


@pytest.mark.asyncio
async def test_advance_rbac(client, admin, designer, staff, event_row, stand_row, palette_row, db_pool):
    await _publish(client, admin, event_row, stand_row, palette_row, count=1)
    await _add_member(db_pool, event_row["id"], staff["id"], "staff")
    # staff (CONTROL_LIVE + member ของ event) ทำได้
    assert client.post(f"/api/v1/events/{event_row['id']}/live/advance", json={"action": "next"},
                       headers={"Authorization": f"Bearer {staff['token']}"}).status_code == 200
    # designer ⊃ staff (มี CONTROL_LIVE) ทำได้
    assert client.post(f"/api/v1/events/{event_row['id']}/live/advance", json={"action": "next"},
                       headers={"Authorization": f"Bearer {designer['token']}"}).status_code == 200


# ── hub: Redis Pub/Sub multiplexed (in-memory fallback สำหรับ test) ─

@pytest.mark.asyncio
async def test_hub_broadcast_two_queues(monkeypatch):
    from core.config import settings
    monkeypatch.setattr(settings, "REDIS_URL", "")
    monkeypatch.setattr(settings, "ENV", "test")
    h = LiveHub()
    await h.start()
    q1 = h.subscribe(5)
    q2 = h.subscribe(5)
    payload = {"current_stunt_id": 3, "current_index": 1, "total": 4,
               "published_version": 1, "is_active": True}
    await h.publish(5, payload)
    # 2 subscriber queues ต้องได้ payload เดียวกัน (fan-out ต่อ replica)
    assert q1.get_nowait() == payload
    assert q2.get_nowait() == payload
    h.unsubscribe(5, q1)
    h.unsubscribe(5, q2)
    await h.stop()


@pytest.mark.asyncio
async def test_hub_capacity():
    h = LiveHub(max_subscribers=1)
    h.subscribe(1)
    assert h.at_capacity(2) is True
    with pytest.raises(StreamAtCapacity):
        h.subscribe(2)


@pytest.mark.asyncio
async def test_hub_cross_loop_publish_and_fanout():
    """LiveHub ต้อง publish และ fan-out ข้าม event loop ได้โดยไม่ติด loop mismatch."""
    import concurrent.futures
    import threading
    from core.config import settings

    h = LiveHub(channel_prefix="pixelstand:test_cross_loop")
    ready = threading.Event()
    stop_ev = threading.Event()
    bg_loop_holder: list[asyncio.AbstractEventLoop] = []

    def _run_bg():
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        bg_loop_holder.append(loop)

        async def _runner():
            await h.start()
            await h.publish(99, {"kind": "warmup"})
            ready.set()
            while not stop_ev.is_set():
                await asyncio.sleep(0.02)
            await h.stop()

        try:
            loop.run_until_complete(_runner())
        finally:
            loop.close()

    t = threading.Thread(target=_run_bg, daemon=True)
    t.start()
    try:
        assert ready.wait(timeout=5)
        q = h.subscribe(99)
        try:
            if settings.REDIS_URL:
                await asyncio.sleep(0.1)
            payload = {"kind": "cross.loop", "n": 1}
            # Publish from the test loop after the background loop already created a publish conn.
            await h.publish(99, payload)
            got = await asyncio.wait_for(q.get(), timeout=5)
            assert got == payload

            # Also verify cross-loop fanout from background loop -> test loop queue.
            payload2 = {"kind": "cross.loop", "n": 2}
            fut: concurrent.futures.Future = asyncio.run_coroutine_threadsafe(
                h.publish(99, payload2), bg_loop_holder[0],
            )
            fut.result(timeout=5)
            got2 = await asyncio.wait_for(q.get(), timeout=5)
            assert got2 == payload2
        finally:
            h.unsubscribe(99, q)
    finally:
        stop_ev.set()
        t.join(timeout=5)


# ── SSE endpoint (raw ASGI driver — TestClient deadlocks) ──────────

class _Sse:
    def __init__(self, path, auth=None):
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
        self._request_sent = False
        self._disconnected = asyncio.Event()

    async def receive(self):
        # A GET has one final request body. Subsequent reads wait for disconnect.
        if not self._request_sent:
            self._request_sent = True
            return {"type": "http.request", "body": b"", "more_body": False}
        await self._disconnected.wait()
        return {"type": "http.disconnect"}

    async def send(self, msg):
        await self.messages.put(msg)

    def disconnect(self):
        self._disconnected.set()


@pytest.mark.asyncio
async def test_viewer_sse_snapshot(client, admin, student, event_row, stand_row, palette_row, db_pool, test_db_url):
    # roster ผูก student_code ของ student + publish (ต้องอยู่ใน roster ถึงจะเปิด viewer SSE ได้)
    assert client.post(f"/api/v1/events/{event_row['id']}/rosters",
                       json={"stand_id": stand_row["id"], "row_index": 0, "col_index": 0,
                             "student_name": "Student", "student_code": "10001"},
                       headers={"Authorization": f"Bearer {admin['token']}"}).status_code == 200
    await _publish(client, admin, event_row, stand_row, palette_row, count=1)
    token = client.post("/api/v1/auth/test-session", json={"user_id": student["id"]}).json()["access_token"]

    prev = getattr(app.state, "db_pool", None)
    app.state.db_pool = await asyncpg.create_pool(test_db_url)
    sse = _Sse("/api/v1/viewer/events/sport69/live", auth=token)
    task = asyncio.ensure_future(app(sse.scope, sse.receive, sse.send))
    try:
        msg = await asyncio.wait_for(sse.messages.get(), timeout=5)
        assert msg["type"] == "http.response.start"
        body_msg = await asyncio.wait_for(sse.messages.get(), timeout=5)
        data = body_msg.get("body", b"").decode()
        assert "event: snapshot" in data
        assert "current_stunt_id" in data
        assert "live_seq" in data
        assert json.loads(data.split("data: ", 1)[1])["viewer_locked"] is False
        # payload ตัด stunt_ids/event_id (ล็อกดาวน์)
        assert "stunt_ids" not in data
        assert "slug" not in data
    finally:
        sse.disconnect()
        try:
            await asyncio.wait_for(task, timeout=5)
        finally:
            pool = app.state.db_pool
            app.state.db_pool = prev
            await pool.close()


@pytest.mark.asyncio
async def test_viewer_lock_persists_and_follows_live_cue(
    client, admin, student, event_row, stand_row, palette_row, db_pool,
):
    from services.live_service import get_live_state_viewer

    event_id = event_row["id"]
    live_path = f"/api/v1/events/{event_id}/live"
    lock_path = f"{live_path}/viewer-lock"
    headers = {"Authorization": f"Bearer {admin['token']}"}
    student_token = client.post("/api/v1/auth/test-session", json={"user_id": student["id"]}).json()["access_token"]
    assert client.put(lock_path, json={"locked": True}, headers=headers).status_code == 400
    await _publish(client, admin, event_row, stand_row, palette_row, count=2)
    initial = client.get(live_path, headers=headers).json()

    forbidden = client.put(lock_path, json={"locked": True}, headers={"Authorization": f"Bearer {student_token}"})
    assert forbidden.status_code == 403
    assert not await db_pool.fetchval("SELECT live_viewer_locked FROM events WHERE id = $1", event_id)

    response = client.put(lock_path, json={"locked": True}, headers=headers)
    assert response.status_code == 200, response.text
    locked = response.json()
    assert locked["current_stunt_id"] == initial["current_stunt_id"]
    assert locked["live_seq"] == initial["live_seq"] + 1
    assert await db_pool.fetchval("SELECT live_viewer_locked FROM events WHERE id = $1", event_id)
    assert (await get_live_state_viewer(db_pool, event_id))["viewer_locked"] is True
    repeated = client.put(lock_path, json={"locked": True}, headers=headers).json()
    assert repeated["live_seq"] == locked["live_seq"]

    advanced = client.post(f"{live_path}/advance", json={"action": "next"}, headers=headers).json()
    viewer_state = await get_live_state_viewer(db_pool, event_id)
    assert viewer_state["viewer_locked"] is True
    assert viewer_state["current_stunt_id"] == advanced["current_stunt_id"] != locked["current_stunt_id"]

    unlocked = client.put(lock_path, json={"locked": False}, headers=headers).json()
    assert not await db_pool.fetchval("SELECT live_viewer_locked FROM events WHERE id = $1", event_id)
    assert unlocked["live_seq"] == advanced["live_seq"] + 1
    assert (await get_live_state_viewer(db_pool, event_id))["viewer_locked"] is False


@pytest.mark.asyncio
async def test_hub_subject_filtered_fanout(monkeypatch):
    """Private subject invalidation must wake only the matching queue."""
    from core.config import settings
    monkeypatch.setattr(settings, "REDIS_URL", "")
    monkeypatch.setattr(settings, "ENV", "test")
    h = LiveHub()
    await h.start()
    q_a = h.subscribe(5, subject_key="sc:10001")
    q_b = h.subscribe(5, subject_key="sc:10002")
    q_all = h.subscribe(5)
    payload = {"kind": "own.changed", "subject_key": "sc:10001", "ready": True, "revision": 1}
    await h.publish(5, payload)
    assert q_a.get_nowait() == payload
    assert q_b.empty()
    assert q_all.get_nowait() == payload  # unfiltered / legacy subscribers keep receiving
    for q in (q_a, q_b, q_all):
        h.unsubscribe(5, q)
    await h.stop()
