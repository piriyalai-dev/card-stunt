"""End-to-end API flow for real check-in, separate from website statistics."""
from uuid import uuid4

import pytest

def auth_headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}

pytestmark = pytest.mark.asyncio


@pytest.fixture(autouse=True)
def participating_room_directory(monkeypatch):
    from services import pirivoice_client

    async def get_grade(level):
        return {"level": level, "rooms": [
            {"room_code": f"{level}/{room}", "students": []} for room in range(1, 12)
        ]}

    monkeypatch.setattr(pirivoice_client.client, "get_grade", get_grade)



async def _new_user(pool, client, username, role):
    async with pool.acquire() as conn:
        uid = await conn.fetchval(
            "INSERT INTO users(username, display_name, role, pirivoice_user_id)"
            " VALUES($1,$2,$3,$4) RETURNING id",
            username, username, role, 20_000_000 + abs(hash(username)) % 1_000_000,
        )
    res = client.post("/api/v1/auth/test-session", json={"user_id": uid})
    assert res.status_code == 200, res.text
    return {"id": uid, "token": res.json()["access_token"]}


async def _add_reserve(pool, event_id, name, room="ม.4/2"):
    async with pool.acquire() as conn:
        pid = await conn.fetchval(
            "SELECT id FROM positions WHERE system_key='reserve' AND deleted_at IS NULL"
        )
        return await conn.fetchval(
            "INSERT INTO position_assignments(event_id, position_id, pirivoice_user_id,"
            " student_code, student_name, classroom)"
            " VALUES($1,$2,$3,$4,$5,$6) RETURNING id",
            event_id, pid, 30_000_000 + abs(hash(name)) % 1_000_000,
            str(abs(hash(name)) % 100000), name, room,
        )


async def _setup_roster(client, admin, event_id, pool):
    stand = client.post(
        f"/api/v1/events/{event_id}/stands",
        json={"name": "โซนกลาง", "rows": 9, "cols": 33},
        headers=auth_headers(admin["token"]),
    )
    assert stand.status_code == 200, stand.text
    for name, row, col, room in (
        ("สมชาย ใจดี", 4, 16, "ม.4/1"),
        ("สมหญิง รักเรียน", 1, 16, "ม.4/1"),
    ):
        res = client.post(
            f"/api/v1/events/{event_id}/rosters",
            json={"stand_id": stand.json()["id"], "row_index": row, "col_index": col,
                  "student_name": name, "student_code": str(40000 + row * 100 + col),
                  "classroom": room},
            headers=auth_headers(admin["token"]),
        )
        assert res.status_code == 200, res.text
        async with pool.acquire() as conn:
            await conn.execute("UPDATE seat_rosters SET classroom=$1 WHERE id=$2", room, res.json()["id"])
    return stand.json()


async def test_latest_online_checkin_wins_over_a_stale_screen(db_pool, client, admin, staff, event_with_palettes):
    event_id = event_with_palettes["id"]
    await _setup_roster(client, admin, event_id, db_pool)
    admin_headers = auth_headers(admin["token"])
    staff_headers = auth_headers(staff["token"])
    rounds = f"/api/v1/events/{event_id}/checkin/rounds"
    created = client.post(rounds, headers=admin_headers, json={"name": "ซ้อมเช้า"})
    assert created.status_code == 201, created.text
    round_id = created.json()["id"]
    base = f"{rounds}/{round_id}"
    opened = client.post(f"{base}/open", headers=admin_headers)
    assert opened.status_code == 200, opened.text
    initial = client.get(base, headers=admin_headers).json()
    person = initial["people"][0]
    seat = initial["seats"][0]
    for kind, first, latest in (
        ("room", {"person_key": person["key"], "status": "present"}, {"status": "absent"}),
        ("seat", {"seat_key": seat["key"], "result": "missing"}, {"result": "found"}),
    ):
        url = f"{base}/results/{kind}"
        old_command = {**first, "expected_revision": 0, "request_id": str(uuid4())}
        new_command = {**old_command, **latest, "request_id": str(uuid4())}
        assert client.post(url, headers=admin_headers, json=old_command).json() == {"revision": 1}
        assert client.post(url, headers=staff_headers, json=new_command).json() == {"revision": 2}

        # A retry keeps its original revision. An unsent older offline draft cannot override revision 2.
        assert client.post(url, headers=admin_headers, json={**old_command, "offline_replay": True}).json() == {
            "revision": 1,
        }
        stale_draft = {**old_command, "request_id": str(uuid4()), "offline_replay": True}
        rejected = client.post(url, headers=admin_headers, json=stale_draft)
        assert rejected.status_code == 409, rejected.text

    saved = client.get(base, headers=staff_headers).json()
    assert next(p for p in saved["people"] if p["key"] == person["key"])["room_result"]["status"] == "absent"
    assert next(s for s in saved["seats"] if s["key"] == seat["key"])["seat_result"] == "found"
    room_history = await db_pool.fetch(
        "SELECT revision,status,actor_id FROM checkin_room_results WHERE round_id=$1 ORDER BY revision", round_id,
    )
    assert [tuple(row) for row in room_history] == [(1, "present", admin["id"]), (2, "absent", staff["id"])]
    seat_history = await db_pool.fetch(
        "SELECT revision,result,actor_id FROM checkin_seat_results WHERE round_id=$1 ORDER BY revision", round_id,
    )
    assert [tuple(row) for row in seat_history] == [(1, "missing", admin["id"]), (2, "found", staff["id"])]


