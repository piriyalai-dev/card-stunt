from uuid import uuid4

import pytest

from core.exceptions import ConflictError
from services.checkin import service

pytestmark = pytest.mark.asyncio


async def _round(pool, admin, event_id):
    seats = [
        {"seat_key": "E17", "stand_id": 1, "row_index": 4, "col_index": 16,
         "label": "E17", "zone": "A", "owner_key": "o1"},
        {"seat_key": "B17", "stand_id": 1, "row_index": 1, "col_index": 16,
         "label": "B17", "zone": "A", "owner_key": "o2"},
    ]
    people = [
        {"person_key": "o1", "display_name": "เจ้าของหนึ่ง", "room": "ม.4/1", "seat_key": "E17"},
        {"person_key": "o2", "display_name": "เจ้าของสอง", "room": "ม.4/1", "seat_key": "B17"},
        {"person_key": "r1", "display_name": "สำรองหนึ่ง", "room": "ม.4/2",
         "is_reserve": True, "reserve_zone": "A"},
        {"person_key": "r2", "display_name": "สำรองสอง", "room": "ม.4/2",
         "is_reserve": True, "reserve_zone": "A"},
    ]
    async with pool.acquire() as conn, conn.transaction():
        return await service.create_round(
            conn, admin["id"], event_id, "ซ้อมเช้า", f"run-{uuid4()}", seats, people
        )


async def _room_result(pool, actor, event_id, rid, person, status="present", revision=0):
    async with pool.acquire() as conn, conn.transaction():
        return await service.record_room_result(
            conn, actor["id"], event_id, rid, person, status, None, revision, uuid4()
        )


async def _submit(pool, actor, event_id, rid, kind, key, action="submit"):
    async with pool.acquire() as conn, conn.transaction():
        return await service.submit_scope(
            conn, actor["id"], event_id, rid, kind, key, action, uuid4()
        )


async def _seat(pool, actor, event_id, rid, key, result, revision=0):
    async with pool.acquire() as conn, conn.transaction():
        return await service.record_seat_result(
            conn, actor["id"], event_id, rid, key, result, revision, uuid4()
        )


async def _prepare_released(pool, admin, event_id, rid):
    async with pool.acquire() as conn, conn.transaction():
        await service.open_round(conn, admin["id"], event_id, rid)
    for person in ("o1", "o2", "r1", "r2"):
        await _room_result(pool, admin, event_id, rid, person)
    for room in ("ม.4/1", "ม.4/2"):
        await _submit(pool, admin, event_id, rid, "room", room)
    async with pool.acquire() as conn, conn.transaction():
        await service.release_round(conn, admin["id"], event_id, rid)


async def _submit_rows(pool, admin, event_id, rid):
    # Both test seats share column 16 (label 17); the UI calls this axis "หลัก".
    await _submit(pool, admin, event_id, rid, "row", "1:16")


async def test_assignment_waits_for_physical_confirmation(db_pool, admin, staff, event_with_palettes):
    eid = event_with_palettes["id"]
    rid = await _round(db_pool, admin, eid)
    await _prepare_released(db_pool, admin, eid, rid)
    await _seat(db_pool, admin, eid, rid, "E17", "missing")
    await _seat(db_pool, admin, eid, rid, "B17", "found")
    await _submit_rows(db_pool, admin, eid, rid)

    async with db_pool.acquire() as conn:
        version = await conn.fetchval("SELECT version FROM checkin_rounds WHERE id=$1", rid)
        cov_existing = await conn.fetchval("SELECT id FROM seat_coverages WHERE round_id=$1", rid)
    assert cov_existing is None
    async with db_pool.acquire() as conn, conn.transaction():
        cov = await service.assign_coverage(
            conn, admin["id"], eid, rid, "E17", "r1", version, uuid4()
        )
    async with db_pool.acquire() as conn:
        result = await service.get_summary(conn, admin["id"], eid, rid)
    assert result["on_stand"] == 1
    assert result["waiting_arrival"] == 1
    assert result["must_assign"] == 0

    # Staff role itself grants check-in access — no checkin_scopes grant needed.
    async with db_pool.acquire() as conn:
        scope_count = await conn.fetchval(
            "SELECT COUNT(*) FROM checkin_scopes WHERE round_id=$1 AND user_id=$2",
            rid, staff["id"],
        )
        assert scope_count == 0
        staff_summary = await service.get_summary(conn, staff["id"], eid, rid)
    assert staff_summary["waiting_arrival"] == 1
    async with db_pool.acquire() as conn, conn.transaction():
        await service.transition_coverage(
            conn, staff["id"], eid, rid, cov, "confirm", 1, uuid4()
        )
    async with db_pool.acquire() as conn:
        result = await service.get_summary(conn, admin["id"], eid, rid)
    assert result["on_stand"] == 2
    assert result["already_replaced"] == 1
    assert result["waiting_arrival"] == 0

    # The permanent owner snapshot was never changed.
    owner = await db_pool.fetchval(
        "SELECT owner_key FROM checkin_seats WHERE round_id=$1 AND seat_key='E17'", rid
    )
    assert owner == "o1"


