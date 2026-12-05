"""Real PostgreSQL multi-connection concurrency tests (Subphase 1G, ROADMAP Phase 1 Gate)."""

from __future__ import annotations

import asyncio

import pytest

from core.config import settings
from core.stand.errors import StandError
from core.stand.rollout import verify_031_activation_ready
from models.stand.rehearsal_schemas import (
    Cue,
    Equipment,
    Item,
    KitEdit,
    LiveHeartbeatRequest,
    LiveUpdateRequest,
    Move,
    Sheet,
    SongEdit,
)
from models.stand.timeline_schemas import (
    BaseStateClip,
    OverlayClip,
    OverlayTrack,
    TargetSelector,
    TimelineSourceDoc,
)
from services.stand import layouts_service, projects_service, rehearsal_service


async def _seed_concurrency_world(db_pool, head_id: int, staff_id: int):
    proj = await projects_service.create_project(db_pool, head_id, {"name": "Conc"})
    pid = proj["id"]
    await projects_service.add_member(
        db_pool, head_id, pid, {"user_id": staff_id, "role": "staff"}
    )
    layout = await layouts_service.create_layout(
        db_pool, head_id, pid, {"name": "Main", "rows": 2, "cols": 2}
    )
    lid = layout["id"]
    zone = await layouts_service.create_zone(
        db_pool, head_id, lid, {"name": "Z1", "cells": [{"row": 0, "col": 0}]}
    )
    zid = zone["id"]

    kit = Equipment(
        items={"plate": Item(kind="สองหน้า", states={"front": "#00ff00", "back": "#ffffff"})},
        seats={"0,0": [{"item": "plate", "hand": "ขวา"}]},
    )
    await rehearsal_service.save_equipment(db_pool, head_id, lid, KitEdit(version=1, equipment=kit))
    doc = TimelineSourceDoc(
        main_clips=[
            BaseStateClip(
                id="m1",
                duration_beats=4,
                signal="start",
                moves={"0,0": [Move(action="flip", hand="ขวา", item="plate", state="front")]},
                targets={"0,0": "#00ff00"},
            )
        ]
    )
    saved = await rehearsal_service.save_song(
        db_pool,
        head_id,
        lid,
        0,
        SongEdit(sheet=Sheet(title="S1", bpm=120, meter="4/4", cues=[]), timeline=doc),
    )
    sid = saved["id"]
    draft = await rehearsal_service.get_song(db_pool, head_id, lid, sid)
    pub = await rehearsal_service.publish_song(
        db_pool,
        head_id,
        lid,
        sid,
        draft["version"],
        equipment_version=draft["equipment_version"],
        zones_version=draft["zones_version"],
        layout_updated_at=draft["layout_updated_at"],
    )
    await projects_service.update_project(db_pool, head_id, pid, {"lifecycle": "rehearsal"})
    return pid, lid, zid, sid, pub["release_id"], draft, kit


@pytest.mark.asyncio
async def test_concurrent_first_live_activation_vs_publish(monkeypatch, db_pool, designer, staff):
    monkeypatch.setattr(settings, "STAND_STUDIO_V1_WRITES_ENABLED", True)
    pid, lid, _zid, sid, rid, draft, _kit = await _seed_concurrency_world(
        db_pool, designer["id"], staff["id"]
    )

    async def do_live():
        return await rehearsal_service.put_live_state(
            db_pool,
            designer["id"],
            lid,
            LiveUpdateRequest(
                song_id=sid,
                expected_release_id=rid,
                frame_index=0,
                is_active=True,
                mode="manual",
                expected_seq=0,
            ),
        )

    async def do_publish():
        return await rehearsal_service.publish_song(
            db_pool,
            designer["id"],
            lid,
            sid,
            draft["version"],
            equipment_version=draft["equipment_version"],
            zones_version=draft["zones_version"],
            layout_updated_at=draft["layout_updated_at"],
        )

    results = await asyncio.gather(do_live(), do_publish(), return_exceptions=True)
    # Exactly one succeeds and the other gets a clean 409 conflict (zero deadlocks, zero mismatched live_state!)
    errors = [r for r in results if isinstance(r, Exception)]
    successes = [r for r in results if not isinstance(r, Exception)]
    assert len(successes) == 1 and len(errors) == 1
    assert isinstance(errors[0], StandError) and errors[0].status_code == 409
    assert errors[0].code in ("ERR-STAND-LIVE-SONG-ACTIVE", "ERR-STAND-LIVE-RELEASE-MISMATCH")

    # Verify DB invariant: if live is active, live.release_id MUST equal song.release->>'release_id'
    async with db_pool.acquire() as conn:
        live = await conn.fetchrow("SELECT is_active, release_id FROM stand.live_state WHERE layout_id = $1", lid)
        song_rid = await conn.fetchval("SELECT release->>'release_id' FROM stand.songs WHERE id = $1", sid)
        if live and live["is_active"]:
            assert live["release_id"] == song_rid


