"""Excel ไซส์เสื้อตามแถวที่นั่ง — POST /events/{id}/shirt-sizes/export"""
import io

import pytest
from openpyxl import load_workbook

from services import pirivoice_client

HEADERS = ["ที่", "ตำแหน่ง", "คำนำหน้า", "ชื่อ", "นามสกุล", "ห้อง", "เลขที่", "ไซส์"]


def _auth(user: dict) -> dict:
    return {"Authorization": f"Bearer {user['token']}"}


def _student(
    uid: int, code: str, no: int, name: str,
    room: str = "ม.4/1", level: str = "ม.4",
) -> dict:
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
        "room_code": room,
        "level": level,
        "class_role": "student",
    }


def _create_set(client, headers, name: str) -> int:
    res = client.post(
        "/api/v1/shirt-size-sets", json={"name": name}, headers=headers,
    )
    assert res.status_code == 201, res.text
    return res.json()["id"]


def _create_size(client, headers, set_id: int, label: str, value: str) -> int:
    res = client.post(
        f"/api/v1/shirt-size-sets/{set_id}/sizes",
        json={"label": label, "size_value": value},
        headers=headers,
    )
    assert res.status_code == 201, res.text
    return res.json()["id"]


def _set_size(client, headers, event_id: int, uid: int, code: str, name: str,
              size_id: int, room: str = "ม.4/1") -> None:
    res = client.put(
        f"/api/v1/events/{event_id}/shirt-sizes/entry",
        json={
            "pirivoice_user_id": uid,
            "student_code": code,
            "student_name": name,
            "classroom": room,
            "size_id": size_id,
        },
        headers=headers,
    )
    assert res.status_code == 200, res.text


