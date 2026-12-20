"""B3-2: help cases (issues) — create, dedup, claim, transfer, resolve, cancel, note, outbox."""
import asyncio
import json
from uuid import UUID, uuid4

import asyncpg
import pytest
import pytest_asyncio

from core.config import settings
from tests.test_guarded_publish import allow_publish, publish_reviewed
from tests.test_publish_review import _headers

pytestmark = pytest.mark.asyncio


@pytest.fixture(autouse=True)
def _enable_help(monkeypatch):
    monkeypatch.setattr(settings, "FIELD_HELP_MASTER_ENABLED", True)


@pytest_asyncio.fixture
async def pilot(client, db_pool, admin, event_with_palettes, stand_row, student, staff):
    eid = event_with_palettes["id"]
    base = f"/api/v1/events/{eid}"
    h = _headers(admin)
    sid = stand_row["id"]
    for code in ("NORTH", "SOUTH"):
        r = client.post(f"{base}/stunts", headers=h, json={"code": code, "title": code, "stand_id": sid})
        assert r.status_code == 200, r.text
    assert client.post(f"{base}/publish", headers=h).status_code == 200
    await db_pool.execute("UPDATE events SET field_state='closed' WHERE id=$1", eid)
    await allow_publish(db_pool, eid, admin)
    await db_pool.execute("""
        UPDATE stands SET zones=$2::jsonb WHERE id=$1
    """, sid, json.dumps([{"name": "North", "cells": [{"row": 0, "col": 0}, {"row": 0, "col": 1}]}]))
    rev = await db_pool.fetchval("SELECT field_zone_revision FROM stands WHERE id=$1", sid)
    for scope in ("conductor", "roster.manage"):
        await db_pool.execute(
            "INSERT INTO field_grants(event_id,user_id,scope) VALUES($1,$2,$3)", eid, admin["id"], scope,
        )
    for scope in ("help.manage", "field.read", "roster.read"):
        await db_pool.execute("""
            INSERT INTO field_grants(event_id,user_id,scope,stand_id,zone_name,zone_revision)
            VALUES ($1,$2,$3,$4,'North',$5)
        """, eid, staff["id"], scope, sid, rev)
    release = publish_reviewed(client, eid, admin)
    for col, code, name in [(0, "10001", "นักเรียน หนึ่ง"), (1, "10002", "นักเรียน สอง")]:
        r = client.post(f"{base}/rosters", headers=h, json={
            "stand_id": sid, "row_index": 0, "col_index": col,
            "student_name": name, "student_code": code,
        })
        assert r.status_code == 200, r.text
    cmd = {
        "request_id": str(uuid4()), "expected_revision": 0,
        "release_id": str(release), "queue_revision": 0, "help": True,
    }
    started = client.post(f"{base}/field/runs", headers=h, json=cmd)
    assert started.status_code == 200, started.text
    return {"eid": eid, "base": base, "h": h, "sid": sid, "release": release,
            "run": started.json(), "staff": staff, "student": student}


async def _create_issue(client, headers, slug, category="lost", **extra):
    body = {"category": category, "request_id": str(uuid4()), **extra}
    return client.post(f"/api/v1/viewer/events/{slug}/field/issues", headers=headers, json=body)


async def test_create_dedup_claim_resolve_flow(pilot, client, db_pool):
    eid = pilot["eid"]
    base = pilot["base"]
    student, staff = pilot["student"], pilot["staff"]
    h1 = _headers(student)

    # Student opens a case.
    r = await _create_issue(client, h1, "sport69", category="lost")
    assert r.status_code == 200, r.text
    case = r.json()
    assert case["status"] == "waiting" and case["revision"] == 1 and case["mine"] is True

    # Same owner + category dedups to the same case (no duplicate).
    r2 = await _create_issue(client, h1, "sport69", category="lost")
    assert r2.status_code == 200 and r2.json()["case"] == case["case"]

    # Different category opens a second case.
    r3 = await _create_issue(client, h1, "sport69", category="torn")
    assert r3.status_code == 200 and r3.json()["case"] != case["case"]

    assert await db_pool.fetchval("SELECT count(*) FROM help_cases WHERE event_id=$1", eid) == 2

    # Staff claims the first case (single winner).
    claim = client.patch(f"{base}/field/issues/{case['case']}", headers=_headers(staff), json={
        "action": "claim", "expected_revision": 1, "request_id": str(uuid4()),
    })
    assert claim.status_code == 200, claim.text
    claimed = claim.json()
    assert claimed["status"] == "claimed" and claimed["revision"] == 2
    assert claimed["assignee"] == staff["id"]

    # Idempotent replay returns the same result.
    assert client.patch(f"{base}/field/issues/{case['case']}", headers=_headers(staff), json={
        "action": "claim", "expected_revision": 1, "request_id": str(uuid4()),
    }).status_code == 409

    # Stale claim loses (409 with current).
    stale = client.patch(f"{base}/field/issues/{case['case']}", headers=_headers(staff), json={
        "action": "claim", "expected_revision": 1, "request_id": str(uuid4()),
    })
    assert stale.status_code == 409

    # Resolve with reason.
    resolve = client.patch(f"{base}/field/issues/{case['case']}", headers=_headers(staff), json={
        "action": "resolve", "expected_revision": 2, "request_id": str(uuid4()), "reason": "สมุดเจอแล้ว",
    })
    assert resolve.status_code == 200, resolve.text
    assert resolve.json()["status"] == "resolved" and resolve.json()["revision"] == 3

    # Outbox: staff + subject field_changes rows were recorded.
    rows = await db_pool.fetch(
        "SELECT entity, action, visibility FROM field_changes"
        " WHERE entity IN ('help_case','help_case_owner') ORDER BY change_id",
    )
    assert {r["action"] for r in rows} >= {"create", "claim", "resolve"}
    assert {r["visibility"] for r in rows} == {"staff", "subject"}


