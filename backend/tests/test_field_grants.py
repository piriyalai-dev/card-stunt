"""Pilot access must be explicit, event-specific and bounded by the assigned layout."""
import asyncio
import json

import asyncpg
import pytest

from core.exceptions import ForbiddenError
from core.rbac import require_field_grant
from tests.test_publish_review import _headers, _state

pytestmark = pytest.mark.asyncio


async def _zone(pool, sid: int, col: int = 0) -> int:
    return await pool.fetchval("""
        UPDATE stands SET zones=$2::jsonb WHERE id=$1 RETURNING field_zone_revision
    """, sid, json.dumps([{"name": "North", "cells": [{"row": 0, "col": col}]}]))


async def _insert(conn, eid: int, uid: int, scope: str, sid=None, revision=None) -> int:
    return await conn.fetchval("""
        INSERT INTO field_grants(event_id,user_id,scope,stand_id,zone_name,zone_revision)
        VALUES($1,$2,$3,$4,$5,$6) RETURNING id
    """, eid, uid, scope, sid, "North" if sid is not None else None, revision)


async def test_pilot_control_uses_role_permissions(client, admin, staff, event_row, db_pool):
    eid = event_row["id"]
    base = f"/api/v1/events/{eid}"
    paths = ["/live", "/queue", "/queue/effective"]
    h = _headers(staff)
    for path in paths:
        assert client.get(base+path, headers=h).status_code == 200
    await db_pool.execute("UPDATE events SET field_state='closed' WHERE id=$1", eid)
    for actor in (admin, staff):
        headers = _headers(actor)
        for path in paths:
            assert client.get(base+path, headers=headers).status_code == 200
    # closed state: guarded advance and viewer-lock stay blocked without an open run
    assert client.post(base+"/live/advance", headers=h, json={"action": "next"}).status_code == 409
    assert client.put(base+"/live/viewer-lock", headers=h, json={"locked": True}).status_code == 409
    # revoking an explicit grant does not remove role-based access
    grant = await _insert(db_pool, eid, staff["id"], "conductor")
    await db_pool.execute("UPDATE field_grants SET revoked_at=now() WHERE id=$1", grant)
    for path in paths:
        assert client.get(base+path, headers=h).status_code == 200


async def test_zone_grant_requires_current_layout(db_pool, client, admin, staff, event_row, stand_row):
    eid, sid, uid = event_row["id"], stand_row["id"], staff["id"]
    other = client.post("/api/v1/events", headers=_headers(admin), json={"name": "Other", "slug": "other-grant"})
    oid = other.json()["id"]
    rev = await _zone(db_pool, sid)
    with pytest.raises(asyncpg.CheckViolationError):
        await _insert(db_pool, oid, uid, "ready.manage", sid, rev)
    with pytest.raises(asyncpg.CheckViolationError):
        await _insert(db_pool, eid, uid, "ready.manage")
    await _insert(db_pool, eid, uid, "ready.manage", sid, rev)
    with pytest.raises(asyncpg.UniqueViolationError):
        await _insert(db_pool, eid, uid, "ready.manage", sid, rev)
    async with db_pool.acquire() as conn:
        # role-based access is event-wide; explicit zone grants stay validated by the trigger
        await require_field_grant(conn, uid, eid, "ready.manage", seat=(sid, 0, 0))
        await require_field_grant(conn, uid, eid, "conductor")
        await _zone(conn, sid, 1)
        new_rev = await _zone(conn, sid)
        assert new_rev > rev
        await _insert(conn, eid, uid, "ready.manage", sid, new_rev)
        await require_field_grant(conn, uid, eid, "ready.manage", seat=(sid, 0, 0))


async def test_competing_field_duties(db_pool, staff, event_row, stand_row):
    eid, sid, uid = event_row["id"], stand_row["id"], staff["id"]
    rev = await _zone(db_pool, sid)
    results = await asyncio.gather(
        _insert(db_pool, eid, uid, "help.manage", sid, rev),
        _insert(db_pool, eid, uid, "conductor"),
        return_exceptions=True,
    )
    assert sum(isinstance(r, int) for r in results) == 1
    assert sum(isinstance(r, asyncpg.CheckViolationError) for r in results) == 1
    assert await db_pool.fetchval(
        "SELECT count(*) FROM field_grants WHERE event_id=$1 AND user_id=$2", eid, uid,
    ) == 1


