"""Props (คลังอุปกรณ์) — โหมด cheering."""
import pytest


def _h(token):
    return {"Authorization": f"Bearer {token}"}


async def _cheering_event(client, admin):
    ev = client.post("/api/v1/events",
                     json={"name": "แสตน 70", "project_mode": "cheering_stand"},
                     headers=_h(admin["token"])).json()
    return None, ev


@pytest.mark.asyncio
async def test_create_and_list_props(client, admin):
    _, ev = await _cheering_event(client, admin)
    r = client.post(f"/api/v1/events/{ev['id']}/props",
                    json={"name": "ถุงมือเขียว", "color_hex": "#16a34a", "kind": "glove", "is_default": True},
                    headers=_h(admin["token"]))
    assert r.status_code == 200, r.text
    assert r.json()["kind"] == "glove"
    assert r.json()["is_default"] is True
    lst = client.get(f"/api/v1/events/{ev['id']}/props", headers=_h(admin["token"])).json()
    assert [p["name"] for p in lst] == ["ถุงมือเขียว"]


@pytest.mark.asyncio
async def test_duplicate_name_conflict(client, admin):
    _, ev = await _cheering_event(client, admin)
    payload = {"name": "พู่แดง"}
    assert client.post(f"/api/v1/events/{ev['id']}/props", json=payload,
                       headers=_h(admin["token"])).status_code == 200
    assert client.post(f"/api/v1/events/{ev['id']}/props", json=payload,
                       headers=_h(admin["token"])).status_code == 409


@pytest.mark.asyncio
async def test_default_is_exclusive(client, admin):
    _, ev = await _cheering_event(client, admin)
    a = client.post(f"/api/v1/events/{ev['id']}/props", json={"name": "A", "is_default": True},
                    headers=_h(admin["token"])).json()
    client.post(f"/api/v1/events/{ev['id']}/props", json={"name": "B", "is_default": True},
                headers=_h(admin["token"]))
    a2 = client.get(f"/api/v1/props/{a['id']}", headers=_h(admin["token"])).json()
    assert a2["is_default"] is False


@pytest.mark.asyncio
async def test_update_and_reorder(client, admin):
    _, ev = await _cheering_event(client, admin)
    a = client.post(f"/api/v1/events/{ev['id']}/props", json={"name": "A"}, headers=_h(admin["token"])).json()
    b = client.post(f"/api/v1/events/{ev['id']}/props", json={"name": "B"}, headers=_h(admin["token"])).json()
    r = client.patch(f"/api/v1/props/{a['id']}", json={"color_hex": "#ff0000"}, headers=_h(admin["token"]))
    assert r.status_code == 200 and r.json()["color_hex"] == "#ff0000"
    r = client.patch(f"/api/v1/events/{ev['id']}/props/reorder", json={"order": [b["id"], a["id"]]},
                     headers=_h(admin["token"]))
    assert r.status_code == 200
    lst = client.get(f"/api/v1/events/{ev['id']}/props", headers=_h(admin["token"])).json()
    assert [p["name"] for p in lst] == ["B", "A"]


@pytest.mark.asyncio
async def test_delete_unused(client, admin):
    _, ev = await _cheering_event(client, admin)
    p = client.post(f"/api/v1/events/{ev['id']}/props", json={"name": "X"}, headers=_h(admin["token"])).json()
    r = client.request("DELETE", f"/api/v1/props/{p['id']}", json={}, headers=_h(admin["token"]))
    assert r.status_code == 200
    assert client.get(f"/api/v1/props/{p['id']}", headers=_h(admin["token"])).status_code == 404


@pytest.mark.asyncio
async def test_designer_manages_props(client, admin, designer):
    _, ev = await _cheering_event(client, admin)
    r = client.post(f"/api/v1/events/{ev['id']}/props", json={"name": "A"}, headers=_h(designer["token"]))
    assert r.status_code == 200, r.text


@pytest.mark.asyncio
async def test_student_denied_props(client, admin, student):
    _, ev = await _cheering_event(client, admin)
    r = client.post(f"/api/v1/events/{ev['id']}/props", json={"name": "A"}, headers=_h(student["token"]))
    assert r.status_code == 403
