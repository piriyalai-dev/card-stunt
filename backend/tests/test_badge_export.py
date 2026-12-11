"""ป้ายชื่อ PDF A4 แนวนอน — POST /events/{id}/badges/pdf (HTML → Gotenberg)"""
import pytest

from core.exceptions import ServiceUnavailableError
from core.grid import StandGeometry
from services import badge_art, badge_render, pirivoice_client
from services.badge_service import (
    format_seat_label,
    matches_position_filter,
    resolve_big_label,
)
from services.export_sheet import PdfRenderError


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


def test_resolve_big_label_priority():
    positions = {
        1: {"id": 1, "name": "ขึ้นนั่ง", "system_key": "seated", "sort_order": 0},
        2: {"id": 2, "name": "สำรอง", "system_key": "reserve", "sort_order": 1},
        3: {"id": 3, "name": "ฝ่ายดนตรี", "system_key": None, "sort_order": 2},
    }
    # seated ชนะทุกอย่าง
    assert resolve_big_label("A12", {2}, {1, 2}, 1, 2, "สำรอง", positions) == ("A12", "seat")
    # สำรองเมื่อไม่มีที่นั่ง
    assert resolve_big_label(None, {2}, {1, 2}, 1, 2, "สำรอง", positions) == ("สำรอง", "reserve")
    # ฝ่ายอื่น
    assert resolve_big_label(None, {3}, {3}, 1, 2, "สำรอง", positions) == ("ฝ่ายดนตรี", "position")
    # ไม่เลือกอะไร = ทุกคน; ที่นั่งมาก่อน
    assert resolve_big_label("B3", set(), set(), 1, 2, "สำรอง", positions) == ("B3", "seat")
    assert resolve_big_label(None, {2}, set(), 1, 2, "สำรอง", positions) == ("สำรอง", "reserve")
    assert resolve_big_label(None, set(), set(), 1, 2, "สำรอง", positions) == ("—", "none")
    # เลือกเฉพาะฝ่ายอื่น → ไม่ใช้เลขที่นั่งแม้มีที่นั่ง
    assert resolve_big_label("A12", {3}, {3}, 1, 2, "สำรอง", positions) == ("ฝ่ายดนตรี", "position")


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


def test_build_badges_html_modes_and_escaping():
    event = {"name": "<b>กรีฑา</b> & 2569"}
    badges = [
        {
            "big_label": "B13", "kind": "seat", "name": "<b>เด็ก</b> & หนึ่ง",
            "room_code": "ม.4/1", "student_no": 2,
        },
        {
            "big_label": "สำรอง", "kind": "reserve", "name": "เด็ก สอง",
            "room_code": "ม.4/2", "student_no": None,
        },
        {
            "big_label": "ฝ่าย<ดนตรี>", "kind": "position", "name": "เด็ก สาม",
            "room_code": "", "student_no": 1,
        },
    ]

    html = badge_render.build_badges_html(event, badges)

    assert html.count('<main class="badge') == 3
    assert '<main class="badge is-reserve">' in html
    # ข้อมูลจาก PIRIvoice/DB ต้องถูก escape เสมอ
    assert "<b>เด็ก</b>" not in html
    assert "&lt;b&gt;เด็ก&lt;/b&gt; &amp; หนึ่ง" in html
    assert "&lt;b&gt;กรีฑา&lt;/b&gt; &amp; 2569" in html
    assert "ฝ่าย&lt;ดนตรี&gt;" in html
    # รหัสที่นั่ง 3 ตัวอักษร = pixel glyph (aria-label ตามรหัส)
    assert 'class="code-svg"' in html
    assert 'aria-label="B13"' in html
    # โหมดสำรองใช้ bitmap คำ "สำรอง" แทนรหัส และไม่มี .code-svg ของป้ายนั้น
    assert 'aria-label="สำรอง"' in html
    # meta: ห้อง + เลขที่ (เว้นช่องว่าง ไม่มีตัวคั่น) / เฉพาะห้องเมื่อไม่มีเลขที่
    assert "<span>ม.4/1</span>" in html
    assert '<span class="meta-diamond">' not in html
    assert "<span>เลขที่ 2</span>" in html
    assert "<span>ม.4/2</span>" in html
    # ภาพฉาก/งานศิลป์ static ถูกฝังครั้งเดียวต่อเอกสาร — ไม่ซ้ำทุกหน้า
    assert html.count(badge_art.scene_uri()) == 1
    # ฟอนต์ที่ใช้ในดีไซน์ถูกฝังในไฟล์
    assert "font-family:'Prompt'" in html
    assert "font-family:'Chakra Petch'" in html
    # หน้า A4 แนวนอน 1 ป้าย/หน้า
    assert "@page{size:A4 landscape;margin:0}" in html
    assert html.count('class="sheet"') == 3