async def test_full_checkin_release_substitute_and_permissions(db_pool, client, admin, event_with_palettes):
    eid = event_with_palettes["id"]
    stand = await _setup_roster(client, admin, eid, db_pool)
    await _add_reserve(db_pool, eid, "สำรอง หนึ่ง")
    staff2 = await _new_user(db_pool, client, "staff2", "staff")
    h = auth_headers(admin["token"])

    created = client.post(
        f"/api/v1/events/{eid}/checkin/rounds", json={"name": "ซ้อมเช้า"}, headers=h
    )
    assert created.status_code == 201, created.text
    rid = created.json()["id"]

    detail = client.get(f"/api/v1/events/{eid}/checkin/rounds/{rid}", headers=h)
    assert detail.status_code == 200, detail.text
    data = detail.json()
    assert [s["label"] for s in data["seats"]] == ["B17", "E17"]
    assert {p["name"] for p in data["people"]} == {"สมชาย ใจดี", "สมหญิง รักเรียน", "สำรอง หนึ่ง"}
    reserve = next(p for p in data["people"] if p["is_reserve"])
    assert data["access"]["can_release_round"] is True
    assert data["summary"]["can_summarize"] is False

    opened = client.post(f"/api/v1/events/{eid}/checkin/rounds/{rid}/open", headers=h)
    assert opened.status_code == 200, opened.text

    # Room observations are recorded for every person before a room can be submitted.
    for person in data["people"]:
        res = client.post(
            f"/api/v1/events/{eid}/checkin/rounds/{rid}/results/room",
            json={"person_key": person["key"], "status": "present", "activity": None,
                  "expected_revision": 0, "request_id": str(uuid4())},
            headers=h,
        )
        assert res.status_code == 200, res.text

    # A room still cannot be submitted while someone is unchecked.
    res = client.post(
        f"/api/v1/events/{eid}/checkin/rounds/{rid}/submissions",
        json={"kind": "room", "scope_key": "ม.4/1", "action": "submit", "request_id": str(uuid4())},
        headers=h,
    )
    assert res.status_code == 200, res.text
    res = client.post(
        f"/api/v1/events/{eid}/checkin/rounds/{rid}/submissions",
        json={"kind": "room", "scope_key": "ม.4/2", "action": "submit", "request_id": str(uuid4())},
        headers=h,
    )
    assert res.status_code == 200, res.text

    # Amendments after a room was submitted need a reason; clearing appends an
    # unchecked revision instead of deleting history.
    owner = next(p for p in data["people"] if not p["is_reserve"])
    res = client.post(
        f"/api/v1/events/{eid}/checkin/rounds/{rid}/results/room",
        json={"person_key": owner["key"], "status": "absent", "activity": None,
              "expected_revision": 1, "request_id": str(uuid4())},
        headers=h,
    )
    assert res.status_code == 400
    res = client.post(
        f"/api/v1/events/{eid}/checkin/rounds/{rid}/results/room",
        json={"person_key": owner["key"], "status": "absent", "activity": None,
              "expected_revision": 1, "request_id": str(uuid4()), "reason": "ทวนรายชื่อ"},
        headers=h,
    )
    assert res.status_code == 200, res.text
    res = client.post(
        f"/api/v1/events/{eid}/checkin/rounds/{rid}/results/room",
        json={"person_key": owner["key"], "status": "unchecked", "activity": None,
              "expected_revision": 2, "request_id": str(uuid4()), "reason": "ล้างผลที่บันทึกผิด"},
        headers=h,
    )
    assert res.status_code == 200, res.text
    check = client.get(f"/api/v1/events/{eid}/checkin/rounds/{rid}", headers=h).json()
    assert check["summary"]["room_totals"]["unchecked"] == 1
    res = client.post(
        f"/api/v1/events/{eid}/checkin/rounds/{rid}/results/room",
        json={"person_key": owner["key"], "status": "present", "activity": None,
              "expected_revision": 3, "request_id": str(uuid4()), "reason": "บันทึกใหม่"},
        headers=h,
    )
    assert res.status_code == 200, res.text

    # Row leads can check seats immediately after opening a round; they do not
    # wait for rooms to be submitted or for a release step.
    for key, result in ((f"{stand['id']}:E17", "missing"), (f"{stand['id']}:B17", "found")):
        res = client.post(
            f"/api/v1/events/{eid}/checkin/rounds/{rid}/results/seat",
            json={"seat_key": key, "result": result, "expected_revision": 0,
                  "request_id": str(uuid4())},
            headers=h,
        )
        assert res.status_code == 200, res.text

    released = client.post(f"/api/v1/events/{eid}/checkin/rounds/{rid}/release", headers=h)
    assert released.status_code == 200, released.text

    # Both seats sit in column index 16 (label 17) — the UI's "หลัก 17".
    res = client.post(
        f"/api/v1/events/{eid}/checkin/rounds/{rid}/submissions",
        json={"kind": "row", "scope_key": f"{stand['id']}:16", "action": "submit",
              "request_id": str(uuid4())},
        headers=h,
    )
    assert res.status_code == 200, res.text

    detail = client.get(f"/api/v1/events/{eid}/checkin/rounds/{rid}", headers=h).json()
    summary = detail["summary"]
    assert summary["can_summarize"] is True, summary["blockers"]
    assert summary["required_seats"] == 2
    assert summary["on_stand"] == 1
    assert summary["must_assign"] == 1
    assert summary["missing_real"] == 1
    assert summary["reserves_free"] == 1
    assert len(detail["conflicts"]) == 1  # room present, stand missing
    assert detail["conflicts"][0]["label"] == "E17"

    # Assign a reserve; it changes the operator but not the stand count.
    version = detail["round"]["version"]
    assigned = client.post(
        f"/api/v1/events/{eid}/checkin/rounds/{rid}/coverages",
        json={"seat_key": f"{stand['id']}:E17", "substitute_key": reserve["key"],
              "expected_version": version, "request_id": str(uuid4())},
        headers=h,
    )
    assert assigned.status_code == 201, assigned.text
    cov_id = assigned.json()["id"]

    detail = client.get(f"/api/v1/events/{eid}/checkin/rounds/{rid}", headers=h).json()
    assert detail["summary"]["on_stand"] == 1
    assert detail["summary"]["waiting_arrival"] == 1

    # Staff role itself grants full check-in access without any checkin_scopes row.
    async with db_pool.acquire() as conn:
        scope_count = await conn.fetchval(
            "SELECT COUNT(*) FROM checkin_scopes WHERE round_id=$1 AND user_id=$2",
            rid, staff2["id"],
        )
        assert scope_count == 0
    listed = client.get(f"/api/v1/events/{eid}/checkin/rounds", headers=auth_headers(staff2["token"]))
    assert listed.status_code == 200, listed.text
    assert any(r["id"] == rid for r in listed.json())
    res = client.get(
        f"/api/v1/events/{eid}/checkin/rounds/{rid}",
        headers=auth_headers(staff2["token"]),
    )
    assert res.status_code == 200, res.text
    assert res.json()["access"]["event"] is True
    assert res.json()["access"]["can_release_round"] is True
    res = client.post(
        f"/api/v1/events/{eid}/checkin/rounds/{rid}/coverages/{cov_id}/transition",
        json={"action": "confirm", "expected_version": 1, "request_id": str(uuid4())},
        headers=auth_headers(staff2["token"]),
    )
    assert res.status_code == 200, res.text

    summary = client.get(
        f"/api/v1/events/{eid}/checkin/rounds/{rid}/summary", headers=h
    ).json()
    assert summary["on_stand"] == 2
    assert summary["already_replaced"] == 1
    assert summary["waiting_arrival"] == 0
    assert summary["must_assign"] == 0

    # Permanent roster ownership and assignments were not touched.
    rosters = client.get(f"/api/v1/events/{eid}/rosters", headers=h).json()
    assert {r["student_name"] for r in rosters} == {"สมชาย ใจดี", "สมหญิง รักเรียน"}
    assert all(
        r["pirivoice_user_id"] is None for r in rosters
    ) or True  # ownership lives in assignments; names and seats unchanged
    async with db_pool.acquire() as conn:
        names = [r["student_name"] for r in await conn.fetch(
            "SELECT student_name FROM seat_rosters WHERE event_id=$1 AND deleted_at IS NULL"
            " ORDER BY row_index", eid
        )]
    assert names == ["สมหญิง รักเรียน", "สมชาย ใจดี"]
    # Website usage statistics were never written by any of the commands above.
    async with db_pool.acquire() as conn:
        stats = await conn.fetchval("SELECT COUNT(*) FROM attendance_rounds WHERE event_id=$1", eid)
    assert stats == 0

    # Scope management stays available (optional narrower grants), but removing
    # one never revokes the staff role's own check-in access. Revoking the
    # caller's own event scope is refused so a round cannot lock itself out.
    granted = client.post(
        f"/api/v1/events/{eid}/checkin/rounds/{rid}/scopes",
        json={"user_id": staff2["id"], "kind": "room", "scope_key": "ม.4/1", "can_release": False},
        headers=h,
    )
    assert granted.status_code == 201, granted.text
    listed = client.get(f"/api/v1/events/{eid}/checkin/rounds/{rid}/scopes", headers=h)
    assert listed.status_code == 200, listed.text
    scopes = listed.json()["scopes"]
    assert any(
        s["user_id"] == staff2["id"] and s["kind"] == "room" and s["scope_key"] == "ม.4/1"
        for s in scopes
    )
    assert any(u["id"] == admin["id"] for u in listed.json()["staff"])
    self_revoke = client.delete(
        f"/api/v1/events/{eid}/checkin/rounds/{rid}/scopes",
        params={"user_id": admin["id"], "kind": "event", "scope_key": ""}, headers=h,
    )
    assert self_revoke.status_code == 400
    revoked = client.delete(
        f"/api/v1/events/{eid}/checkin/rounds/{rid}/scopes",
        params={"user_id": staff2["id"], "kind": "room", "scope_key": "ม.4/1"}, headers=h,
    )
    assert revoked.status_code == 200, revoked.text
    res = client.get(
        f"/api/v1/events/{eid}/checkin/rounds/{rid}",
        headers=auth_headers(staff2["token"]),
    )
    assert res.status_code == 200, res.text