@pytest.mark.asyncio
async def test_export_shirt_sizes_one_sheet_per_seat_row(
    client, admin, event_row, stand_row, db_pool, monkeypatch,
):
    headers = _auth(admin)
    event_id = event_row["id"]

    set_id = _create_set(client, headers, "ร้าน A")
    m_id = _create_size(client, headers, set_id, "M", "38")
    l_id = _create_size(client, headers, set_id, "L", "40")

    _set_size(client, headers, event_id, 1001, "1001", "เด็ก หนึ่ง", m_id)
    _set_size(client, headers, event_id, 1002, "1002", "เด็ก สอง", l_id)
    # 1003 ไม่มีไซส์ → นับเป็น "ไม่ระบุ"
    _set_size(
        client, headers, event_id, 1005, "1005", "เด็ก ห้า", m_id, "ม.5/1",
    )

    positions = client.get(
        f"/api/v1/events/{event_id}/positions", headers=headers,
    ).json()
    reserve = next(p for p in positions if p["system_key"] == "reserve")

    async with db_pool.acquire() as conn:
        await conn.executemany(
            "INSERT INTO seat_rosters (event_id, stand_id, row_index, col_index,"
            " student_code, student_name, pirivoice_user_id, classroom)"
            " VALUES ($1,$2,$3,$4,$5,$6,$7,$8)",
            [
                (event_id, stand_row["id"], 0, 0, "1001", "เด็ก หนึ่ง", 1001, "ม.4/1"),
                (event_id, stand_row["id"], 0, 1, "1002", "เด็ก สอง", 1002, "ม.4/1"),
                (event_id, stand_row["id"], 0, 2, "1003", "เด็ก สาม", 1003, "ม.4/1"),
                (event_id, stand_row["id"], 1, 0, "1005", "เด็ก ห้า", 1005, "ม.5/1"),
            ],
        )
        await conn.execute(
            "INSERT INTO position_assignments"
            " (event_id, position_id, pirivoice_user_id, student_name)"
            " VALUES ($1,$2,1002,'เด็ก สอง')",
            event_id, reserve["id"],
        )

    grade_m4 = {
        "level": "ม.4",
        "rooms": [{
            "room_code": "ม.4/1", "room_name": "ม.4/1",
            "level": "ม.4", "room_number": 1,
            "students": [
                _student(1001, "1001", 1, "เด็ก หนึ่ง"),
                _student(1002, "1002", 2, "เด็ก สอง"),
                _student(1003, "1003", 3, "เด็ก สาม"),
                # 1004 ไม่มีที่นั่ง → ต้องไม่ถูก export
                _student(1004, "1004", 4, "เด็ก สี่"),
            ],
        }],
    }
    grade_m5 = {
        "level": "ม.5",
        "rooms": [{
            "room_code": "ม.5/1", "room_name": "ม.5/1",
            "level": "ม.5", "room_number": 1,
            "students": [_student(1005, "1005", 1, "เด็ก ห้า", "ม.5/1", "ม.5")],
        }],
    }

    async def fake_get_levels():
        return {"levels": ["ม.4", "ม.5"]}

    async def fake_get_grade(level: str):
        return {"ม.4": grade_m4, "ม.5": grade_m5}[level]

    monkeypatch.setattr(pirivoice_client.client, "get_levels", fake_get_levels)
    monkeypatch.setattr(pirivoice_client.client, "get_grade", fake_get_grade)

    res = client.post(
        f"/api/v1/events/{event_id}/shirt-sizes/export", headers=headers,
    )
    assert res.status_code == 200, res.text
    assert res.headers["content-type"].startswith(
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    assert ".xlsx" in res.headers["content-disposition"]

    wb = load_workbook(io.BytesIO(res.content))
    assert wb.sheetnames == ["ไซส์เสื้อ"]

    # ── ชีทเดียว: A1→A3 ต่อ B1 พร้อมตำแหน่ง/ชื่อ/ห้อง/เลขที่/ไซส์ ──
    ws = wb["ไซส์เสื้อ"]
    assert [ws.cell(row=4, column=c).value for c in range(1, 9)] == HEADERS
    assert [ws.cell(row=r, column=1).value for r in (5, 6, 7, 8)] == [
        "A1", "A2", "A3", "B1",
    ]
    assert ws.cell(row=5, column=2).value == "พิกเซล แปรอักษร"
    assert ws.cell(row=6, column=2).value == "พิกเซล แปรอักษร, สำรอง"
    assert [ws.cell(row=5, column=c).value for c in range(3, 9)] == [
        "นาย", "เด็ก", "หนึ่ง", "ม.4/1", 1, "M (38)",
    ]
    assert ws.cell(row=7, column=8).value in (None, "")
    assert ws.cell(row=8, column=6).value == "ม.5/1"
    assert ws.cell(row=8, column=8).value == "M (38)"
    assert "เด็ก สี่" not in [
        ws.cell(row=r, column=4).value for r in range(5, 9)
    ]

    # ── สรุปทั้งงาน + matrix รายแถว อยู่ด้านล่างในชีทเดียวกัน ───────
    labels = {
        ws.cell(row=r, column=1).value: r
        for r in range(1, ws.max_row + 1)
    }
    total_row = labels["สรุปไซส์เสื้อ — ทั้งงาน"]
    rows_total = [
        [ws.cell(row=total_row + offset, column=c).value for c in range(1, 4)]
        for offset in range(1, 6)
    ]
    assert rows_total == [
        ["ไซส์", "ขนาด", "จำนวน (คน)"],
        ["M", "38", 2],
        ["L", "40", 1],
        ["ไม่ระบุ", "—", 1],
        ["รวม", None, 4],
    ]

    matrix_row = labels["สรุปตามแถวที่นั่ง"]
    matrix = [
        [ws.cell(row=matrix_row + offset, column=c).value for c in range(1, 6)]
        for offset in range(1, 4)
    ]
    assert matrix == [
        ["แถว", "M (38)", "L (40)", "ไม่ระบุ", "รวม"],
        ["A", 1, 1, 1, 3],
        ["B", 1, 0, 0, 1],
    ]
    assert [
        ws.cell(row=matrix_row + 4, column=c).value for c in range(1, 6)
    ] == ["รวมทั้งหมด", 2, 1, 1, 4]


@pytest.mark.asyncio
async def test_export_shirt_sizes_permissions_and_missing_set(
    client, admin, student, event_row,
):
    # ไม่มีสิทธิ์ EXPORT
    res = client.post(
        f"/api/v1/events/{event_row['id']}/shirt-sizes/export",
        headers=_auth(student),
    )
    assert res.status_code == 403

    # ยังไม่มีชุดไซส์ของงาน → 400
    res = client.post(
        f"/api/v1/events/{event_row['id']}/shirt-sizes/export",
        headers=_auth(admin),
    )
    assert res.status_code == 400
    assert "ชุดไซส์" in res.json()["detail"]
