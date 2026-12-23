"""B2-2..B2-5: assignments, guarded dispatch, ready/paper/exception, summaries and streams."""
import asyncio
import json
import time
from uuid import UUID, uuid4

import asyncpg
import pytest
import pytest_asyncio

from services import field_assignments_service, field_ready_service, live_service
from tests.test_guarded_publish import allow_publish, publish_reviewed
from tests.test_publish_review import _headers

pytestmark = pytest.mark.asyncio


async def _token(client, user_id: int) -> str:
    res = client.post("/api/v1/auth/test-session", json={"user_id": user_id})
    assert res.status_code == 200, res.text
    return res.json()["access_token"]


async def _new_student(client, db_pool, username, code):
    uid = await db_pool.fetchval(
        "INSERT INTO users (username, display_name, role, pirivoice_user_id, student_code)"
        " VALUES ($1,$2,'student',$3,$4) RETURNING id",
        username, username, 20_000_000 + int(code), code,
    )
    return {"id": uid, "token": await _token(client, uid), "student_code": code}


@pytest_asyncio.fixture
async def pilot(client, db_pool, admin, event_with_palettes, stand_row, student, staff):
    eid = event_with_palettes["id"]
    base = f"/api/v1/events/{eid}"
    h = _headers(admin)
    sid = stand_row["id"]
    ids = []
    for code in ("NORTH", "SOUTH"):
        r = client.post(f"{base}/stunts", headers=h, json={
            "code": code, "title": code, "stand_id": sid,
        })
        assert r.status_code == 200, r.text
        ids.append(r.json()["id"])
    assert client.post(f"{base}/publish", headers=h).status_code == 200
    await db_pool.execute("UPDATE events SET field_state='closed' WHERE id=$1", eid)
    await allow_publish(db_pool, eid, admin)
    # Zone North covers seats (0,0) and (0,1); stand content must settle before release.
    await db_pool.execute("""
        UPDATE stands SET zones=$2::jsonb WHERE id=$1
    """, sid, json.dumps([{"name": "North", "cells": [{"row": 0, "col": 0}, {"row": 0, "col": 1}]}]))
    rev = await db_pool.fetchval("SELECT field_zone_revision FROM stands WHERE id=$1", sid)
    for scope in ("conductor", "roster.manage"):
        await db_pool.execute(
            "INSERT INTO field_grants(event_id,user_id,scope) VALUES($1,$2,$3)",
            eid, admin["id"], scope,
        )
    for scope in ("ready.manage", "roster.read", "field.read"):
        await db_pool.execute("""
            INSERT INTO field_grants(event_id,user_id,scope,stand_id,zone_name,zone_revision)
            VALUES ($1,$2,$3,$4,'North',$5)
        """, eid, staff["id"], scope, sid, rev)
    release = publish_reviewed(client, eid, admin)
    rosters = []
    for row, code, name in [(0, "10001", "นักเรียน หนึ่ง"), (1, "10002", "นักเรียน สอง")]:
        r = client.post(f"{base}/rosters", headers=h, json={
            "stand_id": sid, "row_index": 0, "col_index": row,
            "student_name": name, "student_code": code,
        })
        assert r.status_code == 200, r.text
        rosters.append(r.json())
    cmd = {
        "request_id": str(uuid4()), "expected_revision": 0,
        "release_id": str(release), "queue_revision": 0,
    }
    started = client.post(f"{base}/field/runs", headers=h, json=cmd)
    assert started.status_code == 200, started.text
    return {
        "eid": eid, "base": base, "h": h, "sid": sid, "ids": ids,
        "release": release, "rosters": rosters, "run": started.json(),
        "zone_revision": rev,
    }


def _queue_rev(db_pool, eid):
    return db_pool.fetchval("SELECT field_queue_revision FROM events WHERE id=$1", eid)


@pytest_asyncio.fixture
async def dispatch(client, db_pool, pilot):
    qrev = await _queue_rev(db_pool, pilot["eid"])
    live = client.get(f"{pilot['base']}/live", headers=pilot["h"]).json()
    body = {
        "action": "goto", "stunt_id": pilot["ids"][1], "target": pilot["ids"][1],
        "request_id": str(uuid4()), "expected_dispatch": None,
        "expected_seq": live["live_seq"], "queue_rev": qrev,
        "release": str(pilot["release"]),
    }
    res = client.post(f"{pilot['base']}/live/advance", headers=pilot["h"], json=body)
    assert res.status_code == 200, res.text
    return res.json(), body


async def test_run_start_validates_layout_and_creates_assignments(pilot, client, db_pool, admin):
    eid = pilot["eid"]
    rows = await db_pool.fetch("""
        SELECT roster_id, subject_key, generation, stand_id, row_index, col_index
        FROM assignments WHERE event_id=$1 AND valid_to IS NULL ORDER BY roster_id
    """, eid)
    assert len(rows) == 2
    assert [r["subject_key"] for r in rows] == ["sc:10001", "sc:10002"]
    assert all(r["generation"] == 1 for r in rows)

    # Duplicate identity must fail the run start transaction atomically.
    opened = pilot["run"]
    end = client.patch(
        f"{pilot['base']}/field/runs/{opened['run_id']}", headers=pilot["h"],
        json={"action": "end", "request_id": str(uuid4()), "expected_revision": 1,
              "release_id": str(pilot["release"]), "queue_revision": await _queue_rev(db_pool, eid)},
    )
    assert end.status_code == 200, end.text
    await db_pool.execute(
        "UPDATE seat_rosters SET row_index=99 WHERE id=$1", pilot["rosters"][0]["id"],
    )
    cmd = {"request_id": str(uuid4()), "expected_revision": 2,
           "release_id": str(pilot["release"]), "queue_revision": await _queue_rev(db_pool, eid)}
    bad = client.post(f"{pilot['base']}/field/runs", headers=pilot["h"], json=cmd)
    assert bad.status_code == 400
    assert await db_pool.fetchval(
        "SELECT count(*) FROM field_runs WHERE event_id=$1 AND ended_at IS NULL", eid,
    ) == 0
    # The failed start rolled back together with its assignment reconciliation.
    assert await db_pool.fetchval(
        "SELECT count(*) FROM assignments WHERE event_id=$1 AND valid_to IS NULL", eid,
    ) == 2
    await db_pool.execute(
        "UPDATE seat_rosters SET row_index=0 WHERE id=$1", pilot["rosters"][0]["id"],
    )
    again = client.post(f"{pilot['base']}/field/runs", headers=pilot["h"], json={
        **cmd, "request_id": str(uuid4()),
    })
    assert again.status_code == 200, again.text


