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


async def test_ops_projection_reads_committed_results_and_rechecks_pixel_scope(
    db_pool, client, admin, staff, event_with_palettes, monkeypatch,
):
    from datetime import datetime, timedelta, timezone

    from jose import jwt

    from core.config import settings

    settings_key = "synthetic-ops-token-for-tests"
    monkeypatch.setattr(settings, "OPS_LOGS_DELEGATION_SECRET", settings_key)
    monkeypatch.setattr(settings, "OPS_LOGS_ENVIRONMENT", "development")
    principal = await db_pool.fetchval("SELECT pirivoice_user_id FROM users WHERE id=$1", admin["id"])
    staff_principal = await db_pool.fetchval("SELECT pirivoice_user_id FROM users WHERE id=$1", staff["id"])
    monkeypatch.setattr(settings, "OPS_LOGS_PIRIVOICE_VIEWERS", {principal, staff_principal})
    eid = event_with_palettes["id"]
    rid = await _round(db_pool, admin, eid)
    now = datetime.now(timezone.utc)
    async with db_pool.acquire() as conn, conn.transaction():
        await service.open_round(conn, admin["id"], eid, rid)
    request_id = uuid4()
    async with db_pool.acquire() as conn, conn.transaction():
        for _ in range(2):
            revision = await service.record_room_result(
                conn, admin["id"], eid, rid, "o1", "present", None, 0, request_id
            )
            assert revision == 1
    assert await db_pool.fetchval(
        "SELECT count(*) FROM checkin_events WHERE request_id=$1", request_id
    ) == 1

    def projected(subject, environment="development"):
        claims = {"iss": "pirivoice:ops-logs", "aud": "pixelstand:ops-logs", "sub": str(subject),
                  "exp": now + timedelta(minutes=1), "environment": environment}
        token = jwt.encode(claims, settings_key, algorithm="HS256")
        return client.get("/api/v1/internal/ops/logs", params={"after": (now - timedelta(minutes=1)).isoformat()},
                          headers={"Authorization": f"Bearer {token}"})

    assert projected(staff_principal).status_code == 403
    assert projected(principal + 200000, "development").status_code == 403
    assert projected(principal, "production").status_code == 403
    result = projected(principal)
    assert result.status_code == 200, result.text
    assert result.headers["cache-control"] == "private, no-store"
    assert "เจ้าของหนึ่ง" not in result.text and "o1" not in result.text
    assert any(item["request_id"] == str(request_id) and item["code"] == "pixel.attendance.saved"
               for item in result.json()["items"])
    await db_pool.execute("UPDATE users SET role='staff' WHERE id=$1", admin["id"])
    assert projected(principal).status_code == 403
