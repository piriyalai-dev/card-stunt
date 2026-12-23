"""Field run lifecycle against guarded releases."""
import asyncio
from uuid import UUID, uuid4

import asyncpg
import pytest
import pytest_asyncio

from core.exceptions import ConflictError
from services import field_runs_service, queue_service
from tests.test_guarded_publish import allow_publish, publish_reviewed
from tests.test_publish_review import _headers, _state

pytestmark = pytest.mark.asyncio


@pytest_asyncio.fixture
async def pilot(client, db_pool, admin, event_with_palettes, stand_row):
    eid = event_with_palettes["id"]
    base = f"/api/v1/events/{eid}"
    h = _headers(admin)
    ids = []
    for code in ("NORTH", "SOUTH"):
        r = client.post(f"{base}/stunts", headers=h, json={"code": code, "title": code})
        assert r.status_code == 200, r.text
        ids.append(r.json()["id"])
    assert client.post(f"{base}/publish", headers=h).status_code == 200
    await db_pool.execute("UPDATE events SET field_state='closed' WHERE id=$1", eid)
    await allow_publish(db_pool, eid, admin)
    release = publish_reviewed(client, eid, admin)
    await db_pool.execute("INSERT INTO field_grants(event_id,user_id,scope) VALUES($1,$2,'conductor')", eid, admin["id"])
    return eid, base, h, ids, dict(request_id=str(uuid4()), expected_revision=0, release_id=str(release), queue_revision=0)


async def test_authority_and_lifecycle(pilot, client, db_pool, admin, staff, student):
    eid, base, h, ids, cmd = pilot
    runs = f"{base}/field/runs"
    assert client.get(f"{runs}/current", headers=_headers(staff)).status_code == 200
    assert client.get(f"{runs}/current", headers=_headers(student)).status_code == 403
    assert client.post(runs, headers=_headers(student), json=cmd).status_code == 403
    assert client.post(runs, headers=h, json={**cmd, "bogus": True}).status_code == 422
    current = client.get(f"{runs}/current", headers=h)
    assert current.json()["state"] == "closed" and "no-store" in current.headers["cache-control"]
    sql = "SELECT live_seq, live_is_active, live_stunt_id, version, published_version FROM events WHERE id=$1"
    before = await db_pool.fetchrow(sql, eid)
    assert before["live_is_active"]
    for change in ({"expected_revision": 1}, {"release_id": str(uuid4())}, {"queue_revision": 1}):
        assert client.post(runs, headers=h, json={**cmd, **change}).status_code == 409
    result = client.post(runs, headers=h, json=cmd)
    assert result.status_code == 200, result.text
    opened = result.json()
    assert opened["revision"] == 1 and opened["state"] == "open" and opened["conductor_id"] == admin["id"]
    assert client.post(runs, headers=h, json=cmd).json() == opened
    with pytest.raises(asyncpg.RaiseError, match="PIXEL_FIELD_LOCKED"):
        await db_pool.execute("UPDATE events SET field_state='legacy' WHERE id=$1", eid)
    end = {**cmd, "action": "end", "request_id": str(uuid4()), "expected_revision": 1}
    url = f"{runs}/{opened['run_id']}"
    assert client.patch(f"{runs}/{uuid4()}", headers=h, json=end).status_code == 409
    assert client.patch(url, headers=_headers(student), json=end).status_code == 403
    assert client.patch(url, headers=h, json={**end, "expected_revision": 0}).status_code == 409
    staff_headers = _headers(staff)
    response = client.patch(url, headers=staff_headers, json=end)
    assert response.status_code == 200, response.text
    closed = response.json()
    assert closed["revision"] == 2 and closed["state"] == "closed"
    assert client.patch(url, headers=staff_headers, json=end).json() == closed
    assert client.post(runs, headers=h, json=cmd).status_code == 409
    assert await db_pool.fetchrow(sql, eid) == before
    assert await db_pool.fetchval("SELECT count(*) FROM audit_logs WHERE action IN ('START_FIELD_RUN','END_FIELD_RUN')") == 2
    assert await db_pool.fetchval(
        "SELECT actor_identifier FROM audit_logs WHERE action='END_FIELD_RUN'",
    ) == str(staff["id"])
    assert await db_pool.fetchval("SELECT count(*) FROM field_runs WHERE ended_at IS NOT NULL") == 1
    await db_pool.execute("UPDATE field_grants SET revoked_at=now() WHERE event_id=$1", eid)
    # role-based access does not depend on explicit grants
    assert client.post(runs, headers=h, json={**cmd, "expected_revision": 2, "request_id": str(uuid4())}).status_code == 200


