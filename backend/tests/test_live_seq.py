"""Phase 0 — live_seq foundation (publish/advance/queue + trigger for old replicas)."""
import pytest

from tests.test_live import _publish


def _live(client, admin, event_row):
    return client.get(
        f"/api/v1/events/{event_row['id']}/live",
        headers={"Authorization": f"Bearer {admin['token']}"},
    )


@pytest.mark.asyncio
async def test_live_seq_bumps_on_publish_advance_and_queue(
    client, admin, event_row, stand_row, palette_row,
):
    await _publish(client, admin, event_row, stand_row, palette_row, count=3)

    first = _live(client, admin, event_row).json()
    assert first["live_seq"] >= 1

    assert client.post(
        f"/api/v1/events/{event_row['id']}/live/advance",
        json={"action": "next"},
        headers={"Authorization": f"Bearer {admin['token']}"},
    ).status_code == 200
    second = _live(client, admin, event_row).json()
    assert second["live_seq"] > first["live_seq"]

    queue = client.get(
        f"/api/v1/events/{event_row['id']}/queue",
        headers={"Authorization": f"Bearer {admin['token']}"},
    ).json()
    order = [item["stunt_id"] for item in queue]
    assert client.put(
        f"/api/v1/events/{event_row['id']}/queue",
        json={"order": order},
        headers={"Authorization": f"Bearer {admin['token']}"},
    ).status_code == 200
    third = _live(client, admin, event_row).json()
    # live_queue trigger ต้อง bump แม้ลำดับไม่เปลี่ยน (delete + insert)
    assert third["live_seq"] > second["live_seq"]


@pytest.mark.asyncio
async def test_live_seq_trigger_bumps_for_old_replica_writers(
    client, admin, event_row, stand_row, palette_row, db_pool,
):
    """Replica เก่าที่ไม่รู้จัก live_seq ยังต้อง bump ผ่าน DB trigger."""
    await _publish(client, admin, event_row, stand_row, palette_row, count=1)

    async with db_pool.acquire() as conn:
        before = await conn.fetchval(
            "SELECT live_seq FROM events WHERE id = $1", event_row["id"],
        )
        await conn.execute(
            "UPDATE events SET live_is_active = NOT live_is_active WHERE id = $1",
            event_row["id"],
        )
        after = await conn.fetchval(
            "SELECT live_seq FROM events WHERE id = $1", event_row["id"],
        )
    assert after == before + 1


def test_live_state_cache_ignores_old_replica_payload_without_seq():
    """Rolling: payload จาก replica เก่าไม่มี live_seq → ไม่ใช้เป็น cache (ให้อ่าน DB)."""
    from core.live_state_cache import live_state_cache

    live_state_cache.reset()
    live_state_cache.update(9, {"live_seq": 5, "current_stunt_id": 1})
    live_state_cache.update(9, {"current_stunt_id": 2})
    cached = live_state_cache.peek(9)
    assert cached["live_seq"] == 5
    assert cached["current_stunt_id"] == 1


@pytest.mark.asyncio
async def test_publish_invalidates_live_state_cache(
    client, admin, event_row, stand_row, palette_row,
):
    from core.live_state_cache import live_state_cache

    live_state_cache.update(event_row["id"], {"live_seq": 99, "current_stunt_id": 1})
    await _publish(client, admin, event_row, stand_row, palette_row, count=1)
    assert live_state_cache.peek(event_row["id"]) is None