async def test_cancel_and_note_by_owner(pilot, client, db_pool):
    base = pilot["base"]
    student, staff = pilot["student"], pilot["staff"]
    h1 = _headers(student)
    r = await _create_issue(client, h1, "sport69", category="no_page")
    case = r.json()

    # Owner appends a note.
    note = client.patch(f"/api/v1/viewer/events/sport69/field/issues/{case['case']}", headers=h1, json={
        "action": "note", "expected_revision": 1, "request_id": str(uuid4()), "note": "รบกวนด้วยครับ",
    })
    assert note.status_code == 200, note.text
    assert note.json()["revision"] == 2 and note.json()["status"] == "waiting"

    # Owner cancels while waiting.
    cancel = client.patch(f"/api/v1/viewer/events/sport69/field/issues/{case['case']}", headers=h1, json={
        "action": "cancel", "expected_revision": 2, "request_id": str(uuid4()),
    })
    assert cancel.status_code == 200, cancel.text
    assert cancel.json()["status"] == "cancelled"

    # Re-report after close opens a NEW case (not the cancelled one).
    again = await _create_issue(client, h1, "sport69", category="no_page")
    assert again.status_code == 200 and again.json()["case"] != case["case"]


async def test_claim_requires_help_manage_and_owner_actions_restricted(pilot, client, db_pool):
    base = pilot["base"]
    student, staff = pilot["student"], pilot["staff"]
    h1 = _headers(student)
    r = await _create_issue(client, h1, "sport69", category="other")
    case = r.json()

    # A student (non-staff) cannot claim.
    assert client.patch(f"{base}/field/issues/{case['case']}", headers=h1, json={
        "action": "claim", "expected_revision": 1, "request_id": str(uuid4()),
    }).status_code == 403

    # Owner route only allows cancel/note — claim/transfer/resolve are rejected.
    for action in ("claim", "transfer", "resolve"):
        assert client.patch(f"/api/v1/viewer/events/sport69/field/issues/{case['case']}", headers=h1, json={
            "action": action, "expected_revision": 1, "request_id": str(uuid4()),
        }).status_code == 422

    # Role-based access: revoking the grant row keeps staff access (staff has VIEW_EVENTS).
    await db_pool.execute("""
        UPDATE field_grants SET revoked_at=now()
        WHERE event_id=$1 AND user_id=$2 AND scope='help.manage'
    """, pilot["eid"], staff["id"])
    assert client.patch(f"{base}/field/issues/{case['case']}", headers=_headers(staff), json={
        "action": "claim", "expected_revision": 1, "request_id": str(uuid4()),
    }).status_code == 200
    # Demoting staff to student removes the ability immediately.
    await db_pool.execute("UPDATE users SET role='student' WHERE id=$1", staff["id"])
    r2 = await _create_issue(client, h1, "sport69", category="torn")
    assert r2.status_code == 200, r2.text
    assert client.patch(f"{base}/field/issues/{r2.json()['case']}", headers=_headers(staff), json={
        "action": "claim", "expected_revision": 1, "request_id": str(uuid4()),
    }).status_code == 403
    await db_pool.execute("UPDATE users SET role='staff' WHERE id=$1", staff["id"])


