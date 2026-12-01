"""Houses (multi-tenant) + house_members + event project_mode/house_id."""
import pytest


@pytest.mark.asyncio
async def test_admin_create_house(client, admin):
    r = client.post("/api/v1/houses", json={"name": "คณะสีเขียว", "slug": "green"},
                    headers={"Authorization": f"Bearer {admin['token']}"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["slug"] == "green"
    assert body["name"] == "คณะสีเขียว"


@pytest.mark.asyncio
async def test_designer_cannot_create_house(client, designer):
    r = client.post("/api/v1/houses", json={"name": "แดง"},
                    headers={"Authorization": f"Bearer {designer['token']}"})
    assert r.status_code == 403


@pytest.mark.asyncio
async def test_student_cannot_list_houses(client, student):
    r = client.get("/api/v1/houses", headers={"Authorization": f"Bearer {student['token']}"})
    assert r.status_code == 403


@pytest.mark.asyncio
async def test_add_and_list_members(client, admin, designer):
    h = client.post("/api/v1/houses", json={"name": "เขียว"}, headers={"Authorization": f"Bearer {admin['token']}"}).json()
    r = client.post(f"/api/v1/houses/{h['id']}/members",
                    json={"user_id": designer["id"], "role": "designer"},
                    headers={"Authorization": f"Bearer {admin['token']}"})
    assert r.status_code == 200, r.text
    assert r.json()["role"] == "designer"

    members = client.get(f"/api/v1/houses/{h['id']}/members",
                         headers={"Authorization": f"Bearer {admin['token']}"}).json()
    assert [m["user_id"] for m in members] == [designer["id"]]


@pytest.mark.asyncio
async def test_duplicate_member_conflict(client, admin, designer):
    h = client.post("/api/v1/houses", json={"name": "เขียว"}, headers={"Authorization": f"Bearer {admin['token']}"}).json()
    payload = {"user_id": designer["id"], "role": "staff"}
    assert client.post(f"/api/v1/houses/{h['id']}/members", json=payload,
                       headers={"Authorization": f"Bearer {admin['token']}"}).status_code == 200
    r = client.post(f"/api/v1/houses/{h['id']}/members", json=payload,
                    headers={"Authorization": f"Bearer {admin['token']}"})
    assert r.status_code == 409


@pytest.mark.asyncio
async def test_bad_member_role_422(client, admin, designer):
    h = client.post("/api/v1/houses", json={"name": "เขียว"}, headers={"Authorization": f"Bearer {admin['token']}"}).json()
    r = client.post(f"/api/v1/houses/{h['id']}/members",
                    json={"user_id": designer["id"], "role": "captain"},
                    headers={"Authorization": f"Bearer {admin['token']}"})
    assert r.status_code == 422


@pytest.mark.asyncio
async def test_cheering_event_requires_house(client, admin):
    r = client.post("/api/v1/events", json={"name": "แสตน 70", "project_mode": "cheering_stand"},
                    headers={"Authorization": f"Bearer {admin['token']}"})
    assert r.status_code == 400


@pytest.mark.asyncio
async def test_create_cheering_event_with_house(client, admin):
    h = client.post("/api/v1/houses", json={"name": "เขียว"}, headers={"Authorization": f"Bearer {admin['token']}"}).json()
    r = client.post("/api/v1/events", json={"name": "แสตน 70", "project_mode": "cheering_stand", "house_id": h["id"]},
                    headers={"Authorization": f"Bearer {admin['token']}"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["project_mode"] == "cheering_stand"
    assert body["house_id"] == h["id"]


@pytest.mark.asyncio
async def test_card_stunt_event_defaults(client, admin):
    r = client.post("/api/v1/events", json={"name": "แปรอักษร 70"},
                    headers={"Authorization": f"Bearer {admin['token']}"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["project_mode"] == "card_stunt"
    assert body["house_id"] is None


@pytest.mark.asyncio
async def test_delete_house_in_use_conflict(client, admin):
    h = client.post("/api/v1/houses", json={"name": "เขียว"}, headers={"Authorization": f"Bearer {admin['token']}"}).json()
    client.post("/api/v1/events", json={"name": "แสตน", "project_mode": "cheering_stand", "house_id": h["id"]},
                headers={"Authorization": f"Bearer {admin['token']}"})
    r = client.delete(f"/api/v1/houses/{h['id']}", headers={"Authorization": f"Bearer {admin['token']}"})
    assert r.status_code == 409
