"""Cheering live state (คุมซ้อมเรียลไทม์)."""
import pytest


def _h(token):
    return {"Authorization": f"Bearer {token}"}


async def _setup(client, admin, designer=None):
    ev = client.post("/api/v1/events",
                     json={"name": "แสตน 70", "project_mode": "cheering_stand"},
                     headers=_h(admin["token"])).json()
    client.post(f"/api/v1/events/{ev['id']}/stands", json={"name": "s", "rows": 2, "cols": 2},
                headers=_h(admin["token"]))
    sec = client.post(f"/api/v1/events/{ev['id']}/sections", json={"code": "01", "title": "เปิด"},
                      headers=_h(admin["token"])).json()
    return ev, sec


@pytest.mark.asyncio
async def test_set_and_get_state(client, admin):
    ev, sec = await _setup(client, admin)
    r = client.post(f"/api/v1/events/{ev['id']}/cheering-live",
                    json={"section_id": sec["id"], "frame_index": 2, "is_active": True},
                    headers=_h(admin["token"]))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["mode"] == "cheering"
    assert body["section_id"] == sec["id"]
    assert body["frame_index"] == 2
    assert body["is_active"] is True

    g = client.get(f"/api/v1/events/{ev['id']}/cheering-live", headers=_h(admin["token"]))
    assert g.status_code == 200
    assert g.json()["frame_index"] == 2


@pytest.mark.asyncio
async def test_default_state_inactive(client, admin):
    ev, _ = await _setup(client, admin)
    g = client.get(f"/api/v1/events/{ev['id']}/cheering-live", headers=_h(admin["token"]))
    assert g.status_code == 200
    assert g.json()["is_active"] is False
    assert g.json()["section_id"] is None


@pytest.mark.asyncio
async def test_invalid_section_rejected(client, admin):
    ev, _ = await _setup(client, admin)
    r = client.post(f"/api/v1/events/{ev['id']}/cheering-live",
                    json={"section_id": 999999, "frame_index": 0, "is_active": True},
                    headers=_h(admin["token"]))
    assert r.status_code == 400


@pytest.mark.asyncio
async def test_designer_can_control(client, admin, designer):
    ev, sec = await _setup(client, admin)
    r = client.post(f"/api/v1/events/{ev['id']}/cheering-live",
                    json={"section_id": sec["id"], "frame_index": 1, "is_active": True},
                    headers=_h(designer["token"]))
    assert r.status_code == 200, r.text


@pytest.mark.asyncio
async def test_student_denied(client, admin, student):
    ev, sec = await _setup(client, admin)
    r = client.post(f"/api/v1/events/{ev['id']}/cheering-live",
                    json={"section_id": sec["id"], "frame_index": 0, "is_active": True},
                    headers=_h(student["token"]))
    assert r.status_code == 403