@pytest.mark.asyncio
@pytest.mark.parametrize("contender", [None, "heartbeat", "takeover"])
async def test_republish_after_stale_live(monkeypatch, db_pool, designer, staff, contender):
    monkeypatch.setattr(settings, "STAND_STUDIO_V1_WRITES_ENABLED", True)
    _pid, lid, _zid, sid, rid, draft, _kit = await _seed_concurrency_world(
        db_pool, designer["id"], staff["id"]
    )
    await rehearsal_service.put_live_state(
        db_pool,
        designer["id"],
        lid,
        LiveUpdateRequest(
            song_id=sid,
            expected_release_id=rid,
            frame_index=0,
            is_active=True,
            mode="manual",
            expected_seq=0,
        ),
    )
    assert await db_pool.execute(
        "UPDATE stand.live_state SET heartbeat_at = NOW() - INTERVAL '1 day' WHERE layout_id = $1",
        lid,
    ) == "UPDATE 1"

    async def do_hb():
        return await rehearsal_service.post_live_heartbeat(
            db_pool,
            designer["id"],
            lid,
            LiveHeartbeatRequest(expected_seq=1, expected_release_id=rid),
        )

    async def do_takeover():
        return await rehearsal_service.put_live_state(
            db_pool,
            staff["id"],
            lid,
            LiveUpdateRequest(
                song_id=sid,
                expected_release_id=rid,
                frame_index=0,
                is_active=True,
                mode="hold",
                expected_seq=1,
                takeover=True,
            ),
        )

    async def do_publish():
        return await rehearsal_service.publish_song(
            db_pool, designer["id"], lid, sid, draft["version"],
            equipment_version=draft["equipment_version"],
            zones_version=draft["zones_version"],
            layout_updated_at=draft["layout_updated_at"],
        )

    if contender:
        contest = do_hb() if contender == "heartbeat" else do_takeover()
        published, live_write = await asyncio.gather(do_publish(), contest, return_exceptions=True)
        if isinstance(published, Exception):
            assert isinstance(published, StandError) and published.code == "ERR-STAND-LIVE-SONG-ACTIVE"
            assert not isinstance(live_write, Exception)
        else:
            assert isinstance(live_write, StandError) and live_write.status_code == 409
    else:
        published = await do_publish()

    async with db_pool.acquire() as conn:
        live = await conn.fetchrow(
            "SELECT is_active, song_id, release_id, seq, heartbeat_at FROM stand.live_state WHERE layout_id = $1",
            lid,
        )
        stored_release = await conn.fetchval("SELECT release->>'release_id' FROM stand.songs WHERE id = $1", sid)
        if isinstance(published, Exception):
            assert live["is_active"] and live["release_id"] == stored_release == rid
        else:
            assert stored_release == published["release_id"] != rid
            assert dict(live) == dict(is_active=False, song_id=None, release_id=None, seq=2, heartbeat_at=None)
        assert (await verify_031_activation_ready(conn))["ok"]


