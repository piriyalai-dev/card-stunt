"""Staff Row Seat Manager — rows-summary / rows / PUT seats (reject/move/swap) / DELETE."""
import pytest

from core.config import settings
from services import pirivoice_client


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


def _mock_get_user(monkeypatch):
    monkeypatch.setattr(settings, "SSO_INTERNAL_SECRET", "secret")
    monkeypatch.setattr(settings, "PIRIVOICE_INTERNAL_BASE_URL", "http://pirivoice.test")

    async def _fake(pvid):
        return {
            "pirivoice_user_id": pvid, "username": f"pv_{pvid}", "student_id": str(pvid),
            "full_name": f"ชื่อ {pvid}", "classroom": "ม.6/1",
        }
    monkeypatch.setattr(pirivoice_client.client, "get_user", _fake)


async def _add_staff(pool, event_id, staff_id):
    async with pool.acquire() as conn:
        await conn.execute(
            "INSERT INTO event_members (event_id, user_id, role) VALUES ($1,$2,'staff')"
            " ON CONFLICT DO NOTHING", event_id, staff_id,
        )


def _event_version(client, event_id, token):
    r = client.get(f"/api/v1/events/{event_id}", headers=_auth(token))
    assert r.status_code == 200, r.text
    return r.json()["version"]


def _seat_rosters(client, event_id, stand_id, row_index, token):
    r = client.get(f"/api/v1/events/{event_id}/stands/{stand_id}/rows/{row_index}",
                   headers=_auth(token))
    assert r.status_code == 200, r.text
    return r.json()


@pytest.mark.asyncio
async def test_rows_summary(client, staff, event_row, stand_row, db_pool):
    await _add_staff(db_pool, event_row["id"], staff["id"])
    r = client.get(f"/api/v1/events/{event_row['id']}/stands/{stand_row['id']}/rows-summary",
                   headers=_auth(staff["token"]))
    assert r.status_code == 200, r.text
    rows = r.json()
    assert len(rows) == 9  # stand rows=9
    assert rows[0]["total_seats"] == 33
    assert rows[0]["assigned_count"] == 0


@pytest.mark.asyncio
async def test_assign_and_row_seats(client, staff, event_row, stand_row, db_pool, monkeypatch):
    await _add_staff(db_pool, event_row["id"], staff["id"])
    _mock_get_user(monkeypatch)
    r = client.put(f"/api/v1/events/{event_row['id']}/stands/{stand_row['id']}/seats/0/0",
                   json={"pirivoice_user_id": 3001},
                   headers=_auth(staff["token"]))
    assert r.status_code == 200, r.text
    assert r.json()["roster"]["student_code"] == "3001"

    rows = client.get(f"/api/v1/events/{event_row['id']}/stands/{stand_row['id']}/rows/0",
                      headers=_auth(staff["token"]))
    assert rows.status_code == 200
    seat0 = rows.json()[0]
    assert seat0["roster"]["student_code"] == "3001"
    assert seat0["roster"]["classroom"] == "ม.6/1"


@pytest.mark.asyncio
async def test_assign_blocked_400(client, staff, admin, event_row, stand_row, db_pool, monkeypatch):
    await _add_staff(db_pool, event_row["id"], staff["id"])
    _mock_get_user(monkeypatch)
    # admin บล็อกที่นั่ง (0,0) ก่อน
    assert client.patch(f"/api/v1/stands/{stand_row['id']}/blocked-seats",
                        json={"blocked_seats": [{"row": 0, "col": 0}]},
                        headers=_auth(admin["token"])).status_code == 200
    r = client.put(f"/api/v1/events/{event_row['id']}/stands/{stand_row['id']}/seats/0/0",
                   json={"pirivoice_user_id": 3001},
                   headers=_auth(staff["token"]))
    assert r.status_code == 400


