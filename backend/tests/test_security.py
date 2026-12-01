"""Phase 5 — security hardening: watermark · kill switch · access window · showcase · audit."""
from datetime import datetime, timedelta, timezone

import pytest


def _h(token):
    return {"Authorization": f"Bearer {token}"}


def _iso(delta_hours: float) -> str:
    return (datetime.now(timezone.utc) + timedelta(hours=delta_hours)).isoformat()


async def _setup(client, admin):
    """cheering event 2×2 + 1 prop/section/frame · roster student (0,0) · publish แล้ว."""
    h = client.post("/api/v1/houses", json={"name": "เขียว"}, headers=_h(admin["token"])).json()
    ev = client.post("/api/v1/events",
                     json={"name": "แสตน 70", "project_mode": "cheering_stand", "house_id": h["id"]},
                     headers=_h(admin["token"])).json()
    stand = client.post(f"/api/v1/events/{ev['id']}/stands",
                        json={"name": "ส", "rows": 2, "cols": 2},
                        headers=_h(admin["token"])).json()
    pa = client.post(f"/api/v1/events/{ev['id']}/props",
                     json={"name": "ถุงมือแดง", "color_hex": "#ff0000"},
                     headers=_h(admin["token"])).json()
    sec = client.post(f"/api/v1/events/{ev['id']}/sections",
                      json={"code": "01", "title": "เปิด", "bpm": 120, "default_beats": 2},
                      headers=_h(admin["token"])).json()
    client.post(f"/api/v1/sections/{sec['id']}/frames",
                json={"grid_data": [pa["id"], None, None, None], "beats": 2},
                headers=_h(admin["token"]))
    client.patch(f"/api/v1/sections/{sec['id']}", json={"status": "published"},
                 headers=_h(admin["token"]))
    client.post(f"/api/v1/events/{ev['id']}/rosters",
                json={"stand_id": stand["id"], "row_index": 0, "col_index": 0,
                      "student_code": "10001", "student_name": "เด็กทดสอบ"},
                headers=_h(admin["token"]))
    r = client.post(f"/api/v1/events/{ev['id']}/publish", headers=_h(admin["token"]))
    assert r.status_code == 200, r.text
    return {"event": ev, "stand": stand, "prop": pa, "section": sec}


@pytest.mark.asyncio
async def test_watermark_in_viewer_payload(client, admin, student):
    s = await _setup(client, admin)
    slug = s["event"]["slug"]

    seat = client.get(f"/api/v1/viewer/events/{slug}/my-seat", headers=_h(student["token"]))
    assert seat.status_code == 200, seat.text
    wm = seat.json()["watermark"]
    assert wm == {"enabled": True, "seat_label": "A1", "student_code": "10001",
                  "student_name": "เด็กทดสอบ"}

    cues = client.get(f"/api/v1/viewer/events/{slug}/my-cues", headers=_h(student["token"]))
    assert cues.status_code == 200, cues.text
    assert cues.json()["watermark"]["enabled"] is True

    # ผู้ดูแลปิดลายน้ำ → payload สะท้อนทันที
    client.patch(f"/api/v1/events/{s['event']['id']}", json={"watermark_enabled": False},
                 headers=_h(admin["token"]))
    seat2 = client.get(f"/api/v1/viewer/events/{slug}/my-seat", headers=_h(student["token"]))
    assert seat2.status_code == 200
    assert seat2.json()["watermark"]["enabled"] is False


@pytest.mark.asyncio
async def test_kill_switch_blocks_and_audits(client, admin, student, db_pool):
    s = await _setup(client, admin)
    slug = s["event"]["slug"]
    r = client.patch(f"/api/v1/events/{s['event']['id']}", json={"viewer_locked": True},
                     headers=_h(admin["token"]))
    assert r.status_code == 200 and r.json()["viewer_locked"] is True

    seat = client.get(f"/api/v1/viewer/events/{slug}/my-seat", headers=_h(student["token"]))
    assert seat.status_code == 403 and "VIEWER_LOCKED" in seat.text
    cues = client.get(f"/api/v1/viewer/events/{slug}/my-cues", headers=_h(student["token"]))
    assert cues.status_code == 403 and "VIEWER_LOCKED" in cues.text

    events = client.get("/api/v1/viewer/my-events", headers=_h(student["token"]))
    assert events.status_code == 200
    assert all(not e["is_open"] for e in events.json() if e["slug"] == slug)

    async with db_pool.acquire() as conn:
        denied = await conn.fetchrow(
            "SELECT action, status, error_detail FROM audit_logs"
            " WHERE service_name = 'viewer' AND user_id = $1 ORDER BY id DESC LIMIT 1",
            student["id"],
        )
    assert denied["action"] == "VIEW_DENIED"
    assert denied["status"] == "error"
    assert denied["error_detail"] == "VIEWER_LOCKED"

    # ปลดล็อก → ใช้ได้เหมือนเดิม
    client.patch(f"/api/v1/events/{s['event']['id']}", json={"viewer_locked": False},
                 headers=_h(admin["token"]))
    assert client.get(f"/api/v1/viewer/events/{slug}/my-seat",
                      headers=_h(student["token"])).status_code == 200


