"""RBAC matrix — admin ⊃ designer ⊃ staff (per-event)."""
import pytest


async def _add_member(pool, event_id, user_id, role):
    async with pool.acquire() as conn:
        await conn.execute(
            "INSERT INTO event_members (event_id, user_id, role) VALUES ($1,$2,$3)"
            " ON CONFLICT (event_id, user_id) DO NOTHING",
            event_id, user_id, role,
        )


@pytest.mark.asyncio
async def test_rbac_matrix(client, admin, designer, staff, event_row, stand_row, palette_row, db_pool):
    # เพิ่ม designer/staff เข้า event_members ก่อน (สิทธิ์เป็น per-event แล้ว)
    await _add_member(db_pool, event_row["id"], designer["id"], "designer")
    await _add_member(db_pool, event_row["id"], staff["id"], "staff")

    # admin ทำได้ทุกอย่าง
    assert client.post("/api/v1/events", json={"name": "e2", "slug": "e2"},
                       headers={"Authorization": f"Bearer {admin['token']}"}).status_code == 200
    # designer: จัด palette/stunt ได้ แต่ event/stand ไม่ได้
    assert client.post("/api/v1/events", json={"name": "x", "slug": "x"},
                       headers={"Authorization": f"Bearer {designer['token']}"}).status_code == 403
    assert client.post(f"/api/v1/events/{event_row['id']}/stands",
                       json={"name": "s2", "rows": 9, "cols": 33},
                       headers={"Authorization": f"Bearer {designer['token']}"}).status_code == 403
    assert client.post(f"/api/v1/events/{event_row['id']}/palettes",
                       json={"name": "p2"},
                       headers={"Authorization": f"Bearer {designer['token']}"}).status_code == 200
    # staff: roster/export/live ได้ แต่ stunt ไม่ได้
    assert client.post(f"/api/v1/events/{event_row['id']}/stunts",
                       json={"code": "S1", "title": "ฉาก 1"},
                       headers={"Authorization": f"Bearer {staff['token']}"}).status_code == 403
    assert client.post(f"/api/v1/events/{event_row['id']}/exports",
                       json={"format": "pdf"},
                       headers={"Authorization": f"Bearer {staff['token']}"}).status_code == 200


@pytest.mark.asyncio
async def test_users_admin_only(client, admin, designer):
    assert client.get("/api/v1/users",
                      headers={"Authorization": f"Bearer {admin['token']}"}).status_code == 200
    assert client.get("/api/v1/users",
                      headers={"Authorization": f"Bearer {designer['token']}"}).status_code == 403


@pytest.mark.asyncio
async def test_audit_admin_only(client, admin, staff):
    assert client.get("/api/v1/audit-logs",
                      headers={"Authorization": f"Bearer {admin['token']}"}).status_code == 200
    assert client.get("/api/v1/audit-logs",
                      headers={"Authorization": f"Bearer {staff['token']}"}).status_code == 403