@pytest.mark.asyncio
async def test_assign_reject_409(client, staff, event_row, stand_row, db_pool, monkeypatch):
    await _add_staff(db_pool, event_row["id"], staff["id"])
    _mock_get_user(monkeypatch)
    base = f"/api/v1/events/{event_row['id']}/stands/{stand_row['id']}/seats"
    assert client.put(f"{base}/0/0", json={"pirivoice_user_id": 3001},
                      headers=_auth(staff["token"])).status_code == 200
    r = client.put(f"{base}/0/1", json={"pirivoice_user_id": 3001},
                   headers=_auth(staff["token"]))  # default reject
    assert r.status_code == 409
    assert r.json()["detail"]["code"] == "STUDENT_ALREADY_ASSIGNED"
    assert r.json()["detail"]["conflict_seat"]["row_index"] == 0
    assert r.json()["detail"]["conflict_seat"]["col_index"] == 0


@pytest.mark.asyncio
async def test_assign_move(client, staff, event_row, stand_row, db_pool, monkeypatch):
    await _add_staff(db_pool, event_row["id"], staff["id"])
    _mock_get_user(monkeypatch)
    base = f"/api/v1/events/{event_row['id']}/stands/{stand_row['id']}/seats"
    assert client.put(f"{base}/0/0", json={"pirivoice_user_id": 3001},
                      headers=_auth(staff["token"])).status_code == 200
    r = client.put(f"{base}/0/1", json={
        "pirivoice_user_id": 3001, "conflict_mode": "move",
        "expected_occupant_roster_id": None,
        "expected_version": _event_version(client, event_row["id"], staff["token"]),
    }, headers=_auth(staff["token"]))
    assert r.status_code == 200, r.text
    rows = client.get(f"/api/v1/events/{event_row['id']}/stands/{stand_row['id']}/rows/0",
                      headers=_auth(staff["token"])).json()
    assert rows[0]["roster"] is None          # ที่นั่งเดิมว่าง
    assert rows[1]["roster"]["student_code"] == "3001"  # ย้ายมาที่นั่งใหม่


@pytest.mark.asyncio
async def test_assign_swap(client, staff, event_row, stand_row, db_pool, monkeypatch):
    await _add_staff(db_pool, event_row["id"], staff["id"])
    _mock_get_user(monkeypatch)
    base = f"/api/v1/events/{event_row['id']}/stands/{stand_row['id']}/seats"
    assert client.put(f"{base}/0/0", json={"pirivoice_user_id": 3001},
                      headers=_auth(staff["token"])).status_code == 200
    assert client.put(f"{base}/0/1", json={"pirivoice_user_id": 3002},
                      headers=_auth(staff["token"])).status_code == 200
    before = _seat_rosters(client, event_row["id"], stand_row["id"], 0, staff["token"])
    b_roster_id = before[1]["roster"]["id"]
    version = _event_version(client, event_row["id"], staff["token"])
    r = client.put(f"{base}/0/1", json={
        "pirivoice_user_id": 3001, "conflict_mode": "swap",
        "expected_occupant_roster_id": b_roster_id,
        "expected_version": version,
    }, headers=_auth(staff["token"]))
    assert r.status_code == 200, r.text
    rows = _seat_rosters(client, event_row["id"], stand_row["id"], 0, staff["token"])
    assert rows[0]["roster"]["student_code"] == "3002"  # B สลับมาที่ (0,0)
    assert rows[1]["roster"]["student_code"] == "3001"  # A ไปที่ (0,1)


@pytest.mark.asyncio
async def test_assign_move_swap_require_expected_state_422(client, staff, event_row, stand_row, db_pool, monkeypatch):
    await _add_staff(db_pool, event_row["id"], staff["id"])
    _mock_get_user(monkeypatch)
    base = f"/api/v1/events/{event_row['id']}/stands/{stand_row['id']}/seats"
    assert client.put(f"{base}/0/0", json={"pirivoice_user_id": 3001},
                      headers=_auth(staff["token"])).status_code == 200
    for mode in ("move", "swap"):
        r = client.put(f"{base}/0/1", json={"pirivoice_user_id": 3001, "conflict_mode": mode},
                       headers=_auth(staff["token"]))
        assert r.status_code == 422, (mode, r.text)
    # expected_version required, expected_occupant_roster_id must be present (null allowed)
    r = client.put(f"{base}/0/1", json={
        "pirivoice_user_id": 3001, "conflict_mode": "move", "expected_occupant_roster_id": None,
    }, headers=_auth(staff["token"]))
    assert r.status_code == 422, r.text
    r = client.put(f"{base}/0/1", json={
        "pirivoice_user_id": 3001, "conflict_mode": "move", "expected_version": 1,
    }, headers=_auth(staff["token"]))
    assert r.status_code == 422, r.text


