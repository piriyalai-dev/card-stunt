"""ไซส์เสื้อ — catalog หลายชุด + ไซส์รายคนราย event + สรุป"""
import pytest

from services import pirivoice_client


def _auth(user: dict) -> dict:
    return {"Authorization": f"Bearer {user['token']}"}


def _student(uid: int, code: str, no: int, name: str) -> dict:
    return {
        "pirivoice_user_id": uid,
        "has_account": True,
        "student_id": code,
        "student_no": no,
        "prefix": "นาย",
        "first_name": name.split()[0],
        "last_name": name.split()[-1],
        "full_name": name,
        "nickname": None,
        "room_code": "ม.4/1",
        "level": "ม.4",
        "class_role": "student",
    }


def _create_set(client, headers, name: str, sort_order: int = 0) -> int:
    res = client.post(
        "/api/v1/shirt-size-sets",
        json={"name": name, "sort_order": sort_order},
        headers=headers,
    )
    assert res.status_code == 201, res.text
    return res.json()["id"]


def _create_size(
    client, headers, set_id: int, label: str, size_value: str | None = None,
    sort_order: int = 0,
) -> int:
    res = client.post(
        f"/api/v1/shirt-size-sets/{set_id}/sizes",
        json={"label": label, "size_value": size_value, "sort_order": sort_order},
        headers=headers,
    )
    assert res.status_code == 201, res.text
    return res.json()["id"]


def _create_student(client, headers, event_id: int, uid: int | None,
                    code: str | None, name: str, size_id: int | None):
    return client.put(
        f"/api/v1/events/{event_id}/shirt-sizes/entry",
        json={
            "pirivoice_user_id": uid,
            "student_code": code,
            "student_name": name,
            "classroom": "ม.4/1",
            "size_id": size_id,
        },
        headers=headers,
    )


@pytest.mark.asyncio
async def test_catalog_crud_and_permissions(client, admin, staff, student):
    # student ดูไม่ได้
    res = client.get("/api/v1/shirt-size-sets", headers=_auth(student))
    assert res.status_code == 403

    # staff ดูได้ (แต่ยังไม่มีข้อมูลหลัง TRUNCATE)
    res = client.get("/api/v1/shirt-size-sets", headers=_auth(staff))
    assert res.status_code == 200
    assert res.json() == []

    set_id = _create_set(client, _auth(admin), "ร้าน A")
    size_id = _create_size(client, _auth(admin), set_id, "M", "38")

    res = client.get("/api/v1/shirt-size-sets", headers=_auth(admin))
    assert res.status_code == 200, res.text
    body = res.json()
    assert len(body) == 1
    assert body[0]["name"] == "ร้าน A"
    assert body[0]["size_count"] == 1
    assert body[0]["sizes"][0]["label"] == "M"
    assert body[0]["sizes"][0]["size_value"] == "38"
    assert body[0]["sizes"][0]["id"] == size_id

    # ชื่อซ้ำ
    res = client.post(
        "/api/v1/shirt-size-sets", json={"name": "ร้าน A"}, headers=_auth(admin),
    )
    assert res.status_code == 409

    # ไซส์ซ้ำในชุดเดียวกัน
    res = client.post(
        f"/api/v1/shirt-size-sets/{set_id}/sizes",
        json={"label": "M"}, headers=_auth(admin),
    )
    assert res.status_code == 409

    # แก้ไขไซส์
    res = client.patch(
        f"/api/v1/shirt-sizes/{size_id}",
        json={"size_value": "40", "sort_order": 2}, headers=_auth(admin),
    )
    assert res.status_code == 200, res.text
    assert res.json()["size_value"] == "40"

    # ลบชุด
    res = client.delete(
        f"/api/v1/shirt-size-sets/{set_id}", headers=_auth(admin),
    )
    assert res.status_code == 200, res.text
    assert client.get(
        "/api/v1/shirt-size-sets", headers=_auth(admin),
    ).json() == []


