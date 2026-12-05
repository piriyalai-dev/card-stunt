from core.stand.rehearsal import Equipment, Sheet, resolve


def test_song_publication_and_seat_swap(client, designer, student):
    base = "/api/v1/stand"
    head = {"Authorization": "Bearer " + designer["token"]}
    child = {"Authorization": "Bearer " + student["token"]}
    project = client.post(base+"/projects",headers=head,json={"name":"Rehearsal","slug":"review-test"}).json()
    path = base+"/projects/"+str(project["id"])
    layout = client.post(path+"/layouts",headers=head,json={"name":"Main","rows":1,"cols":2}).json()
    root = base+"/layouts/"+str(layout["id"])
    def put(url, body):
        res = client.put(root+url, headers=head, json=body)
        assert res.status_code == 200, res.text
        return res.json()
    kit = {"items":{"plate":{"kind":"สองหน้า","states":{"front":"red","back":"white"}}},
           "seats":{"0,0":[{"item":"plate","hand":"ขวา"}]}}
    put("/equipment", {"version":1,"equipment":kit})
    move = {"item":"plate","state":"front","hand":"ขวา","action":"flip"}
    cues = [dict(signal="left",beats=8,moves={"0,0":[move]},targets={"0,0":"red"}),
            dict(signal="right",beats=8,moves={"0,1":[dict(hand="ซ้าย",action="point")]}),
            dict(signal="both",beats=8)]
    sheet = dict(title="Green",lyrics=["chant"],cues=cues)
    saved = put("/songs/0",{"sheet":sheet})
    song = "/songs/"+str(saved["id"])
    assert saved["issues"] == []
    assert client.post(root+song+"/publish?version=1",headers=head).status_code == 200
    put("/assignment",dict(code=student["student_code"],name="Student",seat="0,0"))
    put("/assignment",dict(code="other",name="Second",seat="0,1"))
    assert client.patch(path,headers=head,json={"lifecycle":"rehearsal"}).status_code==200
    viewer = base+"/review/review-test/"+str(saved["id"])
    assert client.get(viewer+"?overview=true",headers=child).status_code==403
    response=client.get(viewer,headers=child)
    assert response.status_code==200,response.text
    assert response.json()["cues"][1]["moves"]==[]
    assert "targets" not in response.text and "point" not in response.text
    sheet["title"]="Edited"
    put(song,{"sheet":sheet,"version":1})
    assert client.get(viewer,headers=child).json()["title"]=="Green"
    put("/assignment",dict(code=student["student_code"],name="Student",seat="0,1"))
    assert client.get(viewer,headers=child).json()["cues"][1]["moves"][0]["action"]=="point"
    put(song+"/overview?enabled=true",{})
    overview_data = client.get(viewer+"?overview=true",headers=child).json()
    assert "frames" in overview_data and overview_data["my_seat"] == "0,1"
    # student cannot toggle overview access
    assert client.put(root+song+"/overview?enabled=false",headers=child,json={}).status_code == 403
    put(song+"/overview?enabled=false",{})
    assert client.get(viewer+"?overview=true",headers=child).status_code==403

    # dashboard flags unpublished changes after editing published song
    dash = client.get(root+"/rehearsal", headers=head).json()
    assert dash["songs"][0]["has_unpublished_changes"] is True

    # swap seats via /swap-seats & unassign
    swap_res = client.post(root+"/swap-seats", headers=head, json={"seat_a": "0,0", "seat_b": "0,1", "reason": "test"})
    assert swap_res.status_code == 200 and swap_res.json()["swapped"] is True
    assert client.get(viewer, headers=child).json()["cues"][0]["moves"][0]["action"] == "flip"
    unassign_res = client.delete(root+"/assignment?seat=0,0", headers=head)
    assert unassign_res.status_code == 200 and unassign_res.json()["unassigned"] is True


def test_impossible_target_keeps_draft():
    sheet = Sheet(title="Test",cues=[dict(signal="Drum",beats=4,targets={"0,0":"red"})])
    _, issues = resolve(sheet,Equipment(),{"0,0"})
    assert issues


