"""Temporary substitution must open/close the real seat viewer for the right person.

Business rules exercised here:
* assigning a reserve gives them the covered seat's paper immediately (waiting),
* the permanent owner loses viewer access only for that covered seat,
* returning/cancelling the seat or closing the round restores the owner and ends
  the substitute's temporary rights,
* a reserve without an assignment sees "waiting for staff" (403 RESERVE_WAITING)
  and the event is still listed in my-events,
* permission changes never touch the website-usage statistics tables.
"""
from uuid import uuid4

import pytest

pytestmark = pytest.mark.asyncio


def _auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(autouse=True)
def participating_room_directory(monkeypatch):
    from services import pirivoice_client

    async def get_grade(level):
        return {"level": level, "rooms": [
            {"room_code": f"{level}/{room}", "students": []} for room in range(1, 12)
        ]}

    monkeypatch.setattr(pirivoice_client.client, "get_grade", get_grade)



async def _user(pool, client, username, pvid, code=None, role="student"):
    async with pool.acquire() as conn:
        uid = await conn.fetchval(
            "INSERT INTO users(username, display_name, role, pirivoice_user_id, student_code)"
            " VALUES($1,$4,$5,$2,$3) RETURNING id",
            username, pvid, code, username, role,
        )
    res = client.post("/api/v1/auth/test-session", json={"user_id": uid})
    assert res.status_code == 200, res.text
    return {"id": uid, "token": res.json()["access_token"]}


async def _flow_to_assignment(client, admin, pool, eid):
    stand = client.post(
        f"/api/v1/events/{eid}/stands",
        json={"name": "โซนกลาง", "rows": 9, "cols": 33}, headers=_auth(admin["token"]),
    )
    assert stand.status_code == 200, stand.text
    stand_id = stand.json()["id"]

    for name, row, col, room, pvid in (
        ("สมชาย ใจดี", 4, 16, "ม.4/1", 700001),
        ("สมหญิง รักเรียน", 1, 16, "ม.4/1", 700002),
    ):
        res = client.post(
            f"/api/v1/events/{eid}/rosters",
            json={"stand_id": stand_id, "row_index": row, "col_index": col,
                  "student_name": name, "student_code": str(40000 + row * 100 + col),
                  "classroom": room},
            headers=_auth(admin["token"]),
        )
        assert res.status_code == 200, res.text
        async with pool.acquire() as conn:
            await conn.execute(
                "UPDATE seat_rosters SET classroom=$1, pirivoice_user_id=$2 WHERE id=$3",
                room, pvid, res.json()["id"],
            )

    async with pool.acquire() as conn:
        pid = await conn.fetchval(
            "SELECT id FROM positions WHERE system_key='reserve' AND deleted_at IS NULL"
        )
        await conn.execute(
            "INSERT INTO position_assignments(event_id, position_id, pirivoice_user_id,"
            " student_code, student_name, classroom) VALUES($1,$2,700003,'50003','สำรอง หนึ่ง','ม.4/2')",
            eid, pid,
        )
        await conn.execute(
            "UPDATE events SET public_access_enabled=TRUE, published_version=1, status='active'"
            " WHERE id=$1", eid,
        )

    h = _auth(admin["token"])
    created = client.post(
        f"/api/v1/events/{eid}/checkin/rounds", json={"name": "ซ้อมบ่าย"}, headers=h
    )
    assert created.status_code == 201, created.text
    rid = created.json()["id"]
    detail = client.get(f"/api/v1/events/{eid}/checkin/rounds/{rid}", headers=h).json()
    assert client.post(f"/api/v1/events/{eid}/checkin/rounds/{rid}/open", headers=h).status_code == 200

    for person in detail["people"]:
        res = client.post(
            f"/api/v1/events/{eid}/checkin/rounds/{rid}/results/room",
            json={"person_key": person["key"], "status": "present", "activity": None,
                  "expected_revision": 0, "request_id": str(uuid4())},
            headers=h,
        )
        assert res.status_code == 200, res.text
    for room in ("ม.4/1", "ม.4/2"):
        res = client.post(
            f"/api/v1/events/{eid}/checkin/rounds/{rid}/submissions",
            json={"kind": "room", "scope_key": room, "action": "submit",
                  "request_id": str(uuid4())},
            headers=h,
        )
        assert res.status_code == 200, res.text
    assert client.post(
        f"/api/v1/events/{eid}/checkin/rounds/{rid}/release", headers=h
    ).status_code == 200
    for label, result in (("E17", "missing"), ("B17", "found")):
        res = client.post(
            f"/api/v1/events/{eid}/checkin/rounds/{rid}/results/seat",
            json={"seat_key": f"{stand_id}:{label}", "result": result,
                  "expected_revision": 0, "request_id": str(uuid4())},
            headers=h,
        )
        assert res.status_code == 200, res.text
    res = client.post(
        f"/api/v1/events/{eid}/checkin/rounds/{rid}/submissions",
        json={"kind": "row", "scope_key": f"{stand_id}:16", "action": "submit",
              "request_id": str(uuid4())},
        headers=h,
    )
    assert res.status_code == 200, res.text
    detail = client.get(f"/api/v1/events/{eid}/checkin/rounds/{rid}", headers=h).json()
    reserve = next(p for p in detail["people"] if p["is_reserve"])
    assigned = client.post(
        f"/api/v1/events/{eid}/checkin/rounds/{rid}/coverages",
        json={"seat_key": f"{stand_id}:E17", "substitute_key": reserve["key"],
              "expected_version": detail["round"]["version"], "request_id": str(uuid4())},
        headers=h,
    )
    assert assigned.status_code == 201, assigned.text
    return {"stand_id": stand_id, "round_id": rid, "coverage_id": assigned.json()["id"],
            "reserve_key": reserve["key"]}


