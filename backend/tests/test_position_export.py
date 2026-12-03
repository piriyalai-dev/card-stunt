"""Excel export ตำแหน่ง/ฝ่าย — POST /events/{id}/positions/export"""
import io

import pytest
from openpyxl import load_workbook

from core.exceptions import ServiceUnavailableError
from services import pirivoice_client


def _auth(user: dict) -> dict:
    return {"Authorization": f"Bearer {user['token']}"}


def _identity(uid: int, name: str, code: str, nickname: str | None = None) -> dict:
    return {
        "pirivoice_user_id": uid,
        "username": f"u{uid}",
        "student_id": code,
        "full_name": name,
        "nickname": nickname,
        "classroom": "ม.4/1",
        "account_type": "student",
    }


def _student(uid: int, code: str, no: int, name: str, nickname: str | None = None) -> dict:
    return {
        "pirivoice_user_id": uid,
        "has_account": True,
        "student_id": code,
        "student_no": no,
        "prefix": "นาย",
        "first_name": name.split()[0],
        "last_name": name.split()[-1],
        "full_name": name,
        "nickname": nickname,
        "room_code": "ม.4/1",
        "level": "ม.4",
        "class_role": "student",
    }


@pytest.mark.asyncio
async def test_export_positions_xlsx(admin, client, db_pool, event_row, stand_row, monkeypatch):
    headers = _auth(admin)
    event_id = event_row["id"]

    # position ฝ่ายดนตรี
    res = client.post("/api/v1/positions", json={"name": "ฝ่ายดนตรี"}, headers=headers)
    music_id = res.json()["id"]
    positions = {
        (p["system_key"] or p["name"]): p
        for p in client.get(f"/api/v1/events/{event_id}/positions", headers=headers).json()
    }
    reserve_id = positions["reserve"]["id"]

    async def fake_get_user_strict(uid: int):
        return _identity(1001, "สมชาย ใจดี", "1001", "ชาย") if int(uid) == 1001 else None

    monkeypatch.setattr(pirivoice_client.client, "get_user_strict", fake_get_user_strict)

    res = client.post(
        f"/api/v1/events/{event_id}/positions/{music_id}/members",
        json={"pirivoice_user_id": 1001}, headers=headers,
    )
    assert res.status_code == 201, res.text

    # seat_label ที่เก็บไว้เป็นค่ารูปแบบเก่า/ค้าง — export ต้องคำนวณ %c%d เอง
    async with db_pool.acquire() as conn:
        await conn.execute(
            "INSERT INTO seat_rosters (event_id, stand_id, row_index, col_index, row_label,"
            " seat_label, student_code, student_name, pirivoice_user_id, classroom)"
            " VALUES ($1,$2,0,0,'A','1A','1001','สมชาย ใจดี',1001,'ม.4/1')",
            event_id, stand_row["id"],
        )
        await conn.execute(
            "INSERT INTO seat_rosters (event_id, stand_id, row_index, col_index, row_label,"
            " seat_label, student_code, student_name, pirivoice_user_id, classroom)"
            " VALUES ($1,$2,1,12,'B','X99','1002','สมหญิง รักเรียน',1002,'ม.4/1')",
            event_id, stand_row["id"],
        )

    grade_payload = {
        "level": "ม.4",
        "rooms": [
            {
                "room_code": "ม.4/1", "room_name": "ม.4/1", "level": "ม.4", "room_number": 1,
                "students": [
                    _student(1001, "1001", 1, "สมชาย ใจดี", "ชาย"),
                    _student(1002, "1002", 2, "สมหญิง รักเรียน", "หญิง"),
                ],
            },
            {
                "room_code": "ม.4/2", "room_name": "ม.4/2", "level": "ม.4", "room_number": 2,
                "students": [],
            },
        ],
    }

    async def fake_get_grade(level: str):
        assert level == "ม.4"
        return grade_payload

    monkeypatch.setattr(pirivoice_client.client, "get_grade", fake_get_grade)

    fields = [
        "student_no", "full_name", "nickname", "seat_label", "is_seated",
        "positions_summary", f"pos:{music_id}", f"pos:{reserve_id}",
    ]
    res = client.post(
        f"/api/v1/events/{event_id}/positions/export",
        json={"level": "ม.4", "fields": fields}, headers=headers,
    )
    assert res.status_code == 200, res.text
    assert "spreadsheetml" in res.headers["content-type"]
    assert ".xlsx" in res.headers["content-disposition"]

    wb = load_workbook(io.BytesIO(res.content))
    assert wb.sheetnames == ["สรุป", "ม.4-1", "ม.4-2"]

    summary = wb["สรุป"]
    values = {summary.cell(row=r, column=1).value: summary.cell(row=r, column=2).value
              for r in range(1, summary.max_row + 1)}
    assert values["จำนวนนักเรียน"] == 2
    assert values["ขึ้นนั่ง"] == 2
    assert values["ไม่ขึ้นนั่ง"] == 0
    assert values["ยังไม่ระบุฝ่าย"] == 1
    assert values["ฝ่ายดนตรี"] == 1
    assert values["สำรอง"] == 0

    room = wb["ม.4-1"]
    header = [room.cell(row=1, column=c).value for c in range(1, len(fields) + 1)]
    assert header == [
        "เลขที่", "ชื่อ-นามสกุล", "ชื่อเล่น", "ขึ้นนั่ง (เลขที่นั่ง)",
        "ขึ้นนั่ง", "ตำแหน่ง/ฝ่าย", "ฝ่ายดนตรี", "สำรอง",
    ]
    row1 = [room.cell(row=2, column=c).value for c in range(1, len(fields) + 1)]
    assert row1[0] == 1
    assert row1[1] == "สมชาย ใจดี"
    assert row1[3] == "A1"
    assert row1[4] == "✓"
    assert row1[5] == "ฝ่ายดนตรี"
    assert row1[6] == "✓"
    assert row1[7] in (None, "")

    row2 = [room.cell(row=3, column=c).value for c in range(1, len(fields) + 1)]
    assert row2[0] == 2
    assert row2[3] == "B13"  # row 1 col 12 → %c%d (ไม่ใช่ seat_label เดิม 'X99')
    assert row2[4] == "✓"
    assert row2[5] == "—"
    assert row2[6] in (None, "")

    empty = wb["ม.4-2"]
    assert empty.cell(row=2, column=1).value == "— ไม่มีนักเรียนในห้องนี้ —"


