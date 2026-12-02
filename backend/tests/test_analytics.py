"""Analytics & logistics + CSV frame import (Phase 4)."""
import pytest


def _h(token):
    return {"Authorization": f"Bearer {token}"}


async def _setup(client, admin):
    ev = client.post("/api/v1/events",
                     json={"name": "แสตน 70", "project_mode": "cheering_stand"},
                     headers=_h(admin["token"])).json()
    stand = client.post(f"/api/v1/events/{ev['id']}/stands",
                        json={"name": "s", "rows": 2, "cols": 2}, headers=_h(admin["token"])).json()
    pa = client.post(f"/api/v1/events/{ev['id']}/props", json={"name": "แดง"}, headers=_h(admin["token"])).json()
    pb = client.post(f"/api/v1/events/{ev['id']}/props", json={"name": "เขียว"}, headers=_h(admin["token"])).json()
    # bpm 120, default_beats 2 → 1000ms (< 1500 = impossible swap threshold)
    sec = client.post(f"/api/v1/events/{ev['id']}/sections",
                      json={"code": "01", "title": "โค้ด", "bpm": 120, "default_beats": 2},
                      headers=_h(admin["token"])).json()
    return {"event": ev, "stand": stand, "pa": pa, "pb": pb, "section": sec}


@pytest.mark.asyncio
async def test_inventory_packing_swaps_readiness(client, admin):
    s = await _setup(client, admin)
    sec = s["section"]["id"]
    pa, pb = s["pa"]["id"], s["pb"]["id"]
    f1 = [pa, pa, None, None]
    f2 = [pb, pa, None, None]
    client.post(f"/api/v1/sections/{sec}/frames", json={"grid_data": f1, "beats": 2},
                headers=_h(admin["token"]))
    client.post(f"/api/v1/sections/{sec}/frames", json={"grid_data": f2, "beats": 2},
                headers=_h(admin["token"]))
    # roster 1 ที่นั่ง (0,0)
    client.post(f"/api/v1/events/{s['event']['id']}/rosters",
                json={"stand_id": s["stand"]["id"], "row_index": 0, "col_index": 0,
                      "student_code": "10001", "student_name": "x"}, headers=_h(admin["token"]))

    r = client.get(f"/api/v1/events/{s['event']['id']}/analytics", headers=_h(admin["token"]))
    assert r.status_code == 200, r.text
    a = r.json()

    inv = {p["id"]: p for p in a["props"]}
    # pa ใช้ 2 (frame1) + 1 (frame2 seat1) = 3, max simultaneous = 2 → suggested ceil(2.2)=3
    assert inv[pa]["total_uses"] == 3
    assert inv[pa]["max_simultaneous"] == 2
    assert inv[pa]["suggested_order"] == 3
    assert inv[pb]["total_uses"] == 1

    # packing: seat 0 ใช้ A,B · seat 1 ใช้ A
    packing = {(p["row"], p["col"]): set(p["props"]) for p in a["seat_packing"]}
    assert packing[(0, 0)] == {pa, pb}
    assert packing[(0, 1)] == {pa}

    # impossible swap: seat (0,0) เปลี่ยน A→B โดยเฟรมก่อนหน้า 1000ms
    assert any(sw["label"] == "A1" for sw in a["impossible_swaps"])

    # complexity: seat (0,0) เปลี่ยน 1 ครั้ง
    comp = {(c["row"], c["col"]): c["changes"] for c in a["seat_complexity"]}
    assert comp[(0, 0)] == 1

    # readiness 1/4 = 25%
    assert a["readiness"]["total_seats"] == 4
    assert a["readiness"]["assigned"] == 1
    assert a["readiness"]["percent"] == 25.0


@pytest.mark.asyncio
async def test_import_frames_csv(client, admin):
    s = await _setup(client, admin)
    sec = s["section"]["id"]
    csv_bytes = "name,beats\nเฟรม 1,4\nเฟรม 2,8\n".encode("utf-8-sig")
    files = {"file": ("frames.csv", csv_bytes, "text/csv")}
    r = client.post(f"/api/v1/sections/{sec}/frames/import", files=files, headers=_h(admin["token"]))
    assert r.status_code == 200, r.text
    assert r.json()["inserted"] == 2
    lst = client.get(f"/api/v1/sections/{sec}/frames", headers=_h(admin["token"])).json()
    assert [f["name"] for f in lst] == ["เฟรม 1", "เฟรม 2"]
    assert lst[0]["beats"] == 4


@pytest.mark.asyncio
async def test_designer_can_view_analytics(client, admin, designer, student):
    s = await _setup(client, admin)
    r = client.get(f"/api/v1/events/{s['event']['id']}/analytics", headers=_h(designer["token"]))
    assert r.status_code == 200, r.text
    denied = client.get(f"/api/v1/events/{s['event']['id']}/analytics", headers=_h(student["token"]))
    assert denied.status_code == 403
