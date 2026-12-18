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


async def test_pilot_control_requires_grant(client, admin, staff, event_row, db_pool):
    eid = event_row["id"]
    base = f"/api/v1/events/{eid}"
    paths = ["/live", "/queue", "/queue/effective"]
    h = _headers(staff)
    for path in paths:
        assert client.get(base+path, headers=h).status_code == 200
    await db_pool.execute("UPDATE events SET field_state='closed' WHERE id=$1", eid)
    before = await _state(db_pool, eid)
    for actor in (admin, staff):
        headers = _headers(actor)
        for path in paths:
            assert client.get(base+path, headers=headers).status_code == 403
        assert client.put(base+"/queue", headers=headers, json={"order": []}).status_code == 403
        assert client.post(base+"/live/advance", headers=headers, json={"action": "next"}).status_code == 403
        assert client.put(base+"/live/viewer-lock", headers=headers, json={"locked": True}).status_code == 403
    assert await _state(db_pool, eid) == before
    grant = await _insert(db_pool, eid, staff["id"], "conductor")
    for path in paths:
        assert client.get(base+path, headers=h).status_code == 200
    # Legacy advance remains blocked even for a conductor.
    assert client.post(base+"/live/advance", headers=h, json={"action": "next"}).status_code == 409
    await db_pool.execute("UPDATE field_grants SET revoked_at=now() WHERE id=$1", grant)
    for path in paths:
        assert client.get(base+path, headers=h).status_code == 403
    assert await _state(db_pool, eid) == before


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
        seat = (sid, 0, 0)
        await require_field_grant(conn, uid, eid, "ready.manage", seat=seat)
        for target in (None, (sid, 0, 1), (sid, 1, 0)):
            with pytest.raises(ForbiddenError):
                await require_field_grant(conn, uid, eid, "ready.manage", seat=target)
        with pytest.raises(ForbiddenError):
            await require_field_grant(conn, uid, oid, "ready.manage", seat=seat)
        with pytest.raises(ForbiddenError):
            await require_field_grant(conn, uid, eid, "conductor")
        await _zone(conn, sid, 1)
        with pytest.raises(ForbiddenError):
            await require_field_grant(conn, uid, eid, "ready.manage", seat=(sid, 0, 1))
        new_rev = await _zone(conn, sid)
        assert new_rev > rev
        with pytest.raises(ForbiddenError):
            await require_field_grant(conn, uid, eid, "ready.manage", seat=seat)
        await _insert(conn, eid, uid, "ready.manage", sid, new_rev)
        await require_field_grant(conn, uid, eid, "ready.manage", seat=seat)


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
    eid, sid, uid = event_row["id"], stand_row["id"], staff["id"]
    base = f"/api/v1/events/{eid}"
    url = f"{base}/stands/{sid}/seats/0/0/viewer"
    h = _headers(staff)
    assert client.post(base+"/rosters", headers=_headers(admin), json={
        "stand_id": sid, "row_index": 0, "col_index": 0,
        "student_name": "Synthetic Only", "student_code": "11111",
    }).status_code == 200
    assert client.get(url, headers=h).json()["student"]["student_code"] == "11111"
    rev = await _zone(db_pool, sid)
    await db_pool.execute("UPDATE events SET field_state='closed' WHERE id=$1", eid)
    before = await _state(db_pool, eid)
    assert client.get(url, headers=h).status_code == 403
    await _insert(db_pool, eid, uid, "seat.read", sid, rev)
    result = client.get(url, headers=h)
    assert result.status_code == 200 and result.json()["student"] is None
    assert "Synthetic Only" not in result.text and "11111" not in result.text
    assert client.get(url.replace("/0/0/", "/0/1/"), headers=h).status_code == 403
    assert client.get(url+"?include_unpublished=true", headers=h).status_code == 403
    await _insert(db_pool, eid, uid, "draft.read", sid, rev)
    assert client.get(url+"?include_unpublished=true", headers=h).json()["student"] is None
    await _insert(db_pool, eid, uid, "roster.read", sid, rev)
    assert client.get(url, headers=h).json()["student"]["student_code"] == "11111"
    assert await _state(db_pool, eid) == before