def test_green_import_preview_commit_and_retry(client, designer):
    base = "/api/v1/stand"
    headers = {"Authorization": "Bearer " + designer["token"]}
    def post(path, body):
        res = client.post(base+path, json=body, headers=headers)
        assert res.status_code in (200,201), res.text
        return res.json()
    project = post("/projects", {"name":"Green"})
    layout = post(f"/projects/{project['id']}/layouts", {"name":"Green","rows":10,"cols":15})
    path = f"/layouts/{layout['id']}/import-green"
    files = dict(songs="song_id,show_code,title,bpm,default_beats\n1,2,Green,120,8",
                 lyrics="song_id,line_no,text\n1,1,chant",
                 frames="song_id,frame_no,cue,name,lyric_line,lyric_highlight,beats\n1,1,left,left,1,chant,8",
                 grids="song_id,frame_no,row_no,"+",".join("ABCDEFGHIJKLMNO")+"\n"+
                 "\n".join(f"1,1,{r},"+",".join(["3"]*15) for r in range(1,11)))
    assert post(path, files)["new_songs"] == 1
    assert post(path+"?commit=true", files)["new_songs"] == 1
    assert post(path+"?commit=true", files)["new_songs"] == 0
    songs=client.get(base+f"/layouts/{layout['id']}/rehearsal",headers=headers).json()["songs"]
    assert len(songs)==1
    res=client.post(base+f"/layouts/{layout['id']}/songs/{songs[0]['id']}/publish?version=1",headers=headers)
    assert res.status_code == 422


def test_independent_plate_faces():
    kit = Equipment.model_validate({"items":{"plate":{"kind":"สองหน้า","states":{"front":"red","back":"white"}}},
          "seats":{"0,0":[{"hand":h,"item":"plate"} for h in ["ซ้าย","ขวา"]]}})
    moves = [dict(action="ยก",hand=h,item="plate",state=s) for h,s in [("ขวา","back"),("ซ้าย","front")]]
    sheet = Sheet(title="Two hands",cues=[dict(signal="ขึ้น",beats=4,moves={"0,0":moves}),
                                        dict(signal="ค้าง",beats=4)])
    frames, issues = resolve(sheet,kit,{"0,0"})
    assert not issues
    assert frames == [{"0,0":"white / red"}]*2


def test_green_bundle_from_directory(client, designer):
    """Optional pilot with authorized local data; no roster copied into fixtures."""
    import os
    from pathlib import Path

    import pytest

    directory = os.getenv("STAND_GREEN_TEST_DATA")
    if not directory:
        pytest.skip("Set STAND_GREEN_TEST_DATA to run the full pilot import")
    files = {name: (Path(directory) / (name + ext)).read_text(encoding="utf-8-sig")
             for name, ext in [("songs",".csv"),("lyrics",".csv"),("frames",".csv"),
                               ("grids",".csv"),("students",".json")]}
    base = "/api/v1/stand"
    headers = {"Authorization": "Bearer " + designer["token"]}
    def post(path, body):
        res = client.post(base+path,json=body,headers=headers)
        assert res.status_code in (200,201), res.text
        return res.json()
    project = post("/projects", {"name":"Green pilot"})
    layout = post(f"/projects/{project['id']}/layouts",{"rows":10,"cols":15,"name":"Green"})
    path = f"/layouts/{layout['id']}"
    pilot = post(path+"/import-green?pilot=true&commit=true", files)
    assert pilot["new_songs"] == 1 and pilot["cues"] >= 3
    for commit, expected in [(False,15),(True,15),(True,0)]:
        report = post(path+"/import-green?commit="+str(commit).lower(), files)
        assert report == dict(songs=16,new_songs=expected,cues=151,seats=150)
    dashboard = client.get(base+path+"/rehearsal",headers=headers).json()
    assert len(dashboard["songs"])==16 and len(dashboard["roster"])==150
    song = next(s for s in dashboard["songs"] if s["title"]=="ขึ้นมือ G")
    cues = client.get(base+path+f"/songs/{song['id']}",headers=headers).json()["sheet"]["cues"]
    assert len(set(c["signal"] for c in cues[:3])) == 3
    assert cues[0]["targets"]==cues[1]["targets"]==cues[2]["targets"]


# ── Phase 1 Integration Tests (1C, 1D, Synthetic Green 10x15) ─────────