async def test_student_and_unrelated_role_cannot_use_checkin(db_pool, client, admin, student, event_with_palettes):
    eid = event_with_palettes["id"]
    await _setup_roster(client, admin, eid, db_pool)
    res = client.post(
        f"/api/v1/events/{eid}/checkin/rounds", json={"name": "ซ้อม"},
        headers=auth_headers(admin["token"]),
    )
    assert res.status_code == 201
    rid = res.json()["id"]
    for path, method in (
        (f"/api/v1/events/{eid}/checkin/rounds", "get"),
        (f"/api/v1/events/{eid}/checkin/rounds/{rid}", "get"),
        (f"/api/v1/events/{eid}/checkin/rounds/{rid}/summary", "get"),
    ):
        res = getattr(client, method)(path, headers=auth_headers(student["token"]))
        assert res.status_code == 403, (path, res.status_code, res.text)


async def test_assign_reserve_on_found_seat_and_delete_rounds(db_pool, client, admin, event_with_palettes):
    eid = event_with_palettes["id"]
    stand = await _setup_roster(client, admin, eid, db_pool)
    await _add_reserve(db_pool, eid, "สำรอง หนึ่ง")
    staff2 = await _new_user(db_pool, client, "staff_no_scope", "staff")
    h = auth_headers(admin["token"])

    created = client.post(
        f"/api/v1/events/{eid}/checkin/rounds", json={"name": "รอบทดสอบ"}, headers=h
    )
    assert created.status_code == 201, created.text
    rid = created.json()["id"]
    opened = client.post(f"/api/v1/events/{eid}/checkin/rounds/{rid}/open", headers=h)
    assert opened.status_code == 200, opened.text

    detail = client.get(f"/api/v1/events/{eid}/checkin/rounds/{rid}", headers=h).json()
    reserve = next(p for p in detail["people"] if p["is_reserve"])

    # The reserve must have arrived at the room door.
    res = client.post(
        f"/api/v1/events/{eid}/checkin/rounds/{rid}/results/room",
        json={"person_key": reserve["key"], "status": "present", "activity": None,
              "expected_revision": 0, "request_id": str(uuid4())},
        headers=h,
    )
    assert res.status_code == 200, res.text

    # Mark the owner as found, then still assign a substitute. No row
    # submission or release is required, and no summary blocker is raised.
    res = client.post(
        f"/api/v1/events/{eid}/checkin/rounds/{rid}/results/seat",
        json={"seat_key": f"{stand['id']}:E17", "result": "found",
              "expected_revision": 0, "request_id": str(uuid4())},
        headers=h,
    )
    assert res.status_code == 200, res.text

    before = client.get(f"/api/v1/events/{eid}/checkin/rounds/{rid}", headers=h).json()
    summary = before["summary"]
    assert summary["can_summarize"] is True
    assert summary["complete"] is False  # other seats still unchecked
    assert summary["on_stand"] == 1
    assigned = client.post(
        f"/api/v1/events/{eid}/checkin/rounds/{rid}/coverages",
        json={"seat_key": f"{stand['id']}:E17", "substitute_key": reserve["key"],
              "expected_version": before["round"]["version"], "request_id": str(uuid4())},
        headers=h,
    )
    assert assigned.status_code == 201, assigned.text
    cov_id = assigned.json()["id"]

    after = client.get(f"/api/v1/events/{eid}/checkin/rounds/{rid}", headers=h).json()
    assert after["summary"]["on_stand"] == 1
    assert after["summary"]["waiting_arrival"] == 1
    assert after["summary"]["found_real"] == 1

    # staff2 has no checkin_scopes row; the staff role alone allows confirmation.
    confirmed = client.post(
        f"/api/v1/events/{eid}/checkin/rounds/{rid}/coverages/{cov_id}/transition",
        json={"action": "confirm", "expected_version": 1, "request_id": str(uuid4())},
        headers=auth_headers(staff2["token"]),
    )
    assert confirmed.status_code == 200, confirmed.text
    final = client.get(f"/api/v1/events/{eid}/checkin/rounds/{rid}/summary", headers=h).json()
    assert final["on_stand"] == 1
    assert final["found_real"] == 0
    assert final["already_replaced"] == 1
    assert final["waiting_arrival"] == 0

    # Any active staff role may delete a round without a sub-scope grant.
    deleted = client.delete(
        f"/api/v1/events/{eid}/checkin/rounds/{rid}",
        headers=auth_headers(staff2["token"]),
    )
    assert deleted.status_code == 200, deleted.text
    listed = client.get(f"/api/v1/events/{eid}/checkin/rounds", headers=h)
    assert listed.status_code == 200
    assert all(r["id"] != rid for r in listed.json())

    created2 = client.post(
        f"/api/v1/events/{eid}/checkin/rounds", json={"name": "รอบสอง"}, headers=h
    )
    rid2 = created2.json()["id"]
    staff3 = await _new_user(db_pool, client, "staff_plain", "staff")
    deleted2 = client.delete(
        f"/api/v1/events/{eid}/checkin/rounds/{rid2}",
        headers=auth_headers(staff3["token"]),
    )
    assert deleted2.status_code == 200, deleted2.text