@pytest.mark.parametrize("state", ["unknown", "open"])
async def test_frozen_legacy_writers(state, pilot, client, db_pool, stand_row, palette_row, monkeypatch):
    eid, base, h, ids, cmd = pilot
    stunt = f"/api/v1/stunts/{ids[0]}"
    if state == "open":
        assert client.post(f"{base}/field/runs", headers=h, json=cmd).status_code == 200
    else:
        await db_pool.execute("UPDATE events SET field_state='unknown' WHERE id=$1", eid)
        assert client.post(f"{base}/field/runs", headers=h, json=cmd).status_code == 409
    before = await _state(db_pool, eid)
    review = client.get(f"{base}/publish-review", headers=h)
    assert review.status_code == 200 and review.json()["field_state"] == state
    for verb, url, data in [
        ("post", f"{base}/publish", None),
        ("put", f"{base}/queue", {"order": ids[::-1]}),
        ("post", f"{base}/live/advance", {"action": "next"}),
        ("put", f"{base}/live/viewer-lock", {"locked": True}),
        ("patch", stunt, {"status": "ready"}),
        ("delete", stunt, None),
        ("post", f"{stunt}/revisions/1/restore", None),
        ("put", f"{stunt}/grid", {"grid_data": [None]}),
        ("patch", f"/api/v1/palettes/{palette_row['id']}", {"name": "changed"}),
        ("patch", f"{base}/stands/{stand_row['id']}", {"name": "changed"}),
    ]:
        r = client.request(verb, url, headers=h, json=data)
        assert r.status_code == 409, (url, r.text)
    async def forbidden(*args):
        pytest.fail("reference image was overwritten")
    monkeypatch.setattr("core.media.save_reference", forbidden)
    assert client.post(f"{stunt}/reference-image", headers=h,
                       files={"file": ("test.png", b"fixture", "image/png")}).status_code == 409
    # Simulate old replica SQL with no service-level check.
    for statement, key in [
        ("UPDATE stunts SET order_index=5 WHERE id=$1", ids[0]),
        ("UPDATE palette_colors SET hex='#FFFFFF' WHERE palette_id=$1", palette_row["id"]),
        ("DELETE FROM live_queue WHERE event_id=$1", eid),
        ("UPDATE events SET published_at=now() WHERE id=$1", eid),
        ("UPDATE events SET palette_a_id=NULL WHERE id=$1", eid),
    ]:
        with pytest.raises(asyncpg.RaiseError, match="PIXEL_FIELD_LOCKED"):
            await db_pool.execute(statement, key)
    assert await _state(db_pool, eid) == before


async def test_start_serializes_with_queue_and_other_start(pilot, admin, db_pool):
    eid, _, _, ids, cmd = pilot
    args = {**cmd, "release_id": UUID(cmd["release_id"])}
    async def start():
        return await field_runs_service.transition(db_pool, admin["id"], eid, **{**args, "request_id": uuid4()})

    results = await asyncio.gather(start(), start(), return_exceptions=True)
    assert sum(isinstance(r, dict) for r in results) == 1
    assert sum(isinstance(r, ConflictError) for r in results) == 1
    assert await db_pool.fetchval("SELECT count(*) FROM field_runs WHERE ended_at IS NULL") == 1
    with pytest.raises(ConflictError):
        await queue_service.set_queue(db_pool, admin["id"], eid, ids[::-1])