def test_role_x_lifecycle_write_matrix_across_services(
    monkeypatch, client, designer, staff, admin, student
):
    from core.config import settings

    monkeypatch.setattr(settings, "STAND_STUDIO_V1_WRITES_ENABLED", True)
    base = "/api/v1/stand"
    head_h = {"Authorization": f"Bearer {designer['token']}"}
    staff_h = {"Authorization": f"Bearer {staff['token']}"}
    admin_h = {"Authorization": f"Bearer {admin['token']}"}

    project = client.post(f"{base}/projects", headers=head_h, json={"name": "Matrix"}).json()
    pid = project["id"]
    layout = client.post(
        f"{base}/projects/{pid}/layouts",
        headers=head_h,
        json={"name": "Main", "rows": 2, "cols": 2},
    ).json()
    lid = layout["id"]

    # Add staff as 'staff' and create a separate 'designer' user? Wait: test staff & admin & head
    assert (
        client.post(
            f"{base}/projects/{pid}/members",
            headers=head_h,
            json={"user_id": staff["id"], "role": "staff"},
        ).status_code
        == 201
    )

    # preparation -> staff CAN edit equipment (STAND_REHEARSAL_EDIT)
    kit = {"items": {"p": {"kind": "หน้าเดียว", "states": {"f": "#00ff00"}}}, "seats": {}}
    assert client.put(f"{base}/layouts/{lid}/equipment", headers=staff_h, json={"version": 1, "equipment": kit}).status_code == 200
    # preparation -> staff CANNOT create project-scoped prop (needs STAND_DESIGN)
    assert client.post(f"{base}/projects/{pid}/props", headers=staff_h, json={"name": "Flag", "kind": "flag"}).status_code == 403

    # Transition preparation -> rehearsal -> lockdown
    assert client.patch(f"{base}/projects/{pid}", headers=head_h, json={"lifecycle": "rehearsal"}).status_code == 200
    assert client.patch(f"{base}/projects/{pid}", headers=head_h, json={"lifecycle": "lockdown"}).status_code == 200

    # lockdown: staff CANNOT edit equipment or songs (403), but head CAN, and staff CAN call live
    assert client.put(f"{base}/layouts/{lid}/equipment", headers=staff_h, json={"version": 2, "equipment": kit}).status_code == 403
    assert client.put(f"{base}/layouts/{lid}/equipment", headers=head_h, json={"version": 2, "equipment": kit}).status_code == 200
    live_stop = client.put(
        f"{base}/layouts/{lid}/live",
        headers=staff_h,
        json={"is_active": False, "expected_seq": 0, "mode": "manual"},
    )
    assert live_stop.status_code == 200

    # Promote staff -> designer to verify designer in lockdown vs showcase
    assert (
        client.patch(
            f"{base}/projects/{pid}/members/{staff['id']}",
            headers=head_h,
            json={"role": "designer"},
        ).status_code
        == 200
    )
    # designer CAN edit props & equipment in lockdown
    prop_res = client.post(f"{base}/projects/{pid}/props", headers=staff_h, json={"name": "LockProp", "kind": "flag"})
    assert prop_res.status_code == 201

    # Transition lockdown -> showcase
    assert client.patch(f"{base}/projects/{pid}", headers=head_h, json={"lifecycle": "showcase"}).status_code == 200
    # showcase: designer is BLOCKED on project-scoped props, actions, layout, equipment, AND live!
    assert client.post(f"{base}/projects/{pid}/props", headers=staff_h, json={"name": "ShowProp", "kind": "flag"}).status_code == 403
    assert client.post(f"{base}/projects/{pid}/actions", headers=staff_h, json={"name": "Wave"}).status_code == 403
    assert client.put(f"{base}/layouts/{lid}/equipment", headers=staff_h, json={"version": 3, "equipment": kit}).status_code == 403
    assert (
        client.put(
            f"{base}/layouts/{lid}/live",
            headers=staff_h,
            json={"is_active": False, "expected_seq": 1, "mode": "manual"},
        ).status_code
        == 403
    )
    # showcase: head and system admin ARE allowed
    assert client.post(f"{base}/projects/{pid}/actions", headers=head_h, json={"name": "HeadWave"}).status_code == 201
    assert client.post(f"{base}/projects/{pid}/actions", headers=admin_h, json={"name": "AdminWave"}).status_code == 201