async def test_guarded_advance_cas_dedup_members_and_replay(client, db_pool, pilot, dispatch, admin):
    eid = pilot["eid"]
    first, body = dispatch
    assert first["dispatch"] and first["ordinal"] == 1 and first["run_revision"] == 2
    assert first["current_stunt_id"] == pilot["ids"][1]
    assert first["replayed"] is False
    d1 = first["dispatch"]
    members = await db_pool.fetch(
        "SELECT assignment_id, subject_key, required, ready, revision FROM dispatch_members"
        " WHERE dispatch_id=$1 AND ended_at IS NULL ORDER BY seat_col", UUID(d1),
    )
    assert len(members) == 2 and all(not m["ready"] and m["revision"] == 0 for m in members)
    assert await db_pool.fetchval(
        "SELECT count(*) FROM audit_logs WHERE action='ADVANCE_FIELD'", ) == 1
    assert await db_pool.fetchval(
        "SELECT count(*) FROM field_changes WHERE event_id=$1 AND entity='dispatch'", eid,
    ) == 1

    # Replay with same request_id returns identical response and writes nothing.
    seq = await db_pool.fetchval("SELECT live_seq FROM events WHERE id=$1", eid)
    replay = client.post(f"{pilot['base']}/live/advance", headers=pilot["h"], json=body)
    assert replay.status_code == 200 and replay.json() == first
    assert await db_pool.fetchval("SELECT live_seq FROM events WHERE id=$1", eid) == seq
    assert await db_pool.fetchval("SELECT count(*) FROM dispatches WHERE event_id=$1", eid) == 1
    # Same key, different body -> 409.
    assert client.post(
        f"{pilot['base']}/live/advance", headers=pilot["h"], json={**body, "action": "prev", "stunt_id": pilot["ids"][0]},
    ).status_code == 409

    # Legacy-shaped advance on a pilot event is rejected with current context.
    legacy = client.post(f"{pilot['base']}/live/advance", headers=pilot["h"], json={"action": "next"})
    assert legacy.status_code == 409
    assert legacy.json()["detail"]["code"] == "FIELD_ADVANCE_CONFLICT"
    assert legacy.json()["detail"]["current"]["dispatch"] == d1

    # Stale expected_dispatch / seq / queue_rev / release all conflict.
    qrev = await _queue_rev(db_pool, eid)
    current = client.get(f"{pilot['base']}/live", headers=pilot["h"]).json()
    for change in (
        {"expected_dispatch": str(uuid4())}, {"expected_seq": current["live_seq"] - 1},
        {"queue_rev": qrev + 1}, {"release": str(uuid4())},
    ):
        res = client.post(f"{pilot['base']}/live/advance", headers=pilot["h"], json={
            "action": "prev", "request_id": str(uuid4()), "expected_dispatch": d1,
            "expected_seq": current["live_seq"], "queue_rev": qrev,
            "release": str(pilot["release"]), **change,
        })
        assert res.status_code == 409, change

    # prev 17 -> 16 creates d2, closes d1 and ends its members.
    res = client.post(f"{pilot['base']}/live/advance", headers=pilot["h"], json={
        "action": "prev", "request_id": str(uuid4()), "expected_dispatch": d1,
        "expected_seq": current["live_seq"], "queue_rev": qrev,
        "release": str(pilot["release"]), "target": pilot["ids"][0],
    })
    assert res.status_code == 200, res.text
    second = res.json()
    assert second["dispatch"] != d1 and second["ordinal"] == 2 and second["run_revision"] == 3
    assert second["current_stunt_id"] == pilot["ids"][0]
    assert await db_pool.fetchval(
        "SELECT closed_at IS NOT NULL FROM dispatches WHERE dispatch_id=$1", UUID(d1),
    )
    assert await db_pool.fetchval(
        "SELECT count(*) FROM dispatch_members WHERE dispatch_id=$1 AND ended_at IS NULL", UUID(d1),
    ) == 0
    assert await db_pool.fetchval(
        "SELECT count(*) FROM dispatch_members WHERE dispatch_id=$1 AND ended_at IS NULL",
        UUID(second["dispatch"]),
    ) == 2

    # Re-sending the same target recovers the existing dispatch without resetting readiness.
    await db_pool.execute("""
        UPDATE dispatch_members SET ready=true, ready_source='self', ready_by=1, revision=1
        WHERE dispatch_id=$1 AND seat_col=0
    """, UUID(second["dispatch"]))
    qrev = await _queue_rev(db_pool, eid)
    replay_same = client.post(f"{pilot["base"]}/live/advance", headers=pilot["h"], json={
        "action": "goto", "stunt_id": pilot["ids"][0], "target": pilot["ids"][0],
        "request_id": str(uuid4()), "expected_dispatch": second["dispatch"],
        "expected_seq": (await db_pool.fetchval("SELECT live_seq FROM events WHERE id=$1", eid)),
        "queue_rev": qrev, "release": str(pilot["release"]),
    })
    assert replay_same.status_code == 200 and replay_same.json()["replayed"] is True
    assert replay_same.json()["dispatch"] == second["dispatch"]
    assert await db_pool.fetchval(
        "SELECT count(*) FROM dispatch_members WHERE dispatch_id=$1 AND ready", UUID(second["dispatch"]),
    ) == 1

    # Target outside the published queue is rejected.
    assert client.post(f"{pilot['base']}/live/advance", headers=pilot["h"], json={
        "action": "goto", "stunt_id": 999999, "target": 999999,
        "request_id": str(uuid4()), "expected_dispatch": second["dispatch"],
        "expected_seq": (await db_pool.fetchval("SELECT live_seq FROM events WHERE id=$1", eid)),
        "queue_rev": qrev, "release": str(pilot["release"]),
    }).status_code == 400

    # Explicit restart on the same cue creates a fresh dispatch with ready=false everywhere.
    restarted = client.post(f"{pilot["base"]}/live/advance", headers=pilot["h"], json={
        "action": "goto", "stunt_id": pilot["ids"][0], "target": pilot["ids"][0],
        "restart": True, "request_id": str(uuid4()),
        "expected_dispatch": second["dispatch"],
        "expected_seq": (await db_pool.fetchval("SELECT live_seq FROM events WHERE id=$1", eid)),
        "queue_rev": qrev, "release": str(pilot["release"]),
    })
    assert restarted.status_code == 200, restarted.text
    third = restarted.json()
    assert third["ordinal"] == 3 and third["dispatch"] != second["dispatch"]
    assert await db_pool.fetchval(
        "SELECT count(*) FROM dispatch_members WHERE dispatch_id=$1 AND ready",
        UUID(third["dispatch"]),
    ) == 0


async def test_advance_concurrent_cas_single_winner(db_pool, pilot, admin):
    eid = pilot["eid"]
    live = await live_service.get_live_state_for_control(db_pool, admin["id"], eid)
    qrev = await db_pool.fetchval("SELECT field_queue_revision FROM events WHERE id=$1", eid)
    kwargs = dict(
        action="goto", stunt_id=pilot["ids"][1], target=pilot["ids"][1],
        expected_dispatch=None, expected_dispatch_provided=True,
        expected_seq=live["live_seq"], queue_rev=qrev,
        release_id=UUID(str(pilot["release"])),
    )
    results = await asyncio.gather(
        live_service.advance(db_pool, admin["id"], eid, request_id=uuid4(), **kwargs),
        live_service.advance(db_pool, admin["id"], eid, request_id=uuid4(), **kwargs),
        return_exceptions=True,
    )
    assert sum(isinstance(r, dict) for r in results) == 1
    assert sum(type(r).__name__ == "FieldAdvanceConflict" for r in results) == 1
    assert await db_pool.fetchval(
        "SELECT count(*) FROM dispatches WHERE event_id=$1 AND closed_at IS NULL", eid,
    ) == 1


