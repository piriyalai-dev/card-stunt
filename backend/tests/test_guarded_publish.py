"""B1b-3b — guarded publish under closed field control and durable manifests."""
import asyncio
import json
from uuid import UUID, uuid4

import asyncpg
import pytest

from core.exceptions import ConflictError
from services import events_service
from tests.test_publish_review import _headers

pytestmark = pytest.mark.asyncio


def _stunt(client, admin, eid, code, **extra):
    response = client.post(
        f"/api/v1/events/{eid}/stunts", headers=_headers(admin),
        json={"code": code, "title": code, **extra},
    )
    assert response.status_code == 200, response.text
    return response.json()["id"]


async def allow_publish(db_pool, eid: int, admin: dict) -> None:
    await db_pool.execute(
        "INSERT INTO field_grants(event_id,user_id,scope) VALUES($1,$2,'publish')", eid, admin["id"],
    )


async def _closed(db_pool, eid, admin):
    await allow_publish(db_pool, eid, admin)
    release_id = uuid4()
    await db_pool.execute(
        "UPDATE events SET field_state='closed', field_release_id=$2 WHERE id=$1", eid, release_id,
    )
    return release_id


def _review(client, eid, actor):
    response = client.get(f"/api/v1/events/{eid}/publish-review", headers=_headers(actor))
    assert response.status_code == 200, response.text
    return response.json()


def _release_cmd(review):
    return {"request_id": str(uuid4()), "expected_review_revision": review["review_revision"]}


def publish_reviewed(client, eid, actor):
    response = client.post(
        f"/api/v1/events/{eid}/releases", headers=_headers(actor),
        json=_release_cmd(_review(client, eid, actor)),
    )
    assert response.status_code == 200, response.text
    return response.json()["release_id"]


async def test_publish_release_creates_manifest_queue_and_is_idempotent(
    client, db_pool, admin, event_with_palettes, stand_row,
):
    eid = event_with_palettes["id"]
    first_id = _stunt(client, admin, eid, "P01")
    second_id = _stunt(client, admin, eid, "P02")
    original_release = await _closed(db_pool, eid, admin)
    before = await db_pool.fetchrow("""
        SELECT version, published_version, field_revision, field_queue_revision
        FROM events WHERE id=$1
    """, eid)
    review = _review(client, eid, admin)
    assert review["field_state"] == "closed" and review["comparison_available"] is False
    cmd = _release_cmd(review)

    response = client.post(f"/api/v1/events/{eid}/releases", headers=_headers(admin), json=cmd)
    assert response.status_code == 200, response.text
    result = response.json()
    release_id = UUID(result["release_id"])
    assert result["event_id"] == eid and result["published_version"] == before["version"]
    assert result["content_hash"] == review["snapshot_digest"]

    event = await db_pool.fetchrow("""
        SELECT version, published_version, public_access_enabled, live_is_active, live_stunt_id,
               field_state, field_release_id, field_revision, field_queue_revision, published_at
        FROM events WHERE id=$1
    """, eid)
    assert event["version"] == before["version"] + 1
    assert event["published_version"] == before["version"]
    assert event["public_access_enabled"] and event["live_is_active"]
    assert event["live_stunt_id"] == first_id
    assert event["field_state"] == "closed" and event["field_release_id"] == release_id
    assert event["field_revision"] == before["field_revision"]
    assert event["field_queue_revision"] == before["field_queue_revision"]
    assert event["published_at"] is not None
    assert release_id != original_release
    statuses = await db_pool.fetch("SELECT DISTINCT status FROM stunts WHERE event_id=$1", eid)
    assert {r["status"] for r in statuses} == {"published"}
    queue = await db_pool.fetch(
        "SELECT position, stunt_id FROM live_queue WHERE event_id=$1 ORDER BY position", eid,
    )
    assert [(r["position"], r["stunt_id"]) for r in queue] == [(0, first_id), (1, second_id)]
    manifest = await db_pool.fetchrow("SELECT * FROM release_manifests WHERE release_id=$1", release_id)
    assert manifest["event_id"] == eid and manifest["published_version"] == before["version"]
    assert manifest["content_hash"] == review["snapshot_digest"]
    assert manifest["request_id"] == UUID(cmd["request_id"])
    assert manifest["review_revision"] == review["review_revision"]
    assert manifest["created_by"] == admin["id"]
    assert len(json.loads(manifest["items"])) == 2 and len(json.loads(manifest["queue"])) == 2
    assert await db_pool.fetchval(
        "SELECT count(*) FROM audit_logs WHERE action='PUBLISH_RELEASE' AND entity_id=$1", str(eid),
    ) == 1

    retry = client.post(f"/api/v1/events/{eid}/releases", headers=_headers(admin), json=cmd)
    assert retry.status_code == 200, retry.text
    assert retry.json() == result
    assert await db_pool.fetchval("SELECT version FROM events WHERE id=$1", eid) == before["version"] + 1
    assert await db_pool.fetchval("SELECT count(*) FROM release_manifests WHERE event_id=$1", eid) == 1
    assert await db_pool.fetchval(
        "SELECT count(*) FROM audit_logs WHERE action='PUBLISH_RELEASE' AND entity_id=$1", str(eid),
    ) == 1

    different_body = {**cmd, "expected_review_revision": "0" * 64}
    stale_retry = client.post(
        f"/api/v1/events/{eid}/releases", headers=_headers(admin), json=different_body,
    )
    assert stale_retry.status_code == 409
    assert stale_retry.json()["detail"]["code"] == "RELEASE_CHANGED"

    after = _review(client, eid, admin)
    assert after["baseline_release_id"] == str(release_id)
    assert after["comparison_available"] is True and after["differences"] == []
    assert after["published_version"] == before["version"]
    assert after["snapshot_digest"] == result["content_hash"]
    assert after["review_revision"] != review["review_revision"]