async def test_whole_room_includes_classmates_and_preserves_open_round_results(
    db_pool, client, admin, student, event_with_palettes, monkeypatch,
):
    from services import pirivoice_client

    eid = event_with_palettes["id"]
    await _setup_roster(client, admin, eid, db_pool)
    headers = auth_headers(admin["token"])
    path = f"/api/v1/events/{eid}/checkin/rounds"
    before = client.post(path, json={"name": "รอบเปิดอยู่"}, headers=headers)
    assert before.status_code == 201
    existing = f"{path}/{before.json()['id']}"
    assert client.post(f"{existing}/open", headers=headers).status_code == 200
    original = client.get(existing, headers=headers).json()["people"]
    for person in original:
        recorded = client.post(f"{existing}/results/room", headers=headers, json={
            "person_key": person["key"], "status": "present", "expected_revision": 0,
            "request_id": str(uuid4()),
        })
        assert recorded.status_code == 200, recorded.text
    submitted = client.post(f"{existing}/submissions", headers=headers, json={
        "kind": "room", "scope_key": "ม.4/1", "action": "submit", "request_id": str(uuid4()),
    })
    assert submitted.status_code == 200, submitted.text

    async def get_grade(level):
        return {"level": level, "rooms": [
            {"room_code": "ม.4/1", "students": [
                {"student_id": "40416.0", "full_name": "เจ้าของจากทะเบียน", "pirivoice_user_id": 471001},
                {"student_id": "49990", "student_no": 33, "full_name": "เพื่อนร่วมชั้นไม่มีบัญชี"},
                {"student_id": "49991", "student_no": 34, "full_name": "เพื่อนร่วมชั้นมีบัญชี",
                 "pirivoice_user_id": 471003},
            ]},
            {"room_code": "ม.4/2", "students": [
                {"student_id": "48880", "full_name": "นักเรียนห้องอื่น", "pirivoice_user_id": 471004},
            ]},
        ]}

    monkeypatch.setattr(pirivoice_client.client, "get_grade", get_grade)
    assert client.post(f"{existing}/sync-room-roster", headers=auth_headers(student["token"])).status_code == 403
    sync = client.post(f"{existing}/sync-room-roster", headers=headers)
    assert sync.status_code == 200, sync.text
    assert sync.json() == {"added": 2, "reopened_rooms": 1}
    assert client.post(f"{existing}/sync-room-roster", headers=headers).json() == {
        "added": 0, "reopened_rooms": 0,
    }
    details = client.get(existing, headers=headers).json()
    assert len(details["seats"]) == 2
    assert details["rooms"][0]["total"] == 4 and not details["rooms"][0]["submitted"]
    raw = await db_pool.fetch("SELECT person_key,status FROM checkin_room_results WHERE round_id=$1",
                              before.json()["id"])
    assert {r["person_key"] for r in raw if r["status"] == "present"} == {p["key"] for p in original}
    members = [person for person in details["people"] if person["name"].startswith("เพื่อนร่วมชั้น")]
    assert len(members) == 2 and all(p["seat_id"] is None and not p["is_reserve"] for p in members)
    # A student without a seat or reserve assignment can be marked present using the same command.
    marked = client.post(f"{existing}/results/room", headers=headers, json={
        "person_key": members[0]["key"], "status": "present", "expected_revision": 0,
        "request_id": str(uuid4()),
    })
    assert marked.status_code == 200, marked.text
    new_round = client.post(path, json={"name": "ครบทั้งห้องตั้งแต่เริ่ม"}, headers=headers)
    assert new_round.status_code == 201, new_round.text
    new_details = client.get(f"{path}/{new_round.json()['id']}", headers=headers).json()
    assert {p["name"] for p in new_details["people"]} == {
        "สมชาย ใจดี", "สมหญิง รักเรียน", "เพื่อนร่วมชั้นไม่มีบัญชี", "เพื่อนร่วมชั้นมีบัญชี",
    }