async def test_substitution_controls_viewer_access(client, admin, event_with_palettes, db_pool):
    eid = event_with_palettes["id"]
    owner_e = await _user(db_pool, client, "owner_e", 700001, "40001")
    owner_b = await _user(db_pool, client, "owner_b", 700002, "40002")
    reserve = await _user(db_pool, client, "reserve_1", 700003, "50003")

    slug = event_with_palettes["slug"]
    seat_url = f"/api/v1/viewer/events/{slug}/my-seat"

    # Before any check-in round: both owners see their own paper; the reserve
    # is listed for the event but told to wait for staff, without roster access.
    assert client.get(seat_url, headers=_auth(owner_e["token"])).status_code == 404  # not published yet
    flow = await _flow_to_assignment(client, admin, db_pool, eid)

    # Flow above published the event before the round snapshot; owner still sees
    # their own seat until the coverage is assigned? Assignment already happened.
    res = client.get(seat_url, headers=_auth(reserve["token"]))
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["seat_label"] == "17"
    assert body["row_label"] == "E"
    assert body["substitution"]["active"] is True
    assert body["substitution"]["status"] == "waiting"
    assert body["substitution"]["label"] == "E17"
    assert body["student"]["student_name"] == "reserve_1"

    # The permanent owner of E17 is paused; B17's owner is unaffected.
    res = client.get(seat_url, headers=_auth(owner_e["token"]))
    assert res.status_code == 403
    assert res.json()["detail"] == "SEAT_SUBSTITUTED"
    res = client.get(seat_url, headers=_auth(owner_b["token"]))
    assert res.status_code == 200, res.text
    assert res.json()["student"]["student_name"] == "สมหญิง รักเรียน"

    events = client.get("/api/v1/viewer/my-events", headers=_auth(reserve["token"])).json()
    row = next(e for e in events if e["slug"] == slug)
    assert row["role"] == "reserve"
    assert row["reserve_status"] == "assigned"
    assert row["seat_label"] == "E17"
    owner_events = client.get("/api/v1/viewer/my-events", headers=_auth(owner_e["token"])).json()
    assert next(e for e in owner_events if e["slug"] == slug)["substituted"] is True

    # Version check follows the same gate.
    assert client.get(
        f"/api/v1/viewer/events/{slug}/version", headers=_auth(reserve["token"])
    ).status_code == 200
    res = client.get(f"/api/v1/viewer/events/{slug}/version", headers=_auth(owner_e["token"]))
    assert res.status_code == 403 and res.json()["detail"] == "SEAT_SUBSTITUTED"

    # Cancelling the coverage returns the seat to the owner and ends the
    # substitute's temporary viewer rights.
    detail = client.get(
        f"/api/v1/events/{eid}/checkin/rounds/{flow['round_id']}", headers=_auth(admin["token"])
    ).json()
    cov = next(c for c in detail["coverages"] if c["id"] == flow["coverage_id"])
    res = client.post(
        f"/api/v1/events/{eid}/checkin/rounds/{flow['round_id']}"
        f"/coverages/{flow['coverage_id']}/transition",
        json={"action": "cancel", "expected_version": cov["version"],
              "request_id": str(uuid4()), "reason": "คืนที่"},
        headers=_auth(admin["token"]),
    )
    assert res.status_code == 200, res.text
    res = client.get(seat_url, headers=_auth(owner_e["token"]))
    assert res.status_code == 200, res.text
    assert res.json()["student"]["student_name"] == "สมชาย ใจดี"
    res = client.get(seat_url, headers=_auth(reserve["token"]))
    assert res.status_code == 403
    assert res.json()["detail"] == "RESERVE_WAITING"

    # Reserve without an active assignment is told to wait (even after having
    # been assigned once in this event).
    events = client.get("/api/v1/viewer/my-events", headers=_auth(reserve["token"])).json()
    row = next(e for e in events if e["slug"] == slug)
    assert row["role"] == "reserve"
    assert row["reserve_status"] == "waiting"

    # Re-assign and confirm: access stays with the substitute while confirmed.
    detail = client.get(
        f"/api/v1/events/{eid}/checkin/rounds/{flow['round_id']}", headers=_auth(admin["token"])
    ).json()
    assigned2 = client.post(
        f"/api/v1/events/{eid}/checkin/rounds/{flow['round_id']}/coverages",
        json={"seat_key": f"{flow['stand_id']}:E17", "substitute_key": flow["reserve_key"],
              "expected_version": detail["round"]["version"], "request_id": str(uuid4())},
        headers=_auth(admin["token"]),
    )
    assert assigned2.status_code == 201, assigned2.text
    cov2 = assigned2.json()["id"]
    staff2 = await _user(db_pool, client, "staff_confirm", 700021, role="staff")
    grant = client.post(
        f"/api/v1/events/{eid}/checkin/rounds/{flow['round_id']}/scopes",
        json={"user_id": staff2["id"], "kind": "event", "scope_key": "", "can_release": True},
        headers=_auth(admin["token"]),
    )
    assert grant.status_code == 201, grant.text
    conf = client.post(
        f"/api/v1/events/{eid}/checkin/rounds/{flow['round_id']}"
        f"/coverages/{cov2}/transition",
        json={"action": "confirm", "expected_version": 1, "request_id": str(uuid4())},
        headers=_auth(staff2["token"]),
    )
    assert conf.status_code == 200, conf.text
    body = client.get(seat_url, headers=_auth(reserve["token"])).json()
    assert body["substitution"]["status"] == "confirmed"
    assert client.get(seat_url, headers=_auth(owner_e["token"])).status_code == 403

    # Closing the round ends temporary rights and restores the owner.
    closed = client.post(
        f"/api/v1/events/{eid}/checkin/rounds/{flow['round_id']}/close",
        headers=_auth(admin["token"]),
    )
    assert closed.status_code == 200, closed.text
    assert client.get(seat_url, headers=_auth(owner_e["token"])).status_code == 200
    res = client.get(seat_url, headers=_auth(reserve["token"]))
    assert res.status_code == 403
    assert res.json()["detail"] == "RESERVE_WAITING"

    # Viewing never wrote website-usage statistics.
    async with db_pool.acquire() as conn:
        stats = await conn.fetchval("SELECT COUNT(*) FROM attendance_rounds WHERE event_id=$1", eid)
    assert stats == 0