async def test_ready_self_paper_exception_summary_and_members(
    client, db_pool, pilot, dispatch, admin, staff, student,
):
    eid = pilot["eid"]
    d = dispatch[0]["dispatch"]
    members = await db_pool.fetch(
        "SELECT assignment_id, seat_col FROM dispatch_members WHERE dispatch_id=$1"
        " AND ended_at IS NULL ORDER BY seat_col", UUID(d),
    )
    a0, a1 = str(members[0]["assignment_id"]), str(members[1]["assignment_id"])
    student2 = await _new_student(client, db_pool, "student2", "10002")
    h1, h2 = _headers(student), _headers(student2)

    self1 = client.get("/api/v1/viewer/events/sport69/field/self", headers=h1)
    assert self1.status_code == 200, self1.text
    body = self1.json()
    assert body["dispatch"] == d and body["assignment"] == a0
    assert body["ready"] is False and body["revision"] == 0 and body["closed"] is False

    k1 = str(uuid4())
    ready_body = {
        "dispatch": d, "assignment": a0, "release": str(pilot["release"]),
        "ready": True, "expected_revision": 0, "request_id": k1,
    }
    first = client.put("/api/v1/viewer/events/sport69/field/ready", headers=h1, json=ready_body)
    assert first.status_code == 200, first.text
    assert first.json() == {"ready": True, "revision": 1, "dispatch": d}
    # Same key + same body replays; same key + different body conflicts.
    assert client.put("/api/v1/viewer/events/sport69/field/ready", headers=h1, json=ready_body).json() == first.json()
    assert client.put(
        "/api/v1/viewer/events/sport69/field/ready", headers=h1,
        json={**ready_body, "ready": False},
    ).status_code == 409
    # Stale expected_revision conflicts even when the requested value equals current.
    stale = client.put("/api/v1/viewer/events/sport69/field/ready", headers=h1, json={
        **ready_body, "request_id": str(uuid4()),
    })
    assert stale.status_code == 409 and stale.json()["detail"]["current"]["revision"] == 1
    # Same value with the right revision is a no-op.
    noop = client.put("/api/v1/viewer/events/sport69/field/ready", headers=h1, json={
        **ready_body, "request_id": str(uuid4()), "expected_revision": 1,
    })
    assert noop.status_code == 200 and noop.json()["revision"] == 1

    # Another student cannot claim someone else's assignment or dispatch.
    foreign = client.put("/api/v1/viewer/events/sport69/field/ready", headers=h2, json={
        **ready_body, "request_id": str(uuid4()), "expected_revision": 1,
    })
    assert foreign.status_code == 409

    # Conductor snapshot: D=2, R=1, U=1. Conductor sees seats but no names.
    snap = client.get(f"{pilot['base']}/field/snapshot", headers=pilot["h"])
    assert snap.status_code == 200, snap.text
    assert snap.json()["required"] == 2 and snap.json()["ready"] == 1 and snap.json()["unready"] == 1
    assert snap.json()["rev"] >= 1
    listed = client.get(f"{pilot['base']}/field/members", headers=pilot["h"])
    assert listed.status_code == 200
    first_member = listed.json()["members"][0]
    # role permissions: admin/staff have roster.read event-wide, so names are visible
    assert first_member["student"] is not None and first_member["seat"]["seat_label"]
    assert "exception_reason" not in first_member
    staff_view = client.get(f"{pilot['base']}/field/members?limit=1", headers=_headers(staff))
    assert staff_view.status_code == 200, staff_view.text
    assert staff_view.json()["members"][0]["student"]["name"].startswith("นักเรียน")
    assert staff_view.json()["next_cursor"]
    page2 = client.get(
        f"{pilot['base']}/field/members?limit=1&cursor={staff_view.json()['next_cursor']}",
        headers=_headers(staff),
    )
    assert len(page2.json()["members"]) == 1 and page2.json()["next_cursor"] is None

    # Paper record for seat (0,1) by zone holder; out-of-zone seat denied.
    paper = client.put(f"{pilot['base']}/field/members/{a1}", headers=_headers(staff), json={
        "dispatch": d, "source": "paper", "ready": True,
        "expected_revision": 0, "request_id": str(uuid4()),
    })
    assert paper.status_code == 200, paper.text
    assert paper.json()["ready"] is True and paper.json()["revision"] == 1
    # Wrong dispatch id conflicts.
    assert client.put(f"{pilot['base']}/field/members/{a1}", headers=_headers(staff), json={
        "dispatch": str(uuid4()), "source": "paper", "ready": True,
        "expected_revision": 1, "request_id": str(uuid4()),
    }).status_code == 409

    # Exception removes the member from D (R + U = D invariant).
    exc = client.put(f"{pilot['base']}/field/members/{a0}", headers=_headers(staff), json={
        "dispatch": d, "source": "paper", "exception_reason": "ขาด lớp",
        "expected_revision": 1, "request_id": str(uuid4()),
    })
    assert exc.status_code == 200, exc.text
    assert exc.json()["required"] is False and exc.json()["revision"] == 2
    snap = client.get(f"{pilot['base']}/field/snapshot", headers=pilot["h"]).json()
    assert snap["required"] == 1 and snap["ready"] == 1 and snap["unready"] == 0
    assert snap["required"] == snap["ready"] + snap["unready"]
    # Student whose seat was exempted cannot re-assert ready.
    blocked = client.put("/api/v1/viewer/events/sport69/field/ready", headers=h1, json={
        **ready_body, "request_id": str(uuid4()), "expected_revision": 1,
    })
    assert blocked.status_code == 409
    # Withdraw via self for a required member works.
    paper2 = client.put(f"{pilot['base']}/field/members/{a1}", headers=_headers(staff), json={
        "dispatch": d, "source": "paper", "ready": False,
        "expected_revision": 1, "request_id": str(uuid4()),
    })
    assert paper2.status_code == 200 and paper2.json()["ready"] is False
    snap = client.get(f"{pilot['base']}/field/snapshot", headers=pilot["h"]).json()
    assert snap["required"] == 1 and snap["ready"] == 0 and snap["unready"] == 1

    # A student (no field permissions) cannot write paper records.
    assert client.put(f"{pilot['base']}/field/members/{a1}", headers=h1, json={
        "dispatch": d, "source": "paper", "ready": True,
        "expected_revision": 2, "request_id": str(uuid4()),
    }).status_code == 403


async def test_roster_change_mid_run_creates_new_generation_and_resets_ready(
    client, db_pool, pilot, dispatch, admin, staff,
):
    eid = pilot["eid"]
    d = dispatch[0]["dispatch"]
    version = await db_pool.fetchval("SELECT version FROM events WHERE id=$1", eid)
    # Mark seat (0,0) ready first.
    await db_pool.execute("""
        UPDATE dispatch_members SET ready=true, ready_source='paper', ready_by=$2, revision=1
        WHERE dispatch_id=$1 AND seat_col=0
    """, UUID(d), staff["id"])
    old_rows = await db_pool.fetch("""
        SELECT a.assignment_id, a.generation, a.roster_id, a.subject_key
        FROM assignments a WHERE a.event_id=$1 AND a.valid_to IS NULL ORDER BY a.col_index
    """, eid)
    # Subject changes on the same roster row (same-seat replacement): new generation.
    res = client.patch(f"/api/v1/rosters/{old_rows[0]['roster_id']}", headers=pilot["h"], json={
        "student_code": "10003", "student_name": "นักเรียน สาม",
    })
    assert res.status_code == 200, res.text
    old_aid = old_rows[0]["assignment_id"]
    assert await db_pool.fetchval(
        "SELECT valid_to IS NOT NULL FROM assignments WHERE assignment_id=$1", old_aid,
    )
    new_a = await db_pool.fetchrow("""
        SELECT assignment_id, generation FROM assignments
        WHERE event_id=$1 AND roster_id=$2 AND valid_to IS NULL
    """, eid, old_rows[0]["roster_id"])
    assert new_a["generation"] == 2 and new_a["assignment_id"] != old_aid
    # Current dispatch: old member ended, new member ready=false revision=0.
    assert await db_pool.fetchval(
        "SELECT ended_at IS NOT NULL FROM dispatch_members WHERE dispatch_id=$1 AND assignment_id=$2",
        UUID(d), old_aid,
    )
    new_m = await db_pool.fetchrow("""
        SELECT ready, revision, subject_key FROM dispatch_members
        WHERE dispatch_id=$1 AND assignment_id=$2 AND ended_at IS NULL
    """, UUID(d), new_a["assignment_id"])
    assert new_m["ready"] is False and new_m["revision"] == 0 and new_m["subject_key"] == "sc:10003"
    snap = client.get(f"{pilot['base']}/field/snapshot", headers=pilot["h"]).json()
    assert snap["required"] == 2 and snap["ready"] == 0 and snap["unready"] == 2

    # Unassign removes member from D; re-adding creates a fresh member ready=false.
    cur = client.get(f"{pilot['base']}/field/members?state=unready", headers=pilot["h"])
    assert cur.status_code == 200 and len(cur.json()["members"]) == 2
    version = await db_pool.fetchval("SELECT version FROM events WHERE id=$1", eid)
    un = client.delete(
        f"{pilot['base']}/stands/{pilot['sid']}/seats/0/1"
        f"?expected_version={version}&expected_occupant_roster_id={old_rows[1]['roster_id']}",
        headers=pilot["h"],
    )
    assert un.status_code == 200, un.text
    snap = client.get(f"{pilot['base']}/field/snapshot", headers=pilot["h"]).json()
    assert snap["required"] == 1 and snap["unready"] == 1
    version = await db_pool.fetchval("SELECT version FROM events WHERE id=$1", eid)
    added = client.post(f"{pilot['base']}/rosters", headers=pilot["h"], json={
        "stand_id": pilot["sid"], "row_index": 0, "col_index": 1,
        "student_name": "นักเรียน สี่", "student_code": "10004",
    })
    assert added.status_code == 200, added.text
    new_member = await db_pool.fetchrow("""
        SELECT dm.ready, dm.revision, a.generation
        FROM dispatch_members dm JOIN assignments a ON a.assignment_id=dm.assignment_id
        WHERE dm.dispatch_id=$1 AND dm.subject_key='sc:10004' AND dm.ended_at IS NULL
    """, UUID(d))
    assert new_member is not None and new_member["generation"] == 1
    assert new_member["ready"] is False and new_member["revision"] == 0
    snap = client.get(f"{pilot['base']}/field/snapshot", headers=pilot["h"]).json()
    assert snap["required"] == 2 and snap["unready"] == 2


