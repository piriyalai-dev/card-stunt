"""วงจรชีวิตของงานแสตนเชียร์ — delete cascade · duplicate · publish · mode · version."""
import pytest


def _h(token):
    return {"Authorization": f"Bearer {token}"}


async def _full_event(client, admin):
    """สร้าง event cheering + stand 2×2 + props/actions/section/frame/track/clip/lyric/live."""
    h = _h(admin["token"])
    ev = client.post("/api/v1/events", json={"name": "แสตนเต็ม", "project_mode": "cheering_stand"},
                     headers=h).json()
    stand = client.post(f"/api/v1/events/{ev['id']}/stands",
                        json={"name": "ส", "rows": 2, "cols": 2}, headers=h).json()
    p1 = client.post(f"/api/v1/events/{ev['id']}/props", json={"name": "แดง", "color_hex": "#ff0000"},
                     headers=h).json()
    p2 = client.post(f"/api/v1/events/{ev['id']}/props", json={"name": "เขียว", "color_hex": "#00ff00"},
                     headers=h).json()
    act = client.post(f"/api/v1/events/{ev['id']}/actions", json={"name": "โบก"}, headers=h).json()
    sec = client.post(f"/api/v1/events/{ev['id']}/sections", json={"code": "01", "title": "เปิด"},
                      headers=h).json()
    frame = client.post(f"/api/v1/sections/{sec['id']}/frames",
                        json={"name": "F1", "grid_data": [p1["id"], p2["id"], None, None]},
                        headers=h).json()
    track = client.post(f"/api/v1/sections/{sec['id']}/tracks", json={"name": "T1"}, headers=h).json()
    clip = client.post(f"/api/v1/tracks/{track['id']}/clips",
                       json={"action_id": act["id"], "target_type": "global",
                             "start_ms": 0, "duration_ms": 500}, headers=h).json()
    lyric = client.post(f"/api/v1/sections/{sec['id']}/lyrics",
                        json={"text": "ลา", "kind": "lyric", "start_ms": 0, "duration_ms": 500},
                        headers=h).json()
    client.post(f"/api/v1/events/{ev['id']}/cheering-live",
                json={"section_id": sec["id"], "frame_index": 0, "is_active": True}, headers=h)
    return {"event": ev, "stand": stand, "pa": p1, "pb": p2, "action": act,
            "section": sec, "frame": frame, "track": track, "clip": clip, "lyric": lyric}


@pytest.mark.asyncio
async def test_delete_cheering_event_cascades(client, admin, db_pool):
    s = await _full_event(client, admin)
    eid = s["event"]["id"]
    assert client.delete(f"/api/v1/events/{eid}", headers=_h(admin["token"])).status_code == 200

    async with db_pool.acquire() as conn:
        assert await conn.fetchval("SELECT deleted_at FROM events WHERE id = $1", eid) is not None
        assert await conn.fetchval("SELECT deleted_at FROM sections WHERE id = $1", s["section"]["id"]) is not None
        assert await conn.fetchval("SELECT deleted_at FROM frames WHERE id = $1", s["frame"]["id"]) is not None
        assert await conn.fetchval("SELECT deleted_at FROM props WHERE id = $1", s["pa"]["id"]) is not None
        assert await conn.fetchval("SELECT deleted_at FROM actions WHERE id = $1", s["action"]["id"]) is not None
        assert await conn.fetchval("SELECT count(*) FROM action_tracks WHERE id = $1", s["track"]["id"]) == 0
        assert await conn.fetchval("SELECT count(*) FROM action_clips WHERE id = $1", s["clip"]["id"]) == 0
        assert await conn.fetchval("SELECT count(*) FROM lyric_clips WHERE id = $1", s["lyric"]["id"]) == 0
        assert await conn.fetchval("SELECT count(*) FROM cheering_live WHERE event_id = $1", eid) == 0