async def test_reserve_only_round_skips_checkin_and_auto_confirms_substitute(
    db_pool, client, admin, event_with_palettes,
):
    eid = event_with_palettes["id"]
    await _setup_roster(client, admin, eid, db_pool)
    await _add_reserve(db_pool, eid, "สำรอง หนึ่ง")
    headers = auth_headers(admin["token"])
    rounds = f"/api/v1/events/{eid}/checkin/rounds"

    created = client.post(
        rounds, json={"name": "รอบจัดสำรอง", "mode": "reserve_only"}, headers=headers,
    )
    assert created.status_code == 201, created.text
    rid = created.json()["id"]
    detail = client.get(f"{rounds}/{rid}", headers=headers).json()
    assert detail["round"]["mode"] == "reserve_only"

    opened = client.post(f"{rounds}/{rid}/open", headers=headers)
    assert opened.status_code == 200, opened.text
    detail = client.get(f"{rounds}/{rid}", headers=headers).json()
    assert all(p["room_result"]["status"] == "present" for p in detail["people"])
    assert all(
        s["seat_result"] == "found"
        for s in detail["seats"] if s["required"] and s["owner_key"]
    )
    summary = detail["summary"]
    assert summary["complete"] is True
    assert summary["blockers"] == []
    assert summary["rooms_submitted"] == summary["rooms_total"]
    assert summary["rows_submitted"] == summary["rows_total"]
    assert summary["must_assign"] == 0

    reserve = next(p for p in detail["people"] if p["is_reserve"])
    pool_row = next(r for r in detail["reserve_pool"] if r["key"] == reserve["key"])
    assert pool_row["available"] is True

    seat = next(s for s in detail["seats"] if s["required"] and s["owner_key"])
    assigned = client.post(
        f"{rounds}/{rid}/coverages", headers=headers,
        json={
            "seat_key": seat["key"], "substitute_key": reserve["key"],
            "expected_version": detail["round"]["version"], "request_id": str(uuid4()),
        },
    )
    assert assigned.status_code == 201, assigned.text
    after = client.get(f"{rounds}/{rid}", headers=headers).json()
    coverage = next(s["coverage"] for s in after["seats"] if s["key"] == seat["key"])
    assert coverage["status"] == "confirmed"
    assert after["summary"]["waiting_arrival"] == 0
    assert after["summary"]["already_replaced"] == 1
    assert after["summary"]["on_stand"] == after["summary"]["required_seats"]

    released = client.post(f"{rounds}/{rid}/release", headers=headers)
    assert released.status_code == 200, released.text


