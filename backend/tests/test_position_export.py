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
        "student_no", "full_name", "nickname", "positions_summary", "seat_label",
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
    labels = {
        summary.cell(row=r, column=1).value: r
        for r in range(1, summary.max_row + 1)
    }
    assert summary.cell(row=labels["นักเรียนทั้งหมด"], column=2).value == 2
    assert summary.cell(row=labels["ขึ้นนั่งแล้ว"], column=2).value == 2
    assert summary.cell(row=labels["ยังไม่ขึ้นนั่ง"], column=2).value == 0
    assert summary.cell(row=labels["ลงตำแหน่งแล้ว"], column=2).value == 2
    assert summary.cell(row=labels["ตำแหน่งว่าง"], column=2).value == 0

    # ตัวเลขที่ซ้ำ/สับสนแบบเดิมต้องหายไป
    for old_label in ("จำนวนนักเรียน", "ไม่ขึ้นนั่ง", "ยังไม่ระบุฝ่าย", "รวมนักเรียน"):
        assert old_label not in labels

    room_header = labels["ห้อง"]
    assert [
        summary.cell(row=room_header + offset, column=c).value
        for offset in range(4)
        for c in range(1, 5)
    ] == [
        "ห้อง", "นักเรียน", "ขึ้นนั่ง", "ตำแหน่งว่าง",
        "ม.4/1", 2, 2, 0,
        "ม.4/2", 0, 0, 0,
        "รวมทั้งหมด", 2, 2, 0,
    ]

    position_header = labels["ตำแหน่ง/ฝ่าย"]
    assert [
        summary.cell(row=position_header + offset, column=c).value
        for offset in range(4)
        for c in range(1, 3)
    ] == [
        "ตำแหน่ง/ฝ่าย", "จำนวนคน",
        "พิกเซล แปรอักษร", 2,
        "ฝ่ายดนตรี", 1,
        "สำรอง", 0,
    ]

    room = wb["ม.4-1"]
    header = [room.cell(row=1, column=c).value for c in range(1, len(fields) + 1)]
    assert header == [
        "เลขที่", "ชื่อ-นามสกุล", "ชื่อเล่น", "ตำแหน่ง/ฝ่าย", "เลขที่นั่ง",
    ]
    row1 = [room.cell(row=2, column=c).value for c in range(1, len(fields) + 1)]
    assert row1[0] == 1
    assert row1[1] == "สมชาย ใจดี"
    assert row1[3] == "พิกเซล แปรอักษร, ฝ่ายดนตรี"
    assert row1[4] == "A1"

    row2 = [room.cell(row=3, column=c).value for c in range(1, len(fields) + 1)]
    assert row2[0] == 2
    assert row2[3] == "พิกเซล แปรอักษร"
    assert row2[4] == "B13"  # row 1 col 12 → %c%d (ไม่ใช่ seat_label เดิม 'X99')

    empty = wb["ม.4-2"]
    assert empty.cell(row=2, column=1).value == "— ไม่มีนักเรียนในห้องนี้ —"