@pytest.mark.asyncio
async def test_assign_swap_stale_version_409(client, staff, event_row, stand_row, db_pool, monkeypatch):
    await _add_staff(db_pool, event_row["id"], staff["id"])
    _mock_get_user(monkeypatch)
    base = f"/api/v1/events/{event_row['id']}/stands/{stand_row['id']}/seats"
    assert client.put(f"{base}/0/0", json={"pirivoice_user_id": 3001},
                      headers=_auth(staff["token"])).status_code == 200
    assert client.put(f"{base}/0/1", json={"pirivoice_user_id": 3002},
                      headers=_auth(staff["token"])).status_code == 200
    before = _seat_rosters(client, event_row["id"], stand_row["id"], 0, staff["token"])
    b_roster_id = before[1]["roster"]["id"]
    version = _event_version(client, event_row["id"], staff["token"])
    r = client.put(f"{base}/0/1", json={
        "pirivoice_user_id": 3001, "conflict_mode": "swap",
        "expected_occupant_roster_id": b_roster_id,
        "expected_version": version - 1,
    }, headers=_auth(staff["token"]))
    assert r.status_code == 409, r.text
    detail = r.json()["detail"]
    assert detail["code"] == "SEAT_STATE_CHANGED"
    assert detail["current"]["version"] == version
    assert detail["current"]["occupant"]["id"] == b_roster_id
    after = _seat_rosters(client, event_row["id"], stand_row["id"], 0, staff["token"])
    assert after[0]["roster"]["student_code"] == "3001"
    assert after[1]["roster"]["student_code"] == "3002"


@pytest.mark.asyncio
async def test_assign_swap_stale_occupant_409(client, staff, event_row, stand_row, db_pool, monkeypatch):
    await _add_staff(db_pool, event_row["id"], staff["id"])
    _mock_get_user(monkeypatch)
    base = f"/api/v1/events/{event_row['id']}/stands/{stand_row['id']}/seats"
    assert client.put(f"{base}/0/0", json={"pirivoice_user_id": 3001},
                      headers=_auth(staff["token"])).status_code == 200
    assert client.put(f"{base}/0/1", json={"pirivoice_user_id": 3002},
                      headers=_auth(staff["token"])).status_code == 200
    version = _event_version(client, event_row["id"], staff["token"])
    # occupant id ไม่ตรงกับ roster ปัจจุบัน (เช่น หน้าจอค้าง occupant เก่า)
    r = client.put(f"{base}/0/1", json={
        "pirivoice_user_id": 3001, "conflict_mode": "swap",
        "expected_occupant_roster_id": 999999,
        "expected_version": version,
    }, headers=_auth(staff["token"]))
    assert r.status_code == 409, r.text
    assert r.json()["detail"]["code"] == "SEAT_STATE_CHANGED"
    after = _seat_rosters(client, event_row["id"], stand_row["id"], 0, staff["token"])
    assert after[0]["roster"]["student_code"] == "3001"
    assert after[1]["roster"]["student_code"] == "3002"


@pytest.mark.asyncio
async def test_assign_swap_target_became_occupied_409(client, staff, event_row, stand_row, db_pool, monkeypatch):
    await _add_staff(db_pool, event_row["id"], staff["id"])
    _mock_get_user(monkeypatch)
    base = f"/api/v1/events/{event_row['id']}/stands/{stand_row['id']}/seats"
    assert client.put(f"{base}/0/0", json={"pirivoice_user_id": 3001},
                      headers=_auth(staff["token"])).status_code == 200
    assert client.put(f"{base}/0/1", json={"pirivoice_user_id": 3002},
                      headers=_auth(staff["token"])).status_code == 200
    # ผู้ใช้เห็น(target ว่าง) + version ล่าสุด แต่ occupant เปลี่ยนไปแล้ว -> SEAT_STATE_CHANGED
    version = _event_version(client, event_row["id"], staff["token"])
    r = client.put(f"{base}/0/1", json={
        "pirivoice_user_id": 3001, "conflict_mode": "move",
        "expected_occupant_roster_id": None,
        "expected_version": version,
    }, headers=_auth(staff["token"]))
    assert r.status_code == 409, r.text
    assert r.json()["detail"]["code"] == "SEAT_STATE_CHANGED"
    after = _seat_rosters(client, event_row["id"], stand_row["id"], 0, staff["token"])
    assert after[0]["roster"]["student_code"] == "3001"
    assert after[1]["roster"]["student_code"] == "3002"


