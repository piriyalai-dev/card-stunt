"""RBAC โหมดแสตนเชียร์แบบ role-based (ไม่มีคณะสี/house) — admin ⊃ designer ⊃ staff ⊃ student."""
import pytest


def _h(token):
    return {"Authorization": f"Bearer {token}"}


async def _cheering_event(client, admin):
    ev = client.post("/api/v1/events",
                     json={"name": "แสตน 70", "project_mode": "cheering_stand"},
                     headers=_h(admin["token"])).json()
    client.post(f"/api/v1/events/{ev['id']}/stands", json={"name": "ส", "rows": 3, "cols": 4},
                headers=_h(admin["token"]))
    return ev


@pytest.mark.asyncio
async def test_cheering_event_without_house(client, admin):
    r = client.post("/api/v1/events",
                    json={"name": "แสตน 70", "project_mode": "cheering_stand"},
                    headers=_h(admin["token"]))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["project_mode"] == "cheering_stand"
    assert "house_id" not in body


@pytest.mark.asyncio
async def test_designer_manages_cheering_content(client, admin, designer):
    ev = await _cheering_event(client, admin)
    assert client.post(f"/api/v1/events/{ev['id']}/sections", json={"code": "01", "title": "A"},
                       headers=_h(designer["token"])).status_code == 200
    assert client.post(f"/api/v1/events/{ev['id']}/props", json={"name": "ถุงมือ"},
                       headers=_h(designer["token"])).status_code == 200
    assert client.post(f"/api/v1/events/{ev['id']}/actions", json={"name": "ก้ม"},
                       headers=_h(designer["token"])).status_code == 200
    assert client.post(f"/api/v1/events/{ev['id']}/stands", json={"name": "ส2", "rows": 2, "cols": 2},
                       headers=_h(designer["token"])).status_code == 200


@pytest.mark.asyncio
async def test_staff_reads_but_cannot_design(client, admin, staff):
    ev = await _cheering_event(client, admin)
    assert client.get(f"/api/v1/events/{ev['id']}/sections",
                      headers=_h(staff["token"])).status_code == 200
    assert client.get(f"/api/v1/events/{ev['id']}/props",
                      headers=_h(staff["token"])).status_code == 200
    assert client.post(f"/api/v1/events/{ev['id']}/sections", json={"code": "01", "title": "A"},
                       headers=_h(staff["token"])).status_code == 403
    assert client.post(f"/api/v1/events/{ev['id']}/props", json={"name": "A"},
                       headers=_h(staff["token"])).status_code == 403


@pytest.mark.asyncio
async def test_student_denied_admin_endpoints(client, admin, student):
    ev = await _cheering_event(client, admin)
    assert client.get(f"/api/v1/events/{ev['id']}/sections",
                      headers=_h(student["token"])).status_code == 403
    assert client.get("/api/v1/events", headers=_h(student["token"])).status_code == 403


@pytest.mark.asyncio
async def test_designer_staff_list_all_events(client, admin, designer, staff):
    await _cheering_event(client, admin)
    assert client.get("/api/v1/events", headers=_h(designer["token"])).status_code == 200
    assert client.get("/api/v1/events", headers=_h(staff["token"])).status_code == 200