async def test_publisher_is_separate_from_conductor(client, admin, db_pool, event_with_palettes, stand_row):
    from tests.test_guarded_publish import _release_cmd, _stunt

    eid = event_with_palettes["id"]
    base = f"/api/v1/events/{eid}"
    h = _headers(admin)
    _stunt(client, admin, eid, "P01")
    await db_pool.execute("UPDATE events SET field_state='closed' WHERE id=$1", eid)
    await _insert(db_pool, eid, admin["id"], "conductor")
    assert client.get(base+"/publish-review", headers=h).status_code == 403
    grant = await _insert(db_pool, eid, admin["id"], "publish")
    cmd = _release_cmd(client.get(base+"/publish-review", headers=h).json())
    assert client.post(base+"/releases", headers=h, json=cmd).status_code == 200
    await db_pool.execute("UPDATE field_grants SET revoked_at=now() WHERE id=$1", grant)
    before = await _state(db_pool, eid)
    assert client.post(base+"/releases", headers=h, json=cmd).status_code == 403
    assert await _state(db_pool, eid) == before


async def test_seat_only_grant_blocks_roster_draft_attendance_and_exports(
    client, admin, designer, staff, student, db_pool, event_with_palettes, stand_row, palette_row,
):
    from pathlib import Path
    from core.config import settings
    from services import exports_service, rosters_service

    eid, sid, uid = event_with_palettes["id"], stand_row["id"], staff["id"]
    base = f"/api/v1/events/{eid}"
    h_admin = _headers(admin)
    h_staff = _headers(staff)

    color_a = palette_row["colors"][0]["id"]
    pub_id = client.post(
        f"{base}/stunts", headers=h_admin,
        json={"code": "PUB1", "title": "ฉากจริง", "stand_id": sid, "side": "A", "is_main": True},
    ).json()["id"]
    assert client.post(f"{base}/publish", headers=h_admin).status_code == 200

    draft_id = client.post(
        f"{base}/stunts", headers=h_admin,
        json={
            "code": "DRF9", "title": "ฉากลับร่าง", "notes": "SECRET-DRAFT-NOTE",
            "stand_id": sid, "side": "A",
        },
    ).json()["id"]
    grid = [color_a] * (stand_row["rows"] * stand_row["cols"] * stand_row["sub_rows"] * stand_row["sub_cols"])
    assert client.put(
        f"/api/v1/stunts/{draft_id}/grid", headers=h_admin,
        json={"grid_data": grid, "note": "SECRET-REV-NOTE"},
    ).status_code == 200

    r0 = client.post(f"{base}/rosters", headers=h_admin, json={
        "stand_id": sid, "row_index": 0, "col_index": 0,
        "student_name": "สมชาย โซนเหนือ", "student_code": "50001", "note": "SECRET-ROSTER-NOTE",
    }).json()
    r1 = client.post(f"{base}/rosters", headers=h_admin, json={
        "stand_id": sid, "row_index": 0, "col_index": 1,
        "student_name": "สมหญิง นอกโซน", "student_code": "50002", "note": "OUTSIDE-ZONE-NOTE",
    }).json()

    att_round = client.post(f"{base}/attendance/rounds", headers=h_admin).json()
    assert client.post(f"{base}/attendance/rounds/{att_round['id']}/stop", headers=h_admin).status_code == 200

    # Prepare one completed CSV export job before enrolling into pilot mode.
    job = client.post(f"{base}/exports", headers=h_admin, json={"format": "csv"}).json()
    await exports_service.run_export(db_pool, job["id"])
    assert Path(settings.EXPORT_STORAGE_DIR, f"exports/{job['id']}/export.csv").is_file()

    other_ev = client.post(
        "/api/v1/events", headers=h_admin, json={"name": "DestCopy", "slug": "dest-copy"},
    ).json()
    other_stand = client.post(
        f"/api/v1/events/{other_ev['id']}/stands", headers=h_admin,
        json={"name": "DestStand", "rows": stand_row["rows"], "cols": stand_row["cols"]},
    ).json()

    rev = await _zone(db_pool, sid, 0)
    await db_pool.execute("UPDATE events SET field_state='closed' WHERE id=$1", eid)
    await _insert(db_pool, eid, uid, "seat.read", sid, rev)

    # Zone seat.read holder can view (0,0) published plate without student PII or drafts.
    seat_resp = client.get(f"{base}/stands/{sid}/seats/0/0/viewer", headers=h_staff)
    assert seat_resp.status_code == 200
    assert [s["code"] for s in seat_resp.json()["stunts"]] == ["PUB1"]
    assert seat_resp.json()["student"] is None
    for secret in ("สมชาย โซนเหนือ", "50001", "สมหญิง นอกโซน", "50002", "DRF9", "ฉากลับร่าง", "SECRET-"):
        assert secret not in seat_resp.text

    # Every other endpoint that could expose names, notes, drafts, attendance or exports must 403.
    denied_gets = [
        f"{base}/rosters",
        f"/api/v1/rosters/{r0['id']}",
        f"/api/v1/rosters/{r1['id']}",
        f"{base}/stands/{sid}/rows-summary",
        f"{base}/stands/{sid}/rows/0",
        f"{base}/stands/{sid}/cols-summary",
        f"{base}/stands/{sid}/cols/0",
        f"{base}/positions",
        f"{base}/positions/state",
        f"{base}/shirt-sizes",
        f"{base}/shirt-sizes/summary?level=%E0%B8%A1.4",
        f"{base}/readiness",
        f"{base}/attendance/rounds",
        f"{base}/attendance/rounds/{att_round['id']}",
        f"{base}/attendance/rounds/{att_round['id']}/members/{r0['id']}/network",
        f"{base}/attendance/rounds/{att_round['id']}/export",
        f"{base}/stunts",
        f"/api/v1/stunts/{pub_id}",
        f"/api/v1/stunts/{draft_id}",
        f"/api/v1/stunts/{draft_id}/grid",
        f"/api/v1/stunts/{draft_id}/media-urls",
        f"/api/v1/stunts/{draft_id}/revisions",
        f"/api/v1/stunts/{draft_id}/stats",
        f"{base}/exports",
        f"/api/v1/exports/{job['id']}",
        f"/api/v1/exports/{job['id']}/download",
    ]
    for path in denied_gets:
        resp = client.get(path, headers=h_staff)
        assert resp.status_code == 403, (path, resp.status_code, resp.text)
        for secret in ("สมชาย", "50001", "สมหญิง", "50002", "ฉากลับร่าง", "SECRET-"):
            assert secret not in resp.text

    # Mutations and direct export endpoints must also 403 without writing or auditing changes.
    roster_count_before = await db_pool.fetchval(
        "SELECT count(*) FROM seat_rosters WHERE event_id=$1 AND deleted_at IS NULL", eid,
    )
    export_count_before = await db_pool.fetchval(
        "SELECT count(*) FROM export_jobs WHERE event_id=$1 AND deleted_at IS NULL", eid,
    )
    assert client.post(f"{base}/rosters", headers=h_staff, json={
        "stand_id": sid, "row_index": 1, "col_index": 0,
        "student_name": "แอบเพิ่ม", "student_code": "59999",
    }).status_code == 403
    assert client.patch(f"/api/v1/rosters/{r0['id']}", headers=h_staff, json={"note": "x"}).status_code == 403
    assert client.delete(f"/api/v1/rosters/{r0['id']}", headers=h_staff).status_code == 403
    assert client.post(f"{base}/exports", headers=h_staff, json={"format": "csv"}).status_code == 403
    assert client.post(f"{base}/exports", headers=h_staff, json={"format": "sheet"}).status_code == 403
    assert client.post(f"/api/v1/exports/{job['id']}/download-link", headers=h_staff).status_code == 403
    assert client.post(f"/api/v1/exports/{job['id']}/retry", headers=h_staff).status_code == 403
    assert client.post(
        f"{base}/positions/export", headers=h_staff, json={"level": "ม.4", "fields": ["full_name"]},
    ).status_code == 403
    assert client.post(f"{base}/positions/export-seat-checklist?stand_id={sid}", headers=h_staff).status_code == 403
    assert client.post(f"{base}/shirt-sizes/export", headers=h_staff).status_code == 403
    assert client.post(f"{base}/badges/pdf", headers=h_staff, json={"level": "ม.4"}).status_code == 403
    assert client.post(f"{base}/attendance/rounds", headers=h_staff).status_code == 403
    # Designer can edit other_ev, but cannot copy from pilot eid without pilot stunt grant.
    assert client.post(
        f"/api/v1/events/{other_ev['id']}/stunts/copy", headers=_headers(designer),
        json={"source_event_id": eid, "source_stunt_id": draft_id, "stand_id": other_stand["id"]},
    ).status_code == 403
    # Admin cannot duplicate pilot event to a legacy event without pilot seat+draft+roster grants.
    assert client.post(f"{base}/duplicate", headers=h_admin, json={"name": "Clone"}).status_code == 403

    assert await db_pool.fetchval(
        "SELECT count(*) FROM seat_rosters WHERE event_id=$1 AND deleted_at IS NULL", eid,
    ) == roster_count_before
    assert await db_pool.fetchval(
        "SELECT count(*) FROM export_jobs WHERE event_id=$1 AND deleted_at IS NULL", eid,
    ) == export_count_before

    # Event-wide seat.read unlocks published stunts & sheet export, but NOT drafts or roster exports.
    await _insert(db_pool, eid, uid, "seat.read")
    stunts_list = client.get(f"{base}/stunts", headers=h_staff)
    assert stunts_list.status_code == 200
    assert [s["code"] for s in stunts_list.json()] == ["PUB1"]
    assert "ฉากลับร่าง" not in stunts_list.text
    assert client.get(f"/api/v1/stunts/{pub_id}", headers=h_staff).status_code == 200
    assert client.get(f"/api/v1/stunts/{draft_id}", headers=h_staff).status_code == 403
    assert client.get(f"/api/v1/stunts/{draft_id}/grid", headers=h_staff).status_code == 403
    assert client.get(f"/api/v1/stunts/{pub_id}/revisions", headers=h_staff).status_code == 403
    assert client.post(
        f"{base}/exports", headers=h_staff, json={"format": "sheet", "stunt_ids": [pub_id]},
    ).status_code == 200
    assert client.post(
        f"{base}/exports", headers=h_staff, json={"format": "sheet", "stunt_ids": [draft_id]},
    ).status_code == 403
    assert client.post(f"{base}/exports", headers=h_staff, json={"format": "csv"}).status_code == 403

    # Zone roster.read unlocks /rosters/{r0} only (not r1 or full /rosters), and redacts r1 in attendance/readiness.
    z_roster_grant = await _insert(db_pool, eid, uid, "roster.read", sid, rev)
    assert client.get(f"/api/v1/rosters/{r0['id']}", headers=h_staff).status_code == 200
    assert client.get(f"/api/v1/rosters/{r1['id']}", headers=h_staff).status_code == 403
    assert client.get(f"{base}/rosters", headers=h_staff).status_code == 403

    att_grant = await _insert(db_pool, eid, uid, "attendance.read")
    detail = client.get(f"{base}/attendance/rounds/{att_round['id']}", headers=h_staff)
    assert detail.status_code == 200
    by_rid = {m["roster_id"]: m for m in detail.json()["members"]}
    assert by_rid[r0["id"]]["student_name"] == "สมชาย โซนเหนือ"
    assert by_rid[r1["id"]]["student_name"] == "" and by_rid[r1["id"]]["student_code"] is None
    assert "สมหญิง นอกโซน" not in detail.text and "50002" not in detail.text
    assert client.get(f"{base}/attendance/rounds/{att_round['id']}/export", headers=h_staff).status_code == 403

    # Readiness ETag changes immediately when zone roster.read is revoked (no stale 304 leak).
    r_ready1 = client.get(f"{base}/readiness", headers=h_staff)
    assert r_ready1.status_code == 200
    etag1 = r_ready1.headers["etag"]
    assert "สมชาย โซนเหนือ" in r_ready1.text and "สมหญิง นอกโซน" not in r_ready1.text
    assert client.get(f"{base}/readiness", headers={**h_staff, "If-None-Match": etag1}).status_code == 304

    await db_pool.execute("UPDATE field_grants SET revoked_at=now() WHERE id=$1", z_roster_grant)
    r_ready2 = client.get(f"{base}/readiness", headers={**h_staff, "If-None-Match": etag1})
    assert r_ready2.status_code == 200
    assert "สมชาย โซนเหนือ" not in r_ready2.text and "50001" not in r_ready2.text

    await db_pool.execute("UPDATE field_grants SET revoked_at=now() WHERE id=$1", att_grant)
    assert client.get(
        f"{base}/readiness", headers={**h_staff, "If-None-Match": r_ready2.headers["etag"]},
    ).status_code == 403

    # Event-wide roster.read unlocks CSV export download-link; revoking immediately invalidates the cookie download.
    ev_roster_grant = await _insert(db_pool, eid, uid, "roster.read")
    link = client.post(f"/api/v1/exports/{job['id']}/download-link", headers=h_staff)
    assert link.status_code == 200
    dl_path = link.json()["path"]
    assert client.get(dl_path).status_code == 200
    await db_pool.execute("UPDATE field_grants SET revoked_at=now() WHERE id=$1", ev_roster_grant)
    assert client.get(dl_path).status_code == 403

    # Roster mutations require roster.manage and roll back completely on failure.
    assert client.post(f"{base}/rosters", headers=h_staff, json={
        "stand_id": sid, "row_index": 1, "col_index": 0,
        "student_name": "ยังไม่มีสิทธิ์แก้", "student_code": "50003",
    }).status_code == 403
    manage_grant = await _insert(db_pool, eid, uid, "roster.manage")
    created = await rosters_service.create_roster(db_pool, uid, eid, {
        "stand_id": sid, "row_index": 1, "col_index": 0,
        "student_name": "เพิ่มสำเร็จ", "student_code": "50003",
    })
    assert created["student_code"] == "50003"
    await db_pool.execute("UPDATE field_grants SET revoked_at=now() WHERE id=$1", manage_grant)
    assert client.delete(f"/api/v1/rosters/{created['id']}", headers=h_staff).status_code == 403