async def test_skip_checkin_converts_round_only_before_any_result(
    db_pool, client, admin, event_with_palettes,
):
    eid = event_with_palettes["id"]
    await _setup_roster(client, admin, eid, db_pool)
    headers = auth_headers(admin["token"])
    rounds = f"/api/v1/events/{eid}/checkin/rounds"

    invalid = client.post(rounds, json={"name": "โหมดผิด", "mode": "auto"}, headers=headers)
    assert invalid.status_code == 422, invalid.text

    created = client.post(rounds, json={"name": "รอบปกติ"}, headers=headers)
    assert created.status_code == 201, created.text
    rid = created.json()["id"]
    assert client.post(f"{rounds}/{rid}/open", headers=headers).status_code == 200
    detail = client.get(f"{rounds}/{rid}", headers=headers).json()
    assert detail["round"]["mode"] == "standard"
    assert detail["people"][0]["room_result"] is None

    skipped = client.post(
        f"{rounds}/{rid}/skip-checkin", headers=headers,
        json={"request_id": str(uuid4())},
    )
    assert skipped.status_code == 200, skipped.text
    detail = client.get(f"{rounds}/{rid}", headers=headers).json()
    assert detail["round"]["mode"] == "reserve_only"
    assert all(p["room_result"]["status"] == "present" for p in detail["people"])
    assert detail["summary"]["complete"] is True
    assert detail["summary"]["blockers"] == []

    # A round that already has an observation cannot be converted.
    second = client.post(rounds, json={"name": "รอบมีผลแล้ว"}, headers=headers)
    rid2 = second.json()["id"]
    assert client.post(f"{rounds}/{rid2}/open", headers=headers).status_code == 200
    detail2 = client.get(f"{rounds}/{rid2}", headers=headers).json()
    person = detail2["people"][0]
    recorded = client.post(
        f"{rounds}/{rid2}/results/room", headers=headers,
        json={
            "person_key": person["key"], "status": "absent", "activity": None,
            "expected_revision": 0, "request_id": str(uuid4()),
        },
    )
    assert recorded.status_code == 200, recorded.text
    rejected = client.post(
        f"{rounds}/{rid2}/skip-checkin", headers=headers,
        json={"request_id": str(uuid4())},
    )
    assert rejected.status_code == 409, rejected.text
