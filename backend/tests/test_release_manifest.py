"""B1b-3a — read-only release snapshots, diffs and server-issued review revisions."""
import io
import json
from uuid import uuid4

import asyncpg
import pytest
from PIL import Image

from services import release_service
from tests.test_publish_review import _headers, _state

pytestmark = pytest.mark.asyncio


def _png(color=(185, 28, 28)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (16, 16), color).save(buf, format="PNG")
    return buf.getvalue()


def _stunt(client, admin, eid, code, **extra):
    response = client.post(
        f"/api/v1/events/{eid}/stunts", headers=_headers(admin),
        json={"code": code, "title": code, **extra},
    )
    assert response.status_code == 200, response.text
    return response.json()["id"]


async def _insert_manifest(db_pool, eid, actor_id, published_version=1):
    async with db_pool.acquire() as conn:
        snapshot = await release_service.build_snapshot(conn, eid)
        release_id = uuid4()
        await conn.execute("""
            INSERT INTO release_manifests (
                release_id, event_id, published_version, content_hash, items, queue,
                settings, stand_geometry_hash, palette_hash, created_by
            ) VALUES ($1,$2,$3,$4,$5::jsonb,$6::jsonb,$7::jsonb,$8,$9,$10)
        """, release_id, eid, published_version, snapshot["content_hash"],
            json.dumps(snapshot["items"], ensure_ascii=False),
            json.dumps(snapshot["queue"], ensure_ascii=False),
            json.dumps(snapshot["settings"], ensure_ascii=False),
            snapshot["stand_geometry_hash"], snapshot["palette_hash"], actor_id)
    return str(release_id), snapshot


async def test_review_is_read_only_and_issues_server_revision(
    client, db_pool, admin, designer, event_with_palettes, stand_row,
):
    eid = event_with_palettes["id"]
    _stunt(client, admin, eid, "P01")
    _stunt(client, admin, eid, "P02")
    before = await _state(db_pool, eid)
    manifests_before = await db_pool.fetchval("SELECT count(*) FROM release_manifests")

    response = client.get(f"/api/v1/events/{eid}/publish-review", headers=_headers(designer))
    assert response.status_code == 200, response.text
    first = response.json()
    assert len(first["snapshot_digest"]) == 64 and len(first["review_revision"]) == 64
    assert first["baseline_release_id"] is None
    assert first["comparison_available"] is False and first["differences"] == []
    assert "no-store" in response.headers["cache-control"]
    assert await _state(db_pool, eid) == before
    assert await db_pool.fetchval("SELECT count(*) FROM release_manifests") == manifests_before

    second = client.get(f"/api/v1/events/{eid}/publish-review", headers=_headers(designer)).json()
    assert second["snapshot_digest"] == first["snapshot_digest"]
    assert second["review_revision"] == first["review_revision"]
    assert second["as_of"] != first["as_of"]

    await db_pool.execute(
        "UPDATE events SET field_queue_revision=field_queue_revision+1 WHERE id=$1", eid,
    )
    after_queue_revision = client.get(
        f"/api/v1/events/{eid}/publish-review", headers=_headers(designer),
    ).json()
    assert after_queue_revision["snapshot_digest"] == first["snapshot_digest"]
    assert after_queue_revision["review_revision"] != first["review_revision"]


async def test_snapshot_digest_tracks_content_and_ignores_transient_fields(
    client, db_pool, admin, event_with_palettes, stand_row, palette_row,
):
    eid = event_with_palettes["id"]
    first_id = _stunt(client, admin, eid, "P01")
    second_id = _stunt(client, admin, eid, "P02")
    url = f"/api/v1/events/{eid}/publish-review"
    headers = _headers(admin)

    def current():
        response = client.get(url, headers=headers)
        assert response.status_code == 200, response.text
        return response.json()

    base = current()
    await db_pool.execute("UPDATE stunts SET status='published' WHERE event_id=$1", eid)
    await db_pool.execute(
        "UPDATE events SET published_version=5, live_is_active=true, public_access_enabled=true,"
        " live_stunt_id=$2 WHERE id=$1", eid, first_id,
    )
    transient = current()
    assert transient["snapshot_digest"] == base["snapshot_digest"]
    assert transient["review_revision"] != base["review_revision"]

    await db_pool.execute("UPDATE stunts SET title='ชื่อใหม่' WHERE id=$1", first_id)
    changed_title = current()
    assert changed_title["snapshot_digest"] != transient["snapshot_digest"]

    await db_pool.execute(
        "UPDATE stunts SET order_index = CASE WHEN id=$1 THEN 9 ELSE 1 END WHERE event_id=$2",
        first_id, eid,
    )
    changed_order = current()
    assert changed_order["snapshot_digest"] != changed_title["snapshot_digest"]

    client.put(f"/api/v1/events/{eid}/queue", headers=headers, json={"order": [first_id, second_id]})
    changed_queue = current()
    assert changed_queue["snapshot_digest"] != changed_order["snapshot_digest"]

    await db_pool.execute("UPDATE stands SET name='ชื่อแสตนใหม่' WHERE id=$1", stand_row["id"])
    changed_stand = current()
    assert changed_stand["snapshot_digest"] != changed_queue["snapshot_digest"]

    await db_pool.execute(
        "UPDATE palette_colors SET hex='#000000' WHERE palette_id=$1", palette_row["id"],
    )
    changed_palette = current()
    assert changed_palette["snapshot_digest"] != changed_stand["snapshot_digest"]

    await db_pool.execute("UPDATE events SET viewer_locked=true WHERE id=$1", eid)
    changed_settings = current()
    assert changed_settings["snapshot_digest"] != changed_palette["snapshot_digest"]

    upload = client.post(
        f"/api/v1/stunts/{first_id}/reference-image", headers=headers,
        files={"file": ("ref.png", _png(), "image/png")},
    )
    assert upload.status_code == 200, upload.text
    changed_reference = current()
    assert changed_reference["snapshot_digest"] != changed_settings["snapshot_digest"]