@pytest.mark.asyncio
async def test_access_window_enforced(client, admin, student):
    s = await _setup(client, admin)
    slug = s["event"]["slug"]
    ev_id = s["event"]["id"]

    # ยังไม่ถึงเวลา
    client.patch(f"/api/v1/events/{ev_id}", json={"viewer_access_start": _iso(1)},
                 headers=_h(admin["token"]))
    r = client.get(f"/api/v1/viewer/events/{slug}/my-seat", headers=_h(student["token"]))
    assert r.status_code == 403 and "VIEWER_NOT_OPEN" in r.text

    # หมดเวลา (ล้าง start แล้วตั้ง end อดีต)
    client.patch(f"/api/v1/events/{ev_id}",
                 json={"clear_access_window": True, "viewer_access_end": _iso(-1)},
                 headers=_h(admin["token"]))
    r = client.get(f"/api/v1/viewer/events/{slug}/my-cues", headers=_h(student["token"]))
    assert r.status_code == 403 and "VIEWER_CLOSED" in r.text

    # ล้างหน้าต่างเวลา → กลับมาใช้ได้
    client.patch(f"/api/v1/events/{ev_id}", json={"clear_access_window": True},
                 headers=_h(admin["token"]))
    r = client.get(f"/api/v1/viewer/events/{slug}/my-seat", headers=_h(student["token"]))
    assert r.status_code == 200, r.text


@pytest.mark.asyncio
async def test_showcase_opens_without_roster(client, admin, staff):
    s = await _setup(client, admin)
    slug = s["event"]["slug"]

    # ยังไม่เปิด showcase
    r = client.get(f"/api/v1/viewer/events/{slug}/showcase", headers=_h(staff["token"]))
    assert r.status_code == 403 and "SHOWCASE_CLOSED" in r.text

    client.patch(f"/api/v1/events/{s['event']['id']}",
                 json={"showcase_enabled": True, "viewer_access_end": _iso(-1)},
                 headers=_h(admin["token"]))

    # staff ไม่มีชื่อใน roster แต่ดู showcase ได้ · และดูได้แม้หน้าต่างเวลาจบแล้ว
    r = client.get(f"/api/v1/viewer/events/{slug}/showcase", headers=_h(staff["token"]))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["name"] == "แสตน 70"
    assert body["watermark"]["enabled"] is True
    assert [p["id"] for p in body["props"]] == [s["prop"]["id"]]
    assert len(body["sections"]) == 1
    frame = body["sections"][0]["frames"][0]
    assert frame["grid_data"][0] == s["prop"]["id"]
    assert frame["duration_ms"] == 1000  # bpm 120 · 2 บีต

    # kill switch ยังบล็อก showcase
    client.patch(f"/api/v1/events/{s['event']['id']}", json={"viewer_locked": True},
                 headers=_h(admin["token"]))
    r = client.get(f"/api/v1/viewer/events/{slug}/showcase", headers=_h(staff["token"]))
    assert r.status_code == 403 and "VIEWER_LOCKED" in r.text


@pytest.mark.asyncio
async def test_view_access_audited(client, admin, student, db_pool):
    s = await _setup(client, admin)
    slug = s["event"]["slug"]
    assert client.get(f"/api/v1/viewer/events/{slug}/my-cues",
                      headers=_h(student["token"])).status_code == 200

    async with db_pool.acquire() as conn:
        actions = [r["action"] for r in await conn.fetch(
            "SELECT action FROM audit_logs WHERE service_name = 'viewer' AND user_id = $1",
            student["id"],
        )]
    assert "VIEW_CUES" in actions


def test_export_watermark_rendering():
    """ตัวอักษรลายน้ำต้องวาดลง PDF page จริง + HTML sheet มี layer ลายน้ำ."""
    from PIL import Image

    from services.export_builders import _apply_watermark, _watermark_tile
    from services.export_sheet import build_sheet_html

    page = Image.new("RGB", (240, 240), (255, 255, 255))
    _apply_watermark(page, _watermark_tile("A1 · เด็กทดสอบ · 01/12/2026 12:00"))
    assert any(b != 255 for b in page.tobytes())

    html = build_sheet_html({"name": "งาน"}, [], [], [], "https://example.com/e/x",
                            "A1 · เด็กทดสอบ · 01/12/2026 12:00")
    assert 'class="watermark"' in html