@pytest.mark.asyncio
async def test_concurrent_zone_delete_vs_save_song_v1(monkeypatch, db_pool, designer, staff):
    monkeypatch.setattr(settings, "STAND_STUDIO_V1_WRITES_ENABLED", True)
    _pid, lid, zid, sid, _rid, _draft, _kit = await _seed_concurrency_world(
        db_pool, designer["id"], staff["id"]
    )
    doc_with_zone = TimelineSourceDoc(
        main_clips=[BaseStateClip(id="m1", duration_beats=4, signal="s")],
        overlay_tracks=[
            OverlayTrack(
                id="t1",
                name="Z",
                clips=[
                    OverlayClip(
                        id="o1",
                        start_beat=0,
                        duration_beats=2,
                        target=TargetSelector(type="zone", zone_id=zid),
                        move=Move(action="clap", hand="ซ้าย"),
                    )
                ],
            )
        ],
    )

    async def do_del_zone():
        return await layouts_service.delete_zone(db_pool, designer["id"], zid)

    async def do_save_zone_song():
        return await rehearsal_service.save_song(
            db_pool,
            designer["id"],
            lid,
            sid,
            SongEdit(
                version=1,
                sheet=Sheet(title="S1", bpm=120, meter="4/4", cues=[]),
                timeline=doc_with_zone,
            ),
        )

    results = await asyncio.gather(do_del_zone(), do_save_zone_song(), return_exceptions=True)
    # Exactly one wins cleanly: either zone deleted first (save gets 422) or save won first (delete gets 409)
    errors = [r for r in results if isinstance(r, Exception)]
    assert len(errors) == 1
    assert isinstance(errors[0], StandError) and errors[0].code in (
        "ERR-STAND-ZONE-IN-USE",
        "ERR-STAND-CLIP-TARGET-INVALID",
    )


@pytest.mark.asyncio
async def test_concurrent_dependency_drift_vs_v1_publish(monkeypatch, db_pool, designer, staff):
    monkeypatch.setattr(settings, "STAND_STUDIO_V1_WRITES_ENABLED", True)
    _pid, lid, zid, sid, _rid, draft, _kit = await _seed_concurrency_world(
        db_pool, designer["id"], staff["id"]
    )

    async def do_zone_edit():
        return await layouts_service.update_zone(
            db_pool, designer["id"], zid, {"cells": [{"row": 0, "col": 0}, {"row": 0, "col": 1}]}
        )

    async def do_pub():
        return await rehearsal_service.publish_song(
            db_pool,
            designer["id"],
            lid,
            sid,
            draft["version"],
            equipment_version=draft["equipment_version"],
            zones_version=draft["zones_version"],
            layout_updated_at=draft["layout_updated_at"],
        )

    r_zone, r_pub = await asyncio.gather(do_zone_edit(), do_pub(), return_exceptions=True)
    assert not isinstance(r_zone, Exception)
    # If zone edit committed before publish, publish MUST get 409 ERR-STAND-VERSION-CONFLICT
    if isinstance(r_pub, Exception):
        assert isinstance(r_pub, StandError) and r_pub.code == "ERR-STAND-VERSION-CONFLICT"


@pytest.mark.asyncio
async def test_concurrent_lifecycle_lockdown_vs_staff_write_no_deadlock(
    monkeypatch, db_pool, designer, staff
):
    """Project -> Layout -> Child lock order guarantees zero deadlocks between lifecycle transition & staff write."""
    monkeypatch.setattr(settings, "STAND_STUDIO_V1_WRITES_ENABLED", True)
    pid, lid, _zid, _sid, _rid, _draft, kit = await _seed_concurrency_world(
        db_pool, designer["id"], staff["id"]
    )

    async def do_lockdown():
        return await projects_service.update_project(
            db_pool, designer["id"], pid, {"lifecycle": "lockdown"}
        )

    async def do_staff_equip():
        return await rehearsal_service.save_equipment(
            db_pool, staff["id"], lid, KitEdit(version=2, equipment=kit)
        )

    r_lock, r_write = await asyncio.gather(do_lockdown(), do_staff_equip(), return_exceptions=True)
    assert not isinstance(r_lock, Exception) and r_lock["lifecycle"] == "lockdown"
    # Staff write either serialized before lockdown (version 3) OR after lockdown (403 ERR-STAND-FORBIDDEN)
    if isinstance(r_write, Exception):
        assert isinstance(r_write, StandError) and r_write.status_code == 403
    else:
        assert r_write == 3
