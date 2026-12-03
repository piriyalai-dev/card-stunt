"""SSO exchange (auto-provision) + pre-provision (from-pirivoice) — mock PIRIvoice client."""
import pytest

from core.config import settings
from services import pirivoice_client


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


def _identity(**overrides):
    base = {
        "pirivoice_user_id": 1001,
        "username": "pv_user",
        "student_id": "12345",
        "full_name": "ชื่อ นามสกุล",
        "nickname": None,
        "classroom": "ม.6/1",
        "class_role": "student",
        "is_super_admin": False,
    }
    base.update(overrides)
    return base


def _mock_exchange(monkeypatch, identity):
    monkeypatch.setattr(settings, "SSO_INTERNAL_SECRET", "secret")
    monkeypatch.setattr(settings, "PIRIVOICE_INTERNAL_BASE_URL", "http://pirivoice.test")

    async def _fake(ticket):
        return identity
    monkeypatch.setattr(pirivoice_client.client, "exchange_ticket", _fake)


def _mock_get_user(monkeypatch, identity=None):
    monkeypatch.setattr(settings, "SSO_INTERNAL_SECRET", "secret")
    monkeypatch.setattr(settings, "PIRIVOICE_INTERNAL_BASE_URL", "http://pirivoice.test")

    async def _fake(pvid):
        return identity or _identity(pirivoice_user_id=pvid)
    monkeypatch.setattr(pirivoice_client.client, "get_user", _fake)


@pytest.mark.asyncio
async def test_sso_disabled_404(client):
    assert client.post("/api/v1/auth/sso/exchange", json={"ticket": "t"}).status_code == 404


@pytest.mark.asyncio
async def test_sso_admin_gets_admin(client, monkeypatch):
    _mock_exchange(monkeypatch, _identity(is_super_admin=True))
    res = client.post("/api/v1/auth/sso/exchange", json={"ticket": "t1"})
    assert res.status_code == 200, res.text
    assert res.json()["user"]["role"] == "admin"


@pytest.mark.asyncio
async def test_sso_student_gets_student(client, monkeypatch):
    _mock_exchange(monkeypatch, _identity())
    res = client.post("/api/v1/auth/sso/exchange", json={"ticket": "t2"})
    assert res.status_code == 200, res.text
    assert res.json()["user"]["role"] == "student"


@pytest.mark.asyncio
async def test_sso_does_not_downgrade_designer(client, monkeypatch, db_pool):
    # designer เดิมมี pirivoice_user_id=1001 — SSO มาแบบ student ต้องไม่ downgrade
    async with db_pool.acquire() as conn:
        await conn.execute(
            "INSERT INTO users (username, display_name, role, pirivoice_user_id)"
            " VALUES ('designer_pv','D','designer',1001)"
        )
    _mock_exchange(monkeypatch, _identity(pirivoice_user_id=1001))
    res = client.post("/api/v1/auth/sso/exchange", json={"ticket": "t3"})
    assert res.status_code == 200, res.text
    assert res.json()["user"]["role"] == "designer"


@pytest.mark.asyncio
async def test_sso_revives_soft_deleted_user_as_student(client, monkeypatch, db_pool):
    # staff เดิมถูก soft-delete — row ยังกิน unique username/pirivoice_user_id
    # SSO login ต้อง revive row เดิม (role ใหม่ = student) ไม่ INSERT ซ้ำ → ไม่ 500
    async with db_pool.acquire() as conn:
        await conn.execute(
            "INSERT INTO users (username, display_name, role, pirivoice_user_id, deleted_at)"
            " VALUES ('pv_user','Old Staff','staff',1001, NOW())"
        )
    _mock_exchange(monkeypatch, _identity(pirivoice_user_id=1001))
    res = client.post("/api/v1/auth/sso/exchange", json={"ticket": "t3-revive"})
    assert res.status_code == 200, res.text
    assert res.json()["user"]["role"] == "student"

    async with db_pool.acquire() as conn:
        row = await conn.fetchrow(
            "SELECT id, role, deleted_at, token_version FROM users"
            " WHERE pirivoice_user_id = 1001"
        )
        assert row["deleted_at"] is None
        assert row["role"] == "student"
        assert row["token_version"] == 1  # bump เพื่อ revoke session เก่า
        count = await conn.fetchval(
            "SELECT COUNT(*) FROM users WHERE pirivoice_user_id = 1001"
        )
        assert count == 1


@pytest.mark.asyncio
async def test_provision_from_pirivoice(client, monkeypatch, admin):
    _mock_get_user(monkeypatch, _identity(pirivoice_user_id=2002, class_role="admin"))
    res = client.post("/api/v1/users/from-pirivoice",
                      json={"pirivoice_user_id": 2002, "role": "staff"},
                      headers=_auth(admin["token"]))
    assert res.status_code == 200, res.text
    assert res.json()["role"] == "staff"


@pytest.mark.asyncio
async def test_provision_from_pirivoice_not_found(client, monkeypatch, admin):
    # get_user คืน None → 404
    monkeypatch.setattr(settings, "SSO_INTERNAL_SECRET", "secret")
    monkeypatch.setattr(settings, "PIRIVOICE_INTERNAL_BASE_URL", "http://pirivoice.test")

    async def _fake(pvid):
        return None
    monkeypatch.setattr(pirivoice_client.client, "get_user", _fake)

    res = client.post("/api/v1/users/from-pirivoice",
                      json={"pirivoice_user_id": 999, "role": "staff"},
                      headers=_auth(admin["token"]))
    assert res.status_code == 404