async def test_streams_viewer_snapshot_own_changed_and_staff_summary(
    client, db_pool, pilot, dispatch, admin, student, test_db_url,
):
    from main import app
    from tests.test_live import _Sse

    eid = pilot["eid"]
    d = dispatch[0]["dispatch"]
    members = await db_pool.fetch(
        "SELECT assignment_id FROM dispatch_members WHERE dispatch_id=$1 ORDER BY seat_col", UUID(d),
    )
    a0 = str(members[0]["assignment_id"])
    prev = getattr(app.state, "db_pool", None)
    app.state.db_pool = await asyncpg_pool(test_db_url)
    try:
        # Viewer live snapshot carries optional pilot context (no stunt_ids).
        sse = _Sse("/api/v1/viewer/events/sport69/live", auth=student["token"])
        viewer_task = asyncio.ensure_future(app(sse.scope, sse.receive, sse.send))
        try:
            start = await asyncio.wait_for(sse.messages.get(), timeout=5)
            assert start["type"] == "http.response.start" and start["status"] == 200
            body = await asyncio.wait_for(sse.messages.get(), timeout=5)
            text = body.get("body", b"").decode()
            assert "event: snapshot" in text
            data = json.loads(text.split("data: ", 1)[1])
            assert data["run"] == pilot["run"]["run_id"]
            assert data["dispatch"] == d and data["ordinal"] == 1
            assert data["run_revision"] == 2 and data["release"] == str(pilot["release"])
            assert "stunt_ids" not in data

            # Staff field stream: initial snapshot, then ready.summary after a ready write.
            staff_sse = _Sse(f"/api/v1/events/{eid}/field/stream", auth=admin["token"])
            staff_task = asyncio.ensure_future(app(staff_sse.scope, staff_sse.receive, staff_sse.send))
            try:
                s_start = await asyncio.wait_for(staff_sse.messages.get(), timeout=5)
                assert s_start["type"] == "http.response.start" and s_start["status"] == 200
                s_body = (await asyncio.wait_for(staff_sse.messages.get(), timeout=5)).get("body", b"").decode()
                assert "event: snapshot" in s_body
                s_snap = json.loads(s_body.split("data: ", 1)[1])
                assert s_snap["required"] == 2 and s_snap["ready"] == 0

                # Student ready write (same event loop as the streams) triggers own.changed.
                result = await field_ready_service.put_self(
                    db_pool, student["id"], "sport69",
                    dispatch_id=UUID(d), assignment_id=UUID(a0),
                    release_id=UUID(str(pilot["release"])), ready=True,
                    expected_revision=0, request_id=uuid4(),
                )
                assert result["ready"] is True and result["revision"] == 1

                own = await _read_until(sse.messages, "event: own.changed", timeout=5)
                own_data = json.loads(own.split("data: ", 1)[1])
                assert own_data["dispatch"] == d and own_data["ready"] is True
                assert "subject_key" not in own_data
                summary = await _read_until(staff_sse.messages, "event: ready.summary", timeout=5)
                summ = json.loads(summary.split("data: ", 1)[1])
                assert summ["dispatch"] == d and summ["required"] == 2 and summ["ready"] == 1
                assert summ["unready"] == 1 and summ["rev"] >= 1
                # Losing the role permission closes the next flush attempt.
                await db_pool.execute("UPDATE users SET role='student' WHERE id=$1", admin["id"])
                from core import field_stream
                await field_stream.publish_dirty(eid)
                denied = await _read_until(staff_sse.messages, "event: denied", timeout=5)
                assert '"forbidden"' in denied
                await db_pool.execute("UPDATE users SET role='admin' WHERE id=$1", admin["id"])
            finally:
                staff_sse.disconnect()
                await asyncio.wait_for(staff_task, timeout=5)
        finally:
            sse.disconnect()
            await asyncio.wait_for(viewer_task, timeout=5)
    finally:
        pool = app.state.db_pool
        app.state.db_pool = prev
        await pool.close()


async def asyncpg_pool(url):
    return await asyncpg.create_pool(url)


async def _read_until(queue, needle: str, timeout: float = 5.0) -> str:
    deadline = time.monotonic() + timeout
    collected = ""
    while time.monotonic() < deadline:
        msg = await asyncio.wait_for(queue.get(), timeout=max(0.1, deadline - time.monotonic()))
        if msg["type"] != "http.response.body":
            continue
        text = msg.get("body", b"").decode()
        collected += text
        if needle in collected:
            idx = collected.find(needle)
            return collected[idx:]
    raise AssertionError(f"did not receive {needle}: {collected!r}")


