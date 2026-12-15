"""Stunt grid validation + revisions + restore."""
import os

import pytest

from core import media


@pytest.mark.asyncio
async def test_create_stunt_shell(client, admin, event_row, stand_row):
    r = client.post(f"/api/v1/events/{event_row['id']}/stunts",
                    json={"code": "S1", "title": "ฉาก 1", "side": "A"},
                    headers={"Authorization": f"Bearer {admin['token']}"})
    assert r.status_code == 200, r.text
    assert r.json()["grid_width"] == 165
    assert r.json()["grid_height"] == 45
    assert r.json()["side"] == "A"
    assert r.json()["owner_name"] is None


@pytest.mark.asyncio
async def test_stunt_owner_and_account_names(client, admin, designer, event_row, stand_row, db_pool):
    admin_headers = {"Authorization": f"Bearer {admin['token']}"}
    designer_headers = {"Authorization": f"Bearer {designer['token']}"}
    event_path = f"/api/v1/events/{event_row['id']}/stunts"
    r = client.post(event_path, headers=admin_headers,
                    json={"code": "S1", "title": "ฉาก 1", "owner_name": "  ผู้ออกแบบ  "})
    assert r.status_code == 200, r.text
    created = r.json()
    stunt_path = f"/api/v1/stunts/{created['id']}"
    assert created["owner_name"] == "ผู้ออกแบบ"
    assert created["created_by"] == created["updated_by"] == admin["id"]
    assert created["created_by_name"] == created["updated_by_name"] == "Admin"
    for path in (stunt_path, event_path):
        r = client.get(path, headers=admin_headers)
        assert r.status_code == 200, r.text
        assert (r.json() if path == stunt_path else r.json()[0]) == created

    await db_pool.execute("UPDATE users SET display_name = '  ' WHERE id = $1", designer["id"])
    r = client.patch(stunt_path, headers=designer_headers, json={"title": "แก้ชื่อฉาก"})
    assert r.status_code == 200, r.text
    assert r.json()["owner_name"] == "ผู้ออกแบบ"
    assert r.json()["created_by"] == admin["id"]
    assert r.json()["created_by_name"] == "Admin"
    assert r.json()["updated_by"] == designer["id"]
    assert r.json()["updated_by_name"] == designer["username"]

    for empty in (None, "  "):
        r = client.patch(stunt_path, headers=admin_headers, json={"owner_name": "เจ้าของใหม่"})
        assert r.status_code == 200, r.text
        assert r.json()["owner_name"] == "เจ้าของใหม่"
        r = client.patch(stunt_path, headers=admin_headers, json={"owner_name": empty})
        assert r.status_code == 200, r.text
        assert r.json()["owner_name"] is None

    r = client.patch(stunt_path, headers=admin_headers, json={"owner_name": "x" * 121})
    assert r.status_code == 422, r.text


@pytest.mark.asyncio
async def test_stunt_is_main_defaults_false_and_updates(client, admin, event_row, stand_row):
    """โค้ดหลัก flag: default เป็นด่วน (False) แล้วแก้เป็นหลัก (True) ได้."""
    headers = {"Authorization": f"Bearer {admin['token']}"}
    r = client.post(f"/api/v1/events/{event_row['id']}/stunts",
                    json={"code": "S1", "title": "ฉาก", "side": "A"},
                    headers=headers)
    assert r.status_code == 200, r.text
    assert r.json()["is_main"] is False

    sid = r.json()["id"]
    r = client.patch(f"/api/v1/stunts/{sid}", json={"is_main": True}, headers=headers)
    assert r.status_code == 200, r.text
    assert r.json()["is_main"] is True

    r = client.patch(f"/api/v1/stunts/{sid}", json={"is_main": False}, headers=headers)
    assert r.status_code == 200, r.text
    assert r.json()["is_main"] is False


@pytest.mark.asyncio
async def test_grid_validation(client, admin, event_with_palettes, stand_row):
    event_id = event_with_palettes["id"]
    s = client.post(f"/api/v1/events/{event_id}/stunts",
                    json={"code": "S1", "title": "ฉาก", "side": "A"},
                    headers={"Authorization": f"Bearer {admin['token']}"})
    sid = s.json()["id"]
    # ยาวผิด → 400
    r = client.put(f"/api/v1/stunts/{sid}/grid", json={"grid_data": [1, 2, 3]},
                   headers={"Authorization": f"Bearer {admin['token']}"})
    assert r.status_code == 400
    # สีไม่อยู่ใน palette → 400
    r = client.put(f"/api/v1/stunts/{sid}/grid", json={"grid_data": [999] * (165 * 45)},
                   headers={"Authorization": f"Bearer {admin['token']}"})
    assert r.status_code == 400


