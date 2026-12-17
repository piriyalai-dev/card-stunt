"""Positions (ตำแหน่ง/ฝ่าย) — CRUD, members, bulk set, swap reserve↔seated"""
import pytest

from services import pirivoice_client


def _auth(user: dict) -> dict:
    return {"Authorization": f"Bearer {user['token']}"}


def _identity(uid: int, name: str, *, code: str | None = None, classroom: str = "ม.4/1") -> dict:
    return {
        "pirivoice_user_id": uid,
        "username": f"u{uid}",
        "student_id": code or str(uid),
        "full_name": name,
        "nickname": name[:2],
        "classroom": classroom,
        "account_type": "student",
    }


def _patch_identities(monkeypatch, identities: dict[int, dict]) -> None:
    async def fake_get_user_strict(uid: int):
        return identities.get(int(uid))

    async def fake_get_user(uid: int):
        return identities.get(int(uid))

    monkeypatch.setattr(pirivoice_client.client, "get_user_strict", fake_get_user_strict)
    # assign_seat (ระบบที่นั่งเดิม) ใช้ get_user — patch ให้เทสต์ seat→reserve cleanup ได้
    monkeypatch.setattr(pirivoice_client.client, "get_user", fake_get_user)


def _positions(client, headers, event_id: int | None = None) -> dict:
    url = "/api/v1/positions" if event_id is None else f"/api/v1/events/{event_id}/positions"
    res = client.get(url, headers=headers)
    assert res.status_code == 200, res.text
    return {(p["system_key"] or p["name"]): p for p in res.json()}


async def _seat(db_pool, *, event_id, stand_id, uid, code, name, seat="A1", row=0, col=0):
    async with db_pool.acquire() as conn:
        await conn.execute(
            "INSERT INTO seat_rosters (event_id, stand_id, row_index, col_index, row_label,"
            " seat_label, student_code, student_name, pirivoice_user_id, classroom)"
            " VALUES ($1,$2,$3,$4,'A',$5,$6,$7,$8,'ม.4/1')",
            event_id, stand_id, row, col, seat, code, name, uid,
        )


@pytest.mark.asyncio
async def test_seed_system_positions_and_crud(admin, client):
    headers = _auth(admin)
    by_key = _positions(client, headers)
    assert by_key["seated"]["name"] == "ขึ้นนั่ง"
    assert by_key["seated"]["is_system"] is True
    assert by_key["reserve"]["name"] == "สำรอง"
    assert by_key["reserve"]["is_system"] is True
    seated_id = by_key["seated"]["id"]
    reserve_id = by_key["reserve"]["id"]

    res = client.post("/api/v1/positions", json={"name": "ฝ่ายดนตรี"}, headers=headers)
    assert res.status_code == 201, res.text
    pid = res.json()["id"]

    # ชื่อซ้ำ → 409
    res = client.post("/api/v1/positions", json={"name": "ฝ่ายดนตรี"}, headers=headers)
    assert res.status_code == 409

    res = client.patch(f"/api/v1/positions/{pid}", json={"name": "ฝ่ายดนตรีและสี"}, headers=headers)
    assert res.status_code == 200 and res.json()["name"] == "ฝ่ายดนตรีและสี"

    # system แก้/ลบไม่ได้
    assert client.patch(f"/api/v1/positions/{seated_id}", json={"name": "X"}, headers=headers).status_code == 400
    assert client.delete(f"/api/v1/positions/{reserve_id}", headers=headers).status_code == 400

    assert client.delete(f"/api/v1/positions/{pid}", headers=headers).status_code == 200
    assert "ฝ่ายดนตรีและสี" not in _positions(client, headers)


