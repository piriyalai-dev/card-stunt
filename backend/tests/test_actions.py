"""Actions (คลังท่าทาง) — โหมด cheering."""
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
    return h, ev


@pytest.mark.asyncio
async def test_create_and_list_actions(client, admin):
    _, ev = await _cheering_event(client, admin)
    r = client.post(f"/api/v1/events/{ev['id']}/actions",
                    json={"name": "ก้มซ่อน", "icon": "bi-arrow-down", "description": "ก้ม 4 จังหวะ"},
                    headers=_h(admin["token"]))
    assert r.status_code == 200, r.text
    assert r.json()["name"] == "ก้มซ่อน"
    lst = client.get(f"/api/v1/events/{ev['id']}/actions", headers=_h(admin["token"])).json()
    assert [a["name"] for a in lst] == ["ก้มซ่อน"]


@pytest.mark.asyncio
async def test_duplicate_name_conflict(client, admin):
    _, ev = await _cheering_event(client, admin)
    payload = {"name": "ยกสูง"}
    assert client.post(f"/api/v1/events/{ev['id']}/actions", json=payload,
                       headers=_h(admin["token"])).status_code == 200
    assert client.post(f"/api/v1/events/{ev['id']}/actions", json=payload,
                       headers=_h(admin["token"])).status_code == 409


@pytest.mark.asyncio
async def test_update_and_reorder(client, admin):
    _, ev = await _cheering_event(client, admin)
    a = client.post(f"/api/v1/events/{ev['id']}/actions", json={"name": "A"}, headers=_h(admin["token"])).json()
    b = client.post(f"/api/v1/events/{ev['id']}/actions", json={"name": "B"}, headers=_h(admin["token"])).json()
    r = client.patch(f"/api/v1/actions/{a['id']}", json={"description": "คำอธิบาย"},
                     headers=_h(admin["token"]))
    assert r.status_code == 200 and r.json()["description"] == "คำอธิบาย"
    assert client.patch(f"/api/v1/events/{ev['id']}/actions/reorder",
                        json={"order": [b["id"], a["id"]]}, headers=_h(admin["token"])).status_code == 200
    lst = client.get(f"/api/v1/events/{ev['id']}/actions", headers=_h(admin["token"])).json()
    assert [x["name"] for x in lst] == ["B", "A"]


@pytest.mark.asyncio
async def test_delete_action(client, admin):
    _, ev = await _cheering_event(client, admin)
    a = client.post(f"/api/v1/events/{ev['id']}/actions", json={"name": "X"}, headers=_h(admin["token"])).json()
    assert client.delete(f"/api/v1/actions/{a['id']}", headers=_h(admin["token"])).status_code == 200
    assert client.get(f"/api/v1/actions/{a['id']}", headers=_h(admin["token"])).status_code == 404


@pytest.mark.asyncio
async def test_house_designer_manages(client, admin, designer):
    _, ev = await _cheering_event(client, admin, designer)
    r = client.post(f"/api/v1/events/{ev['id']}/actions", json={"name": "A"}, headers=_h(designer["token"]))
    assert r.status_code == 200, r.text