def test_nle_hydration_upgrade_oversized_legacy_lyric_remap_trash_and_patterns(
    monkeypatch, client, designer
):
    from uuid import uuid4
    from core.config import settings
    from routers.stand import rehearsal_router

    monkeypatch.setattr(settings, "STAND_STUDIO_V1_WRITES_ENABLED", True)

    # Every route in rehearsal_router must declare an explicit response_model
    for route in rehearsal_router.router.routes:
        assert getattr(route, "response_model", None) is not None, f"Missing response_model on {route.path}"

    base = "/api/v1/stand"
    h = {"Authorization": f"Bearer {designer['token']}"}
    project = client.post(f"{base}/projects", headers=h, json={"name": "Studio P1"}).json()
    layout = client.post(
        f"{base}/projects/{project['id']}/layouts",
        headers=h,
        json={"name": "Main", "rows": 2, "cols": 2},
    ).json()
    lid = layout["id"]
    root = f"{base}/layouts/{lid}"

    zone = client.post(
        f"{root}/zones",
        headers=h,
        json={"name": "Front", "cells": [{"row": 0, "col": 0}]},
    ).json()
    zid = zone["id"]

    # Dashboard includes 030 version + additive equipment_version/zones_version/patterns_version
    dash = client.get(f"{root}/rehearsal", headers=h).json()
    assert dash["version"] == dash["equipment_version"] == 1
    assert dash["zones_version"] == 2  # bumped on create_zone
    assert dash["patterns_version"] == 1

    # 1. Create legacy song & verify pure read-time hydration
    ck = str(uuid4())
    sheet = {
        "title": "Legacy",
        "bpm": 120,
        "meter": "4/4",
        "lyrics": ["A", "B"],
        "cues": [
            {"signal": "c1", "beats": 4, "line": 1},
            {"signal": "c2", "beats": 4, "line": 2},
        ],
    }
    saved = client.put(f"{root}/songs/0", headers=h, json={"sheet": sheet, "creation_key": ck}).json()
    sid = saved["id"]
    g1 = client.get(f"{root}/songs/{sid}", headers=h).json()
    g2 = client.get(f"{root}/songs/{sid}", headers=h).json()
    assert g1["is_timeline_persisted"] is False
    assert [c["id"] for c in g1["timeline"]["main_clips"]] == [f"legacy-clip-{sid}-0", f"legacy-clip-{sid}-1"]
    assert g1["timeline"] == g2["timeline"]

    # 2. PATCH .../meta strict lyric_line_map on legacy song (stays legacy!)
    bad_meta = client.patch(
        f"{root}/songs/{sid}/meta",
        headers=h,
        json={"version": 1, "lyrics": ["B", "A"]},  # missing lyric_line_map
    )
    assert bad_meta.status_code == 422
    assert bad_meta.json()["detail"]["code"] == "ERR-STAND-LYRIC-LINE-IN-USE"

    ok_meta = client.patch(
        f"{root}/songs/{sid}/meta",
        headers=h,
        json={"version": 1, "lyrics": ["B", "A"], "lyric_line_map": {"1": 2, "2": 1}, "show_code": "S01"},
    )
    assert ok_meta.status_code == 200
    assert ok_meta.json()["version"] == 2 and ok_meta.json()["is_timeline_persisted"] is False
    after_remap = client.get(f"{root}/songs/{sid}", headers=h).json()
    assert [c["line"] for c in after_remap["sheet"]["cues"]] == [2, 1]

    # 3. Upgrade to NLE v1 referencing zone -> blocks zone delete, seat block, and legacy PUT!
    v1_doc = {
        "schema_version": 1,
        "ticks_per_beat": 1,
        "main_clips": [
            {"id": "m1", "duration_beats": 3, "signal": "c1", "line": 2},
        ],
        "overlay_tracks": [
            {
                "id": "t1",
                "name": "ZoneOverlay",
                "order_index": 0,
                "clips": [
                    {
                        "id": "o1",
                        "start_beat": 0,
                        "duration_beats": 2,
                        "target": {"type": "zone", "zone_id": zid},
                        "move": {"action": "ตบมือ", "hand": "ซ้าย"},
                    }
                ],
            }
        ],
    }
    up = client.put(
        f"{root}/songs/{sid}",
        headers=h,
        json={"version": 2, "sheet": {**sheet, "lyrics": ["B", "A"]}, "timeline": v1_doc, "count_in_beats": 4},
    )
    assert up.status_code == 200, up.text
    assert up.json()["is_timeline_persisted"] is True
    assert up.json()["version"] == 3

    # Legacy PUT on persisted v1 -> 409 ERR-STAND-TIMELINE-UPGRADED
    legacy_again = client.put(
        f"{root}/songs/{sid}",
        headers=h,
        json={"version": 3, "sheet": sheet},
    )
    assert legacy_again.status_code == 409
    assert legacy_again.json()["detail"]["code"] == "ERR-STAND-TIMELINE-UPGRADED"

    # Zone delete blocked because timeline_meta references zid
    del_z = client.delete(f"{base}/zones/{zid}", headers=h)
    assert del_z.status_code == 409
    assert del_z.json()["detail"]["code"] == "ERR-STAND-ZONE-IN-USE"

    # v1 publish requires dependency tuple; BAR_ALIGNMENT_WARNING (3 beats in 4/4) is non-blocking!
    missing_deps = client.post(f"{root}/songs/{sid}/publish?version=3", headers=h)
    assert missing_deps.status_code == 422

    draft_v1 = client.get(f"{root}/songs/{sid}", headers=h).json()
    # Mutate zone membership -> zones_version bumps -> stale publish must 409!
    assert client.patch(f"{base}/zones/{zid}", headers=h, json={"cells": [{"row": 0, "col": 0}, {"row": 0, "col": 1}]}).status_code == 200
    stale_pub = client.post(
        f"{root}/songs/{sid}/publish",
        headers=h,
        params={
            "version": draft_v1["version"],
            "equipment_version": draft_v1["equipment_version"],
            "zones_version": draft_v1["zones_version"],
            "layout_updated_at": draft_v1["layout_updated_at"],
        },
    )
    assert stale_pub.status_code == 409
    assert stale_pub.json()["detail"]["code"] == "ERR-STAND-VERSION-CONFLICT"

    # Fresh draft GET -> publish succeeds with BAR_ALIGNMENT_WARNING
    fresh_v1 = client.get(f"{root}/songs/{sid}", headers=h).json()
    ok_pub = client.post(
        f"{root}/songs/{sid}/publish",
        headers=h,
        params={
            "version": fresh_v1["version"],
            "equipment_version": fresh_v1["equipment_version"],
            "zones_version": fresh_v1["zones_version"],
            "layout_updated_at": fresh_v1["layout_updated_at"],
        },
    )
    assert ok_pub.status_code == 200, ok_pub.text
    assert any(w["code"] == "BAR_ALIGNMENT_WARNING" for w in ok_pub.json()["warnings"])
    assert ok_pub.json()["release_id"]

    # row-sheet published & seat-preview published
    rs = client.get(f"{root}/row-sheet?source=published", headers=h)
    assert rs.status_code == 200 and len(rs.json()["songs"]) == 1
    sp = client.get(f"{root}/songs/{sid}/seat-preview?seat=0,0&source=published", headers=h)
    assert sp.status_code == 200 and sp.json()["release_id"] == ok_pub.json()["release_id"]

    # 4. Soft delete -> clears release, appears in trash, creation_key retry -> 409, restore -> draft only
    deleted = client.delete(f"{root}/songs/{sid}?version=3", headers=h)
    assert deleted.status_code == 200 and deleted.json()["version"] == 4
    trash = client.get(f"{root}/songs/trash", headers=h).json()
    assert len(trash) == 1 and trash[0]["id"] == sid and trash[0]["deleted_by"] == designer["id"]
    retry_ck = client.put(f"{root}/songs/0", headers=h, json={"sheet": sheet, "creation_key": ck})
    assert retry_ck.status_code == 409
    assert retry_ck.json()["detail"]["code"] == "ERR-STAND-DUPLICATE-DRAFT"

    restored = client.post(f"{root}/songs/{sid}/restore", headers=h, json={"version": 4})
    assert restored.status_code == 200 and restored.json()["status"] == "draft"
    dash_after = client.get(f"{root}/rehearsal", headers=h).json()
    assert dash_after["songs"][0]["published"] is False

    # 5. Oversized legacy song (260 cues) stays editable & publishable on legacy path!
    big_sheet = {
        "title": "Big Legacy",
        "bpm": 120,
        "meter": "4/4",
        "lyrics": [],
        "cues": [{"signal": f"c{i}", "beats": 4} for i in range(260)],
    }
    big_saved = client.put(f"{root}/songs/0", headers=h, json={"sheet": big_sheet}).json()
    big_get = client.get(f"{root}/songs/{big_saved['id']}", headers=h).json()
    assert big_get["timeline"] is None
    assert big_get["timeline_upgrade_blocker"]["code"] == "ERR-STAND-TIMELINE-LIMIT-EXCEEDED"
    assert client.post(f"{root}/songs/{big_saved['id']}/publish?version=1", headers=h).status_code == 200

    # 6. Patterns OCC & swap-history
    pat_ok = client.put(
        f"{root}/patterns",
        headers=h,
        json={"version": 1, "patterns": [{"id": "p1", "name": "Red", "targets": {"0,0": "#ff0000"}}]},
    )
    assert pat_ok.status_code == 200 and pat_ok.json()["patterns_version"] == 2
    assert client.put(f"{root}/patterns", headers=h, json={"version": 1, "patterns": []}).status_code == 409

    assert client.put(f"{root}/assignment", headers=h, json={"code": "S1", "name": "A", "seat": "0,0"}).status_code == 200
    assert client.post(f"{root}/swap-seats", headers=h, json={"seat_a": "0,0", "seat_b": "0,1", "reason": "height"}).status_code == 200
    hist = client.get(f"{root}/swap-history?limit=10", headers=h).json()
    assert len(hist["items"]) == 1 and hist["items"][0]["reason"] == "height"