async def test_edit_invalidates_review_and_closed_forbids_publish_shortcuts(pilot, client, db_pool):
    eid, base, h, ids, cmd = pilot
    assert client.post(f"{base}/publish", headers=h).status_code == 409
    assert client.put(f"{base}/queue", headers=h, json={"order": ids[::-1]}).status_code == 200
    runs = f"{base}/field/runs"
    changed = client.post(runs, headers=h, json=cmd)
    assert changed.status_code == 409
    revision = changed.json()["detail"]["current"]["queue_revision"]
    assert revision > 0
    stunt = f"/api/v1/stunts/{ids[0]}"
    assert client.patch(stunt, headers=h, json={"status": "ready"}).status_code == 200
    assert client.patch(stunt, headers=h, json={"status": "published"}).status_code == 409
    assert await db_pool.fetchval("SELECT field_release_id FROM events WHERE id=$1", eid) is None
    assert client.post(runs, headers=h, json={**cmd, "queue_revision": revision}).status_code == 409


async def test_run_rollback_and_waiting_writer(pilot, db_pool, admin, monkeypatch):
    eid, _, _, ids, cmd = pilot
    args = {**cmd, "request_id": UUID(cmd["request_id"]), "release_id": UUID(cmd["release_id"])}

    async def fail_audit(*args, **kwargs):
        raise RuntimeError("synthetic audit failure")

    with monkeypatch.context() as patch:
        patch.setattr(field_runs_service.AuditLogger, "log", fail_audit)
        with pytest.raises(RuntimeError, match="synthetic audit failure"):
            await field_runs_service.transition(db_pool, admin["id"], eid, **args)
    assert await db_pool.fetchval("SELECT count(*) FROM field_runs") == 0
    assert (await field_runs_service.get_state(db_pool, admin["id"], eid))["revision"] == 0

    # Keep the transaction open at its last write. A second connection must wait and recheck.
    entered, release = asyncio.Event(), asyncio.Event()
    log = field_runs_service.AuditLogger.log

    async def pause(*args, **kwargs):
        entered.set()
        await release.wait()
        return await log(*args, **kwargs)

    monkeypatch.setattr(field_runs_service.AuditLogger, "log", pause)
    start = asyncio.create_task(field_runs_service.transition(db_pool, admin["id"], eid, **args))
    await asyncio.wait_for(entered.wait(), timeout=5)
    async with db_pool.acquire() as writer:
        try:
            async with writer.transaction():
                await writer.execute("SET LOCAL lock_timeout='250ms'")
                with pytest.raises(asyncpg.LockNotAvailableError):
                    await writer.execute("UPDATE stunts SET title='blocked' WHERE id=$1", ids[0])
        finally:
            release.set()
    assert (await start)["state"] == "open"
    with pytest.raises(asyncpg.RaiseError, match="PIXEL_FIELD_LOCKED"):
        await db_pool.execute("UPDATE stunts SET title='blocked' WHERE id=$1", ids[0])
    assert await db_pool.fetchval("SELECT title FROM stunts WHERE id=$1", ids[0]) == "NORTH"


async def test_expired_and_cross_event_grants(pilot, db_pool, client, admin):
    eid, base, h, _, cmd = pilot
    other = client.post("/api/v1/events", headers=h, json={"name": "Other", "slug": "other"})
    oid = other.json()["id"]
    # other event has no release for this manifest → conflict, not a role denial
    assert client.post(f"/api/v1/events/{oid}/field/runs", headers=h, json=cmd).status_code == 409
    await db_pool.execute("UPDATE field_grants SET expires_at=now() WHERE event_id=$1", eid)
    # role-based access does not depend on grant expiry
    assert client.post(f"{base}/field/runs", headers=h, json=cmd).status_code == 200
    assert await db_pool.fetchval("SELECT count(*) FROM field_runs") == 1


