"""B1b-4a — read-only guard status and server-owned effective dispatch queue."""
from uuid import uuid4

import pytest

from tests.test_guarded_publish import allow_publish, publish_reviewed

pytestmark = pytest.mark.asyncio


def _headers(actor):
    return {"Authorization": f"Bearer {actor['token']}"}


async def _db_state(pool, event_id):
    async with pool.acquire() as conn:
        return (
            dict(await conn.fetchrow(
                "SELECT id, version, published_version, live_stunt_id, live_is_active, live_seq,"
                " updated_at, field_state, field_revision, field_release_id, field_queue_revision"
                " FROM events WHERE id=$1", event_id,
            )),
            [dict(r) for r in await conn.fetch(
                "SELECT id, title, status, deleted_at, updated_at FROM stunts WHERE event_id=$1 ORDER BY id",
                event_id,
            )],
            [dict(r) for r in await conn.fetch(
                "SELECT id, position, stunt_id FROM live_queue WHERE event_id=$1 ORDER BY id", event_id,
            )],
            await conn.fetchval("SELECT count(*) FROM audit_logs"),
        )


async def _make_stunt(client, admin, event_id, code, stand_id, order_index):
    response = client.post(
        f"/api/v1/events/{event_id}/stunts", headers=_headers(admin),
        json={"code": code, "title": code, "stand_id": stand_id, "order_index": order_index},
    )
    assert response.status_code == 200, response.text
    return response.json()["id"]


async def _set_status(pool, stunt_id, status):
    await pool.execute("UPDATE stunts SET status=$2 WHERE id=$1", stunt_id, status)


async def _queue(pool, event_id, stunt_ids):
    async with pool.acquire() as conn:
        await conn.execute("DELETE FROM live_queue WHERE event_id=$1", event_id)
        for i, sid in enumerate(stunt_ids):
            await conn.execute(
                "INSERT INTO live_queue(event_id, position, stunt_id) VALUES($1,$2,$3)",
                event_id, i, sid,
            )


async def test_guard_status_read_only_and_matches_review(
    client, db_pool, admin, designer, staff, student, event_with_palettes, stand_row,
):
    eid = event_with_palettes["id"]
    base = f"/api/v1/events/{eid}"
    headers = _headers(admin)
    created = client.post(f"{base}/stunts", headers=headers, json={"code": "P01", "title": "P01"})
    assert created.status_code == 200, created.text
    assert client.post(f"{base}/publish", headers=headers).status_code == 200

    await db_pool.execute("UPDATE events SET field_state='closed' WHERE id=$1", eid)
    await allow_publish(db_pool, eid, admin)
    release = publish_reviewed(client, eid, admin)
    before = await _db_state(db_pool, eid)

    response = client.get(f"{base}/field/status", headers=_headers(designer))
    assert response.status_code == 200, response.text
    assert "no-store" in response.headers["cache-control"]
    status = response.json()
    assert status == {
        "event_id": eid,
        "field_state": "closed",
        "field_revision": 0,
        "field_release_id": str(release),
        "field_queue_revision": 0,
        "published_version": before[0]["published_version"],
        "content_editable": True,
    }
    review = client.get(f"{base}/publish-review", headers=headers).json()
    assert status["field_state"] == review["field_state"] == "closed"
    assert await _db_state(db_pool, eid) == before

    for actor in (admin, designer, staff):
        assert client.get(f"{base}/field/status", headers=_headers(actor)).status_code == 200
    assert client.get(f"{base}/field/status", headers=_headers(student)).status_code == 403
    assert client.get(f"{base}/field/status").status_code == 401
    assert client.get("/api/v1/events/999999/field/status", headers=headers).status_code == 404

    # legacy event stays editable
    legacy = client.post("/api/v1/events", headers=headers, json={"name": "Legacy", "slug": "legacy-status"})
    assert legacy.status_code == 200, legacy.text
    legacy_status = client.get(
        f"/api/v1/events/{legacy.json()['id']}/field/status", headers=headers,
    ).json()
    assert legacy_status["field_state"] == "legacy" and legacy_status["content_editable"] is True

    # open run is not editable; closed after end is editable again
    await db_pool.execute(
        "INSERT INTO field_grants(event_id,user_id,scope) VALUES($1,$2,'conductor')", eid, admin["id"],
    )
    cmd = {
        "request_id": str(uuid4()), "expected_revision": 0,
        "release_id": str(release), "queue_revision": 0,
    }
    opened = client.post(f"{base}/field/runs", headers=headers, json=cmd)
    assert opened.status_code == 200, opened.text
    assert opened.json()["state"] == "open"
    opened_status = client.get(f"{base}/field/status", headers=headers).json()
    assert opened_status["field_state"] == "open" and opened_status["content_editable"] is False
    assert client.get(f"{base}/publish-review", headers=headers).json()["field_state"] == "open"

    ended = client.patch(
        f"{base}/field/runs/{opened.json()['run_id']}", headers=headers,
        json={**cmd, "action": "end", "request_id": str(uuid4()), "expected_revision": 1},
    )
    assert ended.status_code == 200, ended.text
    assert client.get(f"{base}/field/status", headers=headers).json()["content_editable"] is True

    # drifted open run fails closed to unknown in both endpoints
    opened2 = client.post(
        f"{base}/field/runs", headers=headers,
        json={**cmd, "request_id": str(uuid4()), "expected_revision": 2},
    )
    assert opened2.status_code == 200, opened2.text
    await db_pool.execute(
        "UPDATE field_runs SET queue_revision=99 WHERE event_id=$1 AND ended_at IS NULL", eid,
    )
    drifted = client.get(f"{base}/field/status", headers=headers).json()
    assert drifted["field_state"] == "unknown" and drifted["content_editable"] is False
    assert client.get(f"{base}/publish-review", headers=headers).json()["field_state"] == "unknown"