def test_published_seat_preview_uses_frozen_layout(client, designer):
    base = "/api/v1/stand"
    headers = {"Authorization": f"Bearer {designer['token']}"}
    project = client.post(f"{base}/projects", headers=headers, json={"name": "Frozen preview"})
    assert project.status_code == 201
    layout = client.post(
        f"{base}/projects/{project.json()['id']}/layouts", headers=headers,
        json={"name": "Main", "rows": 1, "cols": 3},
    )
    assert layout.status_code == 201
    root = f"{base}/layouts/{layout.json()['id']}"
    assert client.patch(
        f"{root}/blocked-seats", headers=headers, json={"seats": [{"row": 0, "col": 2}]},
    ).status_code == 200
    song = client.put(
        f"{root}/songs/0", headers=headers,
        json={"sheet": {"title": "Rehearsal", "cues": [{"signal": "Frozen cue", "beats": 4}]}},
    )
    assert song.status_code == 200
    song_url = f"{root}/songs/{song.json()['id']}"
    assert client.post(
        f"{song_url}/publish", headers=headers, params={"version": song.json()["version"]},
    ).status_code == 200

    empty_draft = client.put(
        song_url, headers=headers,
        json={"version": song.json()["version"], "sheet": {"title": "Rehearsal", "cues": []}},
    )
    assert empty_draft.status_code == 200
    assert client.post(f"{root}/resize", headers=headers, json={"rows": 1, "cols": 4}).status_code == 200
    assert client.patch(
        f"{root}/blocked-seats", headers=headers, json={"seats": [{"row": 0, "col": 1}]},
    ).status_code == 200

    def preview(seat, source):
        return client.get(f"{song_url}/seat-preview", headers=headers, params={"seat": seat, "source": source})

    published = preview("0,1", "published")
    assert published.status_code == 200
    assert published.json()["cues"][0]["signal"] == "Frozen cue"
    assert preview("0,1", "draft").status_code == 422
    for seat in ("0,2", "0,3"):
        denied = preview(seat, "published")
        assert denied.status_code == 422
        assert denied.json()["detail"]["code"] == "ERR-STAND-SEAT-INVALID"
        assert preview(seat, "draft").status_code == 200