@pytest.mark.asyncio
async def test_members_and_bulk_set(admin, client, event_row, monkeypatch):
    headers = _auth(admin)
    event_id = event_row["id"]
    ids = _positions(client, headers, event_id)
    reserve_id = ids["reserve"]["id"]
    seated_id = ids["seated"]["id"]

    res = client.post("/api/v1/positions", json={"name": "ฝ่ายพยาบาล"}, headers=headers)
    pid = res.json()["id"]
    _patch_identities(monkeypatch, {
        1001: _identity(1001, "สมชาย ใจดี", code="1001"),
        1002: _identity(1002, "สมหญิง รักเรียน", code="1002"),
    })

    # add / list / remove
    res = client.post(
        f"/api/v1/events/{event_id}/positions/{pid}/members",
        json={"pirivoice_user_id": 1001}, headers=headers,
    )
    assert res.status_code == 201, res.text
    members = client.get(
        f"/api/v1/events/{event_id}/positions/{pid}/members", headers=headers,
    ).json()
    assert [m["pirivoice_user_id"] for m in members] == [1001]
    assert members[0]["student_name"] == "สมชาย ใจดี"

    res = client.delete(
        f"/api/v1/events/{event_id}/positions/{pid}/members/1001", headers=headers,
    )
    assert res.status_code == 200
    assert client.get(
        f"/api/v1/events/{event_id}/positions/{pid}/members", headers=headers,
    ).json() == []

    # bulk set: หลายตำแหน่งต่อคน
    res = client.put(
        f"/api/v1/events/{event_id}/students/1001/positions",
        json={"position_ids": [pid, reserve_id]}, headers=headers,
    )
    assert res.status_code == 200, res.text
    assert set(res.json()["position_ids"]) == {pid, reserve_id}

    state = client.get(f"/api/v1/events/{event_id}/positions/state", headers=headers).json()
    got = {(a["pirivoice_user_id"], a["position_id"]) for a in state["assignments"]}
    assert (1001, pid) in got and (1001, reserve_id) in got

    # seated ใส่ผ่าน bulk set ไม่ได้
    res = client.put(
        f"/api/v1/events/{event_id}/students/1001/positions",
        json={"position_ids": [seated_id]}, headers=headers,
    )
    assert res.status_code == 400

    # list ว่าง = ล้างทั้งหมด
    res = client.put(
        f"/api/v1/events/{event_id}/students/1001/positions",
        json={"position_ids": []}, headers=headers,
    )
    assert res.status_code == 200 and res.json()["position_ids"] == []
    state = client.get(f"/api/v1/events/{event_id}/positions/state", headers=headers).json()
    assert state["assignments"] == []