async def test_reserve_swap_import_and_assign_move_reconcile(
    client, db_pool, pilot, dispatch, admin, monkeypatch,
):
    from core.config import settings
    from services import pirivoice_client, positions_service

    eid = pilot["eid"]
    sid = pilot["sid"]
    d = dispatch[0]["dispatch"]

    # Import adds a roster row: new assignment generation 1 + active member ready=false.
    csv_content = "row_index,col_index,student_code,student_name\n0,2,10006,นักเรียน หก\n"
    imported = client.post(
        f"{pilot['base']}/rosters/import", headers=pilot["h"],
        data={"stand_id": str(sid)},
        files={"file": ("r.csv", csv_content.encode(), "text/csv")},
    )
    assert imported.status_code == 200 and imported.json()["inserted"] == 1, imported.text
    imp_a = await db_pool.fetchrow("""
        SELECT assignment_id, generation FROM assignments
        WHERE event_id=$1 AND subject_key='sc:10006' AND valid_to IS NULL
    """, eid)
    assert imp_a["generation"] == 1
    imp_m = await db_pool.fetchrow("""
        SELECT ready, revision FROM dispatch_members
        WHERE dispatch_id=$1 AND assignment_id=$2 AND ended_at IS NULL
    """, UUID(d), imp_a["assignment_id"])
    assert imp_m is not None and imp_m["ready"] is False and imp_m["revision"] == 0

    # Reserve swap on the same roster id: old generation closes, new member starts unready.
    roster_id = pilot["rosters"][0]["id"]
    await db_pool.execute(
        "UPDATE seat_rosters SET pirivoice_user_id=555001 WHERE id=$1", roster_id,
    )
    reserve_pos = await db_pool.fetchval(
        "SELECT id FROM positions WHERE system_key='reserve' AND deleted_at IS NULL",
    )
    await db_pool.execute("""
        INSERT INTO position_assignments
            (event_id, position_id, pirivoice_user_id, student_code, student_name)
        VALUES ($1,$2,555002,'99999','นักเรียน สำรอง')
    """, eid, reserve_pos)
    await positions_service.swap_reserve_seated(db_pool, admin["id"], eid, 555001, 555002)
    gens = await db_pool.fetch("""
        SELECT assignment_id, generation, subject_key, valid_to FROM assignments
        WHERE event_id=$1 AND roster_id=$2 ORDER BY generation
    """, eid, roster_id)
    assert len(gens) == 2
    assert gens[0]["valid_to"] is not None and gens[1]["generation"] == 2
    assert gens[1]["subject_key"] == "pv:555002" and gens[1]["valid_to"] is None
    old_member = await db_pool.fetchrow(
        "SELECT ended_at FROM dispatch_members WHERE dispatch_id=$1 AND assignment_id=$2",
        UUID(d), gens[0]["assignment_id"],
    )
    assert old_member["ended_at"] is not None
    new_member = await db_pool.fetchrow("""
        SELECT ready, revision, subject_key FROM dispatch_members
        WHERE dispatch_id=$1 AND assignment_id=$2 AND ended_at IS NULL
    """, UUID(d), gens[1]["assignment_id"])
    assert new_member["ready"] is False and new_member["revision"] == 0
    assert new_member["subject_key"] == "pv:555002"
    assert await db_pool.fetchval("""
        SELECT count(*) FROM field_changes
        WHERE event_id=$1 AND reason='reserve_swap' AND entity IN ('assignment','dispatch_member')
    """, eid) >= 3

    # API assign (reject) -> move on a pilot event reconciles assignments/members atomically.
    monkeypatch.setattr(settings, "SSO_INTERNAL_SECRET", "secret")
    monkeypatch.setattr(settings, "PIRIVOICE_INTERNAL_BASE_URL", "http://pirivoice.test")

    async def _fake(pvid):
        return {"pirivoice_user_id": pvid, "username": f"pv_{pvid}", "student_id": str(pvid),
                "full_name": f"ชื่อ {pvid}", "classroom": "ม.6/1"}

    monkeypatch.setattr(pirivoice_client.client, "get_user", _fake)
    seats = f"{pilot['base']}/stands/{sid}/seats"
    created = client.put(f"{seats}/1/0", headers=pilot["h"], json={"pirivoice_user_id": 3001})
    assert created.status_code == 200, created.text
    a_old = await db_pool.fetchrow("""
        SELECT assignment_id FROM assignments
        WHERE event_id=$1 AND subject_key='pv:3001' AND valid_to IS NULL
    """, eid)
    assert a_old is not None
    assert await db_pool.fetchval("""
        SELECT count(*) FROM dispatch_members
        WHERE dispatch_id=$1 AND assignment_id=$2 AND ended_at IS NULL
    """, UUID(d), a_old["assignment_id"]) == 1

    version = await db_pool.fetchval("SELECT version FROM events WHERE id=$1", eid)
    moved = client.put(f"{seats}/1/1", headers=pilot["h"], json={
        "pirivoice_user_id": 3001, "conflict_mode": "move",
        "expected_occupant_roster_id": None, "expected_version": version,
    })
    assert moved.status_code == 200, moved.text
    assert await db_pool.fetchval(
        "SELECT valid_to IS NOT NULL FROM assignments WHERE assignment_id=$1", a_old["assignment_id"],
    )
    a_new = await db_pool.fetchrow("""
        SELECT assignment_id, col_index FROM assignments
        WHERE event_id=$1 AND subject_key='pv:3001' AND valid_to IS NULL
    """, eid)
    assert a_new["col_index"] == 1
    assert await db_pool.fetchval("""
        SELECT ended_at IS NOT NULL FROM dispatch_members
        WHERE dispatch_id=$1 AND assignment_id=$2
    """, UUID(d), a_old["assignment_id"])
    assert await db_pool.fetchval("""
        SELECT count(*) FROM dispatch_members
        WHERE dispatch_id=$1 AND assignment_id=$2 AND ended_at IS NULL
    """, UUID(d), a_new["assignment_id"]) == 1


async def test_ready_rollback_closed_snapshot_and_replay_after_close(
    client, db_pool, pilot, dispatch, admin, student, monkeypatch,
):
    from services import field_ready_service as frs

    eid = pilot["eid"]
    d = dispatch[0]["dispatch"]
    body = dispatch[1]
    a0 = await db_pool.fetchval(
        "SELECT assignment_id FROM dispatch_members WHERE dispatch_id=$1 AND seat_col=0",
        UUID(d),
    )

    async def fail_audit(*args, **kwargs):
        raise RuntimeError("synthetic audit failure")

    with monkeypatch.context() as patch:
        patch.setattr(frs.AuditLogger, "log", fail_audit)
        with pytest.raises(RuntimeError, match="synthetic audit failure"):
            await frs.put_self(
                db_pool, student["id"], "sport69",
                dispatch_id=UUID(d), assignment_id=a0,
                release_id=UUID(str(pilot["release"])), ready=True,
                expected_revision=0, request_id=uuid4(),
            )
    member = await db_pool.fetchrow(
        "SELECT ready, revision FROM dispatch_members WHERE dispatch_id=$1 AND assignment_id=$2",
        UUID(d), a0,
    )
    assert member["ready"] is False and member["revision"] == 0
    assert await db_pool.fetchval(
        "SELECT count(*) FROM field_requests WHERE operation='ready_self'",
    ) == 0
    assert await db_pool.fetchval(
        "SELECT count(*) FROM field_changes WHERE entity='dispatch_member'", ) == 0

    ok = await frs.put_self(
        db_pool, student["id"], "sport69",
        dispatch_id=UUID(d), assignment_id=a0,
        release_id=UUID(str(pilot["release"])), ready=True,
        expected_revision=0, request_id=uuid4(),
    )
    assert ok["revision"] == 1

    # End the run: dispatch closes, historical counts remain readable via ?run=, viewer receives closed.
    qrev = await _queue_rev(db_pool, eid)
    ended = client.patch(f"{pilot['base']}/field/runs/{pilot['run']['run_id']}", headers=pilot["h"], json={
        "action": "end", "request_id": str(uuid4()), "expected_revision": 1,
        "release_id": str(pilot["release"]), "queue_revision": qrev,
    })
    assert ended.status_code == 200, ended.text
    assert await db_pool.fetchval(
        "SELECT closed_at IS NOT NULL FROM dispatches WHERE dispatch_id=$1", UUID(d),
    )
    snap = client.get(
        f"{pilot['base']}/field/snapshot?run={pilot['run']['run_id']}", headers=pilot["h"],
    )
    assert snap.status_code == 200, snap.text
    assert snap.json()["state"] == "closed"
    assert snap.json()["required"] == 2 and snap.json()["ready"] == 1 and snap.json()["unready"] == 1
    current = client.get(f"{pilot['base']}/field/snapshot", headers=pilot["h"]).json()
    assert current["state"] == "closed" and current["dispatch"] is None
    assert current["required"] is None and current["ready"] is None

    self_after = client.get("/api/v1/viewer/events/sport69/field/self", headers=_headers(student))
    assert self_after.status_code == 200
    assert self_after.json()["closed"] is True and self_after.json()["dispatch"] is None
    stale = client.put("/api/v1/viewer/events/sport69/field/ready", headers=_headers(student), json={
        "dispatch": d, "assignment": str(a0), "release": str(pilot["release"]),
        "ready": False, "expected_revision": 1, "request_id": str(uuid4()),
    })
    assert stale.status_code == 409

    # The committed advance request still replays its stored result after the run closed.
    replay = client.post(f"{pilot['base']}/live/advance", headers=pilot["h"], json=body)
    assert replay.status_code == 200 and replay.json()["dispatch"] == d