@pytest.mark.asyncio
async def test_duplicate_cheering_remaps_timeline(client, admin):
    s = await _full_event(client, admin)
    h = _h(admin["token"])
    r = client.post(f"/api/v1/events/{s['event']['id']}/duplicate",
                    json={"name": "แสตนก๊อป", "slug": "cheer-copy"}, headers=h)
    assert r.status_code == 200, r.text
    new_id = r.json()["id"]

    new_props = {p["name"]: p["id"] for p in client.get(f"/api/v1/events/{new_id}/props", headers=h).json()}
    new_actions = {a["name"]: a["id"] for a in client.get(f"/api/v1/events/{new_id}/actions", headers=h).json()}
    assert set(new_props) == {"แดง", "เขียว"}
    assert set(new_actions) == {"โบก"}

    sections = client.get(f"/api/v1/events/{new_id}/sections", headers=h).json()
    assert len(sections) == 1
    new_sec = sections[0]["id"]

    frames = client.get(f"/api/v1/sections/{new_sec}/frames", headers=h).json()
    assert len(frames) == 1
    grid = frames[0]["grid_data"]
    assert grid[0] == new_props["แดง"] and grid[1] == new_props["เขียว"]
    assert s["pa"]["id"] not in grid and s["pb"]["id"] not in grid

    tracks = client.get(f"/api/v1/sections/{new_sec}/tracks", headers=h).json()
    assert len(tracks) == 1
    clips = client.get(f"/api/v1/tracks/{tracks[0]['id']}/clips", headers=h).json()
    assert len(clips) == 1
    assert clips[0]["action_id"] == new_actions["โบก"]
    assert clips[0]["action_id"] != s["action"]["id"]

    lyrics = client.get(f"/api/v1/sections/{new_sec}/lyrics", headers=h).json()
    assert [ly["text"] for ly in lyrics] == ["ลา"]


@pytest.mark.asyncio
async def test_publish_cheering_with_section_only(client, admin):
    h = _h(admin["token"])
    ev = client.post("/api/v1/events", json={"name": "แสตนпублиш", "project_mode": "cheering_stand"},
                     headers=h).json()
    client.post(f"/api/v1/events/{ev['id']}/stands", json={"name": "ส", "rows": 2, "cols": 2}, headers=h)
    client.post(f"/api/v1/events/{ev['id']}/sections", json={"code": "01", "title": "เปิด"}, headers=h)
    r = client.post(f"/api/v1/events/{ev['id']}/publish", headers=h)
    assert r.status_code == 200, r.text
    assert r.json()["published_version"] > 0


@pytest.mark.asyncio
async def test_cheering_mutations_rejected_on_card_event(client, admin, event_row, stand_row):
    h = _h(admin["token"])
    eid = event_row["id"]
    assert client.post(f"/api/v1/events/{eid}/props", json={"name": "A"}, headers=h).status_code == 400
    assert client.post(f"/api/v1/events/{eid}/actions", json={"name": "A"}, headers=h).status_code == 400
    assert client.post(f"/api/v1/events/{eid}/sections", json={"code": "01", "title": "A"},
                       headers=h).status_code == 400
    assert client.post(f"/api/v1/events/{eid}/cheering-live",
                       json={"section_id": None, "frame_index": 0, "is_active": True},
                       headers=h).status_code == 400


@pytest.mark.asyncio
async def test_version_bumps_for_cheering_mutations(client, admin):
    s = await _full_event(client, admin)
    h = _h(admin["token"])
    eid = s["event"]["id"]

    def version():
        return client.get(f"/api/v1/events/{eid}", headers=h).json()["version"]

    v = version()
    client.patch(f"/api/v1/stands/{s['stand']['id']}/zones",
                 json={"zones": [{"name": "ซ้าย", "cells": [{"row": 0, "col": 0}]}]}, headers=h)
    v2 = version()
    assert v2 > v
    client.patch(f"/api/v1/events/{eid}/sections/reorder", json={"order": [s["section"]["id"]]}, headers=h)
    v3 = version()
    assert v3 > v2
    client.patch(f"/api/v1/events/{eid}/props/reorder",
                 json={"order": [s["pb"]["id"], s["pa"]["id"]]}, headers=h)
    v4 = version()
    assert v4 > v3
    client.patch(f"/api/v1/events/{eid}/actions/reorder", json={"order": [s["action"]["id"]]}, headers=h)
    v5 = version()
    assert v5 > v4
    client.patch(f"/api/v1/sections/{s['section']['id']}/frames/reorder",
                 json={"order": [s["frame"]["id"]]}, headers=h)
    assert version() > v5


@pytest.mark.asyncio
async def test_prop_delete_requires_replacement(client, admin):
    s = await _full_event(client, admin)
    h = _h(admin["token"])
    pid = s["pa"]["id"]

    denied = client.request("DELETE", f"/api/v1/props/{pid}", json={}, headers=h)
    assert denied.status_code == 409, denied.text

    ok = client.request("DELETE", f"/api/v1/props/{pid}",
                        json={"replacement_prop_id": s["pb"]["id"]}, headers=h)
    assert ok.status_code == 200, ok.text

    frames = client.get(f"/api/v1/sections/{s['section']['id']}/frames", headers=h).json()
    assert frames[0]["grid_data"][0] == s["pb"]["id"]
