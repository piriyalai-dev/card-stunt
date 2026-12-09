"""ป้ายชื่อ PDF A4 แนวนอน — POST /events/{id}/badges/pdf"""
import pytest

from core.exceptions import ServiceUnavailableError
from core.grid import StandGeometry
from services import pirivoice_client
from services.badge_service import (
    format_seat_label,
    matches_position_filter,
    pick_big_label,
)


def _auth(user: dict) -> dict:
    return {"Authorization": f"Bearer {user['token']}"}


def _student(uid: int, code: str, no: int, name: str, room: str = "ม.4/1") -> dict:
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
        "level": "ม.4",
        "class_role": "student",
    }


def test_pick_big_label_priority():
    positions = {
        1: {"id": 1, "name": "ขึ้นนั่ง", "system_key": "seated", "sort_order": 0},
        2: {"id": 2, "name": "สำรอง", "system_key": "reserve", "sort_order": 1},
        3: {"id": 3, "name": "ฝ่ายดนตรี", "system_key": None, "sort_order": 2},
    }
    # seated ชนะทุกอย่าง
    assert pick_big_label("A12", {2}, {1, 2}, 1, 2, "สำรอง", positions) == "A12"
    # สำรองเมื่อไม่มีที่นั่ง
    assert pick_big_label(None, {2}, {1, 2}, 1, 2, "สำรอง", positions) == "สำรอง"
    # ฝ่ายอื่น
    assert pick_big_label(None, {3}, {3}, 1, 2, "สำรอง", positions) == "ฝ่ายดนตรี"
    # ไม่เลือกอะไร = ทุกคน; ที่นั่งมาก่อน
    assert pick_big_label("B3", set(), set(), 1, 2, "สำรอง", positions) == "B3"
    assert pick_big_label(None, {2}, set(), 1, 2, "สำรอง", positions) == "สำรอง"
    assert pick_big_label(None, set(), set(), 1, 2, "สำรอง", positions) == "—"
    # เลือกเฉพาะฝ่ายอื่น → ไม่ใช้เลขที่นั่งแม้มีที่นั่ง
    assert pick_big_label("A12", {3}, {3}, 1, 2, "สำรอง", positions) == "ฝ่ายดนตรี"


def test_format_seat_label_combines_row_and_column():
    geometry = StandGeometry(
        rows=9, cols=33, sub_rows=5, sub_cols=5,
        row_direction="bottom_to_top", col_direction="left_to_right",
    )
    stand = {
        "row_label_style": "alpha",
        "col_label_style": "numeric",
        "row_label_prefix": "",
        "col_label_prefix": "",
    }
    assert format_seat_label(stand, geometry, 0, 0) == "A1"
    assert format_seat_label(stand, geometry, 1, 12) == "B13"

    stand_numeric = {
        "row_label_style": "numeric",
        "col_label_style": "alpha",
        "row_label_prefix": "R",
        "col_label_prefix": "",
    }
    assert format_seat_label(stand_numeric, geometry, 0, 0) == "R1A"


def test_matches_position_filter():
    assert matches_position_filter(None, set(), set(), 1) is True
    assert matches_position_filter("A1", set(), {1}, 1) is True
    assert matches_position_filter(None, set(), {1}, 1) is False
    assert matches_position_filter(None, {2}, {2}, 1) is True
    assert matches_position_filter("A1", {3}, {2}, 1) is False


