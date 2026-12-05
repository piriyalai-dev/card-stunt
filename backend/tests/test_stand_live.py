"""Integration tests สำหรับ Release-Pinned Live Sync และ Hardened Student Review (Subphase 1E)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from core.config import settings


def _h(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _setup_live_world(client, designer, staff, student):
    base = "/api/v1/stand"
    head_h = _h(designer["token"])
    project = client.post(
        f"{base}/projects",
        headers=head_h,
        json={"name": "Live Show", "slug": "live-show"},
    ).json()
    pid = project["id"]
    # Add staff as staff role
    assert (
        client.post(
            f"{base}/projects/{pid}/members",
            headers=head_h,
            json={"user_id": staff["id"], "role": "staff"},
        ).status_code
        == 201
    )
    layout1 = client.post(
        f"{base}/projects/{pid}/layouts",
        headers=head_h,
        json={"name": "L1", "rows": 1, "cols": 2},
    ).json()
    layout2 = client.post(
        f"{base}/projects/{pid}/layouts",
        headers=head_h,
        json={"name": "L2", "rows": 1, "cols": 2},
    ).json()
    l1 = layout1["id"]
    l2 = layout2["id"]

    kit = {
        "items": {"plate": {"kind": "สองหน้า", "states": {"front": "#00ff00", "back": "#ffffff"}}},
        "seats": {"0,0": [{"item": "plate", "hand": "ขวา"}]},
    }
    assert client.put(f"{base}/layouts/{l1}/equipment", headers=head_h, json={"version": 1, "equipment": kit}).status_code == 200
    assert client.put(f"{base}/layouts/{l2}/equipment", headers=head_h, json={"version": 1, "equipment": kit}).status_code == 200

    move = {"item": "plate", "state": "front", "hand": "ขวา", "action": "flip"}
    sheet = {
        "title": "Song One",
        "bpm": 120,
        "meter": "4/4",
        "lyrics": ["บรรทัดหนึ่ง"],
        "cues": [
            {"signal": "cue-0", "beats": 4, "moves": {"0,0": [move]}, "targets": {"0,0": "#00ff00"}},
            {"signal": "cue-1", "beats": 4},
        ],
    }
    s1 = client.put(f"{base}/layouts/{l1}/songs/0", headers=head_h, json={"sheet": sheet}).json()
    pub1 = client.post(f"{base}/layouts/{l1}/songs/{s1['id']}/publish?version=1", headers=head_h).json()
    assert pub1["published"] is True and pub1["release_id"]

    s2 = client.put(f"{base}/layouts/{l2}/songs/0", headers=head_h, json={"sheet": {**sheet, "title": "Song Two"}}).json()
    pub2 = client.post(f"{base}/layouts/{l2}/songs/{s2['id']}/publish?version=1", headers=head_h).json()
    assert pub2["published"] is True and pub2["release_id"]

    assert client.patch(f"{base}/projects/{pid}", headers=head_h, json={"lifecycle": "rehearsal"}).status_code == 200
    assert client.put(
        f"{base}/layouts/{l1}/assignment",
        headers=head_h,
        json={"code": student["student_code"], "name": "Student", "seat": "0,0"},
    ).status_code == 200

    return {
        "base": base,
        "pid": pid,
        "l1": l1,
        "l2": l2,
        "s1": s1["id"],
        "r1": pub1["release_id"],
        "s2": s2["id"],
        "r2": pub2["release_id"],
        "head_h": head_h,
        "staff_h": _h(staff["token"]),
        "child_h": _h(student["token"]),
        "sheet": sheet,
    }


@pytest.mark.asyncio
async def test_live_conductor_release_pinning_heartbeat_and_takeover(
    monkeypatch, client, db_pool, designer, staff, student
):
    monkeypatch.setattr(settings, "STAND_STUDIO_V1_WRITES_ENABLED", True)
    w = _setup_live_world(client, designer, staff, student)
    base, l1, s1, r1 = w["base"], w["l1"], w["s1"], w["r1"]

    # Default inactive state when no row exists
    st0 = client.get(f"{base}/layouts/{l1}/live", headers=w["head_h"])
    assert st0.status_code == 200
    assert st0.json()["is_active"] is False and st0.json()["seq"] == 0

    # Edit draft after publish; GET .../release must still return immutable published snapshot!
    draft_sheet = {**w["sheet"], "title": "Draft Renamed"}
    assert client.put(
        f"{base}/layouts/{l1}/songs/{s1}",
        headers=w["head_h"],
        json={"sheet": draft_sheet, "version": 1},
    ).status_code == 200
    rel_res = client.get(f"{base}/layouts/{l1}/songs/{s1}/release", headers=w["head_h"])
    assert rel_res.status_code == 200
    assert rel_res.headers.get("cache-control") == "private, no-store"
    assert rel_res.json()["release_id"] == r1
    assert rel_res.json()["sheet"]["title"] == "Song One"

    # Out-of-range frame_index -> 422
    bad_idx = client.put(
        f"{base}/layouts/{l1}/live",
        headers=w["head_h"],
        json={
            "song_id": s1,
            "expected_release_id": r1,
            "frame_index": 99,
            "is_active": True,
            "mode": "manual",
            "expected_seq": 0,
        },
    )
    assert bad_idx.status_code == 422
    assert bad_idx.json()["detail"]["code"] == "ERR-STAND-LIVE-INVALID"

    # Wrong release_id -> 409 ERR-STAND-LIVE-RELEASE-MISMATCH
    bad_rel = client.put(
        f"{base}/layouts/{l1}/live",
        headers=w["head_h"],
        json={
            "song_id": s1,
            "expected_release_id": "00000000-0000-4000-8000-000000000000",
            "frame_index": 0,
            "is_active": True,
            "mode": "manual",
            "expected_seq": 0,
        },
    )
    assert bad_rel.status_code == 409
    assert bad_rel.json()["detail"]["code"] == "ERR-STAND-LIVE-RELEASE-MISMATCH"

    # Start live with valid release_id -> seq becomes 1
    started = client.put(
        f"{base}/layouts/{l1}/live",
        headers=w["head_h"],
        json={
            "song_id": s1,
            "expected_release_id": r1,
            "frame_index": 0,
            "is_active": True,
            "mode": "manual",
            "expected_seq": 0,
        },
    )
    assert started.status_code == 200, started.text
    assert started.json()["seq"] == 1 and started.json()["release_id"] == r1

    # Single-release live lock: publish blocked while active and non-stale
    blocked_pub = client.post(
        f"{base}/layouts/{l1}/songs/{s1}/publish?version=2", headers=w["head_h"]
    )
    assert blocked_pub.status_code == 409
    assert blocked_pub.json()["detail"]["code"] == "ERR-STAND-LIVE-SONG-ACTIVE"

    # Same actor heartbeat with wrong seq or wrong release -> 409 and heartbeat_at unchanged
    async with db_pool.acquire() as conn:
        hb_before = await conn.fetchval(
            "SELECT heartbeat_at FROM stand.live_state WHERE layout_id = $1", l1
        )
    bad_hb_seq = client.post(
        f"{base}/layouts/{l1}/live/heartbeat",
        headers=w["head_h"],
        json={"expected_seq": 99, "expected_release_id": r1},
    )
    assert bad_hb_seq.status_code == 409
    assert bad_hb_seq.json()["detail"]["code"] == "ERR-STAND-LIVE-SEQ-CONFLICT"

    bad_hb_rel = client.post(
        f"{base}/layouts/{l1}/live/heartbeat",
        headers=w["head_h"],
        json={"expected_seq": 1, "expected_release_id": "00000000-0000-4000-8000-000000000000"},
    )
    assert bad_hb_rel.status_code == 409
    assert bad_hb_rel.json()["detail"]["code"] == "ERR-STAND-LIVE-RELEASE-MISMATCH"

    async with db_pool.acquire() as conn:
        hb_after_bad = await conn.fetchval(
            "SELECT heartbeat_at FROM stand.live_state WHERE layout_id = $1", l1
        )
    assert hb_after_bad == hb_before

    # Valid heartbeat updates heartbeat_at WITHOUT incrementing seq
    ok_hb = client.post(
        f"{base}/layouts/{l1}/live/heartbeat",
        headers=w["head_h"],
        json={"expected_seq": 1, "expected_release_id": r1},
    )
    assert ok_hb.status_code == 200
    assert ok_hb.json()["seq"] == 1

    # Second conductor (staff) without takeover -> 409 ERR-STAND-LIVE-CONTROLLED-BY-OTHER
    other_denied = client.put(
        f"{base}/layouts/{l1}/live",
        headers=w["staff_h"],
        json={
            "song_id": s1,
            "expected_release_id": r1,
            "frame_index": 1,
            "is_active": True,
            "mode": "hold",
            "expected_seq": 1,
            "takeover": False,
        },
    )
    assert other_denied.status_code == 409
    assert other_denied.json()["detail"]["code"] == "ERR-STAND-LIVE-CONTROLLED-BY-OTHER"

    # With takeover=True -> succeeds, seq becomes 2
    taken = client.put(
        f"{base}/layouts/{l1}/live",
        headers=w["staff_h"],
        json={
            "song_id": s1,
            "expected_release_id": r1,
            "frame_index": 1,
            "is_active": True,
            "mode": "hold",
            "expected_seq": 1,
            "takeover": True,
        },
    )
    assert taken.status_code == 200
    assert taken.json()["seq"] == 2 and taken.json()["controller_id"] == staff["id"]

    # Stop requires matching expected_release_id
    bad_stop = client.put(
        f"{base}/layouts/{l1}/live",
        headers=w["staff_h"],
        json={
            "song_id": None,
            "expected_release_id": None,
            "frame_index": 0,
            "is_active": False,
            "mode": "manual",
            "expected_seq": 2,
        },
    )
    assert bad_stop.status_code == 409
    assert bad_stop.json()["detail"]["code"] == "ERR-STAND-LIVE-RELEASE-MISMATCH"

    ok_stop = client.put(
        f"{base}/layouts/{l1}/live",
        headers=w["staff_h"],
        json={
            "song_id": None,
            "expected_release_id": r1,
            "frame_index": 0,
            "is_active": False,
            "mode": "manual",
            "expected_seq": 2,
        },
    )
    assert ok_stop.status_code == 200
    assert ok_stop.json()["is_active"] is False and ok_stop.json()["seq"] == 3

    # Publish now succeeds after stop and assigns a new UUIDv4 release_id
    repub = client.post(
        f"{base}/layouts/{l1}/songs/{s1}/publish?version=2", headers=w["head_h"]
    )
    assert repub.status_code == 200
    assert repub.json()["release_id"] != r1


@pytest.mark.asyncio
async def test_live_rejects_project_wide_choreography_null_layout(
    monkeypatch, client, db_pool, designer, staff, student
):
    monkeypatch.setattr(settings, "STAND_STUDIO_V1_WRITES_ENABLED", True)
    w = _setup_live_world(client, designer, staff, student)
    async with db_pool.acquire() as conn:
        choreo_id = await conn.fetchval(
            """
            INSERT INTO stand.songs(project_id, layout_id, code, title, kind, release, status)
            VALUES($1, NULL, 'choreo-1', 'Choreo', 'choreography',
                   '{"release_id":"11111111-1111-4111-8111-111111111111","sheet":{"title":"Choreo","cues":[]},"frames":[{}]}'::jsonb,
                   'published')
            RETURNING id
            """,
            w["pid"],
        )
    res = client.put(
        f"{w['base']}/layouts/{w['l1']}/live",
        headers=w["head_h"],
        json={
            "song_id": choreo_id,
            "expected_release_id": "11111111-1111-4111-8111-111111111111",
            "frame_index": 0,
            "is_active": True,
            "mode": "manual",
            "expected_seq": 0,
        },
    )
    assert res.status_code == 422
    assert res.json()["detail"]["code"] == "ERR-STAND-LIVE-INVALID"


@pytest.mark.asyncio
async def test_student_review_zero_seat_403_overview_allowlist_and_multilayout_live(
    monkeypatch, client, db_pool, designer, staff, student
):
    monkeypatch.setattr(settings, "STAND_STUDIO_V1_WRITES_ENABLED", True)
    w = _setup_live_world(client, designer, staff, student)
    base, l1, l2, s1, r1 = w["base"], w["l1"], w["l2"], w["s1"], w["r1"]

    # Zero-seat user (staff has no seat assignment) must receive 403 WITHOUT leaking project.name!
    zero_home = client.get(f"{base}/review/live-show", headers=w["staff_h"])
    assert zero_home.status_code == 403
    assert zero_home.json()["detail"]["code"] == "ERR-STAND-FORBIDDEN"
    assert "Live Show" not in zero_home.text

    zero_live = client.get(f"{base}/review/live-show/live", headers=w["staff_h"])
    assert zero_live.status_code == 403

    # Route precedence: /review/{slug}/live must NEVER hit {song:int}
    poll_l1 = client.get(f"{base}/review/live-show/live?layout_id={l1}", headers=w["child_h"])
    assert poll_l1.status_code == 200, poll_l1.text
    assert poll_l1.json()["layout_id"] == l1
    assert poll_l1.json()["my_seat_key"] == "0,0"

    # Explicit unauthorized layout_id -> 403
    poll_l2_denied = client.get(f"{base}/review/live-show/live?layout_id={l2}", headers=w["child_h"])
    assert poll_l2_denied.status_code == 403

    # Assign student to second layout too -> omitted layout_id returns map of both active layouts
    assert client.put(
        f"{base}/layouts/{l2}/assignment",
        headers=w["head_h"],
        json={"code": student["student_code"], "name": "Student", "seat": "0,1"},
    ).status_code == 200
    poll_map = client.get(f"{base}/review/live-show/live", headers=w["child_h"])
    assert poll_map.status_code == 200
    layouts_map = poll_map.json()["layouts"]
    assert set(layouts_map.keys()) == {str(l1), str(l2)}
    assert layouts_map[str(l1)]["my_seat_key"] == "0,0"
    assert layouts_map[str(l2)]["my_seat_key"] == "0,1"

    # Start live on l1 and verify student poll sees exact release_id & frame_index
    assert client.put(
        f"{base}/layouts/{l1}/live",
        headers=w["head_h"],
        json={
            "song_id": s1,
            "expected_release_id": r1,
            "frame_index": 1,
            "is_active": True,
            "mode": "manual",
            "expected_seq": 0,
        },
    ).status_code == 200
    poll_active = client.get(f"{base}/review/live-show/live?layout_id={l1}", headers=w["child_h"]).json()
    assert poll_active["is_active"] is True
    assert poll_active["song_id"] == s1
    assert poll_active["release_id"] == r1
    assert poll_active["frame_index"] == 1
    assert poll_active["seq"] == 1

    # Strict 8-field allowlist on ?overview=true
    assert client.put(f"{base}/layouts/{l1}/songs/{s1}/overview?enabled=true", headers=w["head_h"]).status_code == 200
    ov = client.get(f"{base}/review/live-show/{s1}?overview=true", headers=w["child_h"])
    assert ov.status_code == 200
    ov_data = ov.json()
    assert set(ov_data.keys()) == {
        "release_id",
        "published_version",
        "rows",
        "cols",
        "row_direction",
        "col_direction",
        "frames",
        "my_seat",
    }
    assert ov_data["release_id"] == r1
    assert "sheet" not in ov_data and "equipment" not in ov_data

    # Student seat_sheet includes additive release_id & metadata
    sheet_res = client.get(f"{base}/review/live-show/{s1}", headers=w["child_h"]).json()
    assert sheet_res["release_id"] == r1
    assert sheet_res["my_seat_key"] == "0,0"
    assert sheet_res["layout_id"] == l1

    # Mark live_state stale (> 120s) -> student sees is_stale=True AND publish is allowed
    async with db_pool.acquire() as conn:
        stale_ts = datetime.now(timezone.utc) - timedelta(seconds=300)
        await conn.execute(
            "UPDATE stand.live_state SET heartbeat_at = $1, updated_at = $1 WHERE layout_id = $2",
            stale_ts,
            l1,
        )
    stale_poll = client.get(f"{base}/review/live-show/live?layout_id={l1}", headers=w["child_h"]).json()
    assert stale_poll["is_stale"] is True
    assert client.post(f"{base}/layouts/{l1}/songs/{s1}/publish?version=1", headers=w["head_h"]).status_code == 200


@pytest.mark.asyncio
async def test_student_live_poll_rate_limit(monkeypatch, client, designer, staff, student):
    monkeypatch.setattr(settings, "STAND_STUDIO_V1_WRITES_ENABLED", True)
    w = _setup_live_world(client, designer, staff, student)
    url = f"{w['base']}/review/live-show/live?layout_id={w['l1']}"
    # 60 req/min allowed, 61st returns 429 ERR-STAND-RATE-LIMITED
    for _ in range(60):
        res = client.get(url, headers=w["child_h"])
        assert res.status_code == 200
    over = client.get(url, headers=w["child_h"])
    assert over.status_code == 429
    assert over.json()["detail"]["code"] == "ERR-STAND-RATE-LIMITED"