@pytest.mark.asyncio
async def test_export_rejects_unknown_field(admin, client, event_row):
    res = client.post(
        f"/api/v1/events/{event_row['id']}/positions/export",
        json={"level": "ม.4", "fields": ["not_a_field"]},
        headers=_auth(admin),
    )
    assert res.status_code == 400


@pytest.mark.asyncio
async def test_export_sanitizes_formula_in_position_name(admin, client, event_row, monkeypatch):
    headers = _auth(admin)
    evil = '=HYPERLINK("http://evil","x")'
    res = client.post("/api/v1/positions", json={"name": evil}, headers=headers)
    assert res.status_code == 201, res.text

    async def fake_get_grade(level: str):
        return {"level": level, "rooms": []}

    monkeypatch.setattr(pirivoice_client.client, "get_grade", fake_get_grade)
    res = client.post(
        f"/api/v1/events/{event_row['id']}/positions/export",
        json={"level": "ม.4", "fields": ["full_name"]}, headers=headers,
    )
    assert res.status_code == 200, res.text

    wb = load_workbook(io.BytesIO(res.content))
    summary = wb["สรุป"]
    evil_cells = [
        cell
        for row in summary.iter_rows(min_col=1, max_col=1)
        for cell in row
        if isinstance(cell.value, str) and "HYPERLINK" in cell.value
    ]
    assert evil_cells, "position name should appear in summary"
    assert all(cell.data_type != "f" for cell in evil_cells), "must not become a formula"
    assert all(cell.value.startswith(" ") for cell in evil_cells), "should be space-prefixed"


@pytest.mark.asyncio
async def test_export_503_when_pirivoice_down(admin, client, event_row, monkeypatch):
    async def fake_get_grade(level: str):
        raise ServiceUnavailableError("PIRIVOICE ล่ม")

    monkeypatch.setattr(pirivoice_client.client, "get_grade", fake_get_grade)
    res = client.post(
        f"/api/v1/events/{event_row['id']}/positions/export",
        json={"level": "ม.4", "fields": ["full_name"]},
        headers=_auth(admin),
    )
    assert res.status_code == 503