def test_chunked_and_shared_song_body_limits_and_write_pause(monkeypatch, client, designer):
    import json as _json
    from core.config import settings

    monkeypatch.setattr(settings, "STAND_STUDIO_V1_WRITES_ENABLED", True)
    base = "/api/v1/stand"
    h = {"Authorization": f"Bearer {designer['token']}"}
    project = client.post(f"{base}/projects", headers=h, json={"name": "Limits"}).json()
    layout = client.post(
        f"{base}/projects/{project['id']}/layouts",
        headers=h,
        json={"name": "Main", "rows": 1, "cols": 2},
    ).json()
    root = f"{base}/layouts/{layout['id']}"

    # Shrink NLE limit temporarily to test actual-byte enforcement cleanly (1 KiB)
    monkeypatch.setattr(settings, "STAND_NLE_MAX_BODY_BYTES", 1024)

    # Chunked request (no Content-Length) > NLE limit on NLE-only /patterns -> 413
    big_pat = _json.dumps({"version": 1, "patterns": [{"id": "p1", "name": "x" * 2048}]}).encode("utf-8")

    def _chunks():
        for i in range(0, len(big_pat), 256):
            yield big_pat[i : i + 256]

    res_chunked = client.put(
        f"{root}/patterns",
        headers={**h, "Content-Type": "application/json"},
        content=_chunks(),
    )
    assert res_chunked.status_code == 413
    assert res_chunked.json()["detail"]["code"] == "ERR-STAND-PAYLOAD-TOO-LARGE"

    # Shared PUT /songs/0 with timeline != null and > 1024 bytes -> 413 BEFORE compile
    big_nle = {
        "sheet": {"title": "NLE", "bpm": 120, "meter": "4/4", "lyrics": [], "cues": []},
        "timeline": {
            "schema_version": 1,
            "ticks_per_beat": 1,
            "main_clips": [{"id": "c1", "duration_beats": 4, "signal": "s" * 400} for _ in range(5)],
        },
    }
    res_nle_big = client.put(f"{root}/songs/0", headers=h, json=big_nle)
    assert res_nle_big.status_code == 413

    # Shared PUT /songs/0 with timeline=None (legacy) and > 1024 bytes (within MAX_REQUEST_BODY_MB) -> 200!
    big_legacy = {
        "sheet": {
            "title": "Legacy Big",
            "bpm": 120,
            "meter": "4/4",
            "lyrics": [],
            "cues": [{"signal": "sig-" + "a" * 300, "beats": 4} for _ in range(5)],
        }
    }
    res_leg_big = client.put(f"{root}/songs/0", headers=h, json=big_legacy)
    assert res_leg_big.status_code == 200

    # STAND_WRITES_PAUSED blocks writes with 503 while reads remain 200
    monkeypatch.setattr(settings, "STAND_WRITES_PAUSED", True)
    assert client.get(f"{root}/rehearsal", headers=h).status_code == 200
    paused = client.put(f"{root}/songs/0", headers=h, json=big_legacy)
    assert paused.status_code == 503
    assert paused.json()["detail"]["code"] == "ERR-STAND-WRITES-PAUSED"