@pytest.mark.asyncio
async def test_event_entry_upsert_by_user_and_code(
    client, admin, event_row, db_pool,
):
    headers = _auth(admin)
    event_id = event_row["id"]
    set_id = _create_set(client, headers, "ร้าน A")
    m_id = _create_size(client, headers, set_id, "M", "38")
    l_id = _create_size(client, headers, set_id, "L", "40", 1)

    # fallback ชุดแรก
    res = client.get(f"/api/v1/events/{event_id}/shirt-sizes", headers=headers)
    assert res.status_code == 200, res.text
    state = res.json()
    assert state["set"]["id"] == set_id
    assert [s["id"] for s in state["set"]["sizes"]] == [m_id, l_id]
    assert state["entries"] == []

    # upsert ด้วย uid
    res = _create_student(client, headers, event_id, 1001, "1001", "สมชาย ใจดี", m_id)
    assert res.status_code == 200, res.text
    assert res.json()["size_id"] == m_id

    res = _create_student(client, headers, event_id, 1001, "1001", "สมชาย ใจดี", l_id)
    assert res.status_code == 200, res.text

    state = client.get(
        f"/api/v1/events/{event_id}/shirt-sizes", headers=headers,
    ).json()
    assert len(state["entries"]) == 1
    assert state["entries"][0]["size_id"] == l_id

    # upsert ด้วย code (ไม่มี uid)
    res = _create_student(client, headers, event_id, None, "1002", "สมหญิง รักเรียน", m_id)
    assert res.status_code == 200, res.text
    state = client.get(
        f"/api/v1/events/{event_id}/shirt-sizes", headers=headers,
    ).json()
    assert {e["student_code"] for e in state["entries"]} == {"1001", "1002"}

    # ล้างไซส์
    res = _create_student(client, headers, event_id, 1001, "1001", "สมชาย ใจดี", None)
    assert res.status_code == 200, res.text
    state = client.get(
        f"/api/v1/events/{event_id}/shirt-sizes", headers=headers,
    ).json()
    assert {e["student_code"] for e in state["entries"]} == {"1002"}


@pytest.mark.asyncio
async def test_entry_rejects_size_from_another_set(
    client, admin, event_row,
):
    headers = _auth(admin)
    event_id = event_row["id"]
    set_a = _create_set(client, headers, "ร้าน A")
    size_a = _create_size(client, headers, set_a, "M", "38")
    set_b = _create_set(client, headers, "ร้าน B", 1)
    size_b = _create_size(client, headers, set_b, "M", "40")

    res = _create_student(client, headers, event_id, 1001, "1001", "สมชาย", size_b)
    assert res.status_code == 400, res.text

    res = _create_student(client, headers, event_id, 1001, "1001", "สมชาย", size_a)
    assert res.status_code == 200, res.text


@pytest.mark.asyncio
async def test_switch_set_requires_clear_when_entries_exist(
    client, admin, event_row,
):
    headers = _auth(admin)
    event_id = event_row["id"]
    set_a = _create_set(client, headers, "ร้าน A")
    size_a = _create_size(client, headers, set_a, "M", "38")
    set_b = _create_set(client, headers, "ร้าน B", 1)
    size_b = _create_size(client, headers, set_b, "L", "40")

    assert _create_student(
        client, headers, event_id, 1001, "1001", "สมชาย", size_a,
    ).status_code == 200

    res = client.put(
        f"/api/v1/events/{event_id}/shirt-sizes/settings",
        json={"set_id": set_b}, headers=headers,
    )
    assert res.status_code == 409, res.text

    res = client.put(
        f"/api/v1/events/{event_id}/shirt-sizes/settings",
        json={"set_id": set_b, "clear_existing": True}, headers=headers,
    )
    assert res.status_code == 200, res.text
    assert res.json()["set"]["id"] == set_b
    assert res.json()["entries"] == []

    # ไซส์ของชุด B ใช้ได้, ชุด A ใช้ไม่ได้
    assert _create_student(
        client, headers, event_id, 1001, "1001", "สมชาย", size_b,
    ).status_code == 200
    assert _create_student(
        client, headers, event_id, 1002, "1002", "สมหญิง", size_a,
    ).status_code == 400


@pytest.mark.asyncio
async def test_delete_size_in_use_conflicts(
    client, admin, event_row,
):
    headers = _auth(admin)
    event_id = event_row["id"]
    set_id = _create_set(client, headers, "ร้าน A")
    size_id = _create_size(client, headers, set_id, "M", "38")
    assert _create_student(
        client, headers, event_id, 1001, "1001", "สมชาย", size_id,
    ).status_code == 200

    res = client.delete(f"/api/v1/shirt-sizes/{size_id}", headers=headers)
    assert res.status_code == 409, res.text

    res = client.delete(
        f"/api/v1/shirt-size-sets/{set_id}", headers=headers,
    )
    assert res.status_code == 409, res.text