async def test_run_state_trigger_soft_deleted_records_and_drift(pilot, db_pool, client, admin, palette_row):
    eid, base, h, _, cmd = pilot
    runs = f"{base}/field/runs"

    # Cannot force events.field_state='open' directly without an open field_runs row
    with pytest.raises(asyncpg.RaiseError, match="PIXEL_FIELD_LOCKED"):
        await db_pool.execute("UPDATE events SET field_state='open' WHERE id=$1", eid)

    # Start and end a run, then soft-delete the historical run row; verify soft-deleted row is ignored
    opened = client.post(runs, headers=h, json=cmd).json()
    for invalid_state in ("legacy", "closed", "unknown"):
        with pytest.raises(asyncpg.RaiseError, match="PIXEL_FIELD_LOCKED"):
            await db_pool.execute("UPDATE events SET field_state=$2 WHERE id=$1", eid, invalid_state)
    end_req = str(uuid4())
    closed = client.patch(
        f"{runs}/{opened['run_id']}", headers=h,
        json={**cmd, "action": "end", "request_id": end_req, "expected_revision": 1},
    ).json()
    assert closed["state"] == "closed" and closed["revision"] == 2
    await db_pool.execute("UPDATE field_runs SET deleted_at=now() WHERE run_id=$1", UUID(opened["run_id"]))
    # Replaying old start request_id after soft-delete cannot masquerade as idempotent replay because expected_revision != 2
    assert client.post(runs, headers=h, json=cmd).status_code == 409

    # Soft-deleted unreferenced palette color update does not block an open run on the event
    orphan_pid = await db_pool.fetchval(
        "INSERT INTO palettes(event_id, name) VALUES($1, 'orphan') RETURNING id", eid,
    )
    orphan_cid = await db_pool.fetchval(
        "INSERT INTO palette_colors(palette_id, code, name_th, hex) VALUES($1, 'X1', 'เทา', '#888888') RETURNING id",
        orphan_pid,
    )
    await db_pool.execute("UPDATE palettes SET deleted_at=now() WHERE id=$1", orphan_pid)
    # Editing palettes invalidated field_release_id while closed; re-attest release in fixture before starting run 2
    assert await db_pool.fetchval("SELECT field_release_id FROM events WHERE id=$1", eid) is None
    cmd["release_id"] = publish_reviewed(client, eid, admin)

    opened2 = client.post(
        runs, headers=h, json={**cmd, "request_id": str(uuid4()), "expected_revision": 2},
    ).json()
    assert opened2["state"] == "open" and opened2["revision"] == 3
    await db_pool.execute("UPDATE palette_colors SET hex='#999999' WHERE id=$1", orphan_cid)

    # Drifted field_runs metadata fail-closes both field/runs/current and publish-review to 'unknown'
    await db_pool.execute("UPDATE field_runs SET queue_revision=99 WHERE run_id=$1", UUID(opened2["run_id"]))
    assert client.get(f"{runs}/current", headers=h).json()["state"] == "unknown"
    assert client.get(f"{base}/publish-review", headers=h).json()["field_state"] == "unknown"
    assert client.patch(
        f"{runs}/{opened2['run_id']}", headers=h,
        json={**cmd, "action": "end", "request_id": str(uuid4()), "expected_revision": 3},
    ).status_code == 409