async def test_viewer_sse_reconnect_reads_new_dispatch_snapshot(
    client, db_pool, pilot, dispatch, admin, student, test_db_url,
):
    from main import app
    from tests.test_live import _Sse

    eid = pilot["eid"]
    first = dispatch[0]
    live = client.get(f"{pilot['base']}/live", headers=pilot["h"]).json()
    qrev = await _queue_rev(db_pool, eid)
    # Advance again (goto the other stunt) so the dispatch/run_revision changes.
    other = pilot["ids"][0] if first["current_stunt_id"] == pilot["ids"][1] else pilot["ids"][1]
    res = client.post(f"{pilot['base']}/live/advance", headers=pilot["h"], json={
        "action": "goto", "stunt_id": other, "target": other,
        "request_id": str(uuid4()), "expected_dispatch": first["dispatch"],
        "expected_seq": live["live_seq"], "queue_rev": qrev,
        "release": str(pilot["release"]),
    })
    assert res.status_code == 200, res.text
    second = res.json()
    assert second["ordinal"] == 2 and second["run_revision"] == 3

    prev = getattr(app.state, "db_pool", None)
    app.state.db_pool = await asyncpg.create_pool(test_db_url)
    try:
        # First connection receives snapshot, then disconnects (simulates mobile reload).
        sse1 = _Sse("/api/v1/viewer/events/sport69/live", auth=student["token"])
        t1 = asyncio.ensure_future(app(sse1.scope, sse1.receive, sse1.send))
        try:
            await asyncio.wait_for(sse1.messages.get(), timeout=5)
            body1 = (await asyncio.wait_for(sse1.messages.get(), timeout=5)).get("body", b"").decode()
            snap1 = json.loads(body1.split("data: ", 1)[1])
            assert snap1["dispatch"] == second["dispatch"]
        finally:
            sse1.disconnect()
            await asyncio.wait_for(t1, timeout=5)

        # Reconnect: snapshot is authoritative for the latest dispatch + seq.
        sse2 = _Sse("/api/v1/viewer/events/sport69/live", auth=student["token"])
        t2 = asyncio.ensure_future(app(sse2.scope, sse2.receive, sse2.send))
        try:
            await asyncio.wait_for(sse2.messages.get(), timeout=5)
            body2 = (await asyncio.wait_for(sse2.messages.get(), timeout=5)).get("body", b"").decode()
            snap2 = json.loads(body2.split("data: ", 1)[1])
            assert snap2["dispatch"] == second["dispatch"]
            assert snap2["ordinal"] == 2 and snap2["run_revision"] == 3
            assert snap2["live_seq"] == second["live_seq"]
            assert "stunt_ids" not in snap2
        finally:
            sse2.disconnect()
            await asyncio.wait_for(t2, timeout=5)
    finally:
        pool = app.state.db_pool
        app.state.db_pool = prev
        await pool.close()


async def test_assign_swap_api_reconciles_both_members(
    client, db_pool, pilot, dispatch, admin, monkeypatch,
):
    from core.config import settings
    from services import pirivoice_client

    eid = pilot["eid"]
    sid = pilot["sid"]
    d = dispatch[0]["dispatch"]
    monkeypatch.setattr(settings, "SSO_INTERNAL_SECRET", "secret")
    monkeypatch.setattr(settings, "PIRIVOICE_INTERNAL_BASE_URL", "http://pirivoice.test")

    async def _fake(pvid):
        return {"pirivoice_user_id": pvid, "username": f"pv_{pvid}", "student_id": str(pvid),
                "full_name": f"ชื่อ {pvid}", "classroom": "ม.6/1"}

    monkeypatch.setattr(pirivoice_client.client, "get_user", _fake)
    seats = f"{pilot['base']}/stands/{sid}/seats"
    assert client.put(f"{seats}/1/0", headers=pilot["h"], json={"pirivoice_user_id": 4001}).status_code == 200
    assert client.put(f"{seats}/1/1", headers=pilot["h"], json={"pirivoice_user_id": 4002}).status_code == 200
    before = await db_pool.fetch("""
        SELECT assignment_id, subject_key, col_index FROM assignments
        WHERE event_id=$1 AND valid_to IS NULL AND subject_key IN ('pv:4001','pv:4002')
        ORDER BY col_index
    """, eid)
    assert len(before) == 2
    seat_rows = await db_pool.fetch("""
        SELECT id, row_index, col_index, pirivoice_user_id, student_code
        FROM seat_rosters WHERE event_id=$1 AND stand_id=$2 AND deleted_at IS NULL
        ORDER BY row_index, col_index
    """, eid, sid)
    assert len(seat_rows) == 4, seat_rows
    occupant = next(
        r["id"] for r in seat_rows if r["row_index"] == 1 and r["col_index"] == 1
    )
    version = await db_pool.fetchval("SELECT version FROM events WHERE id=$1", eid)
    swapped = client.put(f"{seats}/1/1", headers=pilot["h"], json={
        "pirivoice_user_id": 4001, "conflict_mode": "swap",
        "expected_occupant_roster_id": occupant, "expected_version": version,
    })
    assert swapped.status_code == 200, swapped.text
    after = await db_pool.fetch("""
        SELECT assignment_id, subject_key, col_index, roster_id FROM assignments
        WHERE event_id=$1 AND valid_to IS NULL AND subject_key IN ('pv:4001','pv:4002')
        ORDER BY subject_key
    """, eid)
    assert len(after) == 2
    # Both old assignments closed and both people sit at the opposite columns.
    assert all(a["assignment_id"] not in {b["assignment_id"] for b in before} for a in after)
    cols = {a["subject_key"]: a["col_index"] for a in after}
    assert cols == {"pv:4001": 1, "pv:4002": 0}
    for a in after:
        m = await db_pool.fetchrow("""
            SELECT ready, revision, ended_at FROM dispatch_members
            WHERE dispatch_id=$1 AND assignment_id=$2
        """, UUID(d), a["assignment_id"])
        assert m is not None and m["ended_at"] is None and m["ready"] is False and m["revision"] == 0
    assert await db_pool.fetchval("""
        SELECT count(*) FROM dispatch_members dm
        JOIN assignments a ON a.assignment_id=dm.assignment_id
        WHERE dm.dispatch_id=$1 AND dm.ended_at IS NULL
          AND a.subject_key IN ('pv:4001','pv:4002')
    """, UUID(d)) == 2


async def test_drift_fails_closed_and_viewer_lock_is_403(
    client, db_pool, pilot, dispatch, admin, student,
):
    eid = pilot["eid"]
    d = dispatch[0]["dispatch"]
    a0 = await db_pool.fetchval(
        "SELECT assignment_id FROM dispatch_members WHERE dispatch_id=$1 AND seat_col=0",
        UUID(d),
    )
    # Viewer kill switch: field/self is 403 (not 500 from auditing in a read-only transaction).
    await db_pool.execute("UPDATE events SET viewer_locked=true WHERE id=$1", eid)
    locked = client.get("/api/v1/viewer/events/sport69/field/self", headers=_headers(student))
    assert locked.status_code == 403
    await db_pool.execute("UPDATE events SET viewer_locked=false WHERE id=$1", eid)

    # Drift between events and the open field_runs row makes snapshots/writes fail closed.
    await db_pool.execute("UPDATE field_runs SET queue_revision=99 WHERE event_id=$1", eid)
    snap = client.get(f"{pilot['base']}/field/snapshot", headers=pilot["h"])
    assert snap.status_code == 200 and snap.json()["state"] == "unknown"
    assert snap.json()["required"] is None and snap.json()["dispatch"] is None
    self_view = client.get("/api/v1/viewer/events/sport69/field/self", headers=_headers(student))
    assert self_view.status_code == 200
    assert self_view.json()["closed"] is True and self_view.json()["dispatch"] is None
    deny = client.put("/api/v1/viewer/events/sport69/field/ready", headers=_headers(student), json={
        "dispatch": d, "assignment": str(a0), "release": str(pilot["release"]),
        "ready": True, "expected_revision": 0, "request_id": str(uuid4()),
    })
    assert deny.status_code == 409
    member = await db_pool.fetchrow(
        "SELECT ready, revision FROM dispatch_members WHERE dispatch_id=$1 AND assignment_id=$2",
        UUID(d), a0,
    )
    assert member["ready"] is False and member["revision"] == 0