@pytest.mark.asyncio
async def test_export_position_summary_and_vacant_counts(
    admin, client, db_pool, event_row, stand_row, monkeypatch,
):
    """ตำแหน่ง/ฝ่าย เป็นข้อความรวม · ขึ้นนั่ง + ตำแหน่งอื่นคั่น comma · นับตำแหน่งว่างถูกต้อง"""
    headers = _auth(admin)
    event_id = event_row["id"]

    music_id = client.post(
        "/api/v1/positions", json={"name": "ฝ่ายดนตรี"}, headers=headers,
    ).json()["id"]
    positions = {
        (p["system_key"] or p["name"]): p
        for p in client.get(f"/api/v1/events/{event_id}/positions", headers=headers).json()
    }
    reserve_id = positions["reserve"]["id"]

    async with db_pool.acquire() as conn:
        for uid, row_index, col_index, code, name in (
            (2001, 0, 0, "2001", "เด็ก หนึ่ง"),
            (2004, 1, 1, "2004", "เด็ก สี่"),
        ):
            await conn.execute(
                "INSERT INTO seat_rosters (event_id, stand_id, row_index, col_index,"
                " row_label, seat_label, student_code, student_name, pirivoice_user_id, classroom)"
                " VALUES ($1,$2,$3,$4,'A','X',$5,$6,$7,'ม.4/1')",
                event_id, stand_row["id"], row_index, col_index, code, name, uid,
            )
        await conn.execute(
            "INSERT INTO position_assignments"
            " (event_id, position_id, pirivoice_user_id, student_name)"
            " VALUES ($1,$2,2001,'เด็ก หนึ่ง'), ($1,$2,2002,'เด็ก สอง'),"
            " ($1,$3,2002,'เด็ก สอง')",
            event_id, music_id, reserve_id,
        )

    grade_payload = {
        "level": "ม.4",
        "rooms": [
            {
                "room_code": "ม.4/1", "room_name": "ม.4/1", "level": "ม.4", "room_number": 1,
                "students": [
                    _student(2001, "2001", 1, "เด็ก หนึ่ง"),
                    _student(2002, "2002", 2, "เด็ก สอง"),
                    _student(2003, "2003", 3, "เด็ก สาม"),
                    _student(2004, "2004", 4, "เด็ก สี่"),
                ],
            },
        ],
    }

    async def fake_get_grade(level: str):
        return grade_payload

    monkeypatch.setattr(pirivoice_client.client, "get_grade", fake_get_grade)

    fields = ["student_no", "full_name", "positions_summary", "seat_label"]
    res = client.post(
        f"/api/v1/events/{event_id}/positions/export",
        json={"level": "ม.4", "fields": fields}, headers=headers,
    )
    assert res.status_code == 200, res.text

    wb = load_workbook(io.BytesIO(res.content))
    room = wb["ม.4-1"]
    rows = [
        [room.cell(row=r, column=c).value for c in range(3, 5)]
        for r in range(2, 6)
    ]
    assert rows == [
        ["พิกเซล แปรอักษร, ฝ่ายดนตรี", "A1"],
        ["ฝ่ายดนตรี, สำรอง", None],
        ["—", None],
        ["พิกเซล แปรอักษร", "B2"],
    ]

    summary = wb["สรุป"]
    labels = {
        summary.cell(row=r, column=1).value: r
        for r in range(1, summary.max_row + 1)
    }
    assert summary.cell(row=labels["นักเรียนทั้งหมด"], column=2).value == 4
    assert summary.cell(row=labels["ขึ้นนั่งแล้ว"], column=2).value == 2
    assert summary.cell(row=labels["ยังไม่ขึ้นนั่ง"], column=2).value == 2
    assert summary.cell(row=labels["ลงตำแหน่งแล้ว"], column=2).value == 3
    assert summary.cell(row=labels["ตำแหน่งว่าง"], column=2).value == 1

    room_header = labels["ห้อง"]
    assert [
        summary.cell(row=room_header + offset, column=c).value
        for offset in range(3)
        for c in range(1, 5)
    ] == [
        "ห้อง", "นักเรียน", "ขึ้นนั่ง", "ตำแหน่งว่าง",
        "ม.4/1", 4, 2, 1,
        "รวมทั้งหมด", 4, 2, 1,
    ]

    position_header = labels["ตำแหน่ง/ฝ่าย"]
    assert [
        summary.cell(row=position_header + offset, column=c).value
        for offset in range(4)
        for c in range(1, 3)
    ] == [
        "ตำแหน่ง/ฝ่าย", "จำนวนคน",
        "พิกเซล แปรอักษร", 2,
        "ฝ่ายดนตรี", 2,
        "สำรอง", 1,
    ]


@pytest.mark.asyncio
async def test_export_sanitizes_formula_in_positions_summary(
    admin, client, db_pool, event_row, monkeypatch,
):
    headers = _auth(admin)
    event_id = event_row["id"]
    evil = '=HYPERLINK("http://evil","x")'
    evil_id = client.post("/api/v1/positions", json={"name": evil}, headers=headers).json()["id"]

    async with db_pool.acquire() as conn:
        await conn.execute(
            "INSERT INTO position_assignments"
            " (event_id, position_id, pirivoice_user_id, student_name)"
            " VALUES ($1,$2,3001,'เด็ก สาม')",
            event_id, evil_id,
        )

    async def fake_get_grade(level: str):
        return {
            "level": level,
            "rooms": [{
                "room_code": "ม.4/1", "room_name": "ม.4/1", "level": level, "room_number": 1,
                "students": [_student(3001, "3001", 1, "เด็ก สาม")],
            }],
        }

    monkeypatch.setattr(pirivoice_client.client, "get_grade", fake_get_grade)

    res = client.post(
        f"/api/v1/events/{event_id}/positions/export",
        json={"level": "ม.4", "fields": ["positions_summary"]}, headers=headers,
    )
    assert res.status_code == 200, res.text

    wb = load_workbook(io.BytesIO(res.content))
    room = wb["ม.4-1"]
    summary_cell = room.cell(row=2, column=1)
    assert "HYPERLINK" in summary_cell.value
    assert summary_cell.data_type != "f"
    assert summary_cell.value.startswith(" ")


@pytest.mark.asyncio
async def test_export_orders_rooms_naturally(admin, client, event_row, monkeypatch):
    """ห้องต้องเรียง ม.4/1, ม.4/2, ม.4/10 (ไม่ใช่ string order 1, 10, 2) ทั้งสรุปและชื่อชีต"""
    def room(code: str, uid: int, no: int, name: str) -> dict:
        return {
            "room_code": code, "room_name": code, "level": "ม.4", "room_number": no,
            "students": [_student(uid, str(uid), no, name)],
        }

    async def fake_get_grade(level: str):
        return {
            "level": level,
            "rooms": [
                room("ม.4/10", 4010, 10, "เด็ก สิบ"),
                room("ม.4/2", 4002, 2, "เด็ก สอง"),
                room("ม.4/1", 4001, 1, "เด็ก หนึ่ง"),
            ],
        }

    monkeypatch.setattr(pirivoice_client.client, "get_grade", fake_get_grade)

    res = client.post(
        f"/api/v1/events/{event_row['id']}/positions/export",
        json={"level": "ม.4", "fields": ["full_name"]}, headers=_auth(admin),
    )
    assert res.status_code == 200, res.text

    wb = load_workbook(io.BytesIO(res.content))
    assert wb.sheetnames == ["สรุป", "ม.4-1", "ม.4-2", "ม.4-10"]

    summary = wb["สรุป"]
    labels = {
        summary.cell(row=r, column=1).value: r
        for r in range(1, summary.max_row + 1)
    }
    header = labels["ห้อง"]
    assert [
        [summary.cell(row=header + offset, column=c).value for c in range(1, 5)]
        for offset in range(1, 5)
    ] == [
        ["ม.4/1", 1, 0, 1],
        ["ม.4/2", 1, 0, 1],
        ["ม.4/10", 1, 0, 1],
        ["รวมทั้งหมด", 3, 0, 3],
    ]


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


