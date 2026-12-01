"""Timeline — frames + tracks/clips + lyrics + my-cues (seat-scoped, cheering)."""
import pytest


def _h(token):
    return {"Authorization": f"Bearer {token}"}


async def _setup(client, admin, student):
    """cheering event + stand 3×4 + props/actions/section/zone/roster/student seat (0,0)."""
    h = client.post("/api/v1/houses", json={"name": "เขียว"}, headers=_h(admin["token"])).json()
    ev = client.post("/api/v1/events",
                     json={"name": "แสตน 70", "project_mode": "cheering_stand", "house_id": h["id"]},
                     headers=_h(admin["token"])).json()
    stand = client.post(f"/api/v1/events/{ev['id']}/stands",
                        json={"name": "แสตน", "rows": 3, "cols": 4},
                        headers=_h(admin["token"])).json()
    # zone ซ้าย = ช่อง (0,0),(0,1)
    client.patch(f"/api/v1/stands/{stand['id']}/zones",
                 json={"zones": [{"name": "ซ้าย", "cells": [{"row": 0, "col": 0}, {"row": 0, "col": 1}]}]},
                 headers=_h(admin["token"]))
    pa = client.post(f"/api/v1/events/{ev['id']}/props", json={"name": "ถุงมือแดง", "color_hex": "#ff0000"},
                     headers=_h(admin["token"])).json()
    pb = client.post(f"/api/v1/events/{ev['id']}/props", json={"name": "ถุงมือเขียว", "color_hex": "#00ff00"},
                     headers=_h(admin["token"])).json()
    act = client.post(f"/api/v1/events/{ev['id']}/actions", json={"name": "ก้ม"},
                      headers=_h(admin["token"])).json()
    sec = client.post(f"/api/v1/events/{ev['id']}/sections",
                      json={"code": "01", "title": "โค้ด 1", "bpm": 120, "default_beats": 4},
                      headers=_h(admin["token"])).json()
    # roster: student ที่ (0,0)
    client.post(f"/api/v1/events/{ev['id']}/rosters",
                json={"stand_id": stand["id"], "row_index": 0, "col_index": 0,
                      "student_code": "10001", "student_name": "เด็กทดสอบ"},
                headers=_h(admin["token"]))
    return {"event": ev, "stand": stand, "pa": pa, "pb": pb, "act": act, "section": sec}


@pytest.mark.asyncio
async def test_frame_grid_validation(client, admin, student):
    s = await _setup(client, admin, student)
    sec = s["section"]["id"]
    size = 3 * 4
    # ยาวผิด
    r = client.post(f"/api/v1/sections/{sec}/frames", json={"grid_data": [s["pa"]["id"]]},
                    headers=_h(admin["token"]))
    assert r.status_code == 400
    # prop ไม่อยู่ใน event
    bad = [s["pa"]["id"]] * size
    bad[0] = 999999
    r = client.post(f"/api/v1/sections/{sec}/frames", json={"grid_data": bad}, headers=_h(admin["token"]))
    assert r.status_code == 400
    # ถูก
    good = [None] * size
    good[0] = s["pa"]["id"]
    r = client.post(f"/api/v1/sections/{sec}/frames", json={"grid_data": good, "beats": 4},
                    headers=_h(admin["token"]))
    assert r.status_code == 200, r.text


@pytest.mark.asyncio
async def test_my_cues_seat_scoped(client, admin, student):
    s = await _setup(client, admin, student)
    sec = s["section"]["id"]
    size = 3 * 4
    f1 = [None] * size
    f1[0] = s["pa"]["id"]   # ที่นั่ง (0,0) = แดง
    f2 = [None] * size
    f2[0] = s["pb"]["id"]   # ที่นั่ง (0,0) = เขียว
    fr1 = client.post(f"/api/v1/sections/{sec}/frames", json={"grid_data": f1, "beats": 4, "name": "เฟรม1"},
                      headers=_h(admin["token"])).json()
    fr2 = client.post(f"/api/v1/sections/{sec}/frames", json={"grid_data": f2, "beats": 4, "name": "เฟรม2"},
                      headers=_h(admin["token"])).json()
    track = client.post(f"/api/v1/sections/{sec}/tracks", json={"name": "แทร็กท่า"},
                        headers=_h(admin["token"])).json()
    client.post(f"/api/v1/tracks/{track['id']}/clips",
                json={"action_id": s["act"]["id"], "target_type": "zone",
                      "target": {"zone": "ซ้าย"}, "start_ms": 0, "duration_ms": 4000},
                headers=_h(admin["token"]))
    client.post(f"/api/v1/sections/{sec}/lyrics",
                json={"text": "พวกเรา", "kind": "lyric", "start_ms": 0, "duration_ms": 4000},
                headers=_h(admin["token"]))
    # progressive unlock → published
    client.patch(f"/api/v1/sections/{sec}", json={"status": "published"}, headers=_h(admin["token"]))

    res = client.get(f"/api/v1/viewer/events/{s['event']['slug']}/my-cues", headers=_h(student["token"]))
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["seat_label"] == "1" and body["row_label"] == "A"
    assert len(body["sections"]) == 1
    frames = body["sections"][0]["frames"]
    assert [f["prop"] for f in frames] == [s["pa"]["id"], s["pb"]["id"]]
    # เวลา: bpm120 beats4 = 2000 ms/เฟรม
    assert frames[0]["start_ms"] == 0 and frames[0]["duration_ms"] == 2000
    assert frames[1]["start_ms"] == 2000
    # action เฉพาะโซนซ้าย (ที่นั่ง (0,0) อยู่โซน) + คำร้อง
    assert frames[0]["actions"] == ["ก้ม"]
    assert frames[0]["lyrics"] == ["พวกเรา"]