async def test_same_reserve_cannot_hold_two_seats_in_one_period(db_pool, admin, event_with_palettes):
    eid = event_with_palettes["id"]
    seats = [
        {"seat_key": key, "stand_id": 1, "row_index": 4, "col_index": i,
         "label": key, "zone": "A", "owner_key": f"o{i}"}
        for i, key in enumerate(("E17", "E18"), start=16)
    ]
    people = [
        {"person_key": "o16", "display_name": "หนึ่ง", "room": "ม.4/1", "seat_key": "E17"},
        {"person_key": "o17", "display_name": "สอง", "room": "ม.4/1", "seat_key": "E18"},
        {"person_key": "r1", "display_name": "สำรอง", "room": "ม.4/2",
         "is_reserve": True, "reserve_zone": "A"},
    ]
    async with db_pool.acquire() as conn, conn.transaction():
        rid = await service.create_round(conn, admin["id"], eid, "เย็น", f"run-{uuid4()}", seats, people)
        await service.open_round(conn, admin["id"], eid, rid)
    for person in ("o16", "o17", "r1"):
        await _room_result(db_pool, admin, eid, rid, person)
    for room in ("ม.4/1", "ม.4/2"):
        await _submit(db_pool, admin, eid, rid, "room", room)
    async with db_pool.acquire() as conn, conn.transaction():
        await service.release_round(conn, admin["id"], eid, rid)
    for key in ("E17", "E18"):
        await _seat(db_pool, admin, eid, rid, key, "missing")
    for col in ("1:16", "1:17"):
        await _submit(db_pool, admin, eid, rid, "row", col)
    async with db_pool.acquire() as conn:
        version = await conn.fetchval("SELECT version FROM checkin_rounds WHERE id=$1", rid)
    async with db_pool.acquire() as conn, conn.transaction():
        await service.assign_coverage(conn, admin["id"], eid, rid, "E17", "r1", version, uuid4())
    async with db_pool.acquire() as conn:
        async with conn.transaction():
            with pytest.raises(ConflictError):
                await service.assign_coverage(conn, admin["id"], eid, rid, "E18", "r1", version, uuid4())


async def test_return_owner_records_found_and_releases_coverage(db_pool, admin, staff, event_with_palettes):
    eid = event_with_palettes["id"]
    rid = await _round(db_pool, admin, eid)
    await _prepare_released(db_pool, admin, eid, rid)
    await _seat(db_pool, admin, eid, rid, "E17", "missing")
    await _seat(db_pool, admin, eid, rid, "B17", "found")
    await _submit_rows(db_pool, admin, eid, rid)
    async with db_pool.acquire() as conn:
        await conn.execute(
            "INSERT INTO checkin_scopes(round_id,user_id,kind,scope_key,can_release,granted_by) "
            "VALUES($1,$2,'event','',TRUE,$2)", rid, staff["id"]
        )
        version = await conn.fetchval("SELECT version FROM checkin_rounds WHERE id=$1", rid)
    async with db_pool.acquire() as conn, conn.transaction():
        cov = await service.assign_coverage(
            conn, admin["id"], eid, rid, "E17", "r1", version, uuid4()
        )
    async with db_pool.acquire() as conn:
        version = await conn.fetchval("SELECT version FROM checkin_rounds WHERE id=$1", rid)
    async with db_pool.acquire() as conn, conn.transaction():
        revision = await service.return_owner(
            conn, staff["id"], eid, rid, "E17", 1, version, uuid4(), "ตัวจริงกลับมา"
        )
    assert revision == 2
    async with db_pool.acquire() as conn:
        status = await conn.fetchval("SELECT status FROM seat_coverages WHERE id=$1", cov)
        result = await service.get_summary(conn, admin["id"], eid, rid)
    assert status == "released"
    assert result["on_stand"] == 2
    assert result["missing_real"] == 0
    # history stayed: room observations unchanged
    count = await db_pool.fetchval(
        "SELECT COUNT(*) FROM checkin_room_results WHERE round_id=$1", rid
    )
    assert count == 4


async def test_assigner_can_confirm_own_assignment(db_pool, admin, event_with_palettes):
    eid = event_with_palettes["id"]
    rid = await _round(db_pool, admin, eid)
    await _prepare_released(db_pool, admin, eid, rid)
    await _seat(db_pool, admin, eid, rid, "E17", "missing")
    await _seat(db_pool, admin, eid, rid, "B17", "found")
    await _submit_rows(db_pool, admin, eid, rid)

    async with db_pool.acquire() as conn:
        version = await conn.fetchval("SELECT version FROM checkin_rounds WHERE id=$1", rid)
    async with db_pool.acquire() as conn, conn.transaction():
        cov = await service.assign_coverage(
            conn, admin["id"], eid, rid, "E17", "r1", version, uuid4()
        )
    async with db_pool.acquire() as conn, conn.transaction():
        await service.transition_coverage(
            conn, admin["id"], eid, rid, cov, "confirm", 1, uuid4()
        )
    async with db_pool.acquire() as conn:
        row = await conn.fetchrow(
            "SELECT status, assigned_by, confirmed_by FROM seat_coverages WHERE id=$1", cov
        )
        result = await service.get_summary(conn, admin["id"], eid, rid)
    assert row["status"] == "confirmed"
    assert row["assigned_by"] == admin["id"]
    assert row["confirmed_by"] == admin["id"]
    assert result["on_stand"] == 2
    assert result["already_replaced"] == 1
    assert result["waiting_arrival"] == 0
