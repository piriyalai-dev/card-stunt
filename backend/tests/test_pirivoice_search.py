"""PIRIvoice search proxy — permission gate + anti-dump (q<2)."""
import pytest

from core.config import settings
from services import pirivoice_client


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.asyncio
async def test_search_short_query_empty(client, admin):
    # q < 2 ตัว → ไม่ยิง PIRIvoice, คืน items ว่าง
    res = client.get("/api/v1/pirivoice-users/search", params={"q": "a", "scope": "all"},
                     headers=_auth(admin["token"]))
    assert res.status_code == 200
    assert res.json() == {"items": []}


@pytest.mark.asyncio
async def test_search_requires_permission(client, student):
    assert client.get("/api/v1/pirivoice-users/search", params={"q": "ab"},
                      headers=_auth(student["token"])).status_code == 403


@pytest.mark.asyncio
async def test_search_all_returns_items(client, monkeypatch, admin):
    monkeypatch.setattr(settings, "SSO_INTERNAL_SECRET", "secret")
    monkeypatch.setattr(settings, "PIRIVOICE_INTERNAL_BASE_URL", "http://pirivoice.test")

    async def _fake(q, scope, limit):
        return [{"pirivoice_user_id": 1, "username": "john", "full_name": "John Doe"}]
    monkeypatch.setattr(pirivoice_client.client, "search_users", _fake)

    res = client.get("/api/v1/pirivoice-users/search", params={"q": "jo", "scope": "all"},
                     headers=_auth(admin["token"]))
    assert res.status_code == 200
    assert len(res.json()["items"]) == 1


@pytest.mark.asyncio
async def test_search_students_designer_allowed_by_role(client, designer):
    # designer ⊃ staff (MANAGE_ROSTERS) → ค้นนักเรียนได้
    assert client.get("/api/v1/pirivoice-users/search", params={"q": "ab", "scope": "students"},
                      headers=_auth(designer["token"])).status_code == 200


@pytest.mark.asyncio
async def test_search_students_staff_allowed_by_role(client, staff):
    # staff (MANAGE_ROSTERS) → ค้นนักเรียนได้ทั้งระบบ ไม่ต้องเป็น member ของงานใด
    # (SSO ปิด → search_users คืน [] โดยไม่ยิง network)
    assert client.get("/api/v1/pirivoice-users/search", params={"q": "ab", "scope": "students"},
                      headers=_auth(staff["token"])).status_code == 200