async def test_effective_queue_filters_slots_and_matches_live(
    client, db_pool, admin, designer, staff, student, event_with_palettes, stand_row,
):
    eid = event_with_palettes["id"]
    base = f"/api/v1/events/{eid}"
    headers = _headers(admin)
    south = client.post(
        f"{base}/stands", headers=headers, json={"name": "ใต้", "rows": 2, "cols": 3},
    )
    assert south.status_code == 200, south.text
    south_id = south.json()["id"]

    ids = {}
    for idx, (code, stand_id, status) in enumerate([
        ("DRAFT", stand_row["id"], "draft"),
        ("PUBA", stand_row["id"], "published"),
        ("GONE", stand_row["id"], "published"),
        ("READY", stand_row["id"], "ready"),
        ("NOSTAND", south_id, "published"),
        ("PUBB", stand_row["id"], "published"),
    ]):
        ids[code] = await _make_stunt(client, admin, eid, code, stand_id, idx)
        await _set_status(db_pool, ids[code], status)
    await db_pool.execute("UPDATE stunts SET deleted_at=now() WHERE id=$1", ids["GONE"])
    await db_pool.execute("UPDATE stands SET deleted_at=now() WHERE id=$1", south_id)

    other = client.post("/api/v1/events", headers=headers, json={"name": "Other", "slug": "other-queue"})
    other_id = other.json()["id"]
    other_stand = client.post(
        f"/api/v1/events/{other_id}/stands", headers=headers, json={"name": "อื่น", "rows": 1, "cols": 1},
    ).json()
    other_stunt = client.post(
        f"/api/v1/events/{other_id}/stunts", headers=headers,
        json={"code": "SECRET-OTHER", "title": "SECRET-OTHER", "stand_id": other_stand["id"]},
    ).json()["id"]
    await _set_status(db_pool, other_stunt, "published")

    await _queue(db_pool, eid, [
        ids["DRAFT"], ids["PUBA"], ids["GONE"], ids["READY"],
        ids["NOSTAND"], ids["PUBB"], other_stunt,
    ])
    await db_pool.execute(
        "UPDATE events SET live_stunt_id=$2, live_is_active=true WHERE id=$1", eid, ids["PUBA"],
    )
    before = await _db_state(db_pool, eid)

    response = client.get(f"{base}/queue/effective", headers=_headers(designer))
    assert response.status_code == 200, response.text
    assert "no-store" in response.headers["cache-control"]
    queue = response.json()
    assert queue["event_id"] == eid
    assert queue["total"] == 2
    assert queue["current_stunt_id"] == ids["PUBA"]
    assert queue["current_queue_number"] == 1
    assert queue["live_is_active"] is True
    assert queue["live_seq"] == before[0]["live_seq"]
    assert [(i["position"], i["queue_number"], i["stunt_id"], i["dispatchable"], i["skip_reason"])
            for i in queue["items"]] == [
        (0, None, ids["DRAFT"], False, "draft"),
        (1, 1, ids["PUBA"], True, None),
        (2, None, ids["GONE"], False, "deleted"),
        (3, None, ids["READY"], False, "unpublished"),
        (4, None, ids["NOSTAND"], False, "stand_missing"),
        (5, 2, ids["PUBB"], True, None),
        (6, None, other_stunt, False, "unavailable"),
    ]
    assert queue["items"][1]["code"] == "PUBA" and queue["items"][1]["status"] == "published"
    unavailable = queue["items"][6]
    assert unavailable["code"] is None and unavailable["title"] is None
    assert unavailable["side"] is None and unavailable["status"] is None
    assert "SECRET-OTHER" not in response.text
    assert await _db_state(db_pool, eid) == before

    # current outside the dispatchable set
    await db_pool.execute("UPDATE events SET live_stunt_id=$2 WHERE id=$1", eid, ids["DRAFT"])
    assert client.get(f"{base}/queue/effective", headers=headers).json()["current_queue_number"] is None
    await db_pool.execute("UPDATE events SET live_stunt_id=$2 WHERE id=$1", eid, ids["PUBA"])

    # live state and advance use the same predicate
    live = client.get(f"{base}/live", headers=_headers(staff)).json()
    assert live["stunt_ids"] == [ids["PUBA"], ids["PUBB"]]
    assert live["total"] == 2 and live["current_index"] == 0
    nxt = client.post(f"{base}/live/advance", headers=headers, json={"action": "next"})
    assert nxt.status_code == 200, nxt.text
    assert nxt.json()["current_stunt_id"] == ids["PUBB"] and nxt.json()["current_index"] == 1
    wrapped = client.post(f"{base}/live/advance", headers=headers, json={"action": "next"})
    assert wrapped.json()["current_stunt_id"] == ids["PUBA"]
    for bad_id in (ids["DRAFT"], ids["NOSTAND"], other_stunt):
        assert client.post(
            f"{base}/live/advance", headers=headers, json={"action": "goto", "stunt_id": bad_id},
        ).status_code == 400

    # RBAC / missing event / empty queue
    assert client.get(f"{base}/queue/effective", headers=_headers(staff)).status_code == 200
    assert client.get(f"{base}/queue/effective", headers=_headers(student)).status_code == 403
    assert client.get(f"{base}/queue/effective").status_code == 401
    assert client.get("/api/v1/events/999999/queue/effective", headers=headers).status_code == 404
    empty = client.post("/api/v1/events", headers=headers, json={"name": "Empty", "slug": "empty-queue"})
    assert empty.status_code == 200, empty.text
    empty_queue = client.get(
        f"/api/v1/events/{empty.json()['id']}/queue/effective", headers=headers,
    ).json()
    assert empty_queue["items"] == [] and empty_queue["total"] == 0
    assert empty_queue["current_queue_number"] is None