async def test_role_mismatch_reactivation_zone_restore_and_concurrency(
    client, admin, staff, student, db_pool, event_with_palettes, stand_row, monkeypatch,
):
    from services import rosters_service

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

    # Demoting an active grantee to student immediately invalidates their active grant.
    active_seat_grant = await _insert(db_pool, eid, uid, "seat.read", sid, rev)
    assert client.get(f"{base}/stands/{sid}/seats/0/0/viewer", headers=_headers(staff)).status_code == 200
    await db_pool.execute("UPDATE users SET role='student' WHERE id=$1", uid)
    assert client.get(f"{base}/stands/{sid}/seats/0/0/viewer", headers=_headers(staff)).status_code == 403
    await db_pool.execute("UPDATE users SET role='staff' WHERE id=$1", uid)
    assert client.get(f"{base}/stands/{sid}/seats/0/0/viewer", headers=_headers(staff)).status_code == 200

    # Renaming/changing zone and then restoring the exact same zone name+cells never resurrects the old grant.
    await db_pool.execute(
        "UPDATE stands SET zones=$2::jsonb WHERE id=$1",
        sid, json.dumps([{"name": "South", "cells": [{"row": 1, "col": 1}]}]),
    )
    restored_rev = await _zone(db_pool, sid, 0)
    assert restored_rev == rev + 2
    assert client.get(f"{base}/stands/{sid}/seats/0/0/viewer", headers=_headers(staff)).status_code == 403
    assert await db_pool.fetchval(
        "SELECT revoked_at FROM field_grants WHERE id=$1", active_seat_grant,
    ) is None

    # Concurrency & lock ordering:
    # 1) Active grant-pinned write holds FOR SHARE on events+field_grants, blocking both revoke and zone edits.
    manage_grant = await _insert(db_pool, eid, uid, "roster.manage")
    entered, release = asyncio.Event(), asyncio.Event()
    orig_log = rosters_service.AuditLogger.log

    async def pause_log(*args, **kwargs):
        entered.set()
        await release.wait()
        return await orig_log(*args, **kwargs)

    with monkeypatch.context() as mp:
        mp.setattr(rosters_service.AuditLogger, "log", pause_log)
        writer_task = asyncio.create_task(rosters_service.create_roster(db_pool, uid, eid, {
            "stand_id": sid, "row_index": 2, "col_index": 2,
            "student_name": "พร้อมกัน 1", "student_code": "61001",
        }))
        await asyncio.wait_for(entered.wait(), timeout=5)
        async with db_pool.acquire() as revoker, db_pool.acquire() as zoner:
            try:
                async with revoker.transaction():
                    await revoker.execute("SET LOCAL lock_timeout='200ms'")
                    with pytest.raises(asyncpg.LockNotAvailableError):
                        await revoker.execute(
                            "UPDATE field_grants SET revoked_at=now() WHERE id=$1", manage_grant,
                        )
                async with zoner.transaction():
                    await zoner.execute("SET LOCAL lock_timeout='200ms'")
                    with pytest.raises(asyncpg.LockNotAvailableError):
                        await zoner.execute(
                            "UPDATE stands SET zones='[]'::jsonb WHERE id=$1", sid,
                        )
            finally:
                release.set()
        created = await writer_task
        assert created["student_code"] == "61001"

    # 2) Conversely, an uncommitted revoke blocks a competing writer and forces 403 + rollback once committed.
    audit_before = await db_pool.fetchval("SELECT count(*) FROM audit_logs")
    rosters_before = await db_pool.fetchval(
        "SELECT count(*) FROM seat_rosters WHERE event_id=$1 AND deleted_at IS NULL", eid,
    )
    async with db_pool.acquire() as revoker:
        tx = revoker.transaction()
        await tx.start()
        await revoker.execute("UPDATE field_grants SET revoked_at=now() WHERE id=$1", manage_grant)
        writer_attempt = asyncio.create_task(rosters_service.create_roster(db_pool, uid, eid, {
            "stand_id": sid, "row_index": 2, "col_index": 3,
            "student_name": "หลังถอนสิทธิ์", "student_code": "61002",
        }))
        await asyncio.sleep(0.08)
        assert not writer_attempt.done()
        await tx.commit()
        with pytest.raises(ForbiddenError):
            await writer_attempt

    assert await db_pool.fetchval(
        "SELECT count(*) FROM seat_rosters WHERE event_id=$1 AND deleted_at IS NULL", eid,
    ) == rosters_before
    assert await db_pool.fetchval("SELECT count(*) FROM audit_logs") == audit_before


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