async def test_reserve_waiting_before_assignment(client, admin, event_with_palettes, db_pool):
    eid = event_with_palettes["id"]
    reserve = await _user(db_pool, client, "reserve_wait", 700011)
    async with db_pool.acquire() as conn:
        pid = await conn.fetchval(
            "SELECT id FROM positions WHERE system_key='reserve' AND deleted_at IS NULL"
        )
        await conn.execute(
            "INSERT INTO position_assignments(event_id, position_id, pirivoice_user_id,"
            " student_code, student_name, classroom) VALUES($1,$2,700011,'50011','สำรอง รอ','ม.4/2')",
            eid, pid,
        )
        await conn.execute(
            "UPDATE events SET public_access_enabled=TRUE, published_version=1, status='active'"
            " WHERE id=$1", eid,
        )
    slug = event_with_palettes["slug"]
    events = client.get("/api/v1/viewer/my-events", headers=_auth(reserve["token"])).json()
    row = next(e for e in events if e["slug"] == slug)
    assert row["role"] == "reserve"
    assert row["reserve_status"] == "waiting"
    res = client.get(f"/api/v1/viewer/events/{slug}/my-seat", headers=_auth(reserve["token"]))
    assert res.status_code == 403
    assert res.json()["detail"] == "RESERVE_WAITING"
    # Unrelated user still gets the original NOT_IN_ROSTER and sees no event.
    other = await _user(db_pool, client, "other_student", 700012)
    assert client.get("/api/v1/viewer/my-events", headers=_auth(other["token"])).json() == []
    res = client.get(
        f"/api/v1/viewer/events/{slug}/my-seat", headers=_auth(other["token"])
    )
    assert res.status_code == 403 and res.json()["detail"] == "NOT_IN_ROSTER"