async def test_diff_against_latest_manifest_reports_each_dimension(
    client, db_pool, admin, event_with_palettes, stand_row, palette_row,
):
    eid = event_with_palettes["id"]
    first_id = _stunt(client, admin, eid, "P01")
    second_id = _stunt(client, admin, eid, "P02", order_index=2)
    third_id = _stunt(client, admin, eid, "P03", order_index=3)
    release_id, _ = await _insert_manifest(db_pool, eid, admin["id"], published_version=2)
    url = f"/api/v1/events/{eid}/publish-review"
    headers = _headers(admin)

    same = client.get(url, headers=headers).json()
    assert same["baseline_release_id"] == release_id
    assert same["comparison_available"] is True and same["differences"] == []

    await db_pool.execute("UPDATE stunts SET title='เปลี่ยน', notes='SECRET-NOTE' WHERE id=$1", first_id)
    added_id = _stunt(client, admin, eid, "P04", order_index=4)
    await db_pool.execute("UPDATE stunts SET deleted_at=now() WHERE id=$1", third_id)
    await db_pool.execute(
        "UPDATE stunts SET order_index = CASE WHEN id=$1 THEN 2 ELSE 1 END WHERE id IN ($1,$2)",
        first_id, second_id,
    )
    assert client.put(f"/api/v1/events/{eid}/queue", headers=headers,
                      json={"order": [second_id, first_id]}).status_code == 200
    await db_pool.execute("UPDATE stands SET rows=10 WHERE id=$1", stand_row["id"])
    await db_pool.execute("UPDATE palette_colors SET hex='#111111' WHERE palette_id=$1", palette_row["id"])
    await db_pool.execute("UPDATE events SET watermark_enabled=false WHERE id=$1", eid)

    response = client.get(url, headers=headers)
    assert response.status_code == 200, response.text
    review = response.json()
    kinds = {difference["kind"] for difference in review["differences"]}
    assert kinds == {
        "scene_added", "scene_removed", "scene_changed", "scene_reordered",
        "queue_changed", "stands_changed", "palettes_changed", "settings_changed",
    }
    added = next(d for d in review["differences"] if d["kind"] == "scene_added")
    removed = next(d for d in review["differences"] if d["kind"] == "scene_removed")
    changed = next(d for d in review["differences"] if d["kind"] == "scene_changed")
    assert added["stunt_id"] == added_id and added["code"] == "P04"
    assert removed["stunt_id"] == third_id and removed["code"] == "P03"
    assert changed["stunt_id"] == first_id and changed["code"] == "P01"
    assert "SECRET-NOTE" not in response.text


async def test_review_binds_field_state_and_fails_closed(
    client, db_pool, admin, event_with_palettes, stand_row,
):
    eid = event_with_palettes["id"]
    _stunt(client, admin, eid, "P01")
    url = f"/api/v1/events/{eid}/publish-review"
    headers = _headers(admin)
    legacy = client.get(url, headers=headers).json()
    await db_pool.execute(
        "INSERT INTO field_grants(event_id,user_id,scope) VALUES($1,$2,'publish')", eid, admin["id"],
    )

    await db_pool.execute("UPDATE events SET published_version=1 WHERE id=$1", eid)
    release_id = uuid4()
    await db_pool.execute("""
        INSERT INTO field_runs (run_id, event_id, conductor_id, release_id, published_version,
                                queue_revision, revision, start_request_id)
        VALUES ($1,$2,$3,$4,1,0,1,$5)
    """, uuid4(), eid, admin["id"], release_id, uuid4())
    await db_pool.execute("""
        UPDATE events SET field_state='open', field_revision=1, field_queue_revision=0,
               field_release_id=$2 WHERE id=$1
    """, eid, release_id)
    opened = client.get(url, headers=headers).json()
    assert opened["field_state"] == "open"
    assert opened["snapshot_digest"] == legacy["snapshot_digest"]
    assert opened["review_revision"] != legacy["review_revision"]

    await db_pool.execute("UPDATE events SET field_revision=2 WHERE id=$1", eid)
    tampered = client.get(url, headers=headers)
    assert tampered.status_code == 200
    assert tampered.json()["field_state"] == "unknown"
    assert tampered.json()["snapshot_digest"] == legacy["snapshot_digest"]


async def test_release_manifest_is_immutable(client, db_pool, admin, event_with_palettes, stand_row):
    eid = event_with_palettes["id"]
    _stunt(client, admin, eid, "P01")
    release_id, _ = await _insert_manifest(db_pool, eid, admin["id"])
    with pytest.raises(asyncpg.RaiseError, match="PIXEL_RELEASE_MANIFEST_IMMUTABLE"):
        await db_pool.execute(
            "UPDATE release_manifests SET content_hash=$2 WHERE release_id=$1",
            release_id, "0" * 64,
        )
    with pytest.raises(asyncpg.RaiseError, match="PIXEL_RELEASE_MANIFEST_IMMUTABLE"):
        await db_pool.execute("DELETE FROM release_manifests WHERE release_id=$1", release_id)
    assert await db_pool.fetchval("SELECT count(*) FROM release_manifests") == 1