@pytest.mark.asyncio
async def test_my_cues_action_not_in_other_seat(client, admin, student):
    """ที่นั่ง (0,0) ได้ action จากโซนซ้าย แต่ถ้า clip เจาะเฉพาะที่นั่งอื่น → ไม่ติด."""
    s = await _setup(client, admin, student)
    sec = s["section"]["id"]
    size = 3 * 4
    f1 = [None] * size
    client.post(f"/api/v1/sections/{sec}/frames", json={"grid_data": f1, "beats": 4},
                headers=_h(admin["token"]))
    track = client.post(f"/api/v1/sections/{sec}/tracks", json={"name": "t"},
                        headers=_h(admin["token"])).json()
    # เจาะที่นั่ง (2,3) เท่านั้น — ไม่ใช่ (0,0)
    client.post(f"/api/v1/tracks/{track['id']}/clips",
                json={"action_id": s["act"]["id"], "target_type": "individual",
                      "target": {"seats": [{"row": 2, "col": 3}]}, "start_ms": 0, "duration_ms": 4000},
                headers=_h(admin["token"]))
    client.patch(f"/api/v1/sections/{sec}", json={"status": "published"}, headers=_h(admin["token"]))
    body = client.get(f"/api/v1/viewer/events/{s['event']['slug']}/my-cues",
                      headers=_h(student["token"])).json()
    assert body["sections"][0]["frames"][0]["actions"] == []


@pytest.mark.asyncio
async def test_clip_invalid_zone_rejected(client, admin, student):
    s = await _setup(client, admin, student)
    sec = s["section"]["id"]
    track = client.post(f"/api/v1/sections/{sec}/tracks", json={"name": "t"},
                        headers=_h(admin["token"])).json()
    r = client.post(f"/api/v1/tracks/{track['id']}/clips",
                    json={"action_id": s["act"]["id"], "target_type": "zone",
                          "target": {"zone": "ไม่มีโซนนี้"}, "start_ms": 0, "duration_ms": 1000},
                    headers=_h(admin["token"]))
    assert r.status_code == 400


@pytest.mark.asyncio
async def test_dual_hand_mirror(client, admin, student):
    s = await _setup(client, admin, student)
    # section dual
    sec = client.post(f"/api/v1/events/{s['event']['id']}/sections",
                      json={"code": "02", "title": "dual", "bpm": 120, "default_beats": 4, "slot_mode": "dual"},
                      headers=_h(admin["token"])).json()
    size = 3 * 4
    gl = [None] * size
    gr = [None] * size
    gl[0] = s["pa"]["id"]   # judge-left  = student-right
    gr[0] = s["pb"]["id"]   # judge-right = student-left
    client.post(f"/api/v1/sections/{sec['id']}/frames",
                json={"grid_l": gl, "grid_r": gr, "beats": 4}, headers=_h(admin["token"]))
    client.patch(f"/api/v1/sections/{sec['id']}", json={"status": "published"}, headers=_h(admin["token"]))
    body = client.get(f"/api/v1/viewer/events/{s['event']['slug']}/my-cues",
                      headers=_h(student["token"])).json()
    # section แรก (01) และ dual (02) ต่าง published — หาตัว dual
    dual = next(x for x in body["sections"] if x["code"] == "02")
    f = dual["frames"][0]
    assert f["prop_student_right"] == s["pa"]["id"]  # judge-left → student-right
    assert f["prop_student_left"] == s["pb"]["id"]   # judge-right → student-left


@pytest.mark.asyncio
async def test_neighbors_and_cheering_publish(client, admin, student):
    s = await _setup(client, admin, student)
    ev = s["event"]
    sec = s["section"]["id"]
    size = 3 * 4
    f1 = [None] * size
    f1[0] = s["pa"]["id"]   # ที่นั่งตัวเอง (0,0)
    f1[1] = s["pb"]["id"]   # เพื่อนขวา (0,1)
    client.post(f"/api/v1/sections/{sec}/frames", json={"grid_data": f1, "beats": 4},
                headers=_h(admin["token"]))
    client.patch(f"/api/v1/sections/{sec}", json={"status": "published"}, headers=_h(admin["token"]))
    # cheering publish (ไม่ต้องมี stunt) → เปิด my-events
    pr = client.post(f"/api/v1/events/{ev['id']}/publish", headers=_h(admin["token"]))
    assert pr.status_code == 200, pr.text

    body = client.get(f"/api/v1/viewer/events/{ev['slug']}/my-cues", headers=_h(student["token"])).json()
    f = body["sections"][0]["frames"][0]
    assert f["prop"] == s["pa"]["id"]
    assert f["neighbor_right"] == s["pb"]["id"]
    assert f["neighbor_left"] is None

    events = client.get("/api/v1/viewer/my-events", headers=_h(student["token"])).json()
    mine = next(e for e in events if e["slug"] == ev["slug"])
    assert mine["is_open"] is True


@pytest.mark.asyncio
async def test_my_cues_not_in_roster_forbidden(client, admin):
    s = await _setup(client, admin, None)
    # user ใหม่ที่ไม่มี student_code ใน roster — ใช้ admin? admin ไม่มี student_code → NOT_IN_ROSTER
    res = client.get(f"/api/v1/viewer/events/{s['event']['slug']}/my-cues", headers=_h(admin["token"]))
    assert res.status_code == 403