@pytest.mark.asyncio
async def test_export_seat_checklist(admin, student, client, db_pool, event_row, stand_row, monkeypatch):
    event_id = event_row["id"]
    stand_id = stand_row["id"]
    headers = _auth(admin)
    other_stand = client.post(
        f"/api/v1/events/{event_id}/stands",
        json={"name": "อีกแสตน", "rows": 9, "cols": 33},
        headers=headers,
    )
    assert other_stand.status_code == 200, other_stand.text
    async with db_pool.acquire() as conn:
        await conn.executemany(
            """
            INSERT INTO seat_rosters
                (event_id, stand_id, row_index, col_index, seat_label, student_code,
                 student_name, pirivoice_user_id, classroom, deleted_at)
            VALUES ($1, $2, $3, $4, 'ป้ายเก่า', $5, $6, $7, $8,
                    CASE WHEN $9 THEN CURRENT_TIMESTAMP END)
            """,
            [
                (event_id, stand_id, 2, 0, None, "=1+1", None, "ม.6/2", False),
                (event_id, stand_id, 0, 0, "1001", "ชื่อเก่า", 1001, None, False),
                (event_id, stand_id, 1, 12, "1002.0", "ชื่อเก่า", None, None, False),
                (event_id, stand_id, 1, 0, None, "คนที่ย้ายออก", None, None, True),
                (event_id, other_stand.json()["id"], 0, 0, None, "คนอีกแสตน", None, None, False),
            ],
        )

    async def fake_get_levels():
        return {"levels": ["ม.4", "ม.5"]}

    async def fake_get_grade(level: str):
        person = (
            _student(1001, "1001", 7, "สมชาย ใจดี")
            if level == "ม.4"
            else _student(1002, "1002", 12, "สมหญิง รักเรียน") | {"room_code": "ม.5/3"}
        )
        return {"level": level, "rooms": [{"room_code": person["room_code"], "students": [person]}]}

    monkeypatch.setattr(pirivoice_client.client, "get_levels", fake_get_levels)
    monkeypatch.setattr(pirivoice_client.client, "get_grade", fake_get_grade)
    path = f"/api/v1/events/{event_id}/positions/export-seat-checklist"
    params = {"stand_id": stand_id}
    assert client.post(path, params=params, headers=_auth(student)).status_code == 403

    res = client.post(path, params=params, headers=headers)
    assert res.status_code == 200, res.text
    assert res.headers["content-disposition"].endswith(f'checklist-{stand_id}.xlsx"')
    wb = load_workbook(io.BytesIO(res.content))

    assert wb.sheetnames == [f"หลักที่ {col}" for col in range(1, stand_row["cols"] + 1)]
    sheet = wb["หลักที่ 1"]
    assert sheet["A1"].value == "ใบเช็กชื่อประจำแสตน — หลักที่ 1"
    assert event_row["name"] in sheet["A2"].value
    assert stand_row["name"] in sheet["A2"].value
    assert [cell.value for cell in sheet[4]] == ["ตำแหน่งที่นั่ง", "ชื่อ", "ชั้น", "เลขที่"] + [None] * 6
    assert [cell.value for cell in sheet[5]] == ["A1", "สมชาย ใจดี", "ม.4/1", 7] + [None] * 6
    assert [cell.value for cell in sheet[6]][:4] == ["C1", "=1+1", "ม.6/2", None]
    assert sheet["B6"].data_type == "s"
    assert all(cell.border.right.style for cell in sheet[5][4:])
    assert sheet.max_row == 6
    assert [cell.value for cell in wb["หลักที่ 13"][5]][:4] == ["B13", "สมหญิง รักเรียน", "ม.5/3", 12]
    assert wb["หลักที่ 2"]["A5"].value is None
    assert sheet.page_setup.paperSize == int(sheet.PAPERSIZE_A4)
    assert sheet.page_setup.orientation == "landscape"
    assert sheet.page_setup.fitToWidth == 1
    assert sheet.print_title_rows == "$1:$4"
    assert sheet.print_area.endswith("$A$1:$J$6")

    audit = await db_pool.fetchval(
        "SELECT entity_id FROM audit_logs WHERE action = 'EXPORT_SEAT_CHECKLIST'",
    )
    assert audit == str(stand_id)