def test_synthetic_green_10x15_show_code_reorder_and_tombstone_collision(client, designer):
    """Always-run synthetic Green 10x15 compatibility fixture (no real PII)."""
    base = "/api/v1/stand"
    h = {"Authorization": f"Bearer {designer['token']}"}
    project = client.post(f"{base}/projects", headers=h, json={"name": "Synthetic Green"}).json()
    layout = client.post(
        f"{base}/projects/{project['id']}/layouts",
        headers=h,
        json={"name": "Green 10x15", "rows": 10, "cols": 15},
    ).json()
    root = f"{base}/layouts/{layout['id']}"

    grid_header = "song_id,frame_no,row_no," + ",".join("ABCDEFGHIJKLMNO")
    grid_rows = []
    for sid, frames_n in [("1", 2), ("2", 1)]:
        for fn in range(1, frames_n + 1):
            for r in range(1, 11):
                grid_rows.append(f"{sid},{fn},{r}," + ",".join(["3"] * 15))

    files = {
        "songs": "song_id,show_code,title,bpm,default_beats\n1,14-15,ขึ้นมือ G,180,8\n2,02,เพลงเปิด,120,8",
        "lyrics": "song_id,line_no,text\n1,1,คำร้องหนึ่ง\n2,1,เปิดงาน",
        "frames": (
            "song_id,frame_no,cue,name,lyric_line,lyric_highlight,beats\n"
            "1,1,สัญญาณ A,A,1,คำร้อง,8\n"
            "1,2,สัญญาณ B,B,1,หนึ่ง,8\n"
            "2,1,เริ่ม,เริ่ม,1,เปิด,8"
        ),
        "grids": "\n".join([grid_header] + grid_rows),
        "students": "[]",
    }

    rep = client.post(f"{root}/import-green?commit=true", headers=h, json=files)
    assert rep.status_code == 200, rep.text
    assert rep.json() == {"songs": 2, "new_songs": 2, "cues": 3, "seats": 0}

    dash = client.get(f"{root}/rehearsal", headers=h).json()
    # Ordered by parsed show_code seed: 02 (order 2) then 14-15 (order 14)
    assert [s["show_code"] for s in dash["songs"]] == ["02", "14-15"]
    s_first, s_second = dash["songs"][0]["id"], dash["songs"][1]["id"]

    # Identical targets with distinct signals & movement_confirmed=False preserved
    g = client.get(f"{root}/songs/{s_second}", headers=h).json()
    cues = g["sheet"]["cues"]
    assert cues[0]["signal"] != cues[1]["signal"]
    assert cues[0]["targets"] == cues[1]["targets"]
    assert cues[0]["movement_confirmed"] is False

    # Drag-reorder updates canonical order_index independently of show_code
    assert client.put(
        f"{root}/song-order",
        headers=h,
        json={"ids": [s_second, s_first], "previous": [s_first, s_second]},
    ).status_code == 200
    reordered = client.get(f"{root}/rehearsal", headers=h).json()["songs"]
    assert [s["id"] for s in reordered] == [s_second, s_first]
    assert [s["show_code"] for s in reordered] == ["14-15", "02"]

    # Soft-delete song 1 -> re-importing reports deleted_song_exists cleanly
    assert client.delete(f"{root}/songs/{s_second}?version=1", headers=h).status_code == 200
    rep2 = client.post(f"{root}/import-green?commit=true", headers=h, json=files).json()
    assert rep2["new_songs"] == 0
    assert len(rep2["deleted_song_exists"]) == 1
    assert rep2["deleted_song_exists"][0]["song_id"] == s_second