def test_build_badges_html_name_sizing_and_reserve_header():
    event = {"name": "กรีฑา"}
    long_name = "นางสาว " + "ก" * 40
    badges = [
        {
            "big_label": "A1", "kind": "seat", "name": long_name,
            "room_code": "", "student_no": None,
        },
        {
            "big_label": "สำรอง", "kind": "reserve", "name": "เด็ก หนึ่ง",
            "room_code": "ม.1/1", "student_no": 1,
        },
    ]

    html = badge_render.build_badges_html(event, badges)

    # ชื่อยาวได้ class xlong (ย่อฟอนต์ไม่ให้ล้นกรอบ)
    assert 'class="student-name xlong"' in html
    # โหมดสำรองเปลี่ยนหัวข้อเป็น RESERVE / ตำแหน่งสำรอง
    assert ">RESERVE<" in html
    assert "ตำแหน่งสำรอง" in html
    # ไม่มีห้อง/เลขที่ → meta แสดง "—"
    assert '<div class="meta-text">—</div>' in html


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

    rendered: list[tuple[str, dict]] = []

    async def fake_html_to_pdf(html: str, **kwargs):
        rendered.append((html, kwargs))
        return b"%PDF-1.4\n%%fake\n"

    monkeypatch.setattr(badge_render, "html_to_pdf", fake_html_to_pdf)

    def pages() -> int:
        return rendered[-1][0].count('<main class="badge')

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
    assert rendered[-1][1]["paper"] == badge_render.A4_LANDSCAPE
    assert pages() == 4

    # ทุกคนในระดับ (5 คน รวมคนไม่มีตำแหน่ง)
    res = export({"position_ids": []})
    assert res.status_code == 200, res.text
    assert pages() == 5
    assert 'aria-label="สำรอง"' in rendered[-1][0]

    # เฉพาะสำรอง
    res = export({"position_ids": [reserve_id]})
    assert res.status_code == 200, res.text
    assert pages() == 1
    assert 'class="badge is-reserve"' in rendered[-1][0]

    # เฉพาะห้อง ม.4/2
    res = export({"position_ids": [], "room_codes": ["ม.4/2"]})
    assert res.status_code == 200, res.text
    assert pages() == 1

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


@pytest.mark.asyncio
async def test_export_badges_503_when_gotenberg_down(
    admin, client, event_row, monkeypatch,
):
    async def fake_get_grade(level: str):
        return {
            "level": level,
            "rooms": [{
                "room_code": "ม.4/1",
                "students": [_student(2001, "2001", 1, "เด็ก หนึ่ง")],
            }],
        }

    async def fake_html_to_pdf(html: str, **kwargs):
        raise PdfRenderError("ต่อตัวเรนเดอร์ PDF ไม่ได้")

    monkeypatch.setattr(pirivoice_client.client, "get_grade", fake_get_grade)
    monkeypatch.setattr(badge_render, "html_to_pdf", fake_html_to_pdf)

    res = client.post(
        f"/api/v1/events/{event_row['id']}/badges/pdf",
        json={"level": "ม.4", "position_ids": []},
        headers=_auth(admin),
    )
    assert res.status_code == 503
    assert "ตัวเรนเดอร์ PDF" in res.json()["detail"]
