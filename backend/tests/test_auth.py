# === Auth Flow Tests (Pure PIRIvoice — ไม่มี login/รหัสผ่าน) ===
import pytest

from core.exceptions import ForbiddenError
from core.rbac import require_permission


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


# === login / change-password ต้องหายไป (Zero Local Auth) ===

@pytest.mark.asyncio
async def test_login_endpoint_gone(client):
    assert client.post("/api/v1/auth/login", json={"username": "a", "password": "b"}).status_code == 404


@pytest.mark.asyncio
async def test_change_password_endpoint_gone(client, admin):
    assert client.post("/api/v1/auth/change-password",
                       json={"old_password": "a", "new_password": "b"},
                       headers=_auth(admin["token"])).status_code == 404


# === test-session (เฉพาะ ENV=test) ===

@pytest.mark.asyncio
async def test_test_session_returns_token(client, admin):
    res = client.post("/api/v1/auth/test-session", json={"user_id": admin["id"]})
    assert res.status_code == 200, res.text
    assert res.json()["access_token"]


# === /me ===

@pytest.mark.asyncio
async def test_me_requires_auth(client):
    assert client.get("/api/v1/auth/me").status_code == 401


@pytest.mark.asyncio
async def test_me_with_token(client, admin):
    res = client.get("/api/v1/auth/me", headers=_auth(admin["token"]))
    assert res.status_code == 200
    assert res.json()["username"] == "admin"


# === deleted user token rejection ===

@pytest.mark.asyncio
async def test_deleted_user_token_rejected(client, db_pool, admin):
    async with db_pool.acquire() as conn:
        await conn.execute("UPDATE users SET deleted_at = NOW() WHERE id = $1", admin["id"])
    res = client.get("/api/v1/auth/me", headers=_auth(admin["token"]))
    assert res.status_code == 401


# === refresh / logout ===

@pytest.mark.asyncio
async def test_refresh_token_flow(client, admin):
    res = client.post("/api/v1/auth/test-session", json={"user_id": admin["id"]})
    assert res.cookies.get("pixelstand_refresh") is not None
    refresh = client.post("/api/v1/auth/refresh")
    assert refresh.status_code == 200, refresh.text
    assert refresh.json()["access_token"]
    token = refresh.json()["access_token"]
    assert client.get("/api/v1/auth/me", headers=_auth(token)).status_code == 200


@pytest.mark.asyncio
async def test_refresh_without_cookie_401(client):
    assert client.post("/api/v1/auth/refresh").status_code == 401


@pytest.mark.asyncio
async def test_logout_clears_refresh_cookie(client, admin):
    client.post("/api/v1/auth/test-session", json={"user_id": admin["id"]})
    assert client.post("/api/v1/auth/logout").status_code == 200
    assert client.post("/api/v1/auth/refresh").status_code == 401


# === rate limit generic ===

@pytest.mark.asyncio
async def test_check_rate_limit_generic():
    from core import ratelimit
    from core.exceptions import RateLimitError

    ratelimit.reset()
    try:
        for _ in range(3):
            await ratelimit.check_rate_limit(["test:rl"], 3, 60)
        with pytest.raises(RateLimitError):
            await ratelimit.check_rate_limit(["test:rl"], 3, 60)
    finally:
        ratelimit.reset()


# === RBAC (require_permission ระดับ role) ===

_PV = [30_000_000]


async def _mk(pool, username, role):
    _PV[0] += 1
    async with pool.acquire() as conn:
        return await conn.fetchval(
            "INSERT INTO users (username, display_name, role, pirivoice_user_id)"
            " VALUES ($1, $2, $3, $4) RETURNING id",
            username, username, role, _PV[0],
        )


@pytest.mark.asyncio
async def test_rbac_require_permission(db_pool):
    admin_id = await _mk(db_pool, "rbac_admin", "admin")
    staff_id = await _mk(db_pool, "rbac_staff", "staff")
    async with db_pool.acquire() as conn:
        await require_permission(conn, admin_id, "MANAGE_USERS")
        with pytest.raises(ForbiddenError):
            await require_permission(conn, staff_id, "MANAGE_USERS")
        await require_permission(conn, staff_id, "CONTROL_LIVE")
