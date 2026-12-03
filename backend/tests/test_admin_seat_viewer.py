"""Admin/Designer/Staff Seat Viewer — RBAC, plate extraction, blocked seats, draft toggle."""
import pytest

from core.grid import StandGeometry, extract_plate, seat_base


def _auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.asyncio
async def test_admin_seat_viewer_rbac_and_plate_extraction(
    client, admin, designer, staff, student, event_with_palettes, stand_row, palette_row, db_pool
):
    event_id = event_with_palettes["id"]
    stand_id = stand_row["id"]
    color_a = palette_row["colors"][0]["id"]
    color_b = palette_row["colors"][1]["id"]
    headers = _auth(admin["token"])

    # สร้างฉาก + ใส่ grid โดยให้ที่นั่ง (row=1, col=2) ใช้สี color_b ช่องแรก และที่เหลือเป็น color_a
    s = client.post(
        f"/api/v1/events/{event_id}/stunts",
        json={"code": "S1", "title": "เปิดตัว", "side": "A"},
        headers=headers,
    )
    assert s.status_code == 200, s.text
    stunt_id = s.json()["id"]

    g = StandGeometry(rows=9, cols=33, sub_rows=5, sub_cols=5)
    grid = [color_a] * g.total_cells
    base_r, base_c = seat_base(1, 2, g)
    grid[base_r * g.grid_width + base_c] = color_b

    assert client.put(
        f"/api/v1/stunts/{stunt_id}/grid",
        json={"grid_data": grid},
        headers=headers,
    ).status_code == 200

    # เผยแพร่งาน + ล็อก public viewer เพื่อยืนยันว่า admin/staff ยังดูได้แม้ปิดฝั่งผู้ชม
    assert client.post(f"/api/v1/events/{event_id}/publish", headers=headers).status_code == 200
    assert client.patch(
        f"/api/v1/events/{event_id}",
        json={"public_access_enabled": False, "viewer_locked": True},
        headers=headers,
    ).status_code == 200

    # ผูกนักเรียนเฉพาะ (row=1, col=2) · ส่วน (row=0, col=0) ปล่อยว่าง
    assert client.post(
        f"/api/v1/events/{event_id}/rosters",
        json={
            "stand_id": stand_id,
            "row_index": 1,
            "col_index": 2,
            "student_name": "เด็กชาย ก",
            "student_code": "20001",
        },
        headers=headers,
    ).status_code == 200

    url_assigned = f"/api/v1/events/{event_id}/stands/{stand_id}/seats/1/2/viewer"
    for actor in (admin, designer, staff):
        r = client.get(url_assigned, headers=_auth(actor["token"]))
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["row_label"] == "B"
        assert body["seat_label"] == "3"
        assert body["is_blocked"] is False
        assert body["student"] == {"student_code": "20001", "student_name": "เด็กชาย ก"}
        assert len(body["stunts"]) == 1
        assert body["stunts"][0]["plate"] == extract_plate(grid, g, 1, 2)
        assert body["stunts"][0]["plate"][0][0] == color_b
        assert body["stunts"][0]["plate"][0][1] == color_a

    # ที่นั่งว่าง (ไม่มีชื่อใน seat_rosters) ยังดูสีได้ โดย student=None
    r_empty = client.get(
        f"/api/v1/events/{event_id}/stands/{stand_id}/seats/0/0/viewer",
        headers=_auth(staff["token"]),
    )
    assert r_empty.status_code == 200, r_empty.text
    assert r_empty.json()["student"] is None
    assert r_empty.json()["stunts"][0]["plate"] == extract_plate(grid, g, 0, 0)

    # student ห้ามเข้า endpoint ฝั่ง admin
    r_student = client.get(url_assigned, headers=_auth(student["token"]))
    assert r_student.status_code == 403


