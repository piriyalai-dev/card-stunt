"""Admin readiness endpoint (Phase 4).

Uses the in-memory presence store (conftest sets ENV=test) and real PostgreSQL.
"""
import pytest

from core import presence
from core.config import settings
from core.exceptions import ServiceUnavailableError
from core.live_state_cache import live_state_cache
import core.rbac as rbac
from tests.test_live import _publish


def _auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _enable(monkeypatch, **kwargs):
    values = {"PRESENCE_ENABLED": True, "LIVE_ACK_ENABLED": True}
    values.update(kwargs)
    for key, value in values.items():
        monkeypatch.setattr(settings, key, value)


def _url(event_row) -> str:
    return f"/api/v1/events/{event_row['id']}/readiness"


def _add_roster(client, admin, event_row, stand_row, student, row=0, col=0):
    res = client.post(
        f"/api/v1/events/{event_row['id']}/rosters",
        json={
            "stand_id": stand_row["id"],
            "row_index": row,
            "col_index": col,
            "student_name": "Student",
            "student_code": student["student_code"],
        },
        headers=_auth(admin["token"]),
    )
    assert res.status_code == 200, res.text
    return res.json()


def _live(client, admin, event_row) -> dict:
    res = client.get(
        f"/api/v1/events/{event_row['id']}/live",
        headers=_auth(admin["token"]),
    )
    assert res.status_code == 200, res.text
    return res.json()


async def _open(event_row, student) -> dict:
    return await presence.open_session(
        event_id=event_row["id"], slug="sport69",
        user_id=student["id"], identity=f"sc:{student['student_code']}",
    )


async def _pong(sid: str, times: int = 2, visibility: str = "visible") -> None:
    for _ in range(times):
        probe = await presence.issue_probe(sid, 20000, force=True)
        assert probe is not None
        result = await presence.record_pong(
            sid, probe["n"], visibility=visibility, mode="focus", cache_ok=True,
            now=probe["issued_ms"] + 50,
        )
        assert result["ok"]


def _seat(body: dict, row: int = 0, col: int = 0) -> dict:
    return next(
        seat
        for stand in body["stands"]
        for seat in stand["seats"]
        if seat["row_index"] == row and seat["col_index"] == col
    )


def test_readiness_rbac(client, admin, designer, staff, student, event_row):
    url = _url(event_row)
    for actor in (admin, designer, staff):
        assert client.get(url, headers=_auth(actor["token"])).status_code == 200
    assert client.get(url, headers=_auth(student["token"])).status_code == 403


def test_readiness_permission_or(monkeypatch, client, staff, event_row):
    url = _url(event_row)

    def only(perms):
        return lambda role: {"is_admin": False, "permissions": perms}

    monkeypatch.setattr(rbac, "get_role_info", only(["VIEW_ROSTERS"]))
    assert client.get(url, headers=_auth(staff["token"])).status_code == 200

    monkeypatch.setattr(rbac, "get_role_info", only(["CONTROL_LIVE"]))
    assert client.get(url, headers=_auth(staff["token"])).status_code == 200

    monkeypatch.setattr(rbac, "get_role_info", only(["VIEW_EVENTS"]))
    assert client.get(url, headers=_auth(staff["token"])).status_code == 403


def test_readiness_unknown_event(client, admin):
    res = client.get("/api/v1/events/999999/readiness", headers=_auth(admin["token"]))
    assert res.status_code == 404


@pytest.mark.asyncio
async def test_readiness_roster_left_join_unknown(
    client, admin, student, event_row, stand_row, palette_row,
):
    await _publish(client, admin, event_row, stand_row, palette_row, count=1)
    _add_roster(client, admin, event_row, stand_row, student)

    res = client.get(_url(event_row), headers=_auth(admin["token"]))
    assert res.status_code == 200, res.text
    body = res.json()

    seat = _seat(body)
    assert seat["state"] == "unknown"
    assert seat["ever_connected"] is False
    assert seat["cue"]["state"] == "none"
    assert body["summary"]["assigned"] == 1
    assert body["summary"]["unknown"] == 1
    assert body["summary"]["empty"] == stand_row["rows"] * stand_row["cols"] - 1


