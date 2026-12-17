"""B1b — review the whole event without starting live, publishing or rewriting its queue."""
import pytest


def _headers(actor):
    return {"Authorization": f"Bearer {actor['token']}"}


async def _state(pool, event_id):
    async with pool.acquire() as conn:
        return (
            await conn.fetchrow("SELECT * FROM events WHERE id=$1", event_id),
            await conn.fetch("SELECT * FROM stunts WHERE event_id=$1 ORDER BY id", event_id),
            await conn.fetch("SELECT * FROM live_queue WHERE event_id=$1 ORDER BY position", event_id),
            await conn.fetchval("SELECT count(*) FROM audit_logs"),
        )


@pytest.mark.asyncio
async def test_review_existing_queue_and_first_publish(client, db_pool, admin, designer,
                                                       event_with_palettes, stand_row, palette_row):
    eid = event_with_palettes["id"]
    base = f"/api/v1/events/{eid}"
    headers = _headers(admin)
    south = client.post(f"{base}/stands", headers=headers, json={"name": "ใต้", "rows": 2, "cols": 3})
    assert south.status_code == 200
    ids = []
    for code, stand, side, order in [
        ("P24", stand_row, "B", 3), ("P16", stand_row, "A", 1), ("P03", south.json(), "B", 2),
    ]:
        response = client.post(f"{base}/stunts", headers=headers, json={
            "code": code, "title": code, "stand_id": stand["id"], "side": side, "order_index": order,
        })
        assert response.status_code == 200, response.text
        ids.append(response.json()["id"])
    before = await _state(db_pool, eid)
    response = client.get(f"{base}/publish-review", headers=_headers(designer))
    assert response.status_code == 200, response.text
    assert "no-store" in response.headers["cache-control"]
    first = response.json()
    assert first["projected_version"] == before[0]["version"]
    assert first["published_version"] == 0 and not first["public_access_enabled"]
    assert first["queue_source"] == "library" and first["queue_count"] == 3
    assert [(s["code"], s["queue_number"]) for s in first["scenes"]] == [
        ("P16", 1), ("P03", 2), ("P24", 3),
    ]
    assert first["palettes"] == [
        {"side": side, "name": palette_row["name"], "color_count": 2} for side in ("A", "B")
    ]
    assert await _state(db_pool, eid) == before

    assert client.put(f"{base}/queue", headers=headers, json={"order": [ids[2], ids[1]]}).status_code == 200
    published = client.post(f"{base}/publish", headers=headers)
    assert published.status_code == 200
    await db_pool.execute("UPDATE stunts SET status='ready' WHERE id=$1", ids[0])
    await db_pool.execute("UPDATE events SET viewer_locked=true, live_viewer_locked=true WHERE id=$1", eid)
    before = await _state(db_pool, eid)
    assert before[0]["live_is_active"]
    review = client.get(f"{base}/publish-review", headers=headers).json()
    assert review["published_version"] == published.json()["published_version"]
    assert review["viewer_locked"] and review["live_viewer_locked"]
    assert review["queue_source"] == "existing" and review["queue_count"] == 2
    assert review["invalid_queue_count"] == 0
    assert [(s["code"], s["stand_name"], s["side"], s["status"], s["queue_number"])
            for s in review["scenes"]] == [
        ("P16", stand_row["name"], "A", "published", 2),
        ("P03", "ใต้", "B", "published", 1),
        ("P24", stand_row["name"], "B", "ready", None),
    ]
    assert await _state(db_pool, eid) == before


@pytest.mark.asyncio
async def test_review_scope_empty_and_broken_queue(client, db_pool, admin, student, staff, event_row, stand_row):
    eid = event_row["id"]
    base = f"/api/v1/events/{eid}"
    url = f"{base}/publish-review"
    for actor in (staff, student):
        assert client.get(url, headers=_headers(actor)).status_code == 403
    headers = _headers(admin)
    empty = client.get(url, headers=headers).json()
    assert empty["scenes"] == [] and empty["projected_version"] is None
    assert all(item["name"] is None and item["color_count"] == 0 for item in empty["palettes"])
    other = client.post(f"{base}/duplicate", headers=headers, json={"name": "other"}).json()
    for event_id, code in [(eid, "LOCAL"), (eid, "REMOVED"), (other["id"], "PRIVATE")]:
        result = client.post(f"/api/v1/events/{event_id}/stunts", headers=headers,
                             json={"title": code, "code": code})
        assert result.status_code == 200, result.text
        if code != "LOCAL":
            await db_pool.execute("INSERT INTO live_queue(event_id,position,stunt_id) VALUES($1,$2,$3)",
                                  eid, 0 if code == "REMOVED" else 1, result.json()["id"])
    await db_pool.execute("UPDATE stunts SET deleted_at=now() WHERE event_id=$1 AND code='REMOVED'", eid)
    before = await _state(db_pool, eid)
    response = client.get(url, headers=headers)
    assert response.status_code == 200, response.text
    review = response.json()
    assert review["queue_source"] == "existing" and review["invalid_queue_count"] == 2
    assert [s["code"] for s in review["scenes"]] == ["LOCAL"]
    assert review["scenes"][0]["queue_number"] is None
    assert "PRIVATE" not in response.text and "REMOVED" not in response.text
    assert await _state(db_pool, eid) == before
    await db_pool.execute("UPDATE events SET deleted_at=now() WHERE id=$1", eid)
    assert client.get(url, headers=headers).status_code == 404
