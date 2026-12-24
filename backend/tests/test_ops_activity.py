import asyncio

import pytest

from core.config import settings


@pytest.fixture
def activity_enabled(monkeypatch):
    monkeypatch.setattr(settings, "OPS_ACTIVITY_CAPTURE_ENABLED", True)


@pytest.mark.asyncio
async def test_named_activity_requires_audit_permission(activity_enabled, client, admin, student, db_pool):
    base = "/api/v1/ops/activity"
    viewer = {"Authorization": f"Bearer {admin['token']}"}
    member = {"Authorization": f"Bearer {student['token']}"}
    assert client.post(f"{base}/page", headers=member, json={"route": "app-entry"}).status_code == 204
    assert client.get("/api/v1/auth/me?private=not-for-history", headers=member).status_code == 200
    assert client.get(f"{base}/history", headers=member).status_code == 403
    assert client.get(f"{base}/history").status_code == 401

    async with asyncio.timeout(5):
        while await db_pool.fetchval("SELECT count(*) FROM ops_activity_events WHERE actor_id=$1", student["id"]) < 2:
            await asyncio.sleep(0.03)

    response = client.get(f"{base}/history?days=30", headers=viewer)
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "private, no-store"
    actions = {(item["actor"], item["action"]) for item in response.json()["items"]}
    assert ("Student", "เปิดหน้าแรก") in actions
    assert ("Student", "ตรวจสอบเซสชัน") in actions
    assert not await db_pool.fetchval(
        "SELECT EXISTS(SELECT 1 FROM ops_activity_events WHERE action_key LIKE '%not-for-history%')"
    )


@pytest.mark.asyncio
async def test_delegated_live_stream_requires_existing_pixel_audit_role(activity_enabled, client, admin, db_pool, monkeypatch):
    from datetime import datetime, timedelta, timezone

    from jose import jwt

    principal = await db_pool.fetchval("SELECT pirivoice_user_id FROM users WHERE id=$1", admin["id"])
    monkeypatch.setattr(settings, "OPS_LOGS_PIRIVOICE_LINKED_AUDIT_VIEWERS", True)
    monkeypatch.setattr(settings, "OPS_LOGS_ENVIRONMENT", "development")
    monkeypatch.setattr(settings, "OPS_LOGS_DELEGATION_SECRET", "synthetic-test-delegation")
    token = jwt.encode({
        "exp": datetime.now(timezone.utc) + timedelta(seconds=30), "sub": str(principal),
        "iss": "pirivoice:ops-logs", "aud": "pixelstand:ops-logs", "environment": "development",
    }, settings.OPS_LOGS_DELEGATION_SECRET, algorithm="HS256")
    auth = {"Authorization": f"Bearer {token}"}
    assert client.post(
        "/api/v1/ops/activity/page", headers={"Authorization": f"Bearer {admin['token']}"},
        json={"route": "app-entry"},
    ).status_code == 204
    async with asyncio.timeout(5):
        while not await db_pool.fetchval(
            "SELECT EXISTS(SELECT 1 FROM ops_activity_events WHERE actor_id=$1 AND kind='page')", admin["id"]
        ):
            await asyncio.sleep(0.03)
    endpoint = "/api/v1/internal/ops/logs"
    after = (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat()
    assert client.get(endpoint, params={"after": after}).status_code == 403
    old = client.get(endpoint, headers=auth, params={"after": after})
    assert old.status_code == 200 and "activity_text" not in old.text
    result = client.get(endpoint, headers=auth, params={"after": after, "activity": True})
    assert result.status_code == 200
    assert any(row.get("activity_text") == "Admin เปิดหน้าแรก" for row in result.json()["items"])
    await db_pool.execute("UPDATE users SET role='student' WHERE id=$1", admin["id"])
    assert client.get(endpoint, headers=auth, params={"after": after, "activity": True}).status_code == 403