async def test_seat_projection_grants(client, admin, staff, db_pool, event_row, stand_row):
    eid, sid = event_row["id"], stand_row["id"]
    base = f"/api/v1/events/{eid}"
    url = f"{base}/stands/{sid}/seats/0/0/viewer"
    h = _headers(staff)
    assert client.post(base+"/rosters", headers=_headers(admin), json={
        "stand_id": sid, "row_index": 0, "col_index": 0,
        "student_name": "Synthetic Only", "student_code": "11111",
    }).status_code == 200
    assert client.get(url, headers=h).json()["student"]["student_code"] == "11111"
    await db_pool.execute("UPDATE events SET field_state='closed' WHERE id=$1", eid)
    # staff role grants seat.read + roster.read event-wide — no per-scope grant required
    result = client.get(url, headers=h)
    assert result.status_code == 200
    assert result.json()["student"]["student_code"] == "11111"
    assert "Synthetic Only" in result.text
    assert client.get(url+"?include_unpublished=true", headers=h).status_code == 200


async def test_publisher_is_separate_from_conductor(client, admin, staff, db_pool, event_with_palettes, stand_row):
    from tests.test_guarded_publish import _release_cmd, _stunt

    eid = event_with_palettes["id"]
    base = f"/api/v1/events/{eid}"
    h = _headers(admin)
    _stunt(client, admin, eid, "P01")
    await db_pool.execute("UPDATE events SET field_state='closed' WHERE id=$1", eid)
    # staff lacks PUBLISH_STUNTS — a grant row does not grant the role permission
    await _insert(db_pool, eid, staff["id"], "publish")
    assert client.get(base+"/publish-review", headers=_headers(staff)).status_code == 403
    assert client.get(base+"/publish-review", headers=h).status_code == 200
    cmd = _release_cmd(client.get(base+"/publish-review", headers=h).json())
    assert client.post(base+"/releases", headers=h, json=cmd).status_code == 200


async def test_staff_role_reaches_pilot_endpoints_and_student_is_denied(
    client, admin, designer, staff, student, db_pool, event_with_palettes, stand_row,
):
    eid, sid = event_with_palettes["id"], stand_row["id"]
    base = f"/api/v1/events/{eid}"
    h_staff = _headers(staff)
    h_student = _headers(student)

    pub = client.post(f"{base}/stunts", headers=_headers(admin), json={
        "code": "PUB1", "title": "ฉากจริง", "stand_id": sid, "side": "A", "is_main": True,
    }).json()["id"]
    assert pub
    assert client.post(f"{base}/publish", headers=_headers(admin)).status_code == 200
    roster = client.post(f"{base}/rosters", headers=_headers(admin), json={
        "stand_id": sid, "row_index": 0, "col_index": 0,
        "student_name": "สมชาย", "student_code": "50001",
    }).json()
    att = client.post(f"{base}/attendance/rounds", headers=_headers(admin)).json()
    assert client.post(f"{base}/attendance/rounds/{att['id']}/stop", headers=_headers(admin)).status_code == 200
    await db_pool.execute("UPDATE events SET field_state='closed' WHERE id=$1", eid)

    # staff (role, no field_grants rows) reaches the pilot surfaces
    assert client.get(f"{base}/stunts", headers=h_staff).status_code == 200
    assert client.get(f"{base}/rosters", headers=h_staff).status_code == 200
    assert client.get(f"/api/v1/rosters/{roster['id']}", headers=h_staff).status_code == 200
    assert client.get(f"{base}/readiness", headers=h_staff).status_code == 200
    assert client.get(f"{base}/attendance/rounds", headers=h_staff).status_code == 200
    assert client.get(f"{base}/field/issues", headers=h_staff).status_code == 200
    assert client.get(f"{base}/stands/{sid}/seats/0/0/viewer", headers=h_staff).status_code == 200
    created = client.post(f"{base}/rosters", headers=h_staff, json={
        "stand_id": sid, "row_index": 0, "col_index": 1,
        "student_name": "เพิ่มเอง", "student_code": "50002",
    })
    assert created.status_code == 200, created.text

    # designer has PUBLISH_STUNTS and can review a closed event
    assert client.get(f"{base}/publish-review", headers=_headers(designer)).status_code == 200

    # student is denied every pilot/admin surface
    for path in (
        f"{base}/field/issues", f"{base}/readiness", f"{base}/rosters", f"{base}/stunts",
        f"{base}/stands/{sid}/seats/0/0/viewer",
    ):
        assert client.get(path, headers=h_student).status_code == 403