@pytest.mark.asyncio
async def test_swap_reserve_seated(admin, client, db_pool, event_row, stand_row, monkeypatch):
    headers = _auth(admin)
    event_id = event_row["id"]
    ids = _positions(client, headers, event_id)
    reserve_id = ids["reserve"]["id"]
    seated_id = ids["seated"]["id"]

    res = client.post("/api/v1/positions", json={"name": "ฝ่ายดนตรี"}, headers=headers)
    music_id = res.json()["id"]

    _patch_identities(monkeypatch, {
        1001: _identity(1001, "คนขึ้นนั่ง", code="1001"),
        1002: _identity(1002, "คนสำรอง", code="1002"),
    })

    await _seat(db_pool, event_id=event_id, stand_id=stand_row["id"],
                uid=1001, code="1001", name="คนขึ้นนั่ง", seat="A1")

    # 1002 อยู่สำรอง
    res = client.post(
        f"/api/v1/events/{event_id}/positions/{reserve_id}/members",
        json={"pirivoice_user_id": 1002}, headers=headers,
    )
    assert res.status_code == 201, res.text

    # notes: ของคนขึ้นนั่ง ↔ ของคนสำรอง ต้องย้ายตามคน (ไม่หาย)
    async with db_pool.acquire() as conn:
        await conn.execute(
            "UPDATE seat_rosters SET note = 'ลาป่วย'"
            " WHERE event_id = $1 AND pirivoice_user_id = 1001 AND deleted_at IS NULL",
            event_id,
        )
        await conn.execute(
            "UPDATE position_assignments SET note = 'พร้อมสำรอง'"
            " WHERE event_id = $1 AND position_id = $2 AND pirivoice_user_id = 1002"
            " AND deleted_at IS NULL",
            event_id, reserve_id,
        )

    # 1001 มีฝ่ายดนตรีด้วย (ต้องคงอยู่หลัง swap)
    res = client.put(
        f"/api/v1/events/{event_id}/students/1001/positions",
        json={"position_ids": [music_id]}, headers=headers,
    )
    assert res.status_code == 200, res.text

    old_version = await db_pool.fetchval("SELECT version FROM events WHERE id=$1", event_id)
    row_id = await db_pool.fetchval(
        "SELECT id FROM seat_rosters WHERE event_id=$1 AND pirivoice_user_id=1001 AND deleted_at IS NULL", event_id,
    )
    res = client.post(
        f"/api/v1/events/{event_id}/positions/swap",
        json={"seated_user_id": 1001, "reserve_user_id": 1002}, headers=headers,
    )
    assert res.status_code == 200, res.text

    for params in ({}, {"expected_version": old_version}):
        assert client.delete(f"/api/v1/rosters/{row_id}", headers=headers, params=params).status_code == 409

    async with db_pool.acquire() as conn:
        seat = await conn.fetchrow(
            "SELECT pirivoice_user_id, student_code, student_name, seat_label, note"
            " FROM seat_rosters WHERE event_id = $1 AND deleted_at IS NULL",
            event_id,
        )
        assert seat["pirivoice_user_id"] == 1002
        assert seat["student_code"] == "1002"
        assert seat["student_name"] == "คนสำรอง"
        assert seat["seat_label"] == "A1"
        assert seat["note"] == "พร้อมสำรอง"  # note ของคนสำรองย้ายไปที่นั่ง

        reserve_rows = await conn.fetch(
            "SELECT pirivoice_user_id, note FROM position_assignments"
            " WHERE event_id = $1 AND position_id = $2 AND deleted_at IS NULL",
            event_id, reserve_id,
        )
        assert {r["pirivoice_user_id"] for r in reserve_rows} == {1001}
        assert {r["note"] for r in reserve_rows} == {"ลาป่วย"}  # note ของคนขึ้นนั่งย้ายไปสำรอง

        music_rows = await conn.fetch(
            "SELECT pirivoice_user_id FROM position_assignments"
            " WHERE event_id = $1 AND position_id = $2 AND deleted_at IS NULL",
            event_id, music_id,
        )
        assert {r["pirivoice_user_id"] for r in music_rows} == {1001}

        # 1002 มี seat row เดียว (ที่นั่งเดิมของ 1001)
        count = await conn.fetchval(
            "SELECT COUNT(*) FROM seat_rosters"
            " WHERE event_id = $1 AND pirivoice_user_id = 1002 AND deleted_at IS NULL",
            event_id,
        )
        assert count == 1

    counts = {p["system_key"]: p["member_count"] for p in _positions(client, headers, event_id).values()}
    assert counts["seated"] == 1
    assert counts["reserve"] == 1

    # คนที่ขึ้นนั่งแล้ว เพิ่มเข้าสำรองไม่ได้ (ต้องใช้ปุ่มสลับ)
    res = client.post(
        f"/api/v1/events/{event_id}/positions/{reserve_id}/members",
        json={"pirivoice_user_id": 1002}, headers=headers,
    )
    assert res.status_code == 400

    # สลับกลับได้ (ตอนนี้ 1002 ขึ้นนั่ง, 1001 สำรอง)
    res = client.post(
        f"/api/v1/events/{event_id}/positions/swap",
        json={"seated_user_id": 1002, "reserve_user_id": 1001}, headers=headers,
    )
    assert res.status_code == 200, res.text

    # ขึ้นนั่งผ่านระบบที่นั่ง → ต้องหลุดจากสำรองอัตโนมัติ (ตอนนี้ 1002 เป็นสำรอง)
    res = client.put(
        f"/api/v1/events/{event_id}/stands/{stand_row['id']}/seats/0/1",
        json={"pirivoice_user_id": 1002}, headers=headers,
    )
    assert res.status_code == 200, res.text
    async with db_pool.acquire() as conn:
        left = await conn.fetchval(
            "SELECT COUNT(*) FROM position_assignments"
            " WHERE event_id = $1 AND position_id = $2 AND pirivoice_user_id = 1002"
            " AND deleted_at IS NULL",
            event_id, reserve_id,
        )
        assert left == 0