async def test_collect_gate_closes_ready_intake(client, db_pool, pilot, dispatch, admin, staff, student):
    eid = pilot["eid"]
    base = pilot["base"]
    h = pilot["h"]
    d = dispatch[0]["dispatch"]
    run_id = pilot["run"]["run_id"]
    a0 = str((await db_pool.fetch(
        "SELECT assignment_id FROM dispatch_members WHERE dispatch_id=$1 AND ended_at IS NULL"
        " ORDER BY seat_col", UUID(d),
    ))[0]["assignment_id"])
    h1 = _headers(student)

    cfg = {
        "action": "configure", "collect": False, "help": False,
        "request_id": str(uuid4()), "expected_revision": 1,
        "release_id": str(pilot["release"]), "queue_revision": await _queue_rev(db_pool, eid),
    }
    res = client.patch(f"{base}/field/runs/{run_id}", headers=h, json=cfg)
    assert res.status_code == 200, res.text
    assert res.json()["collect"] is False

    self1 = client.get("/api/v1/viewer/events/sport69/field/self", headers=h1)
    assert self1.status_code == 200 and self1.json()["collect"] is False

    ready_body = {
        "dispatch": d, "assignment": a0, "release": str(pilot["release"]),
        "ready": True, "expected_revision": 0, "request_id": str(uuid4()),
    }
    assert client.put("/api/v1/viewer/events/sport69/field/ready", headers=h1,
                      json=ready_body).status_code == 409
    assert client.put(f"{base}/field/members/{a0}", headers=_headers(staff), json={
        "dispatch": d, "source": "paper", "ready": True,
        "expected_revision": 0, "request_id": str(uuid4()),
    }).status_code == 409

    snap = client.get(f"{base}/field/snapshot", headers=h).json()
    assert snap["collect"] is False
    assert snap["required"] is None and snap["ready"] is None and snap["unready"] is None

    # Reopen intake; ready works again.
    assert client.patch(f"{base}/field/runs/{run_id}", headers=h, json={
        **cfg, "collect": True, "request_id": str(uuid4()), "expected_revision": 2,
    }).status_code == 200
    assert client.put("/api/v1/viewer/events/sport69/field/ready", headers=h1, json={
        **ready_body, "request_id": str(uuid4()),
    }).status_code == 200


async def test_field_map_seat_projection(pilot, client, dispatch, admin, staff, student):
    """GET /field/map คืน per-seat แบบไม่มีชื่อ/รหัส ตาม scope ของผู้เรียก (conductor/zone)."""
    base = pilot["base"]

    # Conductor อ่านผังเต็มงาน — 2 ที่นั่ง, field ชี้ครบ, ไม่มีชื่อ/รหัส
    r = client.get(f"{base}/field/map", headers=_headers(admin))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["state"] == "open" and body["dispatch"] is not None
    assert body["ordinal"] == 1 and body["collect"] is True
    seats = body["seats"]
    assert len(seats) == 2
    for s in seats:
        assert set(s) == {"stand_id", "row", "col", "required", "ready", "exception", "has_issue"}
        assert s["required"] is True and s["ready"] is False
        assert s["exception"] is None and s["has_issue"] is False

    # staff (field.read โซน North) เห็นชุดเดียวกัน (โซนครอบ 2 ที่นั่งพอดี)
    r2 = client.get(f"{base}/field/map", headers=_headers(staff))
    assert r2.status_code == 200, r2.text
    assert len(r2.json()["seats"]) == 2

    # student ไม่มี field scope → 403
    assert client.get(f"{base}/field/map", headers=_headers(student)).status_code == 403