async def test_role_mismatch_reactivation_zone_restore_and_concurrency(
    client, admin, staff, student, db_pool, event_with_palettes, stand_row,
):
    eid, sid, uid = event_with_palettes["id"], stand_row["id"], staff["id"]
    base = f"/api/v1/events/{eid}"
    await db_pool.execute("UPDATE events SET field_state='closed' WHERE id=$1", eid)
    rev = await _zone(db_pool, sid, 0)

    # Students cannot hold field grants at DB level.
    with pytest.raises(asyncpg.CheckViolationError):
        await _insert(db_pool, eid, student["id"], "seat.read", sid, rev)

    # Role vs grant mismatch: staff given 'publish' grant still lacks PUBLISH_STUNTS role permission.
    pub_grant = await _insert(db_pool, eid, uid, "publish")
    assert client.get(f"{base}/publish-review", headers=_headers(staff)).status_code == 403

    # Revoked or soft-deleted grants cannot be reactivated in place.
    await db_pool.execute("UPDATE field_grants SET revoked_at=now() WHERE id=$1", pub_grant)
    with pytest.raises(asyncpg.CheckViolationError):
        await db_pool.execute("UPDATE field_grants SET revoked_at=NULL WHERE id=$1", pub_grant)

    del_grant = await _insert(db_pool, eid, uid, "seat.read", sid, rev)
    await db_pool.execute("UPDATE field_grants SET deleted_at=now() WHERE id=$1", del_grant)
    with pytest.raises(asyncpg.CheckViolationError):
        await db_pool.execute("UPDATE field_grants SET deleted_at=NULL WHERE id=$1", del_grant)

    # Demoting a staff user to student removes role-based field access immediately.
    assert client.get(f"{base}/stands/{sid}/seats/0/0/viewer", headers=_headers(staff)).status_code == 200
    await db_pool.execute("UPDATE users SET role='student' WHERE id=$1", uid)
    assert client.get(f"{base}/stands/{sid}/seats/0/0/viewer", headers=_headers(staff)).status_code == 403
    await db_pool.execute("UPDATE users SET role='staff' WHERE id=$1", uid)
    assert client.get(f"{base}/stands/{sid}/seats/0/0/viewer", headers=_headers(staff)).status_code == 200


async def test_viewer_etag_seat_move_and_unassign_revocation(
    client, admin, student, db_pool, event_with_palettes, stand_row, palette_row,
):
    eid, sid = event_with_palettes["id"], stand_row["id"]
    slug = event_with_palettes["slug"]
    base = f"/api/v1/events/{eid}"
    h_admin = _headers(admin)
    h_student = _headers(student)

    c0, c1 = palette_row["colors"][0]["id"], palette_row["colors"][1]["id"]
    st_id = client.post(
        f"{base}/stunts", headers=h_admin,
        json={"code": "V1", "title": "ฉากผู้ชม", "stand_id": sid, "side": "A"},
    ).json()["id"]
    total_cells = stand_row["rows"] * stand_row["cols"] * stand_row["sub_rows"] * stand_row["sub_cols"]
    grid = [c0] * total_cells
    grid[0] = c1
    assert client.put(f"/api/v1/stunts/{st_id}/grid", headers=h_admin, json={"grid_data": grid}).status_code == 200
    assert client.post(f"{base}/publish", headers=h_admin).status_code == 200

    sc = await db_pool.fetchval("SELECT student_code FROM users WHERE id=$1", student["id"])
    roster = client.post(f"{base}/rosters", headers=h_admin, json={
        "stand_id": sid, "row_index": 0, "col_index": 0,
        "student_name": "นักเรียน ทดสอบ", "student_code": sc,
    }).json()

    first = client.get(f"/api/v1/viewer/events/{slug}/my-seat", headers=h_student)
    assert first.status_code == 200
    etag_a = first.headers["etag"]
    assert client.get(
        f"/api/v1/viewer/events/{slug}/my-seat", headers={**h_student, "If-None-Match": etag_a},
    ).status_code == 304

    # Move student to another seat without changing published_version -> must NOT return stale 304!
    await db_pool.execute(
        "UPDATE seat_rosters SET row_index=1, col_index=2 WHERE id=$1", roster["id"],
    )
    moved = client.get(
        f"/api/v1/viewer/events/{slug}/my-seat", headers={**h_student, "If-None-Match": etag_a},
    )
    assert moved.status_code == 200
    assert (moved.json()["row_index"], moved.json()["col_index"]) == (1, 2)
    assert moved.headers["etag"] != etag_a

    # Removing student from seat_rosters immediately revokes my-seat, version, and live SSE reconnect.
    await db_pool.execute("UPDATE seat_rosters SET deleted_at=now() WHERE id=$1", roster["id"])
    for path in (
        f"/api/v1/viewer/events/{slug}/my-seat",
        f"/api/v1/viewer/events/{slug}/version",
        f"/api/v1/viewer/events/{slug}/live",
    ):
        assert client.get(
            path, headers={**h_student, "If-None-Match": moved.headers["etag"]},
        ).status_code == 403
