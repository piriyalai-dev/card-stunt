"""Tenant-aware RBAC — โหมด cheering: สมาชิกคณะสีเท่านั้น + แยกข้ามคณะ (multi-tenant)."""
import pytest


async def _make_house(client, admin, name):
    r = client.post("/api/v1/houses", json={"name": name},
                    headers={"Authorization": f"Bearer {admin['token']}"})
    assert r.status_code == 200, r.text
    return r.json()


async def _make_cheering_event(client, admin, house_id, name="แสตน 70"):
    r = client.post("/api/v1/events",
                    json={"name": name, "project_mode": "cheering_stand", "house_id": house_id},
                    headers={"Authorization": f"Bearer {admin['token']}"})
    assert r.status_code == 200, r.text
    return r.json()


async def _add_member(client, admin, house_id, user_id, role):
    r = client.post(f"/api/v1/houses/{house_id}/members", json={"user_id": user_id, "role": role},
                    headers={"Authorization": f"Bearer {admin['token']}"})
    assert r.status_code == 200, r.text
    return r.json()


@pytest.mark.asyncio
async def test_non_member_designer_denied_cheering_event(client, admin, designer):
    h = await _make_house(client, admin, "เขียว")
    ev = await _make_cheering_event(client, admin, h["id"])
    r = client.post(f"/api/v1/events/{ev['id']}/stands",
                    json={"name": "s", "rows": 9, "cols": 33},
                    headers={"Authorization": f"Bearer {designer['token']}"})
    assert r.status_code == 403


@pytest.mark.asyncio
async def test_house_designer_can_design(client, admin, designer):
    h = await _make_house(client, admin, "เขียว")
    ev = await _make_cheering_event(client, admin, h["id"])
    await _add_member(client, admin, h["id"], designer["id"], "designer")
    r = client.post(f"/api/v1/events/{ev['id']}/stands",
                    json={"name": "s", "rows": 9, "cols": 33},
                    headers={"Authorization": f"Bearer {designer['token']}"})
    assert r.status_code == 200, r.text


@pytest.mark.asyncio
async def test_designer_isolated_across_houses(client, admin, designer):
    a = await _make_house(client, admin, "เขียว")
    b = await _make_house(client, admin, "แดง")
    ev_b = await _make_cheering_event(client, admin, b["id"], "แสตนแดง")
    await _add_member(client, admin, a["id"], designer["id"], "designer")
    # designer อยู่คณะเขียว → แตะ event คณะแดงไม่ได้
    r = client.post(f"/api/v1/events/{ev_b['id']}/stands",
                    json={"name": "s", "rows": 9, "cols": 33},
                    headers={"Authorization": f"Bearer {designer['token']}"})
    assert r.status_code == 403


@pytest.mark.asyncio
async def test_house_staff_role_limits(client, admin, staff):
    h = await _make_house(client, admin, "เขียว")
    ev = await _make_cheering_event(client, admin, h["id"])
    await _add_member(client, admin, h["id"], staff["id"], "staff")
    # staff ออกแบบ stand ไม่ได้ (ไม่มี MANAGE_STANDS)
    assert client.post(f"/api/v1/events/{ev['id']}/stands",
                       json={"name": "s", "rows": 9, "cols": 33},
                       headers={"Authorization": f"Bearer {staff['token']}"}).status_code == 403
    # แต่ดู stand ได้
    assert client.get(f"/api/v1/events/{ev['id']}/stands",
                      headers={"Authorization": f"Bearer {staff['token']}"}).status_code == 200


@pytest.mark.asyncio
async def test_house_head_can_update_event(client, admin, designer):
    h = await _make_house(client, admin, "เขียว")
    ev = await _make_cheering_event(client, admin, h["id"])
    await _add_member(client, admin, h["id"], designer["id"], "head")
    r = client.patch(f"/api/v1/events/{ev['id']}", json={"description": "x"},
                     headers={"Authorization": f"Bearer {designer['token']}"})
    assert r.status_code == 200, r.text


@pytest.mark.asyncio
async def test_house_designer_cannot_update_event(client, admin, designer):
    h = await _make_house(client, admin, "เขียว")
    ev = await _make_cheering_event(client, admin, h["id"])
    await _add_member(client, admin, h["id"], designer["id"], "designer")
    r = client.patch(f"/api/v1/events/{ev['id']}", json={"description": "x"},
                     headers={"Authorization": f"Bearer {designer['token']}"})
    assert r.status_code == 403


@pytest.mark.asyncio
async def test_student_member_still_blocked_from_admin(client, admin, student):
    h = await _make_house(client, admin, "เขียว")
    ev = await _make_cheering_event(client, admin, h["id"])
    await _add_member(client, admin, h["id"], student["id"], "student")
    assert client.get(f"/api/v1/events/{ev['id']}/stands",
                      headers={"Authorization": f"Bearer {student['token']}"}).status_code == 403


@pytest.mark.asyncio
async def test_admin_bypasses_tenant(client, admin):
    a = await _make_house(client, admin, "เขียว")
    b = await _make_house(client, admin, "แดง")
    ev_b = await _make_cheering_event(client, admin, b["id"], "แสตนแดง")
    # admin ไม่ได้เป็น member ของ house B แต่ยังเห็น/จัดการได้
    assert client.get(f"/api/v1/events/{ev_b['id']}",
                      headers={"Authorization": f"Bearer {admin['token']}"}).status_code == 200


@pytest.mark.asyncio
async def test_list_events_tenant_filtered(client, admin, designer):
    a = await _make_house(client, admin, "เขียว")
    b = await _make_house(client, admin, "แดง")
    ev_a = await _make_cheering_event(client, admin, a["id"], "แสตนเขียว")
    ev_b = await _make_cheering_event(client, admin, b["id"], "แสตนแดง")
    # งานแปรอักษร (global) — ต้องเห็นได้ทุกคน
    ev_card = client.post("/api/v1/events", json={"name": "แปรอักษร 70"},
                          headers={"Authorization": f"Bearer {admin['token']}"}).json()
    await _add_member(client, admin, a["id"], designer["id"], "designer")

    ids = [e["id"] for e in client.get("/api/v1/events",
            headers={"Authorization": f"Bearer {designer['token']}"}).json()]
    assert ev_a["id"] in ids          # คณะตัวเอง → เห็น
    assert ev_b["id"] not in ids      # คณะอื่น → ไม่เห็น
    assert ev_card["id"] in ids       # card_stunt → เห็นตามเดิม
