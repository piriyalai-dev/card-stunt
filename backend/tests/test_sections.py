"""Sections (ใบเพลง) — โหมด cheering_stand."""
import pytest


def _h(token):
    return {"Authorization": f"Bearer {token}"}


async def _cheering_event(client, admin, designer=None):
    h = client.post("/api/v1/houses", json={"name": "เขียว"}, headers=_h(admin["token"])).json()
    ev = client.post("/api/v1/events",
                     json={"name": "แสตน 70", "project_mode": "cheering_stand", "house_id": h["id"]},
                     headers=_h(admin["token"])).json()
    if designer is not None:
        client.post(f"/api/v1/houses/{h['id']}/members",
                    json={"user_id": designer["id"], "role": "designer"}, headers=_h(admin["token"]))
    stand = client.post(f"/api/v1/events/{ev['id']}/stands",
                        json={"name": "แสตน", "rows": 10, "cols": 15},
                        headers=_h(admin["token"])).json()
    return h, ev, stand


@pytest.mark.asyncio
async def test_create_and_list_sections(client, admin):
    _, ev, _ = await _cheering_event(client, admin)
    r = client.post(f"/api/v1/events/{ev['id']}/sections",
                    json={"code": "01", "title": "เพลงเปิด", "kind": "choreography", "bpm": 200},
                    headers=_h(admin["token"]))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["kind"] == "choreography"
    assert body["status"] == "draft"
    assert body["slot_mode"] == "single"

    lst = client.get(f"/api/v1/events/{ev['id']}/sections", headers=_h(admin["token"])).json()
    assert [s["code"] for s in lst] == ["01"]


@pytest.mark.asyncio
async def test_sections_only_for_cheering(client, admin, event_row, stand_row):
    r = client.post(f"/api/v1/events/{event_row['id']}/sections",
                    json={"code": "01", "title": "ผิด"},
                    headers=_h(admin["token"]))
    assert r.status_code == 400


@pytest.mark.asyncio
async def test_duplicate_code_conflict(client, admin):
    _, ev, _ = await _cheering_event(client, admin)
    payload = {"code": "01", "title": "A"}
    assert client.post(f"/api/v1/events/{ev['id']}/sections", json=payload,
                       headers=_h(admin["token"])).status_code == 200
    r = client.post(f"/api/v1/events/{ev['id']}/sections", json=payload, headers=_h(admin["token"]))
    assert r.status_code == 409


@pytest.mark.asyncio
async def test_update_status_progressive_unlock(client, admin):
    _, ev, _ = await _cheering_event(client, admin)
    s = client.post(f"/api/v1/events/{ev['id']}/sections",
                    json={"code": "01", "title": "A"}, headers=_h(admin["token"])).json()
    r = client.patch(f"/api/v1/sections/{s['id']}", json={"status": "published"}, headers=_h(admin["token"]))
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "published"
    assert r.json()["bpm"] == 180  # default คงอยู่


@pytest.mark.asyncio
async def test_reorder_sections(client, admin):
    _, ev, _ = await _cheering_event(client, admin)
    a = client.post(f"/api/v1/events/{ev['id']}/sections", json={"code": "A", "title": "A"},
                    headers=_h(admin["token"])).json()
    b = client.post(f"/api/v1/events/{ev['id']}/sections", json={"code": "B", "title": "B"},
                    headers=_h(admin["token"])).json()
    r = client.patch(f"/api/v1/events/{ev['id']}/sections/reorder", json={"order": [b["id"], a["id"]]},
                     headers=_h(admin["token"]))
    assert r.status_code == 200, r.text
    lst = client.get(f"/api/v1/events/{ev['id']}/sections", headers=_h(admin["token"])).json()
    assert [s["code"] for s in lst] == ["B", "A"]


@pytest.mark.asyncio
async def test_delete_section(client, admin):
    _, ev, _ = await _cheering_event(client, admin)
    s = client.post(f"/api/v1/events/{ev['id']}/sections", json={"code": "X", "title": "X"},
                    headers=_h(admin["token"])).json()
    assert client.delete(f"/api/v1/sections/{s['id']}", headers=_h(admin["token"])).status_code == 200
    assert client.get(f"/api/v1/sections/{s['id']}", headers=_h(admin["token"])).status_code == 404


@pytest.mark.asyncio
async def test_house_designer_manages_sections(client, admin, designer):
    _, ev, _ = await _cheering_event(client, admin, designer)
    r = client.post(f"/api/v1/events/{ev['id']}/sections", json={"code": "01", "title": "A"},
                    headers=_h(designer["token"]))
    assert r.status_code == 200, r.text


@pytest.mark.asyncio
async def test_non_member_denied_sections(client, admin, designer):
    _, ev, _ = await _cheering_event(client, admin)  # designer ไม่ได้เป็น member
    r = client.post(f"/api/v1/events/{ev['id']}/sections", json={"code": "01", "title": "A"},
                    headers=_h(designer["token"]))
    assert r.status_code == 403