async def test_multi_stand_review_publish_and_effective_queue(
    client, db_pool, admin, event_with_palettes, stand_row,
):
    eid = event_with_palettes["id"]
    base = f"/api/v1/events/{eid}"
    headers = _headers(admin)
    south = client.post(f"{base}/stands", headers=headers, json={"name": "ใต้", "rows": 2, "cols": 3})
    assert south.status_code == 200, south.text
    north_a = await _make_stunt(client, admin, eid, "NA", stand_row["id"], 0)
    south_b = await _make_stunt(client, admin, eid, "SB", south.json()["id"], 1)
    north_c = await _make_stunt(client, admin, eid, "NC", stand_row["id"], 2)
    await db_pool.execute("UPDATE stunts SET side='A' WHERE id=$1", north_a)
    await db_pool.execute("UPDATE stunts SET side='B' WHERE id=$1", south_b)
    await db_pool.execute("UPDATE stunts SET side='A' WHERE id=$1", north_c)

    release = uuid4()
    await db_pool.execute(
        "UPDATE events SET field_state='closed', field_release_id=$2 WHERE id=$1", eid, release,
    )
    await allow_publish(db_pool, eid, admin)
    review = client.get(f"{base}/publish-review", headers=headers).json()
    assert review["queue_source"] == "library" and review["queue_count"] == 3
    assert [(s["code"], s["stand_name"], s["queue_number"]) for s in review["scenes"]] == [
        ("NA", stand_row["name"], 1),
        ("SB", "ใต้", 2),
        ("NC", stand_row["name"], 3),
    ]
    published = client.post(
        f"{base}/releases", headers=headers,
        json={"request_id": str(uuid4()), "expected_review_revision": review["review_revision"]},
    )
    assert published.status_code == 200, published.text
    assert await db_pool.fetchval(
        "SELECT array_agg(stunt_id ORDER BY position) FROM live_queue WHERE event_id=$1", eid,
    ) == [north_a, south_b, north_c]

    await db_pool.execute(
        "INSERT INTO field_grants(event_id,user_id,scope) VALUES($1,$2,'conductor')", eid, admin["id"],
    )
    effective = client.get(f"{base}/queue/effective", headers=headers).json()
    assert effective["total"] == 3
    assert [(i["queue_number"], i["stunt_id"], i["dispatchable"]) for i in effective["items"]] == [
        (1, north_a, True), (2, south_b, True), (3, north_c, True),
    ]
    assert effective["current_stunt_id"] == north_a and effective["current_queue_number"] == 1
    live = client.get(f"{base}/live", headers=headers).json()
    assert live["stunt_ids"] == [north_a, south_b, north_c]

    # Removing one stand removes its scene from dispatch/live without touching other stands.
    await db_pool.execute("UPDATE events SET field_state='legacy' WHERE id=$1", eid)
    await db_pool.execute("UPDATE stands SET deleted_at=now() WHERE id=$1", south.json()["id"])
    after = client.get(f"{base}/queue/effective", headers=headers).json()
    assert after["total"] == 2
    assert [(i["queue_number"], i["stunt_id"], i["skip_reason"]) for i in after["items"]] == [
        (1, north_a, None), (None, south_b, "stand_missing"), (2, north_c, None),
    ]
    live2 = client.get(f"{base}/live", headers=headers).json()
    assert live2["stunt_ids"] == [north_a, north_c]
    nxt = client.post(f"{base}/live/advance", headers=headers, json={"action": "next"})
    assert nxt.status_code == 200, nxt.text
    assert nxt.json()["current_stunt_id"] == north_c