@pytest.mark.asyncio
async def test_get_grid_round_trip(client, admin, event_with_palettes, stand_row, palette_row):
    """Studio ต้องโหลด grid เดิมได้ — endpoint นี้คือคู่ของ PUT /grid."""
    event_id = event_with_palettes["id"]
    color_a = palette_row["colors"][0]["id"]
    s = client.post(f"/api/v1/events/{event_id}/stunts",
                    json={"code": "S1", "title": "ฉาก", "side": "A"},
                    headers={"Authorization": f"Bearer {admin['token']}"})
    sid = s.json()["id"]

    # ยังไม่เคยบันทึก → array ว่าง
    r = client.get(f"/api/v1/stunts/{sid}/grid",
                   headers={"Authorization": f"Bearer {admin['token']}"})
    assert r.status_code == 200, r.text
    assert r.json()["grid_data"] == []
    assert r.json()["grid_width"] == 165

    g = [color_a] * (165 * 45)
    assert client.put(f"/api/v1/stunts/{sid}/grid", json={"grid_data": g},
                      headers={"Authorization": f"Bearer {admin['token']}"}).status_code == 200

    r = client.get(f"/api/v1/stunts/{sid}/grid",
                   headers={"Authorization": f"Bearer {admin['token']}"})
    assert r.status_code == 200, r.text
    assert r.json()["grid_data"] == g