async def test_stale_review_blocks_publish_without_partial_writes(
    client, db_pool, admin, event_with_palettes, stand_row,
):
    eid = event_with_palettes["id"]
    stunt_id = _stunt(client, admin, eid, "P01")
    await _closed(db_pool, eid, admin)
    review = _review(client, eid, admin)
    before = await db_pool.fetchrow("""
        SELECT version, published_version, live_is_active, field_release_id
        FROM events WHERE id=$1
    """, eid)

    changed = client.patch(
        f"/api/v1/stunts/{stunt_id}", headers=_headers(admin), json={"title": "เปลี่ยนหลังตรวจ"},
    )
    assert changed.status_code == 200, changed.text

    response = client.post(
        f"/api/v1/events/{eid}/releases", headers=_headers(admin), json=_release_cmd(review),
    )
    assert response.status_code == 409
    detail = response.json()["detail"]
    assert detail["code"] == "RELEASE_CHANGED" and detail["current"]["state"] == "closed"
    event = await db_pool.fetchrow("""
        SELECT version, published_version, live_is_active, field_release_id
        FROM events WHERE id=$1
    """, eid)
    assert event["published_version"] == before["published_version"]
    assert event["live_is_active"] == before["live_is_active"]
    assert event["field_release_id"] is None
    assert await db_pool.fetchval("SELECT count(*) FROM release_manifests WHERE event_id=$1", eid) == 0
    assert await db_pool.fetchval(
        "SELECT count(*) FROM audit_logs WHERE action='PUBLISH_RELEASE'",
    ) == 0
    assert await db_pool.fetchval("SELECT status FROM stunts WHERE id=$1", stunt_id) != "published"


async def test_concurrent_confirm_succeeds_once(client, db_pool, admin, event_with_palettes, stand_row):
    eid = event_with_palettes["id"]
    _stunt(client, admin, eid, "P01")
    await _closed(db_pool, eid, admin)
    review = _review(client, eid, admin)

    async def confirm():
        return await events_service.publish_release(
            db_pool, admin["id"], eid, request_id=uuid4(),
            expected_review_revision=review["review_revision"],
        )

    results = await asyncio.gather(confirm(), confirm(), return_exceptions=True)
    assert sum(isinstance(r, dict) for r in results) == 1
    assert sum(isinstance(r, ConflictError) for r in results) == 1
    assert await db_pool.fetchval("SELECT count(*) FROM release_manifests WHERE event_id=$1", eid) == 1
    assert await db_pool.fetchval(
        "SELECT count(*) FROM audit_logs WHERE action='PUBLISH_RELEASE' AND entity_id=$1", str(eid),
    ) == 1