@pytest.mark.parametrize("drift", ["queue", "metadata", "missing", "other_event", "version"])
async def test_start_requires_current_manifest(pilot, client, db_pool, admin, drift):
    eid, base, h, ids, cmd = pilot
    if drift == "queue":
        assert client.put(f"{base}/queue", headers=h, json={"order": ids[::-1]}).status_code == 200
    elif drift == "metadata":
        assert client.patch(base, headers=h, json={"name": "changed after release"}).status_code == 200
    elif drift == "version":
        # Simulate an inconsistent upgrade without disabling the live guard.
        await db_pool.execute("UPDATE events SET field_state='legacy' WHERE id=$1", eid)
        await db_pool.execute("UPDATE events SET published_version=published_version+1 WHERE id=$1", eid)
        await db_pool.execute("UPDATE events SET field_state='closed' WHERE id=$1", eid)
    else:
        rid = uuid4()
        if drift == "other_event":
            other = client.post("/api/v1/events", headers=h, json={"name": "Other", "slug": "other-run"})
            await db_pool.execute("""
                INSERT INTO release_manifests(release_id,event_id,published_version,content_hash,items,
                    queue,settings,stand_geometry_hash,palette_hash,created_by,request_id,review_revision)
                SELECT $1,$2,published_version,content_hash,items,queue,settings,stand_geometry_hash,
                       palette_hash,created_by,$3,review_revision FROM release_manifests WHERE release_id=$4
            """, rid, other.json()["id"], uuid4(), UUID(cmd["release_id"]))
        await db_pool.execute("UPDATE events SET field_release_id=$2 WHERE id=$1", eid, rid)
        cmd["release_id"] = str(rid)
    cmd["queue_revision"] = await db_pool.fetchval("SELECT field_queue_revision FROM events WHERE id=$1", eid)
    before = await _state(db_pool, eid)
    runs = f"{base}/field/runs"
    result = client.post(runs, headers=h, json=cmd)
    assert result.status_code == 409 and result.json()["detail"]["code"] == "FIELD_RUN_CHANGED"
    assert await _state(db_pool, eid) == before
    assert not await db_pool.fetchval("SELECT EXISTS(SELECT FROM field_runs WHERE event_id=$1)", eid)
    cmd.update(release_id=publish_reviewed(client, eid, admin), request_id=str(uuid4()))
    assert client.post(runs, headers=h, json=cmd).status_code == 200


async def test_run_flags_and_configure(pilot, client, db_pool, admin, staff):
    eid, base, h, _, cmd = pilot
    runs = f"{base}/field/runs"

    # Start with explicit intake flags (help on, collect off).
    started = client.post(runs, headers=h, json={**cmd, "collect": False, "help": True})
    assert started.status_code == 200, started.text
    opened = started.json()
    assert opened["state"] == "open" and opened["revision"] == 1
    assert opened["collect"] is False and opened["help_enabled"] is True
    run_id = opened["run_id"]
    url = f"{runs}/{run_id}"

    # Non-conductor cannot configure.
    assert client.patch(url, headers=_headers(staff), json={
        **cmd, "action": "configure", "collect": True, "help": True,
        "request_id": str(uuid4()), "expected_revision": 1,
    }).status_code == 403

    # Stale expected_revision → 409.
    assert client.patch(url, headers=h, json={
        **cmd, "action": "configure", "collect": True, "help": True,
        "request_id": str(uuid4()), "expected_revision": 0,
    }).status_code == 409

    # Configure collect back on, keeping help on.
    cfg = {
        **cmd, "action": "configure", "collect": True, "help": True,
        "request_id": str(uuid4()), "expected_revision": 1,
    }
    res = client.patch(url, headers=h, json=cfg)
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["revision"] == 2 and body["collect"] is True and body["help_enabled"] is True

    # Idempotent replay with the same request_id returns the stored result.
    assert client.patch(url, headers=h, json=cfg).json() == body

    # The revision bump keeps run.revision == events.field_revision (no drift).
    assert await db_pool.fetchval("SELECT field_revision FROM events WHERE id=$1", eid) == 2
    current = client.get(f"{runs}/current", headers=h).json()
    assert current["state"] == "open" and current["collect"] is True and current["help_enabled"] is True