@pytest.mark.asyncio
async def test_stats_counts_grid(client, admin, event_with_palettes, stand_row, palette_row):
    """REGRESSION: stats เคย 500 เพราะอ่าน grid_data จาก query ที่ไม่ได้ select."""
    event_id = event_with_palettes["id"]
    color_a = palette_row["colors"][0]["id"]
    color_b = palette_row["colors"][1]["id"]
    s = client.post(f"/api/v1/events/{event_id}/stunts",
                    json={"code": "S1", "title": "ฉาก", "side": "A"},
                    headers={"Authorization": f"Bearer {admin['token']}"})
    sid = s.json()["id"]
    grid = [color_a, color_a, None, color_b] + [None] * (165 * 45 - 4)
    assert client.put(f"/api/v1/stunts/{sid}/grid", json={"grid_data": grid},
                      headers={"Authorization": f"Bearer {admin['token']}"}).status_code == 200
    r = client.get(f"/api/v1/stunts/{sid}/stats",
                   headers={"Authorization": f"Bearer {admin['token']}"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["filled"] == 3
    assert body["color_counts"][str(color_a)] == 2
    assert body["color_counts"][str(color_b)] == 1
    assert body["total_cells"] == 165 * 45


@pytest.mark.asyncio
async def test_get_grid_unknown_stunt_404(client, admin):
    r = client.get("/api/v1/stunts/999999/grid",
                   headers={"Authorization": f"Bearer {admin['token']}"})
    assert r.status_code == 404


@pytest.mark.asyncio
async def test_revisions_snapshot_and_restore(client, admin, event_with_palettes, stand_row, palette_row):
    event_id = event_with_palettes["id"]
    color_a = palette_row["colors"][0]["id"]
    color_b = palette_row["colors"][1]["id"]
    s = client.post(f"/api/v1/events/{event_id}/stunts",
                    json={"code": "S1", "title": "ฉาก", "side": "A"},
                    headers={"Authorization": f"Bearer {admin['token']}"})
    sid = s.json()["id"]
    # save v1 (all color_a) → สร้าง revision 1
    g1 = [color_a] * (165 * 45)
    assert client.put(f"/api/v1/stunts/{sid}/grid", json={"grid_data": g1},
                      headers={"Authorization": f"Bearer {admin['token']}"}).status_code == 200
    # save v2 (all color_b) → revision 2
    g2 = [color_b] * (165 * 45)
    assert client.put(f"/api/v1/stunts/{sid}/grid", json={"grid_data": g2},
                      headers={"Authorization": f"Bearer {admin['token']}"}).status_code == 200

    revs = client.get(f"/api/v1/stunts/{sid}/revisions",
                      headers={"Authorization": f"Bearer {admin['token']}"}).json()
    assert len(revs) >= 2
    # restore rev ที่เป็น g1
    rev1 = [r for r in revs if r["revision_no"] == 1][0]
    assert client.post(f"/api/v1/stunts/{sid}/revisions/{rev1['id']}/restore",
                       headers={"Authorization": f"Bearer {admin['token']}"}).status_code == 200


@pytest.mark.asyncio
async def test_delete_stunt_removes_media_files(client, admin, event_row, stand_row):
    """delete_stunt ต้องลบไฟล์ media (reference/thumb) ด้วย — กัน orphan บนดิสก์."""
    s = client.post(f"/api/v1/events/{event_row['id']}/stunts",
                    json={"code": "S1", "title": "ฉาก", "side": "A"},
                    headers={"Authorization": f"Bearer {admin['token']}"})
    sid = s.json()["id"]

    # จำลอง stunt ที่เคยอัปโหลด reference image ไว้
    ref = media._safe_path(sid, "reference.png")
    os.makedirs(os.path.dirname(ref), exist_ok=True)
    with open(ref, "wb") as f:
        f.write(b"fake")
    assert os.path.exists(ref)

    r = client.delete(f"/api/v1/stunts/{sid}",
                      headers={"Authorization": f"Bearer {admin['token']}"})
    assert r.status_code == 200, r.text

    assert not os.path.exists(os.path.dirname(ref))


@pytest.mark.asyncio
async def test_create_stunt_autogenerates_code_xx(client, admin, event_row, stand_row):
    """ไม่ส่ง code (หรือส่งค่าว่าง) ต้องสร้าง CODE_01..CODE_99, CODE_100 จาก max + 1 ของ CODE_XX."""
    headers = {"Authorization": f"Bearer {admin['token']}"}
    url = f"/api/v1/events/{event_row['id']}/stunts"

    # เริ่มต้นยังไม่มี CODE_XX -> CODE_01
    r1 = client.post(url, json={"title": "ฉากแรก", "side": "A"}, headers=headers)
    assert r1.status_code == 200, r1.text
    assert r1.json()["code"] == "CODE_01"

    # มี TEST_01, JOKE_01 ปนอยู่ + ส่ง code ว่าง -> ต้องได้ CODE_02
    assert client.post(url, json={"code": "TEST_01", "title": "t", "side": "A"}, headers=headers).status_code == 200
    assert client.post(url, json={"code": "JOKE_01", "title": "j", "side": "A"}, headers=headers).status_code == 200
    r2 = client.post(url, json={"code": "   ", "title": "ฉากสอง", "side": "A"}, headers=headers)
    assert r2.status_code == 200, r2.text
    assert r2.json()["code"] == "CODE_02"

    # ลบ CODE_02 (soft delete) -> max เหลือ CODE_01 -> สร้างใหม่ได้ CODE_02 อีกครั้งไม่ชน
    assert client.delete(f"/api/v1/stunts/{r2.json()['id']}", headers=headers).status_code == 200
    r2_again = client.post(url, json={"title": "ฉากสองใหม่", "side": "A"}, headers=headers)
    assert r2_again.status_code == 200, r2_again.text
    assert r2_again.json()["code"] == "CODE_02"

    # มี CODE_99 -> ถัดไปเป็น CODE_100
    assert client.post(url, json={"code": "CODE_99", "title": "99", "side": "A"}, headers=headers).status_code == 200
    r100 = client.post(url, json={"title": "100", "side": "A"}, headers=headers)
    assert r100.status_code == 200, r100.text
    assert r100.json()["code"] == "CODE_100"


@pytest.mark.asyncio
async def test_update_stunt_duplicate_code_returns_409(client, admin, event_row, stand_row):
    headers = {"Authorization": f"Bearer {admin['token']}"}
    url = f"/api/v1/events/{event_row['id']}/stunts"
    assert client.post(url, json={"code": "CODE_01", "title": "1", "side": "A"}, headers=headers).status_code == 200
    s2 = client.post(url, json={"code": "CODE_02", "title": "2", "side": "A"}, headers=headers)
    assert s2.status_code == 200

    r = client.patch(f"/api/v1/stunts/{s2.json()['id']}", json={"code": "CODE_01"}, headers=headers)
    assert r.status_code == 409, r.text


@pytest.mark.asyncio
async def test_copy_stunt_between_events(client, admin, student, event_with_palettes, stand_row, palette_row, db_pool):
    from tests.test_media import _png

    headers = {"Authorization": f"Bearer {admin['token']}"}
    source_event = event_with_palettes["id"]
    duplicate = client.post(f"/api/v1/events/{source_event}/duplicate", headers=headers, json={"name": "งานจริง"})
    assert duplicate.status_code == 200, duplicate.text
    target_event = duplicate.json()
    target_id = target_event["id"]
    target_stand = client.get(f"/api/v1/events/{target_id}/stands", headers=headers).json()[0]
    source = client.post(f"/api/v1/events/{source_event}/stunts", headers=headers, json={
        "code": "R1", "title": "รูปทดสอบ", "section": "เปิดงาน", "notes": "หมายเหตุ",
        "owner_name": "นักออกแบบ", "side": "A", "is_main": True,
    }).json()
    source_path = f"/api/v1/stunts/{source['id']}"
    size = source["grid_width"] * source["grid_height"]
    source_color = palette_row["colors"][0]["id"]
    target_color = await db_pool.fetchval(
        "SELECT id FROM palette_colors WHERE palette_id = $1 AND code = $2 AND deleted_at IS NULL",
        target_event["palette_a_id"], palette_row["colors"][0]["code"],
    )
    assert target_color != source_color
    assert client.put(f"{source_path}/grid", headers=headers, json={
        "grid_data": [source_color] + [None] * (size - 1),
    }).status_code == 200
    assert client.post(f"{source_path}/reference-image", headers=headers, files={
        "file": ("source.png", _png(), "image/png"),
    }).status_code == 200
    transform = {"opacity": 0.5}
    assert client.patch(source_path, headers=headers, json={
        "status": "published", "reference_transform": transform,
    }).status_code == 200

    endpoint = f"/api/v1/events/{target_id}/stunts/copy"
    payload = {
        "source_event_id": source_event, "source_stunt_id": source["id"],
        "stand_id": target_stand["id"], "code": "R1",
    }
    denied = client.post(endpoint, json=payload, headers={"Authorization": f"Bearer {student['token']}"})
    assert denied.status_code == 403
    wrong_stand = client.post(endpoint, json={**payload, "stand_id": stand_row["id"]}, headers=headers)
    assert wrong_stand.status_code == 400
    await db_pool.execute("UPDATE palette_colors SET hex = '#123456' WHERE id = $1", target_color)
    mismatch = client.post(endpoint, json=payload, headers=headers)
    assert mismatch.status_code == 400 and "ชุดสีด้าน A" in mismatch.json()["detail"]
    await db_pool.execute("UPDATE palette_colors SET hex = $2 WHERE id = $1", target_color, palette_row["colors"][0]["hex"])
    assert await db_pool.fetchval("SELECT count(*) FROM stunts WHERE event_id = $1", target_id) == 0

    result = client.post(endpoint, json=payload, headers=headers)
    assert result.status_code == 201, result.text
    scene = result.json()
    assert scene["id"] != source["id"]
    assert scene["status"] == "draft"
    assert scene["stand_id"] == target_stand["id"]
    assert scene["reference_transform"] == transform
    assert {key: scene[key] for key in ("title", "section", "notes", "owner_name", "is_main", "side")} == {
        key: source[key] for key in ("title", "section", "notes", "owner_name", "is_main", "side")
    }
    copy_path = f"/api/v1/stunts/{scene['id']}"
    grid = client.get(f"{copy_path}/grid", headers=headers).json()["grid_data"]
    assert grid == [target_color] + [None] * (size - 1)
    assert client.post(endpoint, json=payload, headers=headers).status_code == 409

    original = client.get(f"{source_path}/media-urls", headers=headers).json()
    copied = client.get(f"{copy_path}/media-urls", headers=headers).json()
    for key in ("reference_url", "thumbnail_url"):
        assert original[key] != copied[key]
        assert client.get(original[key]).content == client.get(copied[key]).content
    assert client.delete(source_path, headers=headers).status_code == 200
    assert client.get(copied["reference_url"]).content == _png()
    assert await db_pool.fetchval(
        "SELECT count(*) FROM audit_logs WHERE action = 'COPY_STUNT' AND entity_id = $1", str(scene["id"]),
    ) == 1