def test_song_read_out_roundtrips_additive_metadata_fields(client, designer):
    """Phase 2C Decision 1 Option A: GET /songs/{song} returns kind/subtitle/notes/default_beats."""
    base = "/api/v1/stand"
    h = {"Authorization": f"Bearer {designer['token']}"}
    project = client.post(f"{base}/projects", headers=h, json={"name": "Meta Roundtrip"}).json()
    layout = client.post(
        f"{base}/projects/{project['id']}/layouts",
        headers=h,
        json={"name": "Main", "rows": 2, "cols": 2},
    ).json()
    root = f"{base}/layouts/{layout['id']}"

    saved = client.put(
        f"{root}/songs/0",
        headers=h,
        json={
            "version": 0,
            "sheet": {
                "title": "เพลงเปิด",
                "bpm": 120,
                "meter": "4/4",
                "lyrics": ["บรรทัดหนึ่ง"],
                "cues": [{"signal": "เริ่ม", "kind": "นับ", "beats": 8, "moves": {}, "targets": {}}],
            },
        },
    )
    assert saved.status_code == 200, saved.text
    sid = saved.json()["id"]

    patched = client.patch(
        f"{root}/songs/{sid}/meta",
        headers=h,
        json={
            "version": saved.json()["version"],
            "show_code": "01-A",
            "kind": "transition",
            "subtitle": "ท่อนอินโทร",
            "notes": "ตีกลอง 4 ครั้งก่อนเริ่ม",
            "default_beats": 12,
            "count_in_beats": 4,
            "meter": "6/8",
        },
    )
    assert patched.status_code == 200, patched.text

    fetched = client.get(f"{root}/songs/{sid}", headers=h)
    assert fetched.status_code == 200, fetched.text
    body = fetched.json()
    assert body["show_code"] == "01-A"
    assert body["kind"] == "transition"
    assert body["subtitle"] == "ท่อนอินโทร"
    assert body["notes"] == "ตีกลอง 4 ครั้งก่อนเริ่ม"
    assert body["default_beats"] == 12
    assert body["count_in_beats"] == 4
    assert body["sheet"]["meter"] == "6/8"