async def test_substitute_ready_does_not_inherit_owner_readiness(
    pilot, dispatch, client, db_pool, admin, student, monkeypatch,
):
    """Temporary substitute operates the covered dispatch member as themselves.

    The owner is paused (403 SEAT_SUBSTITUTED), the substitute sees ready=false
    even though the owner confirmed ready, and their confirmation is stored with
    ready_by = substitute user id. Cancelling the coverage restores the owner.
    """
    eid, base, sid = pilot["eid"], pilot["base"], pilot["sid"]
    # Reserve identity linked to a real login user (matched by pirivoice id).
    pvid = 710001
    sub_uid = await db_pool.fetchval(
        "INSERT INTO users(username, display_name, role, pirivoice_user_id, student_code)"
        " VALUES('sub_ready','ผู้แทน หนึ่ง','student',$1,'71001') RETURNING id",
        pvid,
    )
    sub_token = await _token(client, sub_uid)
    sub = {"id": sub_uid, "token": sub_token}
    pid = await db_pool.fetchval(
        "SELECT id FROM positions WHERE system_key='reserve' AND deleted_at IS NULL"
    )
    await db_pool.execute(
        "INSERT INTO position_assignments(event_id, position_id, pirivoice_user_id,"
        " student_code, student_name, classroom) VALUES($1,$2,$3,'71001','ผู้แทน หนึ่ง','ม.4/1')",
        eid, pid, pvid,
    )

    # Owner confirms ready before any substitution.
    own = client.get("/api/v1/viewer/events/sport69/field/self", headers=_headers(student))
    assert own.status_code == 200, own.text
    own_state = own.json()
    assert own_state["ready"] is False and own_state["revision"] == 0
    ready_body = {
        "dispatch": own_state["dispatch"], "assignment": own_state["assignment"],
        "release": own_state["release"], "ready": True,
        "expected_revision": own_state["revision"], "request_id": str(uuid4()),
    }
    res = client.put("/api/v1/viewer/events/sport69/field/ready",
                     headers=_headers(student), json=ready_body)
    assert res.status_code == 200, res.text
    assert res.json()["ready"] is True and res.json()["revision"] == 1

    # Build and run the check-in round up to assigning the reserve.
    from services import pirivoice_client

    async def fake_get_grade(level):
        return {"level": level, "rooms": [
            {"room_code": f"{level}/{room}", "students": []} for room in range(1, 12)
        ]}

    monkeypatch.setattr(pirivoice_client.client, "get_grade", fake_get_grade)
    h = pilot["h"]
    created = client.post(f"{base}/checkin/rounds", json={"name": "รอบทดสอบผู้แทน"}, headers=h)
    assert created.status_code == 201, created.text
    rid = created.json()["id"]
    detail = client.get(f"{base}/checkin/rounds/{rid}", headers=h).json()
    assert client.post(f"{base}/checkin/rounds/{rid}/open", headers=h).status_code == 200
    for person in detail["people"]:
        res = client.post(
            f"{base}/checkin/rounds/{rid}/results/room",
            json={"person_key": person["key"], "status": "present", "activity": None,
                  "expected_revision": 0, "request_id": str(uuid4())},
            headers=h,
        )
        assert res.status_code == 200, res.text
    for room in {p["room"] for p in detail["people"]}:
        res = client.post(
            f"{base}/checkin/rounds/{rid}/submissions",
            json={"kind": "room", "scope_key": room, "action": "submit",
                  "request_id": str(uuid4())},
            headers=h,
        )
        assert res.status_code == 200, res.text
    assert client.post(f"{base}/checkin/rounds/{rid}/release", headers=h).status_code == 200
    seats = sorted(detail["seats"], key=lambda s: s["col_index"])
    target = seats[0]  # owner = student (code 10001, col 0)
    for seat in seats:
        result = "missing" if seat["key"] == target["key"] else "found"
        res = client.post(
            f"{base}/checkin/rounds/{rid}/results/seat",
            json={"seat_key": seat["key"], "result": result, "expected_revision": 0,
                  "request_id": str(uuid4())},
            headers=h,
        )
        assert res.status_code == 200, res.text
    for col in {s["col_index"] for s in seats}:
        res = client.post(
            f"{base}/checkin/rounds/{rid}/submissions",
            json={"kind": "row", "scope_key": f"{sid}:{col}", "action": "submit",
                  "request_id": str(uuid4())},
            headers=h,
        )
        assert res.status_code == 200, res.text
    detail = client.get(f"{base}/checkin/rounds/{rid}", headers=h).json()
    reserve = next(p for p in detail["people"] if p["is_reserve"])
    assigned = client.post(
        f"{base}/checkin/rounds/{rid}/coverages",
        json={"seat_key": target["key"], "substitute_key": reserve["key"],
              "expected_version": detail["round"]["version"], "request_id": str(uuid4())},
        headers=h,
    )
    assert assigned.status_code == 201, assigned.text
    cov_id = assigned.json()["id"]

    # Owner is paused for the covered position.
    paused = client.get("/api/v1/viewer/events/sport69/field/self", headers=_headers(student))
    assert paused.status_code == 403 and paused.json()["detail"] == "SEAT_SUBSTITUTED"

    # Substitute sees the covered position but not the owner's readiness.
    sub_self = client.get("/api/v1/viewer/events/sport69/field/self", headers=_headers(sub))
    assert sub_self.status_code == 200, sub_self.text
    sub_state = sub_self.json()
    assert sub_state["assignment"] == own_state["assignment"]
    assert sub_state["ready"] is False
    assert sub_state["revision"] == 1  # same member row, owner's ready masked
    sub_ready = client.put(
        "/api/v1/viewer/events/sport69/field/ready", headers=_headers(sub), json={
            "dispatch": sub_state["dispatch"], "assignment": sub_state["assignment"],
            "release": sub_state["release"], "ready": True,
            "expected_revision": sub_state["revision"], "request_id": str(uuid4()),
        },
    )
    assert sub_ready.status_code == 200, sub_ready.text
    assert sub_ready.json()["revision"] == 2
    row = await db_pool.fetchrow(
        "SELECT ready, ready_by FROM dispatch_members WHERE dispatch_id=$1 AND assignment_id=$2",
        UUID(sub_state["dispatch"]), UUID(sub_state["assignment"]),
    )
    assert row["ready"] is True and row["ready_by"] == sub_uid

    # The substitute may open a help case for the covered seat under their own
    # identity; the permanent owner's cases are not copied or shown to them.
    from core.config import settings
    monkeypatch.setattr(settings, "FIELD_HELP_MASTER_ENABLED", True)
    await db_pool.execute(
        "UPDATE field_runs SET help_enabled=TRUE WHERE event_id=$1 AND ended_at IS NULL", eid
    )
    case = client.post(
        "/api/v1/viewer/events/sport69/field/issues", headers=_headers(sub),
        json={"category": "other", "viewed_stunt": None, "request_id": str(uuid4())},
    )
    assert case.status_code in (200, 201), case.text
    case_id = case.json()["case"]
    c = await db_pool.fetchrow(
        "SELECT owner_id, recorded_by, seat_stand_id, seat_row, seat_col, live_dispatch"
        " FROM help_cases WHERE case_id=$1", UUID(case_id),
    )
    assert c["owner_id"] == sub_uid and c["recorded_by"] == sub_uid
    assert (c["seat_stand_id"], c["seat_row"], c["seat_col"]) == (
        sid, target["row_index"], target["col_index"],
    )
    assert str(c["live_dispatch"]) == str(sub_state["dispatch"])
    sub_cases = client.get(
        "/api/v1/viewer/events/sport69/field/issues", headers=_headers(sub)
    ).json()["cases"]
    assert [str(x["case"]) for x in sub_cases] == [case_id]

    # Cancelling coverage restores the owner and ends the substitute's control.
    res = client.post(
        f"{base}/checkin/rounds/{rid}/coverages/{cov_id}/transition",
        json={"action": "cancel", "expected_version": 1,
              "request_id": str(uuid4()), "reason": "คืนที่"},
        headers=h,
    )
    assert res.status_code == 200, res.text
    restored = client.get("/api/v1/viewer/events/sport69/field/self", headers=_headers(student))
    assert restored.status_code == 200, restored.text
    assert restored.json()["cases"] == []
    blocked = client.get("/api/v1/viewer/events/sport69/field/self", headers=_headers(sub))
    assert blocked.status_code == 403


async def test_concurrent_ready_parallel_and_request_id_idempotent(
    client, db_pool, pilot, dispatch, admin, staff,
):
    """Shared event/run/dispatch locks let distinct members confirm in parallel;
    per-actor advisory lock keeps same request_id replay idempotent and
    expected_revision races return one win + one conflict."""
    eid = pilot["eid"]
    d = dispatch[0]["dispatch"]
    users = []
    for i in range(8):
        code = str(10300 + i)
        r = client.post(f"{pilot['base']}/rosters", headers=pilot["h"], json={
            "stand_id": pilot["sid"], "row_index": 0, "col_index": 2 + i,
            "student_name": f"นักเรียน {code}", "student_code": code,
        })
        assert r.status_code == 200, r.text
        users.append(await _new_student(client, db_pool, f"conc_{i}", code))
    rows = await db_pool.fetch("""
        SELECT r.student_code, dm.assignment_id
        FROM dispatch_members dm
        JOIN assignments a ON a.assignment_id=dm.assignment_id
        JOIN seat_rosters r ON r.id=a.roster_id
        WHERE dm.dispatch_id=$1 AND dm.ended_at IS NULL AND r.student_code = ANY($2::text[])
    """, UUID(d), [str(10300 + i) for i in range(8)])
    mapping = {row["student_code"]: row["assignment_id"] for row in rows}
    assert len(mapping) == 8

    async def toggle(uid, code, ready_val, request_id, expected):
        return await field_ready_service.put_self(
            db_pool, uid, "sport69",
            dispatch_id=UUID(d), assignment_id=mapping[code],
            release_id=UUID(str(pilot["release"])), ready=ready_val,
            expected_revision=expected, request_id=request_id,
        )

    results = await asyncio.gather(*(
        toggle(u["id"], str(10300 + i), True, uuid4(), 0)
        for i, u in enumerate(users)
    ))
    assert all(x["ready"] is True and x["revision"] == 1 for x in results)
    snap = await field_ready_service.get_snapshot(db_pool, admin["id"], eid)
    assert (snap["required"], snap["ready"], snap["unready"]) == (10, 8, 2)

    rid = uuid4()
    same = await asyncio.gather(
        toggle(users[0]["id"], "10300", False, rid, 1),
        toggle(users[0]["id"], "10300", False, rid, 1),
    )
    assert same[0] == same[1] and same[0]["ready"] is False and same[0]["revision"] == 2

    race = await asyncio.gather(
        toggle(users[1]["id"], "10301", False, uuid4(), 1),
        toggle(users[1]["id"], "10301", False, uuid4(), 1),
        return_exceptions=True,
    )
    assert sum(isinstance(x, dict) for x in race) == 1
    assert sum(type(x).__name__ == "ReadyConflict" for x in race) == 1
