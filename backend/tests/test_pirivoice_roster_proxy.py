"""Proxy PIRIvoice roster (/pirivoice-users/levels, /grade) — permission + 503"""
import pytest

from core.exceptions import ServiceUnavailableError
from services import pirivoice_client


def _auth(user: dict) -> dict:
    return {"Authorization": f"Bearer {user['token']}"}


@pytest.mark.asyncio
async def test_levels_and_grade_proxy(admin, student, client, monkeypatch):
    async def fake_levels():
        return {"levels": ["ม.4", "ม.5"]}

    async def fake_grade(level: str):
        return {"level": level, "rooms": []}

    monkeypatch.setattr(pirivoice_client.client, "get_levels", fake_levels)
    monkeypatch.setattr(pirivoice_client.client, "get_grade", fake_grade)

    headers = _auth(admin)
    res = client.get("/api/v1/pirivoice-users/levels", headers=headers)
    assert res.status_code == 200 and res.json()["levels"] == ["ม.4", "ม.5"]

    res = client.get("/api/v1/pirivoice-users/grade", params={"level": "ม.4"}, headers=headers)
    assert res.status_code == 200 and res.json()["level"] == "ม.4"

    # student ไม่มี VIEW_ROSTERS → 403
    assert client.get(
        "/api/v1/pirivoice-users/levels", headers=_auth(student),
    ).status_code == 403


@pytest.mark.asyncio
async def test_get_grade_sorts_rooms_naturally(monkeypatch):
    async def fake_get_json(path, params=None):
        assert path == "/api/internal/roster/grade"
        assert params == {"level": "ม.4"}
        return {
            "level": "ม.4",
            "rooms": [
                {"room_code": "ม.4/10"},
                {"room_code": "ม.4/2"},
                {"room_code": "ม.4/1"},
                {"room_code": "ม.4/11"},
            ],
        }

    monkeypatch.setattr(pirivoice_client.client, "_strict_get_json", fake_get_json)
    data = await pirivoice_client.client.get_grade("ม.4")
    assert [r["room_code"] for r in data["rooms"]] == [
        "ม.4/1", "ม.4/2", "ม.4/10", "ม.4/11",
    ]


@pytest.mark.asyncio
async def test_proxy_returns_503_when_pirivoice_down(admin, client, monkeypatch):
    async def boom():
        raise ServiceUnavailableError("PIRIVOICE ล่ม")

    monkeypatch.setattr(pirivoice_client.client, "get_levels", boom)
    res = client.get("/api/v1/pirivoice-users/levels", headers=_auth(admin))
    assert res.status_code == 503