async def test_start_field_run_uses_effective_queue_predicate(
    client, db_pool, admin, event_with_palettes, stand_row,
):
    eid = event_with_palettes["id"]
    base = f"/api/v1/events/{eid}"
    headers = _headers(admin)
    created = client.post(f"{base}/stunts", headers=headers, json={"code": "P01", "title": "P01"})
    assert created.status_code == 200, created.text
    assert client.post(f"{base}/publish", headers=headers).status_code == 200
    release = uuid4()
    await db_pool.execute("UPDATE stunts SET status='ready' WHERE event_id=$1", eid)
    await db_pool.execute(
        "UPDATE events SET field_state='closed', field_release_id=$2 WHERE id=$1", eid, release,
    )
    await db_pool.execute(
        "INSERT INTO field_grants(event_id,user_id,scope) VALUES($1,$2,'conductor')", eid, admin["id"],
    )
    cmd = {
        "request_id": str(uuid4()), "expected_revision": 0,
        "release_id": str(release), "queue_revision": 0,
    }

    blocked = client.post(f"{base}/field/runs", headers=headers, json=cmd)
    assert blocked.status_code == 409 and blocked.json()["detail"]["code"] == "FIELD_RUN_CHANGED"

    # stand_missing also blocks start (same predicate as effective queue)
    await db_pool.execute("UPDATE events SET field_state='legacy' WHERE id=$1", eid)
    await db_pool.execute("UPDATE stunts SET status='published' WHERE event_id=$1", eid)
    await db_pool.execute("UPDATE stands SET deleted_at=now() WHERE id=$1", stand_row["id"])
    await db_pool.execute(
        "UPDATE events SET field_state='closed', field_release_id=$2 WHERE id=$1", eid, release,
    )
    blocked = client.post(f"{base}/field/runs", headers=headers, json=cmd)
    assert blocked.status_code == 409 and blocked.json()["detail"]["code"] == "FIELD_RUN_CHANGED"