@pytest.mark.asyncio
async def test_readiness_healthy_synced(
    monkeypatch, client, admin, student, event_row, stand_row, palette_row,
):
    _enable(monkeypatch)
    await _publish(client, admin, event_row, stand_row, palette_row, count=2)
    _add_roster(client, admin, event_row, stand_row, student)

    session = await _open(event_row, student)
    await _pong(session["sid"])
    live = _live(client, admin, event_row)
    await presence.record_cue_ack(
        session["sid"], received_seq=live["live_seq"], applied_seq=live["live_seq"],
        stunt_id=live["current_stunt_id"], applied=True, mode="focus", cache_ok=True,
    )

    body = client.get(_url(event_row), headers=_auth(admin["token"])).json()
    seat = _seat(body)
    assert seat["state"] == "healthy"
    assert seat["cue"]["state"] == "synced"
    assert seat["network"]["visibility"] == "visible"
    assert seat["network"]["mode"] == "focus"
    assert len(seat["sessions"]) == 1 and seat["sessions"][0]["primary"] is True


@pytest.mark.asyncio
async def test_readiness_cue_received_not_applied(
    monkeypatch, client, admin, student, event_row, stand_row, palette_row,
):
    _enable(monkeypatch)
    await _publish(client, admin, event_row, stand_row, palette_row, count=2)
    _add_roster(client, admin, event_row, stand_row, student)
    session = await _open(event_row, student)
    await _pong(session["sid"])
    live = _live(client, admin, event_row)
    await presence.record_cue_ack(
        session["sid"], received_seq=live["live_seq"], applied_seq=0,
        stunt_id=None, applied=False, mode="focus", cache_ok=True,
    )
    body = client.get(_url(event_row), headers=_auth(admin["token"])).json()
    assert _seat(body)["cue"]["state"] == "received_not_applied"


@pytest.mark.asyncio
async def test_readiness_cue_stale(
    monkeypatch, client, admin, student, event_row, stand_row, palette_row,
):
    _enable(monkeypatch)
    await _publish(client, admin, event_row, stand_row, palette_row, count=2)
    _add_roster(client, admin, event_row, stand_row, student)
    session = await _open(event_row, student)
    await _pong(session["sid"])

    old = _live(client, admin, event_row)
    advance = client.post(
        f"/api/v1/events/{event_row['id']}/live/advance",
        json={"action": "next"}, headers=_auth(admin["token"]),
    )
    assert advance.status_code == 200, advance.text
    live_state_cache.invalidate(event_row["id"])

    await presence.record_cue_ack(
        session["sid"], received_seq=old["live_seq"], applied_seq=0,
        stunt_id=None, applied=False, mode="focus", cache_ok=True,
    )
    body = client.get(_url(event_row), headers=_auth(admin["token"])).json()
    assert _seat(body)["cue"]["state"] == "stale"


@pytest.mark.asyncio
async def test_readiness_http_only_is_not_green(
    monkeypatch, client, admin, student, event_row, stand_row, palette_row,
):
    _enable(monkeypatch)
    await _publish(client, admin, event_row, stand_row, palette_row, count=1)
    _add_roster(client, admin, event_row, stand_row, student)
    await presence.touch_http(event_row["id"], f"sc:{student['student_code']}")

    body = client.get(_url(event_row), headers=_auth(admin["token"])).json()
    seat = _seat(body)
    assert seat["state"] == "degraded"
    assert seat["reason"] == "http_only"
    assert seat["ever_connected"] is False


@pytest.mark.asyncio
async def test_readiness_blocked_and_empty(
    client, admin, student, event_row, stand_row, palette_row,
):
    await _publish(client, admin, event_row, stand_row, palette_row, count=1)
    blocked = client.patch(
        f"/api/v1/stands/{stand_row['id']}/blocked-seats",
        json={"blocked_seats": [{"row": 0, "col": 2}]},
        headers=_auth(admin["token"]),
    )
    assert blocked.status_code == 200, blocked.text
    _add_roster(client, admin, event_row, stand_row, student, row=0, col=0)

    body = client.get(_url(event_row), headers=_auth(admin["token"])).json()
    stand = body["stands"][0]
    assert {"row": 0, "col": 2} in stand["blocked_seats"]
    assert all(not (s["row_index"] == 0 and s["col_index"] == 2) for s in stand["seats"])
    assert body["summary"]["blocked"] == 1
    assert body["summary"]["assigned"] == 1
    assert body["summary"]["empty"] == stand_row["rows"] * stand_row["cols"] - 2