@pytest.mark.asyncio
async def test_export_badges_pdf_and_filters(
    admin, client, db_pool, event_row, stand_row, monkeypatch,
):
    headers = _auth(admin)
    event_id = event_row["id"]

    positions = {
        (p["system_key"] or p["name"]): p
        for p in client.get(
            f"/api/v1/events/{event_id}/positions", headers=headers,
        ).json()
    }
    seated_id = positions["seated"]["id"]
    reserve_id = positions["reserve"]["id"]

    res = client.post(
        "/api/v1/positions", json={"name": "ฝ่ายดนตรี"}, headers=headers,
    )
    assert res.status_code == 201, res.text
    music_id = res.json()["id"]

    async with db_pool.acquire() as conn:
        for uid, row_index, col_index, code, name in (
            (1001, 0, 0, "1001", "เด็ก หนึ่ง"),
            (1002, 1, 12, "1002", "เด็ก สอง"),
        ):
            await conn.execute(
                "INSERT INTO seat_rosters (event_id, stand_id, row_index, col_index,"
                " student_code, student_name, pirivoice_user_id, classroom)"
                " VALUES ($1,$2,$3,$4,$5,$6,$7,'ม.4/1')",
                event_id, stand_row["id"], row_index, col_index, code, name, uid,
            )
        await conn.execute(
            "INSERT INTO position_assignments"
            " (event_id, position_id, pirivoice_user_id, student_name)"
            " VALUES ($1,$2,1003,'เด็ก สาม'), ($1,$3,1004,'เด็ก สี่')",
            event_id, reserve_id, music_id,
        )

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
                    _student(1004, "1004", 4, "เด็ก สี่"),
                ],
            },
            {
                "room_code": "ม.4/2", "room_name": "ม.4/2",
                "level": "ม.4", "room_number": 2,
                "students": [
                    _student(1005, "1005", 1, "เด็ก ห้า", "ม.4/2"),
                ],
            },
        ],
    }

    async def fake_get_grade(level: str):
        assert level == "ม.4"
        return grade

    monkeypatch.setattr(pirivoice_client.client, "get_grade", fake_get_grade)

    def export(body: dict):
        return client.post(
            f"/api/v1/events/{event_id}/badges/pdf",
            json={"level": "ม.4", **body}, headers=headers,
        )

    # ขึ้นแสตน + สำรอง + ฝ่ายดนตรี → 1001,1002,1003,1004
    res = export({"position_ids": [seated_id, reserve_id, music_id]})
    assert res.status_code == 200, res.text
    assert res.headers["content-type"].startswith("application/pdf")
    assert ".pdf" in res.headers["content-disposition"]
    assert res.content[:4] == b"%PDF"
    assert res.content.count(b"/Type /Page\n") == 4

    # ทุกคนในระดับ (5 คน รวมคนไม่มีตำแหน่ง)
    res = export({"position_ids": []})
    assert res.status_code == 200, res.text
    assert res.content.count(b"/Type /Page\n") == 5

    # เฉพาะสำรอง
    res = export({"position_ids": [reserve_id]})
    assert res.status_code == 200, res.text
    assert res.content.count(b"/Type /Page\n") == 1

    # เฉพาะห้อง ม.4/2
    res = export({"position_ids": [], "room_codes": ["ม.4/2"]})
    assert res.status_code == 200, res.text
    assert res.content.count(b"/Type /Page\n") == 1

    # กรองห้อง+ตำแหน่งที่ไม่พบ → 400
    res = export({"position_ids": [seated_id], "room_codes": ["ม.4/2"]})
    assert res.status_code == 400, res.text


@pytest.mark.asyncio
async def test_export_badges_requires_export_permission(
    student, client, event_row,
):
    res = client.post(
        f"/api/v1/events/{event_row['id']}/badges/pdf",
        json={"level": "ม.4", "position_ids": []},
        headers=_auth(student),
    )
    assert res.status_code == 403


@pytest.mark.asyncio
async def test_export_badges_503_when_pirivoice_down(
    admin, client, event_row, monkeypatch,
):
    async def fake_get_grade(level: str):
        raise ServiceUnavailableError("PIRIVOICE ล่ม")

    monkeypatch.setattr(pirivoice_client.client, "get_grade", fake_get_grade)

    res = client.post(
        f"/api/v1/events/{event_row['id']}/badges/pdf",
        json={"level": "ม.4", "position_ids": []},
        headers=_auth(admin),
    )
    assert res.status_code == 503