async def test_field_run_started_after_review_blocks_confirm(
    client, db_pool, admin, event_with_palettes, stand_row,
):
    eid = event_with_palettes["id"]
    _stunt(client, admin, eid, "P01")
    await _closed(db_pool, eid, admin)
    first = client.post(
        f"/api/v1/events/{eid}/releases", headers=_headers(admin),
        json=_release_cmd(_review(client, eid, admin)),
    )
    assert first.status_code == 200, first.text
    review = _review(client, eid, admin)
    event = await db_pool.fetchrow(
        "SELECT field_release_id, field_revision, field_queue_revision FROM events WHERE id=$1", eid,
    )
    await db_pool.execute(
        "INSERT INTO field_grants(event_id,user_id,scope) VALUES($1,$2,'conductor')", eid, admin["id"],
    )
    started = client.post(f"/api/v1/events/{eid}/field/runs", headers=_headers(admin), json={
        "request_id": str(uuid4()), "expected_revision": 0,
        "release_id": str(event["field_release_id"]), "queue_revision": event["field_queue_revision"],
    })
    assert started.status_code == 200, started.text
    blocked = client.post(
        f"/api/v1/events/{eid}/releases", headers=_headers(admin), json=_release_cmd(review),
    )
    assert blocked.status_code == 409
    assert await db_pool.fetchval("SELECT count(*) FROM release_manifests WHERE event_id=$1", eid) == 1
    assert await db_pool.fetchval(
        "SELECT count(*) FROM audit_logs WHERE action='PUBLISH_RELEASE' AND entity_id=$1", str(eid),
    ) == 1


async def test_scope_and_legacy_or_open_state_are_refused(
    client, db_pool, admin, staff, student, event_with_palettes, stand_row,
):
    eid = event_with_palettes["id"]
    _stunt(client, admin, eid, "P01")
    await _closed(db_pool, eid, admin)
    review = _review(client, eid, admin)
    cmd = _release_cmd(review)
    for actor in (staff, student):
        assert client.post(
            f"/api/v1/events/{eid}/releases", headers=_headers(actor), json=cmd,
        ).status_code == 403

    await db_pool.execute("UPDATE events SET field_state='legacy' WHERE id=$1", eid)
    legacy_review = _review(client, eid, admin)
    legacy = client.post(
        f"/api/v1/events/{eid}/releases", headers=_headers(admin), json=_release_cmd(legacy_review),
    )
    assert legacy.status_code == 409
    assert await db_pool.fetchval("SELECT count(*) FROM release_manifests WHERE event_id=$1", eid) == 0

    await db_pool.execute("UPDATE events SET field_state='unknown' WHERE id=$1", eid)
    unknown = client.post(
        f"/api/v1/events/{eid}/releases", headers=_headers(admin), json=_release_cmd(legacy_review),
    )
    assert unknown.status_code == 409
    assert await db_pool.fetchval("SELECT count(*) FROM release_manifests WHERE event_id=$1", eid) == 0


async def test_guard_setting_does_not_leak_after_transaction(
    client, db_pool, admin, event_with_palettes, stand_row,
):
    eid = event_with_palettes["id"]
    _stunt(client, admin, eid, "P01")
    await _closed(db_pool, eid, admin)
    published = client.post(
        f"/api/v1/events/{eid}/releases", headers=_headers(admin),
        json=_release_cmd(_review(client, eid, admin)),
    )
    assert published.status_code == 200, published.text
    async with db_pool.acquire() as conn:
        async with conn.transaction():
            await conn.execute("SELECT set_config('pixel.guarded_publish', $1, true)", str(eid))
        with pytest.raises(asyncpg.RaiseError, match="PIXEL_FIELD_LOCKED"):
            await conn.execute("UPDATE events SET live_is_active=false WHERE id=$1", eid)


async def test_invalid_content_and_old_writers_remain_blocked(
    client, db_pool, admin, event_with_palettes, stand_row,
):
    eid = event_with_palettes["id"]
    stunt_id = _stunt(client, admin, eid, "P01")
    await _closed(db_pool, eid, admin)
    response = client.post(
        f"/api/v1/events/{eid}/releases", headers=_headers(admin),
        json=_release_cmd(_review(client, eid, admin)),
    )
    assert response.status_code == 200, response.text

    await db_pool.execute("UPDATE stunts SET status='draft' WHERE id=$1", stunt_id)
    with pytest.raises(asyncpg.RaiseError, match="PIXEL_FIELD_LOCKED"):
        await db_pool.execute("UPDATE stunts SET status='published' WHERE id=$1", stunt_id)
    with pytest.raises(asyncpg.RaiseError, match="PIXEL_FIELD_LOCKED"):
        await db_pool.execute("UPDATE events SET live_is_active=false WHERE id=$1", eid)
    assert client.post(f"/api/v1/events/{eid}/publish", headers=_headers(admin)).status_code == 409

    await db_pool.execute("UPDATE stands SET deleted_at=now() WHERE id=$1", stand_row["id"])
    review = _review(client, eid, admin)
    invalid = client.post(
        f"/api/v1/events/{eid}/releases", headers=_headers(admin), json=_release_cmd(review),
    )
    assert invalid.status_code == 400
    assert await db_pool.fetchval("SELECT count(*) FROM release_manifests WHERE event_id=$1", eid) == 1