async def test_proxy_create_anonymous(pilot, client, db_pool):
    base = pilot["base"]
    staff = pilot["staff"]
    sid = pilot["sid"]

    # Proxy without a resolvable owner (unknown pirivoice_user_id) is anonymous.
    await db_pool.execute("""
        UPDATE seat_rosters SET pirivoice_user_id=NULL, student_code='UNKNOWN' WHERE event_id=$1 AND col_index=0
    """, pilot["eid"])
    r = client.post(f"{base}/field/issues/proxy", headers=_headers(staff), json={
        "category": "no_access", "stand_id": sid, "row": 0, "col": 0,
        "request_id": str(uuid4()),
    })
    assert r.status_code == 200, r.text
    case = r.json()
    assert case["status"] == "waiting" and case["owner"] is None

    # Proxy must specify a target (business validation → 400).
    assert client.post(f"{base}/field/issues/proxy", headers=_headers(staff), json={
        "category": "no_access", "request_id": str(uuid4()),
    }).status_code == 400


async def test_read_own_and_staff_issue_list(pilot, client, db_pool):
    base = pilot["base"]
    eid = pilot["eid"]
    student, staff = pilot["student"], pilot["staff"]
    h1 = _headers(student)

    r = await _create_issue(client, h1, "sport69", category="lost")
    assert r.status_code == 200, r.text
    case = r.json()

    # Owner read: GET viewer field/issues returns the open case.
    own = client.get("/api/v1/viewer/events/sport69/field/issues", headers=h1)
    assert own.status_code == 200, own.text
    items = own.json()["cases"]
    assert any(c["case"] == case["case"] and c["status"] == "waiting" for c in items)

    # field/self now carries the same cases list.
    self_resp = client.get("/api/v1/viewer/events/sport69/field/self", headers=h1)
    assert self_resp.status_code == 200, self_resp.text
    assert any(c["case"] == case["case"] for c in self_resp.json()["cases"])

    # Staff read: event-scoped list includes detail (seat + category).
    staff_list = client.get(f"{base}/field/issues", headers=_headers(staff))
    assert staff_list.status_code == 200, staff_list.text
    items = staff_list.json()["items"]
    match = next(c for c in items if c["case"] == case["case"])
    assert match["category"] == "lost" and match["seat"] is not None
    assert match["seat"]["student_code"] == "10001"

    # mine=true narrows to the actor's assigned/owned cases.
    mine = client.get(f"{base}/field/issues", params={"mine": "true"}, headers=_headers(staff))
    assert mine.status_code == 200 and mine.json()["items"] == []

    # A student has no field read scope → staff list is 403.
    assert client.get(f"{base}/field/issues", headers=h1).status_code == 403


async def test_admin_list_sees_full_detail_by_role(pilot, client, admin):
    """role permissions ใช้แทน per-scope grants: admin/สตาฟเห็นรายละเอียดเรื่องครบ
    (ไม่ต้องมี conductor grant)."""
    base = pilot["base"]
    student = pilot["student"]
    r = await _create_issue(client, _headers(student), "sport69", category="lost")
    assert r.status_code == 200, r.text
    case = r.json()

    listing = client.get(f"{base}/field/issues", headers=_headers(admin))
    assert listing.status_code == 200, listing.text
    body = listing.json()
    match = next(c for c in body["items"] if c["case"] == case["case"])
    assert match["category"] == "lost"
    assert match["seat"]["student_code"] == "10001"
    assert match["status"] == "waiting"
    assert match["opened_at"] is not None


async def test_viewer_self_reports_help_disabled_when_master_switch_off(pilot, client, monkeypatch):
    monkeypatch.setattr(settings, "FIELD_HELP_MASTER_ENABLED", False)
    r = client.get("/api/v1/viewer/events/sport69/field/self", headers=_headers(pilot["student"]))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["closed"] is False
    assert body["help_enabled"] is False


async def test_concurrent_issue_create_dedup_and_distinct_owners(pilot, db_pool):
    """Concurrent creates by the same actor/request_id dedup once; different
    owners create in parallel without a global event lock."""
    from services import field_issues_service

    eid = pilot["eid"]
    student = pilot["student"]

    async def create(uid, category, request_id):
        return await field_issues_service.create_self(
            db_pool, uid, "sport69", category=category,
            viewed_stunt=None, request_id=request_id,
        )

    rid = uuid4()
    same = await asyncio.gather(
        create(student["id"], "lost", rid),
        create(student["id"], "lost", rid),
    )
    assert same[0]["case"] == same[1]["case"]
    assert await db_pool.fetchval(
        "SELECT count(*) FROM help_cases WHERE event_id=$1", eid
    ) == 1

    uid2 = await db_pool.fetchval("""
        INSERT INTO users(username, display_name, role, pirivoice_user_id, student_code)
        VALUES('student2b','Student2','student',20990001,'10002') RETURNING id
    """)
    diff = await asyncio.gather(
        create(student["id"], "torn", uuid4()),
        create(uid2, "lost", uuid4()),
    )
    assert diff[0]["case"] != diff[1]["case"]
    assert await db_pool.fetchval(
        "SELECT count(*) FROM help_cases WHERE event_id=$1", eid
    ) == 3