@pytest.mark.asyncio
async def test_swap_rejects_code_only_seated_reserve(
    admin, client, db_pool, event_row, stand_row, monkeypatch,
):
    """seat_rosters จาก import (pirivoice_user_id NULL, มี student_code) ต้องไม่ทำให้ swap 500"""
    headers = _auth(admin)
    event_id = event_row["id"]
    reserve_id = _positions(client, headers, event_id)["reserve"]["id"]
    _patch_identities(monkeypatch, {
        1001: _identity(1001, "คนขึ้นนั่ง", code="1001"),
        1002: _identity(1002, "คนสำรอง", code="1002"),
    })

    await _seat(db_pool, event_id=event_id, stand_id=stand_row["id"],
                uid=1001, code="1001", name="คนขึ้นนั่ง", seat="A1")
    # 1002 มีที่นั่งแบบ import (ไม่มี user id)
    await _seat(db_pool, event_id=event_id, stand_id=stand_row["id"],
                uid=None, code="1002", name="คนสำรอง", seat="A2", row=0, col=1)
    # จำลอง assignment สำรองที่มีอยู่ก่อน (insert ตรง — API guard จะปฏิเสธเพราะขึ้นนั่งแล้ว)
    async with db_pool.acquire() as conn:
        await conn.execute(
            "INSERT INTO position_assignments (event_id, position_id, pirivoice_user_id,"
            " student_code, student_name, classroom) VALUES ($1,$2,$3,$4,$5,$6)",
            event_id, reserve_id, 1002, "1002", "คนสำรอง", "ม.4/1",
        )

    res = client.post(
        f"/api/v1/events/{event_id}/positions/swap",
        json={"seated_user_id": 1001, "reserve_user_id": 1002}, headers=headers,
    )
    assert res.status_code == 400, res.text
    assert "ขึ้นนั่งอยู่แล้ว" in res.text


@pytest.mark.asyncio
async def test_duplicate_event_copies_position_assignments(admin, client, event_row, monkeypatch):
    headers = _auth(admin)
    event_id = event_row["id"]
    pid = client.post(
        "/api/v1/positions", json={"name": "ฝ่ายกีฬา"}, headers=headers,
    ).json()["id"]
    _patch_identities(monkeypatch, {1001: _identity(1001, "สมชาย ใจดี", code="1001")})
    res = client.put(
        f"/api/v1/events/{event_id}/students/1001/positions",
        json={"position_ids": [pid]}, headers=headers,
    )
    assert res.status_code == 200, res.text

    res = client.post(
        f"/api/v1/events/{event_id}/duplicate",
        json={"name": "กีฬาสี 70", "slug": "sport70"}, headers=headers,
    )
    assert res.status_code == 200, res.text
    new_id = res.json()["id"]
    state = client.get(f"/api/v1/events/{new_id}/positions/state", headers=headers).json()
    assert {"pirivoice_user_id": 1001, "position_id": pid} in state["assignments"]


@pytest.mark.asyncio
async def test_position_name_validation(admin, client):
    headers = _auth(admin)
    assert client.post("/api/v1/positions", json={"name": "   "}, headers=headers).status_code == 400

    pid = client.post(
        "/api/v1/positions", json={"name": "ฝ่ายทดสอบ"}, headers=headers,
    ).json()["id"]
    assert client.patch(
        f"/api/v1/positions/{pid}", json={"name": None}, headers=headers,
    ).status_code == 400
    assert client.patch(
        f"/api/v1/positions/{pid}", json={"sort_order": None}, headers=headers,
    ).status_code == 400
    assert client.patch(
        f"/api/v1/positions/{pid}", json={"name": "   "}, headers=headers,
    ).status_code == 400


@pytest.mark.asyncio
async def test_positions_permissions(admin, student, staff, client, event_row, monkeypatch):
    assert client.get("/api/v1/positions", headers=_auth(student)).status_code == 403

    res = client.post("/api/v1/positions", json={"name": "ฝ่ายสวัสดิการ"}, headers=_auth(staff))
    assert res.status_code == 201, res.text

    headers_admin = _auth(admin)
    event_id = event_row["id"]
    reserve_id = _positions(client, headers_admin, event_id)["reserve"]["id"]

    # student: mutation ทุกตัวต้อง 403 และ **ห้าม** ไปเรียก PIRIvoice ก่อนเช็คสิทธิ์
    async def boom(uid: int):
        raise AssertionError("PIRIvoice must not be called before permission check")

    monkeypatch.setattr(pirivoice_client.client, "get_user_strict", boom)
    headers_student = _auth(student)

    assert client.post(
        f"/api/v1/events/{event_id}/positions/{reserve_id}/members",
        json={"pirivoice_user_id": 1001}, headers=headers_student,
    ).status_code == 403
    assert client.put(
        f"/api/v1/events/{event_id}/students/1001/positions",
        json={"position_ids": []}, headers=headers_student,
    ).status_code == 403
    assert client.post(
        f"/api/v1/events/{event_id}/positions/swap",
        json={"seated_user_id": 1001, "reserve_user_id": 1002}, headers=headers_student,
    ).status_code == 403
    assert client.post(
        f"/api/v1/events/{event_id}/positions/export",
        json={"level": "ม.4", "fields": ["full_name"]}, headers=headers_student,
    ).status_code == 403