@pytest.mark.asyncio
async def test_excel_export_includes_shirt_size_column_and_summaries(
    client, admin, event_row, monkeypatch,
):
    headers = _auth(admin)
    event_id = event_row["id"]
    set_id = _create_set(client, headers, "ร้าน A")
    m_id = _create_size(client, headers, set_id, "M", "38")
    l_id = _create_size(client, headers, set_id, "L", "40", 1)

    assert _create_student(
        client, headers, event_id, 1001, "1001", "เด็ก หนึ่ง", m_id,
    ).status_code == 200
    assert _create_student(
        client, headers, event_id, 1002, "1002", "เด็ก สอง", l_id,
    ).status_code == 200

    grade = {
        "level": "ม.4",
        "rooms": [{
            "room_code": "ม.4/1", "room_name": "ม.4/1",
            "level": "ม.4", "room_number": 1,
            "students": [
                _student(1001, "1001", 1, "เด็ก หนึ่ง"),
                _student(1002, "1002", 2, "เด็ก สอง"),
                _student(1003, "1003", 3, "เด็ก สาม"),
            ],
        }],
    }

    async def fake_get_grade(level: str):
        return grade

    monkeypatch.setattr(pirivoice_client.client, "get_grade", fake_get_grade)

    res = client.post(
        f"/api/v1/events/{event_id}/positions/export",
        json={"level": "ม.4", "fields": ["full_name", "shirt_size"]},
        headers=headers,
    )
    assert res.status_code == 200, res.text

    import io
    from openpyxl import load_workbook

    wb = load_workbook(io.BytesIO(res.content))
    room = wb["ม.4-1"]
    assert [room.cell(row=1, column=c).value for c in (1, 2)] == [
        "ชื่อ-นามสกุล", "ไซส์เสื้อ",
    ]
    assert room.cell(row=2, column=2).value == "M (38)"
    assert room.cell(row=3, column=2).value == "L (40)"
    assert room.cell(row=4, column=2).value in (None, "")

    labels = {
        room.cell(row=r, column=1).value: r
        for r in range(1, room.max_row + 1)
    }
    summary_row = labels["สรุปไซส์เสื้อ — ห้อง ม.4/1"]
    rows = [
        [room.cell(row=summary_row + offset, column=c).value for c in range(1, 4)]
        for offset in range(1, 6)
    ]
    assert rows == [
        ["ไซส์", "ขนาด", "จำนวน (คน)"],
        ["M", "38", 1],
        ["L", "40", 1],
        ["ไม่ระบุ", "—", 1],
        ["รวม", None, 3],
    ]

    summary = wb["สรุป"]
    summary_labels = {
        summary.cell(row=r, column=1).value: r
        for r in range(1, summary.max_row + 1)
    }
    level_row = summary_labels["สรุปไซส์เสื้อ — ม.4"]
    level_rows = [
        [summary.cell(row=level_row + offset, column=c).value for c in range(1, 4)]
        for offset in range(1, 6)
    ]
    assert level_rows == [
        ["ไซส์", "ขนาด", "จำนวน (คน)"],
        ["M", "38", 1],
        ["L", "40", 1],
        ["ไม่ระบุ", "—", 1],
        ["รวม", None, 3],
    ]


@pytest.mark.asyncio
async def test_summary_counts_by_level(
    client, admin, event_row, monkeypatch,
):
    headers = _auth(admin)
    event_id = event_row["id"]
    set_id = _create_set(client, headers, "ร้าน A")
    m_id = _create_size(client, headers, set_id, "M", "38")
    l_id = _create_size(client, headers, set_id, "L", "40", 1)

    assert _create_student(
        client, headers, event_id, 1001, "1001", "เด็ก หนึ่ง", m_id,
    ).status_code == 200
    assert _create_student(
        client, headers, event_id, 1002, "1002", "เด็ก สอง", l_id,
    ).status_code == 200

    grade = {
        "level": "ม.4",
        "rooms": [
            {
                "room_code": "ม.4/1", "room_name": "ม.4/1",
                "level": "ม.4", "room_number": 1,
                "students": [
                    _student(1001, "1001", 1, "เด็ก หนึ่ง"),
                    _student(1002, "1002", 2, "เด็ก สอง"),
                    _student(1003, "1003", 3, "เด็ก สาม"),
                ],
            },
            {
                "room_code": "ม.4/2", "room_name": "ม.4/2",
                "level": "ม.4", "room_number": 2,
                "students": [
                    _student(1004, "1004", 1, "เด็ก สี่"),
                ],
            },
        ],
    }

    async def fake_get_grade(level: str):
        assert level == "ม.4"
        return grade

    monkeypatch.setattr(pirivoice_client.client, "get_grade", fake_get_grade)

    res = client.get(
        f"/api/v1/events/{event_id}/shirt-sizes/summary",
        params={"level": "ม.4"}, headers=headers,
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["set"]["id"] == set_id
    assert [s["id"] for s in body["sizes"]] == [m_id, l_id]
    assert body["totals"] == {
        "counts": [
            {"size_id": m_id, "count": 1},
            {"size_id": l_id, "count": 1},
        ],
        "unspecified": 2,
        "total": 4,
    }
    assert body["rooms"][0] == {
        "room_code": "ม.4/1",
        "counts": [
            {"size_id": m_id, "count": 1},
            {"size_id": l_id, "count": 1},
        ],
        "unspecified": 1,
        "total": 3,
    }
    assert body["rooms"][1]["unspecified"] == 1
    assert body["rooms"][1]["total"] == 1