@pytest.mark.asyncio
async def test_readiness_etag_304_and_state_change(
    monkeypatch, client, admin, student, event_row, stand_row, palette_row,
):
    await _publish(client, admin, event_row, stand_row, palette_row, count=1)
    _add_roster(client, admin, event_row, stand_row, student)

    first = client.get(_url(event_row), headers=_auth(admin["token"]))
    assert first.status_code == 200
    etag = first.headers["etag"]
    assert etag

    second = client.get(
        _url(event_row), headers={**_auth(admin["token"]), "If-None-Match": etag},
    )
    assert second.status_code == 304
    assert second.content == b""

    # HTTP evidence เปลี่ยน state unknown → degraded/http_only ⇒ ETag ใหม่
    _enable(monkeypatch)
    await presence.touch_http(event_row["id"], f"sc:{student['student_code']}")
    third = client.get(
        _url(event_row), headers={**_auth(admin["token"]), "If-None-Match": etag},
    )
    assert third.status_code == 200
    assert third.headers["etag"] != etag
    assert _seat(third.json())["reason"] == "http_only"


def test_readiness_flag_off_shows_layout(monkeypatch, client, admin, student, event_row, stand_row):
    monkeypatch.setattr(settings, "PRESENCE_ENABLED", False)
    _add_roster(client, admin, event_row, stand_row, student)
    body = client.get(_url(event_row), headers=_auth(admin["token"])).json()
    assert body["presence_enabled"] is False
    assert body["presence_available"] is False
    seat = _seat(body)
    assert seat["state"] == "unknown"
    assert seat["reason"] == "presence_disabled"


def test_readiness_redis_down_is_grey(monkeypatch, client, admin, student, event_row, stand_row):
    _enable(monkeypatch)
    _add_roster(client, admin, event_row, stand_row, student)

    async def _down(*args, **kwargs):
        raise ServiceUnavailableError("presence store ไม่พร้อม (Redis)")

    monkeypatch.setattr(presence, "snapshot", _down)
    res = client.get(_url(event_row), headers=_auth(admin["token"]))
    assert res.status_code == 200
    body = res.json()
    assert body["presence_available"] is False
    seat = _seat(body)
    assert seat["state"] == "unknown"
    assert seat["reason"] == "presence_unavailable"


@pytest.mark.asyncio
async def test_readiness_projection_hides_nonce_and_raw_sid(
    monkeypatch, client, admin, student, event_row, stand_row, palette_row,
):
    _enable(monkeypatch)
    await _publish(client, admin, event_row, stand_row, palette_row, count=1)
    _add_roster(client, admin, event_row, stand_row, student)
    session = await _open(event_row, student)
    probe = await presence.issue_probe(session["sid"], 20000, force=True)
    assert probe is not None

    res = client.get(_url(event_row), headers=_auth(admin["token"]))
    assert res.status_code == 200
    text = res.text
    assert probe["n"] not in text
    assert "pending_n" not in text
    assert session["sid"] not in text
    assert '"user_id"' not in text
    assert "sid_short" in text


@pytest.mark.asyncio
async def test_readiness_primary_session_not_mixed(
    monkeypatch, client, admin, student, event_row, stand_row, palette_row,
):
    _enable(monkeypatch)
    await _publish(client, admin, event_row, stand_row, palette_row, count=2)
    _add_roster(client, admin, event_row, stand_row, student)
    first = await _open(event_row, student)
    second = await _open(event_row, student)
    await _pong(first["sid"], times=1)
    await _pong(second["sid"], times=2)

    live = _live(client, admin, event_row)
    await presence.record_cue_ack(
        second["sid"], received_seq=live["live_seq"], applied_seq=live["live_seq"],
        stunt_id=live["current_stunt_id"], applied=True, mode="focus", cache_ok=True,
    )

    body = client.get(_url(event_row), headers=_auth(admin["token"])).json()
    seat = _seat(body)
    assert len(seat["sessions"]) == 2
    assert sum(1 for s in seat["sessions"] if s["primary"]) == 1
    assert seat["sessions"][0]["primary"] is True
    assert seat["cue"]["state"] == "synced"