@pytest.mark.asyncio
async def test_assign_and_unassign_stale_version_409(client, staff, event_row, stand_row, db_pool, monkeypatch):
    await _add_staff(db_pool, event_row["id"], staff["id"])
    _mock_get_user(monkeypatch)
    base = f"/api/v1/events/{event_row['id']}/stands/{stand_row['id']}/seats"
    assert client.put(f"{base}/0/0", json={"pirivoice_user_id": 3001},
                      headers=_auth(staff["token"])).status_code == 200
    roster_id = _seat_rosters(client, event_row["id"], stand_row["id"], 0, staff["token"])[0]["roster"]["id"]
    version = _event_version(client, event_row["id"], staff["token"])
    # initial sign (reject) also checks provided expected_version
    r = client.put(f"{base}/0/1", json={
        "pirivoice_user_id": 3002,
        "expected_occupant_roster_id": None,
        "expected_version": version - 1,
    }, headers=_auth(staff["token"]))
    assert r.status_code == 409, r.text
    assert r.json()["detail"]["code"] == "SEAT_STATE_CHANGED"
    assert _seat_rosters(client, event_row["id"], stand_row["id"], 0, staff["token"])[1]["roster"] is None
    r = client.delete(f"{base}/0/0", params={
        "expected_occupant_roster_id": roster_id,
        "expected_version": version - 1,
    }, headers=_auth(staff["token"]))
    assert r.status_code == 409, r.text
    assert r.json()["detail"]["code"] == "SEAT_STATE_CHANGED"
    assert _seat_rosters(client, event_row["id"], stand_row["id"], 0, staff["token"])[0]["roster"]["student_code"] == "3001"


@pytest.mark.asyncio
async def test_unassign_stale_occupant_409(client, staff, event_row, stand_row, db_pool, monkeypatch):
    await _add_staff(db_pool, event_row["id"], staff["id"])
    _mock_get_user(monkeypatch)
    base = f"/api/v1/events/{event_row['id']}/stands/{stand_row['id']}/seats"
    assert client.put(f"{base}/0/0", json={"pirivoice_user_id": 3001},
                      headers=_auth(staff["token"])).status_code == 200
    roster_id = _seat_rosters(client, event_row["id"], stand_row["id"], 0, staff["token"])[0]["roster"]["id"]
    version = _event_version(client, event_row["id"], staff["token"])
    r = client.delete(f"{base}/0/0", params={
        "expected_occupant_roster_id": roster_id + 999,
        "expected_version": version,
    }, headers=_auth(staff["token"]))
    assert r.status_code == 409, r.text
    assert r.json()["detail"]["code"] == "SEAT_STATE_CHANGED"
    assert _seat_rosters(client, event_row["id"], stand_row["id"], 0, staff["token"])[0]["roster"]["student_code"] == "3001"
    r = client.delete(f"{base}/0/0", params={
        "expected_occupant_roster_id": roster_id,
        "expected_version": version,
    }, headers=_auth(staff["token"]))
    assert r.status_code == 200, r.text
    assert _seat_rosters(client, event_row["id"], stand_row["id"], 0, staff["token"])[0]["roster"] is None


@pytest.mark.asyncio
async def test_unassign_seat(client, staff, event_row, stand_row, db_pool, monkeypatch):
    await _add_staff(db_pool, event_row["id"], staff["id"])
    _mock_get_user(monkeypatch)
    base = f"/api/v1/events/{event_row['id']}/stands/{stand_row['id']}/seats"
    assert client.put(f"{base}/0/0", json={"pirivoice_user_id": 3001},
                      headers=_auth(staff["token"])).status_code == 200
    assert client.delete(f"{base}/0/0", headers=_auth(staff["token"])).status_code == 200
    rows = client.get(f"/api/v1/events/{event_row['id']}/stands/{stand_row['id']}/rows/0",
                      headers=_auth(staff["token"])).json()
    assert rows[0]["roster"] is None