@pytest.mark.asyncio
async def test_admin_seat_viewer_directions_and_include_unpublished(
    client, admin, designer, event_with_palettes, palette_row
):
    event_id = event_with_palettes["id"]
    color_a = palette_row["colors"][0]["id"]
    color_b = palette_row["colors"][1]["id"]
    headers = _auth(admin["token"])

    # สร้างแสตนทิศทาง top_to_bottom + right_to_left + blocked_seats
    stand_res = client.post(
        f"/api/v1/events/{event_id}/stands",
        json={
            "name": "โซนกลับทิศ",
            "rows": 2,
            "cols": 3,
            "sub_rows": 2,
            "sub_cols": 2,
            "row_direction": "top_to_bottom",
            "col_direction": "right_to_left",
            "blocked_seats": [{"row": 0, "col": 2}],
        },
        headers=headers,
    )
    assert stand_res.status_code == 200, stand_res.text
    stand_id = stand_res.json()["id"]

    # ฉากแบบร่าง (ยังไม่เผยแพร่)
    s_draft = client.post(
        f"/api/v1/events/{event_id}/stunts",
        json={"code": "D1", "title": "ร่าง", "side": "B", "stand_id": stand_id},
        headers=headers,
    )
    assert s_draft.status_code == 200, s_draft.text
    draft_id = s_draft.json()["id"]

    g = StandGeometry(
        rows=2, cols=3, sub_rows=2, sub_cols=2,
        row_direction="top_to_bottom", col_direction="right_to_left",
    )
    grid = [color_a] * g.total_cells
    br, bc = seat_base(1, 0, g)
    grid[br * g.grid_width + bc] = color_b
    assert client.put(
        f"/api/v1/stunts/{draft_id}/grid",
        json={"grid_data": grid},
        headers=headers,
    ).status_code == 200

    # include_unpublished=False → ไม่เห็นฉากร่าง
    r_pub_only = client.get(
        f"/api/v1/events/{event_id}/stands/{stand_id}/seats/1/0/viewer",
        headers=_auth(designer["token"]),
    )
    assert r_pub_only.status_code == 200, r_pub_only.text
    assert r_pub_only.json()["stunts"] == []

    # include_unpublished=True → เห็นฉากร่าง + พิกัดกลับทิศตรง extract_plate
    r_with_draft = client.get(
        f"/api/v1/events/{event_id}/stands/{stand_id}/seats/1/0/viewer?include_unpublished=true",
        headers=_auth(designer["token"]),
    )
    assert r_with_draft.status_code == 200, r_with_draft.text
    assert len(r_with_draft.json()["stunts"]) == 1
    assert r_with_draft.json()["stunts"][0]["plate"] == extract_plate(grid, g, 1, 0)
    assert r_with_draft.json()["stunts"][0]["plate"][0][0] == color_b

    # ช่องปิด → is_blocked=True, stunts=[]
    r_blocked = client.get(
        f"/api/v1/events/{event_id}/stands/{stand_id}/seats/0/2/viewer",
        headers=_auth(designer["token"]),
    )
    assert r_blocked.status_code == 200, r_blocked.text
    assert r_blocked.json()["is_blocked"] is True
    assert r_blocked.json()["stunts"] == []


@pytest.mark.parametrize("row_idx,col_idx", [(-1, 0), (0, -1), (9, 0), (0, 33)])
@pytest.mark.asyncio
async def test_admin_seat_viewer_out_of_bounds_400(client, admin, event_row, stand_row, row_idx, col_idx):
    r = client.get(
        f"/api/v1/events/{event_row['id']}/stands/{stand_row['id']}/seats/{row_idx}/{col_idx}/viewer",
        headers=_auth(admin["token"]),
    )
    assert r.status_code == 400


@pytest.mark.asyncio
async def test_admin_seat_viewer_missing_event_or_stand_404(client, admin, event_row, stand_row):
    r_stand = client.get(
        f"/api/v1/events/{event_row['id']}/stands/999999/seats/0/0/viewer",
        headers=_auth(admin["token"]),
    )
    assert r_stand.status_code == 404

    r_event = client.get(
        f"/api/v1/events/999999/stands/{stand_row['id']}/seats/0/0/viewer",
        headers=_auth(admin["token"]),
    )
    assert r_event.status_code == 404


@pytest.mark.asyncio
async def test_admin_seat_viewer_empty_grid_plate_none(
    client, admin, staff, event_with_palettes, stand_row
):
    """ฉากที่ยังไม่เคยวาด grid (grid_data ว่าง/NULL) → plate=None ต้องไม่ 500 ResponseValidationError."""
    event_id = event_with_palettes["id"]
    stand_id = stand_row["id"]
    headers = _auth(admin["token"])

    s = client.post(
        f"/api/v1/events/{event_id}/stunts",
        json={"code": "EMPTY1", "title": "ฉากยังไม่วาด", "side": "A", "stand_id": stand_id},
        headers=headers,
    )
    assert s.status_code == 200, s.text
    assert client.post(f"/api/v1/events/{event_id}/publish", headers=headers).status_code == 200

    r = client.get(
        f"/api/v1/events/{event_id}/stands/{stand_id}/seats/0/0/viewer",
        headers=_auth(staff["token"]),
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert len(body["stunts"]) == 1
    assert body["stunts"][0]["plate"] is None
